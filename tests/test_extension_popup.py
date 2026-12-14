"""Load the unpacked MV3 extension into a disposable Playwright Chromium profile.

The HTTP endpoints here are fixtures, not an assertion about live connectivity.
Requires Chromium with extension support, not the Chrome stable binary.
"""
import hashlib
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'extension/web'
SERVER = 'http://127.0.0.1:8765'
FIXTURE = SERVER + '/fixture'
EXPORTED = '# 示例\n\n原文 ' + FIXTURE + '\n\n预览\n\n## 引用\n\n引文\n'


def test_popup_pairing_and_export(tmp_path, monkeypatch):
    playwright = pytest.importorskip('playwright.sync_api')
    local = ROOT / '.local/extension/browsers'
    if local.exists() and not os.getenv('PLAYWRIGHT_BROWSERS_PATH'):
        monkeypatch.setenv('PLAYWRIGHT_BROWSERS_PATH', str(local))
    prefix = hashlib.sha256(str(WEB).encode()).hexdigest()[:32]
    popup_url = 'chrome-extension://' + prefix.translate(str.maketrans('0123456789abcdef', 'abcdefghijklmnop'))
    requests = []

    def offline(route):
        req = route.request
        if req.url.startswith(popup_url):
            return route.continue_()
        if req.url == FIXTURE:
            return route.fulfill(body='<article><h1>示例</h1><p>预览</p><form>去掉</form></article>',
                                 content_type='text/html; charset=utf-8')
        requests.append(req)
        if req.url == SERVER + '/api/import':
            if req.headers.get('authorization') != 'Bearer fixture':
                return route.fulfill(status=401)
            return route.fulfill(json={'id': 'fake123', 'status': 'Complete', 'warnings': [], 'markdown': '预览'})
        if req.url == SERVER + '/api/documents/fake123/markdown':
            return route.fulfill(body=EXPORTED, content_type='text/markdown; charset=utf-8')
        return route.abort()

    with playwright.sync_playwright() as client:
        if not Path(client.chromium.executable_path).exists():
            pytest.skip('Requires Playwright Chromium with sideloading support')
        ctx = client.chromium.launch_persistent_context(
            tmp_path / 'profile', channel='chromium', headless=True,
            args=[f'--disable-extensions-except={WEB}', f'--load-extension={WEB}'],
            viewport={'width': 320, 'height': 600}, color_scheme='dark')
        try:
            ctx.route('**/*', offline)
            tab = ctx.pages[0]
            tab.goto(FIXTURE)
            popup = ctx.new_page()
            popup.goto(popup_url + '/popup.html')
            popup.wait_for_function("!document.getElementById('reload').disabled")
            tab.bring_to_front()
            # The fixture is the active page. Only its host is explicitly in the manifest.
            popup.evaluate("read()")
            text = popup.locator('#preview').input_value()
            assert '预览' in text and '去掉' not in text
            assert not requests
            popup.locator('#submit').click()
            assert not requests
            popup.locator('#code').fill('invalid')
            popup.locator('#submit').click()
            popup.get_by_text('请检查配对码和服务的访问权限。').wait_for(timeout=3000)
            popup.locator('#code').fill('fixture')
            popup.locator('#remember').check()
            popup.locator('#submit').click()
            popup.get_by_text('Markdown 已就绪。').wait_for(timeout=3000)
            assert [req.method for req in requests] == ['POST', 'POST', 'GET']
            assert requests[1].post_data_json == {
                'url': FIXTURE, 'source': 'browser', 'html': '<article><h1>示例</h1><p>预览</p></article>'}
            assert requests[1].headers['origin'] == popup_url
            assert all('cookie' not in r.headers and 'referer' not in r.headers for r in requests)
            assert requests[2].headers['authorization'] == 'Bearer fixture'
            assert popup.locator('#preview').input_value() == EXPORTED
            assert popup.locator('#reader').get_attribute('href') == SERVER + '/read/fake123'
            assert popup.locator('#file').get_attribute('download') == 'ReadBridge.md'
            assert popup.evaluate("document.body.scrollWidth <= innerWidth")
            popup.locator('summary').click()
            popup.locator('#remember').uncheck()
            popup.wait_for_function("async () => !(await chrome.storage.local.get('pair')).pair")
        finally:
            ctx.close()
