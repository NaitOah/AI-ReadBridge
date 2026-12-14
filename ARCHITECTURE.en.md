# Architecture and API

[Overview](README.md) · [iPhone setup](docs/IPHONE.en.md) · [Browser extension](docs/EXTENSION.en.md) · [Test report](TEST-REPORT.en.md) · [Chinese edition](ARCHITECTURE.md)

AI ReadBridge has two ways to handle a shared X link. **X Quick Share** and **X Preview** run on the phone and query one public mirror. **ReadBridge Mac** sends the URL to a paired local service that checks multiple sources. Neither path needs a model API key or an X password.

## On the phone

The [standalone shortcuts](ios/x_direct.py) extract the numeric post ID and request `https://api.fxtwitter.com/status/{id}`. They check the returned ID, join article blocks in order or use the main post text, and include image links. They stop on missing article blocks, explicit truncation or link-only text. They flag completeness as unknown because they rely on one source and omit quotes and threads.

X Quick Share can also copy text and open ChatGPT for manual pasting. If the user selects image recognition, it downloads supported post photos from `pbs.twimg.com` and appends on-device OCR results in image order. Recognized text can contain mistakes and duplicates. The user chooses whether and where to share.

Sharing a URL does not transfer an app's rendered page or sign-in state. For a page already open in Safari, the user can run the on-device Safari shortcut or use the [extension](docs/EXTENSION.en.md) to preview visible text and explicitly import a cleaned fragment into the Mac service.

## How the local service reads a URL

1. [Validate and normalize](readbridge/network.py). X URLs lose tracking parameters and media suffixes. The service retains the source URL for attribution and uses the canonical URL for deduplication.
2. [Check the cache](readbridge/store.py). Concurrent requests for the same URL share work. Four slots serve up to 32 distinct in-flight URLs. Only complete public results are reusable, for one hour. Refreshing replaces eligibility even when the new result fails. Imports stay out of the URL cache.
3. [Resolve](readbridge/pipeline.py). The first matching adapter supplies ordered stages. The main loop budgets about 30 seconds and retries connection errors and HTTP 502, 503 or 504 once within the stage budget. Explicitly protected or unavailable posts stop automatic lookup. The pipeline records each attempt and preserves useful quotes, thread entries and long-form content across fallbacks.
4. [Store and export](readbridge/export.py). A [ContentDocument](readbridge/model.py) holds source metadata, body text, Markdown, images, media, nested quotes and thread entries, timestamps, evidence, warnings and attempts. The JSON fields `text` and `markdown` contain the body. Use an export endpoint to include attribution, warnings and related posts.

| Stage | Timeout | Purpose |
| --- | ---: | --- |
| `x-public` | 11 s | Read matching embedded JSON from a public X page without executing scripts |
| `fx`, `vx` | 9 s, 7 s | Try FxTwitter and VxTwitter for public status URLs unless `RB_MIRRORS=0` |
| `fx-thread` | 6 s | Cross-check author replies when the original post provides a thread signal |
| `web` | 10 s | Parse static HTML, preferring semantic content and falling back to Readability |
| `browser`, `safari`, `manual` | 6 s each | Process an explicit import without opening a personal browser |

## What completeness means

[The X parser](readbridge/x.py) checks post IDs, prefers expanded NoteTweet text, and retains available quotes, same-author replies, links, photos, video posters and media URLs. [The article parser](readbridge/article.py) reconstructs formatting with UTF-16 offsets. Its strongest check compares newline-joined blocks with the source's `plain_text`. When that field is missing, it checks author and publication metadata, distinct block keys, a matching preview prefix, substantial additional text and unresolved content.

`Complete` means the checks for that source passed. Structural checks and [visible-page heuristics](readbridge/dom.py) cannot establish whether the platform withheld material. `Partial` preserves readable content with known omissions. `Unknown` indicates insufficient evidence, including manually pasted text. `Failed` indicates no usable result. Always inspect `status`, even after HTTP 200.

## Local API

The default base URL is `http://127.0.0.1:8765`. Send UTF-8 JSON for POST requests. Loopback browser access requires no pairing. Extensions always send `Authorization: Bearer <pairing-code>`. LAN clients use the same header or a local browser session established through `POST /api/pair` with the header and an empty JSON object.

```sh
curl --fail-with-body http://127.0.0.1:8765/api/resolve \
  -H 'Content-Type: application/json' \
  -H 'Accept-Language: en' \
  -d '{"url":"https://x.com/thedankoe/status/2132159151375876178"}'
```

[Request localization](readbridge/i18n.py) follows the highest-priority language in `Accept-Language`. Chinese preferences select Simplified Chinese. Other languages select English. Missing preferences default to Chinese. Only labels and diagnostics change. Source text and stored documents stay unchanged.

**Paired shortcuts ignore the language header.** Supply `?lang=en` for English or omit it for the legacy Chinese shortcut. Stop forwarding when the English response starts with `AI ReadBridge could not read`, even if the HTTP request succeeded.

| Method and path | Contract |
| --- | --- |
| `POST /api/resolve` | Send `url` and optional `refresh` to receive a document |
| `POST /api/shortcut?lang=en` | Same input. Returns Markdown as `text/plain` for complete results or a failure message |
| `POST /api/tasks` | Same input, HTTP 202 with a task ID |
| `GET /api/tasks/{id}` | `running`, `error` or `done` with a document ID and content status |
| `POST /api/import` | Send `url`, `source` and exactly one of `html` or `text`. Text requires `manual`. HTML accepts `manual`, `browser` or `safari` |
| `GET /api/documents/{id}` | Structured JSON |
| `GET /api/documents/{id}/{format}` | `markdown`, `text`, script-free `html` or `zip`. Append `?download=1` to Markdown or text. ZIP supports 1–30 main-document X images totaling up to 24 MB |
| `GET /api/documents/{id}/images/{index}` | A listed X image or video poster by zero-based index |
| `GET /read/{id}` | Server-rendered reader with controls |
| `POST /api/documents/{id}/shares` | Requires `Complete` and `{"confirm":true}`. Optional `ttl` ranges from 60 to 86,400 seconds and defaults to 1,800 |
| `DELETE /api/documents/{id}/shares` | Revoke every link for that document version |
| `DELETE /api/cache` | Clear documents, image cache, tasks and sharing grants |
| `GET /api/health` | Report activity and stage statistics without contacting external sites |

## Sharing and privacy

Temporary links serve a saved version without fetching it again. SQLite stores a SHA-256 digest of the random access token and an expiry time. Anyone who can reach the service and has the link can read the page until expiry or revocation. Use `/s/{token}?fmt=md` or `/x/{user}/status/{id}?key={token}&fmt=md` for Markdown. Revocation cannot recall downloaded copies.

The default address is local to the computer. A cloud chat service cannot reach it directly. For authorized external sharing, [the optional read-only app](readbridge/public.py) exposes only shared pages and their stylesheet. It requires a separately managed HTTPS endpoint. Keep the management port private and disable caching and request logs that could retain tokens.

- Outbound reads use public HTTP(S) addresses, standard ports, validated redirects and no browser cookies. If local DNS returns only synthetic addresses in `198.18.0.0/15`, the service can ask Cloudflare for the hostname's IPv4 records. Set `RB_DOH=0` to disable that fallback.
- The service caps input at 2 MB, downloaded and decompressed page data at 4 MB each, and supported X images at 6 MB each. Timeouts stop waiting but cannot forcibly stop synchronous parsing already running in a worker thread.
- Imports are sanitized and raw HTML is disabled in Markdown rendering. Treat page text and OCR as untrusted data when sharing with another application.
- SQLite history and unexpired sharing grants survive restarts. Tasks, sessions and resolver health live in one process. The database has no application-level encryption or automatic history expiry. Local processes can reach the reader. LAN HTTP is unencrypted, so use it only on trusted networks.

## Adding a platform

Implement `PlatformAdapter.accepts`, `stages` and `resolve` in [the pipeline](readbridge/pipeline.py). Register the adapter before the generic web adapter. Declare each stage's source, capabilities and timeout, use the shared network client, and return a document with evidence and warnings. Add tests for complete, truncated and restricted inputs and for fallback behavior. The [code license](LICENSE) does not grant redistribution rights to source articles or media.
