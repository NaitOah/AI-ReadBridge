'use strict';
const api = globalThis.browser || globalThis.chrome;
const $ = id => document.getElementById(id);
const zh = /^zh(?:-|$)/i.test(navigator.language);
const t = (en, cn) => zh ? cn : en;
const language = t('en', 'zh-CN');
document.documentElement.lang = language;
if (zh) {
  for (const node of document.querySelectorAll('[data-zh]')) node.textContent = node.dataset.zh;
  $('preview').placeholder = '没有可预览的内容';
  $('preview').setAttribute('aria-label', '正文预览');
}

// The extraction script is also embedded in a signed shortcut. Translate only
// known runtime messages here, never page text, article titles or Markdown.
const messages = new Map(Object.entries({
  '只能读取普通 HTTP 或 HTTPS 网页。': 'Open an HTTP or HTTPS page first.',
  '请先关闭对话框，确认能看到完整正文。': 'Close the dialog and check that the full text is visible.',
  '请先在浏览器中打开单条 X 帖子或文章。': 'Open a single X post or article in your browser.',
  '未找到与链接匹配的可见帖子。请打开原帖并等待加载。': 'No visible post matches this link. Open the original post and wait for it to load.',
  '未找到可见正文。请进入文章阅读页并展开全文。': 'No text is visible. Open the article and expand the full text.',
  '当前页面没有可识别的文章区域。请手动导入所需正文。': 'No article found. Import the text manually.',
  '正文过大，请分段导入。': 'This page is too large. Import it in sections.',
  '只有标题或空白，无法提取正文。': 'The page is blank or only contains a title.',
  '页面仍在加载或存在折叠内容。请展开后重试。': 'Content is still loading or collapsed. Expand the text and try again.',
  '已找到正文后的时间或操作栏，请核对末段。': 'A timestamp or toolbar follows the text. Check the last paragraph.',
  '尚未确认正文结尾，请核对末段。': 'The ending is unverified. Check the last paragraph.',
  '当前页面结构复杂，无法安全提取。请手动导入所需正文。': 'This page could not be read safely. Import the text manually.'
}));
const message = value => zh ? value : messages.get(value) || value;

// Pin exactly one local destination at build time. No URL from the page is ever fetched.
const endpoint = new URL(api.runtime.getManifest().host_permissions[0]);
endpoint.port = '8765';
const base = endpoint.origin;
$('server').textContent = endpoint.host;
$('share').hidden = !navigator.share;
let captured = null;
let download = null;

function preview(text = '', format = 'txt') {
  $('preview').value = text;
  if (download) URL.revokeObjectURL(download);
  $('file').hidden = !text;
  if (text) {
    const type = format === 'txt' ? 'text/plain' : 'text/markdown';
    download = URL.createObjectURL(new Blob([text], {type: type + ';charset=UTF-8'}));
    $('file').href = download;
    $('file').download = 'ReadBridge.' + format;
  }
  $('copy').textContent = format === 'txt' ? t('Copy text', '复制文本') : t('Copy Markdown', '复制 Markdown');
  $('share').disabled = $('copy').disabled = !text;
}

async function read() {
  captured = null;
  $('notice').textContent = '';
  $('status').textContent = t('Reading this page…', '正在读取当前页面…');
  $('reader').hidden = true;
  $('submit').disabled = $('reload').disabled = true;
  preview();
  try {
    const [tab] = await api.tabs.query({active: true, currentWindow: true});
    const [frame] = await api.scripting.executeScript({target: {tabId: tab.id}, files: ['capture.js']});
    const data = frame.result;
    if (!data?.html) {
      $('status').textContent = message(data?.error) || t('Allow access to this page and try again.', '请允许访问当前页后重试。');
      return;
    }
    captured = {url: data.url, html: data.html,
      source: location.protocol === 'safari-web-extension:' ? 'safari' : 'browser'};
    $('status').textContent = message(data.warning);
    preview(t('Source ', '来源 ') + data.url + '\n' + message(data.warning) + '\n\n' + data.text);
    $('submit').disabled = false;
  } catch {
    $('status').textContent = t('Open the extension on a web page and allow access.', '请在网页中打开扩展，并允许访问当前页。');
  } finally { $('reload').disabled = false; }
}

$('reload').onclick = read;
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('preview').value);
    $('notice').textContent = t('Copied.', '已复制。');
  } catch {
    $('preview').focus();
    $('preview').select();
    $('notice').textContent = t('Text selected. Use the system Copy command.', '已选中，请使用系统复制。');
  }
};
$('share').onclick = async () => {
  try { await navigator.share({text: $('preview').value}); }
  catch (error) {
    if (error.name !== 'AbortError') $('notice').textContent = t('Sharing is unavailable. Save a file instead.', '当前环境无法分享。可先存为文件。');
  }
};
$('remember').onchange = async () => {
  if (!$('remember').checked) await api.storage.local.remove('pair');
};

$('submit').onclick = async () => {
  if (!captured) return;
  const code = $('code').value.trim();
  if (!code) {
    $('setup').open = true;
    $('code').focus();
    $('notice').textContent = t('Enter the pairing code from your Mac.', '请输入 Mac 上显示的配对码。');
    return;
  }
  $('reload').disabled = $('submit').disabled = true;
  $('notice').textContent = t('Creating Markdown…', '正在生成 Markdown…');
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), 20000);
  try {
    const headers = {Authorization: 'Bearer ' + code, 'Accept-Language': language};
    const options = {
      credentials: 'omit', redirect: 'error', cache: 'no-store',
      referrerPolicy: 'no-referrer', signal: abort.signal
    };
    const response = await fetch(base + '/api/import', {
      ...options, method: 'POST', headers: {...headers, 'Content-Type': 'application/json'},
      body: JSON.stringify(captured)
    });
    if (response.status === 401 || response.status === 403) {
      $('setup').open = true;
      $('notice').textContent = t('Check the pairing code and access permissions.', '请检查配对码和服务的访问权限。');
      return;
    }
    if (!response.ok) {
      $('notice').textContent = t('Import failed (HTTP ' + response.status + '). You can still copy the preview.',
        'Mac 未接受导入（HTTP ' + response.status + '），仍可复制预览。');
      return;
    }
    const doc = await response.json();
    if ($('remember').checked && code) await api.storage.local.set({pair: {base, code}});
    $('setup').open = false;
    $('status').textContent = [doc.status, ...(doc.warnings || [])].join(' · ');
    if (doc.status === 'Failed' || typeof doc.id !== 'string' || !/^[a-z0-9_-]+$/i.test(doc.id)) {
      $('notice').textContent = t('No readable text found. Expand the original and try again.', '未能确认有效正文。请展开原文后重新读取。');
      return;
    }
    $('reader').href = base + '/read/' + doc.id;
    $('reader').hidden = false;
    // The document body alone omits attribution, warnings, quotations and thread.
    const exported = await fetch(base + '/api/documents/' + doc.id + '/markdown', {...options, headers});
    if (!exported.ok) {
      $('notice').textContent = t('Imported. Export Markdown from the local reader.', '已导入，请在本地阅读页导出 Markdown。');
      return;
    }
    preview(await exported.text(), 'md');
    $('notice').textContent = doc.status === 'Complete' ? t('Markdown is ready.', 'Markdown 已就绪。') : t('The text may be incomplete. Check it before sharing.', '正文可能不完整，请核对后再分享。');
  } catch {
    $('notice').textContent = t('Could not reach your Mac. Check the service, address and network permissions. You can still copy the preview.', '无法连接 Mac。请检查服务、地址与网络权限。仍可复制当前预览。');
  } finally {
    clearTimeout(timer);
    $('reload').disabled = $('submit').disabled = false;
  }
};

async function start() {
  let storageError = false;
  try {
    const {pair} = await api.storage.local.get('pair');
    if (pair?.base === base) {
      $('code').value = pair.code;
      $('remember').checked = true;
    }
  } catch { storageError = true; }
  $('setup').open = !$('code').value;
  await read();
  if (storageError) $('notice').textContent = t('Could not load the saved pairing code.', '无法读取配对设置。');
}
start();
