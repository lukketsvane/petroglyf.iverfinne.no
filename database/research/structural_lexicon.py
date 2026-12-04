import hashlib
import json
import math
import sqlite3
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial.distance import cdist

from research.structural_atlas import raster, dominant, signature, GROUPS

ROOT=Path.cwd()
PUBLIC=ROOT.parent/'website/public'
RESULT=ROOT/'research/results/structural-lexicon-20261202.json'
CAP=64

def choose(rows,images,meta,seed=42):
    rng=np.random.default_rng(seed)
    family_names=['scene_or_unclassified','human','vessel','animal','symbol']
    selected={}
    for k,group in enumerate(GROUPS):
        pool=[i for i,r in enumerate(rows) if r[3]==k and r[4]]
        if not pool:
            selected[group]=[]
            continue
        # Use a bounded, seeded candidate pool, proportional to motif families.
        sample=[]
        for family in range(5):
            p=[i for i in pool if rows[i][2]==family]
            if p:sample+=rng.choice(p,min(len(p),400),replace=False).tolist()
        sample=sorted(set(sample))
        vectors=[]
        for i in sample:
            m=images[i]
            f=cv2.dct(cv2.resize(m.astype(np.float32),(16,16),interpolation=cv2.INTER_AREA))[:8,:8].ravel()
            f[0]=0
            f/=max(1e-6,np.linalg.norm(f))
            r=rows[i];g=np.array([math.log1p(r[5]),math.log1p(r[6]),math.log1p(r[7]),r[8]],np.float32)
            vectors.append(np.r_[f,g*.25])
        x=np.array(vectors)
        chosen=[];sources=set();sites=set();labels=Counter()
        dist=np.full(len(x),np.inf)
        # Farthest-point sampling, weighted towards label variety.
        for _ in range(min(CAP,len(sample))):
            valid=np.array([j not in chosen and meta[rows[i][1]]['source'] not in sources and (not meta[rows[i][1]]['site_uid'] or meta[rows[i][1]]['site_uid'] not in sites) for j,i in enumerate(sample)])
            if not valid.any():break
            if not chosen:
                center=x.mean(axis=0);score=-np.linalg.norm(x-center,axis=1)
            else:score=dist/np.array([1+.07*labels[rows[i][2]] for i in sample])
            j=int(np.argmax(np.where(valid,score,-np.inf)))
            i=sample[j];r=rows[i];q=meta[r[1]];chosen.append(j);sources.add(q['source'])
            if q['site_uid']:sites.add(q['site_uid'])
            labels[r[2]]+=1
            dist=np.minimum(dist,np.linalg.norm(x-x[j],axis=1))
        selected[group]=[sample[j] for j in chosen]
    return selected

def main():
    data=json.loads((PUBLIC/'structural-atlas-index.json').read_bytes())
    a=json.loads((ROOT.parent/'website/atlas/figures.json').read_bytes())
    ids={r[17]:i for i,r in enumerate(a['rows'])}
    c=sqlite3.connect((ROOT/'data/catalog.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)
    meta={r[0]:dict(zip(['id','source','site_uid','site','medium','archive','country'],r)) for r in c.execute("""SELECT f.figure_id,f.source_id,q.site_uid,f.site,f.media_type,f.source_archive,f.country FROM figures f LEFT JOIN figure_audit q USING(figure_id) WHERE NOT EXISTS(SELECT 1 FROM atlas_decisions d WHERE d.figure_id=f.figure_id)""")}
    meta.update({r[0]:dict(zip(['id','source','site_uid','site','medium','archive','country'],r)) for r in c.execute("""SELECT e.element_id,s.source_id,NULL,s.site,s.media_type,s.source_archive,s.country FROM elements e JOIN ingested_elements i USING(element_id) JOIN source_frames f ON e.frame_id=f.frame_id JOIN sources s USING(source_id) WHERE i.count_status='eligible'""")})
    rows=[r for r in data['rows'] if r[4] and r[1] in ids and r[1] in meta]
    # Analyze every persistent indexed silhouette, retaining its current exact ID.
    images={};wanted={ids[r[1]]:i for i,r in enumerate(rows)}
    for shard in sorted({i//1000 for i in wanted}):
        paths=json.loads((ROOT.parent/f'website/atlas/thumbs-{shard}.json').read_bytes())
        for j,p in enumerate(paths):
            i=wanted.get(shard*1000+j)
            if i is None:continue
            m=dominant(raster(p,128))
            if m is not None:images[i]=m
    available=[i for i in range(len(rows)) if i in images]
    rows=[rows[i] for i in available];images={j:images[i] for j,i in enumerate(available)}
    picks=choose(rows,images,meta)
    font=ImageFont.truetype('arial.ttf',22)
    title=ImageFont.truetype('arial.ttf',36)
    tile=96;panel=8*tile+40;W=panel*3+36;H=80+2*(panel+30)+24
    im=Image.new('RGB',(W,H),'#000000');draw=ImageDraw.Draw(im)
    draw.text((18,10),'Persistent forms / structural lexicon',font=title,fill='#eeeeee')
    draw.text((18,52),'Source-diverse selection, spanning the observed geometry of each structural class',font=font,fill='#aaaaaa')
    for k,group in enumerate(GROUPS):
        p=picks[group];x=18+(k%3)*panel;y=84+(k//3)*(panel+30)
        draw.text((x,y),f'{group}   {len(p)}',font=font,fill='#b8b8b8')
        for j,i in enumerate(p):
            l=x+(j%8)*tile;t=y+32+(j//8)*tile
            m=Image.fromarray(images[i]*255).resize((90,90),Image.Resampling.LANCZOS)
            im.paste('#ffffff',(l,t,l+90,t+90),m)
    im.save(PUBLIC/'structural-lexicon.png')
    all_picks=[i for v in picks.values() for i in v]
    # Search the lexicon for cross-family pairs with similar medial axes but distinct fills.
    skels=[];masks=[]
    for i in all_picks:
        m=images[i];q,s=signature(m,4)
        skels.append(cv2.dilate(s,np.ones((5,5),np.uint8)).ravel()>0)
        masks.append(m.ravel()>0)
    ds=cdist(np.array(skels),np.array(skels),metric='jaccard')
    dm=cdist(np.array(masks),np.array(masks),metric='jaccard')
    candidates=[]
    for u,i in enumerate(all_picks):
        a=rows[i];ma=meta[a[1]]
        if not a[2] or not ma['site_uid']:continue
        for v in range(u):
            j=all_picks[v];b=rows[j];mb=meta[b[1]]
            if not b[2] or a[2]==b[2] or a[3]!=b[3] or not mb['site_uid']:continue
            if ma['site_uid']==mb['site_uid'] or ma['source']==mb['source'] or ma['archive']!=mb['archive'] or ma['medium']!=mb['medium']:continue
            si=1-ds[u,v];mi=1-dm[u,v]
            if si>=.27 and mi>=.12 and abs(a[8]-b[8])>=.08:
                candidates.append((si-mi,si,mi,i,j))
    candidates.sort(reverse=True)
    pairs=[];sites=set()
    for gap,si,mi,i,j in candidates:
        a,b=rows[i],rows[j];ma,mb=meta[a[1]],meta[b[1]]
        if ma['site_uid'] in sites or mb['site_uid'] in sites:continue
        sites.update([ma['site_uid'],mb['site_uid']]);pairs.append((i,j,si,mi))
        if len(pairs)>=16:break
    tile=140;block=tile*3+15;cols=3
    w=24+cols*block;h=80+max(1,math.ceil(len(pairs)/cols))*190
    im2=Image.new('RGB',(w,h),'#000000');d=ImageDraw.Draw(im2)
    d.text((20,8),'Same structure / different forms',font=title,fill='#eeeeee')
    d.text((20,52),'Observed silhouettes and overlapping medial axes',font=font,fill='#aaaaaa')
    small=ImageFont.truetype('arial.ttf',15)
    for n,(i,j,si,mi) in enumerate(pairs):
        x=15+n%cols*block;y=78+n//cols*190
        for k,q in enumerate([i,j]):
            m=Image.fromarray(images[q]*255)
            im2.paste('#ffffff',(x+k*tile,y,x+k*tile+128,y+128),m)
        a=signature(images[i],4)[1];b=signature(images[j],4)[1]
        a=cv2.dilate(a,np.ones((3,3),np.uint8))>0;b=cv2.dilate(b,np.ones((3,3),np.uint8))>0
        arr=np.zeros((128,128,3),np.uint8);arr[a&~b]=[105]*3;arr[b&~a]=[170]*3;arr[a&b]=[245]*3
        im2.paste(Image.fromarray(arr),(x+2*tile,y))
        d.text((x,y+135),f'{data["families"][rows[i][2]]} / {data["families"][rows[j][2]]}',font=small,fill='#aaa')
        d.text((x,y+155),f'axis {si:.0%} / silhouette {mi:.0%}',font=small,fill='#aaa')
    if pairs:im2.save(PUBLIC/'structural-correspondences.png')
    result={'method':'Persistent structure from structural-atlas index. Seeded family-stratified candidate pool (up to 400 per class and family), normalized low-frequency DCT plus graph counts and fill; farthest-point sampling, one source and known registry site per group. Visual lexicon is a diversity sample, not representative. Cross-family pairs are illustrative; restricted to same archive, medium and structural category, distinct registry sites and sources; select high overlap of dilated medial axes relative to silhouette overlap and distinct fill. Labels provisional; no historical ancestry or independent motif authentication.',
        'input_index_sha256':hashlib.sha256((PUBLIC/'structural-atlas-index.json').read_bytes()).hexdigest(),'persistent_atlas_records':len(rows),'count':len(all_picks),
        'groups':{g:[{**meta[rows[i][1]],'structural_group':g,'family':data['families'][rows[i][2]],'endpoints':rows[i][5],'junctions':rows[i][6],'holes':rows[i][7],'fill':rows[i][8]} for i in p] for g,p in picks.items()},
        'candidate_pairs':len(candidates),'pairs':[{'a':rows[i][1],'b':rows[j][1],'axis_overlap':float(si),'silhouette_overlap':float(mi),'group':GROUPS[rows[i][3]]} for i,j,si,mi in pairs],
        'artifacts':{name:hashlib.sha256((PUBLIC/name).read_bytes()).hexdigest() for name in (('structural-lexicon.png','structural-correspondences.png') if pairs else ('structural-lexicon.png',))}}
    RESULT.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print('lexicon',len(all_picks),'groups',{k:len(v) for k,v in picks.items()},'cross-family pairs',len(pairs),'candidates',len(candidates),flush=True)
    print('dimensions',im.size,im2.size,flush=True)

if __name__=='__main__':main()
