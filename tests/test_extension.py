"""Exercise the DOM capture with an isolated, network-disabled browser.

The optional real-page replay uses a locally stored public response. It is not
a substitute for testing Safari on a signed-in iPhone.
"""
import asyncio
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from readbridge.dom import parse_dom
from readbridge.export import export
from readbridge.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'extension/web'
CAPTURE = (WEB / 'capture.js').read_text()
URL = 'https://x.com/writer/status/123'
REAL = 'https://x.com/thedankoe/status/2132159151375876178'


@pytest.fixture(scope='module')
def chrome():
    pw = pytest.importorskip('playwright.sync_api')
    with pw.sync_playwright() as client:
        path = Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
        if not path.exists():
            path = Path(client.chromium.executable_path)
        if not path.exists():
            pytest.skip('Requires Chrome or Playwright Chromium')
        browser = client.chromium.launch(executable_path=path)
        yield browser
        browser.close()


def capture(chrome, source, url=URL, width=390):
    context = chrome.new_context(java_script_enabled=False, service_workers='block',
                                 viewport={'width': width, 'height': 844})
    try:
        page = context.new_page()
        def offline(route):
            if route.request.url == url.split('#')[0]:
                route.fulfill(body=source, content_type="text/html; charset=utf-8",
                              headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})
            else:
                route.abort()
        page.route('**/*', offline)
        page.goto(url)
        return page.evaluate(CAPTURE)
    finally:
        context.close()


def tweet(post_id, body, user='writer'):
    return f'''<article data-testid="tweet"><div data-testid="User-Name">Name @{user}</div>
      <div data-testid="tweetText">{body}</div>
      <a href="/{user}/status/{post_id}"><time datetime="2026-11-10">Nov 10</time></a>
      </article>'''


def test_visible_body_metadata_and_quote_thread(chrome):
    quote = '<blockquote data-testid="quoteTweet">' + tweet('99', '引文 🚲', 'friend') + '</blockquote>'
    root = tweet('123', '首段 🐟').replace('</article>', quote + '</article>')
    page = tweet('122', '前一帖', 'other') + root + tweet('124', '作者续帖') + tweet('125', '无关回复', 'other')
    picked = capture(chrome, page, URL + '?s=123#anchor')
    assert picked['url'] == URL
    assert '前一帖' not in picked['html'] and '无关回复' not in picked['html']
    doc = parse_dom(picked['html'], picked['url'], 'browser')
    assert doc.text == '首段 🐟' and doc.handle == 'writer'
    assert [q.text for q in doc.quotes] == ['引文 🚲']
    assert [t.text for t in doc.thread] == ['作者续帖']


def test_photo_video_only(chrome):
    markup = tweet('123', '').replace('<div data-testid="tweetText"></div>', '''
      <img src="https://pbs.twimg.com/media/Example?name=small&amp;sid=omit">
      <video src="https://video.twimg.com/media/a.mp4" poster="https://pbs.twimg.com/media/poster"></video>''')
    picked = capture(chrome, markup)
    doc = parse_dom(picked['html'], picked['url'], 'safari')
    assert doc.images == ['https://pbs.twimg.com/media/Example?name=small']
    assert doc.media[0].url == 'https://video.twimg.com/media/a.mp4'
    assert doc.media[0].poster == 'https://pbs.twimg.com/media/poster'


def test_visible_article_with_end_and_loading(chrome):
    root = '''<article data-testid="tweet"><div data-testid="User-Name">A @writer</div>
      <article data-testid="twitterArticleReadView"><h1 data-testid="twitter-article-title">阅读测试</h1>
      <div data-testid="twitterArticleRichTextView"><p>开头</p>
      <ul><li>中段</li><li>引用前</li></ul><blockquote>引用 🌀</blockquote>
      <p>''' + '文字' * 125 + '''</p></div></article>
      <a href="/writer/status/123"><time datetime="2026-10-10">Oct</time></a></article>'''
    captured = capture(chrome, root)
    doc = parse_dom(captured['html'], URL, 'safari')
    assert doc.status == 'Complete'
    assert doc.title == '阅读测试' and '引用 🌀' in doc.text
    assert not doc.quotes
    clipped = root.replace('开头', '开头<button data-testid="tweet-text-show-more-link">展开</button>')
    partial = capture(chrome, clipped)
    assert 'data-rb-end' not in partial['html']
    assert parse_dom(partial['html'], URL, 'safari').status == 'Partial'


def test_no_hidden_form_or_script_payload(chrome):
    source = '''<article><h1>Test</h1><p>正文 &lt;data&gt;<a href="/a?auth=omit">原文</a></p>
    <details><p>omit</p></details><div style="display:none">omit</div>
    <style>body { color: red }</style><script>omit</script><div hidden>omit</div>
    <div style="opacity:0">omit</div><textarea>omit</textarea><form>omit</form>
    <input value="omit"><span contenteditable>omit</span><span aria-hidden="true">omit</span>
    <a href="javascript:omit" onclick="omit">测试</a>
    <img src="data:image/svg+xml,omit"></article>'''
    picked = capture(chrome, source, 'https://example.org/entry?token=omit#omit')
    assert 'omit' not in json.dumps(picked, ensure_ascii=False)
    assert 'href="https://example.org/a"' in picked['html']
    assert '正文 &lt;data&gt;' in picked['html']


def test_mismatch_login_modal_and_no_main_post(chrome):
    assert capture(chrome, tweet('124', '无关帖')).get('error')
    assert capture(chrome, '<div aria-modal="true">请登录</div>' + tweet('123', '内容')).get('error')
    assert capture(chrome, '<div hidden>' + tweet('123', '隐藏') + '</div>').get('error')
    assert capture(chrome, tweet('123', '内容'), 'https://x.com/home').get('error')


@pytest.mark.parametrize("width", [390, 1280])
def test_public_article_fragment_replay(chrome, width):
    raw = ROOT / '.local/probes/x.res'
    if not raw.exists():
        pytest.skip('Optional local replay requires the public sample .local/probes/x.res')
    original = BeautifulSoup(raw.read_bytes().decode(), 'lxml').select_one('.x-article-body')
    assert original, 'The public response no longer contains an article'
    replay = capture(chrome, str(original.find_parent('article')), REAL, width)
    body = BeautifulSoup(replay['html'], 'lxml').select_one('[data-testid="twitterArticleRichTextView"]')
    assert original.get_text() == body.get_text()
    assert hashlib.sha256(body.get_text().encode()).hexdigest() == 'ec9315c6c75f911bdcf13ca8488d4beb962d6a19c8bc18376b3fef2fd8f787cd'
    assert [len(body.select(tag)) for tag in ['p', 'li', 'blockquote', 'img']] == [105, 15, 5, 6]
    # Sync Playwright runs its own event loop in the test thread.
    with ThreadPoolExecutor(max_workers=1) as pool:
        doc = pool.submit(asyncio.run, Pipeline().ingest(REAL, 'safari', replay['html'], None)).result()
    assert doc.status == 'Complete' and doc.handle == 'thedankoe' and len(doc.images) == 6
    assert doc.attempts[0].source == 'safari'
    case = next(row for row in json.loads((ROOT / 'tests/live_cases.json').read_text()) if row['url'] == REAL)
    assert hashlib.sha256(''.join(doc.text.split()).encode()).hexdigest() == case['body_sha256']
    markdown = export(doc)
    assert REAL in markdown and doc.title in markdown and all(src in markdown for src in doc.images)
