# Public X test cases

[Home](../README.en.md) · [Test report](../TEST-REPORT.en.md) · [Rerun the corpus](#rerun-the-corpus) · [Chinese](CASES.md)

The [test data](../tests/live_cases.json) records 25 distinct public X links checked on December 14, 2026 for v0.1.0. The baseline captures what was available that day. Posts can change or become inaccessible.

## Cases

Each number links to the original post and follows the order in the JSON file. Image counts include article covers. Reply counts exclude the opening post. The last column describes the baseline. The [scoring rules](#scoring-rules) explain which properties the script checks.

| Post | Type | Baseline |
| --- | --- | --- |
| [01](https://x.com/thedankoe/status/2132159151375876178) | X Article | 134 blocks, 6 images. Block text matched the plain text on X. |
| [02](https://x.com/thedankoe/status/2010751592346030461) | X Article | 218 blocks, 3 images |
| [03](https://x.com/trq212/status/2024574133011673516) | X Article | 49 blocks, 3 images |
| [04](https://x.com/ysk_en/status/2017479252573356035) | X Article | Japanese, 577 blocks, 34 Markdown embeds, 26 images |
| [05](https://x.com/XOpenSource/status/2087951962004230428) | X Article | 12 blocks, 1 image |
| [06](https://x.com/0xRicker/status/2035334040216113631) | X Article | 59 blocks, 6 images, 2 videos, 1 Markdown embed |
| [07](https://x.com/karpathy/status/1886192184808149383) | Long post | Long-form text in English |
| [08](https://x.com/karpathy/status/2015883857489522876) | Long post | Over 6,000 characters |
| [09](https://x.com/karpathy/status/2004607146781278521) | Long post | 949 characters after removing whitespace |
| [10](https://x.com/thieunguyen_it/status/2021461660310044828) | Long post | 1 image |
| [11](https://x.com/JKEnglish_ielts/status/1720694816835801584) | Long post | Japanese, 4 images |
| [12](https://x.com/NASA/status/1799439218734670189) | Long post | 1 video and a separate link at the end of the text |
| [13](https://x.com/jack/status/20) | Standard post | Two-digit post ID |
| [14](https://x.com/OpenAI/status/1727206187077370115) | Standard post | Plain text |
| [15](https://x.com/XDevelopers/status/1228393702244134912) | Standard post | Multiple lines and code symbols |
| [16](https://x.com/rauchg/status/1683923041825472512) | Standard post | ID and body of a quoted post |
| [17](https://x.com/naval/status/1002103360646823936) | Standard post | 40 replies by the same author |
| [18](https://x.com/JamesClear/status/1059504529111158784) | Standard post | 50 replies by the same author. Some quoted posts in the replies were unavailable. |
| [19](https://x.com/BarackObama/status/896523232098078720) | Standard post | 1 image and 2 replies by the same author |
| [20](https://x.com/SpaceX/status/1712871001254777086) | Standard post | 2 images |
| [21](https://x.com/SpaceX/status/1798792222743122164) | Standard post | 1 image and 1 video |
| [22](https://x.com/AlNassrFC/status/2057610994122166373) | Standard post | Emoji and 1 video |
| [23](https://x.com/BarackObama/status/1870259429939265921) | Standard post | 1 image |
| [24](https://x.com/realDonaldTrump/status/869766994899468288) | Deleted post | Correctly identified as unavailable |
| [25](https://x.com/dangeredwolf/status/1548117889437208581) | Public requests returned HTTP 404 | Correctly identified as unavailable |

## Unavailable posts

- **Case 24** refers to the [2017 “covfefe” post](https://thenextweb.com/news/trump-derails-twitter-typo). [TechCrunch reported](https://techcrunch.com/2017/05/30/covfefe/) that the author deleted it.
- **Case 25** returned HTTP 404 on the public X page, X oEmbed and FxTwitter. The reason remains unknown. A 404 alone cannot establish deletion.

**Both tests passed.** For each URL the service returned `Failed` with an empty body and evidence that the post was unavailable. The completeness score covers the other 23 cases.

## Baseline sources and limits

A separate request to the [FxTwitter public API](https://github.com/FxEmbed/FxEmbed/wiki/Status-Fetch-API) supplied the reference text for each readable post. Articles had `tweet.article.content.blocks` and long posts had `tweet.is_note_tweet=true`. For case 01, joining the blocks from the public X page with newlines reproduced its `plain_text` exactly. The fallback reader can use the same mirror as the baseline, so matching hashes can miss truncation upstream.

For cases 17 and 18, the reference reply order came from `SelfThread` on the public X pages. The [mirror's thread endpoint](https://github.com/FxEmbed/FxEmbed/blob/main/docs/specs/fxtwitter-openapi.json) returned the first 30 replies in each case, in the same order. For case 19, X showed only the first reply. The baseline uses two replies linked by parent post IDs on the mirror. Pagination can limit either source.

## Scoring rules

The [test script](../scripts/live.py) records the service's assessment separately from the comparison with the baseline. Each request sets `refresh` to `true`. A cached result fails strict verification.

- **Completeness.** `reported_complete` counts responses marked `Complete`. For a readable case to pass `verified`, it must also match the post ID, author handle, type and body hash, include an author name, publication time and Markdown, and pass all applicable checks below.
- **Body.** The reference uses `tweet.text` for standard and long posts. For articles it follows block order, inserting `data.markdown` for Markdown embeds and skipping the title, images and dividers. Both sides decode HTML entities once, remove all whitespace and hash the UTF-8 bytes with SHA-256. This ignores spacing and indentation changes.
- **Structure.** Cases can require a title, minimum image and video counts, or a quoted post's ID and body hash. Counted media URLs and video poster URLs must use HTTPS and appear in the Markdown. The batch test skips media downloads.
- **Threads.** The script takes the first N replies, where N is the baseline count. Each must be by the same author and contain text or media. It joins the ordered IDs with single spaces and compares their SHA-256 hash. New replies after that sequence are allowed.
- **Availability.** `unavailable_detected` requires `Failed`, an empty body and an explicit signal in a resolver attempt that the post was missing or inaccessible. A timeout alone fails. For `availability_accuracy`, a readable post needs a matching main body hash and a status of `Complete`, `Partial` or `Unknown`. This explains why case 18 passed the availability check but failed strict verification.
- **Timing.** `resolver_ms` comes from the service. `wall_ms` measures the local HTTP request and includes client errors. P95 uses the value at rank `ceil(0.95 × n)` in ascending order, starting at 1.

## Rerun the corpus

[Install the development dependencies](../CONTRIBUTING.en.md#offline-tests) and open two terminals at the project root. In the first, start a separate reader. It contacts public pages and may use third-party mirrors. It stores its cache under `.local/live`.

```sh
RB_DIR=.local/live .venv/bin/python -m uvicorn readbridge.main:app --host 127.0.0.1 --port 8766 --no-proxy-headers --no-access-log
```

In the second terminal, run case 01 on its own or run all 25 cases with two workers.

```sh
.venv/bin/python scripts/live.py --port 8766 --id 2132159151375876178 --output .local/first.json
.venv/bin/python scripts/live.py --port 8766 --workers 2 --output .local/live-report.json
```

The script writes the report and exits with code 1 if any strict check fails. Inspect each result's `checks`, `warnings` and `attempts` before checking for post edits or changes in upstream availability. Rerunning overwrites the chosen report file. Press Ctrl+C in the first terminal to stop the reader.
