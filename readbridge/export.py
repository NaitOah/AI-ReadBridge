from bs4 import BeautifulSoup
from markdown_it import MarkdownIt

from .i18n import language, tr
from .model import esc, safe_link


def byline(d):
    return " · ".join(
        filter(None, [d.author, "@" + d.handle if d.handle else "", d.published_at])
    )


def export(d, md=True):
    parts = []
    if d.title:
        parts.append("# " + esc(d.title) if md else d.title)
    if byline(d):
        parts.append(esc(byline(d)) if md else byline(d))
    parts.append(tr("原文") + " " + (safe_link(d.url) or d.canonical_url))
    if d.status != "Complete":
        prefix = f"[{d.status}] " if language.get() == "en" else f"【{d.status}】"
        parts.append(prefix + " · ".join(d.warnings))
    parts.append(d.markdown if md else d.text)
    if not md:
        parts.extend(d.images)
        for m in d.media:
            parts.extend([m.poster, m.url])
    for title, children in [("引用", d.quotes), ("作者线程", d.thread)]:
        if children:
            parts.append(("## " if md else "") + tr(title))
            parts.extend(export(c, md).strip() for c in children)
    return "\n\n".join(p for p in parts if p) + "\n"


def image_sources(doc):
    urls = list(doc.images) + [m.poster for m in doc.media if m.poster]
    for nested in doc.quotes + doc.thread:
        urls.extend(image_sources(nested))
    return list(
        dict.fromkeys(u for u in urls if u.startswith("https://pbs.twimg.com/"))
    )


def image_map(doc):
    return {
        src: f"/api/documents/{doc.id}/images/{i}"
        for i, src in enumerate(image_sources(doc))
    }


def render_body(md, images=None):
    tree = BeautifulSoup(
        MarkdownIt("commonmark", {"html": False, "breaks": True})
        .enable("strikethrough")
        .render(md),
        "html.parser",
    )
    for node in tree.select("img,a"):
        if node.name == "a":
            link = safe_link(node.get("href"))
            if not link:
                node.unwrap()
            else:
                node.attrs = {
                    "href": link,
                    "rel": "noreferrer noopener nofollow",
                    "target": "_blank",
                }
        else:
            src = safe_link(node.get("src"))
            if src.startswith("https://pbs.twimg.com/"):
                href = (images or {}).get(src, src)
                node.attrs = {
                    "src": href,
                    "loading": "lazy",
                    "alt": node.get("alt", "") or tr("原图"),
                    "referrerpolicy": "no-referrer",
                }
                node.wrap(
                    tree.new_tag(
                        "a", href=src, rel="noreferrer noopener", target="_blank"
                    )
                )
            elif src:
                anchor = tree.new_tag(
                    "a", href=src, rel="noreferrer noopener", target="_blank"
                )
                anchor.string = tr("查看原图")
                node.replace_with(anchor)
            else:
                node.decompose()
    return str(tree)
