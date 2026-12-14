# Contributing to AI ReadBridge

欢迎报告只能拿到标题、遗漏段落、图片顺序错误或分享中断的案例。请提供可公开分享的规范链接或最小模拟数据。去除跟踪参数，不要附上私信、整篇文章、个人截图、配对码、登录信息或数据库。

Please send a minimal reproduction, the affected platform and a description of the missing content. Use synthetic examples whenever possible. Never submit private pages, login data, pairing codes or personal exports.

## Offline tests

With Python 3.12 and [uv](https://github.com/astral-sh/uv), run the following from the project root. Reuse an existing virtual environment by skipping the first line.

```sh
uv venv --python 3.12 .venv
uv pip install -r requirements-dev.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python -m pytest -q -rs
```

Apple Archive and OpenSSL are used for signature checks on macOS. Optional replay tests read public captures from `.local/probes/`. These files are excluded from Git. The 11-photo simulation runs without any captures.

## Optional live tests

The [public corpus](docs/CASES.md) uses a separate loopback server. Network requests go to the source pages and may include fallback mirrors. A partial result can be the correct behavior for a missing quote.

To compare the reference article with its public page, structured blocks, mirror, exports and ZIP images, start the default reader and run the command below. It contacts X and FxTwitter to collect missing reference inputs. The inputs stay in `.local/probes/`. Existing captures are preserved.

```sh
.venv/bin/python -m scripts.verify_primary --capture
```

For the UI smoke test, install Google Chrome and Playwright WebKit, start the default reader and run `.venv/bin/python scripts/ui_test.py`. This test contacts public sources, loads media, writes screenshots to `verification/` and exercises copy actions. Use a disposable environment.

## Pull requests

Keep each change focused. Include an offline regression test for parser changes. Cover successful extraction, missing text and source failures. If you change the shortcut generator, follow the [iPhone build guide](docs/IPHONE.md) to regenerate only blank templates. Inspect the staged diff before committing. Please avoid uploading third-party articles or images.

有关解析阶段、数据格式和可选部署方式，见[架构文档](ARCHITECTURE.md)。如需提交安全相关问题，请优先使用仓库提供的私密报告入口，勿在公开 Issue 中披露敏感信息。
