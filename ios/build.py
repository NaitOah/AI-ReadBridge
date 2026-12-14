"""Generate blank iOS share-sheet shortcuts. No pairing data belongs here."""
from __future__ import annotations

import argparse
import plistlib
import subprocess
import tempfile
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

HERE = Path(__file__).resolve().parent
URL_NAME = "AI ReadBridge"
SAFARI_NAME = "AI ReadBridge Safari"
CHECK_NAME = "ReadBridge Input Check"
# Shortcuts stores its built-in palette as RRGGBBAA.
ICON_COLORS = {
    URL_NAME: 0x3871DEFF,
    SAFARI_NAME: 0x1B9AF7FF,
    CHECK_NAME: 0x000000FF,
}
FAILURE = "AI ReadBridge 未获取正文"
INPUT = {"Type": "ExtensionInput"}
SAFARI_PAGE = "WFSafariWebPageContentItem"


def attachment(ref):
    return {"WFSerializationType": "WFTextTokenAttachment", "Value": ref}


def token(prefix="", ref=None, suffix=""):
    value = {"string": prefix}
    if ref:
        # Apple's attributed string offsets use UTF-16 code units.
        pos = len(prefix.encode("utf-16-le")) // 2
        value = {
            "string": prefix + "\ufffc" + suffix,
            "attachmentsByRange": {"{%d, 1}" % pos: ref},
        }
    return {"WFSerializationType": "WFTextTokenString", "Value": value}


def field(name, value):
    return {
        "WFSerializationType": "WFDictionaryFieldValue",
        "Value": {"WFDictionaryFieldValueItems": [
            {"WFItemType": 0, "WFKey": token(name), "WFValue": value}
        ]},
    }


class ShareShortcut:
    def __init__(self, name, classes):
        self.actions = []
        self.questions = []
        self.name = name
        self.data = {
            "WFWorkflowName": name,
            "WFWorkflowTypes": ["ActionExtension"],
            "WFWorkflowClientVersion": "2600.0",
            "WFWorkflowMinimumClientVersion": 900,
            "WFWorkflowMinimumClientVersionString": "900",
            "WFWorkflowHasShortcutInputVariables": True,
            "WFWorkflowInputContentItemClasses": classes,
            "WFWorkflowOutputContentItemClasses": [],
            "WFWorkflowIcon": {
                "WFWorkflowIconGlyphNumber": 59726,
                "WFWorkflowIconStartColor": ICON_COLORS[name],
            },
            "WFWorkflowActions": self.actions,
            "WFWorkflowImportQuestions": self.questions,
        }

    def uid(self, purpose):
        return str(uuid5(NAMESPACE_URL, f"{self.name}/{len(self.actions)}/{purpose}")).upper()

    def step(self, identifier, output=None, **params):
        if output:
            params["UUID"] = self.uid(identifier)
            params["CustomOutputName"] = output
        self.actions.append({
            "WFWorkflowActionIdentifier": f"is.workflow.actions.{identifier}",
            "WFWorkflowActionParameters": params,
        })
        if output:
            return {"OutputName": output, "OutputUUID": params["UUID"], "Type": "ActionOutput"}

    def setting(self, name, prompt):
        self.questions.append({
            "ActionIndex": len(self.actions),
            "Category": "Parameter",
            "ParameterKey": "WFTextActionText",
            "Text": prompt,
            "DefaultValue": "",
        })
        return self.step("gettext", name, WFTextActionText="")

    def stop_if(self, ref, message, check=101, **extra):
        group = self.uid("guard")
        self.step("conditional", GroupingIdentifier=group, WFControlFlowMode=0,
                  WFInput={"Type": "Variable", "Variable": attachment(ref)},
                  WFCondition=check, **extra)
        self.step("showresult", Text=message)
        self.step("exit")
        self.step("conditional", GroupingIdentifier=group, WFControlFlowMode=2)

    def finish(self, response):
        text = self.step("detect.text", "Markdown", WFInput=attachment(response))
        self.stop_if(text, "返回内容为空，请检查连接或重新载入网页。")
        self.stop_if(text, token(ref=text), check=8, WFConditionalActionString=FAILURE)
        self.step("previewdocument", WFInput=attachment(text))
        group = self.uid("format")
        labels = ["分享文本", "分享 .md 文件"]
        self.step("choosefrommenu", GroupingIdentifier=group, WFControlFlowMode=0,
                  WFMenuPrompt="已核对来源、正文和末段？",
                  WFMenuItems=[{"WFItemType": 0, "WFValue": label} for label in labels])
        for index, label in enumerate(labels):
            self.step("choosefrommenu", GroupingIdentifier=group, WFControlFlowMode=1,
                      WFMenuItemTitle=label, WFMenuItemAttributedTitle=label)
            value = text
            if index:
                value = self.step("setitemname", "Markdown 文件", WFInput=attachment(text),
                                  WFName="ReadBridge.md", WFDontIncludeFileExtension=False)
            self.step("share", WFInput=attachment(value))
        self.step("choosefrommenu", GroupingIdentifier=group, WFControlFlowMode=2)
        return self.data


def url_shortcut():
    workflow = ShareShortcut(URL_NAME, ["WFURLContentItem", "WFStringContentItem", SAFARI_PAGE])
    base = workflow.setting("Mac 地址", "填入 Mac 启动时显示的局域网地址，含 http:// 和端口，末尾不加 /")
    code = workflow.setting("配对码", "填入 Mac 显示的配对码，不含 Bearer。请勿转发配置后的快捷指令。")
    workflow.stop_if(base, "请在快捷指令的第一个文本框填入 Mac 的局域网地址。")
    workflow.stop_if(code, "请在快捷指令的第二个文本框填入配对码。")
    links = workflow.step("detect.link", "链接", WFInput=attachment(INPUT))
    workflow.stop_if(links, "请从 X 或 Safari 分享一个网页链接。")
    link = workflow.step("getitemfromlist", "原文链接", WFInput=attachment(links),
                         WFItemSpecifier="First Item")
    response = workflow.step(
        "downloadurl", "解析结果",
        WFURL=token(ref=base, suffix="/api/shortcut"),
        WFHTTPMethod="POST",
        WFHTTPBodyType="JSON",
        WFHTTPHeaders=field("Authorization", token("Bearer ", code)),
        WFJSONValues=field("url", token(ref=link)),
    )
    return workflow.finish(response)


def safari_script():
    capture = (HERE.parent / "extension/web/capture.js").read_text(encoding="utf-8").strip()
    render = (HERE / "markdown.js").read_text(encoding="utf-8")
    return "const captured = " + capture.rstrip(";") + ";\n" + render


def safari_shortcut():
    workflow = ShareShortcut(SAFARI_NAME, [SAFARI_PAGE])
    response = workflow.step(
        "runjavascriptonwebpage", "Safari 正文", WFInput=attachment(INPUT),
        WFJavaScript=safari_script(),
    )
    return workflow.finish(response)


def check_shortcut():
    workflow = ShareShortcut(CHECK_NAME, [
        "WFURLContentItem", "WFStringContentItem", SAFARI_PAGE, "WFRichTextContentItem",
        "WFArticleContentItem", "WFImageContentItem", "WFGenericFileContentItem",
    ])
    kind = workflow.step("getitemtype", "输入类型", WFInput=attachment(INPUT))
    workflow.step("showresult", Text=token("快捷指令收到的输入类型为 ", kind))
    return workflow.data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sign", action="store_true",
                        help="Send the blank shortcut templates to Apple for validation and signing.")
    parser.add_argument("--only", choices=["url", "safari", "check"])
    args = parser.parse_args()
    for mode, build in [("url", url_shortcut), ("safari", safari_shortcut), ("check", check_shortcut)]:
        if args.only and args.only != mode:
            continue
        output = build()
        name = output["WFWorkflowName"]
        if not args.sign:
            path = HERE / (name + ".plist")
            path.write_bytes(plistlib.dumps(output, sort_keys=False))
            print(path)
            continue
        with tempfile.TemporaryDirectory(dir=HERE) as tempdir:
            source = Path(tempdir, name + ".shortcut")
            signed = Path(tempdir, "signed.shortcut")
            source.write_bytes(plistlib.dumps(output, fmt=plistlib.FMT_BINARY))
            subprocess.run(["shortcuts", "sign", "--mode", "anyone", "--input", source,
                            "--output", signed], check=True)
            dest = HERE / source.name
            signed.chmod(0o644)
            signed.replace(dest)
            print(dest)


if __name__ == "__main__":
    main()
