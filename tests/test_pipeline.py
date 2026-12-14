"""Synthetic, network-free integration tests for resolver sequencing and imports."""
import asyncio
import json
from dataclasses import replace

import pytest

from readbridge import pipeline as p

URL = "https://x.com/case/status/100"
FX = "https://api.fxtwitter.com/case/status/100"
VX = "https://api.vxtwitter.com/case/status/100"
THREAD = "https://api.fxtwitter.com/2/thread/100"
WEB = "https://example.org/story"
EMPTY = '<html><head><meta property="og:title" content="Preview only"></head></html>'
PREVIEW = "开篇。" * 30
ARTICLE = {"title": "试读", "preview_text": PREVIEW}
BLOCKS = [PREVIEW, "中段。" * 45, "最后一段。"]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Queue synthetic outcomes. Even an unexpected request fails before DNS or HTTP."""
    calls = []
    pending = {}
    monkeypatch.setenv("RB_MIRRORS", "1")

    def queue(url, *responses):
        pending.setdefault(url, []).extend(responses)
        return calls

    async def fetch(url):
        calls.append(url)
        if not pending.get(url):
            pytest.fail("unexpected fetch: " + url)
        item = pending[url].pop(0)
        if isinstance(item, Exception):
            raise item
        if callable(item):
            return await item()
        return item if isinstance(item, str) else json.dumps(item)

    monkeypatch.setattr(p, "fetch", fetch)
    return queue


def public(*, preview=False, reply=None, explicit=True, protected=False):
    def record(sid, text):
        return {
            "__typename": "Tweet", "rest_id": sid,
            "core": {"user_results": {"result": {
                "core": {"screen_name": "case", "name": "Test"},
                "privacy": {"protected": protected},
            }}},
            "details": {"created_at_ms": 1704067200000, "full_text": text},
        }

    post = record("100", "opening")
    if preview:
        post["article"] = {"article_results": {"result": ARTICLE}}
    data = {"tweet_result_by_rest_id": {"rest_id": "100", "result": post}}
    if reply is not None:
        child = record("101", reply)
        child["reply_to_results"] = {"rest_id": "100"}
        data["threaded_conversation_with_injections_v2"] = [{
            "__typename": "TimelineTweet", "display_type": "SelfThread" if explicit else "Tweet",
            "tweet_results": {"result": child},
        }]
    return "value:" + json.dumps(json.dumps({"data": data}, separators=(",", ":")))


def mirror(sid="100", text="mirror", handle="case"):
    return {
        "id": sid, "text": text, "raw_text": {"text": text}, "created_at": "2024-01-01",
        "author": {"screen_name": handle, "name": "Test"},
    }


def full_article(handle="case"):
    content = {"blocks": [
        {"type": "unstyled", "key": str(i), "text": t} for i, t in enumerate(BLOCKS)
    ]}
    return {"tweet": {**mirror(handle=handle), "article": {**ARTICLE, "content": content}}}


def run(url=URL, *, pipe=None, original=None):
    return asyncio.run((pipe or p.Pipeline()).run(url, original))


def test_public_success_stops_before_any_mirror_and_retains_original(offline):
    calls = offline(URL, public())
    original = "https://twitter.com/case/status/100?lang=zh"
    doc = run(original=original)
    assert doc.status == "Complete" and doc.source == "x-public" and calls == [URL]
    assert doc.url == original and doc.canonical_url == URL


def test_protected_post_ends_pipeline_without_contacting_mirrors(offline):
    calls = offline(URL, public(protected=True))
    doc = run()
    assert doc.status == "Failed" and not doc.text and calls == [URL]


def test_bad_first_mirror_falls_through_to_second_and_reports_health(offline):
    pipe = p.Pipeline()
    calls = offline(URL, EMPTY)
    offline(FX, "<html>Bad gateway</html>")
    offline(VX, {"tweetID": "100", "user_name": "Test", "user_screen_name": "case",
                 "date": "2024-01-01", "text": "正文"})
    doc = run(pipe=pipe)
    assert calls == [URL, FX, VX] and doc.source == "vx" and doc.text == "正文"
    assert [a.status for a in doc.attempts] == ["Failed", "Failed", "Complete"]
    for attempt in doc.attempts:
        state = pipe.health[attempt.source]
        assert state["runs"] == 1 and state["last"] == attempt.model_dump()
        assert state["timeout"] > 0 and state["capabilities"]
    assert pipe.health["web"]["runs"] == 0


def test_timed_out_stage_is_cancelled_and_next_stage_can_finish(offline, monkeypatch):
    cancelled = []

    async def blocked():
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.append(True)

    monkeypatch.setattr(p, "PUBLIC", replace(p.PUBLIC, timeout=0.01))
    offline(URL, blocked)
    offline(FX, {"tweet": mirror()})
    doc = asyncio.run(asyncio.wait_for(p.Pipeline().run(URL), timeout=2))
    assert cancelled and doc.status == "Complete" and doc.source == "fx"
    assert doc.attempts[0].status == "Failed" and "超时" in doc.attempts[0].reason


@pytest.mark.parametrize("error", [p.FetchError("HTTP 503"), p.aiohttp.ClientConnectionError()])
def test_transient_fetch_is_retried_once(offline, error):
    calls = offline(URL, error, public())
    doc = run()
    assert calls == [URL, URL] and len(doc.attempts) == 1 and doc.status == "Complete"


def test_failure_is_isolated_and_exception_details_stay_out_of_logs(offline, caplog):
    pipe = p.Pipeline()
    calls = offline(URL, RuntimeError("private-fixture-data"), public())
    offline(FX, {"tweet": mirror()})
    with caplog.at_level("INFO", logger="readbridge"):
        first, second = run(pipe=pipe), run(pipe=pipe)
    assert calls == [URL, FX, URL] and (first.source, second.source) == ("fx", "x-public")
    assert first.attempts[0].status == "Failed" and second.attempts[0].status == "Complete"
    assert pipe.health["x-public"]["runs"] == 2 and pipe.health["fx"]["runs"] == 1
    assert "private-fixture-data" not in caplog.text + first.model_dump_json()


def test_all_sources_fail_report_explicit_next_step_and_reuse_html(offline):
    calls = offline(URL, EMPTY)
    offline(FX, p.FetchError("HTTP 404"))
    offline(VX, p.FetchError("HTTP 410"))
    doc = run()
    assert calls == [URL, FX, VX]
    assert [a.source for a in doc.attempts] == ["x-public", "fx", "vx", "web"]
    assert doc.status == "Failed" and not doc.text
    assert any("不可访问" in w for w in doc.warnings)
    assert any("导入" in w for w in doc.warnings)


def test_mirrors_disabled_still_try_html_without_reposting(offline, monkeypatch):
    monkeypatch.setenv("RB_MIRRORS", "0")
    calls = offline(URL, '<article><div data-testid="tweetText">页面中可读内容</div></article>')
    doc = run()
    assert calls == [URL] and [a.source for a in doc.attempts] == ["x-public", "web"]
    assert doc.text == "页面中可读内容" and doc.status != "Complete" and doc.warnings


def test_full_mirror_body_keeps_public_article_reply(offline):
    calls = offline(URL, public(preview=True, reply="author addendum"))
    offline(FX, full_article())
    doc = run()
    assert calls == [URL, FX] and doc.source == "fx" and doc.status == "Complete"
    assert doc.kind == "article" and doc.text == "\n".join(BLOCKS)
    assert [(t.text, t.source) for t in doc.thread] == [("author addendum", "x-public")]


def test_expanded_article_with_incomplete_thread_stays_partial(offline):
    offline(URL, public(preview=True, reply="omitted…"))
    offline(FX, full_article())
    offline(VX, {"tweetID": "100", "user_name": "Test", "user_screen_name": "case",
                 "date": "2024-01-01", "text": "card only"})
    doc = run()
    assert doc.kind == "article" and doc.text.endswith(BLOCKS[-1])
    assert doc.thread[0].text == "omitted…" and doc.status == "Partial" and doc.warnings


def test_unrelated_author_cannot_inherit_public_replies(offline):
    offline(URL, public(preview=True, reply="author addendum"))
    offline(FX, full_article(handle="other"))
    offline(VX, p.FetchError("HTTP 404"))
    doc = run()
    assert doc.status != "Complete" and doc.handle == "case" and doc.text == PREVIEW
    assert doc.thread[0].text == "author addendum"


def test_shorter_mirror_cannot_hide_missing_thread_content(offline):
    offline(URL, public(reply="truncated…"))
    offline(FX, {"tweet": mirror()})
    offline(VX, p.FetchError("HTTP 404"))
    doc = run()
    assert doc.source == "x-public" and doc.thread[0].status == "Partial"
    assert doc.status == "Partial" and doc.warnings


def test_author_reply_crosscheck_deduplicates_and_excludes_other_authors(offline):
    calls = offline(URL, public(reply="first reply", explicit=False))
    offline(THREAD, {"thread": [
        mirror(), mirror("101", "duplicate"), mirror("102", "stranger", "other"),
        mirror("103", "second reply"), mirror("103", "duplicate"),
    ]})
    doc = run()
    assert calls == [URL, THREAD] and doc.status == "Complete"
    assert [t.text for t in doc.thread] == ["first reply", "second reply"]
    assert [a.source for a in doc.attempts] == ["x-public", "fx-thread"]


def test_unmatched_thread_does_not_replace_observed_reply(offline):
    offline(URL, public(reply="first reply", explicit=False))
    offline(THREAD, {"thread": [mirror("900"), mirror("901", "unrelated")]})
    offline(FX, {"tweet": mirror()})
    offline(VX, p.FetchError("HTTP 404"))
    doc = run()
    assert [t.text for t in doc.thread] == ["first reply"]
    assert doc.status == "Partial" and doc.attempts[1].status == "Failed"


def test_general_page_never_goes_to_x_resolvers(offline):
    calls = offline(WEB, "<article><h1>标题</h1>" + "<p>" + "段落。" * 45 + "</p>" +
                    ("<p>" + "内容。" * 45 + "</p>") * 2 + "</article>")
    doc = run(WEB)
    assert calls == [WEB] and doc.platform == "web" and doc.status == "Complete"
    assert doc.title == "标题" and [a.source for a in doc.attempts] == ["web"]


@pytest.mark.parametrize("source,expected", [("browser", "Complete"), ("safari", "Complete"), ("manual", "Unknown")])
def test_import_requires_explicit_rendered_page_evidence(source, expected):
    pipe = p.Pipeline()
    markup = (
        '<article><h1>试读</h1><div data-testid="User-Name">Test @case</div>'
        '<a href="/case/status/100"><time datetime="2024-01-01">1</time></a>'
        '<div class="x-article-body" data-rb-end="true">'
        + "".join(f"<p>{item}</p>" for item in BLOCKS)
        + '<script>ignored()</script><aside>advert</aside></div></article>'
    )
    doc = asyncio.run(pipe.ingest(URL, source, markup, ""))
    assert doc.kind == "article" and doc.status == expected
    assert doc.text.endswith(BLOCKS[-1]) and "ignored" not in doc.markdown and "advert" not in doc.text
    assert pipe.health[source]["interactive"] and pipe.health[source]["runs"] == 1
    assert len(doc.attempts) == 1 and doc.attempts[0].source == source


@pytest.mark.parametrize("text,status", [("手工导入", "Unknown"), ("省略…", "Partial"), ("", "Failed")])
def test_pasted_text_never_assumes_completeness(text, status):
    doc = asyncio.run(p.Pipeline().ingest(URL, "manual", "", text))
    assert doc.text == text and doc.status == status and doc.warnings


def imported_post(sid, name, body):
    return (
        f'<article><div data-testid="User-Name">Writer @{name}</div>'
        f'<a href="/{name}/status/{sid}?lang=zh"><time datetime="2024-01-01">1</time></a>'
        f'<div data-testid="tweetText">{body}</div></article>'
    )


@pytest.mark.parametrize("sid", ["1009", "999"])
def test_import_with_only_a_different_status_id_is_rejected(sid):
    markup = imported_post(sid, "other", "wrong article")
    doc = asyncio.run(p.Pipeline().ingest(URL, "safari", markup, ""))
    assert doc.status == "Failed" and not doc.text and doc.warnings


def test_import_picks_exact_id_even_after_another_post_quoting_target():
    other = imported_post("900", "other", "different body")
    quote = '<div data-testid="quoteTweet">' + imported_post("100", "case", "old copy") + '</div>'
    markup = other.replace("</article>", quote + "</article>") + imported_post("100", "case", "target")
    doc = asyncio.run(p.Pipeline().ingest(URL, "browser", markup, ""))
    assert doc.status == "Complete" and doc.text == "target" and doc.handle == "case"


def test_new_platform_stage_registers_its_own_health_without_global_edits():
    stage = p.Resolver("custom-test", ("story",), 2)

    class Adapter:
        def accepts(self, url):
            return url == WEB

        def stages(self, url):
            return [stage]

        async def resolve(self, resolver, url, state):
            doc = p.document(url, resolver.source)
            doc.text = doc.markdown = "private-fixture-body"
            return doc.finish(True)

    pipe = p.Pipeline([Adapter()])
    first, second = run(WEB, pipe=pipe), run(WEB, pipe=pipe)
    assert first.status == second.status == "Complete"
    metrics = pipe.health["custom-test"]
    assert metrics["runs"] == 2 and metrics["timeout"] == 2 and "story" in metrics["capabilities"]
    assert "private-fixture-body" not in json.dumps(pipe.health)
    assert "custom-test" not in p.Pipeline().health


def test_health_and_logs_contain_no_user_url_or_body(offline, caplog):
    pipe = p.Pipeline()
    original_url = WEB + "?ref=private-fixture-url"
    private_text = "private-fixture-body"
    offline(original_url, f"<article><h1>private-fixture-title</h1><p>{private_text}</p></article>")
    with caplog.at_level("INFO", logger="readbridge"):
        doc = run(original_url, pipe=pipe)
        imported = asyncio.run(pipe.ingest(original_url, "manual", "", private_text))
    assert private_text in doc.text and private_text in imported.text
    assert "private-fixture" not in caplog.text + json.dumps(pipe.health)


def test_concurrent_runs_keep_pages_and_attempts_separate(offline, monkeypatch):
    monkeypatch.setenv("RB_MIRRORS", "0")
    pipe = p.Pipeline()
    second = "https://x.com/other/status/200"

    async def concurrent():
        second_started = asyncio.Event()

        async def delayed():
            await second_started.wait()
            return imported_post("100", "case", "first body")

        async def immediate():
            second_started.set()
            return imported_post("200", "other", "second body")

        offline(URL, delayed)
        offline(second, immediate)
        return await asyncio.wait_for(asyncio.gather(pipe.run(URL), pipe.run(second)), timeout=2)

    one, two = asyncio.run(concurrent())
    assert (one.text, two.text) == ("first body", "second body")
    assert (one.canonical_url, two.canonical_url) == (URL, second)
    assert len(one.attempts) == len(two.attempts) == 2
    assert pipe.health["web"]["runs"] == 2


@pytest.mark.parametrize("markup", [
    EMPTY,
    "<html><title>Log in</title><main>Sign in</main></html>",
    "<body><div>Loading…</div></body>",
    '<html><script type="module">ignored()</script></html>',
])
def test_http_success_does_not_establish_page_completeness(offline, markup):
    offline(WEB, markup)
    doc = run(WEB)
    assert doc.status != "Complete" and doc.warnings and not doc.text
