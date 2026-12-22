"""Link measurements and qualified count statements to English and Welsh designations."""
from collections import defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
import re


COMMON = ('record_id', 'site_observation_id', 'item')
AXES = ('axis_1_mm', 'axis_2_mm', 'axis_3_mm')
BOUNDS = ('diameter_min_mm', 'diameter_max_mm')
QUANTITIES = ('reported_count', 'estimate', 'low', 'high')
COLUMNS = {
    'rock_dimensions': (*COMMON, 'extent', 'precision', *AXES),
    'cup_reports': (*COMMON, 'support_record_id', 'reported_category', 'qualifier', *QUANTITIES,
                    'ring_reference', 'explicit_rings', *BOUNDS),
    'cup_measurements': (*COMMON, 'cup_report_id', 'subject', 'reference', 'qualifier', 'diameter_mm',
                         *BOUNDS, 'depth_mm'),
}
NUMBERS = {*AXES, *BOUNDS, *QUANTITIES, 'explicit_rings', 'diameter_mm', 'depth_mm'}
QUALIFIERS = {'exact': ('reported_count',), 'approximate': ('estimate',), 'at_least': ('low',),
              'more_than': ('low',), 'range': ('low', 'high'), 'alternatives': ('low', 'high'),
              'at_most': ('high',), 'up_to': ('high',)}


def checked_files(directory, prefix, register_hash):
    proof_data = (directory / f'{prefix}-designations.json').read_bytes().replace(b'\r\n', b'\n')
    proof = json.loads(proof_data)
    if proof.get('inventory_sha256', proof.get('register_sha256')) != register_hash:
        raise ValueError('Mismatched designation register')
    files = proof['files']
    if prefix == 'english':
        extra = json.loads((directory / 'english-cup-diameters.json').read_bytes())
        if extra['source_proof_sha256'] != sha256(proof_data).hexdigest():
            raise ValueError('Mismatched diameter evidence')
        files['english-cup-diameters'] = extra
    for name, checks in files.items():
        if name not in {'english-rock-dimensions', 'english-cup-groups', 'english-motifs', 'english-cup-diameters',
                        'welsh-rock-dimensions', 'welsh-cup-reports', 'welsh-cup-measurements'}:
            raise ValueError('Unexpected measurement table')
        data = (directory / f'{name}.csv').read_bytes().replace(b'\r\n', b'\n')
        rows = list(csv.DictReader(StringIO(data.decode())))
        if (not name.startswith(prefix + '-') or len(rows) != checks['records'] or not rows
                or sha256(data).hexdigest() != checks['sha256']):
            raise ValueError(f'Invalid measurement inventory for {name}')
        yield name, rows


def tables(directory, registers):
    rows = {table: [] for table in COLUMNS}
    seen, spans = set(), defaultdict(list)
    for prefix, (sites, digest) in registers.items():
        for name, data in checked_files(directory, prefix, digest):
            for r in data:
                key, site = r['record_id'], r['site_observation_id']
                if (None in r or None in r.values() or site not in sites or key in seen
                        or not re.fullmatch('[a-f0-9]{32}', key) or r.get('item', '') not in ('', 'A', 'B')
                        or not re.fullmatch('[a-f0-9]{64}', r['evidence_sha256'])
                        or not 0 <= int(r['field_start']) < int(r['field_end'])):
                    raise ValueError(f'Unlinked or repeated entry in {name}')
                seen.add(key)
                for field in NUMBERS & r.keys():
                    if r[field]:
                        r[field] = int(r[field])
                        if r[field] < 1:
                            raise ValueError('Invalid physical measurement or quantity')
                if r.get(BOUNDS[0]) and r.get(BOUNDS[1]) and r[BOUNDS[0]] > r[BOUNDS[1]]:
                    raise ValueError('Inverted diameter interval')
                if name.endswith('rock-dimensions'):
                    table = 'rock_dimensions'
                    r.setdefault('extent', 'as_reported')
                    if not r[AXES[0]] or not r[AXES[1]] or any((r[k] or 0) > 50000 for k in AXES):
                        raise ValueError('Invalid rock dimensions')
                elif 'cup_report_id' in r:
                    table = 'cup_measurements'
                    r.setdefault('subject', 'cup')
                    if 'precision' in r:
                        r['qualifier'] = r['precision']
                    if (not r.get('diameter_mm') and not r.get('diameter_max_mm')
                            or r.get('depth_mm') and r['depth_mm'] >= r['diameter_mm']):
                        raise ValueError('Invalid cup measurements')
                else:
                    table = 'cup_reports'
                    spans[site].append((int(r['field_start']), int(r['field_end'])))
                    r.setdefault('qualifier', 'exact')
                    fields = tuple(k for k in QUANTITIES if r.get(k))
                    if (r['reported_category'] != 'cup_mark' or QUALIFIERS.get(r['qualifier']) != fields
                            or name == 'english-motifs' and r['reported_count'] != 1
                            or name == 'english-cup-groups' and r['reported_count'] == 1
                            or r.get('low') and r.get('high') and r['low'] >= r['high']):
                        raise ValueError('Mismatched count and qualifier')
                rows[table].append({k: r.get(k) or None for k in COLUMNS[table]})
    for records in spans.values():
        records.sort()
        if any(a[1] > b[0] for a, b in zip(records, records[1:])):
            raise ValueError('Overlapping cup reports')
    verify_parents(rows)
    return rows


def verify_parents(rows):
    for parent, child, field in [('rock_dimensions', 'cup_reports', 'support_record_id'),
                                 ('cup_reports', 'cup_measurements', 'cup_report_id')]:
        parents = {r['record_id']: (r['site_observation_id'], r['item']) for r in rows[parent]}
        for r in rows[child]:
            if not r[field] and field == 'support_record_id':
                continue
            if parents.get(r[field]) != (r['site_observation_id'], r['item']):
                raise ValueError(f'Unlinked or conflicting {field}')
