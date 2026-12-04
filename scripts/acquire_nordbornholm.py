import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.nordbornholm import INDEX, SOURCE_ID, index_pages, observations
from project_coordination import acquire, active, registry, release


def get_page(url):
    request = Request(url, headers={'User-Agent': 'Petroglyf catalogue source verification'})
    with urlopen(request, timeout=20) as response:
        if response.url.rstrip('/') != url.rstrip('/') or response.headers.get_content_type() != 'text/html':
            raise ValueError(f'Unexpected response for {url}')
        body = response.read(1_000_001)
    if not 1000 <= len(body) <= 1_000_000:
        raise ValueError(f'Unexpected document size for {url}')
    return body


def collect(output):
    index = get_page(INDEX)
    digest = sha256(index).hexdigest()
    database = registry()
    claim = acquire(database, 'database', f'{SOURCE_ID}-{digest[:12]}', 'nordbornholm:allinge-sandvig', digest)
    outcome = 'Source collection failed'
    try:
        overlap = [row['source_id'] for row in active(database)
                   if row['source_id'] and row['source_id'].startswith('nordbornholm:') and row['token'] != claim['token']]
        if overlap:
            outcome = 'Existing per-panel work: ' + ', '.join(sorted(overlap))
            raise ValueError(outcome)
        pages = index_pages(index)
        manifest = {'index_sha256': digest, 'pages': []}
        with TemporaryDirectory(dir=output.parent, prefix='nordbornholm-') as stage:
            temp = Path(stage) / 'snapshot.zip'
            with ZipFile(temp, 'w', ZIP_DEFLATED) as archive, ThreadPoolExecutor(max_workers=6) as fleet:
                archive.writestr('index.html', index)
                for code, data in zip(pages, fleet.map(get_page, pages.values()), strict=True):
                    filename = f'{code}.html'
                    manifest['pages'].append({'code': code, 'url': pages[code], 'sha256': sha256(data).hexdigest(), 'file': filename})
                    archive.writestr(filename, data)
                archive.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False))
            raw = temp.read_bytes()
            counts = {unit: sum(1 for _ in observations(raw, unit)) for unit in ('panel', 'motif')}
            temp.rename(output)
        outcome = f'Acquired and verified {len(pages)} pages, {counts["panel"]} panels and {counts["motif"]} numbered motifs'
        return {'workers': 6, 'requested_pages': len(pages), 'catalogue_records': counts, 'snapshot_sha256': sha256(raw).hexdigest()}
    finally:
        release(database, claim['token'], outcome)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit('Snapshot already exists')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    print(json.dumps(collect(args.output), indent=2))
