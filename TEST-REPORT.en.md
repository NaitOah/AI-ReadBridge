# AI ReadBridge test report

[Home](README.en.md) · [Public test cases](docs/CASES.en.md) · [Contributing](CONTRIBUTING.en.md) · [Chinese](TEST-REPORT.md)

On December 14, 2026, the local reader passed the completeness checks for **22 of 23 readable X posts**. One thread had missing quotes. **Both unavailable-post tests passed.** The iPhone observations below cover the Chinese shortcuts in v0.1.0 only. The English shortcuts still need separate testing on an iPhone.

## English edition (v0.2.0)

All five English shortcuts were signed as blank templates and checked against the generated actions. The local test suite passed 194 checks, including English menu labels, OCR output order, truncated content, the paired reader's error messages and preservation of source text across languages. Browser extension tests covered English, Simplified Chinese, Traditional Chinese and fallback to English with a French browser preference.

The new English shortcuts have not been tested on a physical iPhone. The device results below belong to the original Chinese edition.

## Local reader

Two runs of the [25 public cases](docs/CASES.en.md) used separate databases, two workers and forced refreshes. Both runs produced the same classifications. The figures below come from the second run.

| Measure | Result | Scope |
| --- | ---: | --- |
| Standard posts | 10/11 (90.91%) | Includes images, videos, quotes and threads by the same author |
| Long posts | 6/6 (100%) | Multiple languages, images, video and a link at the end of a post |
| X Articles | 6/6 (100%) | Three from public X pages and three completed using FxTwitter |
| Completeness | 22/23 (95.65%) | Body, source metadata and applicable structure checks |
| Unavailable posts detected | 2/2 | One confirmed deletion and one unexplained HTTP 404 |
| Availability classification | 25/25 | The main post can be readable even when quoted posts are missing |
| Service time, mean / P95 | 2.656 s / 6.143 s | All 25 cases |
| Local HTTP time, mean / P95 | 2.661 s / 6.147 s | Same 25 requests |

**[Case 18](https://x.com/JamesClear/status/1059504529111158784)** matched the main post's body hash and all 50 same-author reply IDs in order. Some quoted posts in the replies could not be expanded. ReadBridge kept the available content, reported `Partial` and blocked direct forwarding through the paired shortcut endpoint. This case caused both strict runs to exit with code 1. The first run included a mirror timeout and recorded a mean service time of 2.828 s and a P95 of 11.373 s.

**[Cases 24 and 25](docs/CASES.en.md#unavailable-posts)** returned HTTP 404 on both X and FxTwitter. The reader correctly returned `Failed` with an empty body for each. A published report confirms that the author deleted case 24. The reason for case 25 remains unknown.

These cases were chosen to exercise specific features. Two unavailable links cannot establish a general error detection rate. Some baselines use the same mirror as the fallback reader, so a match can miss omissions in that mirror. Post edits, visibility and upstream availability can all affect future runs.

## Article cross-check

For [case 01](https://x.com/thedankoe/status/2132159151375876178), joining 134 blocks from the public X page with newlines reproduced all 19,729 characters of its `plain_text`. After removing whitespace, the public page's article body, the reader's HTML and the extension import matched at 16,148 characters.

- FxTwitter matched all 134 block keys, types and text values. X oEmbed returned a short link and metadata. VxTwitter supplied a preview.
- The export retained 3 subheadings, 15 list items, 5 block quotes, 6 external links and 6 images. All 6 image files in the ZIP matched the image endpoint byte for byte.
- The Markdown download and `POST /api/shortcut` response were identical at 20,963 bytes. One ChatGPT file upload produced correct answers about the beginning, middle and end. That check left image understanding, verbatim coverage and direct cloud access to ReadBridge links untested.
- A live browser request returned HTTP 403. The extension test replayed a public page fragment offline and exercised the local import and export APIs. In Chromium and WebKit replays, the Safari shortcut script matched 128 of 128 text nodes, including nested nodes, and preserved the order of all six images. Live Safari permissions and page loading still need verification.

## Shortcut coverage

The names below identify the corresponding workflows in the [English iPhone guide](docs/IPHONE.en.md). All v0.1.0 device checks used Chinese menus.

| Workflow | Observed in v0.1.0 | Still unverified |
| --- | --- | --- |
| X Preview | On macOS, previews matched the reference bodies for a standard post, a long post and an article. On iOS, the receiving app replied with details consistent with the article. | The file type and exact bytes delivered on iPhone, and whether sharing finished cleanly. The progress indicator stayed visible in one observation. |
| X Quick Share | The maintainer confirmed the updated Chinese shortcut worked on an iPhone on December 14, 2026. Separate macOS tests reached the system share sheet with a Markdown file and with OCR from 11 photos. | Other devices and iOS versions, each individual sharing option and OCR accuracy |
| ReadBridge Mac | HTTP checks covered text output, rejection of unpaired requests and blocking incomplete content. | The full path from an iPhone over the local network through the share sheet to the receiving app |

The two standalone shortcuts rely on one public mirror. They flag completeness as unknown and omit full threads and quoted posts. OCR can misread words and repeat overlapping passages. Automated checks cover the sequence of menu, clipboard and app-opening actions.

## Automated tests and reproduction

The v0.1.0 development run passed **152 tests** with optional local replay data. An extension popup test initially failed, then passed both on its own and in a full rerun. Coverage included URL validation, download limits, HTML sanitization, content checks, fallback handling, timeouts, concurrency, caching, exports, share revocation, the extension and shortcuts. Browser tests used widths of 320, 375, 390 and 1280 pixels across light and dark modes. Viewport simulation cannot verify the iOS share sheet.

Follow the [offline setup](CONTRIBUTING.en.md#offline-tests) to run the suite. Test counts and skips depend on the revision, browsers, signing tools and optional inputs. The [public regression run](docs/CASES.en.md#rerun-the-corpus) requires network access and runs separately. It does not send content to a chat app.
