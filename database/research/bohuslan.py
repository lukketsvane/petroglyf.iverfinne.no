"""Numeric observations transcribed from the Bohuslän survey series."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import unicodedata
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


SOURCE = 'bohuslan_survey_counts'
SERIES = 'https://hallristning.se/r.html'
SNAPSHOT = 'bohuslan-counts.csv'
EVIDENCE = 'bohuslan-counts.json'
BUNDLE = 'bohuslan.zip'
DIRECTORY = Path(__file__).with_name('source-inventories')
SOURCES = {SOURCE: ('panel_motif_count', SERIES, SERIES, (SNAPSHOT, EVIDENCE))}
FIELDS = ('report_number', 'source_label', 'source_scope', 'reported_category',
          'reported_count', 'pdf_page', 'printed_page')
SCOPES = {'catalogue_entry', 'named_surface', 'multi_surface_total'}
CATEGORIES = set("""
    animal animal_track ard axe bent_line bird boat cart channel channel_depression circle cross
    cross_shape cup_and_ring cup_mark disc elongated_cup_mark elongated_depression footprint fragment
    frame hand hoofprint human leg_pair line line_or_fragment net other oval oval_cup_mark pecked_area
    plough ring ring_cross round_cup_mark serpent snake spear spiral square stroke sun_stand sword
    t_shape track tree undetermined undetermined_or_fragment wave_line weapon wheel wheel_cross
""".split())
LABELS = {name: name.replace('_', ' ').capitalize() for name in CATEGORIES}
LABELS.update(human='Human figure', cup_and_ring='Cup and ring', ard='Ard (scratch plough)')
PLATES = ('sweden-tossene-plates', 'sweden-bohuslan-plates-a', 'sweden-bohuslan-plates-b',
          'sweden-orust-lokeberg')


def inventories():
    yield SOURCE, {p: (DIRECTORY / p).read_bytes().replace(b'\r\n', b'\n') for p in (SNAPSHOT, EVIDENCE)}


def public_id(source, record):
    if source != SOURCE:
        raise ValueError('Unknown Bohuslän source')
    return uuid5(NAMESPACE_URL, f'{SERIES}#{source}/{record}').hex


def observations(files):
    raw = files[SNAPSHOT]
    metadata = json.loads(files[EVIDENCE])
    reports = metadata['reports']
    reader = csv.DictReader(StringIO(raw.decode('utf-8')))
    if (tuple(reader.fieldnames or ()) != FIELDS or sha256(raw).hexdigest() != metadata['inventory_sha256']
            or metadata['index'] != SERIES or not reports):
        raise ValueError('Invalid survey inventory or checksum')
    seen, parents = set(), {}
    totals = Counter()
    for row in reader:
        report, label, scope, category, raw_count, pdf, printed = (row[field] for field in FIELDS)
        source = reports.get(report)
        if (None in row or not source or scope not in SCOPES or category not in CATEGORIES
                or not all(re.fullmatch('[1-9][0-9]*', v or '') for v in (report, raw_count, pdf, printed))
                or not re.fullmatch(r'(?:[A-Za-zÅÄÖåäö-]+ \d+(?::\d+)?(?: Yta [A-Z0-9])?|L\d{4}:\d+)', label)
                or (' Yta ' in label) != (scope == 'named_surface')
                or not re.fullmatch('[a-f0-9]{64}', source['sha256'])
                or not source['url'].startswith('https://hallristning.se/')):
            raise ValueError(f'Invalid survey observation for {label}')
        plain = unicodedata.normalize('NFKD', label.lower()).encode('ascii', 'ignore').decode()
        slug = re.sub('[^a-z0-9]+', '-', plain)
        parent = f'bohuslan:{slug}'
        identity = report, label, scope, pdf, printed
        if parents.setdefault(parent, identity) != identity or (parent, category) in seen:
            raise ValueError(f'Conflicting or repeated category at {label}')
        seen.add((parent, category))
        totals[report] += 1
        attrs = {'country': 'SE', 'scope': scope, 'motif_class': category, 'report_number': int(report),
                 'pdf_page': int(pdf), 'printed_page': int(printed), 'report_url': source['url'],
                 'report_sha256': source['sha256']}
        yield (f'bohuslan-r{int(report):02}:{slug}:{category}', label, parent, 'unique', int(raw_count),
               json.dumps(attrs, ensure_ascii=False, sort_keys=True, separators=(',', ':')))
    contexts = Counter(r[0] for r in parents.values())
    if (not seen or totals != {k: s['counts'] for k, s in reports.items()}
            or contexts != {k: s['contexts'] for k, s in reports.items()}):
        raise ValueError('Incomplete Bohuslän survey inventory')


def links(lookup):
    by_observation = defaultdict(list)
    seen = set()
    for group in PLATES:
        entries = json.loads((DIRECTORY.parent / 'tracing-sources' / f'{group}.json').read_bytes())
        for trace in entries:
            if trace['id'] in seen:
                raise ValueError('Duplicate tracing reference')
            seen.add(trace['id'])
            category = {'anthropomorph': 'human', 'quadruped_other': 'animal'}.get(
                trace['motif_class'], trace['motif_class'])
            match = lookup.get((trace['site'], category))
            if not match or trace['source_sha256'] != match[2]:
                continue
            key, count, _ = match
            by_observation[key].append(trace['id'])
            if len(by_observation[key]) > count:
                raise ValueError(f"More tracings than reported for {trace['site']} {category}")
    return [(key, trace) for key in sorted(by_observation) for trace in sorted(by_observation[key])]


def public_bundle(path):
    _, files = next(inventories())
    records = [('observation_id', 'survey_entry', 'scope', 'reported_category', 'reported_count')]
    lookup = {}
    for record, label, _, _, count, raw in observations(files):
        key = public_id(SOURCE, record)
        attrs = json.loads(raw)
        category = attrs['motif_class']
        lookup[label, category] = (key, count, attrs['report_sha256'])
        records.append((key, label, attrs['scope'], category, count))
    matches = links(lookup)
    meta = {
        'records': len(lookup), 'survey_entries': len({entry for entry, _ in lookup}),
        'tracings': len(matches), 'linked_observations': len({k for k, _ in matches}),
        'units': 'Each observation is a reported count for one category. An entry may span multiple surfaces. '
                 'Only the same report, entry label and category are linked. Links identify examples already '
                 'covered by a count. Coverage is partial. Do not add drawings to counts or combine overlapping surveys.',
    }
    with ZipFile(path, 'w') as z:
        for name, rows in [('counts.csv', records), ('tracings.csv', [('observation_id', 'tracing_id'), *matches])]:
            data = StringIO()
            csv.writer(data, lineterminator='\n').writerows(rows)
            z.writestr(ZipInfo(name), data.getvalue().encode(), compress_type=ZIP_DEFLATED)
        z.writestr(ZipInfo('metadata.json'), json.dumps(meta, indent=2) + '\n', compress_type=ZIP_DEFLATED)
    linked = defaultdict(list)
    for key, trace in matches:
        linked[key].append(trace)
    index = [[key, LABELS[category], amount, dict(name=name, scope=scope, tracings=linked[key])]
             for key, name, scope, category, amount in records[1:]]
    path.with_suffix('.json').write_text(json.dumps(index, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    return {entry[0] for entry in records[1:]}
