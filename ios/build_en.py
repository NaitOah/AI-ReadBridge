"""Build English versions of the optional iOS shortcuts from the blank templates.

Run `python3 -m ios.build_en --sign` on macOS to send the blank workflows to Apple
for signing. Without --sign, write inspectable property lists next to the builder.
"""
from __future__ import annotations

import argparse
import plistlib
import re
import subprocess
import tempfile
from pathlib import Path

if __package__:
    from . import build
else:  # Also support python3 ios/build_en.py
    import build

URL_NAME = "ReadBridge Mac"
SAFARI_NAME = "ReadBridge Safari"
CHECK_NAME = "ReadBridge Input Check EN"
FAILURE = "AI ReadBridge could not read"
HAN = re.compile(r"[\u3400-\u9fff]+")

# Keys are exact strings from build.py. Never translate a page or a shared URL.
STRINGS = {
    build.URL_NAME: URL_NAME,
    build.SAFARI_NAME: SAFARI_NAME,
    build.CHECK_NAME: CHECK_NAME,
    build.FAILURE: FAILURE,
    "/api/shortcut": "/api/shortcut?lang=en",
    "Mac 地址": "Mac address",
    "填入 Mac 启动时显示的局域网地址，含 http:// 和端口，末尾不加 /":
        "Enter the local network address shown on your Mac, including http:// and the port. "
        "Omit the trailing slash. Only use a trusted network.",
    "配对码": "Pairing code",
    "填入 Mac 显示的配对码，不含 Bearer。请勿转发配置后的快捷指令。":
        "Enter the pairing code shown on your Mac without the word Bearer. "
        "Keep this shortcut private after pairing.",
    "请在快捷指令的第一个文本框填入 Mac 的局域网地址。":
        "Enter the local network address of your Mac in the first Text action.",
    "请在快捷指令的第二个文本框填入配对码。":
        "Enter your pairing code in the second Text action.",
    "链接": "Links",
    "请从 X 或 Safari 分享一个网页链接。": "Share a link from X or Safari.",
    "原文链接": "Source link",
    "解析结果": "Reader response",
    "返回内容为空，请检查连接或重新载入网页。":
        "No content returned. Check your connection or reload the page.",
    "已核对来源、正文和末段？": "Have you checked the source, text and final paragraph?",
    "分享文本": "Share Text",
    "分享 .md 文件": "Share Markdown",
    "Markdown 文件": "Markdown file",
    "Safari 正文": "Safari content",
    "输入类型": "Input type",
    "快捷指令收到的输入类型为 ": "Shortcuts received an input of type ",
}

# These literals occur once each in capture.js and markdown.js combined.
# Translate the collapsed-content warning and its guard together. Keep the
# multilingual truncation pattern intact so it can still match source text.
SAFARI_COPY = {
    "只能读取普通 HTTP 或 HTTPS 网页。": "Open an HTTP or HTTPS page first.",
    "请先关闭对话框，确认能看到完整正文。": "Close the dialog and check that the full text is visible.",
    "请先在浏览器中打开单条 X 帖子或文章。": "Open a single X post or article in your browser.",
    "未找到与链接匹配的可见帖子。请打开原帖并等待加载。":
        "No visible post matches this link. Open the original post and wait for it to load.",
    "未找到可见正文。请进入文章阅读页并展开全文。": "No text is visible. Open the article and expand the full text.",
    "当前页面没有可识别的文章区域。请手动导入所需正文。": "No article found. Import the text manually.",
    "正文过大，请分段导入。": "This page is too large. Import it in sections.",
    "只有标题或空白，无法提取正文。": "The page is blank or only contains a title.",
    "页面仍在加载或存在折叠内容。请展开后重试。": "Content is still loading or collapsed. Expand the text and try again.",
    "已找到正文后的时间或操作栏，请核对末段。": "A timestamp or toolbar follows the text. Check the last paragraph.",
    "尚未确认正文结尾，请核对末段。": "The ending is unverified. Check the last paragraph.",
    "当前页面结构复杂，无法安全提取。请手动导入所需正文。": "This page could not be read safely. Import the text manually.",
    build.FAILURE: FAILURE,
    "[视频封面]": "[Video poster]",
    "[视频]": "[Video]",
    "正文格式无法读取，请改用 Mac 导入。": "Could not read the page format. Import it on your Mac.",
    "captured.warning.includes('折叠')": "captured.warning.includes('collapsed')",
    "页面存在折叠或尚未加载的段落。请展开全文并滚动至文末后重试。":
        "Some paragraphs are collapsed or still loading. Expand the text and scroll to the end before trying again.",
    "当前页面只有标题或缺少可见正文。请打开文章后重试。":
        "Only the title is visible or the article body is missing. Open the article and try again.",
    "末段看起来可能被截断，请在文章页面确认并展开全文。":
        "The ending may be cut off. Open the article and expand the full text.",
    "完整性 Unknown · Safari 可见正文。": "Completeness unknown. Only text visible in Safari was captured. ",
    "原文 <": "Source <",
    "无法转换这篇正文。请改用 Mac 导入。": "Could not convert this article. Import it on your Mac.",
}


def _safari_script(source):
    for original, translation in SAFARI_COPY.items():
        if source.count(original) != 1:
            raise ValueError(f"Review the changed Safari script literal {original!r}")
        source = source.replace(original, translation)
    if HAN.findall(source) != ["显示更多", "展开全文"]:
        raise ValueError("Review Safari messages and multilingual truncation patterns")
    return source


def _english(value):
    if isinstance(value, str):
        if value in STRINGS:
            return STRINGS[value]
        if HAN.search(value):
            raise ValueError(f"Missing shortcut translation for {value!r}")
    if isinstance(value, list):
        return [_english(item) for item in value]
    if isinstance(value, dict):
        if value.get("WFSerializationType") == "WFTextTokenString":
            token = value["Value"]
            if "attachmentsByRange" in token:
                # Recompute Apple's UTF-16 range after translating either side.
                ref, = token["attachmentsByRange"].values()
                prefix, suffix = token["string"].split("\ufffc")
                return build.token(_english(prefix), _english(ref), _english(suffix))
        return {key: _safari_script(item) if key == "WFJavaScript" else _english(item)
                for key, item in value.items()}
    return value


def url_shortcut():
    model = _english(build.url_shortcut())
    questions = model["WFWorkflowImportQuestions"]
    if [q["ActionIndex"] for q in questions] != [0, 1]:
        raise ValueError("Expected a Mac address and a pairing code")
    for question in questions:
        action = model["WFWorkflowActions"][question["ActionIndex"]]
        if question["DefaultValue"] != "" or action["WFWorkflowActionParameters"]["WFTextActionText"] != "":
            raise ValueError("Refusing to build a configured shortcut")
    return model


def safari_shortcut():
    return _english(build.safari_shortcut())


def check_shortcut():
    return _english(build.check_shortcut())


def main():
    builders = {"url": url_shortcut, "safari": safari_shortcut, "check": check_shortcut}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=builders)
    parser.add_argument("--sign", action="store_true",
                        help="Send the blank templates to Apple for validation and signing.")
    args = parser.parse_args()
    for mode, make in builders.items():
        if args.only and mode != args.only:
            continue
        model = make()
        name = model["WFWorkflowName"]
        if args.sign:
            path = build.HERE / (name + ".shortcut")
            with tempfile.TemporaryDirectory(dir=build.HERE) as folder:
                source = Path(folder, path.name)
                source.write_bytes(plistlib.dumps(model, fmt=plistlib.FMT_BINARY))
                signed = Path(folder, "signed.shortcut")
                subprocess.run(["shortcuts", "sign", "--mode", "anyone", "--input", source,
                                "--output", signed], check=True)
                signed.chmod(0o644)
                signed.replace(path)
        else:
            path = build.HERE / (name + ".plist")
            path.write_bytes(plistlib.dumps(model, sort_keys=False))
        print(path)


if __name__ == "__main__":
    main()
