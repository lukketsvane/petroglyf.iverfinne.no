import {spawn} from 'node:child_process';
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';

const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const base=process.env.RECONSTRUCTION_URL||'http://127.0.0.1:18764/';
const server=process.env.RECONSTRUCTION_URL?null:spawn('python',['-m','http.server','18764','--bind','127.0.0.1','--directory','out'],{stdio:'ignore'});
const profile=mkdtempSync(join(tmpdir(),'petroglyf-recon-'));
const chrome=spawn(process.env.CHROME_BIN||(process.platform==='win32'?'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe':'chromium'),['--headless=new','--disable-gpu','--no-first-run','--remote-debugging-port=18765','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
let ws;
try {
  let manifest;
  for(let i=0;i<80;i++){
    try{const r=await fetch(new URL('reconstruction-data/index.json',base));if(r.ok){manifest=await r.json();break}}catch{}
    await sleep(250);
  }
  assert(manifest?.sources?.length);
  const variants=manifest.sources.flatMap(s=>s.variants);
  const published=variants.filter(v=>v.public);
  assert(published.length>0);
  assert.equal(new Set(variants.map(v=>v.id)).size,variants.length);
  for(const v of published){
    const [sr,gr]=await Promise.all([fetch(new URL(v.svg_url,base)),fetch(new URL(v.geometry_url,base))]);
    assert(sr.ok&&gr.ok,v.id);
    const svg=await sr.text(),g=await gr.json();
    assert.equal(createHash('sha256').update(svg).digest('hex'),v.svg_sha256);
    assert.equal(g.viewBox,'0 0 '+v.width+' '+v.height);
    assert.equal(g.elements.length,v.element_count);
    assert.equal(new Set(g.elements.map(e=>e.id)).size,v.element_count);
    assert.equal(g.metadata.review_status,'candidate_not_approved');
    assert(!/<(?:image|script|foreignObject|text)\b/i.test(svg));
  }
  console.log('PASS export hashes, source dimensions, IDs, status: '+published.length+' compositions / '+published.reduce((n,v)=>n+v.element_count,0)+' groups');
  let pages;
  for(let i=0;i<80;i++){try{pages=await(await fetch('http://127.0.0.1:18765/json/list')).json();if(pages.length)break}catch{}await sleep(150)}
  assert(pages?.length);
  ws=new WebSocket(pages[0].webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
  let seq=0;const pending=new Map(),errors=[];
  ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}}else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text+' '+(m.params.exceptionDetails.exception?.description||''))};
  const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;pending.set(id,{resolve,reject});ws.send(JSON.stringify({id,method,params}))});
  const ev=async expression=>{const x=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(x.exceptionDetails)throw Error(x.exceptionDetails.exception?.description||x.exceptionDetails.text);return x.result.value};
  const until=async expr=>{for(let i=0;i<100;i++){if(await ev(expr))return;await sleep(100)}throw Error('Timeout '+expr+' '+errors.join('\n'))};
  await send('Runtime.enable');await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride',{width:1366,height:850,deviceScaleFactor:1,mobile:false});
  await send('Page.navigate',{url:new URL('reconstructions/',base).href});
  await until("document.querySelector('.review-canvas svg')?.querySelectorAll('path').length>0");
  const current=manifest.sources.find(s=>s.source_id==='wikimedia_122019441')?.variants.find(v=>v.public)||published[0];
  assert.equal(await ev("document.querySelector('[aria-label=\"Isolate editable element\"]').options.length"),current.element_count+1);
  const screenshot=await send('Page.captureScreenshot',{format:'png'});
  writeFileSync(join(tmpdir(),'petroglyf-reconstructions-verified.png'),Buffer.from(screenshot.data,'base64'));
  await ev("(()=>{const s=document.querySelector('[aria-label=\"Isolate editable element\"]');s.selectedIndex=1;s.dispatchEvent(new Event('change',{bubbles:true}));return true})()");
  await until("document.querySelector('.review-canvas svg')?.getAttribute('aria-label')==='Isolated candidate element'");
  assert(await ev("Array.from(document.querySelectorAll('.review-actions button')).some(b=>b.textContent.includes('export element'))"));
  await ev("document.querySelector('[aria-label=\"Isolate editable element\"]').selectedIndex=0;document.querySelector('[aria-label=\"Isolate editable element\"]').dispatchEvent(new Event('change',{bubbles:true}))");
  await until("document.querySelector('.review-canvas svg')?.getAttribute('aria-label')==='Candidate composition'");
  const restricted=manifest.sources.find(s=>!s.variants.some(v=>v.public));
  if(restricted){
    await ev("(()=>{const e=[...document.querySelectorAll('.scene-list-scroll button')].find(b=>b.textContent.includes("+JSON.stringify(restricted.source_id)+"));e.click();return true})()");
    await until("!!document.querySelector('.review-withheld')");
    assert.equal(await ev("document.querySelector('.review-actions a[download]')===null"),true);
  }
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  assert(await ev("document.documentElement.scrollWidth<=390"));
  assert.equal(errors.length,0,errors.join('\n'));
  console.log('PASS browser composition, element isolation/export control, restricted-source handling, mobile width');
} finally {
  ws?.close();chrome.kill();server?.kill();await sleep(500);try{rmSync(profile,{recursive:true,force:true})}catch{}
}
