"""Replay the field and measurement inventory from the pinned national GeoPackage."""
import argparse
from collections import Counter
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research import sweden as se
from research.sweden import (CONDITION, KIND, MATERIAL, METADATA, RAW_FIELDS, SCOPE, SERIES,
                             SHA, SNAPSHOT, SOURCE, TERMS, TYPES, WARNINGS, require)

def digest(path):
    h = sha256()
    with path.open('rb') as file:
        for block in iter(lambda: file.read(2**20), b''):
            h.update(block)
    return h.hexdigest()


def flag(text):
    if not text or not text.strip():
        return 'missing'
    if 'kvalitetssäkrad' in text.lower():
        return 'quality_warning'
    if '?' in text:
        return 'question_mark'
    return 'no_flag'


def load(gpkg, sites):
    conn = sqlite3.connect(gpkg.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA query_only=ON')
    conn.execute('PRAGMA cache_size=-80000')
    counts = Counter()
    records, sizes = [], []
    with (se.DIRECTORY / 'bohuslan-report-16.csv').open(encoding='utf8') as stream:
        omit = {r['kmr_lamning_id'] for r in csv.DictReader(stream)}
    try:
        for row in conn.execute("""
            SELECT l.uuid,l.fid AS site_fid,e.fid AS feature_fid,e.id AS feature_id,
                   e.ingaendelamning_id,l.lamningsnummer AS register_number,l.raa_nummer AS raa_number,
                   l.lan AS county,l.kommun AS municipality,l.socken AS parish,
                   l.lamningstyp AS record_type,l.skadestatus AS condition,e.varde AS source_category,
                   l.beskrivning,l.aktualitetstatus,l.antikvariskbedomning
            FROM egenskap e JOIN lamning l ON l.uuid=e.lamning_uuid
            WHERE e.typ='Figurtyp'
            ORDER BY l.lamningsnummer,e.varde"""):
            if row['record_type'] not in MATERIAL:
                counts['other_site_type'] += 1
                continue
            require(row['ingaendelamning_id'] is None, 'Unexpected subcomponent scope')
            if row['aktualitetstatus'] != 'Bekräftad i fält':
                counts['not_confirmed_in_field'] += 1
                continue
            if row['antikvariskbedomning'] != 'Fornlämning':
                counts['not_classed_as_ancient_monument'] += 1
                continue
            if row['condition'] == 'Förstörd':
                counts['destroyed'] += 1
                continue
            if row['register_number'] not in sites:
                counts['not_on_map'] += 1
                continue
            entry = {k: row[k] for k in RAW_FIELDS if k in row.keys()}
            entry['category'] = TYPES[row['source_category']][0]
            entry['description_flag'] = flag(row['beskrivning'])
            entry['raa_number'] = entry['raa_number'] or ''
            records.append(entry)
            if (entry['category'] == 'cup_mark' and entry['record_type'] == 'Hällristning'
                    and entry['description_flag'] == 'no_flag' and entry['register_number'] not in omit):
                size = cup_size(row['beskrivning'])
                if size:
                    sizes.append((row['uuid'], *size))
    finally:
        conn.close()
    return records, counts, sizes


NUMBER = r'(?:0[.,]\d{1,2}|[1-9]\d{0,2}(?:[.,]\d{1,2})?)'
DASH = r'[ \t]*[-–−][ \t]*'
SUBJECT = r'(?:(?P<single>skålgrop(?:en)?|älvkvarn(?:en)?)|skålgropar(?:na)?|älvkvarnar(?:na)?)'
QUALITY = re.compile(r'\?|kvalitetssäkrad|\b(?:eventuell|osäk|troligen|möjlig|förmodligen|förstörd|vittringsgrop|naturlig|geologisk|sentida|nyhuggen|borrhål|modern|ej\s+skålgrop|äldre\s+beskrivning\s*:)', re.I)
START = re.compile(r'^(?:hällristning(?:en)?|skålgropsförekomst(?:en)?|älvkvarnsförekomst(?:en)?)\b', re.I)
MORE = re.compile(r'\b(?:[1-9][0-9]?|[a-f])\)(?=\s|[A-ZÅÄÖ])|\b(?:[2-9]\d*|två|tre|flera)\s+(?:hällristnings|ristnings)?(?:ytor|hällar|block|förekomster)\b', re.I)
PAIR = re.compile(
    rf'\b{SUBJECT}(?:\s*,\s*|\.\s+(?:Dessa|Den|De)\s+är\s+|\s+(?:är\s+)?)'
    rf'(?P<dmin>{NUMBER})(?:{DASH}(?P<dmax>{NUMBER}))?\s*(?P<du>cm|mm)\s*(?:i\s+)?diam(?:eter)?\.?'
    rf'\s+och\s+(?P<zmin>{NUMBER})(?:{DASH}(?P<zmax>{NUMBER}))?\s*(?P<zu>cm|mm)\s*(?:i\s+)?dj(?:up(?:a)?)?\b'
    r'(?=[.,)]|\s|$)', re.I)


def convert(value, unit):
    size = Decimal(value.replace(',', '.')) * (10 if unit.lower() == 'cm' else 1)
    return int(size) if size == int(size) else None


def cup_size(text):
    if not text or not START.match(text) or QUALITY.search(text) or MORE.search(text):
        return
    found = list(PAIR.finditer(text))
    if len(found) != 1:
        return
    match = found[0]
    if match.start() >= 500 or text[match.start() - 1] not in ' \n':
        return
    if len(re.findall(r'\bdiam(?:eter)?\b', text, re.I)) != 1:
        return
    if match['single'] and (match['dmax'] or match['zmax']):
        return
    d0, d1 = (convert(match[k] or match['dmin'], match['du']) for k in ['dmin', 'dmax'])
    z0, z1 = (convert(match[k] or match['zmin'], match['zu']) for k in ['zmin', 'zmax'])
    if not all([d0, d1, z0, z1]) or not (10 <= d0 <= d1 <= 300 and 1 <= z0 <= z1 < d0 and z1 <= 110):
        return
    if (match['dmax'] and d0 == d1) or (match['zmax'] and z0 == z1):
        return
    scope = 'single_cup' if match['single'] else 'cup_group'
    return scope, d0, d1, z0, z1, match.start(), match.end(), sha256(match[0].encode()).hexdigest()


def write_csv(path, header, payload):
    with path.open('w', encoding='utf-8', newline='') as output:
        writer = csv.writer(output, lineterminator='\n')
        writer.writerow(header)
        writer.writerows(payload)


def main(gpkg, register, out):
    require(digest(gpkg) == SHA, 'Unexpected KMR snapshot')
    sites = se.register_index(register)
    rows, omitted, sizes = load(gpkg, sites)
    require(len(rows) == 27495 and len(rows) + sum(omitted.values()) == 29597,
            'Unexpected extraction size. Recheck the map join.')
    require(len({row['uuid'] for row in rows}) == 19510 and set(TYPES) == {r['source_category'] for r in rows},
            'Unexpected coverage')
    public = list(se.checked(rows, sites))
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / SNAPSHOT, RAW_FIELDS, ([r[k] for k in RAW_FIELDS] for r in rows))
    write_csv(out / se.SIZES, se.SIZE_FIELDS, sizes)
    with (out / SNAPSHOT).open(encoding='utf-8', newline='') as f:
        require(list(se.checked(csv.DictReader(f), sites)) == public, 'CSV round trip altered the observations')
    meta = {
        'schema': 1, 'source': SOURCE, 'url': SERIES, 'terms': TERMS, 'source_sha256': SHA,
        'last_modified': '2026-12-22T05:02:44Z', 'kind': KIND, 'scope': SCOPE,
        'field': 'egenskap.varde', 'category_field': 'egenskap.typ=Figurtyp',
        'join': 'egenskap.lamning_uuid=lamning.uuid, ingaendelamning_id NULL',
        'criteria': {'aktualitetstatus': 'Bekräftad i fält', 'antikvariskbedomning': 'Fornlämning',
                     'except_skadestatus': 'Förstörd',
                     'map_match': ['register_number', 'parent_uuid', 'site_label', 'record_type']},
        'unit': 'One recorded site and feature type. No number of carvings is given. A single site can have several types. Only explicit codes are included. A missing code does not indicate absence.',
        'warnings': 'A description flag applies to the prose field. The registered type is recorded independently. No prose is used to infer a type.',
        'categories': {raw: {'key': token, 'label': label} for raw, (token, label) in TYPES.items()},
        'site_types': MATERIAL, 'conditions': CONDITION, 'description_flags': WARNINGS,
        'sites': len({r['uuid'] for r in rows}), 'observations': len(rows), 'omitted': omitted,
        'frequencies': {key: Counter(row[key] for row in rows) for key in
                        ('record_type', 'category', 'description_flag', 'condition', 'county')},
        'inventory_sha256': digest(out / SNAPSHOT), 'public_sha256': sha256(se.csv_data([se.PUB_FIELDS, *sorted(public)])).hexdigest(),
        'cup_profiles': len(sizes), 'cup_profiles_sha256': digest(out / se.SIZES),
    }
    (out / METADATA).write_text(json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=2) + '\n',
                               encoding='utf-8')
    print(meta['observations'], 'recorded types at', meta['sites'], 'mapped sites', omitted)
    print(meta['frequencies']['description_flag'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gpkg', type=Path)
    parser.add_argument('register', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    main(args.gpkg, args.register, args.out)
