// Makes the pictures shown when a page is sent to somebody (public/share/*.jpg): real drawings painted on the stone
// of the front page. Run from website/: node scripts/share-pictures.mjs (needs Playwright, which the site does not).
import {createRequire} from 'node:module';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
const {chromium}=createRequire(import.meta.url)('playwright');

const read=name=>JSON.parse(name.endsWith('.gz')?gunzipSync(readFileSync('public/vector-data/'+name)):readFileSync('public/vector-data/'+name));
const index=read('index.json'),rows=new Map(index.records.map(r=>[r[0],r])),chunks=new Map();
const stone=readFileSync('app/front/stone.webp').toString('base64');
const SHIP='aspeberget-moyano-e48ee18ba5',CREW='aspeberget-moyano-fa9391fb9c',LONG='shfa-121150-c20',PROW='shfa-128416-c54';
const STAG='baikal-okladnikov1974-p157-04',ELK='kalbak-tash-kubarev-w2-p280-02',REIN='naquane-naq1-r7',GOAT='manp3-t054-02';
const WHEEL='hr_68a8103474fd_001',WHEEL2='hr_45d5638a953a_004',FOOT='shfa-122377-c158',HAND='manp1-t010-06';
const WARRIOR='naquane-naq1-g394',TRIPLE='achnabreck-triple-spiral',MAN='aspeberget-moyano-3b6d7eb49e';
const CUP='allen-1879-57-2-1500-2006',RINGS='allen-1879-57-2-1138-868';
// name: [line, drawings as [id, left, top, width, height] on 1200x630]. The line of a guide is the headline of its page.
const pictures={
  home:['Draw something.<br>See where people carved it.',[[SHIP,50,265,520,320],[STAG,600,240,250,350],[WHEEL,865,255,120,120],[MAN,995,340,170,250]]],
  drawings:['Drawings of rock carvings<br>and paintings',[[CREW,50,250,370,340],[ELK,450,240,230,350],[GOAT,715,250,240,170],[HAND,760,440,190,160],[TRIPLE,990,230,170,170],[WARRIOR,1000,415,160,190]]],
  map:['Where people carved<br>and painted on rock',[[PROW,60,300,380,250],[STAG,480,250,230,340],[WARRIOR,740,290,210,300],[TRIPLE,980,300,180,220]]],
  research:['What we have measured<br>in the drawings',[[LONG,60,250,660,120],[PROW,60,390,330,200],[SHIP,430,370,340,230],[CREW,800,240,350,350]]],
  about:['One carving,<br>three drawings',[['shfa-111040-c122',60,250,330,340],['baltzer1911-p070-033',435,250,330,340],['hr_d87e5b3c4aed_005',810,250,330,340]]],
  archaeologists:['A place to look<br>for parallels',[['whitesea-rav1938-pl08-006',50,270,290,300],['aspeberget-moyano-e4f9235561',350,270,290,300],['baikal-okladnikov1974-p137-05',690,270,220,300],['geghama-martirosyan1981-w6-p149-09',930,270,220,300]]],
  museums:['From the rock<br>to the sign',[['hr_ed5d8bca233c_000',50,280,350,300],['hr_6e8606c3d25a_000',430,280,350,300],['hr_f899c0e52d26_000',810,280,340,300]]],
  teachers:['Start the lesson<br>with a ship',[['hr_d3f780c96535_000',50,260,360,320],['hr_520958d1049b_001',430,260,360,320],['aspeberget-moyano-920e2de250',810,260,340,320]]],
  designers:['Ten deer, ten countries,<br>one click',[['unimus-um-13120529-c6',50,250,270,340],['kalbak-tash-kubarev-w2-p304-01',345,250,270,340],['ind93-w1-p143-02',640,250,250,340],['naquane-naq1-d4',915,250,240,340]]],
  data:['Draw twenty ships<br>in twelve lines',[['aspeberget-moyano-0a825b368c',50,262,200,150],['aspeberget-moyano-c0f74ad8cf',275,262,200,150],['aspeberget-moyano-5094adcc3e',500,262,200,150],['aspeberget-moyano-4e2be31c42',725,262,200,150],['aspeberget-moyano-ad6a0662a4',950,262,200,150],['aspeberget-moyano-1a24e53274',50,438,200,150],['aspeberget-moyano-1ced4e3c3c',275,438,200,150],['aspeberget-moyano-8ca40a36b0',500,438,200,150],['aspeberget-moyano-b7673331b9',725,438,200,150],['aspeberget-moyano-99fb651b44',950,438,200,150]]],
  walkers:['What did you see?',[[SHIP,60,240,520,350],[FOOT,640,250,190,330],[CUP,870,250,130,330],[WHEEL2,1010,340,150,150]]],
  communities:['For the communities<br>the carvings belong to',[]]
};
const drawing=([id,x,y,w,h])=>{
  const row=rows.get(id),file=index.chunks[row[3]].file;
  if(!chunks.has(file))chunks.set(file,read(file));
  const [box,d,rule]=chunks.get(file)[id];
  return `<svg viewBox="${[box].flat().join(' ')}" style="left:${x}px;top:${y}px" width="${w}" height="${h}"><path d="${d}" fill-rule="${rule}"/></svg>`;
};
const page=([line,drawings])=>`<body style="margin:0;width:1200px;height:630px;overflow:hidden;position:relative;background:url(data:image/webp;base64,${stone}) 0 0/800px 600px;font-family:Inter,system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;color:#161514">
<style>svg{position:absolute;fill:#ff2c12;mix-blend-mode:multiply}p{position:absolute;left:56px;margin:0;font-weight:650;letter-spacing:-.03em}</style>
<p style="top:30px;font-size:30px">Petroglyf</p><p style="top:${drawings.length?84:240}px;font-size:${drawings.length?60:76}px;line-height:1.1">${line}</p>${drawings.map(drawing).join('')}</body>`;

const out=process.argv[2]??'public/share';
mkdirSync(out,{recursive:true});
const browser=await chromium.launch(),tab=await browser.newPage({viewport:{width:1200,height:630}});
for(const [name,picture] of Object.entries(pictures)){
  await tab.setContent(page(picture));
  // The grain of the stone is what costs bytes: lower the quality until the file is small enough to send.
  let quality=82,jpg;
  do jpg=await tab.screenshot({type:'jpeg',quality}); while(jpg.length>=120000&&(quality-=4)>20);
  writeFileSync(out+'/'+name+'.jpg',jpg);
  console.log(name,jpg.length,quality);
}
await browser.close();
