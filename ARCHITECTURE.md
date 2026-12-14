# 架构与接口

## 从 X App 分享到独立快捷指令

[「X 传给 AI」](ios/x_direct.py) 用 Apple 快捷指令的共享表单接收 URL 或文本。在本地提取标准帖子网址和数字 ID，向固定的 `https://api.fxtwitter.com/status/{id}` 发一次 GET。核对返回编号，Article 按顺序合并正文块，其他帖子取主帖文本。附上图片链接，核对预览后可通过系统分享文本或 Markdown 文件。独立入口不连 Mac、不使用其缓存或配置。来源单一且不展开引用与线程，始终标注完整性未知。需要交叉验证时可改用下方 Mac 服务。

两版都拦截显式标记为截断的内容、仅有链接的正文和展开提示。以省略号结尾的普通配文需要同时满足三个条件才继续。结构化配图中有符合格式的 X 图片地址，未检测到长帖标记，原始文本的省略号后仅有媒体占位短链。文章正文和无图帖仍执行原有截断检查。

同一生成器加 `--quick` 生成「X 快传」。菜单显示账号与最多 56 字符的开头。复制分支设置本机剪贴板后打开 iOS 版 ChatGPT 并停止，无自动发送动作。其他选项在菜单外共用一次系统分享。对具有受支持配图的帖子，菜单还显示图片数量和可选的图片文字识别。只有选择此项时才按序下载 `media.photos` 中匹配 `https://pbs.twimg.com/media/` 规则的图像，调用系统识别动作并把逐图结果附在原文后。不跟随正文或识别结果中的链接。

## Mac 服务的一次解析经过哪些步骤

1. [network.py](readbridge/network.py) 检查 URL。X 分享链接保留原始来源，移除跟踪查询和片段。标准化域名、账号大小写和媒体子路径。普通 URL 保留业务查询。
2. [store.py](readbridge/store.py) 用标准化 URL 合并并发请求。最多 4 个执行槽，最多 32 个不同 URL 在途。完整的公开结果可复用 1 小时，过期只影响复用，历史一直保留到主动清空。刷新失败会取消旧结果的复用资格。手工和浏览器导入不参与 URL 缓存命中。
3. [pipeline.py](readbridge/pipeline.py) 选择首个接受 URL 的 PlatformAdapter，按来源尝试并记录耗时、状态和原因。总预算约 30 秒。连接错误和 502、503、504 在本阶段预算内重试一次。更短的镜像结果不能覆盖已读到的线程、引用或长文。明确受保护、原站标记不可访问时停止自动读取。
4. [x.py](readbridge/x.py) 从公开页面中的 JSON 字符串解码已随页面下发的帖子，不执行脚本，不调用登录接口。核对目标 ID，优先采用 NoteTweet 正文。解析同作者 SelfThread、引用、外链、图片、视频封面与可用 MP4。作者直接回复信号可触发一次镜像线程交叉核对。最多保留 100 条线程候选、5 层引用，回引首帖时去除递归路径。平台未返回的更早或更晚内容无法推断。
5. [article.py](readbridge/article.py) 处理 X Articles 的段落块、标题、列表、引文、行内样式、链接实体、插图、代码、分隔线与视频。偏移以 UTF-16 单元换算。优先比对原站 plain_text 与逐块换行拼接结果。镜像没有该字段时要求标题、作者、时间、多个唯一块键、正文开头匹配预览、长度显著超出预览、无明确截断及未解析项。此时是结构性判断，不能证明原站没有隐藏段落。
6. [dom.py](readbridge/dom.py) 对普通页面优先使用 article / main，其次使用 Readability。浏览器需要用户点击授权，扩展只发可见内容片段。Safari 直接快捷指令不接入服务，始终提示人工核对。普通页面的 Complete 依赖语义区块、段落、长度与未发现截断信号，属于启发式判断。已知 JS 占位、登录、仅标题和 OG 卡片不通过。
7. [model.py](readbridge/model.py) 定义 ContentDocument。text / markdown 只表示正文，引用和线程是独立的子文档。[export.py](readbridge/export.py) 输出文件时加入标题、作者、原始链接、警告、引用与线程。JSON 不要求调用方逆向解析 Markdown。Markdown 渲染禁用原始 HTML，外链再次过滤。阅读页服务端渲染，仅管理及分享控件使用脚本。

## 数据来源和可扩展性

| 阶段 | 默认超时 | 可用内容 |
| --- | ---: | --- |
| x-public | 11 秒 | X 公开页面中的帖子、长帖、Article、引用与线程 |
| fx | 9 秒 | FxEmbed 公开结构化结果 |
| vx | 7 秒 | VxTwitter 公开帖子及媒体，文章可能仅有预览 |
| fx-thread | 6 秒 | 有作者自回复信号时，补查同作者后续内容 |
| web | 10 秒 | 普通网页或已有 X 页面的静态正文 |
| browser、safari、manual | 各 6 秒 | 授权导入的 DOM 或粘贴文本，不会自动打开个人浏览器 |

扩展平台时在 [pipeline.py](readbridge/pipeline.py) 实现 accepts、stages、resolve 三个方法。将适配器放在 WebAdapter 前，阶段声明唯一来源名、能力和超时。网络统一走 download / fetch，结果使用 ContentDocument，维护证据与警告。在 tests 加入正常、截断、访问受限和跨来源降级用例。新平台须同时补充规范化规则及类型显示。没有内置浏览器登录态提取器。

## API

请求体采用 UTF-8 JSON，所有者局域网请求用 Authorization 的 Bearer 配对码。环回网页无需配对，扩展来源即使在本机也必须带码。局域网浏览器配对后用 HttpOnly、SameSite=Strict 的短期本地会话。此凭据仅用于本服务，与来源站点无关。

| 路由 | 行为 |
| --- | --- |
| POST /api/resolve | 同步返回 ContentDocument，请求含 url 和可选 refresh |
| POST /api/tasks | 同样输入，202 返回任务 id |
| GET /api/tasks/{id} | running、done 或 error，完成后有 document_id 和完整性状态 |
| POST /api/shortcut | 同样输入，text/plain 返回完整 Markdown，其他状态返回固定错误前缀 |
| POST /api/import | url、html 或 text 二选一、source 取 manual / safari / browser，纯文本仅限 manual |
| GET /api/documents/{id} | 结构化 JSON |
| GET /api/documents/{id}/markdown 或 /text | text/markdown 或 text/plain，加 ?download=1 下载 |
| GET /api/documents/{id}/html | 无脚本语义 HTML |
| GET /api/documents/{id}/zip | 根文档附图包，1–30 张 X 主图，累计不超过 24 MB |
| GET /api/documents/{id}/images/{index} | 只按文档内已有的 X 图床地址读取，图片内存缓存上限 24 MB |
| GET /read/{id} | 带操作控件的服务端阅读页 |
| POST /api/documents/{id}/shares | 仅 Complete，必须传 confirm 为 true，ttl 默认 1800 秒，范围 60–86400 |
| DELETE /api/documents/{id}/shares | 撤销该版本所有临时链接 |
| DELETE /api/cache | 清除文档、图片缓存、任务与所有分享授权 |
| GET /api/health | 当前并发量、各阶段能力、超时、执行次数和最近一次状态，不主动探测站点 |

```sh
curl --fail-with-body http://127.0.0.1:8765/api/resolve \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://x.com/thedankoe/status/2132159151375876178"}'
```

## 可选的只读分享模块

服务只在明确授权后签发 32 随机字节生成的临时访问串，SQLite 保存其 SHA-256 摘要和有效期。分享具体文档版本，不触发新抓取。仅持有账号和帖子号码无法读取。默认给出的 URL 是本机或局域网地址。

```text
/x/thedankoe/status/2132159151375876178?key=<临时访问串>
/x/thedankoe/status/2132159151375876178?key=<临时访问串>&fmt=md
/s/<临时访问串>?fmt=md
```

[public.py](readbridge/public.py) 可独立运行，只暴露授权阅读页和阅读样式表。默认不启动。仅在自己有权分享并已配置独立 HTTPS 入口时考虑使用。反向代理只指向只读实例，关闭含路径与查询的访问日志和中间缓存，不转发管理端口。仓库不提供托管服务。撤销不影响此前下载的副本。

```sh
.venv/bin/python -m uvicorn readbridge.public:app --host 127.0.0.1 --port 8767 --no-proxy-headers --no-access-log
```

## 防护与局限

- 只发出 HTTP(S) GET，限制标准端口，拒绝用户名密码、常见敏感查询、保留地址与危险协议。网络连接使用已校验的解析结果，每跳重新验证，禁止 HTTPS 降级。最多 3 次跳转，不继承环境代理和 Cookie。保留地址兼容机制只会重新查询域名，不连接保留地址。实现参考 [OWASP SSRF 防护指南](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) 和 [Cloudflare DNS JSON 说明](https://developers.cloudflare.com/1.1.1.1/encryption/dns-over-https/make-api-requests/dns-json/)。
- 请求体上限 2 MB，正文传输与解压后各限 4 MB，图片仅允许 pbs.twimg.com、验证类型及文件签名、每张限 6 MB。超时会结束等待，后台线程中的同步 HTML 解析无法强制中止。
- 清除脚本、表单、隐藏区域和事件属性，模板默认转义，限制 CSP、跨站来源与主机头。没有对外执行文章内容的工具。无法保证下游 AI 忽略文章中的指令。URL 和文章可能含敏感信息，请勿盲目授权分享。
- 应用日志只记阶段、结果与时长，关闭 HTTP 访问日志。默认本机其他进程可访问本机服务。LAN 模式仅绑定回环和一个私网 IPv4，属于单人可信网络用法。未提供多用户隔离、数据库加密、自动清理历史或生产级公网托管。
- 进程内任务、会话、去重及健康记录只支持单实例，重启清除。SQLite 中的历史和未过期分享授权保留。外部页面、平台策略或镜像字段变更会造成降级。

## 技术调研与许可

核对了仓库与本机安装包元数据。下表列出直接依赖与关键参考，两个 requirements 文件记录安装版本。

| 项目 | 许可或范围 | 使用方式 |
| --- | --- | --- |
| [X oEmbed](https://docs.x.com/x-for-websites/oembed-api) | 公开嵌入接口 | 仅作验收对照，不能证明文章全文完整 |
| [FxEmbed](https://github.com/FxEmbed/FxEmbed) | MIT | 仅查询公开 JSON，未打包服务器代码 |
| [BetterTwitFix](https://github.com/dylanpdx/BetterTwitFix) | 仓库标注 WTFPL | VX 的开源参考，未复制代码或假定线上服务与仓库版本相同 |
| [readability-lxml](https://github.com/buriy/python-readability) | Apache-2.0 | 普通网页正文提取 |
| [markdownify](https://github.com/matthewwithanm/python-markdownify)、markdown-it-py | MIT | 导入转换、纯服务端渲染 |
| FastAPI、Pydantic、Beautiful Soup | MIT | 本地接口、模型和 HTML 解析 |
| Uvicorn、lxml、Jinja2 | BSD 系列 | 运行、解析及模板 |
| aiohttp、certifi | Apache-2.0 AND MIT、MPL-2.0 | 限制出站访问和证书校验 |
| Playwright | Apache-2.0 | 仅开发测试，不作为服务端登录浏览器 |

浏览器与快捷指令的接口依据和许可见 [扩展](docs/EXTENSION.md) 与 [iPhone 配置](docs/IPHONE.md)。代码许可证不授予文章及媒体的再发布权。联网测试取得的内容仅供本地验收，请勿将样例或本地数据库作为公开镜像。
