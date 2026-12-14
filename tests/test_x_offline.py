"""Synthetic, offline regression cases. Real post checks belong to scripts/live.py."""
import json

import pytest

from readbridge.article import parse_article
from readbridge.model import document
from readbridge.x import parse_mirror, parse_public

URL = "https://x.com/case/status/100"
PHOTO = "https://pbs.twimg.com/media/example.jpg"
POSTER = "https://pbs.twimg.com/media/cover.jpg"
VIDEO = "https://video.twimg.com/example.mp4"
VARIANTS = [
    {"content_type": "application/x-mpegURL", "url": "https://video.twimg.com/index.m3u8"},
    {"content_type": "video/mp4", "bitrate": 600, "url": "https://video.twimg.com/low.mp4"},
    {"content_type": "video/mp4", "bit_rate": 1200, "url": VIDEO},
]


def tweet(text="测试 &amp; observation", sid="100", handle="case"):
    return {
        "__typename": "Tweet",
        "rest_id": sid,
        "core": {"user_results": {"result": {"core": {"screen_name": handle, "name": "Test"}}}},
        "details": {"full_text": text, "created_at_ms": 1704067200000},
    }


def page(post, sid="100", thread=()):
    # Public pages hold a JSON string containing another JSON object.
    data = {
        "tweet_result_by_rest_id": {"rest_id": sid, "result": post},
        "threaded_conversation_with_injections_v2": {
            "instructions": [
                {"__typename": "TimelineTweet", "display_type": "SelfThread",
                 "tweet_results": {"result": child}} for child in thread
            ]
        },
    }
    return "value:" + json.dumps(json.dumps({"data": data}, separators=(",", ":"))) + ";"


def fx(**kwargs):
    t = {
        "id": "100", "text": "sample", "raw_text": {"text": "sample"},
        "author": {"name": "Test", "screen_name": "case"},
        "created_at": "Mon Jan 01 00:00:00 +0000 2024",
    }
    t.update(kwargs)
    return parse_mirror(json.dumps({"tweet": t}), URL, "fx")


def article(*blocks, **fields):
    nodes = [
        {"key": str(i), **({"text": b, "type": "unstyled"} if isinstance(b, str) else b)}
        for i, b in enumerate(blocks)
    ]
    return {
        "title": "样例", "content_state": {"blocks": nodes},
        "plain_text": "\n".join(b["text"] for b in nodes), **fields,
    }


def read_article(data):
    doc = document(URL, "x-public")
    doc.author, doc.handle, doc.published_at = "Test", "case", "2024-01-01T00:00:00Z"
    return parse_article(doc, data)


def test_target_id_must_match_both_wrapper_and_result():
    for body in (page(tweet(), sid="101"), page(tweet(sid="101"))):
        assert parse_public(body, URL).status == "Failed"
    response = page(tweet("other", "101"), sid="101") + page(tweet())
    doc = parse_public(response, URL)
    assert (doc.status, doc.text, doc.kind) == ("Complete", "测试 & observation", "tweet")
    assert doc.published_at.startswith("2024-01-01") and doc.handle == "case"


@pytest.mark.parametrize("post", [
    {}, {"__typename": "TweetTombstone"}, {"__typename": "TweetUnavailable"},
])
def test_inaccessible_entry_returns_no_body(post):
    doc = parse_public(page(post), URL)
    assert doc.status == "Failed" and not doc.text and doc.warnings


def test_protected_author_is_not_read():
    post = tweet("private")
    post["core"]["user_results"]["result"]["privacy"] = {"protected": True}
    for doc in [parse_public(page(post), URL), fx(author={"protected": True}, text="private")]:
        assert doc.status == "Failed" and not doc.text and not doc.markdown


def test_trailing_real_link_in_note_with_video_is_preserved():
    # A link at the end of a NoteTweet can be independent of its attached video.
    post = tweet("preview https://t.co/media")
    post["note_tweet"] = {"note_tweet_results": {"result": {
        "text": "完整正文 🌕 https://t.co/body",
        "entity_set": {"urls": [{"url": "https://t.co/body", "expanded_url": "https://example.org/story"}]},
    }}}
    post["media_entities2"] = [
        {"type": "video", "media_url_https": POSTER, "video_info": {"variants": VARIANTS}},
    ]
    doc = parse_public(page(post), URL)
    assert doc.status == "Complete" and doc.kind == "long_tweet"
    assert doc.text == "完整正文 🌕 https://example.org/story"
    assert doc.media[0].url == VIDEO and doc.media[0].poster == POSTER
    assert VIDEO in doc.markdown and POSTER in doc.markdown


def test_trailing_media_placeholder_does_not_pollute_body():
    post = tweet("照片 https://t.co/photo")
    post["media_entities2"] = [{"type": "photo", "media_url_https": PHOTO, "ext_alt_text": "落日"}]
    doc = parse_public(page(post), URL)
    assert doc.text == "照片" and doc.images == [PHOTO]
    assert "![落日]" in doc.markdown


def test_missing_note_and_missing_quote_are_not_complete():
    for key, value in [
        ("note_tweet", {"note_tweet_results": {}}),
        ("quoted_tweet_results", {"result": {"__typename": "TweetUnavailable"}}),
    ]:
        doc = parse_public(page({**tweet(), key: value}), URL)
        assert doc.status == "Partial" and doc.warnings


def test_quote_and_thread_preserve_roles_and_deduplicate():
    root = tweet("root")
    root["quoted_tweet_results"] = {"result": tweet("引用", "201", "writer")}
    second = tweet("补充", "101")
    body = page(root, thread=[root, second, second, tweet("unrelated", "102", "other")])
    doc = parse_public(body, URL)
    assert doc.text == "root" and doc.status == "Complete"
    assert [q.text for q in doc.quotes] == ["引用"]
    assert doc.quotes[0].canonical_url == "https://x.com/writer/status/201"
    assert [reply.text for reply in doc.thread] == ["补充"]


def test_full_article_wins_over_earlier_preview_for_same_post():
    def embedded_article(value):
        return {**tweet("https://t.co/short"), "article": {"article_results": {"result": value}}}

    preview = {"title": "样例", "preview_text": "开头"}
    doc = parse_public(page(embedded_article(preview)) + page(embedded_article(article("开头", "结束"))), URL)
    assert doc.kind == "article" and doc.status == "Complete"
    assert doc.text == "开头\n结束" and doc.evidence
    assert doc.title == "样例" and "t.co/" not in doc.markdown


def test_article_inline_ranges_count_utf16_and_keep_structure():
    data = article(
        {"type": "header-two", "text": "分节"},
        {"type": "unstyled", "text": "🌅 查看当天",
         "entity_ranges": [{"key": 7, "offset": 3, "length": 2}],
         "inline_style_ranges": [{"style": "BOLD", "offset": 5, "length": 2}]},
        {"type": "ordered-list-item", "text": "有序"},
        {"type": "unordered-list-item", "text": "无序"},
        {"type": "blockquote", "text": "引用"},
    )
    data["content_state"]["entity_map"] = [
        {"key": "7", "value": {"type": "LINK", "data": {"url": "https://example.org/info"}}},
    ]
    doc = read_article(data)
    assert doc.status == "Complete" and doc.text == data["plain_text"]
    assert "🌅 [查看](https://example.org/info)**当天**" in doc.markdown
    for token in ("## 分节", "1. 有序", "- 无序", "> 引用"):
        assert token in doc.markdown


def test_mirror_article_embedded_media_code_and_divider_keep_order():
    def atomic(key):
        return {"type": "atomic", "text": " ", "entityRanges": [{"key": key, "offset": 0, "length": 1}]}

    code = "```txt\nhello\n```"
    intro = "这是镜像返回的正文开头。" * 10
    data = article(intro, atomic(1), atomic(2), atomic(3), "收尾。" * 40, preview_text=intro[:75])
    del data["plain_text"]
    data["content"] = data.pop("content_state")
    data["content"]["entityMap"] = [
        {"key": "1", "value": {"type": "MEDIA", "data": {"mediaItems": [{"mediaId": "10"}, {"mediaId": "11"}]}}},
        {"key": "2", "value": {"type": "MARKDOWN", "data": {"markdown": code}}},
        {"key": "3", "value": {"type": "DIVIDER", "data": {}}},
    ]
    data["media_entities"] = [
        {"media_id": "10", "media_info": {"original_img_url": PHOTO}},
        {"media_id": "11", "media_info": {"__typename": "ApiVideo", "variants": VARIANTS,
                                          "preview_image": {"original_img_url": POSTER}}},
    ]
    doc = fx(article=data)
    assert doc.kind == "article" and doc.images == [PHOTO]
    assert doc.media[0].poster == POSTER and doc.media[0].url == VIDEO
    assert code in doc.text and doc.status == "Complete"
    positions = [doc.markdown.index(t) for t in (intro, PHOTO, POSTER, VIDEO, code, "---", "收尾")]
    assert positions == sorted(positions)


@pytest.mark.parametrize("data", [
    {"title": "只有标题"},
    {"title": "只有预览", "preview_text": "首段"},
    article("内容", plain_text="内容\n缺失的段落"),
    article("内容", title=""),
    article("下文省略…"),
    article("句子", is_truncated=True),
    article("开头", {"type": "atomic", "text": " ", "entity_ranges": [{"key": 7}]}),
    article({"type": "unstyled", "text": "短", "entity_ranges": [{"key": 7, "offset": 0, "length": 3}]}),
])
def test_article_negative_evidence_overrides_complete(data):
    doc = read_article(data)
    assert doc.status != "Complete" and doc.warnings


def test_no_plain_text_and_duplicate_block_keys_do_not_establish_completeness():
    data = article("甲" * 120, "乙" * 120, "丙" * 120, preview_text="甲" * 75)
    del data["plain_text"]
    data["content_state"]["blocks"][1]["key"] = "0"
    doc = read_article(data)
    assert doc.status != "Complete" and doc.warnings


def test_mirror_errors_and_ambiguous_cards_are_not_successes():
    assert fx(id="101").status == "Failed"
    assert parse_mirror('{"code":404,"tweet":null}', URL, "fx").status == "Failed"
    for text in ["https://t.co/short", "https://x.com/i/article/12345", "正文…"]:
        doc = fx(text=text)
        assert doc.status != "Complete" and doc.warnings


def test_mirror_note_flag_carries_more_information_than_expanded_url_length():
    assert fx(text="x" * 315, is_note_tweet=False).kind == "tweet"
    assert fx(text="正文", is_note_tweet=True).kind == "long_tweet"


def test_alternate_mirror_can_represent_media_and_quoted_post():
    quoted = {"tweetID": "201", "user_name": "Other", "user_screen_name": "other",
              "date": "2024-01-01", "text": "原文"}
    data = {
        "tweetID": "100", "user_name": "Test", "user_screen_name": "case",
        "date": "2024-01-02", "text": "评论", "qrt": quoted,
        "media_extended": [{"type": "image", "url": PHOTO}],
    }
    doc = parse_mirror(json.dumps(data), URL, "vx")
    assert doc.images == [PHOTO] and doc.quotes[0].text == "原文"
    assert doc.status == "Complete"


def test_self_reply_can_be_tagged_as_a_regular_tweet():
    reply = {**tweet("same author", "101"), "reply_to_results": {"rest_id": "100"}}
    stranger = {**tweet("unrelated", "102", "other"), "reply_to_results": {"rest_id": "100"}}
    other_parent = {**tweet("different root", "103"), "reply_to_results": {"rest_id": "999"}}
    body = page(tweet(), thread=[reply, stranger, other_parent]).replace("SelfThread", "Tweet")
    doc = parse_public(body, URL)
    assert [item.text for item in doc.thread] == ["same author"]


def test_thread_quote_back_to_root_can_be_exported_without_cycles():
    quote = tweet("")
    reply = {**tweet("follow-up", "101"), "quoted_tweet_results": {"result": quote}}
    doc = parse_public(page(tweet("opening"), thread=[reply]), URL)
    serialized = json.loads(doc.model_dump_json())
    backlink = serialized["thread"][0]["quotes"][0]
    assert backlink["text"] == "opening" and not backlink["thread"]
    assert doc.status == "Complete"


def test_partial_embedded_quote_keeps_thread_partial():
    child = tweet("follow-up", "101")
    child["quoted_tweet_results"] = {"result": {"__typename": "TweetUnavailable"}}
    doc = parse_public(page(tweet(), thread=[child]), URL)
    assert doc.status == "Partial" and doc.thread[0].status == "Partial"


def test_structured_but_unverified_article_remains_unknown():
    data = article("未核实的单段正文")
    del data["plain_text"]
    doc = read_article(data)
    assert doc.text == "未核实的单段正文"
    assert doc.status == "Unknown" and doc.warnings
