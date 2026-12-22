"""Build a self-contained snapshot of the published tables and SVG library."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research import bohuslan, ireland, public_catalogue, uk_measurements
from research.catalog import ATLAS, read_json, require, sha256 as file_hash
from scripts import tracing_placements
from scripts.build_vector_rich_metadata import METADATA_KEYS
from scripts.vector_archive import svg, write_archive


PUBLIC = ATLAS.parent / 'public'
REPO = 'lukketsvane/petroglyf'
FIELDS = ('country', 'region', 'site', 'family', 'motif_class', 'period', 'technique')
COLUMNS = ['id', 'label', 'collection', *FIELDS, 'view_box', 'path_d', 'fill_rule', 'svg_sha256']
GEOMETRY = pa.schema([(key, pa.string()) for key in COLUMNS] +
                     [(key, pa.int32()) for key in ('date_from', 'date_to', 'height_mm', 'width_mm')])
PLACEMENTS = pa.schema([(key, pa.int32() if key.endswith('_px') else pa.string())
                        for key in tracing_placements.COLUMNS])
TABLES = ('catalogue', 'tracings', 'placements', 'britain_records', 'britain_panel_counts', 'britain_panel_features',
          'bohuslan_counts', 'bohuslan_tracings', 'ireland_observations',
          *(f'britain_{k}' for k in uk_measurements.COLUMNS))
FILES = {f'{key}.parquet' for key in TABLES} | {'tracings.zip', 'britain.zip', bohuslan.BUNDLE, ireland.BUNDLE}


def public_table(source, destination):
    metadata = read_json(source / 'manifest.json')
    groups = defaultdict(list)
    with (source / 'catalogue.csv').open(encoding='utf-8', newline='') as stream:
        reader = csv.reader(stream)
        require(next(reader) == public_catalogue.SCHEMA.names, 'Unexpected catalogue header')
        for identifier, kind, classification, value in reader:
            require(kind in public_catalogue.KINDS, 'Unknown record kind')
            groups[kind].append((identifier, classification or None, int(value) if value else None))
    exported = public_catalogue.write_outputs(groups, metadata['under_review'], parquet=destination)
    require(exported == metadata, 'Inconsistent catalogue manifest')
    for entry in metadata['kinds']:
        require(list(map(tuple, read_json(source / entry['file']))) == groups[entry['kind']],
                'Catalogue CSV and indexed rows differ')
    table = pq.read_table(destination)
    public_catalogue.validate_table(table)
    return dict(zip(table['observation_id'].to_pylist(), table['record_kind'].to_pylist()))


def british_tables(source, out, catalogue):
    copyfile(source / 'britain.zip', out / 'britain.zip')
    with ZipFile(out / 'britain.zip') as z:
        members = ['metadata.json', 'panel-counts.csv', 'panel-features.csv', 'records.csv']
        details = {k: k.replace('_', '-') + '.csv' for k in uk_measurements.COLUMNS}
        require(sorted(z.namelist()) == sorted([*members, *details.values()]), 'Unexpected British survey bundle')
        info = json.loads(z.read('metadata.json'))
        panels, sites = set(), set()
        for filename, target, field in [('records.csv', 'britain_records', 'records'),
                                        ('panel-counts.csv', 'britain_panel_counts', 'count_rows'),
                                        ('panel-features.csv', 'britain_panel_features', 'feature_rows')]:
            reader = csv.DictReader(StringIO(z.read(filename).decode('utf-8')))
            numeric = ('reported_count', 'reported_stones')
            schema = pa.schema([(k, pa.int64() if k in numeric else pa.string()) for k in reader.fieldnames])
            rows = []
            for record in reader:
                if field == 'records':
                    require(catalogue.get(record['observation_id']) == record['record_kind'],
                            'Unlinked British survey record')
                    if record['record_kind'] == 'rock_art_surface':
                        panels.add(record['observation_id'])
                    elif record.get('nation') in ('England', 'Wales'):
                        sites.add(record['observation_id'])
                    if record.get('reported_stones'):
                        record['reported_stones'] = int(record['reported_stones'])
                        require(record['reported_stones'] > 1 and record['nation'] == 'Northern Ireland',
                                'Unexpected stone group')
                else:
                    require(record['panel_observation_id'] in panels, 'Unlinked British panel detail')
                if field == 'count_rows':
                    record['reported_count'] = int(record['reported_count'])
                    require(record['reported_count'] > 0, 'Invalid survey count')
                if field == 'feature_rows':
                    require(record['feature_group'] and record['reported_feature'], 'Invalid panel feature')
                rows.append({k: v or None for k, v in record.items()})
            require(len(rows) == info[field], 'Incorrect British survey count')
            pq.write_table(pa.Table.from_pylist(rows, schema=schema), out / f'{target}.parquet', compression='zstd')
        tables, keys = {}, set()
        for table, filename in details.items():
            reader = csv.DictReader(StringIO(z.read(filename).decode()))
            require(tuple(reader.fieldnames) == uk_measurements.COLUMNS[table], 'Unknown site detail columns')
            schema = pa.schema([(k, pa.int64() if k in uk_measurements.NUMBERS else pa.string())
                                for k in reader.fieldnames])
            tables[table] = rows = []
            for r in reader:
                require(r['site_observation_id'] in sites and r['record_id'] not in keys, 'Unlinked site detail')
                keys.add(r['record_id'])
                rows.append({k: (int(v) if v and k in uk_measurements.NUMBERS else v or None) for k, v in r.items()})
            require(len(rows) == info['site_details'][table], 'Invalid site detail count')
            pq.write_table(pa.Table.from_pylist(rows, schema=schema), out / f'britain_{table}.parquet', compression='zstd')
        uk_measurements.verify_parents(tables)


def irish_table(source, out):
    copyfile(source / ireland.BUNDLE, out / ireland.BUNDLE)
    with ZipFile(out / ireland.BUNDLE) as z:
        require(sorted(z.namelist()) == ['metadata.json', 'observations.csv'], 'Unexpected Irish survey bundle')
        meta = json.loads(z.read('metadata.json'))
        data = csv.DictReader(StringIO(z.read('observations.csv').decode()))
        require(tuple(data.fieldnames) == ireland.PUBLIC, 'Unexpected Irish survey columns')
        rows = list(data)
    numbers = ('reported_count', *ireland.DIMENSIONS)
    for row in rows:
        for field in numbers:
            row[field] = int(row[field]) if row[field] else None
    require(len(rows) == meta['records'] and len({row['panel_id'] for row in rows}) == meta['panels'],
            'Incorrect Irish survey totals')
    schema = pa.schema([(k, pa.int64() if k in numbers else pa.string()) for k in ireland.PUBLIC])
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), out / 'ireland_observations.parquet', compression='zstd')


def check_irish_links(out, catalogue):
    rows = pq.read_table(out / 'ireland_observations.parquet').to_pylist()
    expected = {}
    for row in rows:
        key, count = row['observation_id'], row['reported_count']
        group = row['scope'] == 'explicit_group'
        require(key not in expected and count and (count > 1 if group else count == 1)
                and (not any(row[k] is not None for k in ireland.DIMENSIONS) if group
                     else row['scope'] == 'measured_motif' and row['diameter_mm'] and row['diameter_mm'] > 0),
                'Incorrect Irish survey unit')
        kind = 'panel_motif_count' if group else 'individual_motif'
        expected[key] = (kind, ireland.LABELS[row['reported_category']], count)
    actual = {key: (kind, label, count) for key, kind, label, count in zip(*catalogue.to_pydict().values(), strict=True)
              if key in expected}
    require(expected == actual, 'Unlinked or conflicting Irish observation')


def swedish_tables(source, out):
    copyfile(source / bohuslan.BUNDLE, out / bohuslan.BUNDLE)
    with ZipFile(out / bohuslan.BUNDLE) as z:
        require(sorted(z.namelist()) == ['counts.csv', 'metadata.json', 'tracings.csv'], 'Unexpected survey bundle')
        meta = json.loads(z.read('metadata.json'))
        entries = list(csv.DictReader(StringIO(z.read('counts.csv').decode())))
        links = list(csv.DictReader(StringIO(z.read('tracings.csv').decode())))
    require(len(entries) == meta['records'] and len(links) == meta['tracings']
            and len({row['survey_entry'] for row in entries}) == meta['survey_entries']
            and len({row['observation_id'] for row in links}) == meta['linked_observations'],
            'Incorrect survey totals')
    for row in entries:
        row['reported_count'] = int(row['reported_count'])
    for name, rows in [('counts', entries), ('tracings', links)]:
        pq.write_table(pa.Table.from_pylist(rows), out / f'bohuslan_{name}.parquet', compression='zstd')


def check_swedish_links(out):
    counts = {key: (label, count) for key, kind, label, count in zip(
        *pq.read_table(out / 'catalogue.parquet').to_pydict().values(), strict=True) if kind == 'panel_motif_count'}
    survey = {}
    for row in pq.read_table(out / 'bohuslan_counts.parquet').to_pylist():
        key, category, count = row['observation_id'], row['reported_category'], row['reported_count']
        require(key not in survey and category in bohuslan.LABELS and row['scope'] in bohuslan.SCOPES
                and counts.get(key) == (bohuslan.LABELS[category], count), 'Inconsistent survey count')
        survey[key] = row['survey_entry'], category, count
    traces = pq.read_table(out / 'tracings.parquet', columns=['id', 'site', 'motif_class'])
    categories = {'anthropomorph': 'human', 'quadruped_other': 'animal'}
    lookup = {i: (s, categories.get(c, c)) for i, s, c in zip(*traces.to_pydict().values(), strict=True)}
    seen, totals = set(), Counter()
    for row in pq.read_table(out / 'bohuslan_tracings.parquet').to_pylist():
        key, trace = row['observation_id'], row['tracing_id']
        totals[key] += 1
        require(key in survey and trace not in seen and lookup.get(trace) == survey[key][:2]
                and totals[key] <= survey[key][2], 'Invalid survey tracing link')
        seen.add(trace)


def vector_tables(source, out):
    metadata = json.loads(gzip.decompress((source / 'metadata.json.gz').read_bytes()))
    pending = metadata['items']
    sizes = metadata.get('sizes_mm', {})
    with pq.ParquetWriter(out / 'tracings.parquet', GEOMETRY, compression='zstd') as writer:
        def save(records):
            rows = []
            for key, label, group, box, path, rule, digest in records:
                require(key in pending, 'Mismatched tracing IDs')
                meta = pending.pop(key)
                size = sizes.pop(key, {})
                fields = {field: metadata[table][i] for field, table, i in zip(FIELDS, METADATA_KEYS, meta[:7], strict=True)}
                rows.append(dict(id=key, label=label, collection=group, **fields, date_from=meta[7], date_to=meta[8],
                                 height_mm=size.get('height'), width_mm=size.get('width'),
                                 view_box=box, path_d=path, fill_rule=rule, svg_sha256=digest))
            writer.write_table(pa.Table.from_pylist(rows, schema=GEOMETRY))

        groups = write_archive(source, out / 'tracings.zip', save)
    require(not pending and not sizes and sum(groups.values()) == metadata['total'], 'Mismatched tracing IDs')
    return groups


def placement_table(source, out):
    with (source / tracing_placements.FILENAME).open(encoding='ascii', newline='') as stream:
        rows = csv.DictReader(stream)
        require(rows.fieldnames == PLACEMENTS.names, 'Unexpected placement header')
        records = [{k: int(v) if k.endswith('_px') else v for k, v in row.items()} for row in rows]
    pq.write_table(pa.Table.from_pylist(records, schema=PLACEMENTS), out / 'placements.parquet', compression='zstd')


def check_placements(out):
    table = pq.read_table(out / 'placements.parquet')
    require(table.schema == PLACEMENTS, 'Unexpected placement schema')
    tracings = pq.read_table(out / 'tracings.parquet', columns=['id', 'view_box'])
    boxes = dict(zip(tracings['id'].to_pylist(), tracings['view_box'].to_pylist(), strict=True))
    layouts = defaultdict(set)
    for row in table.to_pylist():
        key, layout, *rect = row.values()
        require(key in boxes and tracing_placements.aligns(boxes.pop(key), *rect), 'Invalid tracing placement')
        require(layout and len(layout) == 32 and all(c in '0123456789abcdef' for c in layout)
                and tuple(rect) not in layouts[layout], 'Invalid image layout')
        layouts[layout].add(tuple(rect))
    require(all(len(rects) >= 2 for rects in layouts.values()), 'Single tracing in image layout')


def check_vectors(out, counts):
    table = pq.ParquetFile(out / 'tracings.parquet')
    require(table.schema_arrow == GEOMETRY, 'Unexpected tracing schema')
    seen, actual = set(), Counter()
    with ZipFile(out / 'tracings.zip') as z:
        require(len(z.namelist()) == sum(counts.values()) == table.metadata.num_rows, 'Inconsistent SVG totals')
        for batch in table.iter_batches(batch_size=512):
            for row in batch.to_pylist():
                key = row['id']
                group = row['collection']
                require(all(row[k] is None or row[k] > 0 for k in ('height_mm', 'width_mm')),
                        'Invalid reported metric dimensions')
                data = z.read(f'{group}/{key}.svg')
                require(key not in seen and sha256(data).hexdigest() == row['svg_sha256'] and
                        data == svg(row['view_box'], row['path_d'], row['fill_rule']), 'Mismatched SVG')
                seen.add(key)
                actual[group] += 1
    require(actual == counts, 'Unexpected SVG groups')


def validate(out):
    manifest = read_json(out / 'MANIFEST.json')
    require(set(manifest['files']) == FILES and {f.name for f in out.iterdir()} == FILES | {'MANIFEST.json'},
            'Unexpected snapshot files')
    for name, digest in manifest['files'].items():
        require(file_hash(out / name) == digest, f'Snapshot hash mismatch for {name}')
    counts = {name: pq.read_metadata(out / f'{name}.parquet').num_rows for name in TABLES}
    require(counts == manifest['rows'], 'Snapshot table counts differ')
    catalogue = pq.read_table(out / 'catalogue.parquet')
    public_catalogue.validate_table(catalogue)
    check_irish_links(out, catalogue)
    check_swedish_links(out)
    check_vectors(out, manifest['collections'])
    check_placements(out)
    return manifest


def build(out, public=PUBLIC):
    require(not out.exists(), 'Use a new snapshot directory')
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        stage = Path(temp) / 'current'
        stage.mkdir()
        catalogue = public_table(public / 'catalogue-data', stage / 'catalogue.parquet')
        british_tables(public / 'catalogue-data', stage, catalogue)
        irish_table(public / 'catalogue-data', stage)
        swedish_tables(public / 'catalogue-data', stage)
        groups = vector_tables(public / 'vector-data', stage)
        placement_table(public / 'vector-data', stage)
        manifest = {
            'schema': 1,
            'rows': {name: pq.read_metadata(stage / f'{name}.parquet').num_rows for name in TABLES},
            'catalogue_kinds': dict(Counter(catalogue.values())),
            'collections': groups,
            'units': ('Each SVG represents a recorded drawing or outline. Catalogue rows cover multiple units. '
                      'The two inventories can overlap. Placements give crop rectangles in source image pixels, '
                      'measured from the top left. A single image can combine drawings from several rocks. '
                      'Height and width in millimetres are reported measurements of the motifs. '
                      'UK and Irish records link to the catalogue by observation ID. '
                      'Panel features are survey codes. Irish measurements use millimetres. '
                      'Bohuslän counts link to a subset of tracings by ID. Counts can span several surfaces '
                      'and include overlapping categories. Do not add counts to individual records.'),
            'files': {name: file_hash(stage / name) for name in sorted(FILES)},
        }
        (stage / 'MANIFEST.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        validate(stage)
        stage.rename(out)
    return manifest


def publish(out):
    from huggingface_hub import CommitOperationAdd, HfApi, get_token
    require(get_token(), 'Sign in to Hugging Face with dataset write access')
    manifest = validate(out)
    api = HfApi()
    info = api.dataset_info(REPO)
    names = sorted(FILES | {'MANIFEST.json'})
    operations = [CommitOperationAdd(path_in_repo=f'current/{n}', path_or_fileobj=out / n) for n in names]
    commit = api.create_commit(REPO, repo_type='dataset', operations=operations, parent_commit=info.sha,
                               commit_message=f"Refresh the gallery snapshot with {manifest['rows']['tracings']:,} tracings")
    remote = api.dataset_info(REPO, revision=commit.oid, files_metadata=True)
    metadata = {f.rfilename: f for f in remote.siblings}
    for name in names:
        entry = metadata[f'current/{name}']
        require(entry.size == (out / name).stat().st_size, 'Hub file size differs')
        if entry.lfs:
            require(entry.lfs.sha256 == file_hash(out / name), 'Hub checksum mismatch')
        else:
            copy = api.hf_hub_download(REPO, entry.rfilename, repo_type='dataset', revision=commit.oid)
            require(file_hash(copy) == file_hash(out / name), 'Hub checksum mismatch')
    return commit.oid


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--publish', action='store_true', help='Publish a verified existing snapshot under current/')
    options = parser.parse_args()
    print(publish(options.out) if options.publish else build(options.out)['rows'])
