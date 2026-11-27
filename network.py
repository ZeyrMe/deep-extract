from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
API_USER_AGENT = "Mozilla/5.0 (compatible; MaiBot Deep Extract)"


class SourceError(RuntimeError):
    pass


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


async def public_address(host: str, port: int) -> str:
    records = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(record[4][0]) for record in records]
    if not addresses or any(not address.is_global or address.is_multicast for address in addresses):
        raise SourceError("address_denied")
    return str(next((address for address in addresses if address.version == 4), addresses[0]))


class Network:
    def __init__(self, router, *, timeout: float = 12):
        self.router = router
        self.timeout = timeout

    def client(self):
        return httpx.AsyncClient(
            trust_env=False, timeout=self.timeout, limits=httpx.Limits(max_keepalive_connections=0)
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
        async with asyncio.timeout(self.timeout), self.client() as client:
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
                address = current.host if private else await public_address(current.host, port)
                request_url = current.copy_with(host=address)
                request_headers = {
                    "User-Agent": user_agent,
                    "Host": current.netloc.decode(),
                }
                if current.netloc == original and current.scheme == httpx.URL(url).scheme:
                    request_headers.update(headers or {})
                try:
                    client.cookies.clear()
                    async with client.stream(
                        method,
                        request_url,
                        headers=request_headers,
                        json=payload,
                        extensions={"sni_hostname": current.host},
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
                        return Payload(str(current), bytes(chunks), response.headers.get("content-type", ""))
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
    query = [(key, value) for key, value in parse_qsl(parts.query) if key.lower() not in SENSITIVE_QUERY]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
