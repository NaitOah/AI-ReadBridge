'use strict';
const t = (zh, en) => document.documentElement.lang === 'en' ? en : zh;
const $ = s => document.querySelector(s);
const listen = (s,fn,type='click')=>$(s)?.addEventListener(type,async e=>{
  e.preventDefault();
  try{await fn(e)}catch(err){message(err.message)}
});
let timer;
function message(text){
  const el=$('#toast'), modal=$('dialog[open]');
  (modal || document.body).append(el);
  el.hidden=false;el.textContent=text;
  clearTimeout(timer);timer=setTimeout(()=>el.hidden=true,3300);
}
async function api(url,body,method,headers={}){
  const res=await fetch(url,{method:method||(body?'POST':'GET'),headers:{'Content-Type':'application/json',...headers},body:body?JSON.stringify(body):undefined});
  if(!res.ok)throw Error((await res.json().catch(()=>({}))).detail||t('请求失败，请重试','Request failed. Try again.'));
  return res.headers.get('content-type')?.includes('application/json')?res.json():res.text();
}
if($('#health'))api('/api/health').then(h=>{$('#health').lastChild.nodeValue=h.lan?t('局域网服务在线','LAN server online'):t('本地服务在线','Local server online')}).catch(()=>{
  $('#health').classList.add('down');$('#health').lastChild.nodeValue=t('服务不可用','Server offline');
});
document.querySelectorAll('time').forEach(t=>{
  const date=new Date(t.dateTime);
  if(Number.isNaN(date.getTime())||!/[TZ]|GMT|[+-]\d{2}:?\d{2}/.test(t.dateTime))return;
  const sameDay=date.toDateString()===new Date().toDateString();
  const opts={hour:'2-digit',minute:'2-digit',hour12:false};
  if(t.closest('.meta'))Object.assign(opts,{year:'numeric',month:'long',day:'numeric'});
  else if(!sameDay)Object.assign(opts,{month:'2-digit',day:'2-digit'});
  t.textContent=date.toLocaleString(document.documentElement.lang,opts);
});
const source=$('#source')?.href, id=$('#reader')?.dataset.id;
const docUrl='/api/documents/'+id;
const busy=async(button,fn)=>{
  button.disabled=true;
  try{await fn()}finally{button.disabled=false}
};
async function resolve(url,refresh=false){
  const p=$('#progress');
  if(p){p.textContent=t('正在读取原文…','Reading…');p.classList.remove('error')}
  try{
    const job=await api('/api/tasks',{url,refresh});
    for(;;){
      await new Promise(r=>setTimeout(r,400));
      const state=await api('/api/tasks/'+job.id);
      if(state.state==='done'){location.assign('/read/'+state.document_id);return}
      if(state.state!=='running')throw Error(t('读取失败，请重试','Could not read this page. Try again.'));
    }
  }catch(err){if(!p)throw err;p.classList.add('error');p.textContent=err.message}
}
listen('#resolve',()=>busy($('#resolve button'),()=>resolve($('#url').value.trim())),'submit');
listen('#refresh',()=>busy($('#refresh'),()=>resolve(source,true)));
listen('#clear',async()=>{
  if(confirm(t('清空全部本地解析缓存并撤销所有临时链接？已导出的文件会保留。','Clear local history and revoke all links? Exported files will be kept.'))){
    await api('/api/cache',null,'DELETE');location.reload();
  }
});
listen('#pair',async()=>{
  await api('/api/pair',{},'POST',{Authorization:'Bearer '+$('#code').value.trim()});location.reload();
},'submit');
listen('[data-import]',()=>{
  $('#original').value=source||$('#url')?.value||'';
  $('#importer').showModal();
});
listen('#importForm',()=>busy($('#importForm .primary'),async()=>{
  const d=await api('/api/import',{url:$('#original').value,[$('#format').value]:$('#content').value});
  location.assign('/read/'+d.id);
}),'submit');
document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close());
const bodies={};
if(id)for(const fmt of ['markdown','text'])api(docUrl+'/'+fmt).then(s=>bodies[fmt]=s).catch(()=>{});
async function copy(text){
  if(navigator.clipboard)await navigator.clipboard.writeText(text);
  else{
    const input=document.createElement('textarea');input.value=text;document.body.append(input);
    input.select();const ok=document.execCommand('copy');input.remove();
    if(!ok)throw Error(t('浏览器不允许复制，请导出文件','Your browser blocked copying. Export a file instead.'));
  }
  message(t('已复制','Copied'));
}
for(const fmt of ['markdown','text']){
  listen('[data-copy="'+fmt+'"]',async()=>copy(bodies[fmt]||await api(docUrl+'/'+fmt)));
  listen('[data-native="'+fmt+'"]',async()=>{
    const text=bodies[fmt]||await api(docUrl+'/'+fmt);
    const files=[new File([text],'ReadBridge.md',{type:'text/markdown'})];
    if(!navigator.share || (fmt==='markdown'&&!navigator.canShare?.({files}))){
      if(fmt==='markdown')location.assign(docUrl+'/markdown?download=1');
      else await copy(text);
      message(fmt==='markdown'?t('系统不支持文件分享，已改为下载','File sharing is unavailable. Download started.'):t('已复制，请粘贴到目标应用','Copied. Paste it into the destination app.'));
      return;
    }
    try{await navigator.share(fmt==='markdown'?{files}:{text})}catch(e){if(e.name!=='AbortError')message(t('系统分享失败，可使用复制或导出','Sharing failed. Try copying or exporting.'))}
  });
}
document.querySelectorAll('[data-dialog]').forEach(b=>b.onclick=()=>$('#'+b.dataset.dialog).showModal());
listen('#create',async()=>{
  if(!confirm(t('确认有权分享全文，并允许持有临时链接的人在 30 分钟内免登录阅读？','Do you have permission to share this text and allow anyone with the link to read it for 30 minutes?')))return;
  const result=await api(docUrl+'/shares',{confirm:true,ttl:1800});
  const el=$('#generated');el.hidden=false;el.value=location.origin+result.path;el.select();
  if(navigator.clipboard)await copy(el.value);
});
listen('#revoke',async()=>{
  await api(docUrl+'/shares',null,'DELETE');$('#generated').hidden=true;$('#generated').value='';message(t('链接已撤销','Links revoked'));
});
