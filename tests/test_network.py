"""Validate URL and response limits without sending traffic to external services."""

import asyncio
import gzip
import socket

import pytest

from readbridge import network as net


@pytest.mark.parametrize(
    "value,result",
    [
        (
            " https://mobile.twitter.com/Writer/status/123?s=21&t=value ",
            "https://x.com/writer/status/123",
        ),
        (
            "http://www.x.com/Writer/statuses/123/photo/2",
            "https://x.com/writer/status/123",
        ),
        ("https://x.com/i/web/status/22#tracking", "https://x.com/i/status/22"),
        ("https://x.com/Who/article/12", "https://x.com/who/status/12"),
        ("https://x.com/i/article/34", "https://x.com/i/article/34"),
        ("https://EXAMPLE.org:443/news?q=1#reader", "https://example.org/news?q=1"),
        ("https://example.org", "https://example.org/"),
        ("https://example.org/中文", "https://example.org/%E4%B8%AD%E6%96%87"),
    ],
)
def test_normalize(value, result):
    assert net.canonicalize(value) == result


@pytest.mark.parametrize(
    "value",
    [
        "file:///path",
        "ftp://example.org",
        "mailto:me@example.org",
        "http://localhost",
        "http://a.local",
        "http://10.0.0.1",
        "http://127.0.0.1:80",
        "http://169.254.1.1",
        "https://[::1]",
        "https://[::ffff:7f00:1]",
        "https://[fc00::1]",
        "http://192.168.1.1",
        "http://224.0.0.1",
        "http://198.18.1.12",
        "http://100.64.0.5",
        "https://user:pass@example.org/",
        "https://example.org:555",
        "http://example.org:443",
        "http://2130706433",
        "http://127.1",
        "https://x.com/user/status/abc",
        "https://example.org/xx\r\nyy",
        "https://example.org/a b",
        "https://example.org\\@example.net",
        "https://example.org/" + "a" * 4096,
    ],
)
def test_reject(value):
    with pytest.raises(net.Rejected):
        net.canonicalize(value)


def test_dns_decision_at_connection_time(monkeypatch):
    rows = []

    async def answers(*args):
        return [
            {
                "host": v,
                "hostname": "example.org",
                "port": 443,
                "family": socket.AF_INET,
                "proto": 0,
                "flags": 0,
            }
            for v in rows
        ]

    async def recheck(host):
        assert host == "example.org"
        return ["1.1.1.1"]

    monkeypatch.setattr(net.ThreadedResolver, "resolve", answers)
    monkeypatch.setattr(net, "resolve_synthetic", recheck)

    async def run():
        resolver = net.PublicResolver()
        rows[:] = ["1.1.1.1", "192.168.1.1"]
        with pytest.raises(net.Rejected):
            await resolver.resolve("example.org", 443)
        rows[:] = ["198.18.1.2"]
        result = await resolver.resolve("example.org", 443)
        assert result[0]["host"] == "1.1.1.1" and result[0]["hostname"] == "example.org"
        rows[:] = ["127.0.0.1"]
        with pytest.raises(net.Rejected):
            await resolver.resolve("example.org", 443)

    asyncio.run(run())


@pytest.mark.parametrize(
    "location",
    [
        "http://example.org",
        "https://127.0.0.1/",
        "file:///invalid",
        "https://example.com:123/",
    ],
)
def test_redirect_validation(monkeypatch, location):
    calls = []

    class Client:
        def __init__(self, *a, **kw):
            self.headers = {"Location": location}
            self.status = 302

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        def get(self, url, **kw):
            calls.append(url)
            assert kw["allow_redirects"] is False
            return self

    monkeypatch.setattr(net.aiohttp, "ClientSession", Client)
    monkeypatch.setattr(net.aiohttp, "TCPConnector", lambda **k: None)
    with pytest.raises(net.Rejected):
        asyncio.run(net.fetch("https://example.org/"))
    assert calls == ["https://example.org/"]


def test_response_caps():
    class Body:
        content_length = None

        def __init__(self, raw):
            self.raw = raw
            self.headers = {}
            self.content = self

        async def iter_chunked(self, size):
            for off in range(0, len(self.raw), 12):
                yield self.raw[off : off + 12]

    async def run():
        b = Body(b"X" * 500)
        with pytest.raises(net.Rejected):
            await net.limited_body(b, 100)
        b.raw = gzip.compress(b"X" * 500)
        b.headers = {"Content-Encoding": "gzip"}
        with pytest.raises(net.Rejected):
            await net.limited_body(b, 100)
        assert await net.limited_body(b, 500) == b"X" * 500
        b.raw = b.raw[:-2]
        with pytest.raises(net.FetchError):
            await net.limited_body(b, 500)

    asyncio.run(run())
