"""Content extraction from HTML. Only inert text, links and selected media survive."""

import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, Comment
from markdownify import markdownify
from readability import Document

from .model import document, esc, safe_link, truncated
from .network import X_HOSTS

WALL = re.compile(
    r"^(?:log ?in|sign (?:in|up)|just a moment|access denied|verify you are human|please enable javascript|loading|something went wrong|this (?:post|tweet) (?:is unavailable|was deleted)|登录|请先登录|请启用javascript|加载中|页面不存在|文章已删除|订阅后阅读)(?:\b|[.…，。])",
    re.IGNORECASE,
)
BODY = '[data-testid="twitterArticleRichTextView"],[data-testid="longformRichTextComponent"],.x-article-body'
MORE = '[data-testid="tweet-text-show-more-link"],[aria-busy=true],[role=progressbar],.paywall,[data-truncated=true]'
KEEP = {
    "p",
    "div",
    "br",
    "hr",
    "b",
    "i",
    "strong",
    "em",
    "s",
    "del",
    "code",
    "pre",
    "a",
    "img",
    "blockquote",
    "ol",
    "ul",
    "li",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "table",
    "tr",
    "td",
    "th",
    "thead",
    "tbody",
    "sup",
    "sub",
}


def text(node):
    return node.get_text(" ", strip=True) if node else ""


def scrub(tree):
    for c in tree.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    nodes = tree.find_all(True, limit=40001)
    if len(nodes) > 40000:
        raise ValueError("页面节点过多")
    for node in list(
        tree.select(
            "script,style,template,noscript,svg,math,iframe,object,embed,form,button,input,textarea,select,nav,aside,[hidden],[aria-hidden=true]"
        )
    ):
        node.decompose()
    for node in tree.find_all(style=True):
        if node.name and re.search(
            r"display\s*:\s*none|visibility\s*:\s*hidden", node["style"], re.IGNORECASE
        ):
            node.decompose()


def convert(container, d):
    extras = []
    for node in list(container.find_all(True)):
        if not node.name:
            continue
        if node.name == "video":
            video = node.get("src") or (node.find("source") or {}).get("src")
            extras.append(
                d.video(urljoin(d.url, video) if video else "", node.get("poster"))
            )
            node.decompose()
        elif node.name not in KEEP:
            node.unwrap()
        elif node.name in ("img", "a"):
            key = "src" if node.name == "img" else "href"
            link = safe_link(urljoin(d.url, node[key])) if node.get(key) else ""
            alt = node.get("alt", "")
            node.attrs = {key: link}
            if node.name == "img":
                if "emoji" in link and alt:
                    node.replace_with(alt)
                elif not link:
                    d.warn("存在不可用的图片")
                    node.decompose()
                else:
                    node["alt"] = alt
                    if link not in d.images:
                        d.images.append(link)
            elif not link:
                node.unwrap()
        else:
            node.attrs = {}
    container.attrs = {}
    d.text = container.get_text("\n", strip=True)
    md = markdownify(
        str(container), heading_style="ATX", bullets="-", escape_misc=True
    ).strip()
    d.markdown = "\n\n".join([md, *extras]).strip()


def x_dom(node, url, source, depth=0):
    d = document(url, source)
    for quote in node.select('[data-testid="quoteTweet"]'):
        if quote.parent and depth < 2:
            el = quote.select_one("article") or quote
            a = el.select_one('a[href*="/status/"]')
            if a:
                link = safe_link(urljoin(url, a["href"]))
                if link:
                    d.quotes.append(x_dom(el, link, source, depth + 1))
            if not d.quotes or d.quotes[-1].status != "Complete":
                d.warn("引用未完整展开")
            quote.decompose()
    byline = text(node.select_one('[data-testid="User-Name"]'))
    m = re.search(r"@([a-zA-Z0-9_]{1,15})\b", byline)
    if m:
        d.author = byline[: m.start()].strip()
        d.handle = m[1]
    stamp = node.select_one("time")
    a = node.select_one('a[href*="/status/"]')
    if stamp:
        d.published_at = stamp.get("datetime") or text(stamp)
    elif a and "·" in text(a):
        d.published_at = text(a)
    if node.select_one(MORE):
        d.warn("页面仍有展开按钮或加载提示")
    body = node.select_one(BODY)
    if body:
        d.kind = "article"
        d.title = text(node.select_one('[data-testid="twitter-article-title"],h1'))
        tail = body.get("data-rb-end") == "true" and source in ("safari", "browser")
        count = len(body.select("p,li,blockquote,[data-block=true]"))
        convert(body, d)
        if not d.title or len(d.text) < 200 or count < 3:
            d.warn("文章可能只有标题或预览")
        confirmed = bool(tail and d.handle and d.published_at and count >= 3)
        if confirmed:
            d.evidence.append("已检测正文后的发布信息或互动区")
    else:
        body = node.select_one('[data-testid="tweetText"]')
        if not body:
            d.warn("没有识别出 X 正文区域")
            return d
        for media in node.select("img[src],video"):
            if body not in media.parents and "profile_images" not in media.get(
                "src", ""
            ):
                body.append(media.extract())
        convert(body, d)
        if len(d.text) > 280:
            d.kind = "long_tweet"
        confirmed = bool(
            d.handle and d.published_at and source in ("safari", "browser")
        )
    if truncated(d.text):
        d.warn("正文结尾可能被截断")
    return d.finish(confirmed)


def parse_dom(raw, url, source="web"):
    soup = BeautifulSoup(raw, "lxml")
    d = document(url, source)
    scrub(soup)
    if d.platform == "x":
        nodes = [a for a in soup.select("article") if a.find_parent("article") is None]
        if not nodes and soup.select_one(BODY + ", [data-testid=tweetText]"):
            nodes = [soup]
        if nodes:
            target = url.rsplit("/", 1)[-1]

            def own_id(node):
                for link in node.select('a[href*="/status/"]'):
                    if link.find_parent(
                        attrs={"data-testid": "quoteTweet"}
                    ) or link.find_parent(attrs={"data-testid": "tweetText"}):
                        continue
                    location = urlsplit(urljoin(url, link["href"]))
                    match = re.fullmatch(
                        r"/(?:[a-zA-Z0-9_]+|i/web)/status/(\d+)/?", location.path
                    )
                    if match and location.hostname in X_HOSTS:
                        return match[1]

            identified = [(own_id(n), n) for n in nodes]
            root = next((n for sid, n in identified if sid == target), None)
            if root is None:
                if any(sid for sid, n in identified) or len(nodes) > 1:
                    d.warn("导入页面的帖子 ID 与链接不符")
                    return d
                root = nodes[0]
            d = x_dom(root, url, source)
            for n in nodes[:60]:
                if n is root:
                    continue
                a = n.select_one('a[href*="/status/"]')
                if not a:
                    continue
                link = safe_link(urljoin(url, a["href"]))
                if not link:
                    continue
                other = x_dom(n, link, source)
                if (
                    other.handle
                    and other.handle.lower() == d.handle.lower()
                    and other.text
                ):
                    d.thread.append(other)
            return d
        d.warn("无法识别 X 正文，可能需要在 Safari 中打开并展开原文")
        return d
    title = text(soup.select_one("h1,title"))
    visible = text(soup)
    if (
        not visible
        or WALL.search(title)
        or WALL.search(visible[:120])
        or soup.select_one("meta[http-equiv=refresh]")
    ):
        d.warn("页面为空、登录墙或加载占位")
        return d
    d.title = text(soup.select_one("h1")) or title
    d.author = text(soup.select_one("[rel=author]")) or (
        soup.select_one("meta[name=author]") or {}
    ).get("content", "")
    stamp = soup.select_one("time")
    if stamp:
        d.published_at = stamp.get("datetime", text(stamp))
    pending = bool(soup.select_one(MORE))
    container = soup.select_one("article,main")
    semantic = container is not None
    if not container:
        container = BeautifulSoup(
            Document(str(soup)).summary(html_partial=True), "lxml"
        ).body
    if not container:
        d.warn("无可提取正文")
        return d
    for node in container.select("h1,footer"):
        if node.name == "footer" or text(node) == d.title:
            node.decompose()
    count = len(container.select("p,li"))
    convert(container, d)
    if pending or truncated(d.text) or len(d.text) < 120:
        d.warn("页面可能未完全加载或仅有简介")
    return d.finish(semantic and count >= 3 and len(d.text) >= 350)


def manual(url, raw):
    d = document(url, "manual")
    d.text = raw.strip()
    d.markdown = esc(d.text).replace("\n", "  \n")
    if truncated(d.text):
        d.warn("疑似截断")
    return d.finish(False)
