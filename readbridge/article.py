"""Render X's public Draft-style document. Offsets are UTF-16 code units."""

import re
from itertools import pairwise

from .model import esc, safe_link, truncated

HEADINGS = {
    "header-one": "# ",
    "header-two": "## ",
    "header-three": "### ",
    "header-four": "#### ",
    "blockquote": "> ",
    "unordered-list-item": "- ",
    "ordered-list-item": "1. ",
    "unstyled": "",
    "paragraph": "",
}
STYLES = {"bold": "**", "italic": "*", "strikethrough": "~~", "code": "`"}


def inline(block, entities, doc):
    text = block["text"]
    units = text.encode("utf-16-le")
    spans = []
    cuts = {0, len(units)}
    for key in ["entity_ranges", "inline_style_ranges"]:
        for r in block.get(
            key,
            block.get(
                "entityRanges" if key == "entity_ranges" else "inlineStyleRanges", []
            ),
        ):
            start, end = 2 * r["offset"], 2 * (r["offset"] + r["length"])
            if not 0 <= start < end <= len(units):
                doc.warn("行内标记范围不完整")
                continue
            if key == "entity_ranges":
                ent = entities.get(str(r["key"]), {})
                if ent.get("type") == "TWEMOJI":
                    continue
                url = safe_link(ent.get("data", {}).get("url"))
                if not url:
                    doc.warn("缺少行内链接")
                    continue
                pair = ("[", "](" + url + ")")
            else:
                token = STYLES.get(r["style"].lower())
                if not token:
                    continue
                pair = (token, token)
            spans.append((start, end, *pair))
            cuts.update((start, end))
    result = []
    points = sorted(cuts)
    for start, end in pairwise(points):
        s = esc(units[start:end].decode("utf-16-le", "replace"))
        for a, b, left, right in spans:
            if a <= start and end <= b and s.strip():
                s = (
                    s[: len(s) - len(s.lstrip())]
                    + left
                    + s.strip()
                    + right
                    + s[len(s.rstrip()) :]
                )
        result.append(s)
    return "".join(result).replace("\n", "  \n")


def best_video(variants):
    choices = [v for v in variants if v.get("content_type") == "video/mp4"]
    return max(
        choices or variants or [{}],
        key=lambda v: v.get("bitrate") or v.get("bit_rate") or 0,
    ).get("url", "")


def atomic(b, entities, media, doc):
    md = []
    texts = []
    for r in b.get("entity_ranges", b.get("entityRanges", [])):
        ent = entities.get(str(r["key"]), {})
        data = ent.get("data", {})
        kind = ent.get("type")
        if kind == "DIVIDER":
            md.append("---")
        elif kind == "MEDIA":
            for item in data.get("media_items", data.get("mediaItems", [])):
                info = media.get(str(item.get("media_id", item.get("mediaId"))), {})
                if info.get("variants"):
                    md.append(
                        doc.video(
                            best_video(info["variants"]),
                            info.get("preview_image", {}).get("original_img_url"),
                        )
                    )
                else:
                    md.append(
                        doc.image(
                            info.get("original_img_url"), info.get("alt_text", "")
                        )
                    )
        elif kind == "MARKDOWN" and data.get("markdown"):
            texts.append(data["markdown"])
            code = data["markdown"]
            if (
                re.fullmatch(r"```[a-zA-Z0-9+#. _-]*\n[\s\S]*\n```", code.strip())
                and code.count("```") == 2
            ):
                md.append(code)
            else:
                md.append(esc(code))
                doc.warn("未验证的嵌入标记已转为纯文本")
        elif (
            kind in ("TWEET", "TWEET_EMBED")
            and str(data.get("tweet_id", data.get("tweetId", ""))).isdigit()
        ):
            md.append(
                "https://x.com/i/status/"
                + str(data.get("tweet_id", data.get("tweetId")))
            )
            doc.warn("内嵌帖子仅保留链接")
        else:
            doc.warn("文章含未识别的嵌入内容")
    if not md:
        doc.warn("文章嵌入块缺失")
    return "\n\n".join(md), "\n".join(texts) or b.get("text", "")


def parse_article(doc, a):
    doc.kind = "article"
    doc.title = a.get("title") or ""
    preview = a.get("preview_text") or ""
    state = a.get("content_state") or a.get("content") or {}
    blocks = state.get("blocks") or []
    if not blocks:
        doc.text = preview
        doc.markdown = esc(preview)
        doc.warn("只有文章预览，未获取正文块")
        return doc.finish(False)
    entities = {
        str(v["key"]): v["value"]
        for v in state.get("entity_map", state.get("entityMap", []))
    }
    media = {
        str(x["media_id"]): x.get("media_info", {}) for x in a.get("media_entities", [])
    }
    cover = a.get("cover_media") or (a.get("cover_media_results") or {}).get("result")
    parts = []
    texts = []
    if cover:
        parts.append(
            doc.image(cover.get("media_info", {}).get("original_img_url"), "封面")
        )
    prev = ""
    for b in blocks:
        kind = b["type"]
        if kind == "atomic":
            part, plain = atomic(b, entities, media, doc)
        else:
            plain = b["text"]
            part = inline(b, entities, doc)
            if kind == "code-block":
                part = "```\n" + plain + "\n```"
            elif kind not in HEADINGS:
                doc.warn("存在未识别的文章块")
            else:
                part = HEADINGS[kind] + part
        texts.append(plain)
        if kind.endswith("list-item") and prev == kind:
            parts[-1] += "\n" + part
        else:
            parts.append(part)
        prev = kind
    doc.text = "\n".join(texts)
    doc.markdown = "\n\n".join(x for x in parts if x.strip())
    body = "\n".join(x["text"] for x in blocks)
    same = a.get("plain_text") is not None and a["plain_text"] == body
    doc.evidence.append(f"{len(blocks)} 个结构块 · {len(body)} 字符")
    if same:
        doc.evidence.append("逐块拼接与原站纯文本完全相同")
    elif a.get("plain_text") and body.split() != a["plain_text"].split():
        doc.warn("结构块与原站纯文本不一致")
    if not doc.title or not doc.handle or not doc.published_at:
        doc.warn("标题或作者未确认")
    if not body.strip() or (
        preview and len(body.strip()) <= len(preview.strip()) and not same
    ):
        doc.warn("正文未超出预览")
    if (
        truncated(body)
        or a.get("is_truncated")
        or state.get("hasMore")
        or a.get("truncated")
    ):
        doc.warn("检测到文章末尾截断")
    keys = [b.get("key") for b in blocks]
    structured = (
        len(keys) >= 3
        and all(keys)
        and len(keys) == len(set(keys))
        and bool(preview)
        and len(body) > len(preview) + 100
        and body.strip()[:60] == preview.strip()[:60]
    )
    if not same and structured:
        doc.evidence.append("结构化内容超出预览且块键与引用可检查，未获原站纯文本")
    return doc.finish(same or structured)
