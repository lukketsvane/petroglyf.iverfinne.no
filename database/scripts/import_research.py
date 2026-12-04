import argparse
import collections
import hashlib
import json
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

INCLUDE = ('sources', 'metadata', 'scientific_record', 'dataset', 'qa',
           'pipeline_science', 'science', 'explorer', 'atlas', 'figma_assets',
           'releases', 'taxonomy.json', 'CONSOLIDATION_MANIFEST.json')

def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args])

def read_jsonl(p):
    with p.open(encoding='utf-8-sig') as f:
        for line in f:
            if line.strip():
                yield json.loads(line)

def digest(p, name='sha256'):
    with p.open('rb') as f:
        return hashlib.file_digest(f, name).hexdigest()

def safe_rel(s):
    p = PurePosixPath(s.replace('\\', '/'))
    if p.is_absolute() or '..' in p.parts or ':' in s:
        raise ValueError(s)
    return Path(*p.parts)

def extract(repo, commit, staging):
    paths = ['helleristninger/' + p for p in INCLUDE] + ['requirements-archive.txt']
    tree = {}
    for entry in git(repo, 'ls-tree', '-r', '-z', '-l', commit, '--', *paths).split(b'\0'):
        if not entry:
            continue
        info, name = entry.split(b'\t', 1)
        mode, kind, sha, size = info.split()
        assert kind == b'blob' and mode in (b'100644', b'100755')
        tree[name.decode('utf8')] = (sha.decode(), int(size))
    total = sum(size for _, size in tree.values())
    if shutil.disk_usage(staging).free < total + 200_000_000:
        raise RuntimeError('Insufficient free disk space')
    print(f'Copying {len(tree):,} tracked research files, {total:,} bytes from {commit}', flush=True)
    verified = {}
    process = subprocess.Popen(['git','-c','core.autocrlf=false','-c','core.eol=lf','-C',str(repo),'archive','--format=tar',commit,'--',*paths], stdout=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=process.stdout, mode='r|') as tar:
            for member in tar:
                if member.isdir():
                    continue
                if not member.isfile() or member.name not in tree:
                    raise ValueError(f'Unexpected member {member.name}')
                rel = safe_rel(member.name)
                if rel.parts[0] == 'helleristninger':
                    rel = Path(*rel.parts[1:])
                out = staging / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as inp, out.open('xb') as f:
                    shutil.copyfileobj(inp, f)
                sha, size = tree[member.name]
                h = hashlib.sha1(f'blob {size}\0'.encode())
                h256 = hashlib.sha256()
                with out.open('rb') as f:
                    for chunk in iter(lambda: f.read(1048576), b''):
                        h.update(chunk)
                        h256.update(chunk)
                if out.stat().st_size != size or h.hexdigest() != sha:
                    raise ValueError(f'Git blob hash mismatch: {rel}')
                verified[member.name] = h256.hexdigest()
                if len(verified) % 4000 == 0:
                    print(f'Verified {len(verified):,}/{len(tree):,}', flush=True)
        if process.wait() or set(verified) != set(tree):
            raise RuntimeError('Incomplete archive')
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    return verified

def restore_raw(repo, staging):
    paths = {}
    for manifest in (staging/'sources').glob('*/manifest.jsonl'):
        for r in read_jsonl(manifest):
            rel, sha = r.get('raw_path'), r.get('sha256')
            if not rel or not sha or len(sha) != 64:
                continue
            rel = safe_rel(rel)
            if rel.parts[0] in ('hellerisninger','helleristninger'):
                rel = Path(*rel.parts[1:])
            if rel.parts[0] != 'sources':
                continue
            if rel in paths and paths[rel] != sha:
                raise ValueError(f'Conflicting raw file hashes: {rel}')
            paths[rel] = sha
    local = {}
    for legacy in ('hellerisninger','helleristninger'):
        source = repo/legacy/'sources'
        if source.is_dir():
            for directory in source.glob('*'):
                for folder in ('raw','quarantine_raw'):
                    p = directory/folder
                    if p.is_dir():
                        for file in p.iterdir():
                            if file.is_file():
                                local.setdefault(file.name, []).append(file)
    restored = {}
    for rel, sha in paths.items():
        out = staging/rel
        if out.is_file():
            if digest(out) != sha:
                raise ValueError(f'Existing raw hash mismatch: {rel}')
            restored[rel.as_posix()] = sha
            continue
        candidates = local.get(rel.name, [])
        for candidate in candidates:
            if digest(candidate) == sha:
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(candidate, out)
                if digest(out) != sha:
                    raise ValueError(f'Copy hash mismatch: {rel}')
                restored[rel.as_posix()] = sha
                break
    print(f'Raw source files: {len(restored):,}/{len(paths):,} hash-verified', flush=True)
    return restored, sorted(rel.as_posix() for rel in paths if rel.as_posix() not in restored)

def audit(root):
    figures=list(read_jsonl(root/'dataset/figures.jsonl'))
    sites=list(read_jsonl(root/'dataset/sites.jsonl'))
    ids={r['figure_id'] for r in figures}
    assert len(ids)==len(figures)>0 and sites
    missing=[r['figure_id'] for r in figures if not (root/safe_rel(r['svg_path'])).is_file()]
    if missing:
        raise ValueError(f'{len(missing)} missing SVG files')
    return {'figures':len(figures),'sites':len(sites),'geolocated_figures':sum(r.get('lat') is not None and r.get('lon') is not None for r in figures),'svg_files':len(list((root/'scientific_record/svg').glob('*.svg'))),'figures_by_country':dict(collections.Counter(r.get('country') for r in figures))}

def main():
    checkout=Path(__file__).resolve().parents[2]
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,default=checkout.parent/'jigsaw.iverfinne.no')
    parser.add_argument('--target',type=Path,default=checkout)
    parser.add_argument('--ref',default='dfbda5bb37ce82a9f33b8ef5bc5b0f8c8b9ec0dc')
    a=parser.parse_args()
    repo,checkout=a.source.resolve(),a.target.resolve()
    target=checkout/'database'
    if repo==checkout or not (checkout/'website/atlas/index.html').is_file() or (target/'helleristninger').exists():
        raise SystemExit('Incorrect destination or research directory already exists')
    assert Path(git(target,'rev-parse','--show-toplevel').decode().strip()).resolve()==checkout
    commit=git(repo,'rev-parse',a.ref).decode().strip()
    ignore=checkout/'.gitignore'
    previous=ignore.read_text(encoding='utf8') if ignore.exists() else ''
    rules=['/database/helleristninger/','/database/.petroglyf-import-*/']
    with ignore.open('a',encoding='utf8') as f:
        for rule in rules:
            if rule not in previous.splitlines():
                f.write(('\n' if previous and not previous.endswith('\n') else '')+rule+'\n')
                previous+=rule+'\n'
    stage=Path(tempfile.mkdtemp(prefix='.petroglyf-import-',dir=target))
    try:
        hashes=extract(repo,commit,stage)
        restored,missing=restore_raw(repo,stage)
        result=audit(stage)
        report={'source_commit':commit,'tracked_files':len(hashes),'audit':result,'raw_restored':len(restored),'missing_raw':missing,'sha256_git_files':hashes,'sha256_raw_files':restored}
        (stage/'MIGRATION_MANIFEST.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        stage.rename(target/'helleristninger')
        print(json.dumps({k:v for k,v in report.items() if k not in ('missing_raw','sha256_git_files','sha256_raw_files')},ensure_ascii=False),flush=True)
        print(f'Missing raw source paths: {len(missing)}',flush=True)
        print('MIGRATION COMPLETE',flush=True)
    finally:
        if stage.exists():
            shutil.rmtree(stage)

if __name__=='__main__':
    main()
