import argparse
import hashlib
import json
import math
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median, mean

def matched(rows, minimum=1):
    frames = defaultdict(lambda: defaultdict(list))
    for country, archive, panel, source, family, width, height, solidity, compactness in rows:
        frames[(country, archive, panel, source)][family].append(
            (math.log(width / height), solidity, compactness))
    panels = defaultdict(list)
    for (country, archive, panel, source), families in frames.items():
        if min(len(families['human']), len(families['vessel'])) < minimum:
            continue
        a, b = families['human'], families['vessel']
        panels[(country, archive, panel)].append(tuple(
            median(x[i] for x in b) - median(x[i] for x in a) for i in range(3)))
    by_panel = {k: tuple(median(x[i] for x in v) for i in range(3))
                for k, v in panels.items()}
    def describe(keys):
        v = [by_panel[k] for k in keys]
        if not v:
            return {'panel_archive_units': 0, 'matched_source_frames': 0}
        return {'panel_archive_units': len(v),
                'distinct_reported_country_panel_ids': len({(k[0], k[2]) for k in keys}),
                'matched_source_frames': sum(len(panels[k]) for k in keys),
                'median_vessel_to_human_aspect_ratio': round(math.exp(median(x[0] for x in v)), 5),
                'vessel_aspect_ratio_higher_units': sum(x[0] > 0 for x in v),
                'equal_aspect_ratio_units': sum(x[0] == 0 for x in v),
                'median_vessel_minus_human_solidity': round(median(x[1] for x in v), 5),
                'median_vessel_minus_human_compactness': round(median(x[2] for x in v), 5)}
    keys = sorted(by_panel)
    return {'overall': describe(keys), 'by_country_archive': {
        '/'.join(g): describe([k for k in keys if k[:2] == g])
        for g in sorted({k[:2] for k in keys})}}

def qa_stats(rows):
    def describe(v):
        groups = defaultdict(list)
        for source, medium, severity, iou, excluded in v:
            groups[source].append(iou)
        return {'records': len(v), 'sources': len(groups),
                'severity': dict(sorted(Counter(x[2] for x in v).items())),
                'mean_iou': round(mean(x[3] for x in v), 5),
                'median_iou': round(median(x[3] for x in v), 5),
                'equal_source_weight_mean_iou': round(mean(mean(g) for g in groups.values()), 5)}
    return {'overall': describe(rows), 'by_media': {
        m: describe([x for x in rows if x[1] == m]) for m in sorted({x[1] for x in rows})}}

def study(db):
    with sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True) as c:
        c.execute('BEGIN')
        p = dict(c.execute('SELECT key,value FROM provenance'))
        qa = list(c.execute("""SELECT f.source_id,q.media_type,q.severity,q.polygon_iou,
            EXISTS(SELECT 1 FROM atlas_decisions d WHERE d.figure_id=f.figure_id)
            FROM dual_trace_qa q JOIN figures f USING(figure_id)
            WHERE q.polygon_iou BETWEEN 0 AND 1 ORDER BY q.figure_id"""))
        assert len(qa) == c.execute('SELECT count(*) FROM dual_trace_qa').fetchone()[0]
        retained = """NOT EXISTS (SELECT 1 FROM atlas_decisions d WHERE d.figure_id=f.figure_id)"""
        query = """SELECT country,source_archive,site_panel_id,source_id,motif_family,
            width_px,height_px,solidity,compactness FROM figures f
            WHERE motif_family IN ('human','vessel') AND site_panel_id IS NOT NULL
            AND site_panel_id<>'' AND source_id IS NOT NULL AND source_id<>''
            AND width_px>0 AND height_px>0 AND solidity BETWEEN 0 AND 1
            AND compactness BETWEEN 0 AND 1 AND """ + retained
        rows = list(c.execute(query + ' ORDER BY figure_id'))
        passed = list(c.execute(query + """ AND EXISTS(SELECT 1 FROM dual_trace_qa q
            WHERE q.figure_id=f.figure_id AND q.severity='pass') ORDER BY figure_id"""))
        coverage = {}
        for name, condition in [('all','1=1'), ('not_flagged',retained)]:
            n, dates, distinct_dates, scaled, panel_exact, width, precision = c.execute(
                """SELECT count(*),count(date_midpoint_year),count(DISTINCT date_midpoint_year),
                sum(scale_calibrated=1),sum(geo_level='panel_exact'),count(width_mm),
                count(dating_precision_years) FROM figures f WHERE """ + condition).fetchone()
            coverage[name] = {'records':n,'dated_records':dates,'distinct_date_midpoints':distinct_dates,
                              'scale_calibrated':scaled,'panel_exact_coordinates':panel_exact,
                              'physical_width_records':width,'dating_precision_records':precision,
                              'country_counts':dict(c.execute('SELECT country,count(*) FROM figures f WHERE '+condition+' GROUP BY country')),
                              'family_counts':dict(c.execute('SELECT motif_family,count(*) FROM figures f WHERE '+condition+' GROUP BY motif_family')),
                              'archive_counts':dict(c.execute('SELECT source_archive,count(*) FROM figures f WHERE '+condition+' GROUP BY source_archive')),
                              'date_midpoint_counts':{str(k):v for k,v in c.execute('SELECT date_midpoint_year,count(*) FROM figures f WHERE '+condition+' GROUP BY date_midpoint_year')}}
        assert coverage['all']['records'] - coverage['not_flagged']['records'] == c.execute('SELECT count(*) FROM atlas_decisions').fetchone()[0]
        return {'source_commit':json.loads(p['source_commit']),
                'catalogue_provenance_sha256':hashlib.sha256(json.dumps(p,sort_keys=True).encode()).hexdigest(),
                'method':{'unit':'reported country/panel/archive, with matched source frames equally weighted within unit',
                          'contrast':'vessel minus human medians within the same source frame; natural log width/height; original orientation; no physical-size inference',
                          'selection':'exclude every atlas decision; require known reported panel and valid metrics; QA pass sensitivity requires explicit pass',
                          'limitations':'archive traces and motif labels are provisional; source panels may be aliases; QA selection is not random; descriptive results only; no archaeological authentication or causal inference'},
                'coverage':coverage,
                'trace_repeatability_all':qa_stats(qa),
                'trace_repeatability_not_flagged':qa_stats([x for x in qa if not x[4]]),
                'matched_morphology':matched(rows),
                'matched_morphology_minimum_two_per_family':matched(rows,2),
                'matched_morphology_qa_pass_only':matched(passed)}

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', type=Path, default=Path('data/catalog.sqlite3'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = json.dumps(study(args.db), indent=2, sort_keys=True) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(result, encoding='utf-8')
    else:
        print(result)
