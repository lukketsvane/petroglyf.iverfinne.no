"""Build the dataset on Hugging Face from the files of the site, and put it there in place of the one before."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from datetime import datetime, timezone
import gzip
from hashlib import sha256
from io import BytesIO, StringIO
import json
from operator import itemgetter
import os
from pathlib import Path
import shutil
from string import Template
import subprocess
import sys
from zipfile import ZipFile

import cairocffi as cairo
import numpy as np
from PIL import Image
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import open_files, vector_archive
from scripts.vector_similarity_walk import replay_ops_to_cairo, tokenize_svg_path


REPO = os.environ.get('PETROGLYF_HF_REPO', 'lukketsvane/petroglyf')
MAKER = 'Iver Finne'
LIBRARY, REGISTERS = (open_files.WEBSITE / 'public' / name for name in ('vector-data', 'catalogue-data'))
SOURCES, PICTURES = ROOT / 'research' / 'tracing-sources', ROOT / 'docs' / 'images' / 'dataset'
SIDE, MARGIN = 256, 8
ROWS, GROUP = 25_000, 500  # in one file, and in the part of it that a reader fetches at a time
TERMS = """Petroglyf: terms of use

Use, copy, change and share this dataset, for any purpose. It is free, and we ask for no credit.

It holds outlines, small pictures drawn from the outlines, and tables. The photographs, tracings and book pages that the outlines were cut from are not in it. They belong to the archives and books named in the columns source and source_url, which have terms for their own pictures.

The dataset comes as it is, with its mistakes, and without any promise that it fits what you want to do.
"""
FILES = {
    'petroglyf.xlsx': 'A workbook for Excel, Numbers or LibreOffice: every drawing and every Nordic place in tables. The first sheet explains the columns.',
    'petroglyf-drawings.csv': 'The table of drawings as plain text.',
    'petroglyf-catalogue.csv': 'The catalogue of records as plain text.',
    'petroglyf-drawing-places.geojson': 'A layer for QGIS and other map programs: where the drawings are from.',
    'petroglyf-nordic-places.geojson': 'A layer with the places in the Nordic countries.',
    'tracings.zip': 'Every drawing as an SVG file, for Illustrator, Inkscape, a plotter or a laser cutter.'
}

TEXT, YEAR, DEGREES = pa.string(), pa.int32(), pa.float64()
DRAWINGS = pa.schema([
    pa.field('image', pa.struct([('bytes', pa.binary()), ('path', TEXT)])),
    *((name, TEXT) for name in ('id', 'name', 'country', 'place', 'region', 'period')),
    ('date_from', YEAR), ('date_to', YEAR),
    *((name, TEXT) for name in ('technique', 'source', 'source_url', 'collection', 'class', 'family', 'name_basis', 'date_basis',
                                'country_code')),
    ('latitude', DEGREES), ('longitude', DEGREES), ('height_mm', YEAR), ('width_mm', YEAR),
    ('svg_file', TEXT), ('svg', TEXT),
    ('shape', pa.list_(pa.int8())), ('similar_ids', pa.list_(TEXT)), ('similar_scores', pa.list_(pa.float32()))
], metadata={'huggingface': json.dumps({'info': {'features': {'image': {'_type': 'Image'}}}})})
PLACES = pa.schema([(name, YEAR if name in ('date_from', 'date_to', 'precision_m') else DEGREES if name in ('latitude', 'longitude') else TEXT)
                    for name in (column['name'] for column in open_files.read('app/data-columns.json')['places'])])
CATALOGUE = pa.schema([(name, TEXT) for name in ('observation_id', 'record_kind', 'classification')] + [('reported_count', YEAR)] +
                      [(name, TEXT) for name in ('country_code', 'region', 'place', 'register_id')])


def picture(drawing):
    """A small picture in four greys, black on white, with the proportions of the drawing. Thin lines become grey and do not vanish."""
    box, path = drawing
    left, top, width, height = map(float, box.split())
    scale = (SIDE - 2 * MARGIN) / max(width, height)
    surface = cairo.ImageSurface(cairo.FORMAT_A8, SIDE, SIDE)
    pen = cairo.Context(surface)
    pen.translate((SIDE - width * scale) / 2, (SIDE - height * scale) / 2)
    pen.scale(scale, scale)
    pen.translate(-left, -top)
    pen.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    replay_ops_to_cairo(pen, tokenize_svg_path(path))
    pen.fill()
    ink = np.frombuffer(surface.get_data(), np.uint8).reshape(SIDE, surface.get_stride())[:, :SIDE]
    out = BytesIO()
    Image.fromarray(255 - np.round(ink / 85).astype(np.uint8) * 85).save(out, 'PNG', optimize=True)
    return out.getvalue()


def source_links():
    """For each drawing the address of the picture, the page or the book that it was cut from, where one is recorded."""
    figures, links = open_files.read('atlas/figures.json'), {}
    for values in figures['rows']:
        row = dict(zip(figures['fields'], values))
        links[row['id']] = figures['url_prefixes'][row['url_prefix']] + row['url_id']
    for path in SOURCES.glob('*.json'):
        record = json.loads(path.read_bytes())
        for rows in [record] if isinstance(record, list) else record.values():
            if isinstance(rows, list):
                links.update((row['id'], row['source_url']) for row in rows if isinstance(row, dict) and row.get('source_url'))
    return links


def likeness(ids):
    """For each drawing its shape in 64 small numbers, and the twelve drawings most like it with their likeness."""
    folder = LIBRARY / 'similarity'
    about = json.loads((folder / 'manifest.json').read_bytes())
    assert about['ids_sha256'] == sha256('\n'.join(ids).encode()).hexdigest(), 'The likeness files belong to another library'
    shapes = np.frombuffer(gzip.decompress((folder / about['embeddings']['file']).read_bytes()), np.int8).reshape(len(ids), -1)
    nearest = (row for shard in about['shards'] for row in json.loads(gzip.decompress((folder / shard['file']).read_bytes())))
    for shape, near in zip(shapes, nearest, strict=True):
        yield {'shape': shape.tolist(), 'similar_ids': [ids[n] for n, *_ in near], 'similar_scores': [score / 1000 for _, score, *_ in near]}


def in_turn(rows, shapes):
    """One drawing from each country, then a second from each. First those that have a name and the clearest: figures in few pieces.

    The hooked cross is an old sign in many countries. It comes last, so that nobody meets it on the first pages without a word about it.
    """
    best = {key: n for n, key in enumerate(open_files.read('atlas/best-figures.json')['order'])}
    figures = [open_files.FAMILIES[name] for name in ('human', 'animal', 'vessel')]

    def unclear(row):
        path = shapes[row['id']][1]
        hooked = 'swastika' in row['id'] + row['class']
        return hooked, row['name_basis'] == 'none', best.get(row['id'], len(best)), row['family'] not in figures, path.upper().count('M'), -len(path)

    turns, order = Counter(), []
    for row in sorted(rows, key=unclear):
        order.append((turns[row['country']], row))
        turns[row['country']] += 1
    return [row for _, row in sorted(order, key=itemgetter(0))]


def drawings(shapes):
    rows, links = list(open_files.drawings()), source_links()
    for row, like in zip(rows, likeness([row['id'] for row in rows]), strict=True):
        row.update(like, source_url=links.get(row['id']))
        for name in ('country_code', 'country'):
            row[name] = row[name] or None
        if row['technique'] in ('', 'unknown'):
            row['technique'] = None
    return in_turn(rows, shapes)


def catalogue():
    """The records of the registers and surveys. Those of four open surveys can say where they are."""
    def survey(bundle, name):
        with ZipFile(REGISTERS / f'{bundle}.zip') as files:
            yield from csv.DictReader(StringIO(files.read(name).decode()))

    places = {row['observation_id']: ('SE', 'Bohuslän', row['survey_entry'], None) for row in survey('bohuslan', 'counts.csv')}
    places |= {row['observation_id']: ('IE', row['county'], None, None) for row in survey('ireland', 'observations.csv')}
    places |= {row['observation_id']: ('GB', row['region'] or row['nation'], row['name'], None) for row in survey('britain', 'records.csv')}
    swedish = {row['register_id']: row for row in survey('sweden', 'site-types.csv')}
    for name in ('site-types.csv', 'surfaces.csv', 'feature-counts.csv'):
        for row in survey('sweden', name):
            county = swedish.get(row['register_id'], {}).get('county')
            places[row['observation_id']] = 'SE', county, row['site_label'], row['register_id']
    with (REGISTERS / 'catalogue.csv').open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            where = dict(zip(CATALOGUE.names[4:], places.get(row['observation_id'], [None] * 4)))
            yield {name: value or None for name, value in (row | where).items()} | {
                'reported_count': int(row['reported_count']) if row['reported_count'] else None}


def write(path, schema, rows):
    path.parent.mkdir(exist_ok=True)
    table = pa.Table.from_pylist([{name: None if value == '' else value for name, value in row.items()} for row in rows], schema=schema)
    pq.write_table(table, path, compression='zstd', row_group_size=GROUP if schema is DRAWINGS else None, write_page_index=True)


def version():
    """The commit the files were made from, and the day."""
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    today = datetime.now(timezone.utc)
    return commit, f'{today.day} {today:%B %Y}', today.year


def card(output, rows, places, records):
    """The page of the dataset. Every number on it is counted here."""
    commit, day, year = version()
    columns = open_files.read('app/data-columns.json')
    groups = open_files.read('app/collections.json')
    held = {name: sum(len(entry['ids']) for entry in json.loads((ROOT / 'research' / 'tracing-holds' / f'{name}.json').read_bytes()))
            for name in ('not-rock-art', 'custodians')}
    kinds = Counter(groups[row['svg_file'].split('/')[0]]['kind'] for row in rows)
    names = Counter(row['name_basis'] for row in rows)
    lands = Counter(row['country'] for row in rows if row['country'] and row['country_code'] != 'NO/SE')
    link = f'https://huggingface.co/datasets/{REPO}/resolve/main/'
    meaning = {column['name']: column['meaning'] for column in columns['drawings']} | {
        'image': f'The drawing as a small picture, {SIDE} by {SIDE} pixels, black on white. It is drawn from the outline in the column svg.',
        'id': 'The ID of the drawing.',
        'source_url': 'The address of the picture, the page or the book that the drawing was cut from.',
        'svg_file': 'Folder and name of the drawing in `tracings.zip`.',
        'svg': 'The drawing as a whole SVG file. The outline is one path, filled by the even-odd rule.',
        'shape': '64 whole numbers that describe the form. The nearer the cosine of two such lists is to 1, the more alike the drawings are.',
        'similar_ids': 'The twelve drawings that are most like this one, the closest first.',
        'similar_scores': 'How alike they are, from 0 to 1.'
    }
    meaning['source'] = meaning['source'].replace(
        'Where a collection holds several books or papers, the page of the drawing on the site names them.',
        'Where a collection holds several books or papers, `source_url` leads to the one it is from, and the table `collections` names them.')
    return Template(Path(__file__).with_name('hub_card.md').read_text(encoding='utf-8')).substitute({
        'repo': REPO, 'maker': MAKER, 'commit': commit, 'short': commit[:9], 'day': day, 'year': year,
        'drawings': f'{len(rows):,}', 'countries': len(lands), 'places': f'{len(places):,}', 'records': f'{len(records):,}',
        'collections': len({row['svg_file'].split('/')[0] for row in rows}), 'classes': len({row['class'] for row in rows}),
        'lands': ', '.join(f'{name} ({number:,})' for name, number in lands.most_common(12)),
        'named': f"{len(rows) - names['none']:,}", **{'named_' + name.replace(' ', '_'): f'{number:,}' for name, number in names.items()},
        'dated_self': f"{sum(row['date_basis'] == 'figure' for row in rows):,}",
        'unplaced': f"{sum(row['latitude'] is None for row in rows):,}",
        'linked': f"{sum(row['source_url'] is not None for row in rows):,}",
        'book': f"{kinds['book']:,}", 'archive': f"{kinds['archive']:,}", 'survey': f"{kinds['survey']:,}",
        'ready': kinds['model'] + kinds['catalogue'],
        'no_rock_art': f"{held['not-rock-art']:,}", 'hidden': f"{held['custodians']:,}",
        'placed': f"{sum(bool(row['country_code']) for row in records):,}",
        'bare_counts': f"{sum(row['record_kind'] == 'panel_motif_count' and not row['classification'] and not row['country_code'] for row in records):,}",
        'files': '\n'.join(f'| [{name}]({link}{name}?download=true) | {(output / name).stat().st_size / 1e6:,.1f}&nbsp;MB | {what} |'
                           for name, what in FILES.items()),
        **{kind: f'{number:,}' for kind, number in Counter(row['record_kind'] for row in records).items()},
        'columns': '\n'.join(f'| `{name}` | {meaning[name]} |' for name in DRAWINGS.names),
        'place_columns': '\n'.join(f"| `{column['name']}` | {column['meaning']} |" for column in columns['places'])
    })


def build(output):
    output.mkdir(parents=True)  # a new folder, so that nothing old goes along
    shapes = {}
    vector_archive.write_archive(LIBRARY, output / 'tracings.zip', lambda rows: shapes.update(
        (key, (box, path, rule)) for key, _, _, box, path, rule, _ in rows))
    rows, files = drawings(shapes), -(-len(shapes) // ROWS)
    with ProcessPoolExecutor() as workers:
        for n in range(files):
            part = rows[n * ROWS:(n + 1) * ROWS]
            pictures = workers.map(picture, (shapes[row['id']][:2] for row in part), chunksize=100)
            write(output / 'drawings' / f'train-{n:05}-of-{files:05}.parquet', DRAWINGS, [
                row | {'image': {'bytes': data, 'path': f"{row['id']}.png"}, 'svg': vector_archive.svg(*shapes[row['id']]).decode()}
                for row, data in zip(part, pictures, strict=True)])
    places, records = list(open_files.nordic_places()), list(catalogue())
    write(output / 'nordic_places.parquet', PLACES, places)
    write(output / 'catalogue.parquet', CATALOGUE, records)
    with (output / 'petroglyf-catalogue.csv').open('w', encoding='utf-8-sig', newline='') as out:
        table = csv.DictWriter(out, CATALOGUE.names)
        table.writeheader()
        table.writerows(records)

    groups, folders = open_files.read('app/collections.json'), Counter(row['svg_file'].split('/')[0] for row in rows)
    write(output / 'collections.parquet', None, [
        {'folder': folder, 'collection': groups[folder]['title'], 'works': groups[folder]['source'], 'kind': groups[folder]['kind'], 'drawings': number}
        for folder, number in folders.most_common()])
    names, classes = open_files.read('app/vectors/plain-names.json'), Counter(row['class'] for row in rows)
    write(output / 'classes.parquet', None, [
        {'class': code, 'name': names[code]['name'], 'plural': names[code]['many'], 'other_words': names[code]['also'], 'drawings': number}
        for code, number in classes.most_common()])

    open_files.write_files(output, MAKER, dataset=REPO, links={row['id']: row['source_url'] for row in rows})
    (output / 'SHA256SUMS.txt').unlink()  # Hugging Face shows its own
    (output / 'surveys').mkdir()
    for name in ('britain', 'bohuslan', 'ireland', 'sweden'):
        shutil.copyfile(REGISTERS / f'{name}.zip', output / 'surveys' / f'{name}.zip')
    shutil.copytree(PICTURES, output / 'images')
    (output / 'LICENSE').write_text(TERMS, encoding='utf-8')
    (output / 'README.md').write_text(card(output, rows, places, records), encoding='utf-8')
    return len(rows)


def publish(folder):
    """One commit that puts every file of the folder there and takes away the files that are not in it."""
    assert (folder / 'README.md').is_file(), 'The folder is not finished: build it again'
    from huggingface_hub import HfApi
    api = HfApi()
    commit, day, _ = version()
    tag = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    message = f'The library of {day}, made from commit {commit[:9]}'
    uploaded = api.upload_folder(repo_id=REPO, repo_type='dataset', folder_path=folder, delete_patterns='*',
                                 ignore_patterns=['.*', '*/.*'], commit_message=message)
    there = {file.rfilename: file for file in api.dataset_info(REPO, revision=uploaded.oid, files_metadata=True).siblings}
    here = {path.relative_to(folder).as_posix(): path for path in folder.rglob('*')
            if path.is_file() and not any(part.startswith('.') for part in path.relative_to(folder).parts)}
    assert there.keys() - {'.gitattributes'} == here.keys(), 'Other files there than here'
    for name, path in here.items():
        assert there[name].size == path.stat().st_size, f'{name} has another size there'
        if there[name].lfs:
            with path.open('rb') as stream:
                check = sha256()
                for block in iter(lambda: stream.read(2 ** 20), b''):
                    check.update(block)
            assert there[name].lfs.sha256 == check.hexdigest(), f'{name} is another file there'
    api.super_squash_history(REPO, repo_type='dataset', commit_message=message)
    oid = api.dataset_info(REPO).sha
    api.create_tag(REPO, tag=tag, revision=oid, repo_type='dataset', exist_ok=True)
    return oid


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['build', 'publish'], help='publish also builds, if the folder is not there yet')
    parser.add_argument('folder', type=Path)
    options = parser.parse_args()
    if options.action == 'build' or not options.folder.exists():
        print(f'{build(options.folder):,} drawings in {options.folder}')
    if options.action == 'publish':
        print(f'https://huggingface.co/datasets/{REPO}/tree/{publish(options.folder)}')
