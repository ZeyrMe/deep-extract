from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Literal

from maibot_sdk import Field, PluginConfigBase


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
            str(message.get("platform") or chat.get("platform") or info.get("platform") or ""),
            str(group.get("group_id") or chat.get("group_id") or ""),
            str(user.get("user_id") or chat.get("user_id") or ""),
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
    api_timeout_seconds: float = Field(1.5, ge=0.2, le=5)


async def optional_api(ctx, name, **kwargs):
    try:
        async with asyncio.timeout(2):
            if await ctx.api.get(name, version="1"):
                result = await ctx.api.call(name, version="1", **kwargs)
                if isinstance(result, dict) and result.get("success", True):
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
            return scope.mode == "all" and not scope.exclude
        if not chat.group_id and not scope.allow_private:
            return False
        key = chat.group_id or chat.user_id
        alternatives = {key, chat.anchor, f"{chat.platform}:{'group' if chat.group_id else 'private'}:{key}"}
        allowed = scope.groups if chat.group_id else scope.privates
        allowed = [*allowed, *scope.users]
        if alternatives.intersection(scope.exclude):
            return False
        allow = bool(alternatives.intersection(allowed))
        for ref in [*scope.groups, *scope.privates, *scope.users, *scope.exclude]:
            if not ref.startswith("@"):
                continue
            data = await self.reference(ref)
            if not isinstance(data, dict) or data.get("resolved") is not True:
                if ref in scope.exclude:
                    return False
                continue
            members = (data.get("groups") or []) if chat.group_id else (data.get("privates") or [])
            members = [*members, *(data.get("users") or [])]
            if alternatives.intersection(str(member) for member in members):
                if ref in scope.exclude:
                    return False
                allow = True
        return scope.mode != "whitelist" or allow
