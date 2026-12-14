# Contributing to AI ReadBridge

[Home](README.en.md) · [iPhone guide](docs/IPHONE.en.md) · [Browser extension](docs/EXTENSION.en.md) · [Simplified Chinese](CONTRIBUTING.zh-CN.md)

## Report a problem

[Open an issue](https://github.com/NaitOah/AI-ReadBridge/issues/new/choose) if you get only a title, a missing paragraph, images out of order or an interrupted share. Include the workflow, language, operating system, app and ReadBridge release. Tell us what you expected, what happened and how to reproduce it.

A small synthetic example is ideal. If a public link is essential, remove tracking parameters. Keep private pages, personal screenshots, full articles, login data, pairing codes, exports and databases out of public reports. For security concerns, use the repository's private reporting option when available. Keep sensitive details out of public issues.

## Offline tests

Use Python 3.12 and [uv](https://github.com/astral-sh/uv). Run the following from the project root. Skip the first command if you already have a suitable virtual environment. Setup downloads dependencies and a browser. The test suite itself runs offline.

```sh
uv venv --python 3.12 .venv
uv pip install -r requirements-dev.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python -m pytest -q -rs tests
```

On macOS, signature checks use Apple Archive and OpenSSL. Some tests replay public page captures from `.local/probes/`. Those inputs are optional and excluded from Git. The 11-photo simulation runs without them. Use the skip reasons in the test output to see which checks ran.

## Optional live tests

**Public X cases.** Follow the [corpus instructions](docs/CASES.en.md#rerun-the-corpus) to start an isolated reader on port 8766. It contacts public source pages and may use third-party mirrors. A missing quote can correctly produce `Partial` and still fail the strict completeness check. See the [v0.1.0 results](TEST-REPORT.en.md) for an example.

**Reference article.** Start the [default reader](README.en.md) on port 8765 and run the command below. It compares the public page, structured blocks, mirror, exports and ZIP images. It fetches missing inputs from X and FxTwitter into `.local/probes/` and preserves existing captures.

```sh
.venv/bin/python -m scripts.verify_primary --capture
```

**Browser smoke test.** Use a disposable environment with Google Chrome and the default reader running. This test contacts public sources, loads media, saves local screenshots and exercises the clipboard.

```sh
.venv/bin/python -m playwright install webkit
.venv/bin/python scripts/ui_test.py
```

## Pull requests

Keep the change focused and describe the behavior you tested. For parser changes, include offline cases for successful extraction, missing text and upstream failures. For extension changes, follow the [extension guide](docs/EXTENSION.en.md). For shortcut changes, use the [iPhone build instructions](docs/IPHONE.en.md) and regenerate only blank templates. State which language and device you checked, and distinguish simulator or replay results from tests on an iPhone.

Review the staged changes before committing. Leave out personal configuration, local captures and third-party articles or images. The [architecture notes](ARCHITECTURE.en.md) describe parsing, data formats and deployment options.
