"""Only GET public HTTP(S) resources. Validate the actual addresses used to connect."""

import ipaddress
import json
import os
import re
import socket
import ssl
import zlib
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit

import aiohttp
import certifi
from aiohttp.resolver import ThreadedResolver
from yarl import URL

TLS = ssl.create_default_context(cafile=certifi.where())
MAX_BYTES = 4_000_000
FAKE = ipaddress.ip_network("198.18.0.0/15")
X_HOSTS = {
    p + d for p in ("", "www.", "mobile.", "m.") for d in ("twitter.com", "x.com")
}


class Rejected(ValueError):
    pass


class FetchError(Exception):
    pass


def public_ip(addr):
    ip = ipaddress.ip_address(addr)
    if not ip.is_global or ip.is_multicast or getattr(ip, "scope_id", None):
        return False
    if ip.version == 6:
        return (
            ip in ipaddress.ip_network("2000::/3")
            and not ip.sixtofour
            and not ip.teredo
            and ip.ipv4_mapped is None
        )
    return True


def check_url(value):
    if (
        not isinstance(value, str)
        or len(value) > 4096
        or re.search(r'[\x00-\x20\x7f\\<>"`]', value)
    ):
        raise Rejected("链接格式无效")
    try:
        u = urlsplit(value)
        host = (u.hostname or "").encode("idna").decode().lower().rstrip(".")
        if (
            not host
            or u.scheme not in ("http", "https")
            or u.username is not None
            or u.port not in (None, 443 if u.scheme == "https" else 80)
            or "%" in host
        ):
            raise Rejected("仅接受无凭据、标准端口的 HTTP(S) 链接")
        if any(
            key.lower()
            in {
                "access_token",
                "id_token",
                "auth_token",
                "token",
                "password",
                "api_key",
                "apikey",
                "session",
                "sessionid",
                "x-amz-signature",
                "authorization",
                "cookie",
            }
            for key, _ in parse_qsl(u.query)
        ):
            raise Rejected("请移除链接中的私人凭据")
        try:
            addr = ipaddress.ip_address(host)
        except ValueError:
            if (
                len(host) > 253
                or "." not in host
                or host.endswith(
                    (
                        ".local",
                        ".localhost",
                        ".internal",
                        ".home",
                        ".lan",
                        ".onion",
                        ".arpa",
                        ".invalid",
                    )
                )
                or not re.search(r"\.[a-z][a-z0-9-]*$", host)
                or any(
                    not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", h)
                    for h in host.split(".")
                )
            ):
                raise Rejected("需要公网域名")
        else:
            if not public_ip(addr):
                raise Rejected("不允许本地或保留地址")
            host = f"[{addr}]" if addr.version == 6 else str(addr)
        return str(URL(urlunsplit((u.scheme, host, u.path or "/", u.query, ""))))
    except (ValueError, UnicodeError) as exc:
        raise Rejected("请输入有效的公网 HTTP(S) 链接") from exc


def canonicalize(value):
    safe = check_url(value.strip())
    u = urlsplit(safe)
    if u.hostname in X_HOSTS:
        if not u.path.startswith("/i/article/"):
            u = u._replace(
                path=re.sub(
                    r"^/([a-zA-Z0-9_]{1,15})/article/(\d+)/?$", r"/\1/status/\2", u.path
                )
            )
        m = re.fullmatch(
            r"/(?:([A-Za-z0-9_]{1,15})/status(?:es)?|i/web/status|i/article)/(\d{1,20})(?:/(?:video|photo)/\d+)?/?",
            u.path,
        )
        if not m:
            raise Rejected("请分享具体的 X 帖子或文章链接")
        slug = (
            "i/article"
            if u.path.startswith("/i/article/")
            else f"{(m[1] or 'i').lower()}/status"
        )
        return f"https://x.com/{slug}/{m[2]}"
    return safe


async def resolve_synthetic(host):
    # Some Mac network clients synthesize benchmark addresses. Never connect to one.
    if os.getenv("RB_DOH", "1") != "1":
        raise Rejected("本机 DNS 返回了保留地址")
    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=3), trust_env=False, auto_decompress=False
    ) as session:
        async with session.get(
            "https://1.1.1.1/dns-query",
            ssl=TLS,
            allow_redirects=False,
            headers={"Accept": "application/dns-json", "Accept-Encoding": "identity"},
            params={"name": host, "type": "A"},
        ) as r:
            if r.status != 200:
                raise FetchError("无法确认公网 DNS")
            raw = b""
            async for chunk in r.content.iter_chunked(4096):
                raw += chunk
                if len(raw) > 32768:
                    raise Rejected("DNS 响应过大")
            return [
                a["data"] for a in json.loads(raw).get("Answer", []) if a["type"] == 1
            ]


class PublicResolver(ThreadedResolver):
    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        rows = await super().resolve(host, port, family)
        if rows and all(ipaddress.ip_address(r["host"]) in FAKE for r in rows):
            rows = [
                dict(
                    rows[0],
                    host=str(ipaddress.IPv4Address(addr)),
                    family=socket.AF_INET,
                )
                for addr in await resolve_synthetic(host)
            ]
        if not rows or any(not public_ip(row["host"]) for row in rows):
            raise Rejected("域名未解析到公网地址")
        return rows


async def limited_body(r, limit):
    if (r.content_length or 0) > limit:
        raise Rejected("下载超过大小限制")
    enc = r.headers.get("Content-Encoding", "identity").lower()
    if enc not in ("gzip", "identity", ""):
        raise Rejected("不支持的压缩格式")
    inflater = zlib.decompressobj(31) if enc == "gzip" else None
    out = bytearray()
    received = 0
    async for block in r.content.iter_chunked(32768):
        received += len(block)
        if received > limit:
            raise Rejected("下载超过大小限制")
        out.extend(
            inflater.decompress(block, limit + 1 - len(out)) if inflater else block
        )
        if len(out) > limit:
            raise Rejected("解压后正文过大")
    if inflater and (not inflater.eof or inflater.unused_data):
        raise FetchError("压缩响应不完整")
    return bytes(out)


async def fetch(url, *, image=False):
    url = check_url(url)
    connector = aiohttp.TCPConnector(
        ssl=TLS, resolver=PublicResolver(), use_dns_cache=False
    )
    async with aiohttp.ClientSession(
        connector=connector,
        trust_env=False,
        cookie_jar=aiohttp.DummyCookieJar(),
        auto_decompress=False,
        timeout=aiohttp.ClientTimeout(total=9, connect=5),
        headers={"Accept-Encoding": "gzip", "User-Agent": "AI-ReadBridge/0.2.0"},
    ) as client:
        for hop in range(4):
            if image and urlsplit(url).hostname != "pbs.twimg.com":
                raise Rejected("只可附带 X 原图")
            async with client.get(url, allow_redirects=False) as r:
                if r.status in (301, 302, 303, 307, 308):
                    nxt = check_url(urljoin(url, r.headers.get("Location", "")))
                    if url.startswith("https:") and not nxt.startswith("https:"):
                        raise Rejected("拒绝降级跳转")
                    url = nxt
                    continue
                if r.status != 200:
                    raise FetchError(f"HTTP {r.status}")
                types = (
                    ("image/png", "image/jpeg", "image/webp", "image/gif")
                    if image
                    else (
                        "text/html",
                        "text/plain",
                        "application/xhtml+xml",
                        "application/json",
                        "text/json",
                    )
                )
                if r.content_type not in types:
                    raise Rejected("不支持的资源类型")
                body = await limited_body(r, MAX_BYTES if not image else 6_000_000)
                if image:
                    signatures = {
                        "image/png": b"\x89PNG\r\n\x1a\n",
                        "image/jpeg": b"\xff\xd8\xff",
                        "image/webp": b"RIFF",
                        "image/gif": b"GIF8",
                    }
                    if not body.startswith(signatures[r.content_type]):
                        raise Rejected("图片类型不匹配")
                    return body, r.content_type
                try:
                    return body.decode(r.charset or "utf-8", "replace")
                except LookupError:
                    return body.decode("utf-8", "replace")
        raise Rejected("重定向次数过多")
