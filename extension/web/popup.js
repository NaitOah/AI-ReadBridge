'use strict';
const api = globalThis.browser || globalThis.chrome;
const $ = id => document.getElementById(id);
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
  $('copy').textContent = format === 'txt' ? '复制文本' : '复制 Markdown';
  $('share').disabled = $('copy').disabled = !text;
}

async function read() {
  captured = null;
  $('notice').textContent = '';
  $('status').textContent = '正在读取当前页面…';
  $('reader').hidden = true;
  $('submit').disabled = $('reload').disabled = true;
  preview();
  try {
    const [tab] = await api.tabs.query({active: true, currentWindow: true});
    const [frame] = await api.scripting.executeScript({target: {tabId: tab.id}, files: ['capture.js']});
    const data = frame.result;
    if (!data?.html) {
      $('status').textContent = data?.error || '请允许访问当前页后重试。';
      return;
    }
    captured = {url: data.url, html: data.html,
      source: location.protocol === 'safari-web-extension:' ? 'safari' : 'browser'};
    $('status').textContent = data.warning;
    preview('来源 ' + data.url + '\n' + data.warning + '\n\n' + data.text);
    $('submit').disabled = false;
  } catch {
    $('status').textContent = '请在网页中打开扩展，并允许访问当前页。';
  } finally { $('reload').disabled = false; }
}

$('reload').onclick = read;
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('preview').value);
    $('notice').textContent = '已复制。';
  } catch {
    $('preview').focus();
    $('preview').select();
    $('notice').textContent = '已选中，请使用系统复制。';
  }
};
$('share').onclick = async () => {
  try { await navigator.share({text: $('preview').value}); }
  catch (error) {
    if (error.name !== 'AbortError') $('notice').textContent = '当前环境无法分享。可先存为文件。';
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
    $('notice').textContent = '请输入 Mac 上显示的配对码。';
    return;
  }
  $('reload').disabled = $('submit').disabled = true;
  $('notice').textContent = '正在生成 Markdown…';
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), 20000);
  try {
    const headers = {Authorization: 'Bearer ' + code};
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
      $('notice').textContent = '请检查配对码和服务的访问权限。';
      return;
    }
    if (!response.ok) {
      $('notice').textContent = 'Mac 未接受导入（HTTP ' + response.status + '），仍可复制预览。';
      return;
    }
    const doc = await response.json();
    if ($('remember').checked && code) await api.storage.local.set({pair: {base, code}});
    $('setup').open = false;
    $('status').textContent = [doc.status, ...(doc.warnings || [])].join(' · ');
    if (doc.status === 'Failed' || typeof doc.id !== 'string' || !/^[a-z0-9_-]+$/i.test(doc.id)) {
      $('notice').textContent = '未能确认有效正文。请展开原文后重新读取。';
      return;
    }
    $('reader').href = base + '/read/' + doc.id;
    $('reader').hidden = false;
    // The document body alone omits attribution, warnings, quotations and thread.
    const exported = await fetch(base + '/api/documents/' + doc.id + '/markdown', {...options, headers});
    if (!exported.ok) {
      $('notice').textContent = '已导入，请在本地阅读页导出 Markdown。';
      return;
    }
    preview(await exported.text(), 'md');
    $('notice').textContent = doc.status === 'Complete' ? 'Markdown 已就绪。' : '正文可能不完整，请核对后再分享。';
  } catch {
    $('notice').textContent = '无法连接 Mac。请检查服务、地址与网络权限。仍可复制当前预览。';
  } finally {
    clearTimeout(timer);
    $('reload').disabled = $('submit').disabled = false;
  }
};

async function start() {
  try {
    const {pair} = await api.storage.local.get('pair');
    if (pair?.base === base) {
      $('code').value = pair.code;
      $('remember').checked = true;
    }
  } catch { $('notice').textContent = '无法读取配对设置。'; }
  $('setup').open = !$('code').value;
  await read();
}
start();
