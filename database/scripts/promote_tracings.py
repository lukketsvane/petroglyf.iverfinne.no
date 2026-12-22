"""Package reviewed single-path tracings, preserving published vector and metadata rows."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
from shutil import copyfile
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

if __package__:
    from . import append_vector_supplement as supplement, build_vector_rich_metadata as metadata
else:
    import append_vector_supplement as supplement
    import build_vector_rich_metadata as metadata


FIELDS = ('country', 'region', 'site', 'family', 'motif_class', 'period', 'technique')


def promote(manifest, label, library=metadata.VECTOR_DATA_DIR, audit=metadata.AUDIT_PATH):
    group = manifest.stem
    if not re.fullmatch('[a-z0-9-]+', group) or not label.strip() or metadata.POLICY_RE.search(label):
        raise ValueError('Invalid tracing group')
    source = json.loads(manifest.read_bytes())
    if not source or not isinstance(source, list):
        raise ValueError('No reviewed tracings')
    index = json.loads((library / 'index.json').read_bytes())
    meta = json.loads(gzip.decompress((library / 'metadata.json.gz').read_bytes()))
    coverage = json.loads(audit.read_bytes())['coverage']
    if (meta['version'] != 1 or index['total'] != meta['total'] or sum(coverage.values()) != meta['total']
            or set(meta['items']) != {row[0] for row in index['records']}):
        raise ValueError('Restore aligned metadata and index before promoting')
    existing = next((g for g in index['groups'] if g['key'] == group), None)
    if existing and (existing['count'] != len(source) or existing['label'] != label):
        raise ValueError('Conflicting existing tracing group')
    tables = {k: {s: n for n, s in enumerate(meta[k])} for k in metadata.METADATA_KEYS}
    rows = meta['items']
    archives = library.parent / 'vector-supplements'
    paths, frames = set(), set()
    with TemporaryDirectory(dir=library.parent) as tmp:
        stage = Path(tmp)
        archive = stage / f'{group}.zip'
        with ZipFile(archive, 'w') as out:
            for r in sorted(source, key=lambda rec: rec['id']):
                key = r['id']
                if not re.fullmatch('[A-Za-z0-9_.-]+', key) or r['svg'] != f'{group}/{key}.svg':
                    raise ValueError(f'Unexpected asset path for {key}')
                data = (manifest.parent / r['svg']).read_bytes()
                vb, d, fill = supplement.geometry(data)
                if (fill != 'evenodd' or vb != r['view_box'] or not d or d in paths
                        or sha256(d.encode()).hexdigest() != r['geometry_sha256']):
                    raise ValueError(f'Invalid or repeated tracing geometry for {key}')
                paths.add(d)
                box = r['crop_xyxy_pixels']
                x0, y0, x1, y1 = box
                w, h = r['source_image_size']
                frame = (r['source_raster_sha256'], *box)
                if (frame in frames or not 0 <= x0 < x1 <= w or not 0 <= y0 < y1 <= h
                        or vb != f'0 0 {2 * (x1 - x0)} {2 * (y1 - y0)}'
                        or r['mask_iou'] != 1 or not r['source_id'] or not r['source_url'].startswith('https://')
                        or any(not re.fullmatch('[0-9a-f]{64}', r[k])
                               for k in ('source_sha256', 'source_raster_sha256', 'mask_sha256'))):
                    raise ValueError(f'Incomplete or repeated source evidence for {key}')
                frames.add(frame)
                values = [r[k] for k in FIELDS]
                if (any(not s.strip() or metadata.POLICY_RE.search(s)
                        for s in [*values, r['label'], r['source_locator']])
                        or r['country'] not in metadata.VALID_ISO2_COUNTRIES
                        or r['family'] not in metadata.CANONICAL_FAMILY_SET
                        or r['technique'] not in metadata.CANONICAL_TECHNIQUE_SET
                        or any(r.get(k) is not None for k in ('date_from', 'date_to', 'coordinates'))):
                    raise ValueError(f'Invalid undated tracing metadata for {key}')
                row = []
                for field, val in zip(metadata.METADATA_KEYS, values, strict=True):
                    if val not in tables[field]:
                        tables[field][val] = len(meta[field])
                        meta[field].append(val)
                    row.append(tables[field][val])
                row.extend([None, None, None, None, r['source_locator']])
                if key in rows and (not existing or rows[key] != row):
                    raise ValueError(f'Conflicting metadata for {key}')
                rows[key] = row
                out.writestr(ZipInfo(f'{key}.svg'), data, compress_type=ZIP_DEFLATED)
        chunk = f'supplement-{group}.json.gz'
        copyfile(library / 'index.json', stage / 'index.json')
        if (library / chunk).exists():
            copyfile(library / chunk, stage / chunk)
        checksum = sha256(archive.read_bytes()).hexdigest()
        result = supplement.append(stage, manifest, archive, checksum, group, label,
                                   f'/vector-supplements/{archive.name}', label)
        meta['total'] = result['total']
        coverage[f'{group}_via_tracing_sources'] = len(source)
        if sum(coverage.values()) != meta['total']:
            raise ValueError('Inconsistent metadata coverage')
        metadata.write_metadata(meta, coverage, stage, stage / audit.name)
        archives.mkdir(exist_ok=True)
        for src, dst in ((archive, archives / archive.name), (stage / chunk, library / chunk),
                         (stage / 'metadata.json.gz', library / 'metadata.json.gz'),
                         (stage / audit.name, audit), (stage / 'index.json', library / 'index.json')):
            if not dst.exists() or dst.read_bytes() != src.read_bytes():
                src.replace(dst)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('label')
    options = parser.parse_args()
    print(json.dumps(promote(options.manifest, options.label)))
