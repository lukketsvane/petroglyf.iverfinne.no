"""Append a reviewed motif supplement without rewriting frozen vector shards."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def write_index(path, index):
    stage = path.with_suffix('.json.tmp')
    stage.write_bytes(encoded(index))
    stage.replace(path)


def geometry(data):
    root = ET.fromstring(data)
    nodes = list(root)
    appearance = [root]
    if len(nodes) == 1 and nodes[0].tag == '{http://www.w3.org/2000/svg}g':
        appearance.append(nodes[0])
        nodes = list(nodes[0])
    if len(nodes) != 1 or nodes[0].tag != '{http://www.w3.org/2000/svg}path':
        raise ValueError('Expected one individual path')
    path = nodes[0]
    if any(n.get(k) for n in [*appearance, path] for k in ('transform', 'style', 'mask', 'clip-path', 'filter')):
        raise ValueError('Unsupported transformed geometry')
    return [root.attrib['viewBox'], path.attrib['d'], path.get('fill-rule', 'nonzero')]


def append(library, manifest, companion, companion_sha256, group, label, archive_url=None, archive_label=None):
    if not re.fullmatch(r'[a-z0-9-]+', group):
        raise ValueError('Invalid supplement group')
    if hashlib.sha256(companion.read_bytes()).hexdigest() != companion_sha256:
        raise ValueError('Published companion checksum mismatch')
    assets = json.loads(manifest.read_bytes())
    if not isinstance(assets, list):
        raise ValueError('Expected a normalized reviewed manifest list')
    pending, labels = {}, {}
    with zipfile.ZipFile(companion) as archive:
        members = [n for n in archive.namelist() if n.endswith('.svg') and not n.startswith('panels/')]
        motifs = {Path(n).stem: n for n in members}
        if len(motifs) != len(members):
            raise ValueError('Duplicate companion motif IDs')
        for asset in sorted(assets, key=lambda a: a['id']):
            identity = asset['id']
            if identity in pending or not re.fullmatch(r'[A-Za-z0-9_.-]+', identity):
                raise ValueError('Duplicate or invalid supplement ID')
            source = (manifest.parent / asset['svg']).resolve()
            data = source.read_bytes()
            if hashlib.sha256(data).hexdigest() != asset['svg_sha256']:
                raise ValueError(f'Reviewed SVG checksum mismatch: {identity}')
            expected = geometry(data)
            if geometry(archive.read(motifs[identity])) != expected:
                raise ValueError(f'Published geometry mismatch: {identity}')
            pending[identity], labels[identity] = expected, asset['label']
        if motifs.keys() != pending.keys():
            raise ValueError('Companion motifs differ from reviewed manifest')
        panels = sum(n.startswith('panels/') and n.endswith('.svg') for n in archive.namelist())
    download = None
    if archive_url is not None:
        if not archive_label or not (archive_url.startswith('/vector-supplements/') or archive_url.startswith('https://')):
            raise ValueError('Invalid companion download metadata')
        download = {'url': archive_url, 'label': archive_label, 'sha256': companion_sha256,
                    'count': len(pending), 'panels': panels}
    index_path = library / 'index.json'
    index = json.loads(index_path.read_bytes())
    records = {r[0]: r for r in index['records']}
    if len(records) != index['total']:
        raise ValueError('Invalid existing vector identities')
    overlap = records.keys() & pending.keys()
    if overlap:
        if overlap != pending.keys():
            raise ValueError('Partially conflicting supplement IDs')
        checked_chunks = {}
        for identity in overlap:
            row = records[identity]
            if row[3] not in checked_chunks:
                path = library / index['chunks'][row[3]]['file']
                checked_chunks[row[3]] = json.loads(gzip.decompress(path.read_bytes()))
            chunk = checked_chunks[row[3]]
            if row[1:3] != [labels[identity], group] or chunk[identity] != pending[identity]:
                raise ValueError(f'Conflicting vector ID: {identity}')
        existing_group = next(g for g in index['groups'] if g['key'] == group)
        if download is not None and existing_group.get('archive') != download:
            if existing_group.get('archive') is not None:
                raise ValueError('Conflicting companion download metadata')
            existing_group['archive'] = download
            write_index(index_path, index)
        return {'total': index['total'], 'added': 0}
    if any(g['key'] == group for g in index['groups']):
        raise ValueError('Supplement group already exists with different records')
    name = f'supplement-{group}.json.gz'
    chunk_bytes = gzip.compress(encoded(pending), compresslevel=6, mtime=0)
    chunk_path = library / name
    if chunk_path.exists() and chunk_path.read_bytes() != chunk_bytes:
        raise ValueError('Conflicting supplement shard')
    chunk_index = len(index['chunks'])
    index.setdefault('archive_count', index['total'])
    index['chunks'].append({'file': name, 'count': len(pending)})
    entry = {'key': group, 'label': label, 'count': len(pending)}
    if download is not None:
        entry['archive'] = download
    index['groups'].append(entry)
    index['records'].extend([identity, labels[identity], group, chunk_index] for identity in pending)
    index['total'] += len(pending)
    chunk_path.write_bytes(chunk_bytes)
    write_index(index_path, index)
    return {'total': index['total'], 'added': len(pending), 'chunk': name}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library', type=Path)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('companion', type=Path)
    parser.add_argument('--companion-sha256', required=True)
    parser.add_argument('--group', required=True)
    parser.add_argument('--label', required=True)
    parser.add_argument('--archive-url', required=True)
    parser.add_argument('--archive-label', required=True)
    args = parser.parse_args()
    print(json.dumps(append(args.library, args.manifest, args.companion, args.companion_sha256, args.group,
                            args.label, args.archive_url, args.archive_label)))
