import re
import uuid
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

from .network import check_url

Status = Literal["Complete", "Partial", "Unknown", "Failed"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def safe_link(url):
    try:
        return check_url(url).replace("(", "%28").replace(")", "%29")
    except ValueError:
        return ""


def esc(s):
    return re.sub(r"([\\\[\]\x60*_<>~])", r"\\\1", s or "")


def truncated(s):
    return bool(
        re.search(
            r"(…|\.\.\.|show more|read more|continue reading|展开全文|显示更多|阅读全文)\s*$",
            s,
            re.IGNORECASE,
        )
    )


class Attempt(BaseModel):
    source: str
    status: Status
    reason: str
    elapsed_ms: int


class Media(BaseModel):
    url: str
    poster: str = ""
    kind: str = "video"


class ContentDocument(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    platform: str
    url: str
    canonical_url: str
    kind: str = "tweet"
    title: str = ""
    author: str = ""
    handle: str = ""
    published_at: str = ""
    text: str = ""
    markdown: str = ""
    images: list[str] = []
    media: list[Media] = []
    quotes: list["ContentDocument"] = []
    thread: list["ContentDocument"] = []
    source: str = ""
    resolved_at: str = Field(default_factory=now)
    status: Status = "Failed"
    warnings: list[str] = []
    evidence: list[str] = []
    elapsed_ms: int = 0
    attempts: list[Attempt] = []
    cached: bool = False

    def warn(self, message):
        if message not in self.warnings:
            self.warnings.append(message)

    def image(self, src, alt=""):
        url = safe_link(src)
        if not url:
            self.warn("图片链接缺失或不可用")
            return ""
        if url not in self.images:
            self.images.append(url)
        return f"![{esc(alt)}]({url})"

    def video(self, src, poster):
        url = safe_link(src)
        cover = safe_link(poster)
        if not url:
            self.warn("缺少原视频地址")
        self.media.append(Media(url=url, poster=cover))
        return "\n\n".join(
            x
            for x in [
                f"![视频封面]({cover})" if cover else "",
                f"[原始视频]({url})" if url else "",
            ]
            if x
        )

    def finish(self, verified, *, partial=False):
        if not self.text.strip() and not (self.images or self.media or self.quotes):
            self.status = "Failed"
            self.warn("没有可读取的正文")
        elif partial or self.warnings:
            self.status = "Partial"
        elif verified:
            self.status = "Complete"
        else:
            self.status = "Unknown"
            self.warn("未能核对正文是否完整")
        return self


def document(url, source):
    is_x = url.startswith("https://x.com/")
    return ContentDocument(
        url=url,
        canonical_url=url,
        platform="x" if is_x else "web",
        source=source,
        kind="tweet" if is_x else "web",
    )
