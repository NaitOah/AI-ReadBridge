"""English reader, source preservation and the signed shortcuts' error contract."""
import re

import pytest
from fastapi.testclient import TestClient

from readbridge.app import create_app
from readbridge.i18n import preferred
from readbridge.model import Attempt, document

EN = {"Accept-Language": "en-US,en;q=0.9,zh;q=0.5"}
ZH = {"Accept-Language": "zh-Hant,zh;q=0.9,en;q=0.5"}
URL = "https://x.com/example/status/100"
HAN = re.compile(r"[\u3400-\u9fff]")


@pytest.mark.parametrize("header,expected", [
    ("", "zh-CN"), ("zh-Hans", "zh-CN"), ("zh-Hant-TW", "zh-CN"),
    ("fr-FR", "en"), ("en-US,zh;q=0.8", "en"), ("en;q=0.8,zh;q=0.9", "zh-CN"),
])
def test_language_selection(header, expected):
    assert preferred(header) == expected


@pytest.fixture()
def client(tmp_path):
    app = create_app(tmp_path)

    async def run(url, original):
        d = document(url, "x-public")
        d.url = original
        d.title, d.text, d.markdown = "Sample", "A post", "A post"
        d.author, d.handle = "Sample", "example"
        d.evidence = ["134 个结构块 · 19729 字符"]
        d.attempts = [Attempt(source="fx", status="Failed", reason="请求超时", elapsed_ms=2)]
        if url.endswith("101"):
            d.warn("缺少引用帖")
            return d.finish(False, partial=True)
        return d.finish(True)

    app.state.service.pipe.run = run
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        yield c


def test_english_views_and_exports_are_independent_of_cache_language(client):
    doc = client.post("/api/resolve", json={"url": URL}, headers=ZH).json()
    key = doc["id"]
    base = "/api/documents/" + key
    assert doc["attempts"][0]["reason"] == "请求超时"
    share = client.post(base + "/shares", json={"confirm": True}).json()["path"]
    for path in ("/", "/read/" + key, base, base + "/html", base + "/text",
                 base + "/markdown", share, share + "&fmt=md"):
        r = client.get(path, headers=EN)
        assert r.status_code == 200 and r.headers["content-language"] == "en"
        assert not HAN.search(r.text), (path, HAN.findall(r.text))
    assert "Copy Markdown" in client.get("/read/" + key, headers=EN).text
    assert "Source " in client.get(base + "/markdown", headers=EN).text
    assert "原文 " in client.get(base + "/markdown", headers=ZH).text
    assert client.get(base, headers=ZH).json()["attempts"] == doc["attempts"]
    assert "Recent" in client.get("/", headers={"Accept-Language": "de-DE"}).text
    assert "最近解析" in client.get("/", headers=ZH).text


def test_source_material_remains_verbatim(client):
    text = "原文\n\n请求超时\n\nOnly the labels should change."
    doc = client.post("/api/import", headers=EN, json={
        "url": "https://example.org/story", "text": text,
    }).json()
    assert doc["text"] == text
    assert not HAN.search(" ".join(doc["warnings"]))
    exported = client.get("/api/documents/" + doc["id"] + "/text", headers=EN).text
    assert text in exported and "Source https://example.org/story" in exported


def test_paired_shortcut_guard_tracks_template_and_not_device(client):
    path = "/api/shortcut"
    for url in ["https://x.com/example/status/101", "invalid"]:
        zh = client.post(path, json={"url": url}, headers=EN)
        en = client.post(path + "?lang=en", json={"url": url}, headers=ZH)
        assert zh.text.startswith("AI ReadBridge 未获取正文")
        assert en.text.startswith("AI ReadBridge could not read")
        assert not HAN.search(en.text)
    good = client.post(path + "?lang=en", json={"url": URL}, headers=ZH)
    assert "Source " + URL in good.text and not HAN.search(good.text)
    err = client.post("/api/resolve", json={"url": "bad"}, headers=EN)
    assert err.status_code == 422 and not HAN.search(err.json()["detail"])


def test_generated_media_labels_do_not_change_post_text_or_cached_document():
    from readbridge.i18n import language, presented

    doc = document(URL, "x-public")
    doc.kind = "article"
    doc.text = "封面 原始视频"
    doc.markdown = "\n\n".join((
        doc.image("https://pbs.twimg.com/media/cover.jpg", "封面"),
        doc.text, doc.video("https://video.twimg.com/file.mp4", "https://pbs.twimg.com/media/poster.jpg"),
        doc.image("https://pbs.twimg.com/media/author.jpg", "作者图片"),
    ))
    token = language.set("en")
    try:
        shown = presented(doc)
    finally:
        language.reset(token)
    assert shown.markdown.startswith("![Cover]")
    assert "[Video]" in shown.markdown and "![Video thumbnail]" in shown.markdown
    assert "![作者图片]" in shown.markdown and doc.text in shown.markdown
    assert doc.markdown.startswith("![封面]") and shown.text == doc.text
