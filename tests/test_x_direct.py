"""Check the direct shortcut's native action contract, without importing it.

The fixture runner replays the generated parameters, branches, and JSON paths
in Python. All HTTP, OCR, clipboard, and app actions are test doubles. It cannot
verify Shortcuts' native type conversions, permissions, or UI on a device.
"""
from collections import defaultdict
import json
import plistlib
import re
import shutil
import subprocess

import pytest

from ios import x_direct as direct

MODEL = direct.x_direct()
ACTIONS = MODEL["WFWorkflowActions"]
STEPS = {a["WFWorkflowActionParameters"].get("CustomOutputName"):
         a["WFWorkflowActionParameters"] for a in ACTIONS}
URL = "https://x.com/example/status/123456"
PHOTO = "https://pbs.twimg.com/media/Test_image-1.jpg"


def key(ref, name):
    for part in STEPS[name]["WFDictionaryKey"].split("."):
        ref = ref[part]
    return ref


def matches(name, raw):
    return re.findall(STEPS[name]["WFMatchTextPattern"], raw)


@pytest.mark.parametrize("quick", [False, True])
@pytest.mark.parametrize("lang", ["zh", "en"])
def test_signed_x_direct_matches_native_actions(quick, lang):
    model = direct.x_direct(quick=quick, lang=lang)
    path = direct.HERE / (model["WFWorkflowName"] + ".shortcut")
    binary = path.read_bytes()
    assert binary.startswith(b"AEA1")
    if not (shutil.which("aea") and shutil.which("openssl")):
        pytest.skip("Local signature validation requires Apple Archive and OpenSSL")
    blob = binary[12:12 + int.from_bytes(binary[8:12], "little")]
    certificate = plistlib.loads(blob)["SigningCertificateChain"][0]
    pem = subprocess.check_output(
        ["openssl", "x509", "-inform", "der", "-pubkey", "-noout"], input=certificate)
    point = subprocess.check_output(
        ["openssl", "pkey", "-pubin", "-pubout", "-outform", "der"], input=pem)[-65:]
    archive = subprocess.check_output(
        ["aea", "decrypt", "-i", path, "-sign-pub-value", "hex:" + point.hex()])
    payload = plistlib.loads(archive[archive.index(b"bplist00"):])
    for field in ("WFWorkflowActions", "WFWorkflowImportQuestions", "WFWorkflowTypes",
                  "WFWorkflowInputContentItemClasses", "WFWorkflowIcon"):
        assert payload[field] == model[field]


def test_only_outbound_request_uses_digits_from_status_url():
    kinds = [a["WFWorkflowActionIdentifier"].removeprefix("is.workflow.actions.") for a in ACTIONS]
    assert not set(kinds) - {
        "gettext", "comment", "text.match", "conditional", "showresult", "exit",
        "getitemfromlist", "downloadurl", "getvalueforkey", "repeat.each", "text.combine",
        "detect.text", "previewdocument", "choosefrommenu", "share", "setitemname",
    }
    assert MODEL["WFWorkflowTypes"] == ["ActionExtension"]
    assert MODEL["WFWorkflowInputContentItemClasses"] == ["WFURLContentItem", "WFStringContentItem"]
    assert "FxTwitter" in MODEL["WFWorkflowImportQuestions"][0]["Text"]
    assert kinds.count("downloadurl") == 1
    assert kinds.count("share") == 2 and kinds.index("previewdocument") < kinds.index("share")
    assert "完整性未知" in STEPS["预览原文"]["WFTextActionText"]["Value"]["string"]
    assert "preview_text" not in str(ACTIONS)
    request = STEPS["公开数据"]
    assert request["WFHTTPMethod"] == "GET"
    assert set(request) == {"UUID", "CustomOutputName", "WFHTTPMethod", "WFURL"}
    field = request["WFURL"]["Value"]
    assert field["string"] == "https://api.fxtwitter.com/status/\ufffc"
    var, = field["attachmentsByRange"].values()
    assert var["OutputUUID"] == STEPS["数字 ID"]["UUID"]
    assert STEPS["原始链接"]["WFInput"]["Value"]["OutputUUID"] == STEPS["公开帖子链接"]["UUID"]
    assert STEPS["原始链接"]["WFItemSpecifier"] == "First Item"
    assert STEPS["数字 ID"]["text"]["Value"]["attachmentsByRange"]["{0, 1}"]["OutputUUID"] == STEPS["原始链接"]["UUID"]
    assert STEPS["Markdown 文件"]["WFName"].endswith(".md")


def test_url_input_strips_query_and_share_caption():
    for host in ["x.com", "mobile.twitter.com", "twitter.com", "www.x.com"]:
        for account in ["example", "i/web", "i"]:
            link = f"https://{host}/{account}/status/123456"
            raw = "分享内容 " + link + "?s=20&t=not-sent#ignore\n末段"
            assert matches("公开帖子链接", raw) == [link]
            assert matches("数字 ID", link) == ["123456"]
    for invalid in [
        "https://example.org/?u=" + URL, URL.replace("x.com", "x.com.other"),
        URL.replace("x.com", "someone@x.com"), URL + "/other",
        URL + "plaintext", URL + "12345678901234567890", "https://t.co/test", "x.com/user/status/20",
    ]:
        assert not matches("公开帖子链接", invalid)


def test_direct_public_article_fixture():
    path = direct.HERE.parent / ".local/probes/fx.res"
    if not path.exists():
        pytest.skip("Optional real FxTwitter response unavailable")
    post = key(json.loads(path.read_text()), "主帖")
    assert key(post, "返回编号") == matches("数字 ID", post["url"])[0]
    assert key(post, "账号") and key(post, "作者")
    article = key(post, "长文章")
    blocks = key(article, "正文块")
    assert len(blocks) == 134
    assert STEPS["文章正文条目"]["WFInput"]["Value"] == direct.ITEM
    lines = [key(block, "文章正文条目") for block in blocks]
    body = STEPS["文章正文"]["WFTextCustomSeparator"].join(lines)
    assert sum(bool(line.strip()) for line in lines) == 128
    assert len(body) > 19000 and body.endswith(lines[-1]) and not matches("空白、仅链接或截断", body)
    links = [key(article, "封面")]
    links.extend(key(media, "文章图片链接条目") for media in key(article, "文章图片"))
    assert len(set(links)) == 6 and all(url.startswith("https://pbs.twimg.com/media/") for url in links)
    for quick in (False, True):
        log = run_fixture(post, source=post["url"], quick=quick, choice=1 if quick else 0)
        output, = log["share"]
        assert body in output and all(link in output for link in links)
        assert not log["ocr"] and len(log["requests"]) == 1


def test_empty_links_and_truncation():
    guard = "空白、仅链接或截断"
    for raw in ["", "   ", "https://t.co/a", "https://x.com/i/article/123", "内容被截断…", "片段 Show more"]:
        assert matches(guard, raw)
    for text in ["仅一行", "A long post 🐟\n" * 800 + "最后一段"]:
        assert not matches(guard, text)


def run_fixture(tweet, *, quick=True, choice=1, source=URL, lang="zh"):
    """Replay native control-flow groups without executing any system action."""
    model = direct.x_direct(quick=quick, lang=lang)
    steps = [(a["WFWorkflowActionIdentifier"].removeprefix("is.workflow.actions."),
              a["WFWorkflowActionParameters"]) for a in model["WFWorkflowActions"]]
    groups = defaultdict(list)
    for n, (_, params) in enumerate(steps):
        if "GroupingIdentifier" in params:
            groups[params["GroupingIdentifier"]].append(n)

    events = defaultdict(list)
    variables = {}

    class Stopped(Exception):
        pass

    def value(ref):
        if "OutputUUID" in ref:
            return variables[ref["OutputUUID"]]
        if ref["Type"] == "ExtensionInput":
            return source
        return variables[ref["VariableName"]]

    def as_text(item):
        if isinstance(item, list):
            return "\n".join(map(as_text, item))
        return "" if item is None else str(item)

    def render(token):
        if isinstance(token, str):
            return token
        data = token["Value"]
        text = data["string"].encode("utf-16-le")
        # Shortcuts positions are UTF-16 code units, including in translated labels.
        attachments = data.get("attachmentsByRange", {})
        slots = [(int(k[1:].split(",")[0]) * 2, v) for k, v in attachments.items()]
        for offset, ref in sorted(slots, reverse=True):
            assert text[offset:offset + 2] == "\ufffc".encode("utf-16-le")
            text = text[:offset] + as_text(value(ref)).encode("utf-16-le") + text[offset + 2:]
        return text.decode("utf-16-le")

    def block(index, end):
        result = None
        while index < end:
            kind, p = steps[index]
            if "GroupingIdentifier" in p:
                boundaries = groups[p["GroupingIdentifier"]]
                assert index == boundaries[0] and p["WFControlFlowMode"] == 0
                if kind == "repeat.each":
                    result = []
                    for sequence, item in enumerate(value(p["WFInput"]["Value"]) or [], 1):
                        variables["Repeat Item"] = item
                        variables["Repeat Index"] = sequence
                        result.append(block(index + 1, boundaries[-1]))
                elif kind == "conditional":
                    item = value(p["WFInput"]["Variable"]["Value"])
                    yes = {100: bool(item), 101: not item,
                           8: as_text(item).startswith(p.get("WFConditionalActionString", ""))}[p["WFCondition"]]
                    branch = 0 if yes else 1
                    result = (block(boundaries[branch] + 1, boundaries[branch + 1])
                              if branch + 1 < len(boundaries) else None)
                else:
                    assert kind == "choosefrommenu"
                    labels = [steps[n][1]["WFMenuItemTitle"] for n in boundaries[1:-1]]
                    assert labels == [i["WFValue"] for i in p["WFMenuItems"]]
                    events["menu"].append(labels)
                    events["prompt"].append(render(p["WFMenuPrompt"]))
                    result = block(boundaries[choice + 1] + 1, boundaries[choice + 2])
                index = boundaries[-1]
                assert steps[index][0] == kind
                p = steps[index][1]
                assert p["WFControlFlowMode"] == 2
            elif kind == "gettext":
                result = render(p["WFTextActionText"])
            elif kind == "text.match":
                result = re.findall(render(p["WFMatchTextPattern"]), render(p["text"]))
            elif kind == "text.combine":
                result = p["WFTextCustomSeparator"].join(map(as_text, value(p["text"]["Value"])))
            elif kind == "getitemfromlist":
                result = value(p["WFInput"]["Value"])[0]
            elif kind == "downloadurl":
                assert p["WFHTTPMethod"] == "GET"
                assert set(p) == {"WFHTTPMethod", "WFURL", "UUID", "CustomOutputName"}
                url = render(p["WFURL"])
                events["requests"].append(url)
                result = {"tweet": tweet} if len(events["requests"]) == 1 else url
            elif kind == "getvalueforkey":
                result = value(p["WFInput"]["Value"])
                for key_name in p["WFDictionaryKey"].split("."):
                    result = (result or {}).get(key_name)
            elif kind == "count":
                result = len(value(p["Input"]["Value"]))
            elif kind == "extracttextfromimage":
                fields = [value(p[k]["Value"]) for k in ("WFImage", "imageFile", "WFInput") if k in p]
                assert fields and all(image == events["requests"][-1] for image in fields)
                events["ocr"].append(fields[0])
                result = "模拟识别" if len(events["ocr"]) == 1 else ""
            elif kind == "detect.text":
                result = as_text(value(p["WFInput"]["Value"]))
            elif kind == "setitemname":
                result = (p["WFName"], value(p["WFInput"]["Value"]))
            elif kind in ("previewdocument", "share", "setclipboard"):
                events[kind].append(value(p["WFInput"]["Value"]))
                if kind == "setclipboard":
                    assert p["WFLocalOnly"] is True
            elif kind == "openapp":
                assert p == {"WFAppIdentifier": "com.openai.chat",
                             "WFSelectedApp": {"BundleIdentifier": "com.openai.chat", "Name": "ChatGPT"}}
                events["openapp"].append(True)
            elif kind == "exit":
                events["exit"].append(True)
                raise Stopped()
            elif kind == "showresult":
                events["errors"].append(render(p["Text"]))
            else:
                assert kind == "comment", f"Unexpected action {kind}"
            if "UUID" in p:
                variables[p["UUID"]] = result
            index += 1
        return result

    try:
        block(0, len(steps))
    except Stopped:
        pass
    return events


def photo_post(caption="配图说明……"):
    return {
        "id": "123456", "text": caption, "is_note_tweet": False,
        "raw_text": {"text": caption + " https://t.co/abc123"},
        "media": {"photos": [{"url": PHOTO}]},
    }


def assert_stopped(tweet, *, quick=True):
    log = run_fixture(tweet, quick=quick)
    assert len(log["errors"]) == 1 and log["exit"] == [True]
    assert not any(log[k] for k in ("menu", "previewdocument", "ocr", "share", "setclipboard", "openapp"))
    assert log["requests"] == [direct.API + "123456"]


@pytest.mark.parametrize("has_photos", [True, False])
def test_quick_menus_never_auto_submit(has_photos):
    tweet = photo_post("第一行\n" + "测试段落 " * 85 + "尾段")
    if not has_photos:
        del tweet["media"]
    choices = ["复制并打开 ChatGPT", "分享文本", "分享 .md 文件"]
    if has_photos:
        choices.append("识别图片文字并分享 .md")
    for index in range(3):
        events = run_fixture(tweet, choice=index, source="附言 " + URL + "?s=123")
        assert events["requests"] == [direct.API + "123456"]
        assert events["menu"] == [choices]
        assert "完整性未知" in events["prompt"][0] and "尾段" not in events["prompt"][0]
        assert events["exit"] == [True]
        assert not events["ocr"] and not events["previewdocument"]
        if index == 0:
            assert events["openapp"] == [True] and not events["share"]
            output, = events["setclipboard"]
        else:
            assert not events["openapp"] and not events["setclipboard"]
            output, = events["share"]
            if index == 2:
                name, output = output
                assert name == "ReadBridge.md"
        assert tweet["text"] in output and URL in output
        assert "完整性未知" in output and (PHOTO in output) == has_photos
        assert "附言" not in output and "?s=123" not in output


def test_ocr_only_on_explicit_selection_and_only_for_structured_photos():
    model = direct.x_direct(quick=True)
    assert model["WFWorkflowName"] == "X 快传"
    assert "pbs.twimg.com" in model["WFWorkflowImportQuestions"][0]["Text"]
    assert "剪贴板" in model["WFWorkflowImportQuestions"][0]["Text"]
    kinds = [a["WFWorkflowActionIdentifier"].removeprefix("is.workflow.actions.")
             for a in model["WFWorkflowActions"]]
    common = {a["WFWorkflowActionIdentifier"].removeprefix("is.workflow.actions.") for a in ACTIONS}
    assert not set(kinds) - common - {"count", "setclipboard", "openapp", "extracttextfromimage"}
    assert "previewdocument" not in kinds
    assert kinds.count("downloadurl") == 2 and kinds.count("extracttextfromimage") == 1
    assert kinds[-2:] == ["share", "exit"]
    tweet = photo_post("配图\nhttps://pbs.twimg.com/media/NotFromPhotos.jpg")
    second = "https://pbs.twimg.com/media/Second.png?name=large"
    tweet["media"]["photos"].extend([{"url": "https://example.com/file.png"}, {"url": second}])
    log = run_fixture(tweet, choice=3)
    assert log["requests"] == [direct.API + "123456", PHOTO, second]
    assert log["ocr"] == [PHOTO, second] and "2 张图" in log["prompt"][0]
    assert not log["openapp"] and not log["setclipboard"]
    (name, output), = log["share"]
    assert name == "ReadBridge-OCR.md"
    assert output.index("配图") < output.index("设备 OCR") < output.index("图 1")
    assert output.index("图 1") < output.index("模拟识别") < output.index("图 2")
    assert "未识别到文字" in output
    tweet["media"]["photos"] = [{"url": "https://example.com/file.jpg"}]
    fallback = run_fixture(tweet)
    assert len(fallback["menu"][0]) == 3 and not fallback["ocr"]
    assert fallback["requests"] == [direct.API + "123456"]


def test_pbs_image_allowlist():
    good = [PHOTO, "https://pbs.twimg.com/media/Q-3_1.webp?name=orig"]
    bad = [
        PHOTO.replace("https:", "http:"), PHOTO.replace("twimg.com", "twimg.com.other"),
        PHOTO.replace("pbs.", "other@pbs."), PHOTO.replace("media/", "media/../"),
        PHOTO + "?next=https://example.com", PHOTO + "#fragment", PHOTO + ".js",
        "https://pbs.twimg.com/profile_images/user.png", "https://example.com/?image=" + PHOTO,
    ]
    assert matches("原帖配图", "\n".join(bad + good)) == good
    for link in bad:
        tweet = photo_post()
        tweet["media"]["photos"][0]["url"] = link
        assert_stopped(tweet)


@pytest.mark.parametrize("quick", [False, True])
def test_ellipsis_only_for_ordinary_photo_captions_with_media_tail(quick):
    for caption in ("中文标题……", "说明…", "Title..."):
        post = photo_post(caption)
        log = run_fixture(post, quick=quick, choice=0 if not quick else 1)
        output, = log["share"]
        assert caption in output and PHOTO in output and "完整性未知" in output
        assert not log["ocr"]
        if not quick:
            assert log["previewdocument"] == [output]
    for key_name in ("media", "raw_text", "text", "id"):
        post = photo_post()
        del post[key_name]
        assert_stopped(post, quick=quick)
    for change in [
        {"id": "999"}, {"media": {"photos": []}}, {"media": {"photos": [{}]}},
        {"raw_text": {}}, {"raw_text": {"text": "配图说明……"}},
        {"raw_text": {"text": "配图说明…… https://other.com/link"}},
        {"raw_text": {"text": "配图说明…… https://t.co/abc123 后续"}},
        {"is_note_tweet": True}, {"truncated": True}, {"is_truncated": 1},
    ]:
        assert_stopped(photo_post() | change, quick=quick)


def test_missing_link_truncated_and_preview_only_are_stopped():
    assert_stopped(None)
    for text in ["", " ", "……", "...", "https://t.co/one", "https://x.com/i/article/123",
                 "片段 Read more", "片段 show more", "片段 Continue Reading", "片段 展开全文",
                 "片段 显示更多", "片段 阅读全文"]:
        assert_stopped(photo_post(text))
    for article in [
        {"title": "标题", "preview_text": "摘要"}, {"content": {}},
        {"content": {"blocks": []}}, {"content": {"blocks": [{"text": "只到一半…"}]}},
        {"content": {"blocks": [{"text": "正文"}]}, "truncated": True},
        {"content": {"blocks": [{"text": "正文"}]}, "is_truncated": "yes"},
    ]:
        assert_stopped(photo_post() | {"article": article})


def test_multi_photo_ocr_in_order():
    post = photo_post()
    urls = [f"https://pbs.twimg.com/media/example_{i}.jpg?name=orig" for i in range(11)]
    post["media"]["photos"] = [{"url": url} for url in urls]
    log = run_fixture(post, choice=3)
    assert log["ocr"] == urls
    assert log["requests"] == [direct.API + post["id"], *urls]
    assert "11 张图" in log["prompt"][0]
    (name, output), = log["share"]
    assert name == "ReadBridge-OCR.md"
    assert re.findall(r"### 图 (\d+)", output) == [str(i) for i in range(1, 12)]


def test_real_multi_photo_caption_fixture():
    path = direct.HERE.parent / ".local/probes/photo-post.json"
    if not path.exists():
        pytest.skip("Optional public photo-post response unavailable")
    post = json.loads(path.read_bytes())["tweet"]
    photos = post["media"]["photos"]
    assert len(photos) == 11 and post["text"].endswith("……")
    start, end = post["raw_text"]["display_text_range"]
    assert post["raw_text"]["text"][start:end] == post["text"]
    assert {f["id"] for f in post["raw_text"]["facets"] if f["type"] == "media"} == {
        item["id"] for item in photos}
    urls = [item["url"] for item in photos]
    for quick in (False, True):
        log = run_fixture(post, source=post["url"], quick=quick, choice=1 if quick else 0)
        assert log["requests"] == [direct.API + post["id"]]
        assert not log["errors"] and not log["ocr"]
        output, = log["share"]
        assert post["text"] in output and matches("原帖配图", output) == urls
    assert "11 张图" in log["prompt"][0]


EN_MENU = ["Copy and Open ChatGPT", "Share Text", "Share Markdown",
           "Read Text from Images and Share Markdown"]


@pytest.mark.parametrize("quick, name", [(True, "X Quick Share"), (False, "X Preview")])
def test_english_templates_are_unconfigured_and_keep_multilingual_checks(quick, name):
    model = direct.x_direct(quick=quick, lang="en")
    assert model["WFWorkflowName"] == name
    prompt, = model["WFWorkflowImportQuestions"]
    assert prompt["DefaultValue"] == "Public posts only"
    assert "FxTwitter" in prompt["Text"]
    assert ("pbs.twimg.com" in prompt["Text"]) == quick
    assert ("clipboard" in prompt["Text"]) == quick
    original = direct.x_direct(quick=quick)
    for action, source in zip(model["WFWorkflowActions"], original["WFWorkflowActions"], strict=True):
        assert action["WFWorkflowActionIdentifier"] == source["WFWorkflowActionIdentifier"]
        params = action["WFWorkflowActionParameters"]
        if isinstance(params.get("WFMatchTextPattern"), str):
            assert params.pop("WFMatchTextPattern") == source["WFWorkflowActionParameters"]["WFMatchTextPattern"]
        if "WFURL" in params:
            assert params["WFURL"]["Value"]["string"] in (direct.API + "\ufffc", "\ufffc")
    # All remaining labels, errors, variable names and rich text must be localized.
    assert not re.search(r"[\u3400-\u9fff]", str(model))
    assert all(marker not in str(model) for marker in ("/Users/", "Bearer ", "localhost", "127.0.0.1"))


@pytest.mark.parametrize("quick", [True, False])
@pytest.mark.parametrize("images", [True, False])
def test_english_delivery_and_ocr(quick, images):
    tweet = photo_post("原文 🐟\nTexto original")
    tweet["author"] = {"name": "Example", "screen_name": "example"}
    second = "https://pbs.twimg.com/media/Second.jpg"
    if images:
        tweet["media"]["photos"].append({"url": second})
    else:
        del tweet["media"]
    labels = (EN_MENU if images else EN_MENU[:3]) if quick else EN_MENU[1:3]
    for i, label in enumerate(labels):
        events = run_fixture(tweet, lang="en", quick=quick, choice=i, source="分享（" + URL + "?s=20）")
        assert events["menu"] == [labels]
        assert not events["errors"]
        assert bool(events["previewdocument"]) == (not quick)
        extra = [PHOTO, second] if label == EN_MENU[3] else []
        assert events["requests"] == [direct.API + "123456", *extra]
        assert events["ocr"] == extra
        if label == EN_MENU[0]:
            assert not events["share"] and events["openapp"] == [True]
            content, = events["setclipboard"]
        else:
            assert not events["openapp"] and not events["setclipboard"]
            content, = events["share"]
            if label == EN_MENU[2]:
                assert content[0] == "ReadBridge.md"
                content = content[1]
            elif label == EN_MENU[3]:
                assert content[0] == "ReadBridge-OCR.md"
                content = content[1]
                assert "## Image text (on-device OCR)" in content
                assert "### Image 1\n\n模拟识别" in content
                assert "### Image 2\n\n[No text recognized." in content
        assert content.startswith("> Completeness unknown.")
        assert "Example @example" in content and "Original post " + URL in content
        assert tweet["text"] in content and "?s=20" not in content
        if quick:
            assert "Completeness unknown" in events["prompt"][0]
        else:
            assert events["previewdocument"] == [content]


@pytest.mark.parametrize("tweet", [
    {"id": "123456", "text": "片段 展开全文"},
    {"id": "123456", "text": "Example", "truncated": "是"},
    {"id": "123456", "article": {"title": "Title", "preview_text": "Preview"}},
    {"id": "123457", "text": "Wrong post"},
])
def test_english_rejections_never_share(tweet):
    for quick in [True, False]:
        events = run_fixture(tweet, lang="en", quick=quick)
        error, = events["errors"]
        assert re.match("[A-Z]", error)
        assert not any(events[k] for k in ("menu", "share", "openapp", "setclipboard", "ocr"))
