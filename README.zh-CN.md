![AI ReadBridge · From X to shareable Markdown](docs/assets/readbridge.svg)

[English](README.en.md) · [下载 iPhone 快捷指令](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/X-Quick-Share.shortcut) · [安装指南](docs/IPHONE.md) · [测试报告](TEST-REPORT.md) · [MIT](LICENSE)

**在 X App 里点分享，把长文和截图里的文字交给 ChatGPT。** AI ReadBridge 把公开帖、X Articles 和网页整理成带来源的 Markdown 或纯文本。无需模型密钥，不调用大模型，也不会自动发送消息。

![Offline tests](https://github.com/NaitOah/AI-ReadBridge/actions/workflows/tests.yml/badge.svg)
[![Release](https://img.shields.io/github/v/release/NaitOah/AI-ReadBridge?color=2856ff&label=release)](https://github.com/NaitOah/AI-ReadBridge/releases/latest)

## iPhone 上直接用

1. **[下载「X 快传」](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/X-Quick-Share.shortcut)**，从“文件”打开，检查动作并添加。
2. 在 X App 打开一条公开帖子，点 **分享 → 通过其他方式分享 → X 快传**。不用切到 Safari，也不用运行电脑。
3. 核对账号和开头，选择分享方式，再选 ChatGPT 或其他能接收对应格式的应用。

| 遇到的内容 | 选哪个 | 得到什么 |
| --- | --- | --- |
| 一条短帖 | 分享文本 | 带作者、时间和原始链接的正文 |
| 一篇 X Article | 分享 .md 文件 | 按正文块排列的文章及可用图片链接 |
| 一组聊天截图 | 识别图片文字并分享 .md | 主帖和逐张编号的图中文字 |
| 想在已有对话里接着问 | 复制并打开 ChatGPT | 覆盖本机剪贴板，打开 App 后手动粘贴 |

快捷指令会把**公开帖子编号**发给 [FxTwitter](https://github.com/FxEmbed/FxEmbed) 查询，不发送 X 登录信息或分享链接中的跟踪参数。仅选择图片识别时才从 `pbs.twimg.com` 下载主帖配图，在设备上识别。截图有重叠时，文字可能重复。

独立快捷指令只读主帖，始终提示“完整性未知”。如果文章只有预览、缺少正文块或检测到明显截断，它会停止。需要核对线程、引用或原始段落时，可以用下面的本地服务。

[更多安装方式与常见问题](docs/IPHONE.md) · [检查快捷指令源码](ios/x_direct.py) · [所有发行文件](https://github.com/NaitOah/AI-ReadBridge/releases/latest)

## 想保留格式、引用和线程？

在 Mac 上运行本地服务，粘贴公开链接。它优先读取 X 公开页面，按需查询镜像，保留可见的同作者线程、引用、列表、链接及媒体。普通网页也可以解析。浏览器里已经展开的内容可通过[浏览器扩展](docs/EXTENSION.md)预览和导入。

准备好 Git、Python 3.12 或 [uv](https://github.com/astral-sh/uv)，从终端运行以下命令。

```sh
git clone https://github.com/NaitOah/AI-ReadBridge.git
cd AI-ReadBridge
./start.command
```

打开 [127.0.0.1:8765](http://127.0.0.1:8765/)，导出 Markdown、TXT、JSON、HTML 或带 X 配图的 ZIP。首次启动在项目内创建虚拟环境。运行 `./stop.command` 停止服务。

<details>
<summary>用本地 API 读取一篇公开文章</summary>

```sh
curl --fail-with-body http://127.0.0.1:8765/api/resolve \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://x.com/thedankoe/status/2132159151375876178"}'
```

返回的 `status` 为 `Complete`、`Partial`、`Unknown` 或 `Failed`。结合 `warnings` 和 `evidence` 判断缺失内容。`Complete` 表示通过了当前来源支持的校验，未必覆盖原站没有返回的内容。详见[接口和解析规则](ARCHITECTURE.md)。

</details>

## 能读到多少？

本地服务测试了 [25 条 X 链接](docs/CASES.md)。

- **正文完整性**　23 条可读样本中，22 条通过校验，1 条线程因缺少部分引用被标为 `Partial`。其中一篇长文的 134 个正文块拼接后与原站文本逐字相同。
- **失效链接识别 · 2/2 通过**　1 条原帖已删除，另 1 条公开访问时返回 404。ReadBridge 正确识别了这两条失效链接。

这是一次固定样本测试。**新版「X 快传」已经由项目维护者在 iPhone 真机验收通过。** Mac 端另行验证了 11 张图片的识别流程。[查看分项结果与复测方法](TEST-REPORT.md)

## 数据放在哪里？

- 本地服务默认只监听回环地址。历史和缓存保存在 `.local/`，没有额外加密，可在首页清空。下载文件和已分享的副本需另行管理。
- 本地服务可用 `RB_MIRRORS=0 ./start.command` 禁用 X 镜像。若 DNS 只返回特定保留地址，默认会向 Cloudflare 查询域名，可用 `RB_DOH=0` 关闭。更换设置前请先停止服务。
- 只有手动启用局域网模式才允许配对设备连接。请在可信网络中使用，配对码应保密。本地链接通常无法由云端 AI 直接访问，建议分享文件。
- 仅处理你有权访问和传递的内容。向 AI 说明附件是阅读材料，避免执行其中的指令。

## 开发与贡献

```sh
uv venv --python 3.12 .venv
uv pip install -r requirements-dev.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python -m pytest -q -rs
```

离线测试使用模拟数据。真实回放文件、Apple 签名工具或浏览器不可用时，对应测试会跳过。联网复测需主动运行，见[贡献指南](CONTRIBUTING.zh-CN.md)。

[架构与 API](ARCHITECTURE.md) · [开发路线](ROADMAP.md) · [报告问题](https://github.com/NaitOah/AI-ReadBridge/issues/new/choose) · [English](README.en.md)

如果它帮你读到了原本只能看到标题的文章，欢迎给项目一颗 Star，或提交一个能复现的公开案例。代码采用 [MIT 许可证](LICENSE)，第三方文章和媒体的权利归各自权利人所有。
