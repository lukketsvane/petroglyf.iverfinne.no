import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { mkdtempSync, rmSync, readFileSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, extname } from 'node:path';
import assert from 'node:assert/strict';

const sleep = ms => new Promise(r => setTimeout(r, ms));
const outDir = join(process.cwd(), 'out');
const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
  '.txt': 'text/plain; charset=utf-8',
};

const server = createServer((req, res) => {
  const urlPath = decodeURIComponent((req.url || '/').split('?')[0]);
  let filePath = join(outDir, urlPath);
  try {
    if (statSync(filePath).isDirectory()) filePath = join(filePath, 'index.html');
  } catch {
    res.writeHead(404); res.end('Not found'); return;
  }
  try {
    const data = readFileSync(filePath);
    res.writeHead(200, { 'Content-Type': MIME[extname(filePath)] || 'application/octet-stream' });
    res.end(data);
  } catch {
    res.writeHead(404); res.end('Not found');
  }
});

await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const port = server.address().port;
const baseUrl = `http://127.0.0.1:${port}/`;

const debugPort = 18765;
const profile = mkdtempSync(join(tmpdir(), 'petroglyf-forms-global-'));
const chrome = spawn(
  process.env.CHROME_BIN || (process.platform === 'win32' ? 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe' : 'chromium'),
  ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--remote-debugging-port=' + debugPort, '--user-data-dir=' + profile, 'about:blank'],
  { stdio: 'ignore' }
);

let ws;
try {
  let pages;
  for (let i = 0; i < 60; i++) {
    try { pages = await (await fetch('http://127.0.0.1:' + debugPort + '/json/list')).json(); if (pages.length) break; } catch {}
    await sleep(200);
  }
  assert(pages?.length, 'Chrome unavailable');
  ws = new WebSocket(pages[0].webSocketDebuggerUrl);
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });

  let seq = 0;
  const pending = new Map();
  const pageErrors = [];
  const consoleErrors = [];
  const failedRequests = [];
  const requests = new Map();

  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id) {
      const p = pending.get(m.id);
      if (p) { pending.delete(m.id); m.error ? p.reject(Error(m.error.message)) : p.resolve(m.result); }
      return;
    }
    if (m.method === 'Runtime.exceptionThrown') {
      pageErrors.push(m.params.exceptionDetails.text + ' ' + (m.params.exceptionDetails.exception?.description || ''));
    } else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
      consoleErrors.push(m.params.args.map(a => a.value ?? a.description ?? '').join(' '));
    } else if (m.method === 'Network.requestWillBeSent') {
      requests.set(m.params.requestId, { url: m.params.request.url, bytes: 0, status: 0 });
    } else if (m.method === 'Network.responseReceived') {
      const r = requests.get(m.params.requestId);
      if (r) {
        r.status = m.params.response.status;
        if (r.status >= 400 && r.url.startsWith(baseUrl)) failedRequests.push(`${r.status} ${r.url}`);
      }
    } else if (m.method === 'Network.loadingFinished') {
      const r = requests.get(m.params.requestId);
      if (r) r.bytes = m.params.encodedDataLength || 0;
    } else if (m.method === 'Network.loadingFailed') {
      const r = requests.get(m.params.requestId);
      if (r && r.url.startsWith(baseUrl) && !m.params.canceled) failedRequests.push(`FAILED ${r.url}: ${m.params.errorText}`);
    }
  };

  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++seq; pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
  const ev = async expression => {
    const x = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (x.exceptionDetails) throw Error(x.exceptionDetails.exception?.description || x.exceptionDetails.text);
    return x.result.value;
  };
  const until = async (expr, n = 120) => {
    for (let i = 0; i < n; i++) { if (await ev(expr)) return; await sleep(200); }
    throw Error('timeout ' + expr + ' pageErrors=' + JSON.stringify(pageErrors) + ' consoleErrors=' + JSON.stringify(consoleErrors));
  };

  await send('Runtime.enable');
  await send('Page.enable');
  await send('Network.enable');
  await send('Page.addScriptToEvaluateOnNewDocument', {
    source: "try{localStorage.setItem('petroglyf.front.v1','closed')}catch{};document.addEventListener('load',e=>{if(e.target.tagName==='SCRIPT'&&e.target.src.includes('leaflet.min.js')&&window.L){const p=L.Map.prototype,o=p.addLayer;p.addLayer=function(...a){window.__testMap=this;return o.apply(this,a)}}},true)"
  });

  // =========================================================================
  // 1. iPHONE MOBILE VIEWPORT (390x844, DPR=3): Forms crash & memory test
  // =========================================================================
  await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 3, mobile: true });
  await send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'dark' }] });
  await send('Page.navigate', { url: baseUrl });
  await until("!!document.querySelector('#boot')?.hidden", 150);
  await until("!!window.__testMap", 50);

  const navigation = await ev("Array.from(document.querySelectorAll('.pg-bar a'),a=>[a.getBoundingClientRect().left,a.getBoundingClientRect().right,a.textContent])");
  assert.equal(navigation.length,8);
  assert(navigation.every(([left,right])=>left >= 0 && right <= 390),'All navigation links must fit the phone screen');
  const placeSearch = async value => ev("(()=>{const input=document.getElementById('placeQuery');input.focus();input.value="+JSON.stringify(value)+";input.dispatchEvent(new Event('input'));return document.getElementById('placeList').innerText})()");
  assert((await placeSearch('')).includes('UK sites and panels'));
  assert((await placeSearch('Bohuslan')).includes('Bohuslän'));
  const registerId = JSON.parse(readFileSync(join(outDir, 'register.json'),'utf8')).rows[0][3];
  assert((await placeSearch(registerId)).includes(registerId));
  await placeSearch('Halden'); // a town leads to the places close to it
  await until("document.getElementById('placeList').innerText.startsWith('Near Halden')", 50);
  assert((await placeSearch('Tanum')).startsWith('Tanum'), 'A place comes before a town that only looks like it');
  await ev("document.getElementById('placeQuery').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))");
  assert(await ev("document.getElementById('placeMenu').hidden"));
  await ev("document.getElementById('placeQuery').value='';document.getElementById('placeQuery').focus();document.getElementById('placeQuery').blur()");

  const reqsBeforeForms = requests.size;
  await ev("document.querySelector('.pg-bar a[href=\"/view/\"]').click()");
  await until("document.body.classList.contains('forms')", 150);
  const f = "document.querySelector('#formsFrame').contentWindow";
  await until(f + ".document.querySelectorAll('.family').length===5", 100);
  await sleep(600);

  const formsMetrics = await ev(`(() => {
    const fw = ${f};
    const cv = fw.document.querySelector('#grid');
    const ctx = cv.getContext('2d');
    const img = ctx.getImageData(0, 0, cv.width, cv.height).data;
    let lit = 0;
    for (let i = 0; i < img.length; i += 16) if (img[i] > 20 || img[i+1] > 20 || img[i+2] > 20) lit++;
    const res = fw.performance.getEntriesByType('resource').map(e => ({ name: e.name, bytes: e.transferSize || e.encodedBodySize || 0 }));
    const panelRect = fw.document.querySelector('#panel').getBoundingClientRect();
    const barRect = document.querySelector('.pg-bar').getBoundingClientRect();
    return {
      canvasW: cv.width,
      canvasH: cv.height,
      canvasPx: cv.width * cv.height,
      canvasCount: fw.document.querySelectorAll('canvas').length,
      domNodes: fw.document.querySelectorAll('*').length,
      litPixels: lit,
      panelH: Math.round(panelRect.height),
      barH: Math.round(barRect.height),
      resources: res,
      thumbsFetched: res.filter(r => /thumbs-\\d+\\.json/.test(r.name)).length,
      figuresFetchedByFrame: res.filter(r => r.name.endsWith('/figures.json')).length,
      frameBytes: res.reduce((s, r) => s + r.bytes, 0),
    };
  })()`);

  console.log('iPhone Forms metrics:', {
    canvas: `${formsMetrics.canvasW}x${formsMetrics.canvasH} (${formsMetrics.canvasPx} px)`,
    canvasCount: formsMetrics.canvasCount,
    domNodes: formsMetrics.domNodes,
    litPixels: formsMetrics.litPixels,
    panelH: formsMetrics.panelH,
    barH: formsMetrics.barH,
    thumbsFetched: formsMetrics.thumbsFetched,
    figuresFetchedByFrame: formsMetrics.figuresFetchedByFrame,
    frameMB: (formsMetrics.frameBytes / 1024 / 1024).toFixed(2) + ' MB',
    newRequests: requests.size - reqsBeforeForms,
  });

  assert(formsMetrics.barH <= 40, `Top bar too tall on mobile: ${formsMetrics.barH}px`);
  assert(formsMetrics.panelH < 92, `Mobile Forms panel too tall: ${formsMetrics.panelH}px`);
  assert.equal(formsMetrics.thumbsFetched, 0, 'Forms must NOT eagerly fetch thumbs-*.json shards on initial mobile open');
  assert.equal(formsMetrics.figuresFetchedByFrame, 0, 'Embedded Forms should reuse parent figures.json without duplicate fetch');
  assert(formsMetrics.canvasPx <= 1_200_000, `Mobile Forms canvas too large: ${formsMetrics.canvasPx} px`);
  assert.equal(formsMetrics.canvasCount, 1, 'Mobile Forms should use only 1 canvas element');
  assert(formsMetrics.domNodes < 200, `Forms DOM node count too large: ${formsMetrics.domNodes}`);
  assert(formsMetrics.litPixels > 50, `Forms canvas appears blank (litPixels=${formsMetrics.litPixels})`);
  assert(formsMetrics.frameBytes < 10 * 1024 * 1024, `Forms initial payload too large: ${formsMetrics.frameBytes} bytes`);

  // =========================================================================
  // 2. GLOBAL WORLD MAP CHECKS (Mobile + Desktop, 5 continents)
  // =========================================================================
  await ev("document.querySelector('.pg-bar a[href=\"/\"]:not(.pg-name)').click()");
  await until("!document.body.classList.contains('forms')", 100);
  await sleep(300);

  const mobileMapPanelH = await ev("Math.round(document.querySelector('#panel').getBoundingClientRect().height)");
  console.log('Mobile Map panel height:', mobileMapPanelH);
  assert(mobileMapPanelH < 90, `Mobile Map panel too tall: ${mobileMapPanelH}px`);

  const mapConfig = await ev(`(() => {
    const m = window.__testMap;
    const b = m.options.maxBounds;
    return {
      minZoom: m.getMinZoom(),
      zoom: m.getZoom(),
      south: b ? (typeof b.getSouth === 'function' ? b.getSouth() : b[0][0]) : -90,
      west: b ? (typeof b.getWest === 'function' ? b.getWest() : b[0][1]) : -180,
      north: b ? (typeof b.getNorth === 'function' ? b.getNorth() : b[1][0]) : 90,
      east: b ? (typeof b.getEast === 'function' ? b.getEast() : b[1][1]) : 180,
    };
  })()`);
  console.log('Map bounds config:', mapConfig);
  assert(mapConfig.minZoom <= 2, `minZoom too restrictive for world map: ${mapConfig.minZoom}`);
  assert(mapConfig.south <= -80 && mapConfig.north >= 80 && mapConfig.west <= -170 && mapConfig.east >= 170, 'Map maxBounds still restricted: ' + JSON.stringify(mapConfig));

  const outline = JSON.parse(readFileSync(join(outDir, 'outline.json'), 'utf8'));
  assert(outline.features.length >= 150, `Expected global outline with >=150 countries, got ${outline.features.length}`);
  const globalSites = JSON.parse(readFileSync(join(outDir, 'global-sites.json'), 'utf8'));
  const globalCountries = new Set(globalSites.rows.map(r => r[2]).filter(Boolean));
  assert(globalSites.rows.length >= 2000 && globalCountries.size >= 35, `Expected >=2000 global sites across >=35 countries, got ${globalSites.rows.length} / ${globalCountries.size}`);
  console.log(`Global data: outline=${outline.features.length} countries, global-sites=${globalSites.rows.length} sites across ${globalCountries.size} countries`);

  // Verify free global pan/zoom to 5 continents without snapping back to Norway/Sweden
  const targets = [
    ['Namibia (Brandberg)', -21.1, 14.55, 7],
    ['Peru (Andes)', -16.22, -72.49, 6],
    ['Australia (Port Hedland)', -20.3107, 118.6017, 7],
    ['Pakistan (Thalpan / Upper Indus)', 35.4267, 74.1153, 8],
    ['Sweden (Tanum)', 58.7017, 11.3418, 8],
  ];
  for (const [label, lat, lng, z] of targets) {
    await ev(`window.__testMap.setView([${lat}, ${lng}], ${z}, {animate: false}); void 0`);
    await sleep(200);
    const c = await ev(`(() => { const p = window.__testMap.getCenter(); return { lat: p.lat, lng: p.lng, z: window.__testMap.getZoom() }; })()`);
    assert(Math.abs(c.lat - lat) < 1 && Math.abs(c.lng - lng) < 1, `Map snapped away from ${label}: got ${JSON.stringify(c)}`);
    console.log(`PASS global pan/zoom: ${label} -> (${c.lat.toFixed(2)}, ${c.lng.toFixed(2)}) z=${c.z}`);
  }

  // Click Brandberg (Namibia) global site and verify site card opens with clean text & vector link
  await ev("window.__testMap.setView([-21.1, 14.55], 8, {animate: false}); void 0");
  await sleep(300);
  const pt = await ev("window.__testMap.latLngToContainerPoint([-21.1, 14.55])");
  const touch = (type, points) => send('Input.dispatchTouchEvent', { type, touchPoints: points.map(([x, y, id]) => ({ x, y, id, radiusX: 4, radiusY: 4 })) });
  await touch('touchStart', [[pt.x, pt.y, 1]]);
  await touch('touchEnd', []);
  await until("!document.querySelector('#card').hidden", 40);
  const cardInfo = await ev("({ info: document.querySelector('#info').textContent, href: document.querySelector('#acts a')?.getAttribute('href') || '' })");
  console.log('Namibia global site card:', cardInfo);
  assert(cardInfo.info.includes('Brandberg') && cardInfo.info.includes('Namibia'), 'Expected Brandberg Namibia site card, got: ' + cardInfo.info);
  assert(cardInfo.href.startsWith('/vectors/?at='), 'Expected a link from the point to just its drawings, got: ' + cardInfo.href);
  assert(!/\b(creative commons|cc by|cc0|licen[cs]e|attribution)\b/i.test(cardInfo.info), 'Policy violation in site card');
  await ev("dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))");

  const drawingRequests = () => [...requests.values()].filter(r => /\/thumbs-\d+\.json$/.test(r.url)).length;
  const beforeSearch = drawingRequests();
  assert((await placeSearch('Vitlycke')).includes('Vitlycke'));
  await ev("for(const key of ['ArrowDown','Enter']) document.getElementById('placeQuery').dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true}))");
  await until(`Array.from(document.querySelectorAll('#card .thumbs canvas')).some(c =>
    c.getContext('2d').getImageData(0,0,c.width,c.height).data.some((v,i)=>i%4===3&&v>0))`, 100);
  assert.equal(drawingRequests(), beforeSearch, 'Previewing a group fetched full drawings');
  assert.equal([...requests.values()].filter(r=>r.url.endsWith('/forms-lite.json')).length, 1, 'The map and Forms must share previews');
  await ev("document.querySelector('#card .thumbs button').click()");
  await until("document.querySelector('#card:not([aria-busy=true]) .fig svg path') !== null", 100);
  assert(drawingRequests() > beforeSearch, 'The selected drawing did not load');
  await ev("document.getElementById('closeCard').click()");
  console.log('PASS: map previews reuse Forms data and selected compositions load full paths');

  // =========================================================================
  // 3. DESKTOP VIEWPORT (1280x800, DPR=2): Forms + World Map sanity check
  // =========================================================================
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 800, deviceScaleFactor: 2, mobile: false });
  await send('Emulation.setTouchEmulationEnabled', { enabled: false });
  await ev("document.querySelector('#fit').click()");
  await sleep(300);
  const worldDesktopZoom = await ev("window.__testMap.getZoom()");
  assert(worldDesktopZoom <= 3.5, `Desktop world fit zoom too tight: ${worldDesktopZoom}`);
  const desktopMapPanelH = await ev("Math.round(document.querySelector('#panel').getBoundingClientRect().height)");
  console.log('Desktop Map panel height:', desktopMapPanelH);
  assert(desktopMapPanelH < 60, `Desktop Map panel too tall: ${desktopMapPanelH}px`);
  await ev("document.querySelector('.pg-bar a[href=\"/view/\"]').click()");
  await until("document.body.classList.contains('forms')", 100);
  await sleep(300);
  const desktopForms = await ev(`(() => { const cv = ${f}.document.querySelector('#grid'); const p = ${f}.document.querySelector('#panel').getBoundingClientRect(); return { w: cv.width, h: cv.height, px: cv.width * cv.height, panelH: Math.round(p.height) }; })()`);
  console.log('Desktop Forms canvas:', desktopForms);
  assert(desktopForms.panelH < 56, `Desktop Forms panel too tall: ${desktopForms.panelH}px`);
  assert(desktopForms.w >= 1280 && desktopForms.px <= 8_000_000, 'Desktop Forms canvas bounds check failed');

  assert.equal(pageErrors.length, 0, 'Page errors: ' + JSON.stringify(pageErrors));
  assert.equal(consoleErrors.length, 0, 'Console errors: ' + JSON.stringify(consoleErrors));
  assert.equal(failedRequests.length, 0, 'Failed requests: ' + JSON.stringify(failedRequests));
  console.log('PASS: ALL iPhone Forms + Global World Map assertions passed with 0 errors!');
} finally {
  ws?.close();
  chrome.kill();
  server.close();
  await sleep(400);
  try { rmSync(profile, { recursive: true, force: true }); } catch {}
}
