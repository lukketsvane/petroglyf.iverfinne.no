import argparse
import hashlib
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial.distance import pdist, squareform
from scipy.stats import rankdata

SCALE = 'visible_printed_scale'
CONTROLS = (SCALE, 'visible_printed_character_or_number', 'visible_printed_mark',
            'visible_modern_annotation_arrow', 'printed_reference_line',
            'printed_frame_bracket', 'printed_legend_symbol')
CLASSES = ('bronze_age_ship', 'anthropomorph')


def matched_locations(rows, motif, control, min_motifs=3, min_controls=1):
    sources = defaultdict(lambda: defaultdict(list))
    source_locations = defaultdict(set)
    panel_locations = defaultdict(set)
    for panel, source, lat, lon, label, width, height, area, solidity, compactness, holes, components in rows:
        if not (57 < lat < 60 and 10 < lon < 14 and width > 0 and height > 0
                and 0 < area <= 1.01 * width * height and 0 <= solidity <= 1
                and 0 <= compactness <= 1 and holes >= 0 and components >= 1):
            continue
        loc = (round(lat, 4), round(lon, 4))
        panel_locations[panel].add(loc)
        source_locations[source].add(loc)
        key = 'motif' if label == motif else 'control' if label in control else None
        if key:
            sources[(panel, source, loc)][key].append([
                solidity, compactness, min(area / (width * height), 1),
                np.log1p(holes), np.log1p(components)])
    locations = defaultdict(list)
    for (panel, source, loc), groups in sorted(sources.items()):
        if len(panel_locations[panel]) == 1 and len(source_locations[source]) == 1 and groups['motif'] and groups['control']:
            a, b = groups['motif'], groups['control']
            locations[loc].append((len(a), len(b), np.median(a, axis=0), np.median(b, axis=0)))
    coords, motifs, controls, counts = [], [], [], []
    for loc, v in sorted(locations.items()):
        n, m = sum(x[0] for x in v), sum(x[1] for x in v)
        if n < min_motifs or m < min_controls:
            continue
        coords.append(loc)
        motifs.append(np.median([x[2] for x in v], axis=0))
        controls.append(np.median([x[3] for x in v], axis=0))
        counts.append((n, m, len(v)))
    return np.asarray(coords), np.asarray(motifs), np.asarray(controls), np.asarray(counts)


def distance_matrix(x):
    x = rankdata(x, axis=0, method='average') / len(x)
    active = np.ptp(x, axis=0) > 0
    if not active.any():
        return None
    x = x[:, active]
    return squareform(pdist(x)) / np.sqrt(x.shape[1])


def compare(coords, motifs, controls, counts, permutations=1999, seed=20261202):
    result = {'locations':len(coords), 'motif_records':int(counts[:,0].sum()) if len(coords) else 0,
              'control_records':int(counts[:,1].sum()) if len(coords) else 0,
              'matched_source_files':int(counts[:,2].sum()) if len(coords) else 0}
    if len(coords) < 3:
        return result
    lat, lon = np.radians(coords).T
    h = np.sin((lat[:,None]-lat[None,:])/2)**2 + np.cos(lat[:,None])*np.cos(lat[None,:])*np.sin((lon[:,None]-lon[None,:])/2)**2
    km = 6371 * 2 * np.arcsin(np.sqrt(np.clip(h,0,1)))
    near, far = (km >= 0.5)&(km <= 3), (km >= 10)&(km <= 30)
    focal = (near.sum(axis=1)>=3)&(far.sum(axis=1)>=3)
    result['focal_locations'] = int(focal.sum())
    if not focal.any():
        return result
    nw = near[focal]/near[focal].sum(axis=1)[:,None]/focal.sum()
    fw = far[focal]/far[focal].sum(axis=1)[:,None]/focal.sum()
    aa, bb = np.nonzero(nw-fw)
    ii, jj = np.flatnonzero(focal)[aa], bb
    weights = (nw-fw)[aa,bb]
    n, m, s = counts.T
    strata = defaultdict(list)
    for i, key in enumerate(zip(np.digitize(n,[5,9,17]), np.digitize(m,[2,5]), s>1)):
        strata[key].append(i)
    rng = np.random.default_rng(seed)
    assignments = np.tile(np.arange(len(coords)),(permutations,1))
    for a in assignments:
        for indices in strata.values():
            a[indices] = rng.permutation(indices)
    result['movable_locations'] = sum(len(v) for v in strata.values() if len(v)>1)
    result['near_pairs'] = int(near[focal].sum())
    result['far_pairs'] = int(far[focal].sum())

    def measure(x):
        d = distance_matrix(x)
        if d is None:
            return None, None
        norm = d[np.triu_indices(len(x),1)].mean()
        near_mean, far_mean = float((d[focal]*nw).sum()), float((d[focal]*fw).sum())
        observed = float((d[ii,jj]*weights).sum()/norm)
        null = np.array([(d[a[ii],a[jj]]*weights).sum()/norm for a in assignments])
        return {'near_distance':round(near_mean,6),'far_distance':round(far_mean,6),
                'reduction_percent':round(100*(1-near_mean/far_mean),3) if far_mean else None,
                'normalized_near_minus_far':round(observed,6),
                'permutation_p_one_sided':float((1+(null<=observed+1e-12).sum())/(permutations+1))}, null

    for name, cols in [('primary',slice(None)),('outline_only',slice(0,3))]:
        a, an = measure(motifs[:,cols])
        b, bn = measure(controls[:,cols])
        v = {'motifs':a,'modern_controls':b}
        if a is not None and b is not None:
            delta = a['normalized_near_minus_far']-b['normalized_near_minus_far']
            v['contrast_motif_minus_control_normalized_distance'] = round(delta,6)
            v['contrast_joint_randomization_p_one_sided'] = float((1+((an-bn)<=delta+1e-6).sum())/(permutations+1))
        result[name] = v
    return result


def study(db, permutations):
    with sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True) as c:
        c.execute('BEGIN')
        p = dict(c.execute('SELECT key,value FROM provenance'))
        sql = """SELECT site_panel_id,source_id,lat,lon,
            CASE WHEN d.decision='exclude' THEN d.reason ELSE motif_class END,
            width_px,height_px,area_px2,solidity,compactness,hole_count,component_count
            FROM figures f LEFT JOIN atlas_decisions d USING(figure_id)
            WHERE country='SE' AND core_region='bohuslan_tanum' AND source_archive='shfa'
            AND media_type='bw_tracing' AND period='bronze_age_agrarian'
            AND date_from_year=-1300 AND date_to_year=-1100
            AND site_panel_id_provenance='manifest_or_title' AND site_panel_id<>'' AND source_id<>''
            AND (d.decision='exclude' OR (d.decision IS NULL AND motif_class IN ('bronze_age_ship','anthropomorph')))
            AND NOT EXISTS(SELECT 1 FROM figures g WHERE g.source_id=f.source_id AND g.site_panel_id<>f.site_panel_id)
            AND lat IS NOT NULL AND lon IS NOT NULL AND width_px IS NOT NULL AND height_px IS NOT NULL
            AND area_px2 IS NOT NULL AND solidity IS NOT NULL AND compactness IS NOT NULL
            AND hole_count IS NOT NULL AND component_count IS NOT NULL ORDER BY figure_id"""
        rows = list(c.execute(sql))
        results = {}
        for motif in CLASSES:
            results[motif] = {}
            for name, control, n, m in [
                ('scale_3_1',(SCALE,),3,1),('all_annotations_3_1',CONTROLS,3,1),
                ('all_annotations_2_2',CONTROLS,2,2),
                ('characters_1_1',('visible_printed_character_or_number',),1,1)]:
                results[motif][name] = compare(*matched_locations(rows,motif,control,n,m),permutations)
        return {'source_commit':json.loads(p['source_commit']),
                'catalogue_provenance_sha256':hashlib.sha256(json.dumps(p,sort_keys=True).encode()).hexdigest(),
                'hypothesis':'Modern annotation geometry provides a negative control for apparent spatial structure in ancient motif candidates.',
                'primary_analysis':'Scale marks, at least three motif records and one scale record per location, matched on source file; ship class primary because of sample size. Human class and other annotation categories are exploratory sensitivity checks.',
                'method':'Same SHFA black-and-white cohort as panel_signal. Only source files containing both target and control records are used. Site centroid coordinates rounded to 4 decimals, median source features aggregated by location. Identical geographic graph for both groups, equal focal location weights, near 0.5-3 km, far 10-30 km; at least 3 neighbors in each band. Five rank descriptors excluding aspect ratio, plus outline-only sensitivity. Joint permutation of paired location vectors within bins of motif count, control count and single/multiple source files. Contrast uses near-minus-far divided by each group mean all-pair distance. Contrast randomization is an exploratory sharp-null diagnostic, not a test of equal nonzero effects.',
                'limitations':'Exclusion labels and motif classes are not independently authenticated. Negative control marks can be standardized or vary by annotation type, so a null control result does not prove ancient causation. Common nonzero signals indicate that recording and processing can generate local structure. No inference of authorship or diffusion. Existing source dates and locations not independently verified.',
                'permutations':permutations,'seed':20261202,'results':results}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--db',type=Path,default=Path('data/catalog.sqlite3'))
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--permutations',type=int,default=1999)
    a=p.parse_args()
    result=study(a.db,a.permutations)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n',encoding='utf-8')
