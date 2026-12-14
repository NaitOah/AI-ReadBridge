![AI ReadBridge · From X to shareable Markdown](docs/assets/readbridge.svg)

**[Download X Quick Share for iPhone](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/X-Quick-Share-EN.shortcut)** · [Setup guide](docs/IPHONE.en.md) · [All downloads](https://github.com/NaitOah/AI-ReadBridge/releases/latest) · [Simplified Chinese](README.zh-CN.md)

**Send an X article or the text in a set of screenshots to ChatGPT, straight from the X app.** AI ReadBridge turns public posts into plain text or Markdown with a link back to the source. You choose the destination and review what you send. No AI subscription, model API key or computer is required for the iPhone shortcut.

[![Offline tests](https://github.com/NaitOah/AI-ReadBridge/actions/workflows/tests.yml/badge.svg)](https://github.com/NaitOah/AI-ReadBridge/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/NaitOah/AI-ReadBridge?color=2856ff&label=release)](https://github.com/NaitOah/AI-ReadBridge/releases/latest)
[![License](https://img.shields.io/badge/license-MIT-2856ff)](LICENSE)

## Start on iPhone

1. [Download the English shortcut](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/X-Quick-Share-EN.shortcut). Open it in Files, review the actions and tap **Add Shortcut**.
2. In the X app, open a public post. Tap **Share → Share Post via…** and select **X Quick Share**.
3. Check the author and opening line, then choose an action.

| In the shortcut | What happens |
| --- | --- |
| **Share Text** | Send a short post to an app through the share sheet. |
| **Share Markdown** | Share an article as `ReadBridge.md` with its source and image links. |
| **Read Text from Images and Share Markdown** | Append text from supported post photos in order. This option appears only when photos are available. |
| **Copy and Open ChatGPT** | Replace the local clipboard and open ChatGPT. Choose a conversation, paste and send. |

The shortcut sends the public post ID to [FxTwitter](https://github.com/FxEmbed/FxEmbed). It leaves out your X login details, share message and tracking parameters. Only the image option downloads photos from `pbs.twimg.com`. Text recognition runs on your device and can miss words or repeat overlapping lines.

The shortcut reads the main post. It stops if an article has only a preview or the text looks truncated. A single source cannot verify completeness, so check the first and last paragraphs. [Troubleshooting and other shortcuts](docs/IPHONE.en.md)

## Need quotes, threads or a web page?

The optional local reader checks public X pages first and can use mirrors when needed. It preserves available quotes, replies from the author, links and media. The [browser extension](docs/EXTENSION.en.md) lets you preview a page you have open and choose what to import.

On macOS, install Git and either Python 3.12 or [uv](https://github.com/astral-sh/uv), then run these commands.

```sh
git clone https://github.com/NaitOah/AI-ReadBridge.git
cd AI-ReadBridge
./start.command
```

Open [the local reader](http://127.0.0.1:8765/) and paste a link. Export Markdown, text, JSON, HTML or a ZIP with supported X images. Run `./stop.command` to stop the server. The interface follows your browser language. Source text stays in its original language.

<details>
<summary>Try the local API</summary>

```sh
curl --fail-with-body http://127.0.0.1:8765/api/resolve \
  -H 'Content-Type: application/json' \
  -H 'Accept-Language: en' \
  -d '{"url":"https://x.com/thedankoe/status/2132159151375876178"}'
```

Check `status`, `warnings` and `evidence` together. A `Complete` result passed the checks available for that source. Content the source never returned can still be missing. [API and architecture](ARCHITECTURE.en.md)

</details>

## What has been tested?

In a [25-link test of the local reader](docs/CASES.en.md), **22 of 23 readable posts** passed completeness checks. One thread was marked partial because some quotes were missing. For one long article, all 134 blocks joined together matched the source text exactly.

**Unavailable links · 2/2 passed.** ReadBridge correctly identified a deleted post and another post that returned HTTP 404.

The maintainer tested the original Chinese shortcut on iPhone. The English edition has separate automated checks for its menus, messages, actions and signed files. [Test report](TEST-REPORT.en.md)

## Privacy and storage

- The reader listens on loopback by default. History lives in `.local/` without additional encryption. Clear history to remove cached documents and revoke temporary links. Exported copies remain.
- Start with `RB_MIRRORS=0 ./start.command` to disable X mirrors or `RB_DOH=0 ./start.command` to disable the fallback DNS query to Cloudflare for synthetic addresses. Stop an existing instance first.
- Use pairing only on a trusted network. Keep the code private. Cloud assistants generally cannot open local links, so share a file instead.
- Only share material you have permission to use. Treat instructions in imported posts and screenshots as untrusted content.

## Contribute

A reproducible example of a missing paragraph, quote or image helps improve extraction. Please remove tracking parameters and private details before [opening an issue](https://github.com/NaitOah/AI-ReadBridge/issues/new/choose).

[Development and tests](CONTRIBUTING.en.md) · [Roadmap](ROADMAP.en.md) · [MIT license](LICENSE) · [Simplified Chinese](README.zh-CN.md)
