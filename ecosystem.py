from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Literal

from maibot_sdk import Field, PluginConfigBase
from pydantic import field_validator


def anchor(value, kind):
    fields = value.strip().split(":")
    if len(fields) == 1:
        fields = ["qq", kind, fields[0]]
    elif len(fields) == 2:
        fields = ["qq", *fields]
    if len(fields) != 3 or fields[1] not in {"group", "private", "user"} or not all(fields):
        raise ValueError("请填写群号、账号或 平台:类型:标识")
    return tuple(fields)


@dataclass(frozen=True, slots=True)
class ChatIdentity:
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


class ScopeConfig(PluginConfigBase):
    mode: Literal["all", "whitelist", "blacklist"] = "all"
    groups: list[str] = Field(default_factory=list)
    privates: list[str] = Field(default_factory=list)
    users: list[str] = Field(default_factory=list)
    exclude: list[str] = Field(default_factory=list)
    allow_private: bool = True
    api_timeout_seconds: float = Field(0.4, ge=0.1, le=2)

    @field_validator("groups", "privates", "users", "exclude")
    @classmethod
    def valid_targets(cls, values, info):
        kind = {"groups": "group", "privates": "private", "users": "user", "exclude": "group"}[
            info.field_name
        ]
        for value in values:
            if value.startswith(("@set:", "@tag:")) and value.split(":", 1)[1].strip():
                continue
            anchor(value, kind)
        return list(dict.fromkeys(values))


async def optional_api(ctx, name, **kwargs):
    try:
        async with asyncio.timeout(2):
            if await ctx.api.get(name, version="1"):
                result = await ctx.api.call(name, version="1", **kwargs)
                while isinstance(result, dict) and "result" in result and "schema_version" not in result:
                    if result.get("success") is not True:
                        return None
                    result = result["result"]
                if isinstance(result, dict) and result.get("success", True) is True:
                    return result.get("data", result)
    except Exception:
        return None


class EcosystemMixin:
    def init_scope(self):
        self.routes = OrderedDict()
        self.references = OrderedDict()

    def remember(self, chat):
        if chat.stream_id and chat.anchor:
            self.routes[chat.stream_id] = chat
            self.routes.move_to_end(chat.stream_id)
            if len(self.routes) > 256:
                self.routes.popitem(last=False)

    async def reference(self, ref):
        cached = self.references.get(ref)
        if cached and time.monotonic() < cached[0]:
            return cached[1]
        data = await optional_api(self.ctx, "zeyr.mai-circle.resolve_scope_ref", ref=ref)
        self.references[ref] = (time.monotonic() + 60, data)
        if len(self.references) > 128:
            self.references.popitem(last=False)
        return data

    async def in_scope(self, chat):
        scope = self.config.scope
        if not chat.anchor:
            return scope.mode == "all" and scope.allow_private and not scope.exclude
        candidates = {tuple(chat.anchor.split(":", 2))}
        if chat.user_id:
            candidates.add((chat.platform, "user", chat.user_id))
        included, excluded = set(), set()
        refs = []
        for values, kind, destination in (
            (scope.exclude, "group", excluded),
            (scope.groups, "group", included),
            (scope.privates, "private", included),
            (scope.users, "user", included),
        ):
            for value in values:
                if value.startswith("@"):
                    refs.append((value, destination))
                else:
                    destination.add(anchor(value, kind))
        if candidates & excluded:
            return False
        try:
            async with asyncio.timeout(scope.api_timeout_seconds):
                for ref, destination in refs:
                    data = await self.reference(ref)
                    if not isinstance(data, dict) or data.get("resolved") is not True:
                        if destination is excluded or scope.mode == "blacklist":
                            return False
                        continue
                    for field, kind in (("groups", "group"), ("privates", "private"), ("users", "user")):
                        destination.update(anchor(member, kind) for member in data.get(field, []))
        except (TimeoutError, ValueError, TypeError):
            if any(destination is excluded for _, destination in refs) or scope.mode == "blacklist":
                return False
        hit = bool(candidates & included)
        if candidates & excluded or (scope.mode == "blacklist" and hit):
            return False
        if not chat.group_id and not scope.allow_private and not hit:
            return False
        return scope.mode != "whitelist" or hit
