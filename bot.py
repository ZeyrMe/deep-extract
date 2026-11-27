from __future__ import annotations

import asyncio
import base64
import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

from maibot_sdk import HookHandler
from maibot_sdk.types import HookOrder

from .detection import ID_RE, URL_RE
from .ecosystem import ChatIdentity, optional_api
from .network import SourceError, public_url
from .processors.language import language
from .processors.summarizer import summarize, transform
from .renderer.paginator import CardBlock
from .renderer.render import render_cards

CONTINUE = {"action": "continue"}
ABORT = {"action": "abort"}
NO_HISTORY = {"storage_message": False, "sync_to_maisaka_history": False, "return_details": True}


def encoded(data):
    return base64.b64encode(data).decode("ascii")


def sent(receipt):
    return receipt is True or isinstance(receipt, dict) and receipt.get("sent") is True


def share_message(message):
    text = str(message.get("processed_plain_text") or "")[:24000]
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
    remainder = ID_RE.sub("", URL_RE.sub("", text))
    simple_segments = message.get("raw_message") or []
    if isinstance(simple_segments, list):
        textual = [
            str(segment.get("data") or "")
            for segment in simple_segments
            if isinstance(segment, dict) and segment.get("type") == "text"
        ]
        if len(textual) == 1 and "链接: " in textual[0]:
            card_urls.append(textual[0].rsplit("链接: ", 1)[-1])
    return "\n".join([text, *card_urls]), bool(card_urls) or not re.search(r"\w", remainder)


class BotMixin:
    @HookHandler("chat.receive.after_process", order=HookOrder.EARLY)
    async def passive_extract(self, message=None, **kwargs):
        if not self.service or not self.config.enabled or not message or message.get("is_notify"):
            return CONTINUE
        chat = ChatIdentity.from_message(message)
        self.remember(chat)
        if chat.platform != "qq" or not chat.group_id or not chat.stream_id:
            return CONTINUE
        if not (self.config.bot.enabled or self.config.insights_enabled):
            return CONTINUE
        if any(message.get(flag) for flag in ("is_command", "is_mentioned", "is_at", "reply_to", "is_bot")):
            return CONTINUE
        if chat.account_id and chat.account_id == chat.user_id:
            return CONTINUE
        text, only_share = share_message(message)
        if text.lstrip().startswith(("/", "！", "!")):
            return CONTINUE
        targets = self.service.matches(text)[: self.config.limits.max_links]
        capacity = self.config.limits.max_parallel * 2
        if (
            not targets
            or (not only_share and not self.config.insights_enabled)
            or len(self.jobs) >= capacity
            or self.router.cooling(chat.stream_id)
            or not await self.in_scope(chat)
        ):
            return CONTINUE
        output = self.config.bot.enabled and only_share
        if output:
            observed = await optional_api(
                self.ctx,
                "zeyr.mai-insights.is_observation_group",
                platform=chat.platform,
                group_id=chat.group_id,
            )
            if isinstance(observed, dict) and observed.get("value") is True:
                output = False
        if output:
            try:
                async with asyncio.timeout(2):
                    opened = await self.ctx.chat.open_session(
                        "qq", "group", group_id=chat.group_id, account_id=chat.account_id, scope=chat.scope
                    )
                output = isinstance(opened, dict) and opened.get("stream_id") == chat.stream_id
            except Exception:
                output = False
        if not output and not self.config.insights_enabled:
            return CONTINUE
        targets = [target for target in targets if not self.router.seen(chat.stream_id, target.doc_id)]
        if not targets or len(self.jobs) >= capacity or self.router.cooling(chat.stream_id):
            return CONTINUE
        task = asyncio.create_task(self.process_share(targets, chat, output, message.get("timestamp")))
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)
        self.router.record_session(chat.stream_id)
        return ABORT if output else CONTINUE

    async def process_share(self, targets, chat, output, timestamp):
        canonical = set()
        skipped = 0
        for target in targets:
            try:
                resolved = await self.service.resolve(target)
                if resolved.doc_id in canonical or self.router.duplicate(chat.stream_id, resolved.doc_id):
                    skipped += 1
                    continue
                canonical.add(resolved.doc_id)
                doc = await self.service.get(resolved, resolved=True)
                await self.ingest_shared(doc, chat, timestamp)
                if output:
                    await self.send_doc(doc, chat.stream_id)
            except Exception as exc:
                if not isinstance(exc, (SourceError, OSError, TimeoutError)):
                    self.ctx.logger.warning("静默深读任务失败 (%s)", type(exc).__name__)
                if output:
                    await self.try_send(
                        self.ctx.send.text, f"暂时无法提取，原链接\n{public_url(target.url)}", chat.stream_id
                    )
        if output and skipped == len(targets):
            await self.try_send(self.ctx.send.text, "这条链接近期已解析。", chat.stream_id)

    async def try_send(self, operation, *args, **kwargs):
        try:
            async with asyncio.timeout(30):
                return sent(await operation(*args, **NO_HISTORY, **kwargs))
        except Exception:
            return False

    async def card_content(self, doc):
        bot = self.config.bot
        threshold = bot.floor_summary_threshold if doc.floor_target else bot.card_summary_threshold
        foreign = language(doc.text) not in {"zh", "unknown"}
        long = not doc.is_list and len(doc.text) > threshold
        translation = ""
        text = doc.text
        if long:
            text = await summarize(self, doc, threshold, translate=bot.translate and foreign)
        elif bot.translate and foreign:
            translation = doc.metadata.get("translation_zh") or await transform(
                self, doc.text, "将正文译成简体中文，保留专名与数字。", ""
            )
        return text, translation, long

    async def send_doc(self, doc, stream_id):
        bot = self.config.bot
        text, translation, long = await self.card_content(doc)
        repository_home = doc.platform == "github" and len(urlsplit(doc.url).path.strip("/").split("/")) == 2
        description = doc.metadata.get("description") if repository_home else None
        if long and description and not text.startswith(description):
            text = f"{description}\n\n{text}"
        inline = (
            {block.url for block in doc.blocks if block.kind == "image"}
            if not doc.metadata.get("social")
            else set()
        )
        pictures = {}
        for item in doc.media:
            if item.kind != "image" or item.url in pictures:
                continue
            try:
                pictures[item.url] = await self.media.image(doc.platform, item.url, doc.url)
            except (SourceError, OSError, TimeoutError):
                continue
        cover = next(iter(pictures), None)
        body = []
        for block in doc.blocks:
            if block.kind == "text" and block.text:
                body.append(CardBlock(text=block.text))
            elif block.url in inline and block.url in pictures:
                raw, (_, height) = pictures[block.url]
                body.append(CardBlock(image=raw, height=height))
        if not body and doc.text:
            body = [CardBlock(text=part) for part in doc.text.split("\n\n")]
        main = [CardBlock(text=text)] if long else list(body)
        if translation and translation != doc.text:
            main.append(CardBlock(text="简中译文\n" + translation))
        if cover and (long or cover not in inline):
            raw, (_, height) = pictures[cover]
            main.append(CardBlock(image=raw, height=height))
        if doc.comments and not doc.floor_target:
            main.append(
                CardBlock(
                    text="精选评论\n"
                    + "\n\n".join(f"{comment.author} · {comment.text[:300]}" for comment in doc.comments)
                )
            )
        title = "内容概要" if long else "深读"
        primary = await render_cards(self, doc, main, title, bot.max_pages)
        originals = (
            await render_cards(self, doc, body, "完整正文", bot.max_pages)
            if long and bot.forward_full_text and not repository_home
            else []
        )
        assets = [
            *originals,
            *(
                raw
                for url, (raw, _) in pictures.items()
                if url != cover and (not primary or url not in inline or (long and not originals))
            ),
        ]
        caption = "\n".join(filter(None, [doc.title, doc.author, text[:900], public_url(doc.url)]))
        if not primary:
            segments = [{"type": "text", "content": caption}]
            if cover:
                segments.append({"type": "image", "content": encoded(pictures[cover][0])})
            if not await self.try_send(self.ctx.send.hybrid, segments, stream_id):
                await self.try_send(self.ctx.send.text, caption, stream_id)
        elif bot.layout != "all_forward":
            direct = primary if bot.layout == "all_direct" else primary[:1]
            for index, page in enumerate(direct):
                if not await self.try_send(self.ctx.send.image, encoded(page), stream_id):
                    if index == 0:
                        await self.try_send(self.ctx.send.text, caption, stream_id)
                    return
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
                if (
                    not await self.try_send(self.ctx.send.forward, nodes, stream_id)
                    and bot.layout == "all_forward"
                    and primary
                ):
                    await self.try_send(self.ctx.send.image, encoded(primary[0]), stream_id)
        await self.send_video(doc, stream_id, cover, pictures)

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
        await optional_api(
            self.ctx,
            "zeyr.mai-insights.ingest_shared_link",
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
