// Runs after extension/web/capture.js in the Safari share sheet.
// The detached XML document holds only allowlisted, escaped fragments.
// It is never attached to the live DOM. There are no network requests.
(() => {
  const fail = why => 'AI ReadBridge 未获取正文\n\n' + why
  const escape = text => text
    .replace(/([\\\[\]*_`~])/g, '\\$1')
    .replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/^(\s*)([#>+\-])(?=\s)/gm, '$1\\$2')
  const link = value => {
    if (!value || !/^https?:\/\//i.test(value)) return ''
    return value.replace(/\(/g, '%28').replace(/\)/g, '%29')
  }

  function markdown(el) {
    if (el.nodeType === Node.TEXT_NODE) {
      if (/^\s+$/.test(el.nodeValue) && el.nodeValue.includes('\n')) return ''
      return escape(el.nodeValue)
    }
    const get = key => el.getAttribute(key) || ''
    const body = Array.from(el.childNodes, markdown).join('')
    const trimmed = body.trim()
    const block = str => str ? '\n\n' + str + '\n\n' : ''
    const src = link(get('src'))
    switch (el.localName) {
      case 'a': {
        const href = link(get('href'))
        return href ? '[' + trimmed + '](' + href + ')' : body
      }
      case 'img':
        return src ? '![' + escape(get('alt').replace(/\s+/g, ' ')) + '](' + src + ')' : ''
      case 'video': {
        const poster = link(get('poster'))
        return block([poster && '![视频封面](' + poster + ')', src && '[视频](' + src + ')'].filter(Boolean).join('\n'))
      }
      case 'time': return escape(get('datetime') || trimmed)
      case 'br': return '  \n'
      case 'hr': return block('---')
      case 'strong': case 'b': return '**' + body + '**'
      case 'i': case 'em': return '*' + body + '*'
      case 'del': case 's': return '~~' + body + '~~'
      case 'code':
      case 'pre': {
        const raw = el.textContent
        const ticks = '`'.repeat(Math.max(3, ...Array.from(raw.matchAll(/`+/g), m => m[0].length + 1)))
        return el.localName === 'pre' ? block(ticks + '\n' + raw + '\n' + ticks) : ticks + ' ' + raw + ' ' + ticks
      }
      case 'blockquote': return block(trimmed.replace(/\n{3,}/g, '\n\n').replace(/^/gm, '> '))
      case 'li': {
        const prefix = el.parentElement?.localName === 'ol' ? '1. ' : '- '
        return prefix + trimmed.replace(/\n/g, '\n   ') + '\n'
      }
      case 'h1': case 'h2': case 'h3': case 'h4': case 'h5': case 'h6':
        return block('#'.repeat(Number(el.localName[1])) + ' ' + trimmed)
      case 'td': case 'th': return body + '\t'
      case 'tr': return trimmed + '\n'
      case 'div': case 'p': case 'ol': case 'ul': case 'article': case 'figure': case 'figcaption':
        return block(trimmed)
      default: return body
    }
  }

  function exportVisible() {
    if (captured.error) return fail(captured.error)
    const xml = captured.html.replace(/<(img|br|hr)\b[^>]*>/g, tag => tag.slice(0, -1) + '/>')
    const doc = new DOMParser().parseFromString('<root>' + xml + '</root>', 'application/xml')
    if (doc.querySelector('parsererror')) return fail('正文格式无法读取，请改用 Mac 导入。')
    if (doc.querySelector('[data-testid="tweet-text-show-more-link"]') ||
        captured.warning.includes('折叠')) {
      return fail('页面存在折叠或尚未加载的段落。请展开全文并滚动至文末后重试。')
    }
    const posts = Array.from(doc.documentElement.children)
    const first = posts[0]
    const main = first?.querySelector('[data-testid="twitterArticleRichTextView"], [data-testid="tweetText"]')
    const body = main ? main.textContent.trim() : first?.textContent.trim()
    const longform = main?.getAttribute('data-testid') === 'twitterArticleRichTextView'
    if ((!body || body === captured.title) && (longform || !first?.querySelector('img,video'))) {
      return fail('当前页面只有标题或缺少可见正文。请打开文章后重试。')
    }
    if (body && /(?:…|\.\.\.|show more|显示更多|展开全文)\s*$/i.test(body)) {
      return fail('末段看起来可能被截断，请在文章页面确认并展开全文。')
    }
    const content = posts.map(markdown).join('\n\n---\n\n').trim()
    return [
      '> 完整性 Unknown · Safari 可见正文。' + captured.warning,
      '原文 <' + captured.url + '>',
      content.replace(/\n{3,}/g, '\n\n')
    ].join('\n\n')
  }
  try { completion(exportVisible()) }
  catch { completion(fail('无法转换这篇正文。请改用 Mac 导入。')) }
})()
