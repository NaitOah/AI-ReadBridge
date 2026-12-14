"""Parse only data already in public X pages and documented mirror responses."""

import html
import json
import re
from datetime import datetime, timezone

from .article import best_video, parse_article
from .model import document, esc, truncated


def timestamp(ms):
    return (
        datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="seconds")
        if ms
        else ""
    )


def author(t):
    u = t.get("core", {}).get("user_results", {}).get("result", {})
    return u.get("core") or u.get("legacy") or {}


def embedded(page):
    decoder = json.JSONDecoder()
    for match in list(re.finditer(r'value:"\{\\"data\\"', page))[:80]:
        try:
            value, _ = decoder.raw_decode(page, match.start() + 6)
            yield json.loads(value)["data"]
        except (ValueError, KeyError, TypeError):
            continue


def timeline(v, reply_id=None):
    if isinstance(v, dict):
        if v.get("__typename") == "TimelineTweet":
            if (reply_id is None and v.get("display_type") == "SelfThread") or (
                reply_id
                and v.get("tweet_results", {})
                .get("result", {})
                .get("reply_to_results", {})
                .get("rest_id")
                == reply_id
            ):
                yield v.get("tweet_results", {}).get("result", {})
        else:
            for child in v.values():
                yield from timeline(child, reply_id)
    elif isinstance(v, list):
        for child in v:
            yield from timeline(child, reply_id)


def format_tweet(d, text, verified, parts):
    d.text = text.strip()
    d.markdown = "\n\n".join(
        x for x in [esc(d.text).replace("\n", "  \n"), *parts] if x
    )
    if not d.handle or not d.published_at:
        d.warn("缺少作者账号或时间")
    if any(q.status != "Complete" for q in d.quotes):
        d.warn("引用内容不完整")
    if re.fullmatch(r"https?://(?:x\.com/i/article/\d+|t\.co/\w+)", d.text):
        d.warn("仅返回短链或文章入口")
    if truncated(d.text) and not (parts or d.quotes):
        d.warn("正文可能被截断")
    return d.finish(verified)


def native_post(t, url, article=None, depth=0):
    d = document(url, "x-public")
    u = author(t)
    d.author = u.get("name", "")
    d.handle = u.get("screen_name", "")
    fields = t.get("details", {})
    d.published_at = timestamp(fields.get("created_at_ms"))
    if article:
        if not d.published_at:
            d.published_at = timestamp(
                article.get("metadata", {}).get("first_published_at_secs", 0) * 1000
            )
        return parse_article(d, article)
    note = (t.get("note_tweet") or {}).get("note_tweet_results", {}).get("result", {})
    text = note.get("text") or fields.get("full_text", "")
    if t.get("note_tweet"):
        d.kind = "long_tweet"
        if not note.get("text"):
            d.warn("未获取长帖展开内容")
    items = t.get("media_entities2") or []
    links = note.get("entity_set", {}).get("urls", []) or t.get("url_entities", [])
    if items:
        # Drop only the trailing media placeholder outside the display range.
        text = (
            re.sub(r"\s*https://t\.co/\w+$", "", text)
            if not any(text.endswith(x.get("url", "")) for x in links)
            else text
        )
    for link in links:
        if link.get("url") and link.get("expanded_url"):
            text = text.replace(link["url"], link["expanded_url"])
    text = html.unescape(text)
    parts = []
    for obj in items:
        src = obj.get("media_url_https", "")
        if obj.get("type") == "photo":
            parts.append(d.image(src, obj.get("ext_alt_text", "")))
        elif obj.get("type") in ("video", "animated_gif"):
            parts.append(
                d.video(best_video(obj.get("video_info", {}).get("variants", [])), src)
            )
        else:
            d.warn("媒体未加载")
    q = t.get("quoted_tweet_results")
    if q:
        child = q.get("result") or {}
        if (
            depth < 5
            and child.get("rest_id")
            and (author(child).get("screen_name") or child.get("details"))
        ):
            link = f"https://x.com/{author(child).get('screen_name', 'i')}/status/{child['rest_id']}"
            qa = child.get("article", {}).get("article_results", {}).get("result")
            d.quotes.append(native_post(child, link, qa, depth + 1))
        else:
            d.warn("引用帖未展开")
    if fields.get("truncated") or t.get("truncated"):
        d.warn("原站返回了截断标记")
    if note.get("text"):
        d.evidence.append("原站 NoteTweet 正文")
    elif "full_text" in fields:
        d.evidence.append("原站 full_text 字段")
    return format_tweet(d, text, bool(d.evidence), parts)


def parse_public(page, url):
    post_id = url.rsplit("/", 1)[-1]
    posts = []
    articles = []
    thread = []
    replies = []
    for packet in embedded(page):
        entry = packet.get("tweet_result_by_rest_id") or {}
        if str(entry.get("rest_id")) != post_id:
            continue
        post = entry.get("result") or {}
        if post.get("__typename") in ("TweetTombstone", "TweetUnavailable"):
            d = document(url, "x-public")
            d.warn("原站标记帖子不可访问")
            return d
        if post.get("rest_id") and str(post["rest_id"]) != post_id:
            continue
        if (
            post.get("core", {})
            .get("user_results", {})
            .get("result", {})
            .get("privacy", {})
            .get("protected")
        ):
            d = document(url, "x-public")
            d.warn("受保护的帖子")
            return d
        if not post:
            continue
        posts.append(post)
        a = (post.get("article") or {}).get("article_results", {}).get("result")
        if a:
            articles.append(a)
        timeline_data = packet.get("threaded_conversation_with_injections_v2")
        thread.extend(timeline(timeline_data))
        replies.extend(timeline(timeline_data, post_id))
    if not posts:
        d = document(url, "x-public")
        d.warn("原站没有匹配目标 ID 的公开正文")
        return d
    article = max(
        articles,
        key=lambda a: len(a.get("content_state", {}).get("blocks", [])),
        default=None,
    )
    d = native_post(posts[0], url, article)
    explicit = bool(thread)
    if not explicit:
        thread = replies
    seen = {post_id}
    for t in thread[:100]:
        sid = t.get("rest_id")
        if (
            sid
            and sid not in seen
            and author(t).get("screen_name", "").lower() == d.handle.lower()
        ):
            seen.add(sid)
            link = f"https://x.com/{d.handle}/status/{sid}"
            child = native_post(
                t,
                link,
                (t.get("article") or {}).get("article_results", {}).get("result"),
            )

            # A thread can quote its own root. Resolve the reference without recursing.
            def backref(node):
                for i, q in enumerate(node.quotes):
                    if q.url.endswith("/" + post_id) and not q.text:
                        node.quotes[i] = d.model_copy(update={"thread": []})
                    else:
                        backref(q)
                if node.warnings == ["引用内容不完整"] and all(
                    q.status == "Complete" for q in node.quotes
                ):
                    node.warnings.clear()
                    node.status = "Complete"

            backref(child)
            d.thread.append(child)
    if d.thread:
        d.evidence.append(
            f"原站 SelfThread · 另有 {len(d.thread)} 条同作者内容"
            if explicit
            else "原站出现作者自回复"
        )
        if any(c.status != "Complete" for c in d.thread) or len(thread) > 100:
            d.warn("部分线程内容可能缺失")
            d.status = "Partial"
    return d


def mirror_post(t, url, source="fx", depth=0):
    d = document(url, source)
    if str(t.get("id") or t.get("tweetID")) != url.rsplit("/", 1)[-1]:
        d.warn("镜像未返回目标帖子")
        return d
    u = t.get("author") or {}
    d.author = u.get("name") or t.get("user_name", "")
    d.handle = u.get("screen_name") or t.get("user_screen_name", "")
    if u.get("protected"):
        d.warn("受保护的帖子")
        return d
    d.published_at = t.get("created_at") or t.get("date") or ""
    if t.get("article"):
        return parse_article(d, t["article"])
    text = t.get("text") or ""
    if t.get("is_note_tweet") or (source == "vx" and len(text) > 300):
        d.kind = "long_tweet"
    if t.get("truncated") or t.get("is_truncated"):
        d.warn("镜像只返回部分正文")
    parts = []
    for m in (t.get("media") or {}).get("all") or t.get("media_extended") or []:
        if m.get("type") in ("image", "photo"):
            parts.append(d.image(m.get("url"), m.get("altText") or m.get("alt_text")))
        else:
            parts.append(
                d.video(m.get("url"), m.get("thumbnail_url") or m.get("thumbnailURL"))
            )
    q = t.get("quote") or t.get("qrt")
    if q and depth < 5 and (q.get("id") or q.get("tweetID")):
        link = f"https://x.com/i/status/{q.get('id') or q['tweetID']}"
        d.quotes.append(mirror_post(q, link, source, depth + 1))
    elif q or t.get("qrtURL"):
        d.warn("缺少引用帖")
    verified = bool(d.author and ("raw_text" in t or t.get("tweetID")))
    if verified:
        d.evidence.append("镜像返回匹配的帖子 ID 和结构化正文字段")
    return format_tweet(d, text, verified, parts)


def parse_mirror(raw, url, source):
    packet = json.loads(raw)
    t = packet.get("tweet") if source == "fx" else packet
    if not t:
        d = document(url, source)
        d.warn("镜像未找到此帖" if packet.get("code") == 404 else "镜像无正文")
        return d
    return mirror_post(t, url, source)
