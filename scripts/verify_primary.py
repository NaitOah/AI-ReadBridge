"""Compare the public Article blocks, DOM, mirror and local exports without printing the body."""

import argparse
import asyncio
import hashlib
import io
import json
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

from readbridge.network import fetch
from readbridge.x import embedded

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = "2132159151375876178"
URL = "https://x.com/thedankoe/status/" + SAMPLE
BASE = "http://127.0.0.1:8765"


def sha(b):
    return hashlib.sha256(b).hexdigest()


async def capture():
    """Collect public replay inputs only on explicit request, without replacing existing ones."""
    base = ROOT / ".local/probes"
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, url in [("x.res", URL), ("fx.res", "https://api.fxtwitter.com/status/" + SAMPLE)]:
        path = base / name
        if not path.exists():
            content = await fetch(url)
            with path.open("x", encoding="utf-8") as dest:
                dest.write(content)


def verify():
    base = ROOT / ".local/probes"
    if not all((base / name).exists() for name in ("x.res", "fx.res")):
        raise SystemExit("Missing public captures. Run python -m scripts.verify_primary --capture")
    page = (base / "x.res").read_text()
    fx = json.loads((base / "fx.res").read_text())["tweet"]["article"]
    results = [
        p["tweet_result_by_rest_id"]
        for p in embedded(page)
        if "tweet_result_by_rest_id" in p
    ]
    articles = [
        r["result"]["article"]["article_results"]["result"]
        for r in results
        if r.get("rest_id") == SAMPLE and r.get("result", {}).get("article")
    ]
    article = next(a for a in articles if "content_state" in a)
    blocks = article["content_state"]["blocks"]
    text = "\n".join(i["text"] for i in blocks)
    assert text == article["plain_text"]
    assert [(i["key"], i["text"], i["type"]) for i in blocks] == [
        (i["key"], i["text"], i["type"]) for i in fx["content"]["blocks"]
    ]
    body = BeautifulSoup(page, "lxml").select_one(".x-article-body")
    compact = "".join(text.split())
    assert compact == "".join(body.get_text().split())

    def call(path, data=None):
        request = Request(
            BASE + path,
            data=json.dumps(data).encode() if data else None,
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=45) as response:
            return response.read()

    d = json.loads(call("/api/resolve", {"url": URL}))
    assert d["status"] == "Complete" and d["text"] == text
    path = "/api/documents/" + d["id"]
    page = BeautifulSoup(call(path + "/html").decode(), "lxml")
    assert not page.script
    assert compact == "".join(page.select_one(".prose").get_text().split())
    md = call(path + "/markdown")
    assert md == call("/api/shortcut", {"url": URL})
    plain = call(path + "/text")
    assert text.encode() in plain
    with zipfile.ZipFile(io.BytesIO(call(path + "/zip"))) as z:
        assert not z.testzip()
        assert z.read("article.txt") == plain
        local_md = md
        for i, src in enumerate(d["images"]):
            name = f"images/{i + 1:02}." + ("png" if src.endswith(".png") else "jpeg")
            assert z.read(name) == call(path + "/images/" + str(i))
            local_md = local_md.replace(f"]({src})".encode(), f"]({name})".encode())
        assert z.read("article.md") == local_md
    return dict(
        url=URL,
        article=fx["id"],
        source=d["source"],
        blocks=len(blocks),
        public_equals_fx_by_key_text_type=True,
        plain_text_exact=True,
        raw_chars=len(text),
        plain_sha256=sha(text.encode()),
        non_whitespace=len(compact),
        dom_and_ssr_equal_after_whitespace_removal=True,
        non_whitespace_sha256=sha(compact.encode()),
        shortcut_matches_export=True,
        markdown_bytes=len(md),
        markdown_sha256=sha(md),
        zip_images_verified=len(d["images"]),
        structure={
            tag: len(page.select(".prose " + tag))
            for tag in ["h2", "img", "li", "blockquote", "strong", "em"]
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", action="store_true", help="Fetch missing X and FxTwitter public inputs")
    if cli.parse_args().capture:
        asyncio.run(capture())
    print(json.dumps(verify(), ensure_ascii=False, indent=2))
