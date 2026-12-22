import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from hmac import digest
import json
from pathlib import Path
from secrets import token_bytes

import pyarrow as pa
import pyarrow.parquet as pq

from . import bohuslan, britain, ireland, sweden
from .catalog import ARCHIVE, ATLAS, DATABASE, ROOT, connect_readonly, require, verify_inputs


KINDS = {
    'individual_motif': 'Individual motifs',
    'rock_art_site': 'Sites',
    'rock_art_rock': 'Rocks and outcrops',
    'rock_art_surface': 'Panels and surfaces',
    'rock_art_scene': 'Scenes',
    'rock_art_zone': 'Zones',
    'panel_motif_count': 'Motif-count observations',
    'rock_art_document': 'Archive documentation',
    'site_motif_presence': 'Recorded motif types at sites',
}
MOTIFS = {
    'animal': 'Animal', 'animal_track': 'Animal track', 'antelope': 'Antelope', 'anthropomorph': 'Human figure',
    'architectural_figure': 'Architectural figure', 'axe_weapon': 'Axe or weapon',
    'bear': 'Bear', 'bird': 'Bird', 'bird_track': 'Bird track', 'bison': 'Bison', 'boat': 'Boat', 'bovid': 'Bovid',
    'bronze_age_ship': 'Ship', 'brooch': 'Brooch', 'camel': 'Camel', 'canid': 'Canid', 'caprid': 'Caprid',
    'chariot': 'Chariot', 'chariot_plough': 'Chariot or plough',
    'circle': 'Circle', 'claviform': 'Claviform', 'corniform': 'Horned figure', 'cross': 'Cross', 'cup_mark': 'Cup mark', 'cupmark': 'Cup mark',
    'dagger': 'Dagger', 'deer': 'Deer', 'dot_grouping': 'Dot grouping', 'dromedary': 'Dromedary',
    'elephant': 'Elephant', 'equid': 'Equid', 'felid': 'Felid', 'fish': 'Fish', 'foot': 'Footprint',
    'footprint': 'Footprint',
    'gazelle': 'Gazelle',
    'geometric': 'Geometric', 'geometric_spiral': 'Spiral', 'geometric_star': 'Star', 'giraffe': 'Giraffe',
    'halberd': 'Halberd', 'hand': 'Hand', 'hand_stencil': 'Hand stencil', 'hartebeest': 'Hartebeest',
    'horse': 'Horse', 'human': 'Human figure', 'hunter_warrior': 'Hunter or warrior',
    'incised_symbol': 'Incised symbol', 'line': 'Line', 'lizard': 'Lizard', 'macropod_track': 'Macropod track',
    'mammoth': 'Mammoth', 'meander': 'Meander', 'monkey': 'Monkey', 'oryx': 'Oryx', 'ostrich': 'Ostrich',
    'plant': 'Plant figure', 'quadruped_other': 'Quadruped',
    'relief_symbol': 'Relief symbol', 'reticulated_topographic': 'Reticulated or topographic figure', 'rhinoceros': 'Rhinoceros', 'rider': 'Rider', 'ring': 'Ring', 'ring_cross': 'Ring cross',
    'scorpion': 'Scorpion', 'sheep': 'Sheep', 'shield': 'Shield', 'ship': 'Ship', 'snake': 'Snake',
    'spear': 'Spear', 'spiral': 'Spiral', 'stupa': 'Stupa',
    'tectiform': 'Tectiform', 'triangle': 'Triangle', 'unclassified': 'Unclassified',
    'weapon': 'Weapon', 'weapon_figure': 'Weapon figure', 'wheel_cross': 'Wheel cross', 'yoke': 'Yoke',
    'zoomorph': 'Animal figure',
}
SCHEMA = pa.schema([
    ('observation_id', pa.string()), ('record_kind', pa.string()),
    ('classification', pa.string()), ('reported_count', pa.int64()),
])


def catalogue_key(path):
    if not path.exists() and (ATLAS.parent / 'public' / 'catalogue-data' / 'manifest.json').is_file():
        raise ValueError('Restore the original private catalogue key before updating published observation IDs')
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open('xb') as stream:
            stream.write(token_bytes(32))
    except FileExistsError:
        pass
    key = path.read_bytes()
    require(len(key) == 32, 'Invalid public catalogue key')
    return key


def public_row(source, record, classification, count, key=None):
    if source == bohuslan.SOURCE:
        return bohuslan.public_id(source, record), bohuslan.LABELS[classification], count
    if source in sweden.SOURCES:
        return sweden.public_id(source, record), sweden.LABELS[classification], count
    if source in britain.SOURCES:
        return britain.public_id(source, record), None, count
    if source in ireland.SOURCES:
        return ireland.public_id(source, record), ireland.LABELS[classification], count
    require(key is not None, 'Missing historical catalogue key')
    identifier = digest(key, json.dumps([source, record], separators=(',', ':')).encode(), 'sha256')[:16].hex()
    return identifier, MOTIFS.get(classification), count


def export(db, key, output=None, parquet=None):
    rows = db.execute('''
        SELECT source_id, record_id, record_kind, identity_status, reported_count,
               CASE WHEN record_kind IN ('individual_motif', 'site_motif_presence') OR source_id IN ('kmr_cup_mark_counts', ?, ?, ?, ?)
                    THEN json_extract(attributes, '$.motif_class') END
        FROM source_observations JOIN external_sources USING (source_id)
    ''', (bohuslan.SOURCE, ireland.GROUPS, sweden.SURFACE, sweden.COUNT))
    groups = defaultdict(list)
    observed = Counter()
    ids = set()
    under_review = 0
    for source, record, kind, status, count, classification in rows:
        require(kind in KINDS, 'Unexpected catalogue record kind')
        if status == 'conflict':
            under_review += 1
            continue
        require(status == 'unique', 'Unexpected catalogue identity status')
        row = public_row(source, record, classification, count, key)
        identifier = row[0]
        require(identifier not in ids, 'Duplicate public observation identity')
        ids.add(identifier)
        observed[kind] += 1
        groups[kind].append(row)

    expected = dict(db.execute('''
        SELECT record_kind, count(*) FROM source_observations JOIN external_sources USING (source_id)
        WHERE identity_status = 'unique' GROUP BY record_kind
    '''))
    require(bool(ids) and observed == expected, 'Incomplete public catalogue')
    return write_outputs(groups, under_review, output, parquet)


def write_outputs(groups, under_review, output=None, parquet=None):
    total = sum(len(rows) for rows in groups.values())
    manifest = {'schema': 1, 'total': total, 'under_review': under_review, 'kinds': []}
    for kind, label in KINDS.items():
        if groups[kind]:
            groups[kind].sort()
            manifest['kinds'].append({'kind': kind, 'label': label, 'count': len(groups[kind]), 'file': f'{kind}.json'})
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
        with (output / 'catalogue.csv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(SCHEMA.names)
            for item in manifest['kinds']:
                kind = item['kind']
                (output / item['file']).write_text(json.dumps(groups[kind], separators=(',', ':')) + '\n', encoding='utf-8', newline='\n')
                writer.writerows((identifier, kind, classification, count) for identifier, classification, count in groups[kind])
        (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8', newline='\n')
    if parquet is not None:
        parquet.parent.mkdir(parents=True, exist_ok=True)
        with pq.ParquetWriter(parquet, SCHEMA, compression='zstd') as writer:
            for kind in KINDS:
                group = groups[kind]
                if group:
                    columns = list(zip(*group))
                    writer.write_table(pa.Table.from_arrays([columns[0], [kind] * len(group), columns[1], columns[2]], schema=SCHEMA))
    return manifest


def validate_table(table):
    require(table.schema == SCHEMA, 'Unexpected public catalogue fields')
    ids = table['observation_id'].to_pylist()
    require(len(ids) == len(set(ids)) and all(value and len(value) == 32 and all(c in '0123456789abcdef' for c in value) for value in ids),
            'Invalid public catalogue IDs')
    require(set(table['record_kind'].to_pylist()) <= KINDS.keys(), 'Unexpected public catalogue record kind')
    labels = {None, *MOTIFS.values(), *bohuslan.LABELS.values(), *ireland.LABELS.values(), *sweden.LABELS.values()}
    require(set(table['classification'].to_pylist()) <= labels, 'Unexpected public catalogue classification')
    require(all(count is None or count > 0 for count in table['reported_count'].to_pylist()), 'Invalid public catalogue reported count')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ATLAS.parent / 'public' / 'catalogue-data')
    parser.add_argument('--parquet', type=Path)
    args = parser.parse_args()
    with closing(connect_readonly(DATABASE)) as db:
        db.execute('BEGIN')
        verify_inputs(db, ARCHIVE, ATLAS)
        manifest = export(db, catalogue_key(ROOT / '.local' / 'catalogue-export' / 'key'), args.output, args.parquet)
    print(json.dumps(manifest))


if __name__ == '__main__':
    main()
