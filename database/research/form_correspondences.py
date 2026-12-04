import argparse
import hashlib
import json
import math
import re
import sqlite3
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from research.visual_morphology import raster

ROOT = Path.cwd()
SEEDS = [9, 8, 10, 15, 19, 24, 26, 31, 35, 40, 46, 49]
N = 64

def record_rows():
    with sqlite3.connect((ROOT / 'data/catalog.sqlite3').resolve().as_uri() + '?mode=ro', uri=True) as db:
        db.execute('BEGIN')
        provenance = dict(db.execute('SELECT key,value FROM provenance'))
        rows = db.execute("""SELECT f.figure_id,f.source_id,f.sha256,f.site_panel_id,f.site,f.country,
            f.source_url,f.date_from_year,f.date_to_year,f.dating_method,f.dating_citation,
            f.dual_trace_qa_status,f.motif_family,f.motif_class FROM figures f
            WHERE NOT EXISTS (SELECT 1 FROM atlas_decisions d WHERE d.figure_id=f.figure_id)""")
        meta = {r[0]: dict(zip(('id','source','sha','panel','site','country','url','from','to','dating_method',
                    'dating_citation','qa','family','class'), r)) for r in rows}
        for r in db.execute("""SELECT e.element_id,s.source_id,s.sha256,s.site,s.country,s.source_url,e.motif_class
            FROM elements e JOIN ingested_elements i USING(element_id)
            JOIN source_frames f ON f.frame_id=e.frame_id JOIN sources s USING(source_id)
            WHERE i.count_status='eligible'"""):
            meta[r[0]] = dict(id=r[0],source=r[1],sha=r[2],panel=None,site=r[3],country=r[4],
                url=r[5],**{'from':None,'to':None,'dating_method':None,'dating_citation':None,'qa':'eligible_figma_candidate','family':'scene_or_unclassified','class':r[6]})
    return meta,hashlib.sha256(json.dumps(provenance,sort_keys=True).encode()).hexdigest()

def panel_key(r):
    return (r['country'], r['panel'] or r['site'])

def comparable(a,b):
    return (a['source']!=b['source'] and a['sha']!=b['sha'] and
        panel_key(a)!=panel_key(b) and a['site']!=b['site'] and
        bool(b['site'] and b['sha'] and b['url'] and b['country'] in ('NO','SE','DK','FI','IS')))

def disjoint(a,b):
    return all(x is not None for x in (a['from'],a['to'],b['from'],b['to'])) and (a['to']<b['from'] or b['to']<a['from'])

def quality(mask):
    m=(mask>127).astype('uint8')
    n,lab,stats,_=cv2.connectedComponentsWithStats(m,8)
    y,x=np.nonzero(m)
    if len(x)<42:return False
    w,h=x.max()-x.min()+1,y.max()-y.min()+1
    return w>=5 and h>=5 and max(w/h,h/w)<12 and stats[1:,cv2.CC_STAT_AREA].max()/len(x)>=.60

def date(r):
    a,b=r['from'],r['to']
    if a is None or b is None:return 'Undated'
    return f'{abs(a)}–{abs(b)} BCE' if a<0 and b<0 else f'{a} to {b} CE-relative'

def scan():
    meta,provenance=record_rows()
    atlas=json.loads((ROOT.parent/'website/atlas/figures.json').read_bytes())
    fields={k:i for i,k in enumerate(atlas['fields'])}
    selected=json.loads((ROOT/'research/results/visual-morphology-20261202.json').read_bytes())['selection']
    seeds=[selected[i]['id'] for i in SEEDS]
    found=set(); masks=[]; records=[]; paths={}; rejected={}
    seen=0
    for chunk in range((len(atlas['rows'])+999)//1000):
        rr=atlas['rows'][chunk*1000:(chunk+1)*1000]
        tt=json.loads((ROOT.parent/f'website/atlas/thumbs-{chunk}.json').read_bytes())
        assert len(rr)==len(tt),(chunk,len(rr),len(tt))
        for row,path in zip(rr,tt):
            sid=row[fields['id']]
            if sid not in meta or sid in found:continue
            found.add(sid)
            r=dict(meta[sid])
            r['catalogue_class']=r['class']
            r['class']=atlas['motif_classes'][row[fields['motif_class']]]
            r['family']=atlas['families'][row[fields['family']]]
            try:
                if not path or re.search(r'[a-kN-Yb-km-y]',path):raise ValueError('unsupported or empty path')
                m=raster(path,N)
                if not m.any():raise ValueError('empty mask')
            except Exception as e:
                rejected[sid]=str(e)[:100];continue
            r['quality']=bool(quality(m))
            r['area_pixels']=int((m>127).sum())
            records.append(r);masks.append(np.packbits(m>127));paths[sid]=path
        if chunk%6==0:print('screened atlas shard',chunk,'rendered',len(records),flush=True)
    assert len(records)+len(rejected)==len(found)
    assert len(set(r['id'] for r in records))==len(records)
    lookup={r['id']:i for i,r in enumerate(records)}
    missing=[i for i in seeds if i not in lookup]
    assert not missing,missing
    packed=np.asarray(masks,dtype=np.uint8)
    pop=np.array([int(i).bit_count() for i in range(256)],np.uint8)
    area=np.array([r['area_pixels'] for r in records])
    allowed=np.array([r['quality'] and r['class'] not in ('fragment_unreadable','non_motif_artifact')
        and r['qa'] not in ('disagreement_major','disagreement_moderate') for r in records])
    groups=[]
    for sid in seeds:
        idx=lookup[sid];a=records[idx]
        inter=pop[np.bitwise_and(packed,packed[idx])].sum(axis=1,dtype=np.int32)
        similarity=inter/(area+area[idx]-inter)
        assert abs(similarity[idx]-1)<1e-12
        order=np.argsort(-similarity,kind='stable')
        usable=[int(i) for i in order if allowed[i] and comparable(a,records[i]) and similarity[i]>=.35]
        chosen=[];used_sites={(a['country'],a['site'])};used_panels={panel_key(a)};used_hashes={a['sha']}
        def take(role,predicate):
            for i in usable:
                b=records[i]
                if (b['country'],b['site']) in used_sites or panel_key(b) in used_panels or b['sha'] in used_hashes:continue
                if not predicate(b):continue
                chosen.append(dict(b,role=role,iou=round(float(similarity[i]),5)))
                used_sites.add((b['country'],b['site']));used_panels.add(panel_key(b));used_hashes.add(b['sha'])
                return
        take('Nearest same class',lambda b:b['class']==a['class'])
        take('Nearest same family',lambda b:b['family']==a['family'])
        take('Different assigned interval',lambda b:b['family']==a['family'] and disjoint(a,b))
        take('Different labelled class',lambda b:b['class']!=a['class'] and b['class']!='unclassified_motif')
        while len(chosen)<4:
            n=len(chosen);take('Other-panel similarity',lambda b:b['family']==a['family'])
            if n==len(chosen):break
        groups.append(dict(anchor=dict(a,role='Anchor',iou=1.0),matches=chosen,
            independent_pool=len(usable),same_class_count=sum(records[i]['class']==a['class'] for i in usable),
            disjoint_same_family_count=sum(records[i]['family']==a['family'] and disjoint(a,records[i]) for i in usable)))
    return dict(provenance_sha256=provenance,catalogue_and_ingested_records=len(meta),atlas_rows=len(atlas['rows']),
        retained_atlas_records=len(found),rasterized=len(records),not_in_atlas=len(meta)-len(found),render_failures=len(rejected),
        quality_screened=int(allowed.sum()),method='64 px binary-mask intersection over union; existing normalized atlas thumbnails; no rotation, reflection or chronological fitting; other reported sites/panels and source hashes only. Candidate matches need visual review. Assigned date intervals are not independent dates. Minimum IoU 0.35.',groups=groups),paths

def preview(data,paths,out):
    font=ImageFont.truetype('arial.ttf',13)
    header=ImageFont.truetype('arial.ttf',25)
    for j in range(0,len(data['groups']),4):
        groups=data['groups'][j:j+4]
        im=Image.new('RGB',(1250,50+len(groups)*210),'#111111')
        draw=ImageDraw.Draw(im)
        draw.text((20,12),'FORM CORRESPONDENCES  /  '+str(j//4+1),font=header,fill='white')
        for k,g in enumerate(groups):
            row=[g['anchor']]+g['matches']
            y=50+k*210
            for i,r in enumerate(row):
                x=i*250
                m=Image.fromarray(raster(paths[r['id']],160)).resize((155,155),Image.Resampling.LANCZOS)
                rgb=Image.composite(Image.new('RGB',m.size,'#f5f5f5'),Image.new('RGB',m.size,'#111111'),m)
                im.paste(rgb,(x+47,y+3))
                draw.text((x+10,y+159),f"{j+k+1}.{i}  {r['role']}  {r['iou']:.2f}",fill='white',font=font)
                draw.text((x+10,y+177),f"{r['country']}  {str(r['site'])[:31]}",fill='#b0b0b0',font=font)
                draw.text((x+10,y+194),date(r),fill='#999999',font=font)
        im.save(out/f'comparisons-{j//4+1}.png')
    subset={r['id']:paths[r['id']] for g in data['groups'] for r in [g['anchor']]+g['matches']}
    (out/'paths.json').write_text(json.dumps(subset),encoding='utf8')
    (out/'comparisons.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    data,paths=scan()
    preview(data,paths,args.output)
    print(json.dumps({k:v for k,v in data.items() if k!='groups'},ensure_ascii=True),flush=True)
    print(json.dumps([dict(anchor=g['anchor']['id'],class_=g['anchor']['class'],matches=[(r['id'],r['class'],r['iou']) for r in g['matches']],pool=g['independent_pool'],disjoint=g['disjoint_same_family_count']) for g in data['groups']],ensure_ascii=True),flush=True)
