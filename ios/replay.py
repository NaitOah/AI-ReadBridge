"""Local-only replay of the requested X Article, with no page JavaScript or network."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from markdown_it import MarkdownIt
from playwright.sync_api import sync_playwright

from .build import safari_script

SOURCE = "https://x.com/thedankoe/status/2132159151375876178"


def replay(raw, engine="chrome"):
    soup = BeautifulSoup(raw.decode("utf-8"), "lxml")
    article = soup.find("article")
    original = article and article.select_one(".x-article-body")
    if not original or not article.select_one('a[href*="/thedankoe/status/2132159151375876178"]'):
        raise ValueError("This capture does not contain the requested X Article.")

    def replay_request(route):
        if route.request.url == SOURCE and route.request.is_navigation_request():
            route.fulfill(
                body=str(article), content_type="text/html; charset=utf-8",
                headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"},
            )
        else:
            route.abort()

    code = safari_script()
    with sync_playwright() as client:
        browser = (client.webkit.launch() if engine == "webkit"
                   else client.chromium.launch(channel="chrome"))
        try:
            page = browser.new_page(
                java_script_enabled=False, viewport={"width": 390, "height": 844},
                is_mobile=True, service_workers="block",
            )
            page.route("**/*", replay_request)
            page.goto(SOURCE)
            markdown = page.evaluate(
                "() => { let value; const completion = v => {value = v};\n" + code + "\nreturn value }"
            )
        finally:
            browser.close()

    def compact(node):
        return re.sub(r"\s+", "", node.get_text())

    def images(node):
        return [urlsplit(i["src"]).path for i in node.select('img[src*="/media/"]')]

    result = BeautifulSoup(MarkdownIt("commonmark", {"html": False}).render(markdown), "lxml")
    text = compact(result)
    nodes = original.select("p,li,h1,h2,h3,h4,h5,h6,blockquote")
    # Some blockquote or list elements contain a nested paragraph.
    matches = sum(compact(n) in text for n in nodes)
    report = {
        "case": SOURCE,
        "method": f"offline <article> replay, {engine} mobile viewport 390x844",
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "script_sha256": hashlib.sha256(code.encode()).hexdigest(),
        "markdown_sha256": hashlib.sha256(markdown.encode()).hexdigest(),
        "markdown_chars": len(markdown),
        "markdown_utf8_bytes": len(markdown.encode()),
        "source_text_nodes_including_nested": len(nodes),
        "matched_text_nodes": matches,
        "body_text_in_order_ignoring_whitespace": bool(compact(original)) and compact(original) in text,
        "all_media_paths_in_order": images(article) == images(result),
        "media_count": len(images(result)),
        "source_url_present": SOURCE in markdown,
        "export_status_unknown": "完整性 Unknown" in markdown,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not (nodes and matches == len(nodes) and report["body_text_in_order_ignoring_whitespace"]
            and report["all_media_paths_in_order"] and report["media_count"]
            and report["source_url_present"] and report["export_status_unknown"]):
        raise SystemExit("Replay mismatch. Inspect the capture and rendered Markdown.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path, help="Previously fetched public HTML of the specified X status")
    parser.add_argument("--engine", choices=["chrome", "webkit"], default="chrome")
    args = parser.parse_args()
    replay(args.html.read_bytes(), args.engine)
