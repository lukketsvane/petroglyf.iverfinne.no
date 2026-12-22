"""Build a self-contained snapshot of the published tables and SVG library."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path
import re
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research import bohuslan, public_catalogue
from research.catalog import ATLAS, read_json, require, sha256 as file_hash
from scripts.build_vector_rich_metadata import METADATA_KEYS
from scripts.export_vector_library import PATH_CHARS


PUBLIC = ATLAS.parent / 'public'
REPO = 'lukketsvane/petroglyf'
FIELDS = ('country', 'region', 'site', 'family', 'motif_class', 'period', 'technique')
COLUMNS = ['id', 'label', 'collection', *FIELDS, 'view_box', 'path_d', 'fill_rule', 'svg_sha256']
GEOMETRY = pa.schema([(key, pa.string()) for key in COLUMNS] +
                     [('date_from', pa.int32()), ('date_to', pa.int32())])
TABLES = ('catalogue', 'tracings', 'britain_records', 'britain_panel_counts', 'bohuslan_counts', 'bohuslan_tracings')
FILES = {f'{key}.parquet' for key in TABLES} | {'tracings.zip', 'britain.zip', bohuslan.BUNDLE}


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
        require(sorted(z.namelist()) == ['metadata.json', 'panel-counts.csv', 'records.csv'],
                'Unexpected British survey bundle')
        info = json.loads(z.read('metadata.json'))
        for filename, target, field in [('records.csv', 'britain_records', 'records'),
                                        ('panel-counts.csv', 'britain_panel_counts', 'count_rows')]:
            reader = csv.DictReader(StringIO(z.read(filename).decode('utf-8')))
            schema = pa.schema([(k, pa.int64() if k == 'reported_count' else pa.string()) for k in reader.fieldnames])
            rows = []
            for record in reader:
                if field == 'records':
                    require(catalogue.get(record['observation_id']) == record['record_kind'],
                            'Unlinked British survey record')
                else:
                    require(catalogue.get(record['panel_observation_id']) == 'rock_art_surface',
                            'Unlinked British survey count')
                    record['reported_count'] = int(record['reported_count'])
                    require(record['reported_count'] > 0, 'Invalid survey count')
                rows.append({k: v or None for k, v in record.items()})
            require(len(rows) == info[field], 'Incorrect British survey count')
            pq.write_table(pa.Table.from_pylist(rows, schema=schema), out / f'{target}.parquet', compression='zstd')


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


def svg(box, path, rule):
    coords = [float(v) for v in box.split()]
    require(len(coords) == 4 and all(map(math.isfinite, coords)) and min(coords[2:]) > 0, 'Invalid SVG bounds')
    require(path.lstrip().startswith(('M', 'm')) and PATH_CHARS.fullmatch(path) and rule in ('nonzero', 'evenodd'),
            'Unexpected path data')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">'
            f'<path fill-rule="{rule}" d="{path}"/></svg>' + '\n').encode()


def vector_tables(source, out):
    index = read_json(source / 'index.json')
    metadata = json.loads(gzip.decompress((source / 'metadata.json.gz').read_bytes()))
    pending = defaultdict(dict)
    ids, groups = [], Counter()
    for key, label, group, chunk in index['records']:
        require(all(re.fullmatch('[A-Za-z0-9_.-]+', v) and v not in {'.', '..'} for v in (key, group)),
                'Unsafe SVG name')
        ids.append(key)
        pending[chunk][key] = label, group
        groups[group] += 1
    require(len(ids) == len(set(ids)) == index['total'] == metadata['total'] and set(ids) == metadata['items'].keys(),
            'Mismatched tracing IDs')
    require(groups == {g['key']: g['count'] for g in index['groups']} and
            set(pending) == set(range(len(index['chunks']))), 'Invalid collection or chunk counts')
    with (ZipFile(out / 'tracings.zip', 'w') as bundle,
          pq.ParquetWriter(out / 'tracings.parquet', GEOMETRY, compression='zstd') as writer):
        for pos, desc in enumerate(index['chunks']):
            name = desc['file']
            require(re.fullmatch(r'[a-zA-Z0-9_.-]+\.json\.gz', name), 'Invalid tracing shard name')
            shard = json.loads(gzip.decompress((source / name).read_bytes()))
            require(shard.keys() == pending[pos].keys() and len(shard) == desc['count'], 'Unaligned tracing shard')
            rows = []
            for key, (label, group) in pending.pop(pos).items():
                box, path, rule = shard[key]
                data = svg(box, path, rule)
                bundle.writestr(ZipInfo(f'{group}/{key}.svg'), data, compress_type=ZIP_DEFLATED)
                meta = metadata['items'][key]
                fields = {field: metadata[table][i] for field, table, i in zip(FIELDS, METADATA_KEYS, meta[:7], strict=True)}
                rows.append(dict(id=key, label=label, collection=group, **fields, date_from=meta[7], date_to=meta[8],
                                 view_box=box, path_d=path, fill_rule=rule, svg_sha256=sha256(data).hexdigest()))
            writer.write_table(pa.Table.from_pylist(rows, schema=GEOMETRY))
    return dict(groups)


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
    public_catalogue.validate_table(pq.read_table(out / 'catalogue.parquet'))
    check_swedish_links(out)
    check_vectors(out, manifest['collections'])
    return manifest


def build(out, public=PUBLIC):
    require(not out.exists(), 'Use a new snapshot directory')
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        stage = Path(temp) / 'current'
        stage.mkdir()
        catalogue = public_table(public / 'catalogue-data', stage / 'catalogue.parquet')
        british_tables(public / 'catalogue-data', stage, catalogue)
        swedish_tables(public / 'catalogue-data', stage)
        groups = vector_tables(public / 'vector-data', stage)
        manifest = {
            'schema': 1,
            'rows': {name: pq.read_metadata(stage / f'{name}.parquet').num_rows for name in TABLES},
            'catalogue_kinds': dict(Counter(catalogue.values())),
            'collections': groups,
            'units': ('Each SVG represents a recorded drawing or outline. Catalogue rows cover multiple units. '
                      'The two inventories can overlap. British records link to the catalogue by observation ID. '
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
