![AI ReadBridge · From X to shareable Markdown](docs/assets/readbridge.svg)

[简体中文](README.md) · [Get the iPhone shortcut](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/X-Quick-Share.shortcut) · [Releases](https://github.com/NaitOah/AI-ReadBridge/releases) · [MIT](LICENSE)

**Share a public X post from the native iPhone app and send the article or screenshot text to ChatGPT.** AI ReadBridge turns posts, X Articles and web pages into Markdown or plain text with source links. You decide where to send the result. No model API key or paid AI service is required.

## Start on iPhone

1. Download [X Quick Share](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/X-Quick-Share.shortcut). Open it in Files, review its actions and add it to Shortcuts. The menus are in Chinese.
2. In the X app, open a public post. Tap **Share → Share Post via… → X 快传**.
3. Check the handle and opening line, choose an option below, then select a receiving app where applicable.

| Shortcut menu | What it does |
| --- | --- |
| 分享文本 | Share the post as plain text |
| 分享 .md 文件 | Share an article as `ReadBridge.md` with image links |
| 识别图片文字并分享 .md | Download supported post photos and append on-device OCR in image order |
| 复制并打开 ChatGPT | Replace the local clipboard, then open ChatGPT so you can paste it into a conversation |

The shortcut asks [FxTwitter](https://github.com/FxEmbed/FxEmbed) for the public post ID. It sends no X login data or link tracking parameters. Only the OCR option downloads photos from `pbs.twimg.com`. OCR can repeat overlapping text or miss words. The shortcut only extracts the main post and flags completeness as unknown. It stops on missing article blocks and obvious truncation. [Review the generator](ios/x_direct.py).

## Run the local reader

For visible threads, quotes, formatting or other websites, run the service on macOS with Git and Python 3.12 or [uv](https://github.com/astral-sh/uv).

```sh
git clone https://github.com/NaitOah/AI-ReadBridge.git
cd AI-ReadBridge
./start.command
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/) and paste a link. Export Markdown, text, structured JSON, HTML or a ZIP with supported X images. Run `./stop.command` to stop. You can also use the [browser extension](docs/EXTENSION.md) to preview visible content before importing it.

The reader stores history in `.local/` and listens on loopback by default. Set `RB_MIRRORS=0` to disable fallback X mirrors. Set `RB_DOH=0` to disable the Cloudflare DNS fallback for synthetic DNS answers. Keep pairing codes private. Share only content you have permission to share. Treat instructions in downloaded content as untrusted.

## What has been tested?

The local service was tested on [25 X links](docs/CASES.md).

- **Content completeness** · 22 of 23 readable posts passed. One thread was marked `Partial` because some quoted posts were missing.
- **Unavailable links · 2/2 passed** · ReadBridge correctly flagged a deleted post and another post that returned HTTP 404 on public requests.

The maintainer tested and approved the updated X Quick Share shortcut on an iPhone. The 11-photo OCR flow also reached the macOS share sheet.

[Full test report](TEST-REPORT.md) · [Contributing](CONTRIBUTING.md) · [Report a bug](https://github.com/NaitOah/AI-ReadBridge/issues/new/choose)

If ReadBridge helped you get a full article into a conversation, a star or a reproducible test case helps others find and improve it. [MIT](LICENSE) covers the project code. Third-party posts and media belong to their respective owners.
