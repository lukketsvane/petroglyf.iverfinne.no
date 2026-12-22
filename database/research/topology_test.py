import argparse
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

from research.visual_morphology import raster

CLASSES = ('anthropomorph', 'bronze_age_ship', 'stone_age_boat', 'quadruped_other',
           'elk_moose', 'footprint', 'geometric_spiral', 'sun_wheel')
MAX_PER_CLASS = 120
ROOT = Path.cwd()

def stable(s):
    return hashlib.sha256(('topology-holdout-v1:' + str(s)).encode()).hexdigest()

def normalize(s):
    return ' '.join(str(s or '').casefold().split())

def features(mask):
    m = (mask > 127).astype(np.uint8)
    y, x = np.nonzero(m)
    if len(x) < 12:
        return None
    w, h = int(x.max()-x.min()+1), int(y.max()-y.min()+1)
    if min(w,h)<4 or max(w/h,h/w)>15:
        return None
    n, _, stats, _ = cv2.connectedComponentsWithStats(m,8)
    sizes = stats[1:,cv2.CC_STAT_AREA]
    components = int(np.sum(sizes >= max(4, len(x)*.015)))
    contours, hierarchy = cv2.findContours(m,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    holes = [cv2.contourArea(c) for k,c in enumerate(contours)
             if hierarchy is not None and hierarchy[0,k,3]>=0
             and cv2.contourArea(c)>=max(4,.005*w*h)]
    return (len(holes),components,sum(holes)/(w*h),len(x)/(w*h),
            float(sizes.max()/len(x)),float(math.log(w/h)))

def topology_distance(a,b):
    return (.25*((a[0]>0)!=(b[:,0]>0))
            +.10*np.minimum(np.abs(a[0]-b[:,0]),3)/3
            +.10*np.minimum(np.abs(a[1]-b[:,1]),3)/3
            +.15*np.minimum(np.abs(a[2]-b[:,2])/.30,1))

def basic_checks():
    disc=np.zeros((128,128),np.uint8)
    cv2.circle(disc,(64,64),43,255,-1)
    ring=disc.copy();cv2.circle(ring,(64,64),28,0,-1)
    island=ring.copy();cv2.circle(island,(64,64),10,255,-1)
    a,b,c=map(features,(disc,ring,island))
    assert a[0]==0 and b[0]==1 and c[1]==2,(a,b,c)
    assert topology_distance(np.array(b),np.array([b,a]))[0]==0
    assert topology_distance(np.array(b),np.array([b,a]))[1]>.25
    return {'disc_holes':a[0],'ring_holes':b[0],'ring_with_island_components':c[1]}

def collect():
    with sqlite3.connect((ROOT/'data/catalog.sqlite3').resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.execute('BEGIN')
        provenance=dict(db.execute('select key,value from provenance'))
        count=db.execute('select count(*) from figures').fetchone()[0]
        query="""select f.figure_id,f.motif_class,a.site_uid,f.site_panel_id,f.site,
                 f.country,f.source_id,f.sha256,f.source_url,f.source_archive,
                 f.media_type,f.date_from_year,f.date_to_year,f.dating_method,f.dating_citation
                 from figures f join figure_audit a using(figure_id)
                 where a.site_uid is not null and a.site_uid<>'' and f.sha256 is not null
                 and f.site is not null and f.site<>''
                 and f.country in ('SE','NO','DK','FI','IS')
                 and f.motif_class in (?,?,?,?,?,?,?,?)
                 and f.dual_trace_qa_status not in ('disagreement_major','disagreement_moderate')
                 and not exists(select 1 from atlas_decisions d where d.figure_id=f.figure_id)"""
        meta={r[0]:dict(zip(('id','class','site_uid','panel','site','country','source','sha','url',
                           'archive','medium','from','to','dating_method','dating_citation'),r))
              for r in db.execute(query,CLASSES)}
    atlas=json.loads((ROOT.parent/'website/atlas/figures.json').read_bytes())
    idx=atlas['fields'].index('id')
    paths={}; seen=set(); skipped=Counter(); alternatives=defaultdict(list)
    for j in range((len(atlas['rows'])+999)//1000):
        rows=atlas['rows'][1000*j:1000*(j+1)]
        if not any(r[idx] in meta for r in rows):
            continue
        thumbs=json.loads((ROOT.parent/f'website/atlas/thumbs-{j}.json').read_bytes())
        assert len(rows)==len(thumbs)
        for r,p in zip(rows,thumbs):
            ident=r[idx]
            if ident not in meta or ident in seen: continue
            seen.add(ident)
            if not p or re.search(r'[a-kN-Yb-km-y]',p):
                skipped['empty_or_unsupported']+=1;continue
            m=raster(p,128);g=features(m)
            if g is None or g[4]<.60:
                skipped['small_fragmented_or_extreme']+=1;continue
            g64=features(raster(p,64))
            if g64 is None:
                skipped['low_resolution_failure']+=1;continue
            z=dict(meta[ident],features=list(g),features64=list(g64))
            paths[ident]=p
            alternatives[(z['class'],z['site_uid'])].append(z)
    choices=[min(v,key=lambda r:stable(r['id'])) for v in alternatives.values()]
    sites=Counter(r['class'] for r in choices)
    records=[]
    for cl in CLASSES:
        ranked=sorted((r for r in choices if r['class']==cl),key=lambda r:stable(r['site_uid']))
        if len(ranked)>=8: records.extend(ranked[:MAX_PER_CLASS])
    assert len({(r['class'],r['site_uid']) for r in records})==len(records)
    return records,paths,dict(catalogue_records=count,eligible_linked_class_records=len(meta),
        available_atlas_records=len(seen),not_in_atlas=len(meta)-len(seen),
        quality_pass_records=len(paths),quality_exclusions=dict(skipped),sites_per_class=dict(sites),
        provenance_sha256=hashlib.sha256(json.dumps(provenance,sort_keys=True).encode()).hexdigest())

def independent(a,b):
    return (a['site_uid']!=b['site_uid'] and a['source']!=b['source'] and a['sha']!=b['sha']
            and (a['country']!=b['country'] or normalize(a['site'])!=normalize(b['site']))
            and (not a['panel'] or not b['panel'] or a['country']!=b['country']
                 or normalize(a['panel'])!=normalize(b['panel'])))

def evaluate(records,paths,size=128,medium_matched=False,country_holdout=False):
    masks=np.asarray([raster(paths[r['id']],size)>127 for r in records])
    shape=masks.shape
    packed=np.packbits(masks.reshape(len(masks),-1),axis=1)
    pop=np.array([int(i).bit_count() for i in range(256)],np.uint8)
    areas=masks.sum(axis=(1,2))
    geom=np.array([r['features'] if size==128 else r['features64'] for r in records],dtype=float)
    labels=np.array([r['class'] for r in records])
    folds=np.array([int(stable(r['site_uid'])[:8],16)%5 for r in records])
    answers=[]
    for i,a in enumerate(records):
        valid=np.array([folds[i]!=folds[j] and independent(a,b)
             and (not medium_matched or a['medium']==b['medium'])
             and (not country_holdout or a['country']!=b['country'])
             for j,b in enumerate(records)])
        inter=pop[np.bitwise_and(packed,packed[i])].sum(axis=1,dtype=np.int32)
        iou=inter/(areas[i]+areas-inter)
        valid &= iou<1-1e-12
        if valid.sum()<5 or not np.any(valid & (labels==a['class'])): continue
        assert abs(iou[i]-1)<1e-12 and not valid[i]
        d=1-iou
        dt=d+topology_distance(geom[i],geom)
        score=[]
        for distance in (d,dt):
            ranked=np.flatnonzero(valid)[np.argsort(distance[valid],kind='stable')][:5]
            top=ranked[0]
            score.append(dict(id=records[top]['id'],class_=records[top]['class'],
                iou=round(float(iou[top]),5),correct=bool(labels[top]==a['class']),
                top5=bool(a['class'] in labels[ranked]),
                precision5=float(np.mean(labels[ranked]==a['class'])),
                hole_error=bool((geom[i,0]>0)!=(geom[top,0]>0))))
        answers.append(dict(query=a['id'],site=a['site_uid'],class_=a['class'],baseline=score[0],topology=score[1]))
    return answers

def summarize(answers):
    def describe(rows):
        n=len(rows)
        if not n:return {'n':0}
        return {'n':n,**{method:{k:round(float(np.mean([r[method][k] for r in rows])),5)
            for k in ('correct','top5','precision5','hole_error')} for method in ('baseline','topology')}}
    by={c:describe([r for r in answers if r['class_']==c]) for c in CLASSES}
    by={c:v for c,v in by.items() if v['n']}
    macro={method:{k:round(float(np.mean([v[method][k] for v in by.values()])),5)
        for k in ('correct','top5','precision5','hole_error')} for method in ('baseline','topology')}
    sites=sorted({r['site'] for r in answers})
    classes=sorted(by)
    per_site=defaultdict(list)
    for r in answers:per_site[r['site']].append(r)
    diffs=np.zeros((len(sites),len(classes))); counts=np.zeros_like(diffs)
    for i,site in enumerate(sites):
        for r in per_site[site]:
            k=classes.index(r['class_'])
            diffs[i,k]+=int(r['topology']['correct'])-int(r['baseline']['correct'])
            counts[i,k]+=1
    rng=np.random.default_rng(20261202)
    boot=[]
    for _ in range(1500):
        sample=rng.integers(0,len(sites),len(sites))
        c=counts[sample].sum(axis=0)
        if np.all(c>0):boot.append(float(np.mean(diffs[sample].sum(axis=0)/c)))
    ci=np.quantile(boot,[.025,.975]).tolist() if boot else None
    return {'queries':len(answers),'query_sites':len(sites),'by_class':by,'macro':macro,
        'pooled':describe(answers),'paired_macro_top1_delta_ci95_site_bootstrap':ci,
        'corrected':sum(not r['baseline']['correct'] and r['topology']['correct'] for r in answers),
        'worsened':sum(r['baseline']['correct'] and not r['topology']['correct'] for r in answers)}

def plate(result,records,paths,out):
    by={r['id']:r for r in records}
    rows=result['queries']
    improved=[r for r in rows if not r['baseline']['correct'] and r['topology']['correct']]
    worsened=[r for r in rows if r['baseline']['correct'] and not r['topology']['correct']]
    def sample(items,limit):
        found=[];used=set()
        for r in sorted(items,key=lambda r:stable(r['query'])):
            if r['class_'] in used:continue
            found.append(r);used.add(r['class_'])
            if len(found)==limit:break
        return found
    examples=[('Corrected label match',r) for r in sample(improved,5)]+[('Worsened label match',r) for r in sample(worsened,4)]
    if not examples:
        examples=[('Unchanged label match',r) for r in rows[:4]]
    result['visual_examples']=[dict(outcome=k,**r) for k,r in examples]
    w=1020; pitch=220; h=100+len(examples)*pitch+30
    image=Image.new('RGB',(w,h),'#111111');dr=ImageDraw.Draw(image)
    title=ImageFont.truetype('arial.ttf',24);font=ImageFont.truetype('arial.ttf',15)
    small=ImageFont.truetype('arial.ttf',12)
    dr.text((25,18),'TOPOLOGY / HELD-OUT SITE TEST',font=title,fill='white')
    dr.text((25,52),'Actual traced silhouettes. Catalogue label agreement is a proxy, not archaeological truth.',font=small,fill='#bbbbbb')
    for j,(status,r) in enumerate(examples):
        y=100+j*pitch;dr.line((25,y,w-25,y),fill='#444444')
        dr.text((25,y+8),status,font=font,fill='#bdbdbd')
        for k,(kind,ident) in enumerate([('QUERY',r['query']),('SILHOUETTE',r['baseline']['id']),('TOPOLOGY',r['topology']['id'])]):
            x=25+330*k;m=by[ident]
            mask=Image.fromarray(raster(paths[ident],192)).resize((144,144),Image.Resampling.LANCZOS)
            image.paste('#f5f5f5',(x+80,y+38,x+224,y+182),mask)
            dr.text((x,y+25),kind,font=small,fill='#888888')
            dr.text((x,y+184),m['class'].replace('_',' ')+f"  /  {int(m['features'][0])} holes",font=font,fill='white')
            dr.text((x,y+202),f"{m['country']} / {m['site'][:39]}",font=small,fill='#bbbbbb')
    image.save(out/'topology-test.png')
    return examples

def render_site(result,records,paths,examples,out):
    esc=html.escape;by={r['id']:r for r in records}
    m=result['primary']['macro']
    fmt=lambda x:f'{100*x:.1f}%'
    page=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Petroglyf / Topology test</title><style>html{color-scheme:light dark}body{background:light-dark(#fff,#111);color:light-dark(#16191b,#eee);font:15px system-ui;margin:0}main{max-width:1100px;margin:auto;padding:24px}h1,h2{font-weight:400}h1{font-size:28px}h2{font-size:16px}p,small{color:light-dark(#535351,#aaa);line-height:1.5}a{color:inherit}section{border-top:1px solid light-dark(#c8c8c7,#444);margin:24px 0;padding-top:12px}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}figure{margin:0}figure svg{display:block;width:100%;height:160px}figcaption{font-size:12px;color:light-dark(#343433,#ccc)}.bar{height:7px;background:light-dark(#d1d1cf,#333)}.bar i{display:block;background:light-dark(#16191b,#eee);height:7px}table{border-collapse:collapse;width:100%;font-size:13px}td,th{text-align:left;border-bottom:1px solid light-dark(#d1d1cf,#333);padding:8px}@media(max-width:600px){main{padding:12px}figure svg{height:105px}figcaption{font-size:10px}}</style><main><h1>Topology and morphological correspondence</h1>']
    page.append(f'<p>{result["primary"]["queries"]} held-out queries from {result["primary"]["query_sites"]} linked sites. Macro-averaged top-1 catalogue label agreement: {fmt(m["baseline"]["correct"])} with silhouette overlap, {fmt(m["topology"]["correct"])} with topology added.</p>')
    page.append('<section><h2>Label agreement by class</h2><table><tr><th>Class</th><th>Queries</th><th>Silhouette</th><th>Topology</th><th>Enclosed void present</th></tr>')
    for cl,d in result['primary']['by_class'].items():
        page.append(f'<tr><td>{esc(cl.replace("_"," "))}</td><td>{d["n"]}</td><td>{fmt(d["baseline"]["correct"])}</td><td>{fmt(d["topology"]["correct"])}</td><td>{fmt(result["structures"][cl]["hole_presence_fraction"])}</td></tr>')
    page.append('</table></section>')
    for status,row in examples:
        page.append('<section><h2>'+esc(status)+'</h2><div class="grid">')
        for kind,ident in [('Query',row['query']),('Silhouette',row['baseline']['id']),('Topology',row['topology']['id'])]:
            r=by[ident];u=r['url'] or ''
            svg='<svg viewBox="0 0 100 100"><path fill="currentColor" fill-rule="evenodd" d="'+esc(paths[ident],quote=True)+'"/></svg>'
            page.append('<figure><small>'+kind+'</small>'+('<a href="'+esc(u,quote=True)+'">'+svg+'</a>' if u.startswith(('https://','http://')) else svg)+'<figcaption>'+esc(r['class'].replace('_',' '))+' · '+str(int(r['features'][0]))+' holes<br>'+esc(r['site'])+'</figcaption></figure>')
        page.append('</div></section>')
    page.append('<footer><p>Recorded site identities and source hashes were excluded across reference/query. One randomly hashed record per linked site and label; up to 120 per class. Five site-grouped folds; identical normalized masks excluded. Original orientation retained. Fixed topology penalty; no fitting or optimisation on the test set. Catalogue labels are provisional and some were assigned from shape. Site aliases and drawing methods may confound the results. No claim of chronological descent.</p></footer></main></html>')
    (out/'topology-test.html').write_text(''.join(page),encoding='utf8')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();out=args.output
    out.mkdir(parents=True,exist_ok=True)
    synthetic=basic_checks()
    records,paths,screen=collect()
    print('SCREEN',json.dumps(screen,ensure_ascii=True),flush=True)
    assert records and len({r['id'] for r in records})==len(records)
    primary=evaluate(records,paths)
    print('PRIMARY',json.dumps(summarize(primary),ensure_ascii=True),flush=True)
    low=evaluate(records,paths,64)
    same=evaluate(records,paths,medium_matched=True)
    cross=evaluate(records,paths,country_holdout=True)
    structures={}
    for cl in CLASSES:
        subset=[r for r in records if r['class']==cl]
        if not subset:continue
        f=np.array([r['features'] for r in subset])
        g=np.array([r['features64'] for r in subset])
        structures[cl]={'n_site_class_records':len(subset),
            'hole_presence_fraction':float(np.mean(f[:,0]>0)),
            'median_holes':float(np.median(f[:,0])),
            'median_foreground_fraction':float(np.median(f[:,3])),
            'hole_presence_resolution_agreement':float(np.mean((f[:,0]>0)==(g[:,0]>0)))}
    result={'question':'Does a fixed topology penalty improve cross-site retrieval of catalogued motif classes?',
      'method':'Five folds by linked site UID; one deterministic observation per linked site and class, cap 120/class, min eight sites/class; same recorded source, hash, name or panel blocked and identical normalized masks excluded. Binary-mask IoU compared to IoU plus penalties for hole presence (.25), hole count (.10), connected components (.10) and hole-area fraction (.15). No fitted parameters or rotations/reflections.',
      'limitations':'Provisional catalogue labels, sometimes morphology-derived; this tests label retrieval and recording geometry, not independently verified species, motif interpretation or historical ancestry. Reported site aliases, medium, geometry simplification and selection bias remain. Bootstrap interval is conditional on fixed reference sample and linked-site grouping.',
      'synthetic_control':synthetic,'screen':screen,'sample_records':len(records),'sample_classes':dict(Counter(r['class'] for r in records)),
      'primary':summarize(primary),'resolution_64':summarize(low),'same_medium':summarize(same),'cross_country':summarize(cross),
      'structures':structures,'queries':primary,'records':records}
    examples=plate(result,records,paths,out)
    render_site(result,records,paths,examples,out)
    (out/'topology-test.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    for k in ('primary','resolution_64','same_medium','cross_country'):
        s=result[k];print(k,s['queries'],json.dumps(s['macro']),s['paired_macro_top1_delta_ci95_site_bootstrap'],flush=True)
    print('STRUCTURES',json.dumps(structures),flush=True)
    print('OUTPUT',out,'examples',len(examples),flush=True)

if __name__=='__main__':
    main()
