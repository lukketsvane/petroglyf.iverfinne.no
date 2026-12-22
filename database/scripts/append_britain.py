"""Append public British survey records without re-keying historical observations."""
from collections import defaultdict
from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research import britain, public_catalogue as catalogue, source_observations


def append(output):
    manifest = json.loads((output / 'manifest.json').read_bytes())
    groups = defaultdict(list)
    existing = set()
    if manifest['schema'] != 1:
        raise ValueError('Unexpected catalogue schema')
    with (output / 'catalogue.csv').open(encoding='utf-8', newline='') as stream:
        rows = csv.reader(stream)
        if next(rows) != catalogue.SCHEMA.names:
            raise ValueError('Unexpected catalogue columns')
        for key, kind, label, count in rows:
            if key in existing or kind not in catalogue.KINDS:
                raise ValueError('Invalid public observation')
            existing.add(key)
            groups[kind].append((key, label or None, int(count) if count else None))
    if len(existing) != manifest['total'] or set(groups) != {v['kind'] for v in manifest['kinds']}:
        raise ValueError('Incomplete catalogue')
    for item in manifest['kinds']:
        stored = json.loads((output / item['file']).read_bytes())
        if len(stored) != item['count'] or list(map(tuple, stored)) != groups[item['kind']]:
            raise ValueError(f"Conflicting public records for {item['kind']}")

    with TemporaryDirectory(dir=output.parent) as path, closing(sqlite3.connect(':memory:')) as db:
        stage = Path(path)
        source_observations.apply(db, dict(britain.inventories()))
        pending = britain.public_bundle(stage / 'britain.zip')
        by_survey = defaultdict(set)
        seen = set()
        query = 'SELECT source_id, record_id, record_kind FROM source_observations JOIN external_sources USING(source_id)'
        lookup = {key: (kind, label, count) for kind, group in groups.items() for key, label, count in group}
        for source, record, kind in db.execute(query):
            key = britain.public_id(source, record)
            by_survey[source].add(key)
            if key in seen or key in existing and lookup[key] != (kind, None, None):
                raise ValueError('Conflicting British survey identity')
            seen.add(key)
            if key not in existing:
                groups[kind].append((key, None, None))
        if seen != pending:
            raise ValueError('British catalogue and survey bundle differ')
        for survey, identities in by_survey.items():
            if existing & identities and not identities <= existing:
                raise ValueError(f'Partial overlap with {survey}')
        updated = catalogue.write_outputs(groups, manifest['under_review'], stage)
        for file in sorted(stage.iterdir(), key=lambda p: p.name == 'manifest.json'):
            dest = output / file.name
            if not dest.exists() or dest.read_bytes() != file.read_bytes():
                file.replace(dest)
    return {'total': updated['total'], 'added': len(pending - existing)}


if __name__ == '__main__':
    print(json.dumps(append(catalogue.ATLAS.parent / 'public' / 'catalogue-data')))
