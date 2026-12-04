import hashlib
import html
import json
import math
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial.distance import cdist

from research.human_morphospace import read_records, describe

ROOT=Path.cwd()
PUBLIC=ROOT.parent/'website/public'
INPUT=ROOT/'research/results/human-pathways-20261202.json'
OUTPUT=ROOT/'research/results/human-topological-neighbors-20261202.json'

def main():
    prior=json.loads(INPUT.read_bytes())
    records=prior['records']
    _,r,masks,_=read_records()
    mapping={v['id']:m for v,m in zip(r,masks)}
    masks=[mapping[v['id']] for v in records]
    n=len(records)
    enclosure=np.array([v['stable_enclosure'] for v in records],bool)
    fill=np.array([v['fill'] for v in records])
    ar=np.log([v['aspect'] for v in records])
    matched=(np.abs(fill[:,None]-fill[None,:])<=.05)&(np.abs(ar[:,None]-ar[None,:])<=math.log(1.3))
    for key in ('site_uid','source','source_sha256','panel'):
        x=np.array([v[key] for v in records])
        matched&=x[:,None]!=x[None,:]
    matrices={}
    for size in (64,128,192):
        a=np.array([cv2.resize(m,(size,size),interpolation=cv2.INTER_AREA)>127 for m in masks]).reshape(n,-1)
        d=cdist(a,a,'jaccard')
        d[~matched]=np.inf
        matrices[size]=d
    same=enclosure[:,None]==enclosure[None,:]
    opposite=~same
    pairs=[]
    for i in range(n):
        a=np.flatnonzero(matched[i]&same[i])
        b=np.flatnonzero(matched[i]&opposite[i])
        if not len(a) or not len(b):continue
        # Equal reference counts for both topological classes, repeated 50 times.
        k=min(len(a),len(b))
        rng=np.random.default_rng(20261202+i)
        diffs=[]
        for _ in range(50):
            u=rng.choice(a,k,replace=False);v=rng.choice(b,k,replace=False)
            diffs.append(float(matrices[128][i,v].min()-matrices[128][i,u].min()))
        pairs.append({'id':records[i]['id'],'same_candidates':len(a),'opposite_candidates':len(b),
                      'mean_matched_nearest_distance_gap':float(np.mean(diffs))})
    # Closest cross-topology matches stable across three image resolutions.
    candidates=[]
    for i in range(n):
        for j in range(i):
            if not opposite[i,j] or not matched[i,j]:continue
            vals=[float(matrices[size][i,j]) for size in matrices]
            candidates.append((max(vals),sum(vals)/3,i,j,vals))
    candidates.sort()
    picked=[];used=set()
    for worst,avg,i,j,vals in candidates:
        a,b=records[i],records[j]
        if a['site_uid'] in used or b['site_uid'] in used:continue
        used.update([a['site_uid'],b['site_uid']])
        if enclosure[i]:i,j=j,i
        picked.append({'open':records[i]['id'],'enclosed':records[j]['id'],'distances':dict(zip(['64','128','192'],vals)),
                       'worst_distance':worst,'open_index':i,'enclosed_index':j})
        if len(picked)==16:break
    assert len(picked)==16
    # White silhouettes and a direct overlap/change image in each triplet.
    tile=136; block=tile*3+18; cols=3
    w=24+cols*block; h=75+math.ceil(len(picked)/cols)*190+20
    im=Image.new('RGB',(w,h),'#101010');draw=ImageDraw.Draw(im)
    title=ImageFont.truetype('arial.ttf',29);font=ImageFont.truetype('arial.ttf',16)
    draw.text((22,12),'Topology / nearest observed transitions',font=title,fill='#eeeeee')
    draw.text((22,48),'Open   /   Enclosed   /   Overlap and difference',font=font,fill='#aaaaaa')
    for k,v in enumerate(picked):
        x=20+(k%cols)*block;y=78+(k//cols)*190
        a,b=v['open_index'],v['enclosed_index']
        m1=cv2.resize(masks[a],(128,128),interpolation=cv2.INTER_AREA)>127
        m2=cv2.resize(masks[b],(128,128),interpolation=cv2.INTER_AREA)>127
        for i,m in enumerate((m1,m2)):
            p=Image.fromarray((m*255).astype(np.uint8))
            im.paste('#eeeeee',(x+i*tile,y,x+i*tile+128,y+128),p)
        arr=np.full((128,128,3),16,dtype=np.uint8)
        arr[m1&m2]=(237,237,237)
        arr[m1&~m2]=(108,108,108)
        arr[m2&~m1]=(177,177,177)
        im.paste(Image.fromarray(arr),(x+2*tile,y))
        draw.text((x+4,y+136),f'{k+1:02d}   {1-v["distances"]["128"]:.0%} overlap',font=font,fill='#b8b8b8')
        draw.line((x,y+166,x+3*tile-8,y+166),fill='#353535')
    im.save(PUBLIC/'human-topological-neighbors.png')
    gaps=np.array([p['mean_matched_nearest_distance_gap'] for p in pairs])
    data={'question':'Can changes in enclosure topology occur between visually similar observed silhouettes, after matching density, aspect ratio and recording context?',
          'provenance_sha256':prior['provenance_sha256'],
          'method':'Reuse the same stable-enclosure, visually screened SHFA Bohuslan human cohort. Match bounding-box fill within .05 absolute and aspect ratio within factor 1.3; exclude common site UID, panel, source and source hash. Compare nearest same- vs opposite-enclosure neighbors at 128px using 50 equal-sized draws of reference candidates per query. This is descriptive conditional on geometry and sampling. For display rank cross-enclosure pairs by worst Jaccard distance at 64,128,192px, greedily selecting 16 with distinct site UIDs. Preserve orientation; no synthetic forms. Enclosure presence is stable under one-pixel opening and closing at 128px, not independently archaeologically validated.',
          'cohort':n,'matched_queries':len(pairs),'same_vs_opposite_median_gap':float(np.median(gaps)),'same_vs_opposite_mean_gap':float(np.mean(gaps)),
          'fraction_opposite_farther':float((gaps>0).mean()),'eligible_cross_topology_pairs':len(candidates),
          'selected':[{k:v for k,v in p.items() if not k.endswith('_index')} for p in picked],
          'queries':pairs,'artifact_sha256':hashlib.sha256((PUBLIC/'human-topological-neighbors.png').read_bytes()).hexdigest()}
    OUTPUT.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:v for k,v in data.items() if k not in ('queries','selected','question','method')},ensure_ascii=True))
    print('selected overlaps', [round(1-p['distances']['128'],3) for p in picked])
    print('poster',im.size)

if __name__=='__main__':main()
