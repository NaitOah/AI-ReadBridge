"""Opt-in local HTTP smoke test for the extension (no user's browser profile).

Run with the test app listening on 127.0.0.1:8766 and RB_DIR=.local/live.
Adds one imported document to that test database. Does not delete anything.
"""
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
TEST = ROOT / '.local/extension'
SERVER = 'http://127.0.0.1:8766'
SAMPLE = 'https://x.com/thedankoe/status/2132159151375876178'


def replay():
    raw = (ROOT / '.local/probes/x.res').read_text()
    fixture = BeautifulSoup(raw, 'lxml').select_one('.x-article-body').find_parent('article')
    for node in fixture.select('script,iframe,form,object,embed'):
        node.decompose()
    expected = next(row for row in json.loads((ROOT / 'tests/live_cases.json').read_text())
                    if row['url'] == SAMPLE)
    TEST.mkdir(parents=True, exist_ok=True)
    if (TEST / 'browsers').exists():
        os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(TEST / 'browsers'))
    with tempfile.TemporaryDirectory(dir=TEST) as scratch, sync_playwright() as client:
        # A disposable copy grants only the test origin in addition to localhost.
        # Chromium drives the popup page directly without a toolbar click.
        root = Path(scratch)
        web = shutil.copytree(ROOT / 'extension/web', root / 'web')
        manifest = json.loads((web / 'manifest.json').read_text())
        manifest['host_permissions'].append('https://x.com/*')
        (web / 'manifest.json').write_text(json.dumps(manifest))
        popup_js = web / 'popup.js'
        popup_js.write_text(popup_js.read_text().replace("endpoint.port = '8765'", "endpoint.port = '8766'"))
        prefix = hashlib.sha256(str(web).encode()).hexdigest()[:32]
        origin = 'chrome-extension://' + prefix.translate(str.maketrans('0123456789abcdef', 'abcdefghijklmnop'))
        ctx = client.chromium.launch_persistent_context(
            root / 'profile', channel='chromium', headless=True,
            args=[f'--disable-extensions-except={web}', f'--load-extension={web}'],
            service_workers='block', accept_downloads=False, viewport={'width': 390, 'height': 844})
        try:
            seen = []

            def local_only(route):
                req = route.request
                if req.url.startswith(origin + '/'):
                    return route.continue_()
                if req.url == SAMPLE and req.resource_type == 'document':
                    return route.fulfill(body=str(fixture), content_type='text/html; charset=utf-8',
                                         headers={'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'"})
                if req.url == SERVER + '/api/import' or req.url.startswith(SERVER + '/api/documents/'):
                    seen.append(req.method)
                    assert 'cookie' not in req.headers and 'referer' not in req.headers
                    return route.continue_()
                return route.abort()

            ctx.route('**/*', local_only)
            page = ctx.pages[0]
            page.goto(SAMPLE)
            popup = ctx.new_page()
            popup.goto(origin + '/popup.html')
            popup.wait_for_function("!document.getElementById('reload').disabled")
            page.bring_to_front()
            popup.evaluate('read()')
            assert not seen and 'thedankoe' in popup.locator('#preview').input_value()
            popup.locator('#code').fill((ROOT / '.local/live/pairing.txt').read_text().strip())
            with popup.expect_response(SERVER + '/api/import', timeout=8000) as response:
                popup.locator('#submit').click()
            assert response.value.status == 200
            doc = response.value.json()
            assert doc['source'] == 'browser' and doc['status'] == 'Complete'
            digest = hashlib.sha256(''.join(doc['text'].split()).encode()).hexdigest()
            assert digest == expected['body_sha256']
            popup.locator('#file[download="ReadBridge.md"]').wait_for(timeout=8000)
            export = popup.locator('#preview').input_value()
            assert len(doc['images']) == expected['images'] and all(img in export for img in doc['images'])
            assert SAMPLE in export and expected['title'] in export
            assert popup.locator('#file').get_attribute('download') == 'ReadBridge.md'
            assert popup.locator('#reader').get_attribute('href') == SERVER + '/read/' + doc['id']
            return dict(source=doc['source'], status=doc['status'], service_methods=seen,
                        nonwhitespace_chars=len(''.join(doc['text'].split())), body_sha256=digest,
                        images=len(doc['images']), markdown_chars=len(export),
                        markdown_sha256=hashlib.sha256(export.encode()).hexdigest())
        finally:
            ctx.close()


if __name__ == '__main__':
    try:
        print(json.dumps(replay(), indent=2))
    except Exception as exc:
        # Avoid logging Playwright inputs or any paired endpoint credentials.
        raise SystemExit('Local smoke test failed (' + type(exc).__name__ + ')') from None
