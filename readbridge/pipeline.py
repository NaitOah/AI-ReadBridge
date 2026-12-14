"""Resolver stages never execute page scripts or acquire browser state."""

import asyncio
import json
import logging
import os
from dataclasses import dataclass
from time import monotonic
from typing import Protocol
from urllib.parse import urlsplit

import aiohttp

from .dom import manual, parse_dom
from .model import Attempt, ContentDocument, document
from .network import FetchError, Rejected, fetch
from .x import mirror_post, parse_mirror, parse_public

log = logging.getLogger("readbridge")


@dataclass(frozen=True)
class Resolver:
    source: str
    capabilities: tuple[str, ...]
    timeout: float
    interactive: bool = False


PUBLIC = Resolver(
    "x-public", ("tweet", "long_tweet", "article", "thread", "quote", "media"), 11
)
FX = Resolver("fx", ("tweet", "long_tweet", "article", "quote", "media"), 9)
VX = Resolver("vx", ("tweet", "quote", "media", "preview"), 7)
THREAD = Resolver("fx-thread", ("thread",), 6)
WEB = Resolver("web", ("html", "article"), 10)
IMPORTS = {
    key: Resolver(
        key, ("rendered-html",) if key != "manual" else ("html", "text"), 6, True
    )
    for key in ("browser", "safari", "manual")
}


class PlatformAdapter(Protocol):
    def accepts(self, url: str) -> bool: ...
    def stages(self, url: str) -> list[Resolver]: ...
    async def resolve(
        self, stage: Resolver, url: str, state: dict
    ) -> ContentDocument: ...


async def download(url):
    for attempt in range(2):
        try:
            return await fetch(url)
        except (aiohttp.ClientConnectionError, FetchError) as e:
            if (
                attempt
                or isinstance(e, FetchError)
                and str(e) not in ("HTTP 502", "HTTP 503", "HTTP 504")
            ):
                raise
            await asyncio.sleep(0.25)


class WebAdapter:
    def accepts(self, url):
        return True

    def stages(self, url):
        return [WEB]

    async def resolve(self, stage, url, state):
        raw = state.get("page") or await download(url)
        return await asyncio.to_thread(parse_dom, raw, url, "web")


class XAdapter(WebAdapter):
    def accepts(self, url):
        return urlsplit(url).hostname == "x.com"

    def stages(self, url):
        return (
            [PUBLIC]
            + (
                [FX, VX]
                if os.getenv("RB_MIRRORS", "1") == "1" and "/status/" in url
                else []
            )
            + [WEB]
        )

    async def resolve(self, stage, url, state):
        if stage == PUBLIC:
            state["page"] = await download(url)
            return await asyncio.to_thread(parse_public, state["page"], url)
        if stage in (FX, VX):
            host = "api.fxtwitter.com" if stage == FX else "api.vxtwitter.com"
            raw = await download(f"https://{host}" + urlsplit(url).path)
            return await asyncio.to_thread(parse_mirror, raw, url, stage.source)
        if stage == THREAD:
            root = state["main"].model_copy(deep=True)
            post_id = url.rsplit("/", 1)[-1]
            packet = json.loads(
                await download("https://api.fxtwitter.com/2/thread/" + post_id)
            )
            entries = packet.get("thread") or []
            if not entries or str(entries[0]["id"]) != post_id:
                raise FetchError("未获取匹配的线程")
            existing = {c.url.split("/")[-1] for c in root.thread} | {post_id}
            for t in entries[:100]:
                sid = str(t["id"])
                if (
                    sid.isdigit()
                    and sid not in existing
                    and t.get("author", {}).get("screen_name", "").lower()
                    == root.handle.lower()
                ):
                    child = mirror_post(t, f"https://x.com/{root.handle}/status/{sid}")
                    root.thread.append(child)
                    existing.add(sid)
            root.evidence.append("Fx 同作者线程交叉核对")
            if any(t.status != "Complete" for t in root.thread):
                root.status = "Partial"
                root.warn("线程未完整展开")
            return root
        return await super().resolve(stage, url, state)


def elapsed(start):
    return max(0, round((monotonic() - start) * 1000))


class Pipeline:
    def __init__(self, adapters=None):
        self.adapters = adapters or [XAdapter(), WebAdapter()]
        self.health = {
            s.source: {
                "capabilities": s.capabilities,
                "timeout": s.timeout,
                "interactive": s.interactive,
                "runs": 0,
                "last": None,
            }
            for s in [PUBLIC, FX, VX, THREAD, WEB, *IMPORTS.values()]
        }

    async def attempt(self, stage, url, run, remaining):
        t = monotonic()
        try:
            async with asyncio.timeout(min(stage.timeout, remaining)):
                d = await run()
            reason = " · ".join(d.warnings or d.evidence) or d.status
        except Exception as e:  # noqa: BLE001 - isolate third-party parser failures without logging content
            d = document(url, stage.source)
            if isinstance(e, TimeoutError):
                reason = "请求超时"
            elif isinstance(e, (Rejected, FetchError)):
                reason = str(e)
            elif isinstance(e, aiohttp.ClientError):
                reason = "网络连接失败"
            else:
                reason = "解析格式不符"
            d.warn(reason)
        entry = Attempt(
            source=stage.source, status=d.status, reason=reason, elapsed_ms=elapsed(t)
        )
        health = self.health.setdefault(
            stage.source,
            {
                "capabilities": stage.capabilities,
                "timeout": stage.timeout,
                "interactive": stage.interactive,
                "runs": 0,
                "last": None,
            },
        )
        health.update(runs=health["runs"] + 1, last=entry.model_dump())
        log.info("%s %s %dms", stage.source, d.status, entry.elapsed_ms)
        return d, entry

    async def run(self, url, original=None):
        adapter = next(a for a in self.adapters if a.accepts(url))
        start = monotonic()
        state = {}
        attempts = []
        best = None
        stages = adapter.stages(url)
        for stage in stages:
            remaining = 30 - (monotonic() - start)
            if remaining <= 0:
                break
            d, entry = await self.attempt(
                stage,
                url,
                lambda stage=stage: adapter.resolve(stage, url, state),
                remaining,
            )
            attempts.append(entry)
            if "受保护的帖子" in d.warnings or "原站标记帖子不可访问" in d.warnings:
                best = d
                break
            if (
                d.status == "Complete"
                and "原站出现作者自回复" in d.evidence
                and FX in stages
            ):
                state["main"] = d
                extra, record = await self.attempt(
                    THREAD, url, lambda: adapter.resolve(THREAD, url, state), 6
                )
                attempts.append(record)
                if extra.thread:
                    d = extra
                else:
                    d.status = "Partial"
                    d.warn("未能核实同作者后续回复")
            if (
                best
                and best.thread
                and not d.thread
                and d.kind == best.kind == "article"
                and d.handle.lower() == best.handle.lower()
                and len(d.text) > len(best.text)
            ):
                d.thread = best.thread
                d.evidence.append("合并原站同作者回复")
                if any(item.status != "Complete" for item in d.thread):
                    d.status = "Partial"
                    d.warn("线程内容未完整展开")
            if best and (
                best.thread
                and len(best.thread) > len(d.thread)
                or best.kind == "article"
                and d.kind != "article"
                or best.kind == "long_tweet"
                and d.kind == "tweet"
                or best.quotes
                and not d.quotes
            ):
                continue
            if d.status == "Complete":
                best = d
                break
            if best is None or (
                d.status != "Failed"
                and (len(d.text) > len(best.text) or best.status == "Failed")
            ):
                best = d
        best = best or document(url, "web")
        if best.status != "Complete":
            if any("404" in a.reason or "410" in a.reason for a in attempts):
                best.warn("部分来源返回未找到，帖子可能已删除或不可访问")
            best.warn("请在有权访问的浏览器中展开全文，使用扩展或手动导入")
        best.url = original or url
        best.attempts = attempts
        best.elapsed_ms = elapsed(start)
        return best

    async def ingest(self, url, source, html, text):
        step = IMPORTS[source]

        async def run():
            if html:
                return await asyncio.to_thread(parse_dom, html, url, source)
            return manual(url, text)

        d, entry = await self.attempt(step, url, run, step.timeout)
        d.attempts = [entry]
        d.elapsed_ms = entry.elapsed_ms
        return d
