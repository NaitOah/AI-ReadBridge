"""Localize presentation at request time. Stored documents and parser decisions stay unchanged."""
import re
from contextvars import ContextVar

language = ContextVar("readbridge_language", default="zh-CN")


def preferred(header: str) -> str:
    """Keep headerless API clients compatible. Use English for other locales."""
    choices = []
    for value in header.lower().split(","):
        tag, _, weight = value.strip().partition(";")
        if not tag or tag == "*":
            continue
        try:
            q = float(weight.strip().removeprefix("q=")) if weight else 1
        except ValueError:
            continue
        if 0 < q <= 1:
            choices.append((q, "zh-CN" if tag.strip().split("-")[0] == "zh" else "en"))
    return max(choices, default=(0, "zh-CN"), key=lambda pair: pair[0])[1]


EN = {
    "本地服务在线": "Local server online",
    "导入可见内容": "Import visible content",
    "关闭": "Close",
    "原始链接": "Source URL",
    "导入格式": "Format",
    "纯文本": "Plain text",
    "网页 HTML": "HTML",
    "正文": "Content",
    "只粘贴你有权阅读的正文或网页片段": "Paste text or HTML you have permission to read",
    "导入内容仅保存在本机，不会发给镜像服务。": "Imports stay on this computer and are never sent to mirrors.",
    "导入并阅读": "Import and read",
    "完整": "Complete",
    "部分": "Partial",
    "待核实": "Unverified",
    "失败": "Failed",
    "原文链接": "Source URL",
    "粘贴 X 或其他网页链接": "Paste a post or page URL",
    "解析": "Read",
    "手动导入": "Import",
    "最近解析": "Recent",
    "清空记录": "Clear history",
    "长帖": "Long post",
    "帖子": "Post",
    "网页": "Web page",
    "暂无解析记录": "No recent documents",
    "引用": "Quoted posts",
    "作者线程": "Author thread",
    "解析结果": "Reader",
    "X 原站": "X",
    "浏览器": "Browser",
    "原文": "Source",
    "暂未获取正文": "Could not read this page",
    "导入正文": "Imported text",
    "复制 Markdown": "Copy Markdown",
    "复制纯文本": "Copy text",
    "导出": "Export",
    "分享": "Share",
    "重新解析": "Retry",
    "解析详情": "Extraction details",
    "查看 JSON": "View JSON",
    "导出文件": "Export file",
    "Markdown 文件 · .md": "Markdown · .md",
    "纯文本文件 · .txt": "Plain text · .txt",
    "含 X 图片的压缩包 · .zip": "Include X images · .zip",
    "分享纯文本": "Share text",
    "分享 Markdown 文件": "Share Markdown",
    "临时链接可被能访问这台 Mac 的任何持有者打开。默认仅本机可达，云端 AI 无法直连。": "Anyone with this link and network access to this Mac can read it. By default, only this Mac can open the link.",
    "创建 30 分钟临时链接": "Create a 30-minute link",
    "临时链接": "Temporary link",
    "撤销此文的所有临时链接": "Revoke all links for this document",
    "连接到 Mac": "Connect to your Mac",
    "本地配对码": "Local pairing code",
    "配对": "Pair",
    "原图": "Original image",
    "查看原图": "View original image",
    "链接无效、过期或已撤销": "The link is invalid, expired or revoked.",
    "支持 1 至 30 张 X 原图": "An archive can contain 1 to 30 X images.",
    "未能完整下载图片，请使用含原图链接的 Markdown": "Some images could not be downloaded. Export Markdown with image links instead.",
    "无效的服务地址": "Invalid server address.",
    "不接受来自其他页面的请求": "Requests from other pages are blocked.",
    "请在扩展中填写配对码": "Enter the pairing code in the extension.",
    "请核对配对码": "Check your pairing code.",
    "配对码不正确": "Incorrect pairing code.",
    "需要 JSON 请求": "Expected a JSON request.",
    "请求过大或缺少长度": "Request too large or missing a content length.",
    "请检查输入内容": "Check your input.",
    "队列已满，请稍后再试": "The queue is full. Try again shortly.",
    "请提供网页 HTML 或手动粘贴的正文": "Provide HTML or paste the text manually.",
    "记录不存在": "Document not found.",
    "图片暂时无法加载": "The image is currently unavailable.",
    "只允许为已核实的正文创建临时链接": "Only verified documents can have temporary links.",
    "链接格式无效": "Invalid link.",
    "仅接受无凭据、标准端口的 HTTP(S) 链接": "Use an HTTP or HTTPS URL on a standard port without credentials.",
    "请移除链接中的私人凭据": "Remove private credentials from the link.",
    "需要公网域名": "A public domain is required.",
    "不允许本地或保留地址": "Local and reserved addresses are blocked.",
    "请输入有效的公网 HTTP(S) 链接": "Enter a valid public HTTP or HTTPS link.",
    "请分享具体的 X 帖子或文章链接": "Share a link to an individual X post or article.",
    "本机 DNS 返回了保留地址": "Local DNS returned a reserved address.",
    "无法确认公网 DNS": "Could not verify the public DNS record.",
    "DNS 响应过大": "The DNS response is too large.",
    "域名未解析到公网地址": "The domain did not resolve to a public address.",
    "下载超过大小限制": "The download exceeds the size limit.",
    "不支持的压缩格式": "Unsupported compression format.",
    "解压后正文过大": "The decompressed content is too large.",
    "压缩响应不完整": "Incomplete compressed response.",
    "只可附带 X 原图": "Only original X images can be attached.",
    "拒绝降级跳转": "Blocked a redirect from HTTPS to HTTP.",
    "不支持的资源类型": "Unsupported content type.",
    "图片类型不匹配": "The image does not match its declared format.",
    "重定向次数过多": "Too many redirects.",
    "行内标记范围不完整": "Incomplete inline formatting.",
    "缺少行内链接": "Missing inline link.",
    "未验证的嵌入标记已转为纯文本": "Unverified embedded markup was converted to text.",
    "内嵌帖子仅保留链接": "Embedded posts are included as links.",
    "文章含未识别的嵌入内容": "Unrecognized embedded content.",
    "文章嵌入块缺失": "Missing embedded block.",
    "只有文章预览，未获取正文块": "Only the article preview was available.",
    "存在未识别的文章块": "Unrecognized article blocks.",
    "逐块拼接与原站纯文本完全相同": "Joined blocks match the source text exactly.",
    "结构块与原站纯文本不一致": "Article blocks differ from the source text.",
    "标题或作者未确认": "Title or author unverified.",
    "正文未超出预览": "Only the preview was available.",
    "检测到文章末尾截断": "The end of the article appears to be missing.",
    "结构化内容超出预览且块键与引用可检查，未获原站纯文本": "The article extends beyond the preview. Block identifiers and references were checked without source plain text.",
    "图片链接缺失或不可用": "Missing or unavailable image URL.",
    "缺少原视频地址": "Missing source video URL.",
    "没有可读取的正文": "No readable text was found.",
    "未能核对正文是否完整": "Completeness could not be verified.",
    "未获取匹配的线程": "No matching thread was found.",
    "Fx 同作者线程交叉核对": "Thread checked against FxTwitter.",
    "线程未完整展开": "Some replies were unavailable.",
    "请求超时": "Request timed out.",
    "网络连接失败": "Network connection failed.",
    "解析格式不符": "Unexpected response format.",
    "未能核实同作者后续回复": "Further replies from the author could not be verified.",
    "合并原站同作者回复": "Added replies from the original author.",
    "线程内容未完整展开": "The thread could not be fully expanded.",
    "部分来源返回未找到，帖子可能已删除或不可访问": "Some sources returned 404. The post may have been deleted or restricted.",
    "请在有权访问的浏览器中展开全文，使用扩展或手动导入": "If you have access, expand the page in your browser and use the extension or import it manually.",
    "缺少作者账号或时间": "Missing author handle or timestamp.",
    "引用内容不完整": "Quoted content is incomplete.",
    "仅返回短链或文章入口": "Only a short link or article link was returned.",
    "正文可能被截断": "The text may be truncated.",
    "未获取长帖展开内容": "The expanded post was unavailable.",
    "媒体未加载": "Media did not load.",
    "引用帖未展开": "Quoted post unavailable.",
    "原站返回了截断标记": "The source marked the post as truncated.",
    "原站 NoteTweet 正文": "Original NoteTweet text",
    "原站 full_text 字段": "Original full_text field",
    "原站标记帖子不可访问": "The source marked the post as unavailable.",
    "受保护的帖子": "Protected post.",
    "原站没有匹配目标 ID 的公开正文": "No public text matched the requested post ID.",
    "原站出现作者自回复": "The source includes replies from the author.",
    "部分线程内容可能缺失": "Some replies may be missing.",
    "镜像未返回目标帖子": "The mirror did not return this post.",
    "镜像只返回部分正文": "The mirror returned partial content.",
    "缺少引用帖": "Missing quoted post.",
    "镜像返回匹配的帖子 ID 和结构化正文字段": "The mirror returned a matching post ID and structured content.",
    "镜像未找到此帖": "Post not found on the mirror.",
    "镜像无正文": "No text available on the mirror.",
    "页面节点过多": "The page has too many elements.",
    "存在不可用的图片": "Some images are unavailable.",
    "引用未完整展开": "Quoted content is not fully expanded.",
    "页面仍有展开按钮或加载提示": "The page is still loading or has collapsed sections.",
    "文章可能只有标题或预览": "Only a title or preview may be available.",
    "已检测正文后的发布信息或互动区": "Found publication details or interaction controls after the text.",
    "没有识别出 X 正文区域": "No X post body was detected.",
    "正文结尾可能被截断": "The end may be missing.",
    "导入页面的帖子 ID 与链接不符": "The imported post ID does not match the URL.",
    "无法识别 X 正文，可能需要在 Safari 中打开并展开原文": "Could not find the post text. Open the original in Safari and expand it.",
    "页面为空、登录墙或加载占位": "The page is empty, requires sign-in or is still loading.",
    "无可提取正文": "No text could be extracted.",
    "页面可能未完全加载或仅有简介": "The page may still be loading or contain only a summary.",
    "疑似截断": "Possible truncation.",
}


def tr(message):
    if language.get() != "en":
        return message
    if message in EN:
        return EN[message]
    if " · " in message:
        return " · ".join(tr(part) for part in message.split(" · "))
    if m := re.fullmatch(r"(\d+) 个结构块", message):
        return f"{m[1]} blocks"
    if m := re.fullmatch(r"(\d+) 字符", message):
        return f"{m[1]} characters"
    if m := re.fullmatch(r"另有 (\d+) 条同作者内容", message):
        return f"{m[1]} more posts by the same author"
    if message == "原站 SelfThread":
        return "Original thread"
    return message


def presented(doc):
    """Copy only the display fields and nested documents. Never translate user content."""
    if language.get() != "en":
        return doc
    # Match the reader's own media labels only on the generated X links.
    # User imports, photo alt text and the post text must stay untouched.
    markdown = doc.markdown
    if doc.platform == "x" and doc.source in {"x-public", "fx", "vx", "fx-thread"}:
        if doc.kind == "article" and doc.images:
            old = f"![封面]({doc.images[0]})"
            if markdown.startswith(old):
                markdown = "![Cover]" + markdown[len("![封面]"):]
        for m in doc.media:
            if m.poster:
                markdown = markdown.replace(f"![视频封面]({m.poster})", f"![Video thumbnail]({m.poster})")
            if m.url:
                markdown = markdown.replace(f"[原始视频]({m.url})", f"[Video]({m.url})")
    return doc.model_copy(update={
        "markdown": markdown,
        "warnings": [tr(s) for s in doc.warnings],
        "evidence": [tr(s) for s in doc.evidence],
        "attempts": [a.model_copy(update={"reason": tr(a.reason)}) for a in doc.attempts],
        "quotes": [presented(q) for q in doc.quotes],
        "thread": [presented(t) for t in doc.thread],
    })
