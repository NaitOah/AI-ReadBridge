# 从当前浏览器页面读取正文

从 X App 分享链接时，先用 [iPhone 快捷指令](IPHONE.md)。若文章已在 Safari 中打开，同一份提取脚本也可直接通过 **AI ReadBridge Safari** 快捷指令运行，无需安装扩展。下面的扩展适合在浏览器里预览正文、导入 Mac、生成带来源的 Markdown。

## Mac 快速试用

- **Safari**　打开“设置”→“高级”，按需显示网页开发者功能。进入“开发者”→“添加临时扩展”，选择项目下的 [extension/web](../extension/web/) 目录，按系统提示授权。确认载入的是自己检查过的代码。临时安装在退出 Safari 或 24 小时后移除，见 [Apple 运行指南](https://developer.apple.com/documentation/safariservices/running-your-safari-web-extension)。
- **Chrome**　在地址栏打开 `chrome://extensions`，开启开发者模式，选“加载已解压的扩展程序”，选择同一个 `extension/web` 目录。可在浏览器工具栏固定 AI ReadBridge，完成试用后在扩展管理页移除。
- 仅预览、复制或保存本地文本无需启动 Mac 服务。若需要带格式、图片及来源的 Markdown，在项目目录执行 `./start.command`。当前版本使用端口 8765。

打开 [Dan Koe 的文章](https://x.com/thedankoe/status/2132159151375876178) 或其他已获授权的正文页。手动展开内容，等待末段和图片加载。点击扩展并按需允许本次页面访问。预览显示可见文本，一并保留来源和提示。预览不足时，回原网页确认是否漏段，然后点“重新读取”。

点击“连接 Mac”并核对地址。首次启动服务后，项目根目录会生成 `.local/pairing.txt`。在 Finder 中打开项目，按 ⇧⌘. 显示隐藏文件，打开该文件查看配对码。只在扩展的配对框内填写，不要输入 X 密码或网站凭据。勾选记住配对码会将它明文保存在本机扩展存储，取消勾选即清除。服务配对码变更后需重新填写。

点击“发送到 Mac，生成 Markdown”。检查状态、警告和文末，再复制、保存文件或调用系统分享菜单。若页面没有分享按钮，说明该环境未提供 Web Share 接口。阅读页可能再次要求配对。只有目标出现在系统菜单中且实际收到全文时，才算成功交给了目标应用。

## iOS Safari 和 Mac 的 Xcode 工程

[生成脚本](../extension/package-safari.command) 使用 [Apple Safari Web Extension Packager](https://developer.apple.com/documentation/safariservices/packaging-a-web-extension-for-safari)。在安装了完整 Xcode 和 Python 3 的 Mac 上，从项目根目录运行以下命令。每次打包会在 `.local/extension/` 下新建目录并复制扩展源码，不会覆盖其他工程或自动安装。

```sh
./extension/package-safari.command
```

无参数时仅连接 Mac 自己的 `127.0.0.1`。iPhone 上这个地址指手机自身。要在 iPhone 上提交到 Mac，先按照 [iPhone 配置](IPHONE.md) 在可信局域网启用 `./start.command --lan`，再传入 Mac 实际的局域网 IPv4 地址。下面是示例地址。

```sh
./extension/package-safari.command 192.168.1.42
```

1. 打开输出路径中的 `ReadBridge.xcodeproj`。选择 `ReadBridge (iOS)` 或 `ReadBridge (macOS)`。
2. 对于 iPhone，按 Apple [真机部署说明](https://developer.apple.com/documentation/safariservices/running-your-safari-web-extension) 准备合适的开发者资格和签名。在 App 与 Extension 两个 target 的 Signing & Capabilities 中选择自己的团队和可用的 bundle identifier，保持扩展标识以 App 标识加点号开头。选择已连接的设备，运行宿主 App。当前交付物未用开发者身份签名。
3. 在 iPhone Safari 的“更多”→“扩展”中启用 ReadBridge，允许当前网页及对应 Mac 地址，按需授予本地网络权限。真机如无法联网，仍可用预览文本或 Safari 本地快捷指令。Mac 则在 Safari 设置的扩展页启用。
4. IP 变化后，确认地址仍属于自己的电脑，使用新地址重新生成并安装。HTTP 不加密正文或配对码，切勿在公共网络使用。不要做公网端口转发。

## 数据范围

- [权限配置](../extension/web/manifest.json) 仅声明临时页面访问、脚本执行、本机扩展存储及一个固定服务主机，无常驻页面脚本，不申请 Cookie 权限。见 [Apple 扩展权限](https://developer.apple.com/documentation/safariservices/managing-safari-web-extension-permissions) 与 [Chrome activeTab](https://developer.chrome.com/docs/extensions/develop/concepts/activeTab)。
- [capture.js](../extension/web/capture.js) 只在用户打开扩展或重新读取时处理当前顶层页面。X 优先按帖子 ID 匹配，兼容阅读视图和公开文章正文容器，保留可见的引用与至多 20 条紧邻同作者后续帖。相邻同作者未必证明是完整会话，未渲染的前文、后续内容和内嵌框架不在覆盖范围。
- 检查页面完成状态、正文后是否有可见时间或互动栏、展开和加载标记。发现文章尾部信号才加入 `data-rb-end`，由服务结合作者、标题、正文长度和结构判断。页面改版、遮挡与虚拟滚动都可能造成遗漏，预览中的尾部提示仅供核对。
- 清洗时按允许列表重建片段，排除表单、脚本、可识别的隐藏区域、事件属性、非 HTTP(S) 链接及大部分查询参数。只保留 X 图片的少量尺寸和格式参数。含查询参数的普通网址、签名媒体链接或仅提供 blob 源的视频可能不可用。原文中可见的私人信息和网址路径仍可能被保留，请在发送前检查。
- [popup.js](../extension/web/popup.js) 在主动发送时用扩展自身的网络请求提交 `{url, html, source}` 到 `/api/import`，随后从 `/api/documents/{id}/markdown` 获取含来源和引用的文件内容。请求不带网站 Cookie 或 Referer，不跟随跳转，20 秒超时。局域网构建仅接受 RFC 1918 IPv4 地址。正文和配对码不会写入待打包的源文件。

## 离线测试

使用 Python 3.12，从项目根目录执行以下命令。已有项目虚拟环境时可跳过第一行。如果使用 uv 创建的虚拟环境且未安装 pip，将第二行改成 `uv pip install --python .venv/bin/python -r requirements-dev.txt`。首次安装开发依赖和浏览器需要联网。Linux 如缺少浏览器系统库，可使用 [Playwright 的 `--with-deps` 选项](https://playwright.dev/python/docs/ci)。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.local/extension/browsers"
.venv/bin/python -m playwright install --no-shell chromium
.venv/bin/python -m pytest -q -rs tests/test_extension.py tests/test_extension_popup.py
```

[DOM 测试](../tests/test_extension.py) 使用隔离的 Chrome 或 Chromium 会话并禁用页面脚本和外部请求。[弹窗测试](../tests/test_extension_popup.py) 在临时 Chromium 配置中加载真实 Manifest V3 扩展，通过模拟 HTTP 路由检查发送前无请求、配对失败、重新配对、导出、清除已保存配对码及 320 像素深色布局。详见 [Playwright 扩展测试说明](https://playwright.dev/python/docs/chrome-extensions)。

新克隆的仓库不附带第三方文章原文。两项依赖本地真实网页片段的回放会跳过，其余扩展测试均使用合成页面，无需启动服务、登录 X 或配置配对码。

## 可选的本地回放与验证范围

回放需要自行准备有权使用的首例公开网页 HTML，保存到 `.local/probes/x.res`。该测试检查特定版本的正文哈希，网页内容或结构变动可能导致结果不同。请勿提交本地副本、配对码或运行日志。

在首例网页的独立文章片段上，两个视口均提取到 105 个段落、15 个列表项、5 个引用、6 张图片。正文容器原始文本与提取文本均为 19,588 个字符，按 Python 字符串计算，去除空白并经服务解析后为 16,148 个字符。完整静态 HTML 中，未经网页脚本挂载的隐藏容器会被跳过。

[真实 HTTP 联调](../tests/extension_live.py) 已单独通过。临时 Chromium 扩展副本仅将端口改为 8766，并为离线回放的 X 页面声明主机权限，测试时禁用原网页脚本，拦截外部请求。实际调用 Mac 上的导入和 Markdown 接口，返回 Complete、16,148 个非空白正文字符，导出含标题、来源和 6 张图片链接的 21,156 字符 Markdown。此测试没有验证点击浏览器工具栏后的首次授权、真实 Safari 或系统分享菜单。

如需复核，在项目根目录用单独终端运行测试服务。服务会在 `.local/live/` 下生成独立的测试数据库和配对码。

```sh
RB_DIR=.local/live .venv/bin/python -m uvicorn readbridge.main:app --host 127.0.0.1 --port 8766 --no-proxy-headers --no-access-log
```

在另一终端进入项目根目录执行下方命令，每次运行会新增一条导入记录。测试结束后在服务终端按 Control-C 停止。

```sh
.venv/bin/python tests/extension_live.py
```

macOS 和 iOS 通用设备目标均通过了 Xcode 27.2 未签名编译，App 中的 `capture.js` 与源码哈希一致。Safari 扩展安装、登录状态下的网页授权和真机分享仍需单独验证。

调研参考了 [x2markdown 的 MIT 说明](https://github.com/RuochenLyu/x2markdown) 和 [web-extract 的 X 结构观察](https://github.com/seyeeL/web-extract/blob/main/docs/sites.md)。后者采用 [PolyForm Noncommercial 1.0.0](https://github.com/seyeeL/web-extract/blob/main/LICENSE)。扩展自行实现提取逻辑，没有复制或打包这两个项目的代码。
