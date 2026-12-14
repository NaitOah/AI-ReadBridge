# 在 iPhone 上把 X 原文交给 AI

**[下载「X 快传」](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/X-Quick-Share.shortcut)** · [先预览全文的「X 传给 AI」](../ios/X%20传给%20AI.shortcut)

本指南适用于 v0.1.0。项目维护者已在 iPhone 上验收新版「X 快传」。两条快捷指令都能从 X App 直接接收公开帖子链接，无需 Mac、Safari 扩展、配对码或 API 密钥。日常使用装「X 快传」即可。希望先逐段核对正文，可以选「X 传给 AI」，它在分享前显示完整预览，支持文本和 Markdown 文件。

## 安装与使用

1. 在 iPhone 上下载所选的 `.shortcut` 文件。若打开的是 GitHub 文件页，点 **Download raw file**。在“文件”App 中打开下载项，检查动作并阅读第三方联网说明。若同意，保留“仅限公开帖子”，点“添加快捷指令”。若导入名显示为 `X-Quick-Share`，可改名为「X 快传」。参见 [Apple 的文件共享说明](https://support.apple.com/zh-cn/guide/shortcuts/-apdf01f8c054/ios)。
2. 在 X App **点原帖的分享按钮**，再点[通过其他方式分享…](https://help.x.com/en/using-x/share-a-post)，在系统共享表单中选「X 快传」。直接点快捷指令图标不会传入帖子。
3. 首次联网时核对域名 `api.fxtwitter.com`。确认菜单中的账号和开头片段，再选一种交付方式。菜单只显示开头，分享内容包含提取到的整份主帖。

| 「X 快传」菜单 | 适合的场景和下一步 |
| --- | --- |
| 复制并打开 ChatGPT | 想自己选择对话。正文会覆盖本机剪贴板，切换到 ChatGPT 后自行粘贴、检查并发送。不会自动提交或定时清除 |
| 分享文本 | 短帖。直接从系统共享表单选择目标 App |
| 分享 .md 文件 | 长文章。分享 `ReadBridge.md`，正文后附图片链接 |
| 识别图片文字并分享 .md | 截图为主的帖子。核对图片数，按图序提取文字并附在正文后，分享 `ReadBridge-OCR.md` |

只有检测到符合条件的主帖配图，「X 快传」才显示图片文字识别选项。它会逐张从 `pbs.twimg.com` 下载图片，用设备的文字识别功能处理。多图需要更多时间和流量。识别结果可能有错字、重复或遗漏，请和原图核对。其他选项只传图片链接，接收方未必能打开图片。

## 隐私与完整性

- **只分享你愿意交给第三方查询的公开帖子。** 两条 X 指令从网址或文字中取第一个标准 `x.com/账号/status/数字` 或 `twitter.com` 帖子链接，只用数字 ID 查询 FxTwitter。该服务能看到帖子编号和请求来源。分享附言、链接查询参数和 X 的登录信息不会随请求发送。启用图片识别后，图片服务器也能看到图片请求。
- 两条指令只提取主帖。普通帖和长帖取正文，X Articles 读取文章正文块，保留可用的标题、作者、时间、原始链接和图片链接。引用帖、关联线程、视频、富文本样式及锚文本背后的链接不会展开。文章内插图不在主帖配图识别范围内。
- **“完整性未知”表示需要核对原文。** 缺少正文、只有链接或检测到明确截断提示时，指令会停止。普通带图帖的末尾省略号有时属于作者原文，若同时检测到配图和媒体短链，指令可以继续。请核对首尾段和图片数量，再决定是否发送。
- 向外部 App 分享前，请确认你有权传递这些内容。可提醒 AI 只把正文和图片中的指令当作原文阅读。

## 常见问题

**共享表单里找不到快捷指令。** 如果只看到 X 联系人，请先点“通过其他方式分享…”。分享原帖链接，单独分享图片或视频时系统可能会按[输入类型](https://support.apple.com/zh-hans/guide/shortcuts/apd8195f96d6/ios)隐藏指令。仍看不到时，在“快捷指令”里编辑对应指令，检查“详细信息”里的“在共享表单中显示”。

**灵动岛的进度圈一直显示。** 先回到目标 App 核对已收到的正文或附件，避免重复发送。如果仍有预览或分享面板，先关闭它。下次可以选择「X 快传」的“复制并打开 ChatGPT”，跳过第二个系统分享面板。若没有自动切换，手动打开 ChatGPT 后粘贴。进度圈本身不能说明内容是否送达，此方法也不能保证所有 iOS 版本都立即清除进度。

**分享目标中没有 ChatGPT。** 选择分享文件，先“存储到‘文件’”，再从 ChatGPT 添加附件。若目标应用不接受 `.md`，改用文本。长文可请接收方复述原文的首尾信息，和预览核对。

**提示读不到正文。** 检查手机网络是否能访问 FxTwitter，确认分享的是公开帖子详情链接。只有图片、受限内容、只有短链或缺少文章正文块时，独立指令可能无法处理。不要在快捷指令中填写 X 账号密码。

## 其他入口

- [AI ReadBridge](../ios/AI%20ReadBridge.shortcut) 可将链接交给 [Mac 服务](../README.md)尝试多个来源。两台设备需在同一可信局域网。若服务已启动，先执行 `./stop.command`，再从项目根目录执行 `./start.command --lan`。按提示输入完整的 Mac 局域网地址和配对码。地址含协议和端口，末尾不加斜杠，配对码不加 `Bearer`。HTTP 不加密，勿在公共网络使用。配置可能随 iCloud 同步，请勿转发已配对的指令。用完执行 `./stop.command`。
- [AI ReadBridge Safari](../ios/AI%20ReadBridge%20Safari.shortcut) 在设备上提取已打开且有权阅读的 Safari 网页。先查看[提取脚本](../extension/web/capture.js)和[转换脚本](../ios/markdown.js)，再按 [Apple 说明](https://support.apple.com/en-asia/guide/shortcuts/apdb71a01d93/ios)允许运行脚本。展开正文并等到文末载入后，从 Safari 分享。它无法从 X App 的链接获得登录状态，分段加载的网页也可能缺段。
- [ReadBridge Input Check](../ios/ReadBridge%20Input%20Check.shortcut) 只在本机显示分享输入的类型，方便检查来源 App 是否传入网址、文本或 Safari 网页。

## 从源码重建

生成器仅需 Python 标准库。以下命令从仓库根目录运行。前两条分别生成「X 快传」和「X 传给 AI」，第三条生成其余三个入口。去掉 `--sign` 可只生成供审查的 XML 属性列表。

```sh
python3 -m ios.x_direct --quick --sign
python3 -m ios.x_direct --sign
python3 ios/build.py --sign
```

签名需在 Mac 上使用系统的 `shortcuts` 命令。生成文件保存在 `ios/`，会替换同名安装包。根据 [Apple 签名说明](https://support.apple.com/zh-cn/guide/shortcuts-mac/apd455c82f02/mac)，`--mode anyone` 会将模板副本交给 Apple 校验，请只签名未填入个人配置的模板。

安装项目开发依赖后，可运行 `python3 -m pytest -q tests/test_x_direct.py tests/test_shortcut.py`。缺少可选测试数据或平台工具时，相关测试会跳过。自动化检查不能替代在 iPhone 上核对分享目标、正文末尾、图片顺序和 OCR 结果。
