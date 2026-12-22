"""UK survey records. Keep sites, panels and reported categories distinct."""
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


NRHE = 'nrhe_scotland_rock_art'
BUNDLE = 'britain.zip'
ERA = 'era_public_panels'
SCRAP = 'scrap_study_panels'
NISMR = 'northern_ireland_smr'
NHLE = 'nhle_scheduled_rock_art'
CADW = 'cadw_scheduled_rock_art'
NMRW = 'nmrw_cup_marked_stones'
SOURCES = {
    NRHE: ('rock_art_site', 'https://inspire.hes.scot/AtomService/DATA/Canmore_Points.zip',
           'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/',
           ('nrhe-scotland-rock-art.csv',)),
    ERA: ('rock_art_surface', 'https://doi.org/10.5284/1138794',
          'https://archaeologydataservice.ac.uk/about/policies/use-access-to-data/ads-terms-of-use-and-access/',
          ('ERA_PANELS.csv', 'ERA_MOTIFS.csv', 'ERA_MOTIF_TYPES.csv')),
    SCRAP: ('rock_art_surface', 'https://doi.org/10.1186/s40494-024-01183-8',
            'https://www.nature.com/articles/s40494-024-01183-8', ('scrap-study-panels.csv',)),
    NISMR: ('rock_art_site', 'https://www.communities-ni.gov.uk/publications/historic-environment-digital-datasets',
            'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/',
            ('northern-ireland-smr.csv',)),
    NHLE: ('rock_art_site', 'https://www.arcgis.com/home/item.html?id=767f279327a24845bf47dfe5eae9862b',
           'https://historicengland.org.uk/terms/website-terms-conditions/open-data-hub/',
           ('nhle-scheduled-rock-art.csv',)),
    CADW: ('rock_art_site', 'https://datamap.gov.wales/layers/inspire-wg:Cadw_SAM',
           'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/',
           ('cadw-scheduled-rock-art.csv',)),
    NMRW: ('rock_art_site', 'https://datamap.gov.wales/layers/geonode:rcahmw_nmrw_terrestrialsites_rcahmw_bng',
           'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/',
           ('nmrw-cup-marked-stones.csv',)),
}
NATIONS = {NRHE: 'Scotland', SCRAP: 'Scotland', NISMR: 'Northern Ireland', NHLE: 'England',
           CADW: 'Wales', NMRW: 'Wales'}
DIRECTORY = Path(__file__).with_name('source-inventories')
FIELDS = ('id', 'code', 'name', 'number', 'region', 'type', 'canmore_id', 'motifs')
ROCK_ART = re.compile(r'\b(?:CUP (?:AND RING )?MARKED (?:STONE|ROCK)|PICTISH SYMBOL STONE)\b')
NI_MARKS = re.compile(r'\bcup[ -](?:(?:and|&)[ -]ring[ -])?marked\b', re.I)
ENGLISH_MARKS = re.compile(r'\b(?:cups?\b|cupmark|rock art\b|(?:carved|incised) (?:bedrock|rock|boulder)|'
                           r'prehistoric carved stone|grooved rock|rock with (?:parallel grooves|complex carving)|'
                           r'carving on a rock outcrop)', re.I)


def public_id(source, record):
    return uuid5(NAMESPACE_URL, f'{SOURCES[source][1]}#{source}/{record}').hex


def inventories():
    for source, (_, _, _, names) in SOURCES.items():
        if source == ERA:
            continue
        name, = names
        yield source, {name: (DIRECTORY / name).read_bytes().replace(b'\r\n', b'\n')}


def observations(files):
    (name,) = files
    source, = (s for s, spec in SOURCES.items() if name in spec[3])
    rows = csv.DictReader(io.StringIO(files[name].decode('utf-8')))
    extra = ('name_cy', 'recorded_period') if source in (CADW, NMRW) else ()
    if tuple(rows.fieldnames or ()) != FIELDS + extra:
        raise ValueError(f'Invalid British survey header: {name}')
    seen, codes = set(), set()
    for row in rows:
        record, code, site = row['id'], row['code'], row['canmore_id']
        pattern = r'[A-Z]{3}[0-9]{3}:[0-9]{3}' if source == NISMR else '[1-9][0-9]*'
        if (None in row or None in row.values() or not row['name'].strip() or not row['region'].strip()
                or not re.fullmatch(pattern, record) or record in seen or not code or code in codes
                or (site and not re.fullmatch('[1-9][0-9]*', site))):
            raise ValueError(f'Invalid or repeated British survey record: {name} {record}')
        if source in (NHLE, CADW, NMRW):
            if site or row['motifs'] or row['number'] != code or (source != CADW and code != record):
                raise ValueError(f'Invalid register identity: {source} {record}')
            if source == NHLE:
                ok = (re.fullmatch('[1-9][0-9]{6}', record) and ENGLISH_MARKS.search(row['type'])
                      and row['type'].casefold() in row['name'].casefold())
            elif source == CADW:
                ok = (re.fullmatch('[A-Z]{2}[0-9]{3}', code)
                      and (NI_MARKS.search(row['name']) or row['type'] == 'Cup Marked Stone'))
            else:
                ok = 'CUP MARKED STONE' in row['type'].split('; ')
            if not ok:
                raise ValueError(f'Invalid rock-art designation: {source} {record}')
        elif source == NISMR:
            if (code.replace(' ', '') != record or site or row['motifs'] or row['number']
                    or not NI_MARKS.search(row['type'] + ' ' + row['name'])):
                raise ValueError(f'Invalid Northern Ireland SMR record: {record}')
        elif source == NRHE:
            if site != record or not ROCK_ART.search(row['type']) or row['motifs'] or row['number']:
                raise ValueError(f'Invalid NRHE site: {record}')
        else:
            if code != record:
                raise ValueError(f'Invalid British panel identity: {record}')
            pairs = json.loads(row['motifs'])
            if (not isinstance(pairs, list) or not pairs
                    or any(not isinstance(p, list) or len(p) != 3 or not isinstance(p[1], str) or not p[1].strip()
                           or not isinstance(p[0], str)
                           or type(p[2]) is not int or p[2] < 1 for p in pairs)
                    or len({p[0] or p[1] for p in pairs}) != len(pairs)):
                raise ValueError(f'Invalid reported categories: {record}')
        seen.add(record)
        codes.add(code)
        attrs = {k: row[k] or None for k in ('name', 'number', 'region', 'type', 'canmore_id')}
        attrs['country'] = 'GB'
        attrs.update({k: row[k] or None for k in extra})
        attrs['nation'] = NATIONS[source]
        if source == NRHE:
            attrs['record_url'] = f'https://www.trove.scot/place/{record}'
        elif source == NHLE:
            attrs['record_url'] = f'https://historicengland.org.uk/listing/the-list/list-entry/{record}'
        elif source == NMRW:
            attrs['record_url'] = f'https://coflein.gov.uk/en/sites/{record}'
        elif source == CADW:
            attrs['record_url'] = ('https://cadwpublicapifrontdoor-ggbpcpb6fjfucbbe.a02.azurefd.net/'
                                   f'reports/sam/FullReport?lang=en&id={record}')
        yield record, code, site or '', 'unique', None, json.dumps(attrs, ensure_ascii=False, sort_keys=True)
    if not seen:
        raise ValueError(f'Empty British survey: {name}')


def csv_data(rows):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator='\n')
    for row in rows:
        if any(isinstance(v, str) and v.lstrip().startswith(('=', '+', '@', '-')) for v in row):
            raise ValueError('Unsafe CSV cell in British survey')
        writer.writerow(row)
    return stream.getvalue().encode()


def public_bundle(path):
    records = [('observation_id', 'record_kind', 'nation', 'region', 'name', 'number', 'source_type',
                'site_observation_id', 'survey', 'name_cy', 'recorded_period')]
    counts = [('panel_observation_id', 'category_code', 'reported_category', 'reported_count')]
    site_ids, ids = set(), set()
    provenance = json.loads((DIRECTORY / 'britain-sources.json').read_bytes())
    for source, files in inventories():
        kind, _, _, (name,) = SOURCES[source]
        data = files[name]
        if provenance[source]['inventory_sha256'] != sha256(data).hexdigest():
            raise ValueError(f'British survey checksum mismatch: {source}')
        survey = provenance[source]['survey']
        before = len(records)
        for obs, row in zip(observations(files), csv.DictReader(io.StringIO(data.decode())), strict=True):
            record, _, site, _, _, attrs = obs
            key = public_id(source, record)
            if key in ids:
                raise ValueError('Repeated British public ID')
            ids.add(key)
            if source == NRHE:
                site_ids.add(record)
            parent = public_id(NRHE, site) if source != NRHE and site in site_ids else ''
            records.append((key, kind, json.loads(attrs)['nation'], row['region'], row['name'], row['number'],
                            row['type'], parent, survey, row.get('name_cy', ''), row.get('recorded_period', '')))
            for code, category, count in json.loads(row['motifs'] or '[]'):
                counts.append((key, code, category, count))
        if len(records) - before != provenance[source]['records']:
            raise ValueError(f'British survey record count mismatch: {source}')
    meta = {
        'records': len(records) - 1, 'count_rows': len(counts) - 1,
        'units': 'One record per register entry or survey panel. Designations can cover groups, and registers '
                 'can describe the same stone. Categories on the same panel can overlap. '
                 'Reported counts already appear in the catalogue and must not be added to its totals. '
                 'A site link is present only for an exact register ID match.',
        'surveys': [{k: p[k] for k in ('survey', 'source', 'terms', 'sub_licences', 'scope', 'records') if k in p}
                    for p in provenance.values()],
    }
    with ZipFile(path, 'w') as archive:
        for name, data in [('records.csv', csv_data(records)), ('panel-counts.csv', csv_data(counts)),
                           ('metadata.json', (json.dumps(meta, ensure_ascii=False, indent=2) + '\n').encode())]:
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    reported = {}
    for panel, _, category, amount in counts[1:]:
        reported.setdefault(panel, []).append([category, amount])
    linked = {}
    for key, _, _, _, _, _, _, parent, *_ in records[1:]:
        if parent:
            linked[parent] = linked.get(parent, 0) + 1
    index = []
    for key, kind, nation, region, name, number, description, parent, survey, welsh, period in records[1:]:
        detail = dict(name=name, name_cy=welsh, region=region, number=number, survey=survey, record_kind=kind,
                      source_type=description, recorded_period=period, site_observation_id=parent,
                      panel_counts=reported.get(key, []), linked_panels=linked.get(key, 0))
        index.append([key, nation, None, detail])
    index.sort(key=lambda r: (r[3]['name'].casefold(), r[0]))
    path.with_suffix('.json').write_text(json.dumps(index, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    return ids
