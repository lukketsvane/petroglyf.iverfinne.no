"""Replay reviewed British place links. No panel or motif equivalence is implied."""
from collections import defaultdict
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path

from . import britain


def build(public, rules=britain.DIRECTORY / 'britain-links.csv'):
    sites = {key: (nation, detail) for key, nation, _, detail in
             json.loads((public / 'catalogue-data/britain.json').read_bytes())}
    gallery = public / 'vector-data'
    with gzip.open(gallery / 'metadata.json.gz') as stream:
        metadata = json.load(stream)
    groups = defaultdict(list)
    for drawing, _, collection, _ in json.loads((gallery / 'index.json').read_bytes())['records']:
        item = metadata['items'][drawing]
        if metadata['countries'][item[0]] == 'GB':
            key = collection, metadata['sites'][item[2]], metadata['regions'][item[1]]
            groups[key].append((drawing, item[11]))

    sources = {'NHLE': britain.NHLE, 'NRHE': britain.NRHE}
    by_site = defaultdict(list)
    seen = set()
    with rules.open(encoding='utf-8', newline='') as stream:
        for rule in csv.DictReader(stream):
            key = rule['observation_id']
            source = sources[rule['survey']]
            nation, site = sites[key]
            if (britain.public_id(source, rule['register_id']) != key
                    or nation != rule['nation'] or nation != rule['region'].split(', ')[-1]
                    or site['survey'] != rule['survey'] or site['record_kind'] != 'rock_art_site'
                    or site['name'] != rule['register_name'] or site['region'] != rule['register_region']
                    or site['source_type'] != rule['register_type'] or not rule['basis'].strip()):
                raise ValueError(f'Changed or unreviewed British site: {key}')
            group = rule['collection'], rule['site'], rule['region']
            ids = sorted(d for d, locator in groups[group] if rule['locator_contains'] in locator)
            if (not ids or len(ids) != int(rule['drawings']) or len(ids) != len(set(ids))
                    or not seen.isdisjoint(ids)
                    or sha256('\n'.join(ids).encode()).hexdigest() != rule['drawing_ids_sha256']):
                raise ValueError(f'Changed or ambiguous British drawing group: {group}')
            seen.update(ids)
            by_site[key].extend(ids)
    if not by_site:
        raise ValueError('Empty British drawing links')
    return [[key, sorted(ids)] for key, ids in sorted(by_site.items())]


def publish(public):
    links = build(public)
    output = public / 'catalogue-data/britain-links.json'
    output.write_text(json.dumps(links, separators=(',', ':')) + '\n', encoding='utf-8')
    with output.with_suffix('.csv').open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle, lineterminator='\n')
        writer.writerow(['observation_id', 'tracing_id'])
        writer.writerows((key, drawing) for key, drawings in links for drawing in drawings)


if __name__ == '__main__':
    publish(Path(__file__).resolve().parents[2] / 'website/public')
