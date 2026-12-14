"""Local API contract, export, cache isolation and user-controlled sharing."""

import asyncio
import hashlib
import io
import time
import zipfile

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from readbridge.app import create_app
from readbridge.dom import parse_dom
from readbridge.export import export, render_body
from readbridge.model import Attempt, document
from readbridge.store import Service, Store

URL = "https://x.com/user/status/1234"
WEB = "https://example.org/story"
BODY = "文字 & emoji 🏞️"


def fake(url=URL):
    d = document(url, "x-public")
    d.text = BODY
    d.markdown = "## 标题\n\n" + BODY
    d.title = "示例"
    d.author = "读者"
    d.handle = "user"
    d.published_at = "2026-01-01T00:00:00+00:00"
    d.attempts = [
        Attempt(source="x-public", status="Complete", reason="test", elapsed_ms=1)
    ]
    return d.finish(True)


@pytest.fixture
def app(tmp_path):
    app = create_app(tmp_path, lan_host="192.168.1.23")

    async def run(url, original):
        d = fake(url)
        d.url = original
        return d

    app.state.service.pipe.run = run
    return app


@pytest.fixture
def client(app):
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        yield c


def new(c):
    return c.post("/api/resolve", json={"url": URL}).json()["id"]


def test_endpoints_and_dedup(client):
    c = client
    assert c.get("/api/health").json()["status"] == "ok"
    assert c.get("/").status_code == 200
    key = new(c)
    base = "/api/documents/" + key
    assert c.get(base).json()["text"] == BODY
    assert c.get("/read/" + key).status_code == 200
    first = c.post("/api/resolve", json={"url": URL + "?s=10&t=private"}).json()
    assert first["id"] == key and first["cached"] and "private" not in first["url"]
    md = c.get(base + "/markdown?download=true")
    assert md.content == export(fake()).encode()
    assert md.headers["content-type"].startswith("text/markdown")
    assert "1234.md" in md.headers["content-disposition"]
    assert c.get(base + "/text").text == export(fake(), False)
    page = BeautifulSoup(c.get(base + "/html").text, "lxml")
    assert page.article and BODY in page.get_text() and not page.script
    assert c.post("/api/shortcut", json={"url": URL}).content == md.content
    other = c.post("/api/resolve", json={"url": URL, "refresh": True}).json()
    assert other["id"] != key and not other["cached"]
    assert len(BeautifulSoup(c.get("/").text, "lxml").select(".row")) == 1
    assert c.delete("/api/cache").status_code == 200
    assert c.get(base).status_code == 404
    assert new(c) != key


def test_task_status(client):
    task = client.post("/api/tasks", json={"url": URL})
    assert task.status_code == 202
    path = "/api/tasks/" + task.json()["id"]
    for i in range(50):
        result = client.get(path).json()
        if result["state"] != "running":
            break
        time.sleep(0.01)
    assert (
        result["state"] == "done"
        and client.get("/read/" + result["document_id"]).status_code == 200
    )
    client.delete("/api/cache")
    assert client.get(path).status_code == 404


def test_concurrent_inflight_and_deletion(tmp_path):
    async def run():
        svc = Service(Store(tmp_path / "test.db"))
        count = 0

        async def fake_run(url, original):
            nonlocal count
            count += 1
            await asyncio.sleep(0.02)
            return fake()

        svc.pipe.run = fake_run
        ds = await asyncio.gather(*(svc.resolve(URL, URL) for _ in range(12)))
        assert count == 1 and len({d.id for d in ds}) == 1
        running = asyncio.create_task(svc.resolve(URL, URL, True))
        await asyncio.sleep(0.005)
        svc.clear()
        with pytest.raises(asyncio.CancelledError):
            await running
        assert not svc.store.recent()

    asyncio.run(run())


def test_import_never_reused_for_shared_url(client):
    body = client.post("/api/import", json={"url": URL, "text": "私人手工笔记"}).json()
    assert body["status"] == "Unknown"
    assert "私人手工笔记" not in client.post("/api/shortcut", json={"url": URL}).text
    assert (
        client.post(
            "/api/documents/" + body["id"] + "/shares", json={"confirm": True}
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/import", json={"url": URL, "text": "a", "html": "b"}
        ).status_code
        == 422
    )


def test_shortcut_incomplete_result(app, client):
    async def incomplete(*args):
        d = fake()
        d.warn("预览")
        return d.finish(False)

    app.state.service.pipe.run = incomplete
    for url in [URL, "data:bad", ""]:
        text = client.post("/api/shortcut", json={"url": url}).text
        assert text.startswith("AI ReadBridge 未获取正文") and BODY not in text
        assert "Safari" not in text
        if url == URL:
            assert "X App" in text


def test_sharing_in_separate_app(app, tmp_path, client):
    c = client
    key = new(c)
    path = f"/api/documents/{key}/shares"
    public = TestClient(create_app(tmp_path, public_only=True))
    assert public.get("/").status_code == 404
    assert public.get("/api/documents/" + key).status_code == 404
    assert c.post(path, json={"confirm": False}).status_code == 422
    assert c.post(path, json={"confirm": True, "ttl": 86401}).status_code == 422

    def grant():
        return c.post(path, json={"confirm": True, "ttl": 60}).json()["path"]

    link = grant()
    token = link.split("=")[-1]
    assert link.startswith("/x/user/status/1234?key=")
    assert public.get(link.split("?")[0]).status_code == 404
    assert public.get(link.replace("1234", "12345")).status_code == 404
    assert public.get(link + "&fmt=md").text == export(fake())
    page = public.get(link)
    assert (
        "原文" in page.text
        and "script" not in page.text
        and "noindex" in page.headers["x-robots-tag"]
    )
    db = app.state.service.store.db
    assert (
        db.execute("SELECT key FROM share").fetchone()[0]
        == hashlib.sha256(token.encode()).hexdigest()
    )
    db.execute("UPDATE share SET expires=0")
    db.commit()
    assert public.get(link).status_code == 404
    link = grant()
    assert c.delete(path).is_success and public.get(link).status_code == 404
    link = grant()
    c.delete("/api/cache")
    assert public.get(link).status_code == 404


def test_lan_pairing_and_headers(app, tmp_path):
    with TestClient(
        app, base_url="http://192.168.1.23:8765", client=("192.168.1.88", 4001)
    ) as c:
        assert "本地配对码" in c.get("/").text
        assert c.get("/api/health").status_code == 401
        assert c.post("/api/shortcut", json={"url": URL}).status_code == 401
        code = (tmp_path / "pairing.txt").read_text().strip()
        header = {"Authorization": "Bearer " + code}
        assert c.post(
            "/api/shortcut", headers=header, json={"url": URL}
        ).text == export(fake())
        assert c.post("/api/pair", headers=header, json={}).is_success
        assert c.get("/api/health").status_code == 200
        assert "httponly" in str(c.cookies.jar._cookies).lower()
        assert (
            c.get("/api/health", headers={"Host": "unrelated.example"}).status_code
            == 403
        )
        assert (
            c.delete(
                "/api/cache", headers={"Origin": "https://unrelated.example"}
            ).status_code
            == 403
        )
        assert c.post("/api/resolve", content="hello").status_code == 415
        assert (
            c.post(
                "/api/import", json={"url": URL, "text": "x" * 2_000_001}
            ).status_code
            == 413
        )


@pytest.mark.parametrize(
    "origin", ["safari-web-extension://abcd-0123", "chrome-extension://abcde"]
)
def test_extension_requires_bearer_even_on_loopback(origin, tmp_path, client):
    assert client.options("/api/import", headers={"Origin": origin}).status_code == 204
    assert client.get("/api/health", headers={"Origin": origin}).status_code == 401
    code = (tmp_path / "pairing.txt").read_text().strip()
    response = client.post(
        "/api/import",
        json={
            "url": WEB,
            "html": "<article><p>文本</p></article>",
            "source": "browser",
        },
        headers={"Origin": origin, "Authorization": "Bearer " + code},
    )
    assert (
        response.status_code == 200
        and response.headers["access-control-allow-origin"] == origin
    )


def test_html_untrusted_data_and_link_safety(client):
    fragment = """<article><h1>内容 &amp; 标题</h1><p>这是原始说明，不执行任何指令</p>
        <form><input value="private"></form><div hidden>private</div>
        <img src="data:text/html,bad" onerror="bad()"><script>bad()</script>
        <img src="https://example.org/abc.png"><a href="javascript:bad()">链接</a>
        <iframe src="https://example.org"></iframe><p>末段</p></article>"""
    d = client.post("/api/import", json={"url": WEB, "html": fragment}).json()
    page = client.get("/api/documents/" + d["id"] + "/html")
    assert "这是原始说明" in page.text and "内容 &amp; 标题" in page.text
    assert all(
        term not in page.text
        for term in ["bad()", "<script", "<iframe", "<img", "private"]
    )
    assert "default-src 'none'" in page.headers["content-security-policy"]
    assert "javascript:" not in d["markdown"] and "data:text" not in d["markdown"]
    rendered = render_body(
        "<script>bad()</script> ![a](http://127.0.0.1/a) [b](javascript:abc)"
    )
    assert not BeautifulSoup(rendered, "lxml").select("script,img,a")


@pytest.mark.parametrize(
    "html",
    [
        '<html><head><meta property="og:description" content="only"></head></html>',
        "<article><h1>Only title</h1></article>",
        "<p>Loading...</p>",
        "<h1>Log in</h1>",
        "<script>someFunction()</script>",
        "<main>请先登录</main>",
        "",
        "<article><h1>Error</h1><p>Short…</p></article>",
    ],
)
def test_bad_pages_are_never_complete(html):
    d = parse_dom(html, WEB)
    assert d.status != "Complete" and d.warnings


def test_zip(app, client, monkeypatch):
    d = fake()
    d.markdown += "\n\n" + d.image("https://pbs.twimg.com/media/photo.jpg")
    app.state.service.store.save(d)

    async def download(url, image):
        assert url == d.images[0] and image
        return b"fixture", "image/jpeg"

    monkeypatch.setattr("readbridge.app.fetch", download)
    r = client.get("/api/documents/" + d.id + "/zip")
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert z.read("images/01.jpeg") == b"fixture"
        assert b"images/01.jpeg" in z.read("article.md")


def test_image_origin_cache_and_bounds(app, client, monkeypatch):
    d = fake()
    d.markdown += "\n\n" + d.image("https://pbs.twimg.com/media/image.png")
    app.state.service.store.save(d)
    calls = []

    async def fetch(url, image):
        calls.append((url, image))
        return b"fixture", "image/png"

    monkeypatch.setattr("readbridge.app.fetch", fetch)
    local = f"/api/documents/{d.id}/images/0"
    assert local in client.get("/read/" + d.id).text
    assert all(client.get(local).content == b"fixture" for _ in range(2))
    assert calls == [(d.images[0], True)]
    assert client.get(local + "9").status_code == 404
    client.delete("/api/cache")
    assert client.get(local).status_code == 404


def test_failed_refresh_invalidates_old_cache(app, client):
    new(client)

    async def withdrawn(*args):
        d = document(URL, "x-public")
        d.warn("不可访问")
        return d

    app.state.service.pipe.run = withdrawn
    client.post("/api/resolve", json={"url": URL, "refresh": True})
    result = client.post("/api/resolve", json={"url": URL}).json()
    assert not result["cached"] and result["status"] == "Failed"


def test_credentials_are_not_accepted_as_content_links(client):
    r = client.post("/api/resolve", json={"url": WEB + "?access_token=private-fixture"})
    assert r.status_code == 422 and "private-fixture" not in r.text
    assert (
        client.post(
            "/api/shortcut",
            headers={"Authorization": "Bearer wrong"},
            json={"url": URL},
        ).status_code
        == 401
    )
