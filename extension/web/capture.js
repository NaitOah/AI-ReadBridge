// Self-contained expression shared with Safari's Run JavaScript on Web Page.
// No network, clicks, scrolling, storage, inline app state, or raw HTML snapshots.
(() => {
  const fail = error => ({ error })
  const all = (root, selector) => Array.from(root.querySelectorAll(selector))
  const escape = text => String(text).replace(/[&<>"]/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'
  })[c])
  const xHost = hostname => /^(?:(?:mobile|www|m)\.)?(?:x|twitter)\.com$/i.test(hostname)
  const onX = xHost(location.hostname)

  // Keep only a small set of public CDN transformation parameters.
  function urlOf(value) {
    if (!value || value.length > 4096) return ''
    try {
      const u = new URL(value, location.href)
      if (!/^https?:$/.test(u.protocol) || u.username || u.password) return ''
      const result = new URL(u.origin + u.pathname)
      if (u.hostname === 'pbs.twimg.com') {
        for (const key of ['format', 'name']) {
          const v = u.searchParams.get(key)
          if (v && /^[a-z0-9_]{1,20}$/i.test(v)) result.searchParams.set(key, v)
        }
      }
      return result.href
    } catch { return '' }
  }

  const url = urlOf(location.href)
  if (!url) return fail('只能读取普通 HTTP 或 HTTPS 网页。')
  const blocked = 'script,style,noscript,template,svg,canvas,iframe,object,embed,nav,aside,form,' +
    'input,textarea,select,button,[role="button"],[role="menu"],[role="dialog"],' +
    '[contenteditable]:not([contenteditable="false"]),[aria-hidden="true"],[inert],[hidden],[popover],footer'
  function visible(node) {
    if (!node || node.closest(blocked)) return false
    for (let e = node; e; e = e.parentElement) {
      const s = getComputedStyle(e)
      if (s.display === 'none' || s.visibility !== 'visible' || s.opacity === '0' ||
          s.contentVisibility === 'hidden' || s.filter.includes('blur(') ||
          (e.tagName === 'DETAILS' && !e.open && !node.closest('summary'))) return false
    }
    return true
  }
  const shown = (root, selector) => all(root, selector).filter(visible)
  const first = (root, selector) => all(root, selector).find(visible)
  const allowed = /^(?:a|h[1-6]|p|br|hr|li|ol|ul|blockquote|strong|em|i|b|s|del|pre|code|sup|sub|figure|figcaption|time|table|thead|tbody|tr|th|td)$/
  let nodeCount = 0
  let clipped = false
  const expand = '[data-testid="tweet-text-show-more-link"], [data-testid="showMore"], [role="progressbar"], [aria-busy="true"]'

  // Convert visible elements to an allowlisted fragment. Never insert it back into the page.
  function fragment(node, depth = 0) {
    if (++nodeCount > 40000 || depth > 90) throw new Error()
    if (node.nodeType === Node.TEXT_NODE) return escape(node.nodeValue)
    if (node.nodeType !== Node.ELEMENT_NODE || !visible(node) || node.matches(expand)) return ''
    const s = getComputedStyle(node)
    if ((s.webkitLineClamp !== 'none' && Number(s.webkitLineClamp) > 0 ||
         ['hidden', 'clip'].includes(s.overflowY)) && node.scrollHeight > node.clientHeight + 3) {
      clipped = true
      return '' // Do not copy text behind a collapsed region.
    }
    let tag = node.localName
    if (tag === 'img') {
      const alt = node.getAttribute('alt') || ''
      const src = urlOf(node.currentSrc || node.getAttribute('src'))
      if (/\/(?:emoji|emojis)\//i.test(src) || /\p{Extended_Pictographic}/u.test(alt) && node.width <= 32) return escape(alt)
      if (!src || /\/profile_images\//i.test(src)) return ''
      return '<img src="' + escape(src) + '" alt="' + escape(alt) + '">'
    }
    if (tag === 'video') {
      const src = urlOf(node.currentSrc) || urlOf(node.getAttribute('src')) ||
        urlOf(node.querySelector('source')?.getAttribute('src'))
      const poster = urlOf(node.getAttribute('poster'))
      if (!src && !poster) return ''
      return '<video' + (src ? ' src="' + escape(src) + '"' : '') +
        (poster ? ' poster="' + escape(poster) + '"' : '') + '></video>'
    }
    if (node.matches('.public-DraftStyleDefault-block') && !node.closest('li,blockquote,h1,h2,h3,h4,h5,h6,p')) tag = 'p'
    if (tag === 'br' || tag === 'hr') return '<' + tag + '>'
    const content = Array.from(node.childNodes, n => fragment(n, depth + 1)).join('')
    if ((tag === 'b' && node.querySelector(':scope > strong')) ||
        (tag === 'i' && node.querySelector(':scope > em'))) return content
    if (!content || !allowed.test(tag)) return content
    if (tag === 'a') {
      const href = urlOf(node.getAttribute('href'))
      const author = node.relList?.contains('author') ? ' rel="author"' : ''
      return href ? '<a' + author + ' href="' + escape(href) + '">' + content + '</a>' : content
    }
    if (tag === 'time') return '<time datetime="' + escape(node.dateTime) + '">' + content + '</time>'
    return '<' + tag + '>' + content + '</' + tag + '>'
  }
  const plain = html => html.replace(/<img src="([^"]*)"[^>]*>/g, '\n$1\n')
    .replace(/<video\b[^>]*(?:src|poster)="([^"]*)"[^>]*>/g, '\n$1\n')
    .replace(/<br>|<\/(?:div|h[1-6]|p|blockquote|li|article|time|pre)>/g, '\n')
    .replace(/<[^>]+>/g, '').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"').replace(/&amp;/g, '&').replace(/\n{3,}/g, '\n\n').trim()

  const articleView = '[data-testid="twitterArticleReadView"]'
  const articleText = '[data-testid="twitterArticleRichTextView"],[data-testid="longformRichTextComponent"],.x-article-body'
  const articleTitle = '[data-testid="twitter-article-title"],[data-testid="twitterArticleTitle"],h1'
  const quoteSelector = '[data-testid="quoteTweet"],[role="link"]:has([data-testid="User-Name"]),article:not(' + articleView + ')'
  const tweetText = '[data-testid="tweetText"]'
  const xMedia = 'img[src*="twimg.com/media/"],img[src*="twimg.com/ext_tw_video_thumb/"],' +
    '[data-testid="tweetPhoto"] img,[data-testid="article-cover-image"] img,video'
  const statusPath = /^\/(\w+)\/(?:status|article)\/(\d+)(?:\/|$)/
  function identity(root) {
    const quotes = shown(root, quoteSelector)
    const own = e => !quotes.some(q => q.contains(e)) && !e.closest(tweetText + ',' + articleText)
    const time = shown(root, 'time[datetime]').find(own)
    const link = time?.closest('a[href]') || shown(root, 'a[href*="/status/"]').find(own)
    const ref = urlOf(link?.getAttribute('href'))
    const match = ref && xHost(new URL(ref).hostname) && new URL(ref).pathname.match(statusPath)
    return { time, ref, link, id: match?.[2], handle: match?.[1] }
  }

  let title = ''
  let end = false
  function post(root, primary, quoted = false) {
    const { time, ref, link, handle } = identity(root)
    const author = first(root, '[data-testid="User-Name"]') ||
      (handle && shown(root, 'a[href="/' + handle + '" i]').find(e => e.innerText.trim() && !e.innerText.startsWith('@')))
    const byline = author ? plain(fragment(author)).replace(/\s*@([a-zA-Z0-9_]+)/, ' @$1') : ''
    let html = '<article data-testid="tweet">'
    if (byline || handle) {
      const name = handle && !byline.includes('@') ? (byline + ' @' + handle).trim() : byline
      html += '<div data-testid="User-Name">' + escape(name) + '</div>'
    }
    if (time) {
      const stamp = '<time datetime="' + escape(time.dateTime) + '">' + escape(time.dateTime) + '</time>'
      html += ref ? '<a href="' + escape(ref) + '">' + stamp + '</a>' : stamp
    } else if (link && ref) {
      html += '<a href="' + escape(ref) + '">' + escape(link.innerText.trim()) + '</a><br>'
    }
    const quote = quoted ? null : first(root, quoteSelector)
    const own = selector => shown(root, selector).filter(e => !quote?.contains(e))
    const rich = root.matches(articleText) ? [root] :
      own(articleText).filter(e => !e.parentElement.closest(articleText))
    const heading = own(articleTitle)[0]
    const longform = rich.length || root.matches(articleView) || own(articleView).length
    if (longform && !rich.length) return ''
    if (primary && longform && heading) {
      title = plain(fragment(heading))
      html += '<h1 data-testid="twitter-article-title">' + escape(title) + '</h1>'
    }
    const body = rich.length ? rich : own(tweetText)
    if (!body.length && !longform && !root.matches('[data-testid="tweet"]')) {
      const modern = own('div[dir="auto"]').find(e => !e.closest('a') && e !== author && !author?.contains(e))
      if (modern) body.push(modern)
    }
    const media = own(xMedia).filter(e => !body.some(b => b.contains(e)))
    if (!body.length && !media.length && !quote) return ''
    const ordered = [...body, ...media].sort((a, b) => a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1)
    const rendered = ordered.map(e => fragment(e))
    const last = ordered.at(-1)
    const finished = last && document.readyState === 'complete' && own('time[datetime],[role="group"]').some(e =>
      !last.contains(e) && (e.matches('time') || e.querySelector('[data-testid="like"],[data-testid="reply"],[data-testid="retweet"],[data-engagement-action="like"]')) &&
      (last.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING))
    if (all(root, expand).some(e => e.getClientRects().length)) clipped = true
    if (primary) end = Boolean(finished && !clipped)
    const attr = finished && !clipped ? ' data-rb-end="true"' : ''
    const region = longform ? 'twitterArticleRichTextView' : 'tweetText'
    html += '<div data-testid="' + region + '"' + attr + '>' +
      rendered.join(longform ? '' : '<br>') + '</div>'
    if (quote) {
      const nested = post(first(quote, 'article') || quote, false, true)
      if (nested) html += '<blockquote data-testid="quoteTweet">' + nested + '</blockquote>'
      else clipped = true
    }
    if (clipped) html += '<span data-testid="tweet-text-show-more-link">Show more</span>'
    return html + '</article>'
  }

  try {
    if (all(document, '[aria-modal="true"],dialog[open]').some(e => e.getClientRects().length))
      return fail('请先关闭对话框，确认能看到完整正文。')
    let html = ''
    if (onX) {
      const current = location.pathname.match(statusPath)
      if (!current) return fail('请先在浏览器中打开单条 X 帖子或文章。')
      const candidates = shown(document, 'article:not(' + articleView + ')')
        .filter(e => !e.parentElement.closest('article') && !e.closest('nav,aside'))
      let root = candidates.find(e => identity(e).id === current[2])
      if (!root) {
        const views = shown(document, articleView + ',.x-article-body')
        if (views.length === 1) {
          const owner = views[0].parentElement.closest('article') || views[0]
          if (!identity(owner).id || current[2] === identity(owner).id || current[1] === 'i') root = owner
        }
      }
      if (!root) return fail('未找到与链接匹配的可见帖子。请打开原帖并等待加载。')
      html = post(root, true)
      if (!html) return fail('未找到可见正文。请进入文章阅读页并展开全文。')
      const index = candidates.indexOf(root)
      const author = identity(root).handle?.toLowerCase()
      if (index >= 0 && author && author !== 'i') {
        for (const next of candidates.slice(index + 1, index + 21)) {
          const other = identity(next)
          if (other.handle?.toLowerCase() !== author || !other.id || other.id === current[2]) break
          const reply = post(next, false)
          if (!reply) break
          html += reply
        }
      }
    } else {
      const root = first(document, 'article') || first(document, 'main,[role="main"]')
      if (!root) return fail('当前页面没有可识别的文章区域。请手动导入所需正文。')
      const heading = first(root, 'h1')
      title = heading ? plain(fragment(heading)) : ''
      if (all(root, expand).some(e => e.getClientRects().length)) clipped = true
      const content = fragment(root)
      html = '<article' + (clipped ? ' data-truncated="true"' : '') + '>' + content + '</article>'
    }
    if (new TextEncoder().encode(html).length > 800000) return fail('正文过大，请分段导入。')
    const text = plain(html)
    if (!text || text === title) return fail('只有标题或空白，无法提取正文。')
    const warning = clipped ? '页面仍在加载或存在折叠内容。请展开后重试。' :
      end ? '已找到正文后的时间或操作栏，请核对末段。' : '尚未确认正文结尾，请核对末段。'
    return {url, html, text, title, warning, source: 'safari'}
  } catch { return fail('当前页面结构复杂，无法安全提取。请手动导入所需正文。') }
})()
