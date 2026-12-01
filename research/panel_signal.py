import argparse
import hashlib
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial.distance import pdist, squareform
from scipy.stats import rankdata

FEATURES = ('log_aspect_ratio', 'solidity', 'compactness', 'fill_ratio', 'log_holes', 'log_components')
CLASSES = ('bronze_age_ship', 'anthropomorph')


def test_panel_signal(rows, minimum, permutations=1999, seed=20261201):
    sources = defaultdict(list)
    for panel, source, width, height, area, solidity, compactness, holes, components in rows:
        if not (width > 0 and height > 0 and 0 < area <= width * height * 1.01
                and 0 <= solidity <= 1 and 0 <= compactness <= 1
                and holes >= 0 and components >= 1):
            continue
        sources[(panel, source)].append([
            np.log(width / height), solidity, compactness, min(area / (width * height), 1),
            np.log1p(holes), np.log1p(components)])
    panels = defaultdict(list)
    vectors = []
    sizes = []
    for (panel, source), values in sorted(sources.items()):
        if len(values) >= minimum:
            panels[panel].append(len(vectors))
            vectors.append(np.median(values, axis=0))
            sizes.append(len(values))
    groups = [v for v in panels.values() if len(v) >= 2]
    keep = [i for v in groups for i in v]
    if not keep or len(groups) < 2:
        return {'panels': len(groups), 'source_frames': len(keep)}
    x = np.array(vectors)[keep]
    sizes = np.array(sizes)[keep]
    x = rankdata(x, axis=0, method='average') / len(x)
    labels = np.repeat(np.arange(len(groups)), [len(g) for g in groups])
    i, j = np.triu_indices(len(x), 1)
    same = labels[i] == labels[j]
    ii, jj, pp = i[same], j[same], labels[i[same]]
    pair_counts = np.bincount(pp)
    weights = 1 / pair_counts[pp] / len(groups)
    rng = np.random.default_rng(seed)
    bins = np.where(sizes <= 2, 0, np.where(sizes <= 4, 1, np.where(sizes <= 8, 2, 3)))
    strata = [np.flatnonzero(bins == b) for b in np.unique(bins)]
    assignments = []
    for _ in range(permutations):
        index = np.arange(len(x))
        for s in strata:
            index[s] = rng.permutation(s)
        assignments.append(index)
    def analyze(columns):
        z = x[:, columns]
        nonconstant = np.ptp(z, axis=0) > 0
        if not np.any(nonconstant):
            return None
        z = z[:, nonconstant]
        distances = squareform(pdist(z, metric='euclidean')) / np.sqrt(z.shape[1])
        observed = float(distances[ii, jj] @ weights)
        null = np.array([distances[a[ii], a[jj]] @ weights for a in assignments])
        index = np.arange(len(x))
        np.fill_diagonal(distances, np.inf)
        nearest = distances.min(axis=1)
        ties = np.isclose(distances, nearest[:, None], rtol=1e-12, atol=1e-12)
        correct = (ties & (labels[:,None] == labels[None,:])).sum(axis=1) / ties.sum(axis=1)
        rates = np.bincount(labels, weights=correct) / np.bincount(labels)
        return {'features': [FEATURES[k] for k, v in zip(columns, nonconstant) if v],
                'observed_mean_distance': round(observed, 6),
                'permutation_mean_distance': round(float(null.mean()), 6),
                'distance_reduction_percent': round(float((1 - observed / null.mean()) * 100), 3) if null.mean() else None,
                'permutation_p_one_sided': round(float((1 + (null <= observed + 1e-12).sum()) / (permutations + 1)), 6),
                'nearest_other_source_same_panel_percent': round(float(100 * rates.mean()), 3)}
    return {'panels': len(groups), 'source_frames': len(keep), 'records': int(sizes.sum()),
            'within_panel_pairs': len(ii),
            'primary_excluding_aspect': analyze([1,2,3,4,5]),
            'sensitivity_all_descriptors': analyze([0,1,2,3,4,5]),
            'sensitivity_outline_only': analyze([1,2,3])}


def geographic_signal(rows, minimum, permutations=1999, seed=20261201):
    sources = defaultdict(list)
    panels = defaultdict(set)
    for panel, source, width, height, area, solidity, compactness, holes, components, lat, lon in rows:
        if lat is None or lon is None or not (57 < lat < 60 and 10 < lon < 14):
            continue
        if not (width > 0 and height > 0 and 0 < area <= width * height * 1.01
                and 0 <= solidity <= 1 and 0 <= compactness <= 1
                and holes >= 0 and components >= 1):
            continue
        loc = (round(lat, 4), round(lon, 4))
        panels[panel].add(loc)
        sources[(panel, loc, source)].append([
            solidity, compactness, min(area / (width * height), 1),
            np.log1p(holes), np.log1p(components)])
    locations = defaultdict(list)
    for (panel, loc, source), values in sources.items():
        if len(panels[panel]) == 1:
            locations[loc].append((len(values), np.median(values, axis=0), panel))
    coords, vectors, counts = [], [], []
    for loc, values in sorted(locations.items()):
        total = sum(n for n, _, _ in values)
        if total < minimum:
            continue
        coords.append(loc)
        vectors.append(np.median([v for _, v, _ in values], axis=0))
        counts.append(total)
    if len(coords) < 3:
        return {'locations':len(coords)}
    x = rankdata(np.array(vectors), axis=0, method='average') / len(coords)
    p = np.radians(np.array(coords))
    lat, lon = p[:,0], p[:,1]
    h = np.sin((lat[:,None]-lat[None,:])/2)**2 + np.cos(lat[:,None])*np.cos(lat[None,:])*np.sin((lon[:,None]-lon[None,:])/2)**2
    km = 6371 * 2 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))
    near = (km >= 0.5) & (km <= 3)
    far = (km >= 10) & (km <= 30)
    focal = (near.sum(axis=1) >= 3) & (far.sum(axis=1) >= 3)
    if not focal.any():
        return {'locations':len(coords), 'focal_locations':0}
    w = near[focal] / near[focal].sum(axis=1)[:,None] - far[focal] / far[focal].sum(axis=1)[:,None]
    a, b = np.nonzero(w)
    ii, jj = np.flatnonzero(focal)[a], b
    weights = w[a,b] / focal.sum()
    sizes = np.array(counts)
    bins = np.where(sizes <= 4, 0, np.where(sizes <= 8, 1, np.where(sizes <= 16, 2, 3)))
    strata = [np.flatnonzero(bins == z) for z in np.unique(bins)]
    rng = np.random.default_rng(seed)
    assignments = []
    for _ in range(permutations):
        index = np.arange(len(x))
        for s in strata:
            index[s] = rng.permutation(s)
        assignments.append(index)
    def analyze(columns):
        z = x[:, columns]
        active = np.ptp(z, axis=0) > 0
        if not active.any():
            return None
        z = z[:,active]
        distances = squareform(pdist(z)) / np.sqrt(z.shape[1])
        near_mean = float(((distances[focal] * near[focal]).sum(axis=1) / near[focal].sum(axis=1)).mean())
        far_mean = float(((distances[focal] * far[focal]).sum(axis=1) / far[focal].sum(axis=1)).mean())
        observed = float(distances[ii,jj] @ weights)
        null = np.array([distances[a[ii],a[jj]] @ weights for a in assignments])
        return {'near_distance':round(near_mean,6),'far_distance':round(far_mean,6),
                'near_distance_reduction_percent':round((1-near_mean/far_mean)*100,3) if far_mean else None,
                'null_mean_near_minus_far':round(float(null.mean()),6),
                'permutation_p_one_sided':round(float((1+(null<=observed+1e-12).sum())/(permutations+1)),6)}
    return {'locations':len(coords),'focal_locations':int(focal.sum()),'records':sum(counts),
            'directed_near_pairs':int(near[focal].sum()),'directed_far_pairs':int(far[focal].sum()),
            'primary':analyze([0,1,2,3,4]),'outline_only':analyze([0,1,2])}


def study(db, permutations):
    with sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True) as c:
        c.execute('BEGIN')
        p = dict(c.execute('SELECT key,value FROM provenance'))
        sql = """SELECT site_panel_id,source_id,width_px,height_px,area_px2,solidity,compactness,hole_count,component_count,lat,lon
            FROM figures f WHERE country='SE' AND core_region='bohuslan_tanum'
            AND source_archive='shfa' AND media_type='bw_tracing' AND period='bronze_age_agrarian'
            AND date_from_year=-1300 AND date_to_year=-1100
            AND site_panel_id_provenance='manifest_or_title' AND site_panel_id<>'' AND source_id<>''
            AND motif_class=? AND NOT EXISTS(SELECT 1 FROM atlas_decisions d WHERE d.figure_id=f.figure_id)
            AND NOT EXISTS(SELECT 1 FROM figures g WHERE g.source_id=f.source_id AND g.site_panel_id<>f.site_panel_id)
            AND width_px IS NOT NULL AND height_px IS NOT NULL AND area_px2 IS NOT NULL
            AND solidity IS NOT NULL AND compactness IS NOT NULL AND hole_count IS NOT NULL AND component_count IS NOT NULL
            ORDER BY figure_id"""
        result = {}
        for family in CLASSES:
            rows = list(c.execute(sql, (family,)))
            result[family] = {str(n): test_panel_signal([r[:-2] for r in rows],n,permutations) for n in (2,3)}
            result[family]['geographic_signal'] = {str(n): geographic_signal(rows,n,permutations) for n in (3,5)}
        return {'source_commit':json.loads(p['source_commit']),
                'catalogue_provenance_sha256':hashlib.sha256(json.dumps(p,sort_keys=True).encode()).hexdigest(),
                'hypothesis':'Same-class silhouettes from different source files assigned to the same reported panel have more similar geometry than files assigned to different panels.',
                'cohort':'Swedish Bohuslan/Tanum, SHFA black-and-white tracings, assigned 1300-1100 BCE, manifest/title panel IDs, no atlas decisions.',
                'method':'Source-level median descriptors, pooled fractional ranks, Euclidean distance, equal weight to panels; randomize source vectors across reported panel slots within source motif count bins (2, 3-4, 5-8, 9+), preserving panel source counts. Nearest-neighbor ties split fractionally. Primary descriptors omit width/height because of possible classification circularity. Secondary stricter cohort requires three records per file. Two primary motif classes, exploratory; not a preregistered archaeological test.',
                'limitations':'Different source files can depict the same ancient carving or derive from one archival drawing; reported panel identifiers can be aliases. Motif labels are provisional, and archival drawing conventions, crop differences and extraction errors remain confounded. A significant result is evidence of catalogue-level panel signal, not cultural or individual authorship.',
                'geographic_method':'Exploratory distance-decay test: merge coordinates rounded to 4 decimal places, median of source medians at each registered location. Compare same-class shape distances for 0.5-3 km versus 10-30 km, requiring at least three neighbors in each band and weighting focal locations equally. Permute location feature vectors within record-count bins (3-4,5-8,9-16,17+) while preserving spatial graph. Coordinates are reported site centroids, not individual carving locations. Distinct sites can still share recording practices or date confounds.',
                'permutations':permutations, 'seed':20261201, 'results':result}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', type=Path, default=Path('data/catalog.sqlite3'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--permutations', type=int, default=1999)
    args = parser.parse_args()
    result = study(args.db, args.permutations)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n', encoding='utf-8')
