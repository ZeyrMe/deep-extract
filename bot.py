from __future__ import annotations

import asyncio
import base64
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

from maibot_sdk import HookHandler
from maibot_sdk.types import HookOrder

from .detection import ID_RE, URL_RE
from .ecosystem import ChatIdentity, anchor
from .network import SourceError, failure_code, public_url
from .processors.language import effective_length, language, truncate_to_units
from .processors.summarizer import summarize_result, translate_text
from .renderer.paginator import CardBlock
from .renderer.render import render_cards
from .renderer.templates import format_duration, resolve_content_kind
from .runtime import PeerRejected, confirmed_api, service_output

CONTINUE = {"action": "continue"}
ABORT = {"action": "abort"}
NO_HISTORY = {"storage_message": False, "sync_to_maisaka_history": False, "return_details": True}
CARD_BODY_TRUNCATE_UNITS = 1200
INGEST_MAX_RETRIES = 8
INGEST_CAPACITY = 512
INGEST_BATCH = 20
INGEST_TTL = 24 * 3600
RETRYABLE_RPC_CODES = {
    "E_UNKNOWN",
    "E_TIMEOUT",
    "E_BACK_PRESSURE",
    "E_HOST_OVERLOADED",
    "E_PLUGIN_CRASHED",
    "E_PLUGIN_NOT_FOUND",
    "E_RELOAD_IN_PROGRESS",
    "E_SHUTTING_DOWN",
}


def valid_timestamp(value):
    return type(value) in (int, float) and 0 <= value < 253402300800


def _est_visual_lines(line: str) -> int:
    return max(1, (len(line.expandtabs(4)) + 55) // 56)


def _prepare_code_snippet(doc) -> tuple[str, int, tuple[int, int], bool]:
    lines = (doc.text or "").splitlines()
    if not lines:
        return "", 1, (0, 0), False
    total = len(lines)
    meta = doc.metadata or {}
    line_start = meta.get("line_start")
    line_end = meta.get("line_end") or line_start
    if isinstance(line_start, int) and line_start >= 1:
        start_idx = max(1, line_start - 3)
        end_target = min(total, max(start_idx, int(line_end)))
        taken = []
        visual = 0
        for idx in range(start_idx, total + 1):
            line = lines[idx - 1]
            v = _est_visual_lines(line)
            if taken and idx > end_target + 3 and (visual + v > 34 or visual >= 26):
                break
            if taken and visual + v > 42:
                break
            taken.append(line)
            visual += v
        last_idx = start_idx + len(taken) - 1
        highlight = (line_start, int(line_end))
        faded = last_idx < total or visual > 25
        return "\n".join(taken), start_idx, highlight, faded

    taken = []
    visual = 0
    for line in lines:
        v = _est_visual_lines(line)
        if taken and visual + v > 35:
            break
        taken.append(line)
        visual += v
    faded = len(taken) < total or visual > 25
    return "\n".join(taken), 1, (0, 0), faded


def _truncate_body_blocks(body: list[CardBlock], max_units: int) -> tuple[list[CardBlock], bool]:
    out: list[CardBlock] = []
    used = 0
    truncated = False
    for block in body:
        if block.image or block.images or block.comments:
            out.append(block)
            continue
        remaining = max_units - used
        if remaining <= 0:
            truncated = True
            break
        block_units = effective_length(block.text)
        if block_units <= remaining:
            out.append(block)
            used += block_units
            continue
        clipped, did_cut = truncate_to_units(block.text, remaining)
        if clipped:
            out.append(
                CardBlock(
                    text=clipped,
                    kind=block.kind,
                    title=block.title,
                    meta=block.meta,
                    faded=did_cut,
                    as_markdown=block.as_markdown,
                )
            )
        truncated = did_cut
        break
    return out, truncated


def is_social_gallery(doc) -> bool:
    return resolve_content_kind(doc) in {"gallery", "social_feed"}


@dataclass(frozen=True, slots=True)
class ShareIdentity:
    platform: str = ""
    group_id: str = ""
    user_id: str = ""
    nickname: str = ""
    stream_id: str = ""
    account_id: str = ""
    scope: str = ""

    @classmethod
    def from_message(cls, message):
        info = message.get("message_info") or {}
        chat = message.get("chat") or {}
        user = info.get("user_info") or {}
        group = info.get("group_info") or {}
        return cls(
            str(message.get("platform") or chat.get("platform") or info.get("platform") or "qq"),
            str(group.get("group_id") or chat.get("group_id") or message.get("group_id") or ""),
            str(user.get("user_id") or chat.get("user_id") or message.get("user_id") or ""),
            str(user.get("user_cardname") or user.get("user_nickname") or ""),
            str(message.get("session_id") or message.get("stream_id") or chat.get("session_id") or ""),
            str(message.get("account_id") or ""),
            str(message.get("scope") or ""),
        )

    @property
    def anchor(self):
        if self.group_id:
            return f"{self.platform}:group:{self.group_id}"
        if self.user_id:
            return f"{self.platform}:private:{self.user_id}"
        return ""


def encoded(data):
    return base64.b64encode(data).decode("ascii")


def sent(receipt):
    return receipt is True or isinstance(receipt, dict) and receipt.get("sent") is True


_REPLY_QUOTE_START_RE = re.compile(r"\[回复了[^\]\n]*?的消息:\s*")


def strip_reply_quotes(text: str) -> str:
    """Remove MaiBot's `[回复了xxx的消息: ...]` quoted blocks so replied-to URLs are not re-parsed."""
    value = str(text or "")
    out: list[str] = []
    pos = 0
    while pos < len(value):
        match = _REPLY_QUOTE_START_RE.search(value, pos)
        if not match:
            out.append(value[pos:])
            break
        out.append(value[pos : match.start()])
        depth = 1
        idx = match.end()
        while idx < len(value) and depth > 0:
            if value[idx] == "[":
                depth += 1
            elif value[idx] == "]":
                depth -= 1
            idx += 1
        pos = idx
    return "".join(out).strip()


def share_message(message, *, max_context_chars: int = 0):
    text = strip_reply_quotes(str(message.get("processed_plain_text") or "")[:24000])
    card_urls = []
    info = message.get("message_info") or {}
    additional = info.get("additional_config") or {}
    for record in (additional.get("platform_card_payloads") or [])[:4]:
        if not isinstance(record, dict):
            continue
        payload = record.get("payload") or {}
        if not isinstance(payload, dict) or not isinstance(payload.get("meta"), dict):
            continue
        for row in payload["meta"].values():
            if isinstance(row, dict):
                card_urls.extend(
                    row[key]
                    for key in ("jumpUrl", "qqdocurl", "contentJumpUrl", "url")
                    if isinstance(row.get(key), str)
                )
    simple_segments = message.get("raw_message") or []
    if isinstance(simple_segments, list):
        textual = [
            str(segment.get("data") or "")
            for segment in simple_segments
            if isinstance(segment, dict) and segment.get("type") == "text"
        ]
        if len(textual) == 1 and "链接: " in textual[0]:
            card_urls.append(textual[0].rsplit("链接: ", 1)[-1])
    probe_text = re.sub(r"\[(?:emoji|表情包[^]]*|动图|图片|image|动画表情)\]", "", text, flags=re.I)
    probe_text = re.sub(r"GIF\s+\d+x\d+[\s\S]*?(?=https?://|$)", "", probe_text)
    cleaned_remainder = ID_RE.sub("", URL_RE.sub("", probe_text))
    context_len = len(re.sub(r"\s+", "", cleaned_remainder))
    matched = bool(card_urls) or (
        context_len == 0 if max_context_chars <= 0 else context_len <= max_context_chars
    )
    return "\n".join([text, *card_urls]), matched


class BotMixin:
    async def remember_scope(self, message=None, **kwargs):
        return await self.passive_extract(message=message, **kwargs)

    def card_target(self, target):
        allowed = self.config.bot.enabled_platforms
        return target.platform != "generic" and (not allowed or target.platform in allowed)

    async def peer_allows(self, name, **kwargs):
        try:
            response = await confirmed_api(self.ctx, name, timeout_seconds=2, require_data=True, **kwargs)
        except PeerRejected:
            return False
        except Exception:
            return None
        if isinstance(response, dict) and isinstance(response.get("value"), bool):
            return response["value"]
        return None

    async def can_ingest(self, chat):
        if not self.config.insights_enabled or not chat.group_id or not chat.user_id:
            return False
        return await self.peer_allows(
            "zeyr.mai-insights.can_ingest_shared_link",
            platform=chat.platform,
            group_id=chat.group_id,
            user_id=chat.user_id,
        )

    async def card_allowed(self, chat):
        checks = [("zeyr.mai-insights.is_observation_group", {"group_id": chat.group_id})]
        if chat.user_id:
            checks.append(("zeyr.mai-circle.is_bot", {"user_id": chat.user_id}))
        try:
            async with asyncio.timeout(0.4):
                answers = await asyncio.gather(
                    *(
                        confirmed_api(self.ctx, name, platform=chat.platform, require_data=True, **identity)
                        for name, identity in checks
                    ),
                    return_exceptions=True,
                )
        except TimeoutError:
            return False
        return all(
            answer is None or (isinstance(answer, dict) and answer.get("value") is False)
            for answer in answers
        )

    @HookHandler("chat.receive.after_process", order=HookOrder.EARLY)
    async def passive_extract(self, message=None, **kwargs):
        if not message or message.get("is_notify") or message.get("is_self"):
            return CONTINUE
        chat = ShareIdentity.from_message(message)
        self.scope_gate.remember(
            ChatIdentity(chat.platform, chat.user_id, chat.group_id, chat.stream_id),
            self.config.scope.max_tracked_streams,
        )
        if not self.service or not self.config.enabled:
            return CONTINUE
        if chat.platform != "qq" or not chat.group_id or not chat.stream_id:
            return CONTINUE
        if not (self.config.bot.enabled or self.config.insights_enabled):
            return CONTINUE
        if any(message.get(flag) for flag in ("is_command", "is_mentioned", "is_at", "reply_to", "is_bot")):
            return CONTINUE
        additional = (message.get("message_info") or {}).get("additional_config") or {}
        if additional.get("circle_is_bot") or additional.get("service_handled"):
            return CONTINUE
        if chat.account_id and chat.account_id == chat.user_id:
            return CONTINUE
        text, only_share = share_message(message, max_context_chars=self.config.bot.max_share_context_chars)
        if text.lstrip().startswith(("/", "！", "!")):
            return CONTINUE
        cards = self.config.bot.enabled and only_share
        collect = self.config.insights_enabled and bool(chat.user_id)
        if not cards and not collect:
            return CONTINUE
        insight_scope = f"insights:{chat.stream_id}"

        def available(target, output):
            scope = chat.stream_id if output and self.card_target(target) else insight_scope
            return self.router.claim_status(scope, target.doc_id) is None

        targets = [
            target
            for target in self.service.matches(text)
            if (
                (cards and self.card_target(target))
                or (collect and (target.platform != "generic" or self.config.insights_web_enabled))
            )
            and available(target, cards)
        ]
        capacity = self.config.limits.max_parallel * 2
        if (
            not targets
            or len(self.jobs) >= capacity
            or self.router.cooling(chat.stream_id)
            or not await self.target_in_scope(chat.platform, chat.group_id, chat.user_id, chat.stream_id)
        ):
            return CONTINUE
        output = cards and any(self.card_target(target) for target in targets)
        if output:
            output = await self.card_allowed(chat)
        if output:
            try:
                async with asyncio.timeout(2):
                    opened = await self.ctx.chat.open_session(
                        "qq", "group", group_id=chat.group_id, account_id=chat.account_id, scope=chat.scope
                    )
                output = isinstance(opened, dict) and opened.get("stream_id") == chat.stream_id
            except Exception:
                output = False
        if not output and not collect:
            return CONTINUE
        targets = [target for target in targets if available(target, output)]
        targets.sort(
            key=lambda target: (output and not self.card_target(target), target.platform == "generic")
        )
        targets = targets[: self.config.limits.max_links]
        output = output and any(self.card_target(target) for target in targets)
        if not output and (not collect or self.router.cooling(insight_scope)):
            return CONTINUE
        if not targets or len(self.jobs) >= capacity or self.router.cooling(chat.stream_id):
            return CONTINUE
        task = asyncio.create_task(self.process_share(targets, chat, output, message.get("timestamp")))
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)
        if output:
            self.router.record_session(chat.stream_id)
            # Preserve storage and downstream observers. The companion host
            # integration suppresses only this message's conversational trigger.
            updated = dict(message)
            info = {**updated.get("message_info", {})}
            info["additional_config"] = {
                **(info.get("additional_config") or {}),
                "service_handled": True,
                "service_handled_plugin": "zeyr.deep-extract",
            }
            updated["message_info"] = info
            return {"action": "continue", "modified_kwargs": {**kwargs, "message": updated}}
        return CONTINUE

    async def process_share(self, targets, chat, output, timestamp):
        session = chat.stream_id if output else f"insights:{chat.stream_id}"
        stamp = self.router.session_stamp(session)
        try:
            collect = await self.can_ingest(chat)
            web_scope = None
            if (
                collect
                and self.config.insights_web_enabled
                and any(item.platform == "generic" for item in targets)
            ):
                web_scope = await self.allowed_web_scope(chat)
        except asyncio.CancelledError:
            if output:
                self.router.release_session(session, stamp)
            raise
        targets = [
            target
            for target in targets
            if (output and self.card_target(target))
            or (collect and (target.platform != "generic" or web_scope is not None))
        ]
        if not targets:
            return
        if not output:
            if self.router.cooling(session):
                return
            self.router.record_session(session)
            stamp = self.router.session_stamp(session)
        canonical = set()
        skipped = 0
        succeeded = False
        failed = False
        for target in targets:
            send_card = output and self.card_target(target)
            scope = chat.stream_id if send_card else f"insights:{chat.stream_id}"
            claimed = None
            stage = "resolve"
            try:
                resolved = await self.service.resolve(target)
                state = "sent" if resolved.doc_id in canonical else self.router.claim(scope, resolved.doc_id)
                if state != "claimed":
                    if send_card and state == "sent":
                        skipped += 1
                    continue
                claimed = resolved.doc_id
                canonical.add(resolved.doc_id)
                stage = "extract"
                doc = await self.service.get(resolved, resolved=True, web_scope=web_scope)
                if collect:
                    stage = "ingest"
                    await self.ingest_shared(doc, chat, timestamp)
                if send_card and self.card_target(doc):
                    stage = "send"
                    if not await self.send_doc(doc, chat.stream_id):
                        raise SourceError("delivery_failed")
                    succeeded = True
                self.router.record_sent(scope, resolved.doc_id)
            except asyncio.CancelledError:
                self.router.release_session(session, stamp)
                raise
            except Exception as exc:
                failed = True
                self.ctx.logger.warning(
                    "静默深读失败 platform=%s key=%s stage=%s reason=%s",
                    target.platform,
                    target.doc_id,
                    stage,
                    failure_code(exc),
                )
                if send_card:
                    explanation = (
                        "内容已读取，但发送未成功，可重新分享链接重试："
                        if stage == "send"
                        else "没能打开这条链接的内容，先附上原链接："
                    )
                    await self.try_send(
                        self.ctx.send.text,
                        f"{explanation}\n{public_url(target.url)}",
                        chat.stream_id,
                    )
            finally:
                if claimed is not None:
                    self.router.release(scope, claimed)
        if failed and not succeeded:
            self.router.release_session(session, stamp)
        expected = sum(self.card_target(target) for target in targets)
        if output and expected and skipped == expected:
            await self.try_send(
                self.ctx.send.text,
                "这条链接刚才已经解析过啦，往上翻一下就能看到卡片。",
                chat.stream_id,
            )

    async def try_send(self, operation, *args, **kwargs):
        try:
            async with asyncio.timeout(30):
                kind = "text" if getattr(operation, "__name__", "") == "text" else "image"
                return sent(
                    await service_output(self.ctx, operation, *args, kind=kind, **NO_HISTORY, **kwargs)
                )
        except Exception:
            return False

    async def card_content(self, doc):
        bot = self.config.bot
        gh_kind = doc.metadata.get("kind", "") if doc.platform == "github" else ""
        is_code_file = doc.platform == "github" and gh_kind == "file"
        repository_home = doc.platform == "github" and (
            gh_kind == "repo" or len(urlsplit(doc.url).path.strip("/").split("/")) == 2
        )
        threshold = bot.floor_summary_threshold if doc.floor_target else bot.card_summary_threshold
        foreign = (not is_code_file) and language(doc.text) not in {"zh", "unknown"}
        long = (not doc.is_list) and (is_code_file or effective_length(doc.text) > threshold)
        translation = ""
        summary_text = doc.text
        summary_is_ai = False
        body_truncated = False

        if long and bot.translate and foreign and not repository_home and not is_code_file:
            body_source, body_truncated = truncate_to_units(doc.text, CARD_BODY_TRUNCATE_UNITS)
            (summary_text, summary_is_ai), translation = await asyncio.gather(
                summarize_result(self, doc, threshold, translate=True),
                translate_text(self, doc.doc_id, body_source, markdown=(doc.platform == "github")),
            )
        elif long:
            summary_text, summary_is_ai = await summarize_result(
                self, doc, threshold, translate=bot.translate or foreign, force=is_code_file
            )
        elif bot.translate and foreign:
            quote_data = doc.metadata.get("quote") if isinstance(doc.metadata.get("quote"), dict) else None
            target_text = (
                str(doc.metadata["main_text"]) if (quote_data and doc.metadata.get("main_text")) else doc.text
            )
            translation = doc.metadata.get("translation_zh") or await translate_text(
                self, doc.doc_id, target_text, markdown=(doc.platform == "github")
            )
        return summary_text, summary_is_ai, translation, long, body_truncated

    async def send_doc(self, doc, stream_id) -> bool:
        bot = self.config.bot
        video_ai = (
            doc.metadata.get("video_ai_summary")
            if (doc.platform == "bilibili" and bot.show_video_ai_summary)
            else None
        )
        transcript_source = doc.metadata.get("transcript_source")
        if video_ai:
            ai_parts = []
            if video_ai.get("summary"):
                ai_parts.append(str(video_ai["summary"]))
            if video_ai.get("outline"):
                ai_parts.append(
                    "\n".join(f"[{item['time']}] {item['text']}" for item in video_ai["outline"][:12])
                )
            text = "\n\n".join(ai_parts) or doc.text
            summary_is_ai, translation, long, body_truncated = False, "", False, False
        else:
            text, summary_is_ai, translation, long, body_truncated = await self.card_content(doc)
        gh_kind = doc.metadata.get("kind", "") if doc.platform == "github" else ""
        is_code_file = doc.platform == "github" and gh_kind == "file"
        repository_home = doc.platform == "github" and (
            gh_kind == "repo" or len(urlsplit(doc.url).path.strip("/").split("/")) == 2
        )
        archetype = resolve_content_kind(doc)
        social_gallery = is_social_gallery(doc)
        inline = {block.url for block in doc.blocks if block.kind == "image"} if not social_gallery else set()
        avatar_bytes = b""
        avatar_url = str(doc.metadata.get("author_avatar") or "")
        if avatar_url.startswith(("http://", "https://")) and hasattr(self, "media") and self.media:
            try:
                avatar_bytes, _ = await self.media.image(
                    doc.platform, avatar_url, doc.url, maximum=(160, 160)
                )
            except (SourceError, OSError, TimeoutError):
                avatar_bytes = b""
        pictures = {}
        for item in doc.media:
            if item.kind != "image" or item.url in pictures:
                continue
            try:
                pictures[item.url] = await self.media.image(doc.platform, item.url, doc.url)
            except (SourceError, OSError, TimeoutError):
                continue
        cover = next(iter(pictures), None)
        total_pics = len(pictures)
        text_kind = "markdown" if doc.platform == "github" else "text"
        body = []
        for block in doc.blocks:
            if block.kind == "text" and block.text:
                body.append(CardBlock(text=block.text, kind=text_kind))
            elif block.url in inline and block.url in pictures:
                raw, (_, height) = pictures[block.url]
                body.append(CardBlock(image=raw, height=height, kind="image"))
        if not body and doc.text and not is_code_file:
            if doc.platform == "github":
                body = [CardBlock(text=doc.text, kind="markdown")]
            else:
                body = [CardBlock(text=part) for part in doc.text.split("\n\n")]

        duration_label = format_duration(doc.metadata.get("duration") or doc.metadata.get("video_duration"))
        quote_data = doc.metadata.get("quote") if isinstance(doc.metadata.get("quote"), dict) else None
        has_translation = bool(translation and translation != doc.text)

        if video_ai:
            main = [CardBlock(text=text, kind="bili_ai", title="AI 视频总结")]
            desc = doc.metadata.get("description")
            if desc:
                main.append(CardBlock(text=str(desc)[:400], kind="desc"))
        elif is_code_file:
            main = []
            if summary_is_ai:
                main.append(CardBlock(text=text, kind="summary", title="AI 摘要"))
            snippet, start_line, highlight, code_faded = _prepare_code_snippet(doc)
            if snippet:
                main.append(
                    CardBlock(
                        text=snippet,
                        kind="code",
                        lang=str(doc.metadata.get("file_lang") or ""),
                        start_line=start_line,
                        highlight_lines=highlight,
                        faded=code_faded,
                        title=str(doc.metadata.get("file_path") or doc.title or ""),
                    )
                )
        elif long:
            if doc.platform == "bilibili" and transcript_source == "subtitle":
                main = [CardBlock(text=text, kind="callout", title="字幕提炼要点")]
                if desc := doc.metadata.get("description"):
                    main.append(CardBlock(text=str(desc)[:400], kind="desc"))
            elif repository_home:
                if summary_is_ai:
                    main = [CardBlock(text=text, kind="summary", title="AI 摘要")]
                else:
                    main, _ = _truncate_body_blocks(body, CARD_BODY_TRUNCATE_UNITS)
            else:
                main = [CardBlock(text=text, kind="summary", title="AI 摘要")] if summary_is_ai else []
                if has_translation:
                    main.append(
                        CardBlock(
                            text=translation,
                            kind="translation",
                            title="AI 翻译",
                            faded=body_truncated,
                            as_markdown=(doc.platform == "github"),
                        )
                    )
                else:
                    clipped_body, _ = _truncate_body_blocks(body, CARD_BODY_TRUNCATE_UNITS)
                    main.extend(clipped_body)
        elif quote_data and doc.metadata.get("main_text"):
            q_author = str(quote_data.get("author") or "")
            q_handle = f"@{quote_data['handle']}" if quote_data.get("handle") else ""
            q_title = " · ".join(filter(None, [str(quote_data.get("kind") or "引用"), q_author, q_handle]))
            lead_block = (
                CardBlock(text=translation, kind="translation", title="AI 翻译")
                if has_translation
                else CardBlock(text=str(doc.metadata["main_text"]))
            )
            main = [
                lead_block,
                CardBlock(
                    text=str(quote_data.get("text") or ""),
                    kind="quote",
                    title=q_title,
                ),
            ]
        elif archetype == "video":
            main = [CardBlock(text=b.text, kind="desc") if not b.image else b for b in body]
            if has_translation:
                main.append(CardBlock(text=translation, kind="translation", title="AI 翻译"))
        elif has_translation:
            image_blocks = [b for b in body if b.image]
            main = [
                CardBlock(
                    text=translation,
                    kind="translation",
                    title="AI 翻译",
                    as_markdown=(doc.platform == "github"),
                ),
                *image_blocks,
            ]
        else:
            main = list(body)

        if archetype == "video" and cover:
            raw, (_, height) = pictures[cover]
            main.insert(0, CardBlock(image=raw, height=height, kind="image", duration=duration_label))
        elif archetype == "gallery" and cover:
            raw, (_, height) = pictures[cover]
            main.insert(
                0,
                CardBlock(image=raw, height=height, kind="image", is_hero=True, total_images=total_pics),
            )
        elif archetype == "social_feed" and pictures:
            main.append(
                CardBlock(
                    images=tuple(raw for raw, _ in list(pictures.values())[:9]),
                    kind="media_grid",
                    total_images=total_pics,
                )
            )
        elif cover and (long or cover not in inline):
            raw, (_, height) = pictures[cover]
            main.append(CardBlock(image=raw, height=height, kind="image"))

        if doc.comments and not doc.floor_target:
            comments_payload = []
            for comment in doc.comments[:5]:
                cmt_avatar = b""
                av_url = str(getattr(comment, "avatar", "") or "")
                if av_url.startswith(("http://", "https://")) and hasattr(self, "media") and self.media:
                    try:
                        cmt_avatar, _ = await self.media.image(
                            doc.platform, av_url, doc.url, maximum=(100, 100)
                        )
                    except (SourceError, OSError, TimeoutError):
                        cmt_avatar = b""
                comments_payload.append(
                    {
                        "author": comment.author,
                        "text": comment.text[:300],
                        "likes": comment.likes,
                        "avatar_bytes": cmt_avatar,
                        "created_at": getattr(comment, "created_at", ""),
                        "badge": getattr(comment, "badge", ""),
                        "ip_location": getattr(comment, "ip_location", ""),
                    }
                )
            main.append(
                CardBlock(
                    text="\n\n".join(f"{comment.author} · {comment.text[:300]}" for comment in doc.comments),
                    comments=tuple(comments_payload),
                    kind="comments",
                    title="精选评论",
                )
            )
        title = "内容概要" if (long or video_ai) else "深读"
        primary = await render_cards(
            self, doc, main, title, bot.max_pages, single_long=bot.long_image, avatar=avatar_bytes
        )
        originals = (
            await render_cards(
                self, doc, body, "完整正文", bot.max_pages, single_long=bot.long_image, avatar=avatar_bytes
            )
            if long
            and not bot.long_image
            and bot.forward_full_text
            and not repository_home
            and not is_code_file
            else []
        )
        raw_images = (
            [raw for raw, _ in list(pictures.values())[: bot.max_send_images]]
            if social_gallery and bot.max_send_images > 0
            else []
        )
        assets = [*originals, *raw_images]
        caption = "\n".join(filter(None, [doc.title, doc.author, text[:900], public_url(doc.url)]))
        delivered = False
        if not primary:
            segments = [{"type": "text", "content": caption}]
            if cover:
                segments.append({"type": "image", "content": encoded(pictures[cover][0])})
            delivered = await self.try_send(self.ctx.send.hybrid, segments, stream_id)
            if not delivered:
                delivered = await self.try_send(self.ctx.send.text, caption, stream_id)
            if not delivered:
                return False
        elif bot.layout != "all_forward":
            direct = primary if bot.layout == "all_direct" else primary[:1]
            for index, page in enumerate(direct):
                if not await self.try_send(self.ctx.send.image, encoded(page), stream_id):
                    if index == 0:
                        delivered = await self.try_send(self.ctx.send.text, caption, stream_id)
                        if delivered and hasattr(self, "router"):
                            self.router.record_sent(stream_id, doc.doc_id)
                    return delivered
                delivered = True
                if hasattr(self, "router"):
                    self.router.record_sent(stream_id, doc.doc_id)
        if delivered and hasattr(self, "router"):
            # Commit the primary receipt before optional attachments or videos can fail.
            self.router.record_sent(stream_id, doc.doc_id)
        if bot.layout == "all_direct":
            for raw in assets:
                await self.try_send(self.ctx.send.image, encoded(raw), stream_id)
        else:
            forwarded = [*(primary if bot.layout == "all_forward" else primary[1:]), *assets]
            nodes = [
                {"nickname": "麦麦深读", "segments": [{"type": "image", "content": encoded(raw)}]}
                for raw in forwarded
            ]
            if nodes:
                if bot.layout == "all_forward":
                    nodes[0]["segments"].append({"type": "text", "content": public_url(doc.url)})
                forwarded_ok = await self.try_send(self.ctx.send.forward, nodes, stream_id)
                if bot.layout == "all_forward" and primary:
                    delivered = forwarded_ok or await self.try_send(
                        self.ctx.send.image, encoded(primary[0]), stream_id
                    )
        if delivered and hasattr(self, "router"):
            self.router.record_sent(stream_id, doc.doc_id)
        if delivered:
            try:
                await self.send_video(doc, stream_id, cover, pictures)
            except Exception:
                pass
        return delivered

    async def send_video(self, doc, stream_id, cover, pictures):
        bot = self.config.bot
        item = next((item for item in doc.media if item.kind == "video"), None)
        if not bot.video or not item:
            return
        try:
            raw = await self.media.video(
                doc.platform, item.url, doc.url, bot.video_megabytes * 1024 * 1024, bot.video_seconds
            )
            if await self.try_send(
                self.ctx.send.custom, "dict", {"type": "video", "binary_data_base64": encoded(raw)}, stream_id
            ):
                return
        except (SourceError, OSError, TimeoutError):
            pass
        segments = [{"type": "text", "content": public_url(doc.url)}]
        if cover:
            segments.append({"type": "image", "content": encoded(pictures[cover][0])})
        await self.try_send(self.ctx.send.hybrid, segments, stream_id)

    async def ingest_shared(self, doc, chat, timestamp):
        if not self.config.insights_enabled or not chat.user_id or not chat.group_id:
            return
        try:
            shared_at = datetime.fromtimestamp(float(timestamp), UTC).isoformat()
        except (TypeError, ValueError, OSError, OverflowError):
            shared_at = datetime.now(UTC).isoformat()
        payload = dict(
            origin_kind="group_shared_link",
            source_group=chat.anchor,
            shared_by={"user_id": chat.user_id, "nickname": chat.nickname[:120]},
            origin_platform=doc.platform,
            author=doc.author[:120],
            title=doc.title,
            summary=(doc.summary or doc.text)[:1000],
            url=public_url(doc.canonical_url),
            shared_at=shared_at,
        )
        key = f"{chat.anchor}:{doc.doc_id}:{chat.user_id}"
        outcome = await self.ingest_outcome(payload)
        if self.ingest_outbox is None or outcome == "absent":
            return
        pending = self.pending_ingest()
        if outcome == "retry":
            now = time.time()
            previous = self.prune_ingest_outbox(now).get(key, {})
            pending[key] = {
                "attempts": 0,
                "retry_at": now + 60,
                "expires_at": now + INGEST_TTL,
                **previous,
                "payload": payload,
            }
            self.prune_ingest_outbox(now)
        elif pending.pop(key, None) is None:
            return
        try:
            await self.ingest_outbox.commit()
        except OSError:
            self.ctx.logger.warning("见闻待发记录暂时无法写盘，下轮重试")

    async def ingest_outcome(self, payload):
        try:
            response = await confirmed_api(
                self.ctx, "zeyr.mai-insights.ingest_shared_link", require_data=True, **payload
            )
            return "absent" if response is None else "done"
        except (PeerRejected, PermissionError):
            return "done"
        except (OSError, RuntimeError):
            return "retry"
        except Exception as exc:
            if getattr(exc, "code", None) in RETRYABLE_RPC_CODES:
                return "retry"
            self.ctx.logger.warning("见闻投递已跳过，原因 %s", type(exc).__name__)
            return "done"

    def pending_ingest(self):
        pending = self.ingest_outbox.data.get("pending")
        if not isinstance(pending, dict):
            pending = self.ingest_outbox.data["pending"] = {}
            self.ingest_outbox.mark_dirty()
        return pending

    def prune_ingest_outbox(self, now):
        pending = self.pending_ingest()
        for key, row in list(pending.items()):
            if not (
                self.config.enabled
                and self.config.insights_enabled
                and isinstance(row, dict)
                and isinstance(row.get("payload"), dict)
                and (self.config.insights_web_enabled or row["payload"].get("origin_platform") != "generic")
                and type(row.get("attempts")) is int
                and 0 <= row["attempts"] < INGEST_MAX_RETRIES
                and valid_timestamp(row.get("retry_at"))
                and valid_timestamp(row.get("expires_at", now + INGEST_TTL))
                and row.get("expires_at", now + INGEST_TTL) > now
            ):
                del pending[key]
                self.ingest_outbox.mark_dirty()
            elif "expires_at" not in row:
                row["expires_at"] = now + INGEST_TTL
                self.ingest_outbox.mark_dirty()
        if len(pending) > INGEST_CAPACITY:
            oldest = sorted(pending, key=lambda key: pending[key]["expires_at"])
            for key in oldest[:-INGEST_CAPACITY]:
                del pending[key]
            self.ingest_outbox.mark_dirty()
        return pending

    async def retry_ingest(self, payload):
        try:
            platform, kind, group_id = anchor(payload["source_group"])
            user_id = payload["shared_by"]["user_id"]
        except (AttributeError, KeyError, TypeError, ValueError):
            return "done"
        if kind != "group" or not isinstance(user_id, str) or not user_id:
            return "done"
        if not await self.target_in_scope(platform, group_id, user_id):
            return "done"
        if payload.get("origin_platform") == "generic":
            allowed = await self.peer_allows(
                "zeyr.better-search.can_fetch", platform=platform, group_id=group_id, user_id=user_id
            )
            if allowed is None:
                return "retry"
            if not allowed:
                return "done"
        return await self.ingest_outcome(payload)

    async def flush_ingest_outbox(self):
        now = time.time()
        pending = self.prune_ingest_outbox(now)
        due = [(key, row) for key, row in pending.items() if row["retry_at"] <= now]
        for key, row in due[:INGEST_BATCH]:
            if pending.get(key) is not row:
                continue
            outcome = await self.retry_ingest(row["payload"])
            if pending.get(key) is not row:
                continue
            del pending[key]
            row["attempts"] += 1
            if outcome != "done" and row["attempts"] < INGEST_MAX_RETRIES:
                row["retry_at"] = time.time() + min(3600, 30 * 2 ** row["attempts"])
                pending[key] = row
            self.ingest_outbox.mark_dirty()
        await self.ingest_outbox.flush()
