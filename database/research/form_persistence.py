import argparse
import hashlib
import html
import json
import math
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from research.form_correspondences import record_rows
from research.visual_morphology import raster

ROOT = Path.cwd()
FAMILIES = ('human', 'vessel', 'animal', 'symbol')
RADII = (0, .01, .02, .04, .08)

def normalize(path, size):
    m = raster(path, size)
    y, x = np.nonzero(m)
    if not len(x):
        return None
    crop = m[y.min():y.max()+1, x.min():x.max()+1]
    h,w = crop.shape
    span = int(size*.75)
    if min(h,w)<4 or max(h/w,w/h)>12:
        return None
    scale = span/max(h,w)
    crop = cv2.resize(crop, (max(1,round(w*scale)),max(1,round(h*scale))), interpolation=cv2.INTER_AREA)>127
    m = np.zeros((size,size),np.uint8)
    h,w = crop.shape
    y,x = (size-h)//2,(size-w)//2
    m[y:y+h,x:x+w] = crop
    return m

def measure(m):
    if m is None or m.sum()<16:
        return None
    n,_,stats,_=cv2.connectedComponentsWithStats(m,8)
    area=int(m.sum())
    largest=float(stats[1:,cv2.CC_STAT_AREA].max()/area)
    if largest<.60:
        return None
    y,x=np.nonzero(m)
    span=max(y.max()-y.min()+1,x.max()-x.min()+1)
    bg=(1-m).astype(np.uint8)
    n,lab,stats,_=cv2.connectedComponentsWithStats(bg,connectivity=4)
    dt=cv2.distanceTransform(bg,cv2.DIST_L2,5)
    cutoff=max(4,math.ceil(.0005*span**2))
    holes=[k for k in range(1,n) if k!=lab[0,0] and stats[k,cv2.CC_STAT_AREA]>=cutoff]
    clear=[float(dt[lab==k].max()/span) for k in holes]
    stroke=cv2.distanceTransform(m,cv2.DIST_L2,5)
    return dict(holes=len(holes),clearance=max(clear,default=0),survival=[sum(v>r for v in clear) for r in RADII],
                stroke=float(np.median(stroke[m>0])/span),fill=area/float((x.max()-x.min()+1)*(y.max()-y.min()+1)),
                largest_component=largest)

def controls():
    disk=np.zeros((128,128),np.uint8);cv2.circle(disk,(64,64),40,1,-1)
    ring=disk.copy();cv2.circle(ring,(64,64),22,0,-1)
    slit=ring.copy();slit[58:70,64:]=0
    a,b,c=map(measure,(disk,ring,slit))
    assert a['holes']==c['holes']==0 and b['holes']==1 and b['survival'][-1]==1
    return {'filled_disc':a['holes'],'closed_ring':b['holes'],'open_ring':c['holes']}

def collect():
    meta,provenance=record_rows()
    with sqlite3.connect((ROOT/'data/catalog.sqlite3').resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.execute('BEGIN')
        extra={r[0]:r[1:] for r in db.execute("SELECT f.figure_id,a.site_uid,f.media_type,f.region FROM figures f JOIN figure_audit a USING(figure_id)")}
        for r in db.execute("SELECT e.element_id,s.media_type,s.region FROM elements e JOIN ingested_elements i USING(element_id) JOIN source_frames f ON f.frame_id=e.frame_id JOIN sources s USING(source_id) WHERE i.count_status='eligible'"):
            extra[r[0]]=(None,r[1],r[2])
    atlas=json.loads((ROOT.parent/'website/atlas/figures.json').read_bytes())
    cols={k:i for i,k in enumerate(atlas['fields'])}
    seen=set(); rec=[]; paths={}; excluded=Counter()
    for j in range((len(atlas['rows'])+999)//1000):
        rows=atlas['rows'][j*1000:(j+1)*1000]
        tt=json.loads((ROOT.parent/f'website/atlas/thumbs-{j}.json').read_bytes())
        assert len(rows)==len(tt)
        for row,p in zip(rows,tt):
            ident=row[cols['id']]
            if ident not in meta or ident in seen:continue
            seen.add(ident)
            r=meta[ident]
            cl=atlas['motif_classes'][row[cols['motif_class']]]
            fam=atlas['families'][row[cols['family']]]
            if cl in ('fragment_unreadable','non_motif_artifact') or r['qa'] in ('disagreement_major','disagreement_moderate'):
                excluded['review_or_label_warning']+=1;continue
            try:
                a=measure(normalize(p,128));b=measure(normalize(p,64))
                if a is None or b is None:
                    excluded['geometry_screen']+=1;continue
            except Exception:
                excluded['render_failure']+=1;continue
            if not (0<=a['clearance']<=1 and all(x>=y for x,y in zip(a['survival'],a['survival'][1:]))):
                raise ValueError(ident)
            uid,medium,region=extra.get(ident,(None,None,None))
            rec.append(dict(r,site_uid=uid,medium=medium,region=region,atlas_class=cl,atlas_family=fam,
                            morphology=a,low_resolution=b))
            paths[ident]=p
        if j%8==0:print('screened',len(seen),'retained',len(rec),flush=True)
    assert len(rec)+sum(excluded.values())==len(seen) and len(rec)==len(paths)
    return rec,paths,dict(catalogue_records=len(meta),atlas_records=len(atlas['rows']),available=len(seen),
                         missing_from_atlas=len(meta)-len(seen),screened=len(rec),excluded=dict(excluded),provenance_sha256=provenance)

def values(r):
    m=r['morphology']
    return np.array([m['holes']>0,m['survival'][2]>0,m['survival'][3]>0,m['survival'][4]>0,m['stroke']])

def summaries(rec):
    def desc(rr):
        if not rr:return {}
        a=np.array([values(r) for r in rr])
        linked=defaultdict(lambda:defaultdict(list))
        for r,v in zip(rr,a):
            if r['site_uid'] and r['sha']:
                linked[r['site_uid']][r['sha']].append(v)
        v=np.array([np.mean([np.mean(x,axis=0) for x in s.values()],axis=0) for s in linked.values()])
        return dict(records=len(rr),linked_units=len(linked),record_rates=np.mean(a,axis=0).tolist(),
                    linked_unit_rates=np.mean(v,axis=0).tolist() if len(v) else None,
                    resolution_agreement=float(np.mean([(r['morphology']['survival'][2]>0)==(r['low_resolution']['survival'][2]>0) for r in rr])))
    return {'overall':desc(rec),'by_family':{f:desc([r for r in rec if r['atlas_family']==f]) for f in FAMILIES},
            'by_medium':{m:desc([r for r in rec if r['medium']==m]) for m in sorted({r['medium'] for r in rec if r['medium']})}}

def paired(rec):
    sources=defaultdict(lambda:defaultdict(list))
    for r in rec:
        if r['site_uid'] and r['sha'] and r['medium']=='bw_tracing' and r['atlas_family'] in ('human','vessel'):
            sources[(r['site_uid'],r['sha'])][r['atlas_family']].append(values(r)[:4])
    units=defaultdict(list)
    for (site,sha),v in sources.items():
        if min(len(v['human']),len(v['vessel']))>=2:
            units[site].append(np.mean(v['vessel'],axis=0)-np.mean(v['human'],axis=0))
    x=np.array([np.mean(v,axis=0) for v in units.values()])
    if not len(x):return {'sites':0}
    rng=np.random.default_rng(20261202)
    boots=np.array([x[rng.integers(0,len(x),len(x))].mean(axis=0) for _ in range(2000)])
    return dict(sites=len(x),source_units=sum(map(len,units.values())),vessel_minus_human=x.mean(axis=0).tolist(),
                ci95=np.quantile(boots,[.025,.975],axis=0).tolist(),
                unit='linked site, equal source means within site; same black-white source, >=2 figures of each class')

def chronological_support():
    groups=defaultdict(lambda:defaultdict(set))
    with sqlite3.connect((ROOT/'data/catalog.sqlite3').resolve().as_uri()+'?mode=ro',uri=True) as db:
        query='''SELECT f.country,f.region,f.source_archive,f.media_type,f.motif_family,f.dating_method,a.site_uid,
        f.date_from_year,f.date_to_year FROM figures f JOIN figure_audit a USING(figure_id)
        WHERE a.site_uid IS NOT NULL AND f.country IN ('NO','SE','DK','FI','IS')
        AND f.region IS NOT NULL AND f.motif_family IN ('human','animal','vessel','symbol')
        AND f.date_from_year IS NOT NULL AND f.date_to_year IS NOT NULL
        AND f.dual_trace_qa_status NOT IN ('disagreement_major','disagreement_moderate')
        AND NOT EXISTS(SELECT 1 FROM atlas_decisions d WHERE d.figure_id=f.figure_id)'''
        for *key,site,a,b in db.execute(query):
            epoch='earlier' if b < -1700 else 'later' if a>=-1700 else None
            if epoch and all(key):groups[tuple(key)][epoch].add(site)
    out=[]
    for key,v in groups.items():
        earlier=v['earlier']-v['later']
        later=v['later']-v['earlier']
        if min(len(earlier),len(later))>=5:
            out.append(dict(stratum=list(key),earlier_sites=len(earlier),later_sites=len(later)))
    return sorted(out,key=lambda r:-min(r['earlier_sites'],r['later_sites']))

def select(rec):
    prior=json.loads((ROOT/'research/results/form-grammar-20261202.json').read_bytes())
    curated={r['id'] for g in prior['groups'] for r in g['items']}
    rows=[]
    for f in FAMILIES:
        rr=[r for r in rec if r['atlas_family']==f and r['url'] and r['site'] and r['sha']]
        used=set();chosen=[]
        for label,pred,target in [('open / solid',lambda r:r['morphology']['holes']==0,0),
                                  ('small voids',lambda r:r['morphology']['holes']>0 and r['morphology']['clearance']<=.04,.025),
                                  ('persistent voids',lambda r:r['morphology']['clearance']>.04,.10)]:
            candidates=[r for r in rr if pred(r) and r['site'] not in used and
                        (r['morphology']['survival'][2]>0)==(r['low_resolution']['survival'][2]>0)]
            candidates.sort(key=lambda r:(r['id'] not in curated,abs(r['morphology']['clearance']-target),r['id']))
            for r in candidates:
                if r['site'] in used:continue
                chosen.append(dict(r,bin=label));used.add(r['site'])
                if sum(x['bin']==label for x in chosen)==3:break
        rows.append(dict(family=f,items=chosen))
    return rows

def visual(rows,paths,out):
    w=1536;pitch=198;h=95+len(rows)*pitch+34
    im=Image.new('RGB',(w,h),'#111111');d=ImageDraw.Draw(im)
    title=ImageFont.truetype('arial.ttf',30);font=ImageFont.truetype('arial.ttf',16);small=ImageFont.truetype('arial.ttf',12)
    d.text((25,15),'PERSISTENCE OF FORM',font=title,fill='white')
    for i,t in enumerate(('NO ENCLOSED SPACE','SMALL ENCLOSED SPACE','PERSISTENT ENCLOSED SPACE')):
        d.text((160+i*455,65),t,font=font,fill='#b0b0b0')
    bins=('open / solid','small voids','persistent voids')
    for j,row in enumerate(rows):
        y=95+j*pitch
        d.line((25,y,w-25,y),fill='#444444')
        d.text((25,y+15),row['family'].upper(),font=font,fill='#eeeeee')
        for col,b in enumerate(bins):
            for k,r in enumerate([r for r in row['items'] if r['bin']==b]):
                x=160+col*455+k*149
                m=Image.fromarray(raster(paths[r['id']],256)).resize((136,136),Image.Resampling.LANCZOS)
                im.paste('#f5f5f5',(x,y+16,x+136,y+152),m)
                d.text((x,y+158),f"{r['country']} / {str(r['site'])[:19]}",font=small,fill='#bbb')
                d.text((x,y+175),f"{100*r['morphology']['clearance']:.1f}% radius",font=small,fill='#999')
    d.text((25,h-24),'Actual traced forms, original orientation. Longest dimension normalized. Columns are structural states, not chronological stages.',font=small,fill='#aaa')
    im.save(out/'form-persistence.png')
    examples=[r for g in rows for r in g['items'] if r['bin']=='persistent voids'][:2]+[next(r for r in g['items'] if r['bin']=='small voids') for g in rows if any(r['bin']=='small voids' for r in g['items'])]
    w=1260;h=95+len(examples)*166+30
    im=Image.new('RGB',(w,h),'#111111');d=ImageDraw.Draw(im)
    d.text((20,12),'VIRTUAL STROKE GROWTH',font=title,fill='white')
    for j,r in enumerate(examples):
        y=95+j*166;m=normalize(paths[r['id']],128);span=int(128*.75)
        dist=cv2.distanceTransform(1-m,cv2.DIST_L2,5)
        d.text((20,y+4),r['atlas_family'],font=font,fill='#eee')
        d.text((20,y+27),str(r['site'])[:24],font=small,fill='#aaa')
        for i,rad in enumerate((0,.01,.02,.04,.08)):
            x=240+i*195
            z=(dist<=rad*span).astype(np.uint8)*255
            v=Image.fromarray(z).resize((138,138),Image.Resampling.LANCZOS)
            im.paste('#f5f5f5',(x,y,x+138,y+138),v)
            d.text((x+15,y+142),f'{rad*100:.0f}% dilation',font=small,fill='#bbb')
    d.text((20,h-22),'Computed perturbation of modern tracings; not archaeological reconstructions or historical evolution.',font=small,fill='#aaa')
    im.save(out/'form-persistence-growth.png')
    return examples

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    checks=controls();rec,paths,screen=collect()
    summ=summaries(rec);pair=paired(rec);chrono=chronological_support()
    rows=select(rec);examples=visual(rows,paths,a.output)
    for row in rows:
        assert len({r['site'] for r in row['items']})==len(row['items'])
    chosen=[r for row in rows for r in row['items']]
    result=dict(question='How stable are enclosed spaces under small virtual changes in stroke thickness and resolution?',
                method='Normalized longest dimension, 128 and 64 pixel binary masks; 4-connected background, 8-connected ink. Original enclosed voids tracked by maximum distance to ink; surviving a dilation of r means max clearance > r times longest dimension. One original mask per record. Site means weight sources equally. No inference of actual historical change.',
                radii=RADII,summary_field_order=['any_enclosed_void','survives_2pct','survives_4pct','survives_8pct','median_ink_clearance'],
                synthetic_controls=checks,screen=screen,summaries=summ,paired_black_white_sources=pair,chronology_support=chrono,
                chronology_note='Separate pre-geometry support audit using catalogue family labels and linked site IDs: disjoint assigned intervals before/after 1700 BCE, matched country, region, archive, medium, family and dating method; minimum five unique site IDs per side after excluding shared IDs. No morphology-by-date comparison is claimed.',
                selection=rows,growth_examples=[r['id'] for r in examples],
                limitations='Archival vector records, not unique carvings; tracing and classification errors, resolution and recording methods may alter voids. Screened silhouettes exclude sparse or fragmented masks but are not independently authenticated. Site links may contain aliases. The visual examples are curated and not representative.')
    (a.output/'form-persistence.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('SCREEN',json.dumps(screen),flush=True)
    print('SUMMARY',json.dumps(summ),flush=True)
    print('PAIRED',json.dumps(pair),flush=True)
    print('CHRONOLOGY',json.dumps(chrono,ensure_ascii=True),flush=True)
    print('VISUAL',len(chosen),len(rows),'growth',len(examples),flush=True)

if __name__=='__main__':
    main()
