import {spawn} from 'node:child_process';
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const sleep=ms=>new Promise(r=>setTimeout(r,ms)),debug=18762;
const profile=mkdtempSync(join(tmpdir(),'petroglyf-qa-'));
const atlasUrl=process.env.ATLAS_URL||'http://127.0.0.1:3000/';
const chrome=spawn(process.env.CHROME_BIN||(process.platform==='win32'?'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe':'chromium'),['--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check','--remote-debugging-port='+debug,'--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
let ws;try{
let pages;for(let i=0;i<60;i++){try{pages=await(await fetch('http://127.0.0.1:'+debug+'/json/list')).json();if(pages.length)break}catch{}await sleep(200)}
assert(pages?.length,'Chrome unavailable');ws=new WebSocket(pages[0].webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
let seq=0;const pending=new Map(),errors=[];
ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}}else if(m.method==='Runtime.exceptionThrown'){errors.push(m.params.exceptionDetails.text+' '+(m.params.exceptionDetails.exception?.description||''))}};
const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;pending.set(id,{resolve,reject});ws.send(JSON.stringify({id,method,params}))});
const ev=async expression=>{const x=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(x.exceptionDetails)throw Error(x.exceptionDetails.exception?.description||x.exceptionDetails.text);return x.result.value};
const until=async (expr,n=100)=>{for(let i=0;i<n;i++){if(await ev(expr))return;await sleep(200)}throw Error('timeout '+expr+' errors='+JSON.stringify(errors))};
await send('Runtime.enable');await send('Page.enable');
await send('Page.addScriptToEvaluateOnNewDocument',{source:"document.addEventListener('load',e=>{if(e.target.tagName==='SCRIPT'&&e.target.src.includes('leaflet.min.js')&&window.L){const p=L.Map.prototype,o=p.addLayer;p.addLayer=function(...a){window.__testMap=this;return o.apply(this,a)}}},true)"});

await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:3,mobile:true});
await send('Emulation.setTouchEmulationEnabled',{enabled:true,maxTouchPoints:5});
await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:'dark'}]});
await send('Page.navigate',{url:atlasUrl});
await until("!!document.querySelector('#boot')?.hidden",150);
assert.equal(await ev("document.querySelector('#map').clientWidth"),390);
assert.equal(await ev("document.querySelector('#map').clientHeight"),844);
const register=await (await fetch(new URL('register.json',atlasUrl))).json();
assert.equal(register.rows.length,new Set(register.rows.map(r=>r[3])).size,'duplicate register IDs');
const setRegister=async mode=>{await ev("document.querySelector('#siteMode').value='"+mode+"';document.querySelector('#siteMode').dispatchEvent(new Event('change'))");await sleep(200)};
for(const mode of [1,2,4,8,15,0,1]){
 await setRegister(mode);
 const actual=await ev("Number(document.querySelector('#siteCount').textContent.replace(/[^0-9]/g,''))");
 assert.equal(actual,register.rows.filter(r=>r[6]&mode).length,'register count for '+mode);
}
console.log('PASS: distinct register categories, all '+register.rows.length+' geolocated records and off switch');

const mapcam=()=>ev("JSON.parse(sessionStorage.getItem('ha.map.camera.v2'))");
const mapBefore=await mapcam();
const touch=(type,points)=>send('Input.dispatchTouchEvent',{type,touchPoints:points.map(([x,y,id])=>({x,y,id,radiusX:4,radiusY:4}))});
await touch('touchStart',[[140,310,1],[250,420,2]]);
for(let i=1;i<=8;i++)await touch('touchMove',[[140-i*5,310-i*5,1],[250+i*5,420+i*5,2]]);
await touch('touchEnd',[]);await sleep(450);
const m=await mapcam();assert(m&&m.zoom>mapBefore.zoom,'map pinch did not zoom');console.log('map pinch camera',m);
await ev("document.querySelector('.pg-bar a[href=\"/view/\"]').click()");
await until("document.body.classList.contains('forms')",180);
const f="document.querySelector('#formsFrame').contentWindow";
await until(f+".document.querySelectorAll('.family').length===5");
assert.equal(await ev(f+".document.querySelector('#grid').clientWidth"),390);
assert.equal(await ev(f+".document.querySelector('#grid').clientHeight"),844-await ev("document.querySelector('.pg-bar').offsetHeight"),'forms fill the screen below the tab row');
const gridcam=()=>ev("JSON.parse(sessionStorage.getItem('ha.grid.camera.v2'))");
const c0=await gridcam();
assert.equal(await ev(f+".document.querySelector('#card')===null"),true,'grid detail overlay must not exist');
await touch('touchStart',[[195,340,1]]);await touch('touchEnd',[]);await sleep(350);
const tapped=await gridcam();
assert.deepEqual(tapped,c0,'single tap must not change grid camera');
console.log('single tap leaves atlas unchanged');

await touch('touchStart',[[150,280,1],[240,380,2]]);
for(let i=1;i<=10;i++)await touch('touchMove',[[150-i*4,280-i*5,1],[240+i*4,380+i*5,2]]);
await touch('touchEnd',[]);await sleep(200);
const c1=await gridcam();assert(c1.z>c0.z,'grid pinch did not zoom');console.log('grid pinch',c0.z,c1.z);
await ev(f+".document.querySelector('[data-f=\"3\"]').click()");
await sleep(300);assert.equal(await ev("document.querySelector('[data-f=\"3\"]').getAttribute('aria-pressed')"),'false');
const c2=await gridcam();
await ev("document.querySelector('.pg-bar a[href=\"/\"]').click()");await until("!document.body.classList.contains('forms')");
const after=await mapcam();assert(Math.abs(after.zoom-m.zoom)<.001&&Math.abs(after.center[0]-m.center[0])<.001&&Math.abs(after.center[1]-m.center[1])<.001,'map camera reset');
await ev("document.querySelector('.pg-bar a[href=\"/view/\"]').click()");await until("document.body.classList.contains('forms')");await sleep(250);
const c3=await gridcam();assert(Math.abs(c2.z-c3.z)<.001&&Math.abs(c2.u-c3.u)<.01&&Math.abs(c2.v-c3.v)<.01,'grid camera reset');
console.log('both camera states retained, filter retained');
const palette=await ev("Array.from({length:5},(_,i)=>getComputedStyle("+f+".document.documentElement).getPropertyValue('--f'+i).trim())");assert.deepEqual(palette,['#a7acb2','#6aa8ff','#3fd0c2','#ff7a55','#f2b632']);console.log('dark palette',palette);
await ev("document.documentElement.dataset.theme='light'");await sleep(150);
assert.deepEqual(await ev("Array.from({length:5},(_,i)=>getComputedStyle("+f+".document.documentElement).getPropertyValue('--f'+i).trim())"),['#6b6f75','#1f5fa8','#0b7f78','#b3361c','#a8740a']);
await ev("document.querySelector('.pg-bar a[href=\"/\"]').click()");await until("!document.body.classList.contains('forms')");
await ev("document.querySelector('#a').value=-4000;document.querySelector('#a').dispatchEvent(new Event('input'))");
await ev("document.querySelector('.pg-bar a[href=\"/view/\"]').click()");await until("document.body.classList.contains('forms')");await sleep(200);
assert.equal(await ev(f+".document.querySelector('#dateFilter').hidden"),false);
for(const width of [320,375,390,430,768]){
 await send('Emulation.setDeviceMetricsOverride',{width,height:844,deviceScaleFactor:3,mobile:true});await sleep(180);
 const bar=await ev("(()=>{const el="+f+".document.querySelector('#filters'),r=el.getBoundingClientRect(),buttons=[...el.children].map(b=>b.getBoundingClientRect());return {count:buttons.length,wrap:buttons.some(b=>Math.abs(b.top-buttons[0].top)>1),overflow:el.scrollWidth-el.clientWidth,clipped:buttons.some(b=>b.left<r.left-1||b.right>r.right+1)}})()");
 console.log('filter row',width,bar);
 assert.equal(bar.count,5);assert.equal(bar.wrap,false);assert(bar.overflow<=1,'filter overflow at '+width);assert.equal(bar.clipped,false);
}
const site=register.rows.find(r=>r[2]==='DK'&&(r[6]&1)&&r[10]==='panel_exact'&&register.rows.filter(a=>a[0]===r[0]&&a[1]===r[1]).length===1);
assert(site,'no individually geolocated Danish carving site');
await ev("document.querySelector('.pg-bar a[href=\"/\"]').click()");
await until("!document.body.classList.contains('forms')");
await ev("document.querySelector('#a').value=-9000;document.querySelector('#a').dispatchEvent(new Event('input'));document.querySelector('#b').value=0;document.querySelector('#b').dispatchEvent(new Event('input'));for(let i=0;i<5;i++){const b=document.querySelector('[data-f='+CSS.escape(String(i))+']');if(b.getAttribute('aria-pressed')==='true')b.click()}");
await setRegister(1);
await ev("window.__testMap.setView("+JSON.stringify(site.slice(0,2))+",16,{animate:false});void 0");
await sleep(250);
const point=await ev("window.__testMap.latLngToContainerPoint("+JSON.stringify(site.slice(0,2))+")");
assert(point.x>=0&&point.x<768&&point.y>=0&&point.y<844,'register marker outside viewport');
await touch('touchStart',[[point.x,point.y,1]]);await touch('touchEnd',[]);await sleep(300);
await until("!document.querySelector('#card').hidden&&document.querySelector('#card').classList.contains('site')",20);
assert.equal(await ev("document.querySelector('#card a').getAttribute('href')"),site[11]);
assert((await ev("document.querySelector('#card').textContent")).includes('Reported panel position'));
await setRegister(0);
assert.equal(await ev("document.querySelector('#card').hidden"),true);
console.log('PASS: Danish register marker at source coordinates, linked record and category deselection');
const figures=await(await fetch(new URL('figures.json',atlasUrl))).json();
const groups=new Map();
for(const r of figures.rows){const key=r[0].toFixed(3)+','+r[1].toFixed(3);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(r)}
const cluster=[...groups.values()].sort((a,b)=>b.length-a.length).find(g=>g[0][0]>54.6&&g[0][0]<71.2&&g.length>100);
assert(cluster,'dense figure cluster unavailable');
await ev("for(let i=0;i<5;i++){const b=document.querySelector('[data-f='+CSS.escape(String(i))+']');if(b.getAttribute('aria-pressed')==='false')b.click()}");
await ev("window.__testMap.setView("+JSON.stringify(cluster[0].slice(0,2))+",15,{animate:false});void 0");
await sleep(300);
const excluded=await(await fetch(new URL('excluded-figures.json',atlasUrl))).json();
const review=await(await fetch(new URL('review-figures.json',atlasUrl))).json();
const junk=figures.motif_classes.indexOf('non_motif_artifact');
const expected=figures.rows.filter(r=>(r[7]!==junk||Object.hasOwn(review,r[17]))&&!Object.hasOwn(excluded,r[17])&&r[14]>=-9000&&r[13]<=0).length;
const layout=()=>ev("Object.values(window.__testMap._layers).find(l=>l._layout?.positions)._layout");
const checkAnchors=async zoom=>{
 await ev("window.__testMap.setView("+JSON.stringify(cluster[0].slice(0,2))+","+zoom+",{animate:false});void 0");await sleep(250);
 const q=await layout(),ids=q.positions.flatMap(p=>p.ids);
 assert.equal(ids.length,expected,'all eligible figures accounted for at zoom '+zoom);
 assert.equal(new Set(ids).size,expected,'duplicate figure membership');
 assert(q.positions.every(p=>p.ids.includes(p.i)),'marker anchor must be a member');
 const anchors=await ev("(()=>{const m=window.__testMap,z=m.getZoom(),l=Object.values(m._layers).find(l=>l._layout?.positions)._layout,coords="+JSON.stringify(figures.rows.map(r=>r.slice(0,2)))+";return l.positions.map(p=>({anchor:m.project(coords[p.i],z),members:p.ids.map(i=>m.project(coords[i],z))}))})()");
 let maxShift=0;
 for(let i=0;i<q.positions.length;i++){
  const p=q.positions[i],a=anchors[i];maxShift=Math.max(maxShift,Math.hypot(p.x-a.anchor.x,p.y-a.anchor.y));
  assert(['mosaic','stack','point'].includes(p.kind),'unknown marker kind '+p.kind);
  assert(a.members.every(v=>Math.abs(v.x-p.x)<p.r+.001&&Math.abs(v.y-p.y)<p.r+.001),'cluster includes a distant source');
  for(let j=0;j<i;j++){const n=q.positions[j];assert(Math.abs(p.x-n.x)>=p.hx+n.hx-1e-6||Math.abs(p.y-n.y)>=p.hy+n.hy-1e-6,'overlapping marker frames')}
 }
 assert(maxShift<1e-6,'artificial geographic displacement');
 const kinds=q.positions.reduce((o,p)=>(o[p.kind]=(o[p.kind]||0)+1,o),{});
 console.log('PASS: zoom',zoom,q.positions.length,'anchored markers',JSON.stringify(kinds)+',',ids.length,'figures, displacement',maxShift,'px');
 return q;
};
for(const z of [4,7,10,13,15,17,19])await checkAnchors(z);
await ev("window.__testMap.fitBounds([[54.6,4.6],[71.2,31.2]],{animate:false});void 0");await sleep(350);
if(process.env.ATLAS_SPACING_SCREENSHOT){const shot=await send('Page.captureScreenshot',{format:'png'});writeFileSync(process.env.ATLAS_SPACING_SCREENSHOT,Buffer.from(shot.data,'base64'))}
const l=await checkAnchors(19),group=l.positions.filter(p=>p.kind==='mosaic'&&p.scenes.filter(Boolean).length>1).sort((a,b)=>b.cs.length-a.cs.length)[0];
assert(group,'no composition sheet at full zoom');
const sceneIndex=await(await fetch(new URL('scenes.json',atlasUrl))).json();
const sceneById=new Map(sceneIndex.scenes.map(s=>[s.id,s]));
const eligible=i=>{const r=figures.rows[i];return (r[7]!==junk||Object.hasOwn(review,r[17]))&&!Object.hasOwn(excluded,r[17])};
const globalCam=await gridcam();
await ev("window.__testMap.setView("+JSON.stringify(figures.rows[group.i].slice(0,2))+",19,{animate:false});void 0");await sleep(250);
const sheet=(await layout()).positions.find(p=>p.loc===group.loc);
const anchor=await ev("window.__testMap.latLngToContainerPoint("+JSON.stringify(figures.rows[group.i].slice(0,2))+")");
// The tile under the sheet's centre (a full sheet is wider than a phone at this zoom).
const row=Math.floor(sheet.rows/2),inRow=Math.min(sheet.cols,sheet.n-row*sheet.cols),shift=(sheet.cols-inRow)*sheet.T/2,col=Math.min(inRow-1,Math.floor((sheet.cols*sheet.T/2-shift)/sheet.T)),k=row*sheet.cols+col;
const tile={x:anchor.x-sheet.cols*sheet.T/2+shift+(col+.5)*sheet.T,y:anchor.y-sheet.rows*sheet.T/2+(row+.5)*sheet.T};
const firstScene=sceneById.get(sheet.scenes[k]);assert(firstScene,'centre tile is not a source composition');
const groupCamera=await mapcam(),groupUrl=await ev("location.href");
await touch('touchStart',[[tile.x,tile.y,1]]);await touch('touchEnd',[]);
await until("!document.querySelector('#card').hidden&&document.querySelector('#card').classList.contains('comp')");
assert.equal(await ev("document.body.classList.contains('forms')"),false,'tile tap switched views');
assert.equal(await ev("location.href"),groupUrl);
assert.deepEqual(await mapcam(),groupCamera,'tile tap moved the camera');
assert.equal(await ev("document.querySelector('#card a[data-nav]').getAttribute('href')"),'/scenes/?scene='+encodeURIComponent(firstScene.id),'composition card opens the tapped composition');
assert.equal(await ev("document.querySelectorAll('#card .fig svg path').length"),firstScene.members.filter(m=>eligible(m[0])).length,'card draws the whole composition');
if(process.env.GROUP_SCREENSHOT){const shot=await send('Page.captureScreenshot',{format:'png'});writeFileSync(process.env.GROUP_SCREENSHOT,Buffer.from(shot.data,'base64'))}
await ev("document.querySelector('#card [data-explore]').click()");
await until("document.body.classList.contains('forms')");
await until(f+".document.querySelector('#status').textContent.includes('forms in group')");
const scopeCount=await ev("Array.from("+f+".document.querySelectorAll('.family small.exact')).reduce((s,e)=>s+Number(e.textContent.replace(/[^0-9]/g,'')),0)");
assert.equal(scopeCount,firstScene.members.filter(m=>eligible(m[0])).length,'scoped forms are exactly the composition');
await ev("document.querySelector('.pg-bar a[href=\"/\"]').click()");await until("!document.body.classList.contains('forms')");
await ev("document.querySelector('.pg-bar a[href=\"/view/\"]').click()");await until("document.body.classList.contains('forms')");await until(f+".document.querySelector('#status').textContent===''");
await sleep(250);
assert.deepEqual(await gridcam(),globalCam,'group exploration overwrote global form camera');
await ev("document.querySelector('.pg-bar a[href=\"/\"]').click()");await until("!document.body.classList.contains('forms')");
await ev("window.__noReload=1;void 0");
await touch('touchStart',[[tile.x,tile.y,1]]);await touch('touchEnd',[]);
await until("!document.querySelector('#card').hidden&&document.querySelector('#card').classList.contains('comp')");
await ev("document.querySelector('#card a[data-nav]').click()");
await until("location.pathname==='/scenes/'&&new URLSearchParams(location.search).get('scene')==="+JSON.stringify(firstScene.id));
assert.equal(await ev("window.__noReload"),1,'scene action reloaded the page');
await ev("document.querySelector('.pg-bar a[href=\"/\"]').click()");await until("location.pathname==='/'&&getComputedStyle(document.querySelector('.pg-atlas')).display!=='none'");
await ev("history.pushState(null,'','/?scene='+encodeURIComponent("+JSON.stringify(firstScene.id)+"));window.petroglyfAtlas.route('map',location.search);void 0");
await until("!document.querySelector('#card').hidden&&document.querySelector('#card a[data-nav]')?.getAttribute('href')==='/scenes/?scene='+encodeURIComponent("+JSON.stringify(firstScene.id)+")&&location.search===''");
await ev("dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))");
console.log('PASS: composition sheets on the map; tile tap stays on the map; card actions open the scene and exactly its forms; ?scene= focuses; both cameras retained');
const single=l.positions.find(p=>p.ids.length===1&&figures.rows[p.i][0]>55&&figures.rows[p.i][0]<71);
assert(single,'no singleton marker');
await ev("window.__testMap.setView("+JSON.stringify(figures.rows[single.i].slice(0,2))+",19,{animate:false});void 0");await sleep(250);
const glyphPoint=await ev("window.__testMap.latLngToContainerPoint("+JSON.stringify(figures.rows[single.i].slice(0,2))+")");
// Tracings load by area: let the pages under this view arrive before comparing pixels.
for(let n=-1,k=0;k<40;k++){const m=await ev("performance.getEntriesByType('resource').filter(e=>/thumbs-/.test(e.name)).length");if(m===n)break;n=m;await sleep(1500)}
await sleep(300);
const beforeCard=await ev("document.querySelector('canvas.glyphs').toDataURL()");
await touch('touchStart',[[glyphPoint.x,glyphPoint.y,1]]);await touch('touchEnd',[]);await sleep(300);
await until("!document.querySelector('#card').hidden&&!!document.querySelector('#card .fig svg')",20);
assert.equal(await ev("document.querySelector('#card [data-step]')===null"),true);
assert.equal(await ev("getComputedStyle(document.querySelector('#card')).backgroundColor"),'rgba(0, 0, 0, 0)');
assert.equal(await ev("document.querySelector('#card [aria-label=Close]')"),null,'cards close by tapping outside, not with a button');
const rect=await ev("(()=>{const r=document.querySelector('#card').getBoundingClientRect();return {left:r.left,top:r.top,width:r.width,height:r.height}})()");
const alpha=()=>ev("(()=>{const c=document.querySelector('canvas.glyphs'),r=c.getBoundingClientRect(),b="+JSON.stringify(rect)+",sx=c.width/r.width,sy=c.height/r.height,x=Math.ceil((b.left-r.left)*sx),y=Math.ceil((b.top-r.top)*sy),w=Math.floor(b.width*sx)-2,h=Math.floor(b.height*sy)-2,d=c.getContext('2d').getImageData(x,y,w,h).data;let n=0;for(let i=3;i<d.length;i+=4)if(d[i])n++;return n})()");
assert.equal(await alpha(),0,'map glyphs overlap transparent card');
if(process.env.ATLAS_SCREENSHOT){const shot=await send('Page.captureScreenshot',{format:'png'});writeFileSync(process.env.ATLAS_SCREENSHOT,Buffer.from(shot.data,'base64'))}
await ev("dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))");
assert.equal(await ev("document.querySelector('canvas.glyphs').toDataURL()"),beforeCard,'closing the detail card must restore the previous map');
console.log('PASS: transparent detail card has no underlying glyphs, no paging controls, glyphs restored on close');

assert.equal(errors.length,0,JSON.stringify(errors));
console.log('PASS: mobile viewport, both pinch gestures, mode swap, camera retention, family filter, palette, time filter');
}catch(e){console.error(e);process.exitCode=1}finally{ws?.close();chrome.kill();await sleep(500);try{rmSync(profile,{recursive:true,force:true})}catch{}}
