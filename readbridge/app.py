import asyncio
import io
import os
import re
import secrets
import zipfile
import zlib
from collections import OrderedDict
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import aiohttp
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel, Field

from .export import byline, export, image_map, image_sources, render_body
from .i18n import language, preferred, presented, tr
from .network import FetchError, Rejected, canonicalize, fetch
from .store import Service, Store

ROOT = Path(__file__).resolve().parent
TEMPLATES = Environment(
    loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape()
)
TEMPLATES.globals.update(render_body=render_body, byline=byline, tr=tr)
PREFIX = "AI ReadBridge 未获取正文"
EN_PREFIX = "AI ReadBridge could not read"
MAX_INPUT = 2_000_000
CSP = "default-src 'none'; img-src 'self' https://pbs.twimg.com; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
SECURE = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "private, no-store",
    "X-Robots-Tag": "noindex, nofollow, noarchive",
}


class Input(BaseModel):
    url: str = Field(min_length=1, max_length=4096)
    refresh: bool = False

    def urls(self):
        original = self.url.strip()
        canonical = canonicalize(original)
        # Drop social tracking tokens even from displayed source URLs.
        if canonical.startswith("https://x.com/"):
            original = re.split(r"[?#]", original)[0]
        return canonical, original


class Import(Input):
    html: str = ""
    text: str = ""
    source: Literal["safari", "browser", "manual"] = "manual"


class Share(BaseModel):
    confirm: Literal[True]
    ttl: int = Field(default=1800, ge=60, le=86400)


def view(name, **context):
    return HTMLResponse(
        TEMPLATES.get_template(name + ".html").render(lang=language.get(), **context), headers=SECURE
    )


async def localize(request, call_next):
    # The signed paired shortcuts check a fixed error prefix. Legacy templates
    # expect Chinese even when iOS supplies an English Accept-Language header.
    if request.url.path == "/api/shortcut":
        lang = "en" if request.query_params.get("lang") == "en" else "zh-CN"
    else:
        lang = preferred(request.headers.get("accept-language", ""))
    token = language.set(lang)
    try:
        response = await call_next(request)
        response.headers["Content-Language"] = lang
        response.headers.add_vary_header("Accept-Language")
        return response
    finally:
        language.reset(token)


def error(request, detail, code):
    if request.url.path == "/api/shortcut":
        if language.get() == "en":
            return PlainTextResponse(
                EN_PREFIX + " this link. " + tr(detail), status_code=code, headers=SECURE
            )
        return PlainTextResponse(
            PREFIX + "。" + detail, status_code=code, headers=SECURE
        )
    return JSONResponse({"detail": tr(detail)}, status_code=code, headers=SECURE)


def public_routes(app, store):
    @app.get("/reader.css")
    async def public_css():
        return Response(
            (ROOT / "static" / "reader.css").read_bytes(),
            media_type="text/css",
            headers=SECURE,
        )

    def serve(d, fmt):
        if not d:
            raise HTTPException(404, "链接无效、过期或已撤销")
        d = presented(d)
        if fmt == "md":
            return PlainTextResponse(
                export(d), media_type="text/markdown", headers=SECURE
            )
        return view("public", doc=d)

    @app.get("/s/{token}")
    async def shared(token: str, fmt: Literal["html", "md"] = "html"):
        return serve(store.shared(token), fmt)

    @app.get("/x/{user}/status/{sid}")
    async def converted(
        user: str, sid: str, key: str = "", fmt: Literal["html", "md"] = "html"
    ):
        d = store.shared(key)
        if (
            not d
            or d.canonical_url.lower() != f"https://x.com/{user}/status/{sid}".lower()
        ):
            raise HTTPException(404)
        return serve(d, fmt)


async def archive(d):
    urls = [x for x in d.images if x.startswith("https://pbs.twimg.com/")]
    if not urls or len(urls) > 30:
        raise HTTPException(422, "支持 1 至 30 张 X 原图")
    out = io.BytesIO()
    md = export(d)
    lock = asyncio.Semaphore(3)
    limit = 24_000_000

    async def include(pair):
        nonlocal limit, md
        i, url = pair
        async with lock:
            data, media = await fetch(url, image=True)
            limit -= len(data)
            if limit < 0:
                raise ValueError
            name = f"images/{i:02}.{media.split('/')[1]}"
            z.writestr(name, data)
            md = md.replace("](" + url + ")", "](" + name + ")")

    try:
        async with asyncio.timeout(45):
            with zipfile.ZipFile(out, "w") as z:
                async with asyncio.TaskGroup() as tg:
                    for pair in enumerate(urls, 1):
                        tg.create_task(include(pair))
                z.writestr("article.md", md)
                z.writestr("article.txt", export(d, False))
    except (ExceptionGroup, TimeoutError, OSError):
        raise HTTPException(
            502, "未能完整下载图片，请使用含原图链接的 Markdown"
        ) from None
    return Response(
        out.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=ReadBridge.zip"},
    )


def create_app(directory=None, public_only=False, lan_host=None):
    directory = Path(directory or os.getenv("RB_DIR", ROOT.parent / ".local"))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    store = Store(directory / "readbridge.sqlite")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    public_routes(app, store)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error(request, exc.detail, exc.status_code)

    if public_only:
        app.middleware("http")(localize)
        return app
    service = Service(store)
    pictures = OrderedDict()
    app.state.service = service
    keyfile = directory / "pairing.txt"
    if not keyfile.exists():
        with keyfile.open("x") as f:
            os.chmod(keyfile, 0o600)
            f.write(secrets.token_urlsafe(24) + "\n")
    key = keyfile.read_text().strip()
    if len(key) < 20:
        raise RuntimeError("配对码过短，请重新生成")
    session = secrets.token_urlsafe(32)
    lan_host = lan_host or os.getenv("RB_LAN_HOST")
    allowed = {"localhost", "127.0.0.1", "::1"}
    if lan_host:
        allowed.add(lan_host)
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @app.middleware("http")
    async def access(request: Request, call_next):
        path = request.url.path
        origin = request.headers.get("origin")
        host = request.headers.get("host", "")
        if request.url.hostname not in allowed:
            return error(request, "无效的服务地址", 403)
        ext = bool(
            origin
            and re.fullmatch(r"(chrome|safari-web)-extension://[A-Za-z0-9-]+", origin)
        )
        cors = {}
        if ext:
            cors = {
                "Access-Control-Allow-Origin": origin,
                "Vary": "Origin",
                "Access-Control-Allow-Headers": "Content-Type,Authorization",
                "Access-Control-Allow-Methods": "GET, POST",
            }
            if request.method == "OPTIONS":
                return Response(status_code=204, headers=cors)
        elif origin and origin != f"{request.url.scheme}://{host}":
            return error(request, "不接受来自其他页面的请求", 403)
        local = request.client and request.client.host in (
            "127.0.0.1",
            "::1",
            "testclient",
        )
        token = request.headers.get("authorization", "")
        bearer = secrets.compare_digest(token.encode(), ("Bearer " + key).encode())
        paired = secrets.compare_digest(
            request.cookies.get("rb", "").encode(), session.encode()
        )
        public = path == "/reader.css" or path.startswith(("/s/", "/x/", "/static/"))
        if (ext or token) and not bearer:
            return error(request, "请在扩展中填写配对码", 401)
        if not (public or local or bearer or paired):
            if request.method == "GET" and not path.startswith("/api/"):
                return view("pair")
            return error(request, "请核对配对码", 401)
        if path == "/api/pair" and not bearer:
            return error(request, "配对码不正确", 401)
        if request.method in ("POST", "PUT", "PATCH"):
            if (
                request.headers.get("content-type", "").split(";")[0].strip().lower()
                != "application/json"
            ):
                return error(request, "需要 JSON 请求", 415)
            size = request.headers.get("content-length", "")
            if (
                not size.isdigit()
                or len(size) > 8
                or int(size) > MAX_INPUT
                or "transfer-encoding" in request.headers
            ):
                return error(request, "请求过大或缺少长度", 413)
        response = await call_next(request)
        response.headers.update(SECURE)
        response.headers.update(cors)
        return response

    app.middleware("http")(localize)

    @app.exception_handler(Rejected)
    async def rejected(request, exc):
        return error(request, str(exc), 422)

    @app.exception_handler(RequestValidationError)
    async def validation(request, exc):
        return error(request, "请检查输入内容", 422)

    @app.exception_handler(OverflowError)
    async def busy(request, exc):
        return error(request, "队列已满，请稍后再试", 429)

    @app.post("/api/pair")
    async def pair():
        res = JSONResponse({"ok": True})
        res.set_cookie("rb", session, httponly=True, samesite="strict", max_age=43200)
        return res

    @app.get("/")
    async def home():
        return view("index", items=store.recent())

    @app.get("/api/health")
    async def health():
        resolvers = service.pipe.health
        if language.get() == "en":
            resolvers = {
                name: {**info, "last": {**info["last"], "reason": tr(info["last"]["reason"])}}
                if info["last"] else info
                for name, info in resolvers.items()
            }
        return {
            "status": "ok",
            "active": len(service.active),
            "resolvers": resolvers,
            "lan": bool(lan_host),
        }

    @app.post("/api/resolve")
    async def resolve(data: Input):
        return presented(await service.resolve(*data.urls(), data.refresh))

    @app.post("/api/tasks", status_code=202)
    async def submit(data: Input):
        return {"id": service.submit(*data.urls(), data.refresh)}

    @app.get("/api/tasks/{key}")
    async def task(key: str):
        job = service.jobs.get(key)
        if not job:
            raise HTTPException(404)
        if not job.done():
            return {"state": "running"}
        if job.cancelled() or job.exception():
            return {"state": "error"}
        return {
            "state": "done",
            "document_id": job.result().id,
            "status": job.result().status,
        }

    @app.post("/api/shortcut")
    async def shortcut(data: Input):
        d = await resolve(data)
        if d.status != "Complete":
            if language.get() == "en":
                return PlainTextResponse(
                    f"{EN_PREFIX} this link ({d.status}). "
                    + " ".join(d.warnings)
                    + " Check the original page or import the text on your Mac."
                )
            advice = (
                "请回到 X App 核对原帖、引用和后续回复。"
                if d.platform == "x"
                else "请核对原文链接和访问权限。"
            )
            return PlainTextResponse(
                f"{PREFIX}（{d.status}）。"
                + "".join(w.rstrip("。") + "。" for w in d.warnings if w)
                + advice
                + "也可在 Mac 上手动导入有权分享的正文。"
            )
        return PlainTextResponse(export(d))

    @app.post("/api/import")
    async def ingest(data: Import):
        url, original = data.urls()
        if bool(data.html.strip()) == bool(data.text.strip()) or (
            data.text and data.source != "manual"
        ):
            raise HTTPException(422, "请提供网页 HTML 或手动粘贴的正文")
        generation = service.generation
        async with service.limit:
            d = await service.pipe.ingest(url, data.source, data.html, data.text)
        d.url = original
        if service.generation == generation:
            store.save(d)
        return presented(d)

    def load(doc_id):
        d = store.get(doc_id)
        if not d:
            raise HTTPException(404, "记录不存在")
        return presented(d)

    @app.get("/read/{doc_id}")
    async def read(doc_id: str):
        doc = load(doc_id)
        return view("read", doc=doc, images=image_map(doc))

    @app.get("/api/documents/{doc_id}/images/{index}")
    async def picture(doc_id: str, index: int):
        urls = image_sources(load(doc_id))
        if not 0 <= index < len(urls):
            raise HTTPException(404)
        src = urls[index]
        generation = service.generation
        async with service.limit:
            if src in pictures:
                data, mime = pictures[src]
                pictures.move_to_end(src)
            else:
                try:
                    async with asyncio.timeout(15):
                        data, mime = await fetch(src, image=True)
                except (
                    aiohttp.ClientError,
                    FetchError,
                    ValueError,
                    OSError,
                    zlib.error,
                ):
                    raise HTTPException(502, "图片暂时无法加载") from None
                if generation == service.generation:
                    pictures[src] = (data, mime)
                    while sum(len(item[0]) for item in pictures.values()) > 24_000_000:
                        pictures.popitem(last=False)
        return Response(data, media_type=mime)

    @app.get("/api/documents/{doc_id}")
    async def document(doc_id: str):
        return load(doc_id)

    @app.get("/api/documents/{doc_id}/{fmt}")
    async def output(
        doc_id: str,
        fmt: Literal["markdown", "text", "html", "zip"],
        download: bool = False,
    ):
        d = load(doc_id)
        if fmt == "html":
            return view("public", doc=d, images=image_map(d))
        if fmt == "zip":
            async with service.limit:
                return await archive(d)
        md = fmt == "markdown"
        ext = "md" if md else "txt"
        name = d.canonical_url.rsplit("/", 1)[-1]
        filename = name if name.isdigit() and name.isascii() else d.id
        return PlainTextResponse(
            export(d, md),
            media_type="text/markdown" if md else "text/plain",
            headers={"Content-Disposition": f'attachment; filename="{filename}.{ext}"'}
            if download
            else {},
        )

    @app.post("/api/documents/{doc_id}/shares")
    async def share(doc_id: str, data: Share):
        d = load(doc_id)
        if d.status != "Complete":
            raise HTTPException(409, "只允许为已核实的正文创建临时链接")
        token = store.create_link(d, data.ttl)
        path = "/s/" + token
        if d.platform == "x" and "/status/" in d.canonical_url:
            path = "/x" + urlsplit(d.canonical_url).path + "?key=" + token
        return {"path": path, "ttl": data.ttl}

    @app.delete("/api/documents/{doc_id}/shares")
    async def revoke(doc_id: str):
        store.revoke(doc_id)
        return {"ok": True}

    @app.delete("/api/cache")
    async def clear():
        service.clear()
        pictures.clear()
        return {"ok": True}

    return app
