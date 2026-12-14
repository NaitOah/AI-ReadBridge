"""Offline contract checks. Running these does not touch the user's Shortcuts library."""

import plistlib
import shutil
import subprocess
from pathlib import Path

import pytest

from ios import build


@pytest.mark.parametrize("make", [build.url_shortcut, build.safari_shortcut])
def test_share_sheet_graph(make):
    model = make()
    assert model["WFWorkflowTypes"] == ["ActionExtension"]
    outputs = set()
    groups = []
    steps = []
    for action in model["WFWorkflowActions"]:
        kind = action["WFWorkflowActionIdentifier"].removeprefix("is.workflow.actions.")
        steps.append(kind)
        params = action["WFWorkflowActionParameters"]

        def inspect(value):
            if isinstance(value, dict):
                if "OutputUUID" in value:
                    assert value["OutputUUID"] in outputs
                for child in value.values():
                    inspect(child)
            elif isinstance(value, list):
                for child in value:
                    inspect(child)

        inspect(params)
        if "UUID" in params:
            assert params["UUID"] not in outputs
            outputs.add(params["UUID"])
        if "GroupingIdentifier" in params:
            group = params["GroupingIdentifier"]
            if params["WFControlFlowMode"] == 0:
                groups.append(group)
            else:
                assert groups[-1] == group
                if params["WFControlFlowMode"] == 2:
                    groups.pop()
    assert not groups
    assert steps.count("share") == 2
    assert steps.index("previewdocument") < steps.index("share")
    assert steps[-3:] == ["setitemname", "share", "choosefrommenu"]
    assert model["WFWorkflowActions"][-3]["WFWorkflowActionParameters"]["WFName"] == "ReadBridge.md"
    guards = [a["WFWorkflowActionParameters"] for a in model["WFWorkflowActions"]
              if a["WFWorkflowActionParameters"].get("WFCondition") == 8]
    assert guards[0]["WFConditionalActionString"] == "AI ReadBridge 未获取正文"


def test_url_posts_only_first_shared_url():
    model = build.url_shortcut()
    actions = model["WFWorkflowActions"]
    assert [q["ActionIndex"] for q in model["WFWorkflowImportQuestions"]] == [0, 1]
    assert all(x["WFWorkflowActionParameters"]["WFTextActionText"] == "" for x in actions[:2])
    steps = {a["WFWorkflowActionIdentifier"].split("actions.")[-1]:
             a["WFWorkflowActionParameters"] for a in actions}
    request = steps["downloadurl"]
    assert "runjavascriptonwebpage" not in steps
    assert (request["WFHTTPMethod"], request["WFHTTPBodyType"]) == ("POST", "JSON")
    assert request["WFURL"]["Value"]["string"] == "\ufffc/api/shortcut"
    assert steps["detect.link"]["WFInput"]["Value"] == {"Type": "ExtensionInput"}
    assert steps["getitemfromlist"]["WFItemSpecifier"] == "First Item"
    header, = request["WFHTTPHeaders"]["Value"]["WFDictionaryFieldValueItems"]
    assert header["WFKey"]["Value"]["string"] == "Authorization"
    assert header["WFValue"]["Value"]["string"] == "Bearer \ufffc"
    item, = request["WFJSONValues"]["Value"]["WFDictionaryFieldValueItems"]
    assert item["WFKey"]["Value"]["string"] == "url"
    attached = item["WFValue"]["Value"]["attachmentsByRange"]["{0, 1}"]
    assert attached["OutputUUID"] == steps["getitemfromlist"]["UUID"]


def test_check_shortcut_keeps_input_local():
    actions = build.check_shortcut()["WFWorkflowActions"]
    assert [action["WFWorkflowActionIdentifier"] for action in actions] == [
        "is.workflow.actions.getitemtype", "is.workflow.actions.showresult"]
    assert actions[0]["WFWorkflowActionParameters"]["WFInput"]["Value"] == build.INPUT


@pytest.mark.parametrize("make", [build.url_shortcut, build.safari_shortcut, build.check_shortcut])
def test_signed_packet_matches_source(make):
    """Check integrity against embedded signing cert, not Apple trust or device compatibility."""
    expected = make()
    path = build.HERE / (expected["WFWorkflowName"] + ".shortcut")
    binary = path.read_bytes()
    assert binary.startswith(b"AEA1")
    if not (shutil.which("aea") and shutil.which("openssl")):
        pytest.skip("Apple Archive CLI and OpenSSL required for local signature checks")
    cert_blob = binary[12:12 + int.from_bytes(binary[8:12], "little")]
    cert = plistlib.loads(cert_blob)["SigningCertificateChain"][0]
    public = subprocess.check_output(
        ["openssl", "x509", "-inform", "der", "-pubkey", "-noout"], input=cert)
    point = subprocess.check_output(
        ["openssl", "pkey", "-pubin", "-pubout", "-outform", "der"], input=public)[-65:]
    verified = subprocess.check_output(
        ["aea", "decrypt", "-i", path, "-sign-pub-value", "hex:" + point.hex()])
    assert b"Shortcut.wflow" in verified
    workflow = plistlib.loads(verified[verified.index(b"bplist00"):])
    assert workflow["WFWorkflowIcon"]["WFWorkflowIconStartColor"] == {
        build.URL_NAME: 0x3871DEFF,
        build.SAFARI_NAME: 0x1B9AF7FF,
        build.CHECK_NAME: 0x000000FF,
    }[expected["WFWorkflowName"]]
    # Apple's signing tool rewrites version/name metadata.
    for key in ("WFWorkflowActions", "WFWorkflowImportQuestions",
                "WFWorkflowInputContentItemClasses", "WFWorkflowTypes", "WFWorkflowIcon"):
        assert workflow[key] == expected[key]


def test_safari_offline_markdown_mobile():
    """A mobile viewport in a separate Chromium context, not an iPhone runtime."""
    playwright = pytest.importorskip("playwright.sync_api")
    workflow = build.safari_shortcut()
    assert workflow["WFWorkflowInputContentItemClasses"] == [build.SAFARI_PAGE]
    assert not workflow["WFWorkflowImportQuestions"]
    assert not any("downloadurl" in str(a) for a in workflow["WFWorkflowActions"])
    script = workflow["WFWorkflowActions"][0]["WFWorkflowActionParameters"]["WFJavaScript"]
    url = "https://x.com/test/status/101?tracking=omit"
    source = """<article data-testid="tweet">
    <div data-testid="User-Name">作者 @test</div>
    <h1 data-testid="twitter-article-title">测试标题</h1>
    <div data-testid="twitterArticleRichTextView">
      <p>开头 😊 <a href="https://example.org/path?tracking=omit">链接</a></p>
      <p style="display:none">hidden content</p>
      <ul><li>段落甲</li><li>段落乙</li></ul><blockquote>引用</blockquote>
      <img src="https://pbs.twimg.com/media/abc?format=jpg&amp;extra=omit" alt="插图">
      <p>&lt;script&gt;untrusted&lt;/script&gt; 文末标记</p>
    </div><a href="/test/status/101"><time datetime="2026-01-01">1 月</time></a>
    </article>"""
    with playwright.sync_playwright() as client:
        chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
        binary = chrome if chrome.exists() else Path(client.chromium.executable_path)
        if not binary.exists():
            pytest.skip("No local Chrome or Playwright Chromium")
        browser = client.chromium.launch(executable_path=binary)
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True)
            page.route("**/*", lambda route: route.fulfill(body=source, content_type="text/html; charset=utf-8")
                       if route.request.url == url else route.abort())
            page.goto(url)
            runner = "() => { let value; const completion = v => {value = v};\n" + script + "\nreturn value }"
            output = page.evaluate(runner)
            assert "Unknown" in output and "开头 😊" in output
            assert "文末标记" in output and "hidden content" not in output
            assert "omit" not in output and "<script>" not in output
            assert "![插图](https://pbs.twimg.com/media/abc?format=jpg)" in output
            assert "[链接](https://example.org/path)" in output
            assert "> 引用" in output and "- 段落甲" in output
            page.set_content(source.replace("文末标记", "截断…"))
            assert page.evaluate(runner).startswith(build.FAILURE)
            page.set_content("<article><h1>只有标题</h1></article>")
            assert page.evaluate(runner).startswith(build.FAILURE)
        finally:
            browser.close()
