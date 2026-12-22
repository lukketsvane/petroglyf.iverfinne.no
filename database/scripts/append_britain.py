"""Append a public survey without re-keying historical observations."""
import argparse
from collections import defaultdict
from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research import bohuslan, britain, ireland, public_catalogue as catalogue, source_observations, sweden


def append(output, survey=britain):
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
        source_observations.apply(db, dict(survey.inventories()))
        pending = survey.public_bundle(stage / survey.BUNDLE)
        by_survey = defaultdict(set)
        seen = set()
        query = """SELECT source_id, record_id, record_kind, json_extract(attributes, '$.motif_class'),
                          reported_count, identity_status
                   FROM source_observations JOIN external_sources USING(source_id)"""
        lookup = {key: (kind, label, count) for kind, group in groups.items() for key, label, count in group}
        for source, record, kind, classification, count, status in db.execute(query):
            key, label, count = catalogue.public_row(source, record, classification, count)
            by_survey[source].add(key)
            if status != 'unique' or key in seen or key in existing and lookup[key] != (kind, label, count):
                raise ValueError('Conflicting survey identity')
            seen.add(key)
            if key not in existing:
                groups[kind].append((key, label, count))
        if seen != pending:
            raise ValueError('Catalogue and survey bundle differ')
        for source, identities in by_survey.items():
            if existing & identities and not identities <= existing:
                raise ValueError(f'Partial overlap with {source}')
        updated = catalogue.write_outputs(groups, manifest['under_review'], stage)
        for file in sorted(stage.iterdir(), key=lambda p: p.name == 'manifest.json'):
            dest = output / file.name
            if not dest.exists() or dest.read_bytes() != file.read_bytes():
                file.replace(dest)
    return {'total': updated['total'], 'added': len(pending - existing)}


if __name__ == '__main__':
    surveys = {'britain': britain, 'bohuslan': bohuslan, 'ireland': ireland, 'sweden': sweden}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--survey', choices=surveys, default='britain')
    print(json.dumps(append(catalogue.ATLAS.parent / 'public' / 'catalogue-data', surveys[parser.parse_args().survey])))
