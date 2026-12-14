from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

from .public_network import pinned_request, pinned_url, public_proxy

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
API_USER_AGENT = "Mozilla/5.0 (compatible; MaiBot Deep Extract)"
MOBILE_USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)


class SourceError(RuntimeError):
    def __init__(self, code, *, attempts=()):
        super().__init__(code)
        self.attempts = tuple(attempts)


def failure_code(exc: Exception) -> str:
    """Diagnostic codes never contain upstream response bodies, URLs or credentials."""
    if isinstance(exc, RuntimeError) and str(exc) == "source_circuit_open":
        return "source_circuit_open"
    if isinstance(exc, SourceError):
        code = str(exc)
        known = {
            "address_denied",
            "url_denied",
            "redirect_denied",
            "redirect_downgrade",
            "redirect_limit",
            "response_too_large",
            "invalid_json",
            "invalid_sidecar_response",
            "invalid_image",
            "invalid_bilibili_id",
            "image_dimensions",
            "video_duration_limit",
            "bilibili_rejected",
            "bilibili_signing_unavailable",
            "external_not_configured",
            "plugin_disabled",
            "platform_disabled",
            "unsupported_link",
            "repository_not_public",
            "floor_unavailable",
            "shortlink_unresolved",
            "content_unavailable",
            "content_removed",
            "verification_required",
            "login_required",
            "javascript_required",
            "delivery_failed",
            "source_unavailable",
            "unsupported_bilibili_mirror_path",
            "unsupported_coolapk_path",
            "unsupported_douyin_path",
            "unsupported_github_path",
            "unsupported_x_path",
        }
        if code in known or re.fullmatch(r"upstream_(?:[1-5][0-9]{2}|network|timeout)", code):
            return code
        return "source_error"
    if isinstance(exc, TimeoutError):
        return "upstream_timeout"
    if isinstance(exc, OSError):
        return "upstream_network"
    return "parse_error"


@dataclass(slots=True)
class Payload:
    url: str
    body: bytes
    content_type: str

    def json(self):
        try:
            return json.loads(self.body)
        except (ValueError, UnicodeError) as exc:
            raise SourceError("invalid_json") from exc


def select_proxy(url: str, proxy_mode: str, proxy_url: str) -> str | None:
    if proxy_mode == "proxy_url":
        return proxy_url or None
    return public_proxy(url) if proxy_mode == "env" else None


async def public_address(host: str, port: int) -> str:
    authority = f"[{host}]" if ":" in host else host
    try:
        pinned, _, _ = await pinned_url(f"https://{authority}:{port}")
    except ValueError as exc:
        raise SourceError("address_denied") from exc
    return urlsplit(pinned).hostname


class Network:
    def __init__(
        self,
        router,
        *,
        timeout: float = 12,
        proxy_mode: str = "env",
        proxy_url: str = "",
    ):
        self.router = router
        self.timeout = timeout
        self.proxy_mode = proxy_mode
        self.proxy_url = proxy_url

    def client(self):
        return httpx.AsyncClient(
            trust_env=False, timeout=self.timeout, limits=httpx.Limits(max_keepalive_connections=0)
        )

    def _proxy_client(self, proxy: str):
        return httpx.AsyncClient(
            proxy=proxy,
            trust_env=False,
            timeout=self.timeout,
            limits=httpx.Limits(max_keepalive_connections=0),
        )

    async def fetch(
        self,
        platform: str,
        url: str,
        *,
        headers=None,
        allowed=None,
        limit=4_000_000,
        resolve_only=False,
        method="GET",
        payload=None,
        private=False,
    ) -> Payload:
        async with asyncio.timeout(self.timeout):
            current = httpx.URL(url)
            original = current.netloc
            user_agent = API_USER_AGENT if platform in {"github", "x_twitter"} else BROWSER_USER_AGENT
            for hop in range(5):
                port = current.port or (443 if current.scheme == "https" else 80)
                if (
                    current.scheme not in {"http", "https"}
                    or not current.host
                    or current.userinfo
                    or (not private and port not in {80, 443})
                    or (allowed and not allowed(current.host))
                ):
                    raise SourceError("url_denied")
                if current.scheme == "http" and httpx.URL(url).scheme == "https":
                    raise SourceError("redirect_downgrade")
                if resolve_only and hop and current.host != httpx.URL(url).host:
                    return Payload(str(current), b"", "")
                await self.router.pace(platform)
                proxy = None if private else select_proxy(str(current), self.proxy_mode, self.proxy_url)
                address = current.host if private else await public_address(current.host, port)
                request_url = current.copy_with(host=address)
                request_headers, extensions = pinned_request(current.netloc.decode(), current.host, proxy)
                client_cm = self._proxy_client(proxy) if proxy else self.client()
                request_headers["User-Agent"] = user_agent
                if current.netloc == original and current.scheme == httpx.URL(url).scheme:
                    request_headers.update(headers or {})
                try:
                    async with client_cm as client:
                        client.cookies.clear()
                        async with client.stream(
                            method,
                            request_url,
                            headers=request_headers,
                            json=payload,
                            extensions=extensions,
                        ) as response:
                            if response.status_code in {301, 302, 303, 307, 308}:
                                location = response.headers.get("location")
                                if not location or method != "GET" or private:
                                    raise SourceError("redirect_denied")
                                current = httpx.URL(urljoin(str(current), location))
                                continue
                            response.raise_for_status()
                            if resolve_only:
                                return Payload(str(current), b"", "")
                            chunks = bytearray()
                            async for chunk in response.aiter_bytes(chunk_size=65536):
                                if len(chunks) + len(chunk) > limit:
                                    raise SourceError("response_too_large")
                                chunks.extend(chunk)
                            return Payload(
                                str(current), bytes(chunks), response.headers.get("content-type", "")
                            )
                except httpx.HTTPError as exc:
                    status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else "network"
                    raise SourceError(f"upstream_{status}") from exc
            raise SourceError("redirect_limit")


SENSITIVE_QUERY = {
    "xsec_token",
    "xsec_source",
    "token",
    "access_token",
    "auth_key",
    "signature",
    "sign",
    "key",
}


def public_url(url: str) -> str:
    from urllib.parse import parse_qsl, urlencode, urlunsplit

    try:
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
            return ""
    except (TypeError, ValueError):
        return ""
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in SENSITIVE_QUERY
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
