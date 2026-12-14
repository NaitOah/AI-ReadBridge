# Share a post from X on iPhone

[Get X Quick Share](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/X-Quick-Share-EN.shortcut) · [All downloads](https://github.com/NaitOah/AI-ReadBridge/releases/latest) · [Simplified Chinese guide](IPHONE.md)

Choose **X Quick Share** for everyday use. It runs from the X app without a Mac, a Safari extension or a pairing code. To review the full post before sharing, use [X Preview](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/X-Preview-EN.shortcut) instead. You only need one of these shortcuts.

## Install and share

1. Download the shortcut on your iPhone. Open the downloaded file in Files, review the actions and read the network disclosure. Keep **Public posts only** if you agree and add the shortcut.
2. In the X app, open a public post and tap **Share → Share Post via…**. Select **X Quick Share** from the system share sheet. Share the post link, even when the text is inside a screenshot.
3. Check the author and opening line. Choose what to send.

| Action | Result |
| --- | --- |
| Share Text | Opens the share sheet with the post text and source. |
| Share Markdown | Creates `ReadBridge.md` with the post or article text and any available image links. |
| Read Text from Images and Share Markdown | Downloads supported post photos in order, reads the text on your device and appends numbered sections to `ReadBridge-OCR.md`. |
| Copy and Open ChatGPT | Replaces the local clipboard and opens ChatGPT. Choose a conversation, paste, review and send. |

The preview shows only the opening line. The shared file includes the extracted body. For the image option, check the photo count first. Overlapping screenshots may repeat lines. OCR can also miss words. The shortcut does not automatically send a message.

## Network and data

The two standalone X shortcuts send a public post ID to the third-party service `api.fxtwitter.com`. The service can see that ID and the network request. The shortcuts do not send your X credentials, share message or tracking parameters. Selecting image recognition also requests the photos from `pbs.twimg.com`.

The shortcuts extract the main post and label completeness as unknown. They do not expand quoted posts, threads, embedded article images for OCR or hyperlinks behind formatted text. Use the [local reader](../README.md#need-quotes-threads-or-a-web-page) for richer formatting and additional checks.

## Troubleshooting

**The shortcut is missing.** Open the system share sheet from the post link rather than a single photo. In Shortcuts, open the shortcut details and check **Show in Share Sheet**.

**The article looks incomplete.** Check that the post is public and that FxTwitter is reachable. The shortcut stops when it finds only a link, a missing article body or signs of truncation. If you can read the page in Safari, expand it and try the Safari shortcut below.

**ChatGPT is missing from the share sheet.** Save the Markdown file in Files, then attach it to a conversation. For plain text, use **Copy and Open ChatGPT**.

**The progress indicator stays visible.** Check whether the receiving app already got the text or file before retrying. Dismiss any remaining preview or share sheet. The copy option avoids waiting for another app's share extension.

## Optional downloads

- [ReadBridge Safari](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/ReadBridge-Safari-EN.shortcut) reads the visible content of a page in Safari. Review the [capture script](../extension/web/capture.js) and [Markdown conversion](../ios/markdown.js) before allowing scripts. Expand the page and load the final paragraph first.
- [ReadBridge Mac](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/ReadBridge-Mac-EN.shortcut) sends a link to your own Mac running v0.2.0 or later. On a trusted network, stop the server and run `./start.command --lan`. Enter the displayed address with its port and no trailing slash, then enter the pairing code without a prefix. Local HTTP is unencrypted. Never redistribute a configured shortcut. Run `./stop.command` when finished.
- [ReadBridge Input Check](https://github.com/NaitOah/AI-ReadBridge/releases/latest/download/ReadBridge-Input-Check-EN.shortcut) displays the input type locally for troubleshooting.

## Build from source on macOS

Review the [X workflow](../ios/x_direct.py) and [English copy](../ios/x_locale.py). The commands below sign blank templates via Apple. Remove `--sign` to inspect the unsigned property lists locally.

```sh
python3 -m ios.x_direct --quick --lang en --sign
python3 -m ios.x_direct --lang en --sign
python3 -m ios.build_en --sign
```

[Back to AI ReadBridge](../README.md) · [Test report](../TEST-REPORT.en.md)
