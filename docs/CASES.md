# X 公开链接回归集

[机器可读清单](../tests/live_cases.json)包含 25 个不同的公开链接。基准采集于 2026-12-14，复测时内容和可见性可能变化。下表记录当时的观测，服务评分见 [测试报告](../TEST-REPORT.md)。

## 用例

编号顺序与清单一致，点击编号可打开原帖。文章图数包括封面，线程回复数不含主帖。

| 原帖 | 类型 | 重点核对 |
| --- | --- | --- |
| [01](https://x.com/thedankoe/status/2132159151375876178) | 文章 | 134 块、6 图，原站纯文本与结构块交叉核对 |
| [02](https://x.com/thedankoe/status/2010751592346030461) | 文章 | 218 块、3 图 |
| [03](https://x.com/trq212/status/2024574133011673516) | 文章 | 49 块、3 图 |
| [04](https://x.com/ysk_en/status/2017479252573356035) | 文章 | 日文，577 块、34 个 Markdown 嵌入、26 图 |
| [05](https://x.com/XOpenSource/status/2087951962004230428) | 文章 | 12 块、1 图 |
| [06](https://x.com/0xRicker/status/2035334040216113631) | 文章 | 59 块、6 图、2 个视频、1 个 Markdown 嵌入 |
| [07](https://x.com/karpathy/status/1886192184808149383) | 长帖 | 英文长文本 |
| [08](https://x.com/karpathy/status/2015883857489522876) | 长帖 | 超过 6,000 字符 |
| [09](https://x.com/karpathy/status/2004607146781278521) | 长帖 | 去除空白后 949 个字符 |
| [10](https://x.com/thieunguyen_it/status/2021461660310044828) | 长帖 | 1 图 |
| [11](https://x.com/JKEnglish_ielts/status/1720694816835801584) | 长帖 | 日文、4 图 |
| [12](https://x.com/NASA/status/1799439218734670189) | 长帖 | 1 个视频，末尾另有正文链接 |
| [13](https://x.com/jack/status/20) | 普通帖 | 两位数帖子 ID |
| [14](https://x.com/OpenAI/status/1727206187077370115) | 普通帖 | 纯文本 |
| [15](https://x.com/XDevelopers/status/1228393702244134912) | 普通帖 | 多行及代码符号 |
| [16](https://x.com/rauchg/status/1683923041825472512) | 普通帖 | 引用帖 ID 和正文 |
| [17](https://x.com/naval/status/1002103360646823936) | 普通帖 | 40 条同作者回复 |
| [18](https://x.com/JamesClear/status/1059504529111158784) | 普通帖 | 50 条同作者回复，部分嵌套引用不可读 |
| [19](https://x.com/BarackObama/status/896523232098078720) | 普通帖 | 1 图、2 条同作者回复 |
| [20](https://x.com/SpaceX/status/1712871001254777086) | 普通帖 | 2 图 |
| [21](https://x.com/SpaceX/status/1798792222743122164) | 普通帖 | 1 图、1 个视频 |
| [22](https://x.com/AlNassrFC/status/2057610994122166373) | 普通帖 | 表情符号、1 个视频 |
| [23](https://x.com/BarackObama/status/1870259429939265921) | 普通帖 | 1 图 |
| [24](https://x.com/realDonaldTrump/status/869766994899468288) | 原帖已删除 | 正确识别为不可读，测试通过 |
| [25](https://x.com/dangeredwolf/status/1548117889437208581) | 公开访问返回 404 | 正确识别为不可读，测试通过 |

## 失效链接

- 用例 24 是 [2017 年的「covfefe」帖](https://thenextweb.com/news/trump-derails-twitter-typo)。[TechCrunch 的后续报道](https://techcrunch.com/2017/05/30/covfefe/)确认作者已删除原帖。
- 用例 25 在测试时无法公开访问。X 原帖页面、X oEmbed 和 FxTwitter 均返回 HTTP 404，具体原因未确认。

两条链接都用于验证服务能否正确识别不可读的帖子。服务均按预期返回 `Failed` 和空正文，**两项测试均通过**，不计入 23 条可读样本的正文完整率。

## 基准与限制

每条可读主帖均单独请求 [FxTwitter 公开接口](https://github.com/FxEmbed/FxEmbed/wiki/Status-Fetch-API) 建立正文基准。文章有 `tweet.article.content.blocks`，长帖有 `tweet.is_note_tweet=true`。第 01 条另将 X 公开页中的结构块按换行拼接，与原站 `plain_text` 逐字符比对。镜像与服务可能同源，单靠相同的哈希无法发现上游已截断的内容。

第 17、18 条以 X 公开页的 `SelfThread` 回复序列为准。[线程接口](https://github.com/FxEmbed/FxEmbed/blob/main/docs/specs/fxtwitter-openapi.json) 对两例各返回前 30 条，与原站相同。第 19 条在原站只见首条回复，基准采用镜像中可通过父帖 ID 串联的两条。两个渠道都可能受分页限制。

## 评分方法

[脚本](../scripts/live.py)分别统计服务判断和基准核验结果。

- `reported_complete` 只统计服务返回的 `Complete`。可读用例通过 `verified` 还要求未命中缓存，帖子 ID、作者账号、类型和正文哈希匹配，作者名、发布时间和 Markdown 存在。
- 普通帖和长帖取 `tweet.text`。文章按原顺序连接文本块，在 Markdown 嵌入位置加入 `data.markdown`，不包含标题、图片或分割线。两侧文本做一次 HTML 实体反转义，移除所有空白，对 UTF-8 字节计算 SHA-256。因此无法检查空白和缩进差异。
- 按用例附加标题、图片数、视频及封面链接、引用帖 ID 与正文哈希校验。媒体链接须为 HTTPS 并出现在 Markdown 中，批量评分不下载媒体。线程按顺序用单个空格连接基准长度内的同作者回复 ID 后计算 SHA-256，允许末尾出现新回复。
- `unavailable_detected` 要求未命中缓存、返回 `Failed`、正文为空且解析尝试包含明确的未找到或不可访问标记。单纯超时不算通过。`availability_accuracy` 在全部样本上统计可读性，可读样本只检查主帖正文哈希与非失败状态。
- `resolver_ms` 统计服务端返回的耗时。`wall_ms` 统计本地请求的实际耗时，包含客户端错误。P95 取升序第 `ceil(0.95 × n)` 项。

## 复测步骤

按 [README](../README.zh-CN.md) 安装开发依赖，在项目根目录打开两个终端。第一个终端启动独立的测试实例。该实例会请求公开页面，必要时联系第三方镜像，并在本地保存缓存。

```sh
RB_DIR=.local/live .venv/bin/python -m uvicorn readbridge.main:app --host 127.0.0.1 --port 8766 --no-proxy-headers --no-access-log
```

第二个终端可先核验单条文章，再运行全量回归。

```sh
.venv/bin/python scripts/live.py --port 8766 --id 2132159151375876178 --output .local/first.json
.venv/bin/python scripts/live.py --port 8766 --workers 2 --output .local/live-report.json
```

只要有一条未通过严格校验，脚本在写出报告后以退出码 1 结束。先查看报告中各条记录的 `checks`、`warnings` 和 `attempts`，再核对原帖是否变更、外部服务是否可用。重跑会覆盖同名报告。复测结束后可在第一个终端按 Ctrl+C 停止实例。
