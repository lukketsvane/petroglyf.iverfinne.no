import argparse
import hashlib
import json
import random
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

MEDIA = ('bw_tracing', 'rubbing_frottage')
FAMILIES = ('vessel', 'human', 'animal', 'symbol', 'scene_or_unclassified')


def paired_sites(rows, minimum=3, equal_sources=True):
    by_hash = defaultdict(set)
    for _, site, sha, medium, _ in rows:
        by_hash[sha].add((site, medium))
    conflicts = {sha for sha, keys in by_hash.items() if len(keys) > 1}
    groups = defaultdict(lambda: defaultdict(list))
    for _, site, sha, medium, family in rows:
        if sha not in conflicts:
            groups[(site, medium)][sha].append(family)
    pairs = []
    for site in sorted({key[0] for key in groups}):
        samples = [groups.get((site, medium), {}) for medium in MEDIA]
        counts = [sum(map(len, s.values())) for s in samples]
        if min(counts) < minimum:
            continue
        proportions = []
        for sample in samples:
            counts_by_source = [Counter(fs) for fs in sample.values()]
            proportions.append({
                f: mean(c[f] / c.total() for c in counts_by_source)
                if equal_sources else sum(c[f] for c in counts_by_source) / sum(c.total() for c in counts_by_source)
                for f in FAMILIES
            })
        pairs.append((site, counts, [len(s) for s in samples], proportions))
    return pairs, len(conflicts)


def paired_inference(deltas, iterations=9999, seed=20261201):
    n = len(deltas)
    rng = random.Random(seed)
    observed = mean(deltas)
    null = [sum(x if rng.getrandbits(1) else -x for x in deltas) / n for _ in range(iterations)]
    p = (1 + sum(abs(x) >= abs(observed) - 1e-12 for x in null)) / (iterations + 1)
    boot = sorted(mean(rng.choices(deltas, k=n)) for _ in range(iterations))
    return {'difference_pp': round(100 * observed, 3),
            'bootstrap_95_interval_pp': [round(100 * boot[int(q * (iterations - 1))], 3) for q in (.025, .975)],
            'paired_sign_flip_p_two_sided': round(p, 6),
            'sites_higher_in_tracings': sum(x > 1e-12 for x in deltas),
            'sites_higher_in_rubbings': sum(x < -1e-12 for x in deltas),
            'tied_sites': sum(abs(x) <= 1e-12 for x in deltas)}


def summarize(rows, minimum, equal_sources, iterations):
    pairs, conflicts = paired_sites(rows, minimum, equal_sources)
    if not pairs:
        return {'sites': 0, 'conflicting_source_hashes': conflicts}
    proportions = {f: [round(100 * mean(p[3][i][f] for p in pairs), 3) for i in range(2)] for f in FAMILIES}
    deltas = [p[3][0]['vessel'] - p[3][1]['vessel'] for p in pairs]
    return {'sites': len(pairs), 'records_by_medium': [sum(p[1][i] for p in pairs) for i in range(2)],
            'source_hashes_by_medium': [sum(p[2][i] for p in pairs) for i in range(2)],
            'conflicting_source_hashes': conflicts, 'label_percent_by_medium': proportions,
            'vessel_primary': paired_inference(deltas, iterations)}


def study(db, atlas, iterations=9999):
    decisions = {name: (atlas / name).read_bytes() for name in ('excluded-figures.json', 'review-figures.json')}
    flagged = set().union(*(json.loads(x) for x in decisions.values()))
    with sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True) as c:
        c.execute('BEGIN')
        provenance = dict(c.execute('SELECT key,value FROM provenance'))
        rows = [r for r in c.execute("""
            SELECT figure_id,site_uid,sha256,media_type,motif_family FROM figure_catalog
            WHERE country='SE' AND core_region='bohuslan_tanum' AND source_archive='shfa'
            AND date_from_year=-1300 AND date_to_year=-1100 AND site_uid IS NOT NULL
            AND media_type IN ('bw_tracing','rubbing_frottage')
            AND sha256 IS NOT NULL AND sha256!='' AND source_id NOT IN ('shfa_118619','shfa_118620')
            AND coalesce(atlas_decision,'')=''
            ORDER BY figure_id
            """) if r[0] not in flagged and r[4] in FAMILIES]
    assert len({r[0] for r in rows}) == len(rows)
    return {'hypothesis': 'The recorded vessel fraction differs between black-and-white tracings and rubbings of the same registered site.',
            'cohort': 'SHFA, Swedish Bohuslan/Tanum, assigned 1300-1100 BCE; exact site_uid matches; exclude flagged records and known conflicting SHFA 118619/118620; no candidate ingestions.',
            'method': 'Primary: require at least 3 retained records in each medium; equal source-hash weight within site/medium, equal site weight across sites. Vessel fraction denominator includes unclassified records. Exclude hashes spanning site or medium. Paired bootstrap and sign-flip test; secondary label fractions descriptive. Sensitivity: 5 records per medium and record-weighted within site.',
            'limitations': 'Exploratory, not randomized or preregistered. Media may document different subsets of carvings, source labels may be provisional, archive copies and site aliases may remain, and spatially correlated sites may make intervals optimistic. No inference about ancient motif prevalence or causal effects.',
            'media_order': MEDIA, 'seed': 20261201, 'resamples': iterations,
            'source_commit': json.loads(provenance['source_commit']),
            'provenance_sha256': hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest(),
            'decision_sha256': {n: hashlib.sha256(b).hexdigest() for n,b in decisions.items()},
            'cohort_sha256': hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest(),
            'input_records': len(rows),
            'primary': summarize(rows, 3, True, iterations),
            'minimum_five': summarize(rows, 5, True, iterations),
            'record_weighted': summarize(rows, 3, False, iterations)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', type=Path, default=Path('data/catalog.sqlite3'))
    parser.add_argument('--atlas', type=Path, default=Path(__file__).resolve().parents[2] / "website/atlas")
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(study(args.db, args.atlas), indent=2, sort_keys=True) + '\n', encoding='utf-8')

