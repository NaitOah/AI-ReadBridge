"""Browser acceptance against a running local service. Does not modify system profiles."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "verification"
OUT.mkdir(exist_ok=True)
if (ROOT / ".local/pw-browsers").exists():
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".local/pw-browsers"))
URL = "https://x.com/thedankoe/status/2132159151375876178"
BASE = "http://127.0.0.1:8765"


def run(p, engine, width, height, mode):
    browser = getattr(p, engine).launch(
        **({"channel": "chrome"} if engine == "chromium" else {})
    )
    context = browser.new_context(
        viewport={"width": width, "height": height},
        color_scheme=mode,
        locale="zh-CN",
        is_mobile=width < 650,
        has_touch=width < 650,
        device_scale_factor=1,
    )
    page = context.new_page()
    page.set_default_timeout(25000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE)
    page.get_by_text("手动导入").click()
    assert page.locator("#importer").is_visible()
    page.locator("#importer [data-close]").click()
    page.fill("#url", "http://127.0.0.1/")
    page.click("#resolve button")
    page.wait_for_selector("#progress.error")
    page.fill("#url", URL)

    def size():
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")

    page.fill("#url", "")
    page.reload()
    page.wait_for_selector(".history")
    size()
    key = f"{engine}-{width}-{mode}"
    page.screenshot(path=OUT / f"{key}-home.png")
    page.fill("#url", URL)
    page.click("#resolve button")
    page.wait_for_url("**/read/**", timeout=45000)
    assert page.locator("#reader").get_attribute("data-status") == "Complete"
    doc_id = page.url.rsplit("/", 1)[-1]
    def expected(fmt):
        response = context.request.get(f"{BASE}/api/documents/{doc_id}/{fmt}")
        assert response.ok
        return response.body()
    assert len(page.locator(".prose h2").all()) == 3
    assert len(page.locator(".prose img").all()) == 6
    assert len(page.locator(".prose li").all()) == 15
    assert "Paul Musso" in page.locator(".prose p").last.inner_text()
    size()
    page.locator(".prose img").first.evaluate("img=>img.decode().catch(()=>{})")
    assert page.locator(".prose img").first.evaluate("(img)=>img.naturalWidth") > 0, (
        "cover not loaded"
    )
    page.screenshot(path=OUT / f"{key}-read.png")
    if width == 390:
        for img in page.locator(".prose img").all():
            img.scroll_into_view_if_needed()
            img.evaluate("img=>img.decode()")
            assert img.evaluate("img=>img.naturalWidth") > 0
    page.click("[data-dialog=exports]")
    size()
    with page.expect_download() as wait:
        page.locator("#exports a").first.click()
    download = wait.value
    assert Path(download.path()).read_bytes() == expected("markdown")
    page.locator("#exports [data-close]").click()
    page.click("[data-dialog=share]")
    assert page.locator("#share").is_visible()
    size()
    page.locator("#share [data-close]").click()
    if engine == "chromium":
        context.grant_permissions(["clipboard-read", "clipboard-write"])
        for fmt, ext in [("markdown", "md"), ("text", "txt")]:
            page.click(f"[data-copy={fmt}]")
            page.wait_for_selector("#toast:not([hidden])")
            page.wait_for_function(
                "async needle=>(await navigator.clipboard.readText()).includes(needle)",
                arg=("## II" if ext == "md" else "https://pbs.twimg.com/"),
            )
            assert (
                page.evaluate("navigator.clipboard.readText()")
                == expected(fmt).decode()
            )
    assert not errors, errors
    browser.close()
    print(key, "PASS", flush=True)


with sync_playwright() as p:
    for spec in [
        ("chromium", 1280, 850, "light"),
        ("webkit", 390, 844, "light"),
        ("webkit", 375, 812, "dark"),
        ("chromium", 320, 680, "dark"),
    ]:
        run(p, *spec)
