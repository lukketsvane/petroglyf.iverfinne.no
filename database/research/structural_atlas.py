import hashlib
import html
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from skimage.morphology import skeletonize

ROOT=Path.cwd()
PUBLIC=ROOT.parent/'website/public'
RESULT=ROOT/'research/results/structural-atlas-20261202.json'
GROUPS=['axial','fork','branching','loop','enclosed network','compact or other']
KERNEL=np.ones((3,3),np.uint8)

def raster(path,size,transform=None):
    if not path:return None
    if re.search('[HVhvmlczqastCcSsQqTtAa]',path):
        from svgpathtools import parse_path
        polys=[]
        for sub in parse_path(path).continuous_subpaths():
            points=[]
            for seg in sub:
                k=1 if type(seg).__name__=='Line' else 12
                points.extend((p.real,p.imag) for p in (seg.point(t/k) for t in range(k)))
            if len(points)>=3:polys.append(np.asarray(points))
    else:
        polys=[]
        for sub in path.split('M')[1:]:
            v=np.fromstring(re.sub('[LZ,]',' ',sub),sep=' ')
            if len(v)>=6 and len(v)%2==0:polys.append(v.reshape(-1,2))
    if not polys:return None
    if transform is not None:
        a,b,c,d,e,f=transform
        polys=[p@np.array([[a,b],[c,d]])+np.array([e,f]) for p in polys]
    points=np.concatenate(polys)
    lo=points.min(axis=0);wh=points.max(axis=0)-lo
    if max(wh)<=0:return None
    scale=(size-12)/max(wh)
    off=(size-wh*scale)/2
    p=[np.rint((v-lo)*scale+off).astype(np.int32) for v in polys]
    mask=np.zeros((size,size),np.uint8)
    cv2.fillPoly(mask,p,1)
    return mask

def dominant(mask):
    if mask is None or not mask.any():return None
    n,labels,stats,_=cv2.connectedComponentsWithStats(mask,connectivity=8)
    k=1+np.argmax(stats[1:,cv2.CC_STAT_AREA])
    area=int(stats[k,cv2.CC_STAT_AREA]);total=int(mask.sum())
    x,y,w,h,_=stats[k]
    if area<45 or area/total<.8 or min(w,h)<5 or max(w/h,h/w)>12:return None
    return (labels==k).astype(np.uint8)

def degree(s):
    p=np.pad(s,1)
    n=p[:-2,1:-1];e=p[1:-1,2:];w=p[1:-1,:-2];z=p[2:,1:-1]
    return n+e+w+z+(p[:-2,:-2]&~(n|w))+(p[:-2,2:]&~(n|e))+(p[2:,:-2]&~(z|w))+(p[2:,2:]&~(z|e))

def signature(mask,trim=3):
    s=skeletonize(mask>0).astype(np.uint8)
    for _ in range(trim):
        d=degree(s)
        s=s&~((d==1)&(s>0)).astype(np.uint8)
    d=degree(s)
    endpoints=int(((d==1)&(s>0)).sum())
    junctions=int(cv2.connectedComponents(((d>=3)&(s>0)).astype(np.uint8),connectivity=8)[0]-1)
    inv=1-np.pad(mask,1)
    k,l,stats,_=cv2.connectedComponentsWithStats(inv,connectivity=4)
    exterior=l[0,0];floor=max(4,math.ceil(mask.sum()*.005))
    holes=sum(1 for i in range(1,k) if i!=exterior and stats[i,cv2.CC_STAT_AREA]>=floor)
    if holes>0:g='loop' if junctions==0 else 'enclosed network'
    elif junctions==0 and endpoints==2:g='axial'
    elif junctions==1 and endpoints>=3:g='fork'
    elif junctions>=2 and endpoints>=3:g='branching'
    else:g='compact or other'
    y,x=np.nonzero(mask);fill=float(mask.sum()/((x.max()-x.min()+1)*(y.max()-y.min()+1)))
    return (g,endpoints,junctions,holes,round(fill,4),int(s.sum())),s

def controls():
    a=np.zeros((96,96),np.uint8);cv2.line(a,(25,48),(70,48),1,5)
    line=signature(a)[0]
    b=np.zeros_like(a);cv2.line(b,(48,70),(48,48),1,5);cv2.line(b,(48,48),(25,25),1,5);cv2.line(b,(48,48),(70,25),1,5)
    fork=signature(b)[0]
    c=np.zeros_like(a);cv2.circle(c,(48,48),25,1,5)
    ring=signature(c)[0]
    assert line[0]=='axial' and line[1:3]==(2,0),line
    assert fork[0]=='fork' and fork[1:3]==(3,1),fork
    assert ring[0]=='loop' and ring[3]==1,ring
    return {'line':line,'fork':fork,'ring':ring}

def get_metadata(c):
    cols='f.figure_id,f.motif_family,f.motif_class,f.site,f.country,f.source_archive,f.media_type,f.source_id,f.site_panel_id,a.site_uid,f.dual_trace_qa_status'
    def pack(rows):
        return {r[0]:dict(zip(['id','family','class','site','country','archive','medium','source','panel','site_uid','qa'],r)) for r in rows}
    old=pack(c.execute('SELECT '+cols+' FROM figures f LEFT JOIN figure_audit a USING(figure_id) WHERE NOT EXISTS(SELECT 1 FROM atlas_decisions d WHERE d.figure_id=f.figure_id)'))
    new=pack(c.execute("""SELECT e.element_id,'scene_or_unclassified',e.motif_class,s.site,s.country,s.source_archive,s.media_type,s.source_id,NULL,NULL,'eligible_figma_candidate'
        FROM elements e JOIN ingested_elements i USING(element_id) JOIN source_frames f ON e.frame_id=f.frame_id JOIN sources s USING(source_id) WHERE i.count_status='eligible'"""))
    modern=pack(c.execute('SELECT '+cols+""" FROM figures f JOIN atlas_decisions d USING(figure_id) LEFT JOIN figure_audit a USING(figure_id) WHERE d.decision='exclude' AND d.reason='visible_printed_scale'"""))
    return old,new,modern

def select_examples(records,imgs,skels,atlas_labels):
    results={}
    rng=np.random.default_rng(42)
    for group in GROUPS:
        pool=[i for i,r in enumerate(records) if r['group']==group and r['stable'] and r['index']>=0 and r['label']!='scene_or_unclassified']
        if len(pool)<18:
            pool=[i for i,r in enumerate(records) if r['group']==group and r['stable'] and r['index']>=0]
        # Select across semantic labels and geometric density, with at most one per source.
        picks=[];sources=set()
        for family in ['human','animal','vessel','symbol','scene_or_unclassified']:
            a=[i for i in pool if records[i]['label']==family]
            a.sort(key=lambda i:records[i]['fill'])
            if not a:continue
            for q in [.15,.5,.85]:
                j=round(q*(len(a)-1))
                ix=next((i for i in sorted(a,key=lambda i:abs(records[i]['fill']-records[a[j]]['fill'])) if records[i]['source'] not in sources),None)
                if ix is not None and len(picks)<12:
                    picks.append(ix);sources.add(records[ix]['source'])
        for i in rng.permutation(pool):
            if len(picks)>=12:break
            if records[i]['source'] not in sources:picks.append(int(i));sources.add(records[i]['source'])
        results[group]=picks
    return results

def render(records,imgs,skels,examples):
    font=ImageFont.truetype('arial.ttf',17);title=ImageFont.truetype('arial.ttf',32)
    tile=130;cols=12;w=cols*tile+40;h=85+len(GROUPS)*300+30
    im=Image.new('RGB',(w,h),'#000000');draw=ImageDraw.Draw(im)
    draw.text((20,12),'Structural grammar / persistent skeletons',font=title,fill='#eeeeee')
    draw.text((20,52),'Silhouettes above, medial axes below. Existing traced forms; no synthetic motifs.',font=font,fill='#aaaaaa')
    for g,group in enumerate(GROUPS):
        y=85+g*300
        draw.text((20,y+1),group,font=font,fill='#aaaaaa')
        for j,i in enumerate(examples[group]):
            x=20+j*tile;m=imgs[i];s=skels[i]
            base=Image.fromarray(m*255).resize((120,120),Image.Resampling.LANCZOS)
            im.paste('#ffffff',(x,y+25,x+120,y+145),base)
            aa=np.zeros((128,128,3),np.uint8)
            aa[m>0]=[32,32,32]
            aa[cv2.dilate(s,np.ones((2,2),np.uint8))>0]=[235,235,235]
            im.paste(Image.fromarray(aa).resize((120,120),Image.Resampling.LANCZOS),(x,y+150))
            draw.text((x+3,y+274),f'{records[i]["endpoints"]} / {records[i]["junctions"]} / {records[i]["holes"]}',fill='#999999',font=font)
        draw.line((20,y+298,w-20,y+298),fill='#333333')
    im.save(PUBLIC/'structural-atlas.png')
    return im

def main():
    cv2.setNumThreads(2)
    checks=controls();print('synthetic controls',checks,flush=True)
    c=sqlite3.connect((ROOT/'data/catalog.sqlite3').resolve().as_uri()+'?mode=ro',uri=True);c.execute('BEGIN')
    old,new,modern=get_metadata(c);meta=old|new
    prov=dict(c.execute('SELECT key,value FROM provenance'))
    a=json.loads((ROOT.parent/'website/atlas/figures.json').read_bytes())
    idcol=a['fields'].index('id');familycol=a['fields'].index('family');clscol=a['fields'].index('motif_class')
    labels=a['families'];classes=a['motif_classes']
    records=[];imgs=[];skels=[];controls_data=[];seen=set();failed=[];geometry_rejected=0;warn=0
    def add(id,path,index=-1,label=None,cls=None,transform=None,control=False):
        nonlocal geometry_rejected,warn
        if not control:seen.add(id)
        rec=(modern if control else meta)[id]
        if not control and (rec['qa'] in ('disagreement_major','disagreement_moderate') or cls in ('fragment_unreadable','non_motif_artifact')):
            warn+=1;return
        try:
            m=dominant(raster(path,128,transform))
            if m is None:
                if not control:geometry_rejected+=1
                return
            small=dominant(cv2.resize(m,(96,96),interpolation=cv2.INTER_NEAREST))
            thick=dominant(cv2.dilate(m,KERNEL))
            if small is None or thick is None:
                if not control:geometry_rejected+=1
                return
            q,s=signature(m,4);b,_=signature(small,3);t,_=signature(thick,4)
            g,ep,j,h,fill,length=q
            stable=g==b[0]==t[0]
            row=dict(rec,index=index,label=label or rec['family'],group=g,stable=bool(stable),low_group=b[0],thick_group=t[0],endpoints=ep,junctions=j,holes=h,fill=fill,skeleton_length=length)
        except Exception as exc:
            if not control:failed.append((id,str(exc)[:120]))
            return
        if control:controls_data.append(row)
        else:
            records.append(row);imgs.append(m);skels.append(s)
    for shard in range((len(a['rows'])+999)//1000):
        rows=a['rows'][shard*1000:(shard+1)*1000];paths=json.loads((ROOT.parent/f'website/atlas/thumbs-{shard}.json').read_bytes())
        assert len(rows)==len(paths)
        for j,(r,path) in enumerate(zip(rows,paths)):
            id=r[idcol]
            if id in meta and id not in seen:add(id,path,shard*1000+j,labels[r[familycol]],classes[r[clscol]])
            elif id in modern:add(id,path,control=True)
        if shard%5==0:print('shard',shard,'screened',len(records),'controls',len(controls_data),flush=True)
    missing_old=set(old)-seen;missing_new=set(new)-seen
    for id,path in c.execute('SELECT figure_id,svg_figures_d FROM figures'):
        if id in missing_old:add(id,path)
    for r in c.execute("SELECT e.element_id,e.path_d,e.a,e.b,e.c,e.d,e.e,e.f FROM elements e JOIN ingested_elements i USING(element_id) WHERE i.count_status='eligible'"):
        if r[0] in missing_new:add(r[0],r[1],transform=r[2:])
    assert len(seen)==len(meta)
    assert len(records)+geometry_rejected+warn+len(failed)==len(meta)
    print('all',len(meta),'screened',len(records),'stable',sum(r['stable'] for r in records),'failed',len(failed),'missing thumbnails',len(missing_old)+len(missing_new),flush=True)
    examples=select_examples(records,imgs,skels,labels)
    render(records,imgs,skels,examples)
    # Same source controls for structural composition, not a causal test.
    from statistics import mean
    source_groups=defaultdict(list);control_groups=defaultdict(list)
    for r in records:
        if r['archive']=='shfa' and r['medium']=='bw_tracing' and r['label']=='vessel':source_groups[r['source']].append(r)
    for r in controls_data:
        if r['archive']=='shfa' and r['medium']=='bw_tracing':control_groups[r['source']].append(r)
    shared=sorted(k for k in source_groups.keys()&control_groups.keys() if len(source_groups[k])>=2)
    def rate(groups,key):
        return mean(sum(key(r) for r in groups[s])/len(groups[s]) for s in shared) if shared else None
    comparison={'sources':len(shared),'vessel_records':sum(len(source_groups[s]) for s in shared),'scale_records':sum(len(control_groups[s]) for s in shared),
        'vessel_stable_branching_rate':rate(source_groups,lambda r:r['stable'] and r['group'] in ('fork','branching','enclosed network')),
        'scale_stable_branching_rate':rate(control_groups,lambda r:r['stable'] and r['group'] in ('fork','branching','enclosed network'))}
    def summary(v):
        return {'records':len(v),'stable':sum(r['stable'] for r in v),'stable_groups':dict(Counter(r['group'] for r in v if r['stable']))}
    sums={label:summary([r for r in records if r['label']==label]) for label in labels}
    # Compact public index references only already published atlas thumbnails.
    visible=[r for r in records if r['index']>=0]
    idx=[[r['index'],r['id'],labels.index(r['label']) if r['label'] in labels else 0,GROUPS.index(r['group']),int(r['stable']),r['endpoints'],r['junctions'],r['holes'],r['fill']] for r in visible]
    (PUBLIC/'structural-atlas-index.json').write_text(json.dumps({'groups':GROUPS,'families':labels,'rows':idx},separators=(',',':')),encoding='utf8')
    page='''<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Petroglyf | Structural atlas</title><style>html{color-scheme:light dark}body{background:light-dark(#f9f8f5,#000);color:light-dark(#16191b,#eee);margin:0;font:14px system-ui,sans-serif}main{max-width:1600px;margin:auto;padding:18px}header{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}h1{font-size:26px;letter-spacing:-.04em;font-weight:400;margin:0}a{color:light-dark(#16191b,#eee)}.controls{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0 12px}button,select{background:light-dark(#fff,#111);color:light-dark(#16191b,#eee);border:1px solid light-dark(#898989,#555);padding:7px;font:inherit}button:disabled{opacity:.4}#grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(95px,1fr));gap:4px}.glyph{aspect-ratio:1;border:0;background:none;padding:0}.glyph:hover,.glyph:focus-visible{outline:1px solid light-dark(#555,#999)}.glyph svg{width:100%;height:100%;display:block}#detail,#count,footer{font-size:12px;color:light-dark(#535351,#aaa);margin:10px 0}footer{line-height:1.5;max-width:850px}@media(max-width:600px){#grid{grid-template-columns:repeat(4,minmax(0,1fr))}}</style><main><header><h1>Structural atlas</h1><nav><a href="structural-atlas.png">Skeleton plate</a> &nbsp; <a href="structural-lexicon.png">321 forms</a></nav></header><div class=controls><select id=group aria-label="Structure"><option value="-1">All structures</option></select><select id=family aria-label="Motif family"><option value="-1">All motifs</option></select><select id=stability aria-label="Stability"><option value="1">Persistent only</option><option value="-1">All screened</option><option value="0">Unstable only</option></select><select id=sort aria-label="Sort"><option value="0">Structure</option><option value="5">Endpoints</option><option value="6">Junctions</option><option value="7">Enclosures</option><option value="8">Fill</option></select><button id=prev>Previous</button><button id=next>Next</button></div><div id=count>Loading</div><div id=detail aria-live=polite>Select a form</div><div id=grid></div><footer>Medial axes computed from normalized traced silhouettes. Dominant connected component; endpoint pruning; grouped junction pixels. Persistent means the structural category agrees at 96 and 128 pixels and under a one-pixel dilation. Not a claim about carving technique, meaning or historical ancestry. Provisional labels, residual annotations, fragments and documentation bias remain.</footer></main><script>
const $=id=>document.getElementById(id),cache=new Map(),N=144;let model,page=0,version=0;
const getShard=n=>{if(!cache.has(n))cache.set(n,fetch('/thumbs-'+n+'.json').then(r=>{if(!r.ok)throw Error('thumbnail '+n);return r.json()}));return cache.get(n)};
function options(id,items){items.forEach((s,i)=>{let o=document.createElement('option');o.value=i;o.textContent=s.replaceAll('_',' ');$(id).append(o)})}
async function render(){const v=++version,g=+$('group').value,f=+$('family').value,t=+$('stability').value,s=+$('sort').value;let rows=model.rows.filter(r=>(g<0||r[3]===g)&&(f<0||r[2]===f)&&(t<0||r[4]===t));rows.sort((a,b)=>(s===0?a[3]-b[3]||a[6]-b[6]||a[5]-b[5]:a[s]-b[s])||a[0]-b[0]);page=Math.max(0,Math.min(page,Math.ceil(rows.length/N)-1));let part=rows.slice(page*N,(page+1)*N);$('count').textContent=rows.length.toLocaleString()+' forms / '+(page+1)+' of '+Math.max(1,Math.ceil(rows.length/N));$('prev').disabled=page===0;$('next').disabled=(page+1)*N>=rows.length;$('grid').replaceChildren();try{await Promise.all([...new Set(part.map(r=>Math.floor(r[0]/1000)))].map(getShard));if(v!==version)return;for(let r of part){const list=await getShard(Math.floor(r[0]/1000));if(v!==version)return;let b=document.createElement('button');b.className='glyph';b.title=r[1];b.setAttribute('aria-label',r[1]);let svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 100 100');let p=document.createElementNS('http://www.w3.org/2000/svg','path');p.setAttribute('d',list[r[0]%1000]);p.setAttribute('fill','currentColor');p.setAttribute('fill-rule','evenodd');svg.append(p);b.append(svg);b.onclick=()=>$('detail').textContent=r[1]+' / '+model.groups[r[3]]+' / '+r[5]+' endpoints, '+r[6]+' junctions, '+r[7]+' enclosed regions';$('grid').append(b)}}catch(e){$('count').textContent='Thumbnail loading failed: '+e.message}}
Promise.all([fetch('structural-atlas-index.json').then(r=>r.json()),fetch('/figures.json').then(r=>r.json())]).then(([m,a])=>{const idcol=a.fields.indexOf('id'),ids=new Map(a.rows.map((r,i)=>[r[idcol],i]));m.rows=m.rows.filter(r=>ids.has(r[1])).map(r=>[ids.get(r[1]),...r.slice(1)]);model=m;options('group',m.groups);options('family',m.families);for(let id of ['group','family','stability','sort'])$(id).onchange=()=>{page=0;render()};$('prev').onclick=()=>{page--;render()};$('next').onclick=()=>{page++;render()};render()}).catch(e=>$('count').textContent=e.message)
</script></html>'''
    (PUBLIC/'structural-atlas.html').write_text(page,encoding='utf8')
    result={'source_commit':json.loads(prov['source_commit']),'provenance_sha256':hashlib.sha256(json.dumps(prov,sort_keys=True).encode()).hexdigest(),
        'method':'Analyze dominant connected ink component (>=80% of ink), minimum area 45px, minimum side 5px, max aspect 12; omit explicit atlas decisions, warnings and major/moderate trace disagreements. Normalize original orientation. Skeletonize by Zhang-Suen thinning, trim endpoints four times at 128px and three times at 96px, suppress corner diagonals already linked orthogonally, group adjacent junction pixels. Enclosures >=0.5% of ink area or 4px. Compare categorical structure at 128px, downsampled 96px and 128px dilated one pixel. Sensitivity measures algorithmic representation, not ancient morphology. Fallback local vectors analyzed but not displayed in public index.',
        'catalogue':len(meta),'old':len(old),'new':len(new),'missing_atlas':len(missing_old)+len(missing_new),'geometry_rejected':geometry_rejected,'warning_excluded':warn,'failures':failed,
        'overall':summary(records),'by_family':sums,'published_screened':len(visible),'published_stable':sum(r['stable'] for r in visible),
        'synthetic_controls':checks,'modern_scale_control':comparison,'examples':{k:[{q:records[i][q] for q in ('id','source','site','label','endpoints','junctions','holes','fill')} for i in v] for k,v in examples.items()},
        'artifacts':{name:hashlib.sha256((PUBLIC/name).read_bytes()).hexdigest() for name in ('structural-atlas.png','structural-atlas.html','structural-atlas-index.json')}}
    RESULT.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    assert len(idx)==len({r[1] for r in idx})
    print('RESULT',json.dumps({k:v for k,v in result.items() if k not in ('method','examples','failures','artifacts')}),flush=True)
    print('files',[(x,(PUBLIC/x).stat().st_size) for x in result['artifacts']],flush=True)

if __name__=='__main__':main()
