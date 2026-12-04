import {spawn} from 'node:child_process';
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {cameraProjection,detailWindow,detailBlendEdges,grooveDistances,reliefPadding,reliefPixels} from '../app/reconstructions/relief-model.mjs';

const mask=Uint8Array.from([
  0,0,0,0,0,0,0,
  0,255,255,255,0,255,0,
  0,255,255,255,0,255,0,
  0,255,255,255,0,255,0,
  0,0,0,0,0,0,0
]);
const distance=grooveDistances(mask,7,5);
assert.equal(distance[2*7+2],2);
assert.equal(distance[2*7+4],0);
assert.equal(distance[2*7+5],1);
const relief=reliefPixels(mask,7,5);
const depthAt=i=>relief[i*4]*256+relief[i*4+1];
assert(depthAt(16)>depthAt(15));
assert.equal(depthAt(18),0);
assert(depthAt(19)>0&&depthAt(19)<depthAt(16));
assert(depthAt(15)<depthAt(16));
const broad=Uint8Array.from({length:81},(_,i)=>{const x=i%9,y=Math.floor(i/9);return x>=1&&x<=7&&y>=1&&y<=7?255:0});
const shaped=reliefPixels(broad,9,9);
const z=i=>shaped[i*4]*256+shaped[i*4+1];
assert(z(36)===0&&z(37)<z(38)&&z(38)<z(39)&&z(39)<z(40));
assert.equal(z(39),z(41));
assert.equal(z(37),z(43));
assert(z(40)<65535*.2);
assert(z(40)>depthAt(16));
console.log('PASS recessed groove field: depth profile, intact gap, no grooves outside mask');
const diagonalMask=new Uint8Array(19*19).fill(255);
diagonalMask[9*19+9]=0;
assert(Math.abs(grooveDistances(diagonalMask,19,19)[11*19+12]-Math.sqrt(13))<1e-6);
for(let seed=0;seed<8;seed++){
  const w=13,h=11,alpha=Uint8Array.from({length:w*h},(_,i)=>(i*17+seed*31+i*i*7)%43<5?0:255);
  const got=grooveDistances(alpha,w,h);
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    let expected=Math.min(x+1,w-x,y+1,h-y);
    for(let j=0;j<h;j++)for(let k=0;k<w;k++){
      if(alpha[j*w+k]<128)expected=Math.min(expected,Math.hypot(x-k,y-j));
    }
    assert(Math.abs(got[y*w+x]-expected)<1e-6);
  }
}
const fieldW=300,fieldH=260;
const plate=Uint8Array.from({length:fieldW*fieldH},(_,i)=>{
  const x=i%fieldW,y=Math.floor(i/fieldW);
  return ((x>40&&x<260&&y>38&&y<222&&!(x>142&&x<148&&y>75&&y<200))||(x>18&&x<40&&y>125&&y<132))?255:0;
});
const entire=reliefPixels(plate,fieldW,fieldH,2);
const tileX=130,tileY=110,tileW=40,tileH=36,halo=reliefPadding(2);
const extract=(x,y,w,h)=>{
  const out=new Uint8Array(w*h);
  for(let j=0;j<h;j++)out.set(plate.subarray((y+j)*fieldW+x,(y+j)*fieldW+x+w),j*w);
  return out;
};
const padW=tileW+2*halo,padH=tileH+2*halo;
const padded=reliefPixels(extract(tileX-halo,tileY-halo,padW,padH),padW,padH,2);
const unpadded=reliefPixels(extract(tileX,tileY,tileW,tileH),tileW,tileH,2);
let oldBoundaryErrors=0;
for(let y=0;y<tileH;y++)for(let x=0;x<tileW;x++){
  const i=((y+tileY)*fieldW+x+tileX)*4,j=((y+halo)*padW+x+halo)*4,k=(y*tileW+x)*4;
  assert.deepEqual(padded.subarray(j,j+4),entire.subarray(i,i+4));
  if(unpadded[k]!==entire[i]||unpadded[k+1]!==entire[i+1])oldBoundaryErrors++;
}
assert(oldBoundaryErrors>0);
console.log('PASS exact Euclidean distances and padded tile continuity; '+oldBoundaryErrors+' artificial boundary depths eliminated');

assert.equal(detailWindow([1,.8],1200,600,20,1,[0,0]),null);
const tile=detailWindow([1,.8],1200,600,35,5,[0,0]);
assert(tile.size[0]<1&&tile.size[1]<.8);
assert(tile.start[0]<.5&&tile.start[0]+tile.size[0]>.5);
const edge=detailWindow([1,.8],1200,600,35,5,[-.45,-.35]);
assert.deepEqual(edge.start,[0,0]);
assert.equal(detailWindow([1,.8],1200,600,35,5,[3,3]),null);
const unrotated=cameraProjection([1,.8],1200,600,0,0,1);
const rotated=cameraProjection([1,.8],1200,600,0,90,1);
assert(Math.abs(unrotated.scale-.896)<1e-10);
assert(Math.abs(rotated.scale-1.12)<1e-10);
const right=rotated.offset(100,0);
assert(Math.abs(right[0])<1e-10&&right[1]>0);
const down=rotated.offset(0,100);
assert(down[0]<0&&Math.abs(down[1])<1e-10);
const rotatedTile=detailWindow([1,.8],1200,600,35,5,[0,0],90);
assert(rotatedTile.start[0]<.5&&rotatedTile.start[0]+rotatedTile.size[0]>.5);
assert(rotatedTile.size[0]<1&&rotatedTile.size[1]<.8);
console.log('PASS bounded detail window, rotated fit and native-coordinate pan');
assert.deepEqual(detailBlendEdges([1,.8], [0,0], [1,.8]), [0,0,0,0]);
assert.deepEqual(detailBlendEdges([1,.8], [0,.2], [.4,.6]), [0,1,1,0]);
assert.deepEqual(detailBlendEdges([1,.8], [.2,.1], [.4,.3]), [1,1,1,1]);
assert.deepEqual(detailBlendEdges([1,.8], [.6,0], [.4,.5]), [1,0,0,1]);
console.log('PASS native detail remains at real panel edges; only internal tile seams blend');


const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const base=process.env.RECONSTRUCTION_URL||'http://127.0.0.1:18764/';
const server=process.env.RECONSTRUCTION_URL?null:spawn('python',['-m','http.server','18764','--bind','127.0.0.1','--directory','out'],{stdio:'ignore'});
const debugPort=Number(process.env.RECONSTRUCTION_DEBUG_PORT||18765);
const profile=mkdtempSync(join(tmpdir(),'petroglyf-recon-'));
const chrome=spawn(process.env.CHROME_BIN||(process.platform==='win32'?'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe':'chromium'),['--headless=new','--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-first-run','--remote-debugging-port='+debugPort,'--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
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
    const svg=await sr.text(),bytes=Buffer.from(await gr.arrayBuffer()),g=JSON.parse(bytes.toString('utf8'));
    assert.equal(createHash('sha256').update(svg).digest('hex'),v.svg_sha256);
    assert.equal(createHash('sha256').update(bytes).digest('hex'),v.geometry_sha256,v.id+' viewer geometry hash');
    assert.equal(g.viewBox,'0 0 '+v.width+' '+v.height);
    assert.equal(g.elements.length,v.element_count);
    assert.equal(new Set(g.elements.map(e=>e.id)).size,v.element_count);
    assert.equal(g.metadata.review_status,'candidate_not_approved');
    assert(!/<(?:image|script|foreignObject|text)\b/i.test(svg));
  }
  console.log('PASS export hashes, source dimensions, IDs, status: '+published.length+' compositions / '+published.reduce((n,v)=>n+v.element_count,0)+' groups');
  let pages;
  for(let i=0;i<80;i++){try{pages=await(await fetch('http://127.0.0.1:'+debugPort+'/json/list')).json();if(pages.some(p=>p.type==='page'))break}catch{}await sleep(150)}
  assert(pages?.some(p=>p.type==='page'));
  ws=new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
  let seq=0;const pending=new Map(),errors=[];
  ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}}else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text+' '+(m.params.exceptionDetails.exception?.description||''))};
  const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;pending.set(id,{resolve,reject});ws.send(JSON.stringify({id,method,params}))});
  const ev=async expression=>{const x=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(x.exceptionDetails)throw Error(x.exceptionDetails.exception?.description||x.exceptionDetails.text);return x.result.value};
  const until=async expr=>{for(let i=0;i<100;i++){if(await ev(expr))return;await sleep(100)}throw Error('Timeout '+expr+' '+errors.join('\n'))};
  // One screen: no page scroll, the explorer stays inside the view frame and its workspace never overflows.
  const fits="(()=>{const s=document.scrollingElement,page=document.querySelector('.pg-page'),p=page?page.getBoundingClientRect():{top:0,left:0,right:innerWidth,bottom:innerHeight},r=document.querySelector('.rx').getBoundingClientRect(),w=document.querySelector('.rx-work');return s.scrollHeight<=innerHeight&&s.scrollWidth<=innerWidth&&r.top>=p.top-.5&&r.bottom<=p.bottom+.5&&r.left>=p.left-.5&&r.right<=p.right+.5&&w.scrollHeight<=w.clientHeight+1&&w.scrollWidth<=w.clientWidth+1})()";
  // Integrity statements stay on screen: candidate status, partial/uncertain coverage, no verification, inferred depth (no credits).
  const caveats="(()=>{const vis=e=>{if(!e)return false;const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&r.top>=0&&r.left>=0&&r.bottom<=innerHeight&&r.right<=innerWidth};const k=document.querySelector('.rx-kicker');return vis(k)&&/^Candidate/.test(k.textContent)&&/partial/.test(k.textContent)&&/uncertain/.test(k.textContent)&&/not archaeologically verified/.test(k.textContent)})()";
  const {scenes}=await(await fetch(new URL('scenes.json',base))).json();
  const sceneOf=Object.fromEntries(scenes.map(s=>[s.source_id,s.id]).reverse());
  const indexed=new Set(manifest.sources.map(s=>s.source_id));
  const extra=scenes.filter(s=>s.kind==='candidate_composition'&&!indexed.has(s.source_id));
  const unmapped=await(await fetch(new URL('scene-data/unmapped/index.json',base))).json();
  const sourceIds=await(await fetch(new URL('reconstructions/sources.json',base))).json();
  const expected=[...manifest.sources.filter(s=>s.variants.some(v=>v.public)),...extra,...unmapped].map(s=>s.source_id);
  assert.deepEqual([...sourceIds].sort(),expected.sort());
  await send('Runtime.enable');await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride',{width:1366,height:850,deviceScaleFactor:1,mobile:false});
  await send('Page.navigate',{url:new URL('reconstructions/',base).href});
  await until("document.querySelector('.rx-drawing')?.querySelectorAll('path').length>0");
  const current=manifest.sources.find(s=>s.source_id==='wikimedia_122019441')?.variants.find(v=>v.public)||published[0];
  assert.equal(await ev("document.querySelector('[aria-label=\"Isolate editable element\"]').options.length"),current.element_count+1);
  const currentSource=manifest.sources.find(s=>s.variants.some(v=>v.id===current.id));
  assert.equal(await ev("document.querySelector('.rx').dataset.source"),currentSource.source_id);
  assert.equal(await ev("document.querySelector('.rx-credit')===null&&!document.querySelector('.rx-foot').textContent.includes("+JSON.stringify(currentSource.rights_holder)+")"),true,'no credit line');
  assert.equal(await ev("Array.from(document.querySelectorAll('.pg-page a')).some(a=>/creativecommons|licen[cs]e/i.test(a.href+a.textContent))"),false,'no licence links');
  if(currentSource.source_url)assert(await ev("(()=>{const a=document.querySelector('.rx-actions a[aria-label=\"Source record\"]');return a.href==="+JSON.stringify(currentSource.source_url)+"&&a.title.includes("+JSON.stringify(currentSource.source_id)+")})()"));
  console.log('PASS no credits or licence links; source record kept as provenance');
  assert.equal(await ev("document.querySelector('.rx-variants')"),null,'a single-variant source shows no variant switch');
  if(sceneOf[currentSource.source_id]){
    const scene=encodeURIComponent(sceneOf[currentSource.source_id]);
    assert.equal(await ev("document.querySelector('.rx-nav a[aria-label=\"Show on map\"]')?.getAttribute('href')"),'/?scene='+scene);
  }
  await until("document.querySelector('.relief-stage')?.dataset.state==='ready'");
  assert(await ev(fits),'explorer must fit 1366x850 without page scroll');
  assert(await ev(caveats),'integrity statements must be visible at 1366x850');
  console.log('PASS one-screen desktop layout, visible caveats and scene cross-link');
  await until("document.querySelector('.relief-stage')?.dataset.state==='ready'");
  const before=await ev("document.querySelector('.relief-stage canvas').toDataURL()");
  await ev("(()=>{const e=document.querySelector('[aria-label=\"Light direction\"]');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,'45');e.dispatchEvent(new Event('input',{bubbles:true}));return true})()");
  await until("document.querySelector('.relief-stage canvas').toDataURL()!=="+JSON.stringify(before));
  await ev("document.querySelector('.relief-switch button:nth-child(2)').click()");
  await until("!!document.querySelector('.tracing-display')&&!document.querySelector('.relief-stage')");
  await ev("document.querySelector('.relief-switch button:nth-child(1)').click()");
  await until("document.querySelector('.relief-stage')?.dataset.state==='ready'");
  const beforeLoss=await ev("document.querySelector('.relief-stage canvas').toDataURL()");
  assert(await ev("(()=>{const gl=document.querySelector('.relief-stage canvas').getContext('webgl');window.testContextLoss=gl.getExtension('WEBGL_lose_context');if(!window.testContextLoss)return false;window.testContextLoss.loseContext();return true})()"));
  await until("document.querySelector('.relief-stage')?.dataset.state==='recovering'");
  await ev("window.testContextLoss.restoreContext();true");
  await until("document.querySelector('.relief-stage')?.dataset.state==='ready'&&document.querySelector('.relief-stage canvas').toDataURL()==="+JSON.stringify(beforeLoss));
  console.log('PASS WebGL context loss and restoration preserve the same relief view');
  const screenshot=await send('Page.captureScreenshot',{format:'png'});
  writeFileSync(join(tmpdir(),'petroglyf-reconstructions-verified.png'),Buffer.from(screenshot.data,'base64'));
  await ev("(()=>{const s=document.querySelector('[aria-label=\"Isolate editable element\"]');s.selectedIndex=1;s.dispatchEvent(new Event('change',{bubbles:true}));return true})()");
  await until("document.querySelector('.rx-drawing')?.getAttribute('aria-label')==='Isolated candidate element'");
  assert(await ev("!!document.querySelector('.rx-actions button[aria-label=\"Download element SVG\"]')"));
  await ev("document.querySelector('[aria-label=\"Isolate editable element\"]').selectedIndex=0;document.querySelector('[aria-label=\"Isolate editable element\"]').dispatchEvent(new Event('change',{bubbles:true}))");
  await until("document.querySelector('.rx-drawing')?.getAttribute('aria-label')==='Candidate composition'");
  const representative=manifest.sources.find(s=>s.source_id==='shfa_134020'&&s.variants.some(v=>v.public));
  if(representative){
    await ev("(()=>{const e=document.querySelector('.rx-sources button[data-source='+JSON.stringify("+JSON.stringify(representative.source_id)+")+']');e.click();return true})()");
    await until("document.querySelector('.rx-head h1')?.textContent.includes('Ausevik')&&document.querySelector('.relief-stage')?.dataset.state==='ready'");
    const setRange=async(label,value)=>ev("(()=>{const e=document.querySelector('[aria-label="+JSON.stringify(label)+"]');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,"+JSON.stringify(String(value))+");e.dispatchEvent(new Event('input',{bubbles:true}));return true})()");
    const canvasData=()=>ev("document.querySelector('.relief-stage canvas').toDataURL()");
    let previous=await canvasData();
    await setRange('Light direction',225);
    await until("document.querySelector('.relief-stage canvas').toDataURL()!=="+JSON.stringify(previous));
    previous=await canvasData();
    await setRange('Light elevation',18);
    await until("document.querySelector('.relief-stage canvas').toDataURL()!=="+JSON.stringify(previous));
    previous=await canvasData();
    await setRange('Viewing tilt',35);
    await until("document.querySelector('.relief-stage canvas').toDataURL()!=="+JSON.stringify(previous));
    previous=await canvasData();
    await setRange('Viewing rotation',48);
    await until("document.querySelector('.relief-stage canvas').toDataURL()!=="+JSON.stringify(previous));
    previous=await canvasData();
    await setRange('Interpretive depth',1.3);
    await until("document.querySelector('.relief-stage canvas').toDataURL()!=="+JSON.stringify(previous));
    const snap=await send('Page.captureScreenshot',{format:'png'});
    writeFileSync(join(tmpdir(),'petroglyf-relief-rotation.png'),Buffer.from(snap.data,'base64'));
    await setRange('Viewing rotation',0);
    await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
    assert(await ev("document.documentElement.scrollWidth<=390"));
    assert(await ev("document.querySelector('.relief-stage canvas').clientWidth>0&&document.querySelector('.relief-stage canvas').clientHeight>0"));
    await until("document.querySelector('.relief-stage canvas').width<=390&&document.querySelector('.relief-stage').dataset.state==='ready'");
    assert(await ev(fits),'explorer must fit 390x844 without page scroll');
    assert(await ev(caveats),'integrity statements must be visible at 390x844');
    assert(await ev("document.querySelector('.relief-stage canvas').clientHeight>=360"),'mobile relief keeps most of the screen');
    assert.equal(await ev("getComputedStyle(document.querySelector('.relief-sliders')).display"),'none','sliders fold behind the light toggle on phones');
    await ev("document.querySelector('.rx-tune').click()");
    await until("document.querySelector('.rx-tune').getAttribute('aria-expanded')==='true'&&document.querySelector('[aria-label=\"Light elevation\"]').getBoundingClientRect().width>0");
    previous=await canvasData();
    await setRange('Light elevation',30);
    await until("document.querySelector('.relief-stage canvas').toDataURL()!=="+JSON.stringify(previous));
    assert(await ev(fits),'open light panel must not scroll the page');
    await ev("document.querySelector('.rx-tune').click()");
    await until("getComputedStyle(document.querySelector('.relief-sliders')).display==='none'");
    console.log('PASS mobile one-screen layout, visible caveats, folded light and view sliders');
    const oldZoom=await ev("Number(document.querySelector('.relief-stage').dataset.zoom)");
    await ev(`(()=>{const el=document.querySelector('.relief-stage canvas'),r=el.getBoundingClientRect();
      const capture=el.setPointerCapture;el.setPointerCapture=()=>{};
      const cx=r.left+r.width/2,cy=r.top+r.height/2;
      const emit=(type,id,dx)=>el.dispatchEvent(new PointerEvent(type,{bubbles:true,pointerId:id,pointerType:'touch',button:type==='pointermove'?-1:0,buttons:type==='pointerup'?0:1,clientX:cx+dx,clientY:cy}));
      emit('pointerdown',41,-24);emit('pointerdown',42,24);
      emit('pointermove',41,-54);emit('pointermove',42,54);
      emit('pointerup',41,-54);emit('pointerup',42,54);
      el.setPointerCapture=capture;
      return true;
    })()`);
    await until("Number(document.querySelector('.relief-stage').dataset.zoom)>"+(oldZoom*2.1));
    const zoomed=await ev("Number(document.querySelector('.relief-stage').dataset.zoom)");
    assert(Math.abs(zoomed/oldZoom-2.25)<.1);
    await ev("document.querySelector('.relief-controls button[aria-label=\"Fit\"]').click()");
    await until("Number(document.querySelector('.relief-stage').dataset.zoom)===1");
    console.log('PASS mobile two-pointer gesture handler: '+(zoomed/oldZoom).toFixed(2)+'x');
    await send('Emulation.setDeviceMetricsOverride',{width:1366,height:850,deviceScaleFactor:1,mobile:false});
    const view=await ev("document.querySelector('.relief-stage canvas').toDataURL()");
    await ev("document.querySelector('[aria-label=\"Zoom in\"]').click()");
    await until("document.querySelector('.relief-stage canvas').toDataURL()!=="+JSON.stringify(view));
    await ev("(()=>{const b=document.querySelector('[aria-label=\"Zoom in\"]');return new Promise(resolve=>{let n=0;const timer=setInterval(()=>{b.click();if(++n===6){clearInterval(timer);resolve(true)}},70)})})()");
    await until("document.querySelector('.relief-stage')?.dataset.detail==='native-zoom'&&Number(document.querySelector('.relief-stage').dataset.fieldDensity)>2");
    const density=await ev("Number(document.querySelector('.relief-stage').dataset.fieldDensity)");
    const closeup=await send('Page.captureScreenshot',{format:'png'});
    writeFileSync(join(tmpdir(),'petroglyf-relief-detail.png'),Buffer.from(closeup.data,'base64'));
    await ev("document.querySelector('.relief-controls button[aria-label=\"Fit\"]').click()");
    await until("document.querySelector('.relief-stage')?.dataset.detail==='overview'");
    console.log('PASS close-up detail field: '+density.toFixed(2)+'x overview sampling; fit restores overview');
  }
  const handoff=['wikimedia_122019442','shfa_134048','shfa_109847','shfa_133962','unimus:UM:13120486','unimus:UM:13120497','wikimedia_112452596','wikimedia_112452597','shfa_134252','shfa_134308'];
  for(const sid of handoff){
    const source=manifest.sources.find(s=>s.source_id===sid);
    if(!source)continue;
    const v=source.variants.find(v=>v.public);
    assert(v,sid+' missing public candidate');
    await ev("(()=>{const e=document.querySelector('.rx-sources button[data-source='+JSON.stringify("+JSON.stringify(sid)+")+']');e.click();return true})()");
    await until("document.querySelector('.rx').dataset.source==="+JSON.stringify(sid)+"&&document.querySelector('.rx-drawing')?.querySelectorAll('path').length==="+v.element_count+"&&document.querySelector('.relief-stage')?.dataset.state==='ready'");
    assert.equal(await ev("document.querySelector('[aria-label=\"Isolate editable element\"]').options.length"),v.element_count+1,sid);
    assert(await ev("document.querySelector('.rx-actions a[download]').href.endsWith("+JSON.stringify(v.svg_url)+")"));
    const snap=await send('Page.captureScreenshot',{format:'png'});
    writeFileSync(join(tmpdir(),'petroglyf-handoff-'+v.id+'.png'),Buffer.from(snap.data,'base64'));
    if(sid==='shfa_134308'){
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
      await until("document.querySelector('.relief-stage canvas').width<=390");
      assert(await ev("document.documentElement.scrollWidth<=390"));
      const mobile=await send('Page.captureScreenshot',{format:'png'});
      writeFileSync(join(tmpdir(),'petroglyf-handoff-78-2-mobile.png'),Buffer.from(mobile.data,'base64'));
      await send('Emulation.setDeviceMetricsOverride',{width:1366,height:850,deviceScaleFactor:1,mobile:false});
    }
  }
  const bro=manifest.sources.find(s=>s.source_id==='shfa_109847'&&s.variants.some(v=>v.public));
  if(bro){
    await ev("(()=>{const e=document.querySelector('.rx-sources button[data-source=\"shfa_109847\"]');e.click();return true})()");
    await until("document.querySelector('.rx-drawing')?.querySelectorAll('path').length===56&&document.querySelector('.relief-stage')?.dataset.state==='ready'");
    await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
    await until("document.querySelector('.relief-stage canvas').width<=390");
    assert(await ev("document.documentElement.scrollWidth<=390"));
    const snap=await send('Page.captureScreenshot',{format:'png'});
    writeFileSync(join(tmpdir(),'petroglyf-handoff-bro-mobile.png'),Buffer.from(snap.data,'base64'));
    await send('Emulation.setDeviceMetricsOverride',{width:1366,height:850,deviceScaleFactor:1,mobile:false});
  }
  console.log('PASS new source handoff rendering, native region membership, downloads and mobile canvas');
  for(const [sid,id] of [['shfa_110450','19-14'],['wikimedia_122019441','6-8']]){
    const source=manifest.sources.find(s=>s.source_id===sid);
    const v=source?.variants.find(v=>v.id===id);
    if(!v?.reason?.startsWith('Superseded after source review:'))continue;
    assert.equal(v.public,false);
    for(const suffix of ['.svg','.json'])assert.equal((await fetch(new URL('reconstruction-data/'+id+suffix,base))).status,404);
    if(!source.variants.some(x=>x.public))assert.equal(await ev("document.querySelector('.rx-sources button[data-source='+JSON.stringify("+JSON.stringify(sid)+")+']')"),null,'withdrawn source listed');
  }
  const multi=manifest.sources.find(s=>s.variants.filter(v=>v.public).length>1);
  if(multi){
    const [first,second]=multi.variants.filter(v=>v.public);
    await ev("(()=>{document.querySelector('.rx-sources button[data-source='+JSON.stringify("+JSON.stringify(multi.source_id)+")+']').click();return true})()");
    await until("document.querySelector('.rx').dataset.source==="+JSON.stringify(multi.source_id)+"&&document.querySelector('[aria-label=\"Isolate editable element\"]')?.options.length==="+(first.element_count+1));
    assert.equal(await ev("document.querySelectorAll('.rx-variants button').length"),multi.variants.filter(v=>v.public).length);
    await ev("document.querySelector('.rx-variants button[data-variant=\""+second.id+"\"]').click()");
    await until("document.querySelector('[aria-label=\"Isolate editable element\"]')?.options.length==="+(second.element_count+1)+"&&new URLSearchParams(location.search).get('variant')==="+JSON.stringify(second.id)+"&&document.querySelector('.relief-stage')?.dataset.state==='ready'");
    assert(await ev("document.querySelector('.rx-actions a[download]').href.endsWith("+JSON.stringify(second.svg_url)+")"));
    console.log('PASS variant switch keeps its own geometry, download and URL');
  }
  if(extra.length){
    const sample=extra[0];
    await ev("document.querySelector('.rx-sources button[data-source='+JSON.stringify("+JSON.stringify(sample.source_id)+")+']').click()");
    await until("document.querySelector('.rx-drawing')?.querySelectorAll('path').length==="+sample.figure_ids.length+"&&document.querySelector('.rx').dataset.source==="+JSON.stringify(sample.source_id)+"&&document.querySelector('.relief-stage')?.dataset.state==='ready'");
    assert.deepEqual(await ev("Array.from(document.querySelectorAll('.rx-drawing path'),p=>p.id)"),sample.figure_ids);
    assert.equal(await ev("document.querySelector('.rx-count').textContent"),expected.length+' sources');
    assert.equal(await ev("document.querySelector('.rx-nav a').getAttribute('href')"),'/?scene='+encodeURIComponent(sample.id));
    assert(await ev("!!document.querySelector('button[aria-label=\"Download composition SVG\"]')"));
    console.log('PASS catalogue source list, native paths, relief, download control and map link');
  }
  if(unmapped.length){
    const scene=unmapped[0];
    await send('Page.navigate',{url:new URL('reconstructions/?source='+encodeURIComponent(scene.source_id),base).href});
    await until("document.querySelector('main.rx')?.dataset.source==="+JSON.stringify(scene.source_id)+" && document.querySelectorAll('.rx-drawing path').length==="+scene.figure_ids.length);
    assert.equal(await ev("!!document.querySelector('[aria-label=\"Show on map\"]')"),false);
  }
  const restricted=manifest.sources.find(s=>!s.variants.some(v=>v.public));
  if(restricted){
    assert.equal(await ev("document.querySelector('.rx-sources button[data-source='+JSON.stringify("+JSON.stringify(restricted.source_id)+")+']')"),null,'source without published geometry listed');
  }
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  assert(await ev("document.documentElement.scrollWidth<=390"));
  assert.equal(errors.length,0,errors.join('\n'));
  console.log('PASS browser composition, element isolation/export control, restricted-source handling, mobile width');
  const linked=manifest.sources.find(s=>sceneOf[s.source_id]&&s.variants.some(v=>v.public)&&s.source_id!=='wikimedia_122019441');
  if(linked){
    const sid=JSON.stringify(linked.source_id),scene=sceneOf[linked.source_id];
    await ev("history.pushState(null,'','?source='+encodeURIComponent("+sid+"));true");
    await until("document.querySelector('.rx')?.dataset.source==="+sid);
    assert(await ev(fits),'explorer must fit 390x844 after a URL change');
    await ev("document.querySelector('.rx-nav a[aria-label=\"Show on map\"]').click();true");
    await until("location.pathname==='/'&&document.querySelector('#card')?.dataset.scene==="+JSON.stringify(scene));
    await ev("history.back();true");
    await until("location.pathname==='/reconstructions/'&&document.querySelector('.rx')?.dataset.source==="+sid);
    console.log('PASS ?source= drives the explorer; map link opens the composition and back returns without reload');
  }
  const tamper=await send('Page.addScriptToEvaluateOnNewDocument',{source:`{
    const original=window.fetch.bind(window);
    window.fetch=async(...args)=>{
      const response=await original(...args);
      if(!String(args[0]).includes('reconstruction-data/')||!String(args[0]).endsWith('.json')||String(args[0]).endsWith('index.json'))return response;
      const payload=await response.json();
      payload.elements[0].svg=payload.elements[0].svg.replace(/d="/,'d="M0 0 ');
      return new Response(JSON.stringify(payload),{status:200});
    };
  }`});
  await send('Page.navigate',{url:new URL('reconstructions/',base).href});
  await until("document.querySelector('.rx-canvas')?.textContent.includes('Geometry integrity mismatch')");
  assert.equal(await ev("document.querySelector('.rx-drawing')===null"),true);
  const integrityScreenshot=await send('Page.captureScreenshot',{format:'png'});
  writeFileSync(join(tmpdir(),'petroglyf-integrity-hold.png'),Buffer.from(integrityScreenshot.data,'base64'));
  await send('Page.removeScriptToEvaluateOnNewDocument',{identifier:tamper.identifier});
  console.log('PASS changed viewer payload rejected before rendering, even with unchanged element count');
} finally {
  ws?.close();chrome.kill();server?.kill();await sleep(500);try{rmSync(profile,{recursive:true,force:true})}catch{}
}
