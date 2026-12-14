"""Offline checks for the optional English templates. No Shortcuts import or signing."""
import plistlib
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from ios import build, build_en


TEMPLATES = [
    (build.url_shortcut, build_en.url_shortcut, "ReadBridge Mac"),
    (build.safari_shortcut, build_en.safari_shortcut, "ReadBridge Safari"),
    (build.check_shortcut, build_en.check_shortcut, "ReadBridge Input Check EN"),
]


def actions(model):
    return [(a["WFWorkflowActionIdentifier"].removeprefix("is.workflow.actions."),
             a["WFWorkflowActionParameters"]) for a in model["WFWorkflowActions"]]


@pytest.mark.parametrize("original,make,name", TEMPLATES)
def test_english_graph(original, make, name):
    source = original()
    model = make()
    assert original() == source
    assert model["WFWorkflowName"] == name
    assert re.findall(r"[\u3400-\u9fff]+", str(model)) == (
        ["显示更多", "展开全文"] if make == build_en.safari_shortcut else []
    )
    for key in ("WFWorkflowTypes", "WFWorkflowInputContentItemClasses", "WFWorkflowIcon"):
        assert model[key] == source[key]
    steps = actions(model)
    kinds = [kind for kind, _ in steps]
    assert kinds == [kind for kind, _ in actions(source)]
    outputs = {}

    def inspect(value):
        if isinstance(value, list):
            for item in value:
                inspect(item)
        if isinstance(value, dict):
            if "OutputUUID" in value:
                assert outputs[value["OutputUUID"]] == value["OutputName"]
            if "attachmentsByRange" in value:
                prefix, _ = value["string"].split("\ufffc")
                index = len(prefix.encode("utf-16-le")) // 2
                assert list(value["attachmentsByRange"]) == ["{%d, 1}" % index]
            for item in value.values():
                inspect(item)

    for _, params in steps:
        inspect(params)
        if "UUID" in params:
            outputs[params["UUID"]] = params["CustomOutputName"]

    if make == build_en.check_shortcut:
        assert kinds == ["getitemtype", "showresult"]
        assert not model["WFWorkflowImportQuestions"]
        assert steps[0][1]["WFInput"]["Value"] == build.INPUT
        assert steps[1][1]["Text"]["Value"]["string"].endswith("\ufffc")
        return
    guard, = [i for i, (_, p) in enumerate(steps) if p.get("WFCondition") == 8]
    assert steps[guard][1]["WFConditionalActionString"] == "AI ReadBridge could not read"
    assert kinds[guard + 1:guard + 3] == ["showresult", "exit"]
    assert guard < kinds.index("previewdocument") < kinds.index("share")
    labels = ["Share Text", "Share Markdown"]
    menu = steps[kinds.index("choosefrommenu")][1]
    assert [item["WFValue"] for item in menu["WFMenuItems"]] == labels
    assert [p["WFMenuItemTitle"] for _, p in steps if "WFMenuItemTitle" in p] == labels
    assert steps[-3][1]["WFName"] == "ReadBridge.md"


def test_paired_english_request_is_blank_and_localized():
    model = build_en.url_shortcut()
    questions = model["WFWorkflowImportQuestions"]
    assert [q["ActionIndex"] for q in questions] == [0, 1]
    steps = actions(model)
    for q in questions:
        assert q["DefaultValue"] == ""
        assert steps[q["ActionIndex"]][1][q["ParameterKey"]] == ""
    request, = [p for kind, p in steps if kind == "downloadurl"]
    assert request["WFHTTPMethod"] == "POST" and request["WFHTTPBodyType"] == "JSON"
    assert request["WFURL"]["Value"]["string"] == "\ufffc/api/shortcut?lang=en"
    assert request["WFURL"]["Value"]["attachmentsByRange"]["{0, 1}"]["OutputUUID"] == steps[0][1]["UUID"]
    auth, = request["WFHTTPHeaders"]["Value"]["WFDictionaryFieldValueItems"]
    assert auth["WFKey"]["Value"]["string"] == "Authorization"
    header = auth["WFValue"]["Value"]
    assert header["string"] == "Bearer \ufffc"
    assert header["attachmentsByRange"]["{7, 1}"]["OutputUUID"] == steps[1][1]["UUID"]
    item, = request["WFJSONValues"]["Value"]["WFDictionaryFieldValueItems"]
    assert item["WFKey"]["Value"]["string"] == "url"
    link = dict(steps)["getitemfromlist"]
    assert link["WFItemSpecifier"] == "First Item"
    assert item["WFValue"]["Value"]["attachmentsByRange"]["{0, 1}"]["OutputUUID"] == link["UUID"]
    original = dict(actions(build.url_shortcut()))["downloadurl"]
    assert original["WFURL"]["Value"]["string"] == "\ufffc/api/shortcut"


def test_refuse_configured_template(monkeypatch):
    source = build.url_shortcut()
    source["WFWorkflowImportQuestions"][1]["DefaultValue"] = "synthetic"
    monkeypatch.setattr(build, "url_shortcut", lambda: source)
    with pytest.raises(ValueError, match="configured"):
        build_en.url_shortcut()


@pytest.mark.parametrize("make", [make for _, make, _ in TEMPLATES])
def test_signed_english_workflow(make):
    """Verify payload against the embedded certificate, independent of device trust."""
    model = make()
    path = build.HERE / (model["WFWorkflowName"] + ".shortcut")
    binary = path.read_bytes()
    assert binary.startswith(b"AEA1")
    if not (shutil.which("aea") and shutil.which("openssl")):
        pytest.skip("Signature verification needs Apple Archive and OpenSSL")
    metadata = plistlib.loads(binary[12:12 + int.from_bytes(binary[8:12], "little")])
    key = subprocess.check_output(["openssl", "x509", "-inform", "der", "-pubkey", "-noout"],
                                  input=metadata["SigningCertificateChain"][0])
    point = subprocess.check_output(["openssl", "pkey", "-pubin", "-pubout", "-outform", "der"],
                                    input=key)[-65:]
    archive = subprocess.check_output(
        ["aea", "decrypt", "-i", path, "-sign-pub-value", "hex:" + point.hex()])
    signed = plistlib.loads(archive[archive.index(b"bplist00"):])
    for field in ("WFWorkflowActions", "WFWorkflowImportQuestions", "WFWorkflowTypes",
                  "WFWorkflowInputContentItemClasses", "WFWorkflowIcon"):
        assert signed[field] == model[field]


def test_safari_english_output_and_bilingual_guards():
    """Run only synthetic DOM fixtures in a headless browser with requests intercepted."""
    playwright = pytest.importorskip("playwright.sync_api")
    model = build_en.safari_shortcut()
    assert not model["WFWorkflowImportQuestions"]
    steps = dict(actions(model))
    assert "downloadurl" not in steps
    script = steps["runjavascriptonwebpage"]["WFJavaScript"]
    runner = "() => { let value; const completion = v => {value = v};\n" + script + "\nreturn value }"
    url = "https://example.org/story?tracking=omit"
    source = """<article><h1>Title</h1><p>Original 原文</p><p hidden>skip</p>
        <p><a href="/end?tracking=omit">End</a></p></article>"""
    with playwright.sync_playwright() as client:
        chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
        binary = chrome if chrome.exists() else Path(client.chromium.executable_path)
        if not binary.exists():
            pytest.skip("Install Chromium to replay synthetic pages")
        browser = client.chromium.launch(executable_path=binary, headless=True)
        try:
            page = browser.new_page()
            page.route("**/*", lambda route: route.fulfill(body=source, content_type="text/html; charset=utf-8")
                       if route.request.url == url else route.abort())
            page.goto(url)
            output = page.evaluate(runner)
            assert "Completeness unknown" in output and "Check the last paragraph" in output
            assert "Source <https://example.org/story>" in output
            assert "Original 原文" in output and "[End](https://example.org/end)" in output
            assert "skip" not in output and "omit" not in output
            for suffix in ("Show more", "显示更多", "展开全文", "…", "..."):
                page.set_content(f"<article><p>Text {suffix}</p></article>")
                result = page.evaluate(runner)
                assert result.startswith(build_en.FAILURE) and "cut off" in result
            # Generic articles have no X marker, so this exercises the warning.includes guard.
            page.set_content('<article><p>Text</p><span data-testid="showMore">More</span></article>')
            result = page.evaluate(runner)
            assert result.startswith(build_en.FAILURE) and "collapsed" in result
            page.set_content("<article><h1>Title only</h1></article>")
            assert page.evaluate(runner).startswith(build_en.FAILURE)
        finally:
            browser.close()
