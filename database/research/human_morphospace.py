import argparse
import hashlib
import html
import json
import math
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from research.visual_morphology import raster

ROOT = Path.cwd()
CURATED = ROOT/'data/human-morphology-20261201/curated'
PUBLIC = ROOT.parent/'website/public'
RESULT = ROOT/'research/results/human-morphospace-20261202.json'


def describe(mask):
    y,x = np.nonzero(mask)
    if not len(x):
        raise ValueError('empty shape')
    crop = mask[y.min():y.max()+1,x.min():x.max()+1]
    h,w = crop.shape
    area = int(crop.sum())
    reflected = crop[:,::-1]
    symmetry = np.logical_and(crop,reflected).sum()/np.logical_or(crop,reflected).sum()
    padded = np.pad(crop,1)
    n,labels,stats,_ = cv2.connectedComponentsWithStats((~padded).astype(np.uint8),connectivity=4)
    floor = max(4,math.ceil(area*.005))
    holes = sum(1 for k in range(1,n) if k!=labels[0,0] and stats[k,cv2.CC_STAT_AREA]>=floor)
    fill=area/(w*h)
    dice=2*symmetry/(1+symmetry)
    adjusted=(dice-fill)/(1-fill) if fill<1 else 0.0
    return {'fill':round(fill,6),'symmetry':round(float(symmetry),6),'adjusted_symmetry':round(float(adjusted),6),'holes':holes,
            'aspect':round(w/h,6)}


def normalize(mask, size=128):
    y,x = np.nonzero(mask)
    if not len(x):
        raise ValueError('empty shape')
    crop=mask[y.min():y.max()+1,x.min():x.max()+1].astype(np.uint8)*255
    h,w=crop.shape
    scale=(size-12)/max(h,w)
    crop=cv2.resize(crop,(max(1,round(w*scale)),max(1,round(h*scale))),interpolation=cv2.INTER_AREA)
    out=np.zeros((size,size),np.uint8)
    h,w=crop.shape
    y,x=(size-h)//2,(size-w)//2
    out[y:y+h,x:x+w]=crop
    return out


def bins(records, field):
    values=np.array([r[field] for r in records])
    edges=np.quantile(values,[.2,.4,.6,.8])
    return edges.tolist(),np.searchsorted(edges,values,side='right').tolist()


def make_layout(records):
    fe,fb=bins(records,'fill')
    se,sb=bins(records,'adjusted_symmetry')
    cells=[[[] for _ in range(5)] for _ in range(5)]
    for i,(f,s) in enumerate(zip(fb,sb)):
        records[i]['fill_bin']=f
        records[i]['symmetry_bin']=s
        cells[4-s][f].append(i)
    for row in cells:
        for cell in row:
            cell.sort(key=lambda i:(records[i]['holes'],records[i]['fill'],records[i]['adjusted_symmetry'],records[i]['id']))
    assert sum(map(len,[c for row in cells for c in row]))==len(records)
    return fe,se,cells


def read_records():
    index=json.loads((CURATED/'Human petroglyphs - frame index.json').read_bytes())
    a=json.loads((ROOT.parent/'website/atlas/figures.json').read_bytes())
    excluded=set(json.loads((ROOT.parent/'website/atlas/excluded-figures.json').read_bytes()))|set(json.loads((ROOT.parent/'website/atlas/review-figures.json').read_bytes()))
    wanted={r['id'] for r in index}-excluded
    paths={}
    for shard in range((len(a['rows'])+999)//1000):
        rows=a['rows'][shard*1000:(shard+1)*1000]
        if not any(r[17] in wanted for r in rows):
            continue
        thumbs=json.loads((ROOT.parent/f'website/atlas/thumbs-{shard}.json').read_bytes())
        assert len(rows)==len(thumbs)
        paths.update({r[17]:p for r,p in zip(rows,thumbs) if r[17] in wanted})
    records=[]
    masks=[]
    failures=[]
    for r in index:
        id=r['id']
        if id not in paths:continue
        try:
            raw=raster(paths[id],384)>127
            if not raw.any():raise ValueError('empty shape')
            m=normalize(raw,192)
            metrics=describe(m>127)
        except Exception as exc:
            failures.append({'id':id,'error':str(exc)})
            continue
        records.append({'id':id,'site':r.get('site'),'source':r.get('source_id'),'source_sha256':r.get('source_sha256'),
            'source_url':r.get('source_url'),'status':r.get('status'),'motif_class':r.get('motif_class'),**metrics})
        masks.append(m)
    assert len(records)+len(failures)==len(paths)
    assert len({r['id'] for r in records})==len(records)
    return index,records,masks,failures


def render(records,masks,cells,fill_edges,symmetry_edges):
    from PIL import ImageFont
    font=ImageFont.truetype('arial.ttf',16)
    label_font=ImageFont.truetype('arial.ttf',23)
    title_font=ImageFont.truetype('arial.ttf',36)
    tile=100
    ncol=6
    width=5*ncol*tile+170
    row_heights=[max(1,max(math.ceil(len(c)/ncol) for c in row))*tile+42 for row in cells]
    top=112
    height=top+sum(row_heights)+45
    poster=Image.new('RGB',(width,height),'#101010')
    draw=ImageDraw.Draw(poster)
    draw.text((36,18),'Human forms / morphological space',fill='#ededed',font=title_font)
    draw.text((36,67),'open / linear                                      fill of bounding rectangle                                      dense / solid',font=label_font,fill='#aaa')
    for col in range(5):
        left=138+col*ncol*tile
        lo=0 if col==0 else fill_edges[col-1]
        hi=1 if col==4 else fill_edges[col]
        draw.text((left+12,90),f'{lo:.0%} - {hi:.0%}',font=font,fill='#aaa')
    y=top
    for row_index,row in enumerate(cells):
        rh=row_heights[row_index]
        lo=-1 if row_index==4 else symmetry_edges[3-row_index]
        hi=1 if row_index==0 else symmetry_edges[4-row_index]
        draw.text((15,y+17),f'{lo:.0%} to {hi:.0%}',font=font,fill='#aaa')
        for col,cell in enumerate(row):
            x=138+col*ncol*tile
            draw.rectangle((x,y,x+ncol*tile-1,y+rh-1),outline='#353535')
            draw.text((x+7,y+7),str(len(cell)),font=font,fill='#888')
            for j,i in enumerate(cell):
                m=Image.fromarray(masks[i]).resize((94,94),Image.Resampling.LANCZOS)
                poster.paste('#f5f5f5',(x+(j%ncol)*tile+3,y+32+(j//ncol)*tile+3,x+(j%ncol)*tile+97,y+32+(j//ncol)*tile+97),m)
        y+=rh
    draw.text((18,height-33),'Vertical axis: density-adjusted mirror overlap. Original orientation preserved. Quantile bins, not a timeline.',font=font,fill='#aaa')
    poster.save(PUBLIC/'human-morphospace.png')
    sprite_size=96
    cols=24
    sprite=Image.new('L',(cols*sprite_size,math.ceil(len(masks)/cols)*sprite_size),16)
    for i,m in enumerate(masks):
        img=Image.fromarray(m).resize((sprite_size,sprite_size),Image.Resampling.LANCZOS)
        sprite.paste(Image.eval(img,lambda p:16+round(p*229/255)),((i%cols)*sprite_size,(i//cols)*sprite_size))
    sprite.save(PUBLIC/'human-morphospace-glyphs.png',optimize=True)
    data=[]
    for i,r in enumerate(records):
        data.append([i,r['id'],r['fill'],r['symmetry'],r['holes'],r['aspect'],r['fill_bin'],r['symmetry_bin'],r['adjusted_symmetry']])
    encoded=json.dumps(data,separators=(',',':'))
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Petroglyf | Human morphospace</title><style>html{color-scheme:light dark}
body{margin:0;background:light-dark(#f9f8f5,#101010);color:light-dark(#16191b,#eee);font:14px system-ui,sans-serif}main{padding:22px;max-width:1600px;margin:auto}header{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}h1{font-size:25px;font-weight:400;letter-spacing:-.04em;margin:0}a{color:inherit}button{font:inherit;background:none;border:1px solid light-dark(#898989,#555);padding:8px 14px;color:inherit;cursor:pointer}button.active{background:light-dark(#16191b,#eee);color:light-dark(#fff,#111)}.controls{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0 12px}.table{overflow:auto}.matrix{min-width:700px;display:grid;grid-template-columns:65px repeat(5,minmax(120px,1fr));gap:1px;background:light-dark(#d1d1cf,#333);padding:1px}.cell,.axis{background:light-dark(#f9f8f5,#101010);padding:6px}.axis{color:light-dark(#535351,#aaa);font-size:11px}.tilegrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(48px,1fr));gap:3px}.cell .count{color:light-dark(#5e5e5d,#999);font-size:11px;margin:0 0 6px}.glyph{display:block;width:100%;aspect-ratio:1;background-image:url(human-morphospace-glyphs.png);background-repeat:no-repeat;background-size:2400% SPRITEHEIGHT%;border:0;padding:0}.glyph:hover,.glyph:focus-visible{outline:1px solid light-dark(#535351,#aaa)}.all{display:grid;grid-template-columns:repeat(auto-fill,minmax(68px,1fr));gap:5px}footer{color:light-dark(#535351,#aaa);font-size:12px;line-height:1.6;max-width:850px;margin-top:20px}#detail{color:light-dark(#535351,#aaa);min-height:24px;font-size:12px;margin:8px 0}.axis-note{font-size:12px;color:light-dark(#535351,#aaa);margin:6px 0}@media(max-width:600px){main{padding:12px}.all{grid-template-columns:repeat(5,minmax(0,1fr))}}
@media(prefers-color-scheme:light){.glyph{filter:invert(1)}}</style><main><header><h1>Human forms / RECORDCOUNT</h1><a href="human-morphospace.png">Full plate</a></header><div class="controls"><button data-mode="matrix" class="active">Morphospace</button><button data-mode="fill">Linear to solid</button><button data-mode="symmetry">Symmetry</button><button data-mode="holes">Enclosures</button></div><div id="detail" aria-live="polite">Select a form</div><div class="axis-note" id="note">Horizontal: bounding-box fill. Vertical: density-adjusted mirror overlap. Quantile bins.</div><div id="view"></div><footer>Existing visually screened, atlas-linked silhouettes. All shapes normalized in scale without rotation or reflection. Metrics are calculated from derived raster tracings, not physical carvings. Enclosures depend on threshold and preservation. These are morphological arrangements, not historical or genealogical sequences. Supplementary provisional records without an atlas match are excluded.</footer></main><script>
const data=DATA;
const root=document.getElementById('view'),detail=document.getElementById('detail'),note=document.getElementById('note');
const fe=FILLEDGES,se=SYMEDGES,rows=SPRITEROWS;
function glyph(r){const b=document.createElement('button');b.className='glyph';b.style.backgroundPosition=(r[0]%24/23*100)+'% '+(Math.floor(r[0]/24)/(rows-1)*100)+'%';b.title=r[1];b.setAttribute('aria-label',r[1]);b.onclick=()=>{detail.textContent=r[1]+' | fill '+Math.round(r[2]*100)+'% | mirror overlap '+Math.round(r[3]*100)+'% | adjusted overlap '+Math.round(r[8]*100)+'% | enclosures '+r[4]};return b}
const pct=(x)=>Math.round(x*100)+'%';const edges=(e,i,min=0)=>pct(i?e[i-1]:min)+' to '+pct(i<4?e[i]:1);
function render(mode){root.replaceChildren();document.querySelectorAll('[data-mode]').forEach(b=>b.classList.toggle('active',b.dataset.mode===mode));
if(mode==='matrix'){note.textContent='Horizontal: bounding-box fill. Vertical: density-adjusted mirror overlap. Quantile bins.';const wrap=document.createElement('div');wrap.className='table';const grid=document.createElement('div');grid.className='matrix';wrap.append(grid);root.append(wrap);
function axis(t){let x=document.createElement('div');x.className='axis';x.textContent=t;grid.append(x)}
axis('Mirror / fill');for(let f=0;f<5;f++)axis(edges(fe,f));
for(let s=4;s>=0;s--){axis(edges(se,s,-1));for(let f=0;f<5;f++){const a=data.filter(r=>r[6]===f&&r[7]===s).sort((a,b)=>a[4]-b[4]||a[2]-b[2]);let cell=document.createElement('div');cell.className='cell';let count=document.createElement('div');count.className='count';count.textContent=a.length;let g=document.createElement('div');g.className='tilegrid';a.forEach(r=>g.append(glyph(r)));cell.append(count,g);grid.append(cell)}}}
else{const key={fill:2,symmetry:8,holes:4}[mode];note.textContent={fill:'Increasing silhouette occupancy of its tight bounding rectangle.',symmetry:'Increasing density-adjusted reflection overlap.',holes:'Increasing count of retained internal enclosures.'}[mode];const g=document.createElement('div');g.className='all';[...data].sort((a,b)=>a[key]-b[key]||a[2]-b[2]).forEach(r=>g.append(glyph(r)));root.append(g)}}
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>render(b.dataset.mode));render('matrix');
</script></html>'''
    page=page.replace('RECORDCOUNT',str(len(records))).replace('SPRITEHEIGHT',str(math.ceil(len(records)/cols)*100)).replace('SPRITEROWS',str(math.ceil(len(records)/cols))).replace('FILLEDGES',json.dumps(fill_edges)).replace('SYMEDGES',json.dumps(symmetry_edges)).replace('DATA',encoded)
    (PUBLIC/'human-morphospace.html').write_text(page,encoding='utf8')
    return poster.size


def main():
    index,records,masks,failures=read_records()
    fill_edges,symmetry_edges,cells=make_layout(records)
    size=render(records,masks,cells,fill_edges,symmetry_edges)
    count=Counter(r['holes'] for r in records)
    raw_correlation=float(np.corrcoef([r['fill'] for r in records],[r['symmetry'] for r in records])[0,1])
    adjusted_correlation=float(np.corrcoef([r['fill'] for r in records],[r['adjusted_symmetry'] for r in records])[0,1])
    result={'method':'Previously visually screened human-like forms matched by exact ID to current atlas; excluded/review IDs removed. Original orientation; thresholded normalized atlas thumbnails. Fill = foreground/tight bounding rectangle; symmetry = horizontal reflection IoU in tight bounding rectangle; adjusted symmetry = (mirror Dice overlap minus fill)/(1 minus fill), relative to independent random occupancy, not an anatomical symmetry measure; internal enclosures = background components not connected to exterior, area >=0.5% of foreground or 4 pixels. Quantile bins use the displayed cohort. These are descriptive geometry measures, not chronological or cultural evidence.',
            'curated_records':len(index),'displayed':len(records),'omitted_or_unrendered':len(index)-len(records),
            'failed':failures,'fill_edges':fill_edges,'symmetry_edges':symmetry_edges,'matrix_counts':[[len(c) for c in row] for row in cells],
            'fill_raw_overlap_correlation':raw_correlation,'fill_adjusted_overlap_correlation':adjusted_correlation,'enclosure_counts':dict(sorted(count.items())),'poster_size':size,
            'records':records,'artifacts':{name:hashlib.sha256((PUBLIC/name).read_bytes()).hexdigest() for name in ('human-morphospace.html','human-morphospace.png','human-morphospace-glyphs.png')}}
    RESULT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    assert sum(sum(row) for row in result['matrix_counts'])==len(records)
    print(json.dumps({k:v for k,v in result.items() if k not in ('records','method','artifacts')},ensure_ascii=True))
    print('files',[(name,(PUBLIC/name).stat().st_size) for name in result['artifacts']])


if __name__=='__main__':
    main()
