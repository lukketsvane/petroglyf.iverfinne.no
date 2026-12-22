"""Measured carvings and stated groups in the Irish national survey."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .britain import csv_data


DIRECTORY = Path(__file__).with_name('source-inventories')
SURVEY = 'https://heritagedata.maps.arcgis.com/sharing/rest/content/items/c1723d27615347f5aae767c65489de62/data'
TERMS = 'https://creativecommons.org/licenses/by/4.0/'
BUNDLE = 'ireland.zip'
MEASURED = 'irish_nms_measured_motifs'
GROUPS = 'irish_nms_reported_groups'
EVIDENCE = 'irish-evidence.json'
SOURCES = {MEASURED: ('individual_motif', SURVEY, TERMS, ('irish-measured.csv', EVIDENCE)),
           GROUPS: ('panel_motif_count', SURVEY, TERMS, ('irish-groups.csv', EVIDENCE))}
LABELS = {'cup_mark': 'Cup mark', 'cup_and_ring': 'Cup and ring', 'spiral': 'Spiral', 'rosette': 'Rosette'}
DIMENSIONS = ('diameter_mm', 'cup_diameter_mm', 'cup_depth_mm', 'explicit_rings')
FIELDS = ('record_id', 'parent_id', 'county', 'source_class', 'scope', 'field_start', 'phrase_end',
          'reported_category', 'reported_count', *DIMENSIONS, 'field_end', 'evidence_sha256')
PUBLIC = ('observation_id', 'panel_id', 'county', 'scope', 'reported_category', 'reported_count', *DIMENSIONS)


def public_id(source, record):
    if source not in SOURCES and source != 'panel':
        raise ValueError('Unknown Irish inventory')
    return uuid5(NAMESPACE_URL, f'{SURVEY}#{source}/{record}').hex


def inventories():
    for source, (_, _, _, names) in SOURCES.items():
        yield source, {n: (DIRECTORY / n).read_bytes().replace(b'\r\n', b'\n') for n in names}


def observations(files):
    source, = (key for key, spec in SOURCES.items() if set(files) == set(spec[3]))
    name = SOURCES[source][3][0]
    measured = source == MEASURED
    proof = json.loads(files[EVIDENCE])
    expected = proof['outputs'][name]
    rows = csv.DictReader(StringIO(files[name].decode()))
    if (tuple(rows.fieldnames or ()) != FIELDS or sha256(files[name]).hexdigest() != expected['sha256']
            or proof['sources']['nms.csv']['url'] != SURVEY or proof['terms'] != TERMS
            or any(not re.fullmatch('[a-f0-9]{64}', s['sha256']) for s in proof['sources'].values())):
        raise ValueError('Invalid Irish inventory header or checksum')
    seen, parents, categories = set(), set(), Counter()
    for row in rows:
        record, parent, category = row['record_id'], row['parent_id'], row['reported_category']
        if (None in row or None in row.values() or not re.fullmatch('[A-Z]{2}[0-9]{5}', parent)
                or not re.fullmatch('[A-Z ]+', row['county']) or row['source_class'] not in ('ROCA', 'CUMS', 'PATA')
                or row['scope'] != ('measured_motif' if measured else 'explicit_group') or category not in LABELS
                or not re.fullmatch('[0-9a-f]{64}', row['evidence_sha256']) or record in seen):
            raise ValueError(f'Invalid Irish survey evidence for {record}')
        start, stop, end, count = (int(row[k]) for k in ('field_start', 'phrase_end', 'field_end', 'reported_count'))
        if (record != f'nms-{parent.lower()}-{start}' or not 0 <= start < stop <= end
                or not (end > stop and count == 1 if measured else end == stop and count > 1)):
            raise ValueError(f'Invalid evidence span or quantity for {record}')
        values = {k: int(row[k]) if row[k] else None for k in DIMENSIONS}
        diameter, cup, depth, rings = values.values()
        if measured:
            if (category not in ('cup_mark', 'cup_and_ring') or not diameter or diameter <= 0
                    or category == 'cup_mark' and (diameter != cup or rings is not None)
                    or category == 'cup_and_ring' and cup is not None and not 0 < cup < diameter
                    or depth is not None and (cup is None or not 0 < depth < cup)
                    or rings is not None and rings < 1):
                raise ValueError(f'Invalid motif dimensions for {record}')
        elif any(v is not None for v in values.values()):
            raise ValueError(f'Group reported as an individual for {record}')
        attrs = dict(country='IE', county=row['county'], scope=row['scope'], source_class=row['source_class'],
                     field_start=start, phrase_end=stop, field_end=end, evidence_sha256=row['evidence_sha256'],
                     motif_class=category, **values)
        seen.add(record)
        parents.add(parent)
        categories[category] += 1
        yield record, record, parent, 'unique', count, json.dumps(attrs, separators=(',', ':'), sort_keys=True)
    if len(seen) != expected['records'] or len(parents) != expected['parents'] or categories != expected['categories']:
        raise ValueError('Incomplete Irish survey inventory')


def verify_links(db, sources):
    panels, scopes, spans = {}, defaultdict(set), defaultdict(list)
    query = 'SELECT parent_id, attributes FROM source_observations WHERE source_id IN (?,?)'
    for panel, raw in db.execute(query, (MEASURED, GROUPS)):
        a = json.loads(raw)
        desc = a['county'], a['source_class']
        if panels.setdefault(panel, desc) != desc:
            raise ValueError('Conflicting Irish panel identity')
        scopes[panel, a['motif_class']].add(a['scope'])
        spans[panel].append((a['field_start'], a['field_end']))
    if any(len(kinds) != 1 for kinds in scopes.values()):
        raise ValueError('Measured motif and group overlap')
    for records in spans.values():
        records.sort()
        if any(left[1] > right[0] for left, right in zip(records, records[1:])):
            raise ValueError('Overlapping Irish survey evidence')
    if 'irish_nms' in sources:
        parents = dict(db.execute("SELECT record_id, parent_id FROM source_observations WHERE source_id='irish_nms'"))
        if any(parents.get(panel) != county for panel, (county, _) in panels.items()):
            raise ValueError('Unlinked Irish motif')


def public_bundle(path):
    records, index, seen, panels = [PUBLIC], [], set(), Counter()
    for source, files in inventories():
        for record, _, panel, _, count, raw in observations(files):
            a = json.loads(raw)
            key, group = public_id(source, record), public_id('panel', panel)
            category = a['motif_class']
            if key in seen:
                raise ValueError('Repeated Irish motif identifier')
            seen.add(key)
            panels[group] += 1
            county = a['county'].title()
            values = {k: a[k] for k in DIMENSIONS}
            records.append((key, group, county, a['scope'], category, count, *values.values()))
            detail = dict(name=county, scope=a['scope'], panel_id=group, **values)
            index.append([key, LABELS[category], count, detail])
    for _, _, _, detail in index:
        detail['panel_records'] = panels[detail['panel_id']]
    info = dict(records=len(index), panels=len(panels), source=json.loads(files[EVIDENCE])['source'],
                units='Each measured row describes one motif. Diameter is the overall diameter. Cup dimensions refer '
                      'to its central cup. Missing measurements are unknown. An explicit group can be a subset of '
                      'a panel. Counts must not be expanded into individual motifs. Panel IDs link this table only. '
                      'Measurements converted to millimetres. The measured sample is concentrated in Kerry.')
    with ZipFile(path, 'w') as z:
        z.writestr(ZipInfo('observations.csv'), csv_data(records), compress_type=ZIP_DEFLATED)
        z.writestr(ZipInfo('metadata.json'), json.dumps(info, indent=2) + '\n', compress_type=ZIP_DEFLATED)
    index.sort(key=lambda r: (r[3]['name'], r[3]['scope'] != 'measured_motif', r[3]['panel_id'], r[0]))
    path.with_suffix('.json').write_text(json.dumps(index, separators=(',', ':')), encoding='utf-8')
    return seen
