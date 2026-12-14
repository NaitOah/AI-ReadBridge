"""Load the unpacked MV3 extension into a disposable Playwright Chromium profile.

The HTTP endpoints here are fixtures, not an assertion about live connectivity.
Requires Chromium with extension support, not the Chrome stable binary.
"""
import hashlib
import json
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'extension/web'
SERVER = 'http://127.0.0.1:8765'
FIXTURE = SERVER + '/fixture'
EXPORTED = '# 示例\n\n原文 ' + FIXTURE + '\n\n预览\n\n## 引用\n\n引文\n'


def test_manifest_locales():
    manifest = json.loads((WEB / 'manifest.json').read_text())
    assert manifest['default_locale'] == 'en'
    assert manifest['description'] == '__MSG_description__'
    for name in ('en', 'zh_CN', 'zh_TW'):
        bundle = json.loads((WEB / '_locales' / name / 'messages.json').read_text())
        assert bundle['description']['message'].strip()


@pytest.mark.parametrize('locale', ['en-US', 'zh-CN', 'zh-TW', 'fr-FR'])
def test_popup_pairing_and_export(tmp_path, monkeypatch, locale):
    zh = locale.startswith('zh')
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
            viewport={'width': 320, 'height': 600}, locale=locale, color_scheme='dark')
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
            assert text.startswith(('来源 ' if zh else 'Source ') + FIXTURE)
            assert ('尚未确认正文结尾' if zh else 'The ending is unverified') in text
            assert popup.locator('html').get_attribute('lang') == ('zh-CN' if zh else 'en')
            assert popup.locator('#copy').inner_text() == ('复制文本' if zh else 'Copy text')
            assert popup.locator('#preview').get_attribute('aria-label') == ('正文预览' if zh else 'Text preview')
            if not zh:
                assert not re.search(r'[\u4e00-\u9fff]', popup.locator('body').inner_text())
            tab.set_content('<article><h1>Title</h1></article>')
            popup.evaluate('read()')
            assert popup.locator('#submit').is_disabled()
            assert ('只有标题' if zh else 'only contains a title') in popup.locator('#status').inner_text()
            tab.goto(FIXTURE)
            popup.evaluate('read()')
            assert not requests
            popup.locator('#submit').click()
            assert not requests
            popup.locator('#code').fill('invalid')
            popup.locator('#submit').click()
            popup.get_by_text('请检查配对码和服务的访问权限。' if zh else
                              'Check the pairing code and access permissions.').wait_for(timeout=3000)
            popup.locator('#code').fill('fixture')
            popup.locator('#remember').check()
            popup.locator('#submit').click()
            popup.get_by_text('Markdown 已就绪。' if zh else 'Markdown is ready.').wait_for(timeout=3000)
            assert [req.method for req in requests] == ['POST', 'POST', 'GET']
            assert requests[1].post_data_json == {
                'url': FIXTURE, 'source': 'browser', 'html': '<article><h1>示例</h1><p>预览</p></article>'}
            assert requests[1].headers['origin'] == popup_url
            assert all(req.headers['accept-language'] == ('zh-CN' if zh else 'en') for req in requests)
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
