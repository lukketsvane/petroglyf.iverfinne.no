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
from project_coordination import acquire, registry, release
from research.toro_muerto import INDEX, PAGE_SIZE, index_page, page_url, verified_outcrops


def download(url):
    request = Request(url, headers={'User-Agent':'Petroglyf catalogue source verification'})
    with urlopen(request,timeout=25) as response:
        if response.url != url or response.headers.get_content_type() != 'text/html':
            raise ValueError(f'Unexpected Toro Muerto inventory response: {url}')
        content = response.read(500001)
    if not 2000 <= len(content) <= 500000:
        raise ValueError(f'Unexpected Toro Muerto page size: {url}')
    return content


def collect(output):
    first = download(INDEX)
    claim_db = registry()
    claim = acquire(claim_db,'database','toro-muerto-outcrop-inventory','toro-muerto:index',sha256(first).hexdigest())
    outcome = 'Toro Muerto index acquisition failed'
    try:
        (_, index_end, total), _, links = index_page(first)
        last = (total+PAGE_SIZE-1)//PAGE_SIZE
        if index_end != min(total,PAGE_SIZE) or last > 50 or last > 1 and page_url(last) not in links:
            raise ValueError('Index did not confirm the final Toro Muerto page')
        with TemporaryDirectory(prefix='toro-muerto-',dir=output.parent) as temporary:
            stage = Path(temporary)/'inventory.zip'
            urls = [INDEX,*(page_url(number) for number in range(2,last+1))]
            manifest = {'total':total,'pages':[]}
            with ZipFile(stage,'w',ZIP_DEFLATED) as archive, ThreadPoolExecutor(max_workers=4) as fleet:
                payloads = [first,*fleet.map(download,urls[1:])]
                for number,(url,body) in enumerate(zip(urls,payloads,strict=True),1):
                    name = f'{number:02d}.html'
                    manifest['pages'].append({'name':name,'url':url,'sha256':sha256(body).hexdigest()})
                    archive.writestr(name,body)
                archive.writestr('manifest.json',json.dumps(manifest,indent=2))
            snapshot = stage.read_bytes()
            rows = sum(1 for _ in verified_outcrops(snapshot))
            if rows == 0 or output.exists():
                raise ValueError('Missing decorated stone records or snapshot already exists')
            stage.rename(output)
        outcome = f'Verified {rows} decorated stones across {last} primary index pages'
        return {'workers':4,'pages':last,'index_rows':total,'decorated_outcrops':rows,'archive_sha256':sha256(snapshot).hexdigest()}
    finally:
        release(claim_db,claim['token'],outcome)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit('Snapshot already exists')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    print(json.dumps(collect(args.output),indent=2))
