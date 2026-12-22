import hashlib
import html
import json
import math
import sqlite3
from collections import Counter, defaultdict, deque
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial.distance import cdist

from research.human_morphospace import read_records, describe, normalize

ROOT=Path.cwd()
PUBLIC=ROOT.parent/'website/public'
RESULT=ROOT/'research/results/human-pathways-20261202.json'

def distances(masks, records, size):
    arr=np.array([cv2.resize(m,(size,size),interpolation=cv2.INTER_AREA)>127 for m in masks]).reshape(len(masks),-1)
    d=cdist(arr,arr,'jaccard')
    d[np.isnan(d)]=1
    d[np.diag_indices(len(d))]=0
    return d

def bottleneck_path(d, allowed, start, end):
    valid=np.asarray(sorted(set(allowed)|{start,end}),dtype=int)
    a=d[np.ix_(valid,valid)]
    s=int(np.flatnonzero(valid==start)[0]); t=int(np.flatnonzero(valid==end)[0])
    n=len(valid)
    best=np.full(n,np.inf); best[s]=0
    done=np.zeros(n,bool)
    for _ in range(n):
        j=int(np.argmin(np.where(done,np.inf,best)))
        if not np.isfinite(best[j]):return None
        if j==t:break
        done[j]=True
        best=np.minimum(best,np.maximum(best[j],a[j]))
    threshold=best[t]
    if not np.isfinite(threshold):return None
    # Fewest steps at the minimum bottleneck; ties favor lower total distance.
    queue=deque([s]); hops=np.full(n,n+1); hops[s]=0
    parent=np.full(n,-1); cumulative=np.full(n,np.inf); cumulative[s]=0
    while queue:
        i=queue.popleft()
        for j in np.flatnonzero(a[i]<=threshold+1e-10):
            if j==i:continue
            cost=cumulative[i]+a[i,j]
            if hops[j]>hops[i]+1:
                hops[j]=hops[i]+1;parent[j]=i;cumulative[j]=cost;queue.append(j)
            elif hops[j]==hops[i]+1 and cost<cumulative[j]-1e-12:
                parent[j]=i;cumulative[j]=cost
    if parent[t]<0:return None
    path=[t]
    while path[-1]!=s:path.append(int(parent[path[-1]]))
    route=valid[path[::-1]].tolist()
    assert len(route)==len(set(route))
    edges=[float(d[i,j]) for i,j in zip(route,route[1:])]
    assert max(edges)<=threshold+1e-9
    return {'route':route,'bottleneck':float(max(edges)),'steps':len(edges),'total_distance':float(sum(edges)),'edges':edges}

def choose_endpoints(records, masks, seed=20261202):
    f=np.array([r['fill'] for r in records]); ar=np.log([r['aspect'] for r in records])
    lo,hi=np.quantile(f,[.2,.8])
    low=np.flatnonzero(f<=lo); high=np.flatnonzero(f>=hi)
    rng=np.random.default_rng(seed)
    used=set();pairs=[]
    for i in rng.permutation(low):
        if records[i]['site_uid'] in used:continue
        options=[j for j in high if records[j]['site_uid'] not in used and records[j]['site_uid']!=records[i]['site_uid'] and records[j]['source']!=records[i]['source'] and records[j]['source_sha256']!=records[i]['source_sha256'] and abs(ar[i]-ar[j])<=math.log(1.3)]
        if not options:continue
        j=int(rng.choice(options));i=int(i)
        pairs.append((i,j));used.update([records[i]['site_uid'],records[j]['site_uid']])
        if len(pairs)==24:break
    return pairs,[float(lo),float(hi)]

def main():
    _,records,masks,failed=read_records()
    c=sqlite3.connect((ROOT/'data/catalog.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)
    meta={r[0]:r[1:] for r in c.execute("""SELECT f.figure_id,a.site_uid,f.site_panel_id,f.source_archive,f.media_type,f.country,f.core_region,f.date_from_year,f.date_to_year,f.dual_trace_qa_status,f.source_id
    FROM figures f JOIN figure_audit a USING(figure_id) WHERE NOT EXISTS(SELECT 1 FROM atlas_decisions d WHERE d.figure_id=f.figure_id)""")}
    prov=dict(c.execute('SELECT key,value FROM provenance'))
    selected=[]; shape_masks=[]; robust_excluded=0
    for r,m in zip(records,masks):
        x=meta.get(r['id'])
        if not x or not x[0] or not x[1] or x[2:8]!=('shfa','bw_tracing','SE','bohuslan_tanum',-1300,-1100) or x[8] in ('disagreement_major','disagreement_moderate'):continue
        # Require stable enclosure presence under one-pixel opening and closing at 128px.
        a=cv2.resize(m,(128,128),interpolation=cv2.INTER_AREA)>127
        if not a.any():continue
        k=np.ones((3,3),np.uint8)
        states=[describe(v>0)['holes']>0 for v in [a.astype(np.uint8),cv2.morphologyEx(a.astype(np.uint8),cv2.MORPH_OPEN,k),cv2.morphologyEx(a.astype(np.uint8),cv2.MORPH_CLOSE,k)] if v.any()]
        if len(states)!=3 or len(set(states))!=1:
            robust_excluded+=1;continue
        r=dict(r,site_uid=x[0],panel=x[1],source=x[9],stable_enclosure=bool(states[0]))
        selected.append(r);shape_masks.append(m)
    # Deduplicate identical 128px silhouettes, deterministically by ID.
    unique=[]; seen=set()
    for i in sorted(range(len(selected)),key=lambda j:selected[j]['id']):
        m=cv2.resize(shape_masks[i],(128,128),interpolation=cv2.INTER_AREA)>127
        h=hashlib.sha256(np.packbits(m).tobytes()).hexdigest()
        if h not in seen:unique.append(i);seen.add(h)
    duplicates=len(selected)-len(unique)
    records=[selected[i] for i in unique];masks=[shape_masks[i] for i in unique]
    assert len(records)>80
    pairs,edges=choose_endpoints(records,masks)
    endpoint_sites={records[i]['site_uid'] for pair in pairs for i in pair}
    endpoint_sources={records[i]['source_sha256'] for pair in pairs for i in pair}
    # Split intermediate sites into disjoint pools. Sources linked to more than one site are excluded.
    source_sites=defaultdict(set)
    for r in records:source_sites[r['source_sha256']].add(r['site_uid'])
    sites=sorted({r['site_uid'] for r in records}-endpoint_sites)
    rng=np.random.default_rng(20261203)
    sites=list(rng.permutation(sites));split=len(sites)//2
    pool_sites=[set(sites[:split]),set(sites[split:])]
    pools=[[i for i,r in enumerate(records) if r['site_uid'] in s and r['source_sha256'] not in endpoint_sources and len(source_sites[r['source_sha256']])==1] for s in pool_sites]
    assert set(records[i]['site_uid'] for i in pools[0]).isdisjoint(records[i]['site_uid'] for i in pools[1])
    assert set(records[i]['source_sha256'] for i in pools[0]).isdisjoint(records[i]['source_sha256'] for i in pools[1])
    out=[]
    for size in (64,128):
        raw=distances(masks,records,size)
        d=raw.copy()
        for i,r in enumerate(records):
            for j in range(i):
                q=records[j]
                if r['site_uid']==q['site_uid'] or r['source_sha256']==q['source_sha256'] or r['source']==q['source'] or r['panel']==q['panel']:
                    d[i,j]=d[j,i]=np.inf
        for n,(i,j) in enumerate(pairs):
            routes=[bottleneck_path(d,p,i,j) for p in pools]
            assert all(r is not None for r in routes)
            if size==64:out.append({'pair':n+1,'start':i,'end':j,'direct':{},'routes':{}})
            out[n]['direct'][str(size)]=float(raw[i,j])
            out[n]['routes'][str(size)]=routes
            for r,p in zip(routes,pools):
                assert set(r['route'][1:-1]).issubset(set(p))
                assert all(records[a]['site_uid']!=records[b]['site_uid'] for a,b in zip(r['route'],r['route'][1:]))
    for row in out:
        row['reduction_both_64']=1-max(r['bottleneck'] for r in row['routes']['64'])/row['direct']['64'] if row['direct']['64'] else 0
        row['reduction_both_128']=1-max(r['bottleneck'] for r in row['routes']['128'])/row['direct']['128'] if row['direct']['128'] else 0
    # Prespecified display: first six endpoint pairs, regardless of quality of paths.
    display=out[:6]
    summaries={}
    for size in ('64','128'):
        reductions=[1-max(q['bottleneck'] for q in r['routes'][size])/r['direct'][size] for r in out if r['direct'][size]>0]
        summaries[size]={'pairs':len(out),'median_reduction_both_pools':float(np.median(reductions)),'pairs_with_20pct_both':sum(v>=.2 for v in reductions),
                         'median_steps_by_pool':[float(np.median([r['routes'][size][p]['steps'] for r in out])) for p in range(2)]}
    # Full visual sequence with actual archived shapes only.
    font=ImageFont.truetype('arial.ttf',17);title=ImageFont.truetype('arial.ttf',30)
    tile=130;left=95;maxlen=max(len(r['route']) for v in display for r in v['routes']['128'])
    w=left+maxlen*tile+30;h=65+len(display)*2*tile+40
    im=Image.new('RGB',(w,h),'#101010');draw=ImageDraw.Draw(im)
    draw.text((24,14),'Two routes between forms',font=title,fill='#eee')
    for pairidx,v in enumerate(display):
        for pidx,route in enumerate(v['routes']['128']):
            y=65+(pairidx*2+pidx)*tile
            draw.text((22,y+40),f'{pairidx+1:02d} / {"A" if pidx==0 else "B"}',font=font,fill='#aaa')
            for j,i in enumerate(route['route']):
                x=left+j*tile
                mask=Image.fromarray(masks[i]).resize((110,110),Image.Resampling.LANCZOS)
                im.paste('#f5f5f5',(x,y+5,x+110,y+115),mask)
                if j+1<len(route['route']):
                    draw.text((x+109,y+53),'>',font=font,fill='#666')
            draw.line((left,y+tile-1,w-20,y+tile-1),fill='#272727')
    im.save(PUBLIC/'human-pathways.png')
    style='html{color-scheme:light dark}body{background:light-dark(#f9f8f5,#101010);color:light-dark(#16191b,#eee);font:14px system-ui;margin:0}main{max-width:1400px;margin:auto;padding:24px}h1{font-size:26px;font-weight:400;letter-spacing:-.04em}p,small{color:light-dark(#535351,#aaa);line-height:1.5}section{border-top:1px solid light-dark(#c8c8c7,#444);margin:20px 0;padding:12px 0}.row{display:flex;align-items:center;gap:8px;overflow-x:auto}.tile{flex:0 0 100px;text-align:center}.tile img{width:100px;height:100px;display:block}.arrow{color:light-dark(#555,#999)}.tag{min-width:25px;color:light-dark(#535351,#aaa)}a{color:inherit}header{display:flex;flex-wrap:wrap;gap:16px;align-items:center;justify-content:space-between}@media(prefers-color-scheme:light){img{filter:invert(1)}}'
    # Store only the necessary displayed traced pixels as transparent PNG data URIs.
    import base64,io
    thumbs={}
    for v in out:
        for r in v['routes']['128']:
            for i in r['route']:
                if i in thumbs:continue
                m=Image.fromarray(masks[i]).resize((120,120),Image.Resampling.LANCZOS)
                b=Image.new('L',m.size,16);b.paste(245,(0,0),m)
                q=io.BytesIO();b.save(q,format='PNG',optimize=True)
                thumbs[i]='data:image/png;base64,'+base64.b64encode(q.getvalue()).decode()
    p=['<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Petroglyf | Form pathways</title><style>'+style+'</style><main><header><h1>Form pathways</h1><a href="human-pathways.png">Visual plate</a></header><p>Two independently sampled groups of sites, the same endpoints. Every intermediate is an existing silhouette. Routes minimize the largest Jaccard distance between adjacent shapes; no rotation or synthetic intermediates. Not a chronology.</p>']
    for v in out:
        p.append(f'<section><small>{v["pair"]:02d} / direct distance {v["direct"]["128"]:.2f}</small>')
        for idx,r in enumerate(v['routes']['128']):
            p.append(f'<div class=row><div class=tag>{"A" if idx==0 else "B"}</div>')
            for j,i in enumerate(r['route']):
                q=records[i]
                if j:p.append('<span class=arrow>?</span>')
                p.append('<div class=tile><img src="'+thumbs[i]+'" alt="Archived traced human form" title="'+html.escape(q['id'],quote=True)+'"></div>')
            p.append('</div><small>Largest step '+f'{r["bottleneck"]:.2f}'+'</small>')
        p.append('</section>')
    p.append('<p>Controlled corpus: Swedish SHFA black-and-white tracings, Bohusl?n/Tanum, assigned 1300?1100 BCE. Site aliases and recording conventions remain possible. Relative silhouette distance is a computational comparison, not historical evidence.</p></main></html>')
    (PUBLIC/'human-pathways.html').write_text(''.join(p),encoding='utf8')
    data={'provenance_sha256':hashlib.sha256(json.dumps(prov,sort_keys=True).encode()).hexdigest(),'question':'Do disjoint samples of sites provide gradual morphological routes between sparse and dense human-like forms?','cohort':'Visually screened atlas-linked human candidates, Swedish SHFA bw_tracing, bohuslan_tanum, assigned -1300 to -1100; require linked panel/site; exclude major/moderate QA discrepancies, unstable enclosure presence under 128px 3x3 opening/closing, and duplicate 128px masks.',
          'method':'Original orientation and normalized scale. Endpoints chosen from lowest/highest fill quintiles, aspect ratios within factor 1.3, random seed 20261202, distinct endpoint sites. Split remaining sites into two nonoverlapping pools with seed 20261203; exclude endpoint source hashes and source hashes spanning multiple sites. Edges between different source/panel/site only. Minimize maximum Jaccard distance, then shortest hop count; separately at 64 and 128 pixels. Display first six selected pairs. This is geometric connectivity conditional on sampled candidates, not ancestry, direction of historical change or a causal test.',
          'cohort_count':len(records),'unstable_excluded':robust_excluded,'identical_masks_excluded':duplicates,'unique_sites':len({r['site_uid'] for r in records}),'pool_counts':[len(p) for p in pools],'pool_site_counts':[len({records[i]['site_uid'] for i in p}) for p in pools],'endpoint_fill_thresholds':edges,'records':records,'pairs':out,'summary':summaries,'artifacts':{n:hashlib.sha256((PUBLIC/n).read_bytes()).hexdigest() for n in ('human-pathways.html','human-pathways.png')}}
    RESULT.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:v for k,v in data.items() if k not in ('records','pairs','method','cohort','question')},ensure_ascii=True))
    print('first six',[(v['pair'],[len(r['route']) for r in v['routes']['128']],round(v['direct']['128'],3),round(v['reduction_both_128'],3)) for v in display])
    print('poster',im.size)

if __name__=='__main__':main()
