"""Registered features, cup sizes, named surfaces and counts at Swedish rock art sites."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
from uuid import UUID, NAMESPACE_URL, uuid5
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from .britain import csv_data

DIRECTORY = Path(__file__).with_name('source-inventories')
REGISTER = DIRECTORY.parents[2] / 'website/atlas/register.json'
BUNDLE = 'sweden.zip'
SIZES = 'kmr-cup-sizes.csv'
SOURCE = 'kmr_site_feature_types'
SERIES = 'https://pub.raa.se/nedladdning/datauttag/lamningar_v1/l%C3%A4mningar_sverige.gpkg'
TERMS = 'https://www.raa.se/hitta-information/oppna-data/riksantikvarieambetets-oppna-data/'
SHA = '65d66ed848161e567825e031a8c5bae53c070d72f438f6f0a5a29e438a286cf9'
SCOPE = 'register_site'
KIND = 'site_motif_presence'
SNAPSHOT = 'kmr-site-types.csv'
METADATA = 'kmr-site-types.json'
PUBLIC = 'site-types.csv'
TYPES = {
    'Avlång fördjupning': ('elongated_depression', 'Elongated depression'),
    'Cirkelfigur': ('circle', 'Circular figure'),
    'Djurfigur': ('animal', 'Animal figure'),
    'Fiskfigur': ('fish', 'Fish'),
    'Fotsula': ('footprint', 'Footprint'),
    'Fågelfigur': ('bird', 'Bird'),
    'Färgfält': ('colour_patch', 'Patch of colour'),
    'Människofigur': ('human', 'Human figure'),
    'Obestämbar figur': ('undetermined', 'Unidentified figure'),
    'Plöjare/årderfigur': ('plough', 'Ploughman or ard'),
    'Ramfigur': ('frame', 'Frame figure'),
    'Redskapsfigur': ('tool', 'Tool'),
    'Rännformig fördjupning': ('channel_depression', 'Channel-shaped depression'),
    'Skeppsfigur': ('ship', 'Ship'),
    'Skålgrop/älvkvarn': ('cup_mark', 'Cup mark'),
    'Slipad, oval fördjupning': ('ground_oval_depression', 'Ground oval depression'),
    'Slipränna': ('grinding_groove', 'Grinding groove'),
    'Slipyta': ('grinding_surface', 'Grinding surface'),
    'Spårstämpel': ('track', 'Track mark'),
    'Trädfigur': ('tree', 'Tree'),
    'Vagnsfigur': ('cart', 'Cart'),
    'Vapenfigur': ('weapon', 'Weapon'),
    'Övrig bestämbar figur': ('other_identifiable', 'Other identifiable figure'),
}
MATERIAL = {'Hällristning': 'Rock carving', 'Hällmålning': 'Rock painting'}
CONDITION = {
    'Ej skadad': 'Undamaged',
    'Ringa åverkan': 'Minor damage',
    'Åverkan': 'Damaged',
    'Grov skada': 'Severe damage',
    'Okänd': 'Unknown',
}
WARNINGS = {
    'quality_warning': 'Quality warning in description',
    'question_mark': 'Question mark in description',
    'missing': 'No description',
    'no_flag': 'No warning detected',
}
NUM = re.compile(r'L[0-9]{4}:[0-9]+')
RAW_FIELDS = ('uuid', 'site_fid', 'feature_fid', 'feature_id', 'register_number', 'raa_number', 'county',
              'municipality', 'parish', 'record_type', 'condition', 'source_category', 'category',
              'description_flag')
PUB_FIELDS = ('observation_id', 'register_id', 'site_label', 'county', 'municipality', 'parish',
              'site_type', 'feature_type', 'condition', 'description_status')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def register_index(path):
    data = json.loads(path.read_bytes())
    fields = data['fields']
    sites = {}
    for row in data['rows']:
        site = dict(zip(fields, row, strict=True))
        if not site['id'].startswith('raa:'):
            continue
        key = site['id'][4:]
        require(site['country'] == 'SE' and NUM.fullmatch(key) and key not in sites, 'Conflicting map ID')
        sites[key] = site
    return sites


def observation_id(parent, category):
    return public_id(SOURCE, record_id(parent, category))


def record_id(parent, category):
    return f'raa_kmr:{parent}:type:{category}'


def public_id(source, record):
    require(source in SOURCES, 'Unknown Swedish series')
    return uuid5(NAMESPACE_URL, f'{SERIES}#{source}/{record}').hex


SIZE_FIELDS = ('uuid', 'scope', 'diameter_min_mm', 'diameter_max_mm', 'depth_min_mm', 'depth_max_mm',
               'field_start', 'field_end', 'phrase_sha256')
MEASURES = SIZE_FIELDS[2:6]
SIZE_PUBLIC = ('observation_id', 'scope', *MEASURES)
SURFACE = 'kmr_named_surfaces'
COUNT = 'kmr_feature_counts'
SURFACES = 'kmr-surfaces.csv'
COUNTS = 'kmr-feature-counts.csv'
REPORTS = 'kmr-surfaces-counts.json'
BASE = ('uuid', 'register_number', 'site_fid', 'description_sha256')
SURFACE_FIELDS = (*BASE, 'surface_label', 'declared_surfaces', 'total_start', 'total_end', 'label_start',
                  'label_end', 'first_mm', 'second_mm', 'precision', 'dimension_start', 'dimension_end')
COUNT_FIELDS = (*BASE, 'surface_label', 'category', 'quantity', 'term_id', 'count_start', 'count_end', 'site_category')
PUB_SURF = ('observation_id', 'register_id', 'site_label', 'surface_label', 'declared_surfaces',
            'first_mm', 'second_mm', 'precision')
PUB_COUNT = ('observation_id', 'register_id', 'site_label', 'scope', 'surface_observation_id',
             'surface_label', 'feature_observation_id', 'feature_type', 'reported_count')
SUBUNIT = 'named_surface'
SOURCES = {
    SOURCE: (KIND, SERIES, TERMS, (SNAPSHOT, SIZES, METADATA)),
    SURFACE: ('rock_art_surface', SERIES, TERMS, (SNAPSHOT, METADATA, SURFACES, REPORTS)),
    COUNT: ('panel_motif_count', SERIES, TERMS, (SNAPSHOT, METADATA, SURFACES, COUNTS, REPORTS)),
}
LABELS = {key: label for key, label in TYPES.values()}
LABELS.update({SUBUNIT: 'Carved surface', 'channel': 'Channel', 'ring': 'Ring'})

NUMERIC = {
    'skepp': ('ship', 'Ship', 'ship'),
    'skeppsfigurer': ('ship', 'Ship', 'ship'),
    'människofigurer': ('human', 'Human figure', 'human'),
    'människor': ('human', 'Human figure', 'human'),
    'djurfigurer': ('animal', 'Animal figure', 'animal'),
    'djur': ('animal', 'Animal figure', 'animal'),
    'fotsulor': ('footprint', 'Footprint', 'footprint'),
    'fotsulefigurer': ('footprint', 'Footprint', 'footprint'),
    'fågelfigurer': ('bird', 'Bird', 'bird'),
    'vagnsfigurer': ('cart', 'Cart', 'cart'),
    'vagnar': ('cart', 'Cart', 'cart'),
    'obestämbara figurer': ('undetermined', 'Unidentified figure', 'undetermined'),
    'rännor': ('channel', 'Channel', 'channel_depression'),
    'rännformiga fördjupningar': ('channel_depression', 'Channel-shaped depression', 'channel_depression'),
    'sliprännor': ('grinding_groove', 'Grinding groove', 'grinding_groove'),
    'slipytor': ('grinding_surface', 'Grinding surface', 'grinding_surface'),
    'avlånga fördjupningar': ('elongated_depression', 'Elongated depression', 'elongated_depression'),
    'ramfigurer': ('frame', 'Frame figure', 'frame'),
    'spårstämplar': ('track', 'Track mark', 'track'),
    'cirkelfigurer': ('circle', 'Circular figure', 'circle'),
    'cirklar': ('circle', 'Circular figure', 'circle'),
    'ringfigurer': ('ring', 'Ring', 'circle'),
    'ringar': ('ring', 'Ring', 'circle'),
    'skålgropar': ('cup_mark', 'Cup mark', 'cup_mark'),
    'älvkvarnar': ('cup_mark', 'Cup mark', 'cup_mark'),
}

TERM_IDS = {term: str(i) for i, term in enumerate(sorted(NUMERIC), 1)}
TERM_INDEX = {
    TERM_IDS[word]: {'word': word, 'category': token, 'label': label, 'site_category': broad}
    for word, (token, label, broad) in NUMERIC.items()
}


def surface_key(parent, surface):
    return f'raa_kmr:{parent}:surface:{surface}'


def count_key(parent, surface, category):
    scope = surface_key(parent, surface) if surface else 'raa_kmr:' + parent
    return f'{scope}:count:{category}'


def inventories():
    for source, (_, _, _, files) in SOURCES.items():
        yield source, {f: (DIRECTORY / f).read_bytes().replace(b'\r\n', b'\n') for f in files}


def checked(records, sites):
    seen, codes, labels = set(), set(), set()
    ids, fids = set(), set()
    parents = {}
    for row in records:
        parent = str(UUID(row['uuid']))
        code = row['register_number']
        raw = row['source_category']
        token, label = TYPES[raw]
        require(parent == row['uuid'] and NUM.fullmatch(code) and token == row['category'],
                f'Invalid identity or category at {code}')
        require((parent, token) not in seen and (code, token) not in codes, f'Duplicate feature at {code}')
        seen.add((parent, token))
        codes.add((code, token))
        source_id, source_fid = int(row['feature_id']), int(row['feature_fid'])
        require(min(source_id, source_fid, int(row['site_fid'])) > 0 and source_id not in ids
                and source_fid not in fids, f'Duplicate or invalid source IDs at {code}')
        ids.add(source_id)
        fids.add(source_fid)
        site_label = row['raa_number'] or code
        site = sites[code]
        require(site['source_url'].rstrip('/').split('/')[-1] == parent
                and site['motif_summary'] == row['record_type'] and site['name'].endswith(site_label),
                f'Conflicting map parent at {code}')
        geography = [row[k] for k in ('county', 'municipality', 'parish')]
        data = [parent, row['site_fid'], site_label, *geography, row['record_type'], row['condition'],
                row['description_flag']]
        require(all(geography) and parents.setdefault(code, data) == data, f'Conflicting context at {code}')
        identifier = observation_id(parent, token)
        require(identifier not in labels, f'Observation ID reused at {code}')
        labels.add(identifier)
        yield [identifier, 'raa:' + code, site_label, *geography, MATERIAL[row['record_type']], label,
               CONDITION[row['condition']], WARNINGS[row['description_flag']]]


def table(data, header):
    reader = csv.DictReader(StringIO(data.decode()))
    require(tuple(reader.fieldnames or ()) == header, 'Unexpected Swedish inventory columns')
    for r in reader:
        require(None not in r and None not in r.values(), 'Malformed Swedish inventory')
        yield r


def profiles(files, meta):
    raw = files[SIZES]
    require(meta['cup_profiles_sha256'] == sha256(raw).hexdigest(), 'Changed cup size inventory')
    result = {}
    for row in table(raw, SIZE_FIELDS):
        parent, scope = row['uuid'], row['scope']
        require(parent not in result and scope in {'single_cup', 'cup_group'}
                and 0 <= int(row['field_start']) < int(row['field_end'])
                and re.fullmatch('[0-9a-f]{64}', row['phrase_sha256']), 'Invalid cup size reference')
        a, b, c, d = (int(row[k]) for k in MEASURES)
        require(10 <= a <= b <= 300 and 1 <= c <= d < a and d <= 110
                and (scope == 'cup_group' or a == b and c == d), 'Invalid cup size limits')
        result[parent] = {**row, **dict(zip(MEASURES, (a, b, c, d)))}
    require(len(result) == meta['cup_profiles'], 'Incomplete Swedish cup sizes')
    return result


def entries(files):
    meta = json.loads(files[METADATA])
    require(meta['source'] == SOURCE and meta['source_sha256'] == SHA and meta['url'] == SERIES
            and meta['kind'] == KIND and meta['scope'] == SCOPE
            and meta['inventory_sha256'] == sha256(files[SNAPSHOT]).hexdigest(),
            'Unexpected Swedish site inventory')
    readings = profiles(files, meta)
    records = list(table(files[SNAPSHOT], RAW_FIELDS))
    require(len(records) == meta['observations'] and len({r['uuid'] for r in records}) == meta['sites']
            and Counter(r['category'] for r in records) == meta['frequencies']['category'],
            'Incomplete Swedish feature coverage')
    for row, view in zip(records, checked(records, register_index(REGISTER)), strict=True):
        profile = readings.pop(row['uuid'], None) if row['category'] == 'cup_mark' else None
        if profile:
            require(row['record_type'] == 'Hällristning' and row['description_flag'] == 'no_flag',
                    'Cup sizes require a carving site without description warnings')
        yield row, view, profile
    require(not readings, 'Unlinked cup size profile')


def report_entries(files):
    """Validate complete surface sequences, citations and links to the site feature inventory."""
    meta = json.loads(files[REPORTS])
    sites = json.loads(files[METADATA])
    require(meta['source_sha256'] == sites['source_sha256'] == SHA and meta['url'] == SERIES
            and sites['inventory_sha256'] == sha256(files[SNAPSHOT]).hexdigest()
            and meta['field'] == 'lamning.beskrivning', 'Unexpected Swedish report inventory')
    parents = {}
    categories = defaultdict(set)
    for row in table(files[SNAPSHOT], RAW_FIELDS):
        if row['record_type'] == 'Hällristning' and row['description_flag'] == 'no_flag':
            parent = row['uuid']
            parents[parent] = row
            categories[parent].add(row['category'])

    digests = {}

    def site(row):
        parent, code, digest = row['uuid'], row['register_number'], row['description_sha256']
        ref = parents.get(parent)
        require(ref and ref['register_number'] == code and ref['site_fid'] == row['site_fid']
                and re.fullmatch('[0-9a-f]{64}', digest) and digest == digests.setdefault(parent, digest),
                f'Conflicting site or description at {code}')
        return ['raa:' + code, ref['raa_number'] or code]

    def rows(source, filename, header, data):
        require(data['source'] == source and data['kind'] == SOURCES[source][0]
                and sha256(files[filename]).hexdigest() == data['inventory_sha256'],
                f'Changed inventory for {source}')
        records = list(table(files[filename], header))
        require(len(records) == data['rows'] and len({r['uuid'] for r in records}) == data['sites'],
                f'Incomplete inventory for {source}')
        return records

    info = meta['surfaces']
    grouped = defaultdict(list)
    for row in rows(SURFACE, SURFACES, SURFACE_FIELDS, info):
        grouped[row['uuid']].append(row)
    intervals = {}
    measured = 0
    for parent, group in grouped.items():
        group.sort(key=lambda r: int(r['label_start']))
        n = len(group)
        labels = [r['surface_label'] for r in group]
        require(2 <= n <= 99 and (labels == [str(i + 1) for i in range(n)] or
                (n <= 26 and labels == [chr(65 + i) for i in range(n)])),
                'Incomplete or out-of-order surface sequence')
        total = (int(group[0]['total_start']), int(group[0]['total_end']))
        for i, row in enumerate(group):
            ref = site(row)
            start, end = int(row['label_start']), int(row['label_end'])
            limit = int(group[i + 1]['label_start']) if i + 1 < n else float('inf')
            require(n == int(row['declared_surfaces']) and 0 <= total[0] < total[1] <= start < end <= limit
                    and total == (int(row['total_start']), int(row['total_end'])),
                    'Invalid surface heading or total')
            a = b = precision = None
            if any(row[k] for k in SURFACE_FIELDS[-5:]):
                a, b, precision = int(row['first_mm']), int(row['second_mm']), row['precision']
                require(0 < min(a, b) <= max(a, b) <= 100000 and precision in {'reported', 'approximate'}
                        and end <= int(row['dimension_start']) < int(row['dimension_end']) <= limit,
                        'Invalid surface dimensions')
                end = int(row['dimension_end'])
                measured += 1
            label = labels[i]
            record = surface_key(parent, label)
            key = public_id(SURFACE, record)
            intervals[parent, label] = (key, end, limit)
            if COUNTS not in files:
                attrs = {**row, 'scope': SUBUNIT, 'motif_class': SUBUNIT}
                yield record, attrs, [key, *ref, label, n, a, b, precision]
    require(measured == info['dimensions'] and info['scope'] == SUBUNIT, 'Incomplete surface dimensions')
    if COUNTS not in files:
        return

    info = meta['counts']
    require(info['terms'] == TERM_INDEX, 'Unexpected Swedish count vocabulary')
    seen = set()
    scopes, frequency = Counter(), Counter()
    for row in rows(COUNT, COUNTS, COUNT_FIELDS, info):
        ref = site(row)
        parent, label, token = row['uuid'], row['surface_label'], row['category']
        term = TERM_INDEX[row['term_id']]
        broad = row['site_category']
        n = int(row['quantity'])
        start, end = int(row['count_start']), int(row['count_end'])
        require(token == term['category'] and broad == term['site_category'] and broad in categories[parent]
                and 2 <= n <= 9999 and 0 <= start < end and (parent, label, broad) not in seen,
                'Invalid or repeated feature count')
        seen.add((parent, label, broad))
        if label:
            require((parent, label) in intervals, 'Unknown named surface for count')
            surface, lower, upper = intervals[parent, label]
            require(lower <= start < end <= upper, 'Count outside named surface')
        else:
            require(parent not in grouped and broad != 'cup_mark', 'Ambiguous or overlapping site count')
            surface = None
        scope = SUBUNIT if label else SCOPE
        scopes[scope] += 1
        frequency[token] += 1
        record = count_key(parent, label, token)
        attrs = {**row, 'scope': scope, 'motif_class': token}
        yield record, attrs, [public_id(COUNT, record), *ref, scope, surface, label or None,
                              observation_id(parent, broad), LABELS[token], n]
    require(frequency == info['by_category'] and scopes == info['by_scope'], 'Unexpected report totals')


def observations(files):
    if REPORTS in files:
        for record, attrs, view in report_entries(files):
            count = view[-1] if COUNTS in files else None
            yield record, attrs['register_number'], attrs['uuid'], 'unique', count, json.dumps(
                attrs, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        return
    for row, _, profile in entries(files):
        parent, code, category = row['uuid'], row['register_number'], row['category']
        record = record_id(parent, category)
        attributes = {**row, 'scope': SCOPE, 'motif_class': category}
        if profile:
            attributes['cup_profile'] = profile
        yield record, code, parent, 'unique', None, json.dumps(attributes, ensure_ascii=False,
                                                               sort_keys=True, separators=(',', ':'))


def public_bundle(path):
    inventory = dict(inventories())
    files = inventory[SOURCE]
    meta = json.loads(files[METADATA])
    sites, sizes, view, context = [], [], [], {}
    codes = defaultdict(list)
    for _, row, profile in entries(files):
        key, register, name, county, municipality, parish, medium, label, condition, status = row
        sites.append(row)
        codes[register].append(label)
        values = [profile[k] for k in SIZE_PUBLIC[1:]] if profile else [None] * (len(SIZE_PUBLIC) - 1)
        if profile:
            sizes.append([key, *values])
        detail = dict(name=name, register_id=register, county=county, municipality=municipality,
                      parish=parish, site_type=medium, condition=condition, description_status=status)
        context[register] = detail
        view.append([key, label, None, dict(detail, record_kind=KIND,
                                           **dict(zip(SIZE_PUBLIC[1:], values, strict=True)))])

    surfaces, counts = [], []
    for source, header, target in [(SURFACE, PUB_SURF, surfaces), (COUNT, PUB_COUNT, counts)]:
        for _, attrs, row in report_entries(inventory[source]):
            target.append(row)
            key, register, name = row[:3]
            require(context[register]['name'] == name, 'Conflicting site reference')
            details = dict(zip(header[3:], row[3:], strict=True))
            count = details.pop('reported_count', None)
            label = details.pop('feature_type', LABELS[attrs['motif_class']])
            detail = dict(context[register], record_kind=SOURCES[source][0], **details)
            view.append([key, label, count, detail])
    reports = json.loads(inventory[COUNT][REPORTS])

    summary = {'sites': len(codes), 'recorded_types': len(sites), 'unit': meta['unit'],
               'warnings': meta['warnings'], 'cup_profiles': len(sizes),
               'measurements': 'Diameter and depth in millimetres for one stated cup or group. Equal limits '
                               'indicate a reported value. Group intervals do not pair individual cups. '
                               'A missing profile means no measurement pair was selected.'}
    summary.update(named_surfaces=len(surfaces), measured_surfaces=reports['surfaces']['dimensions'],
                   surface_sites=reports['surfaces']['sites'], surface_unit=reports['surfaces']['unit'],
                   surface_dimensions=reports['surfaces']['scale'], reported_counts=len(counts),
                   count_sites=reports['counts']['sites'], counts_by_scope=reports['counts']['by_scope'],
                   count_unit=reports['counts']['unit'])
    data = csv_data([PUB_FIELDS, *sorted(sites)])
    require(sha256(data).hexdigest() == meta['public_sha256'], 'Changed public Swedish data')
    with ZipFile(path, 'w') as z:
        for name, content in [(PUBLIC, data), ('cup-sizes.csv', csv_data([SIZE_PUBLIC, *sorted(sizes)])),
                              ('surfaces.csv', csv_data([PUB_SURF, *sorted(surfaces)])),
                              ('feature-counts.csv', csv_data([PUB_COUNT, *sorted(counts)])),
                              ('metadata.json', (json.dumps(summary, indent=2) + '\n').encode())]:
            z.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    write_view(path.with_suffix('.json'), view)
    write_view(path.with_name('sweden-map.json'), {k: sorted(v) for k, v in codes.items()})
    ids = {row[0] for row in view}
    require(len(ids) == len(view), 'Non-unique Swedish public observations')
    return ids


def write_view(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + '\n',
                    encoding='utf-8', newline='\n')
