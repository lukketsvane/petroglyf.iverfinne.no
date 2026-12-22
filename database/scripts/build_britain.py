"""Derive coordinate-free UK inventories from the HES, ScRAP and HED downloads."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research import britain as gb, source_observations as survey


def sites(data, source):
    from io import BytesIO
    with ZipFile(BytesIO(data)) as archive:
        scotland = source == gb.NRHE
        name = 'Canmore_Points' if scotland else 'Sites and Monuments Record/Sites and Monuments Record'
        encoding = archive.read(name + ('.cpg' if scotland else '.CPG')).decode().strip()
        with archive.open(name + '.dbf') as dbf:
            header = dbf.read(32)
            n, offset, size = struct.unpack_from('<IHH', header, 4)
            fields = {}
            start = 1
            while dbf.tell() < offset:
                field = dbf.read(32)
                if field[:1] == b'\r':
                    break
                name = field[:11].split(b'\0')[0].decode('ascii')
                fields[name] = slice(start, start + field[16])
                start += field[16]
            if size != start:
                raise ValueError('DBF field sizes differ from record length')
            dbf.seek(offset)
            for _ in range(n):
                row = dbf.read(size)
                if len(row) != size:
                    raise ValueError('Truncated survey database')
                if row[:1] == b'*':
                    continue
                if not scotland:
                    code, description, kind, district = (row[fields[k]].decode(encoding).strip()
                                                          for k in ('SMRNo', 'Edited_Typ', 'General_Ty', 'Council'))
                    if gb.NI_MARKS.search(kind + ' ' + description):
                        yield (code.replace(' ', ''), code, ' '.join(description.split()), '',
                               district, kind, '', '')
                    continue
                kind = row[fields['SITETYPE']].decode(encoding).strip()
                if gb.ROCK_ART.search(kind):
                    key, code, name, area = (row[fields[k]].decode(encoding).strip()
                                             for k in ('CANMOREID', 'SITENUMBER', 'NMRSNAME', 'COUNCIL'))
                    yield key, code, name, '', area, kind, key, ''


def categories(rows, label):
    panels = defaultdict(list)
    for _, _, panel_id, _, count, raw in rows:
        attrs = json.loads(raw)
        panels[panel_id].append((attrs.get('motif_type_id', ''), attrs[label], count))
    return {k: json.dumps(sorted(v), ensure_ascii=False, separators=(',', ':')) for k, v in panels.items()}


def scottish_panels(files):
    motifs = categories(survey.scrap(files), 'motif_type')
    for row in survey.csv_rows(files['MCA_Motifs_Data.csv']):
        key = row['SCRAP ID'].strip()
        if key in motifs:
            yield (key, key, row['PANEL NAME'].strip(), row['NO.'].strip(), row['AREA'].strip(),
                   row['PANEL TYPE'].strip(), row['CANMORE'].strip(), motifs.pop(key))
    if motifs:
        raise ValueError('Missing ScRAP panel for reported categories')


def build(nrhe, scrap, nismr, output):
    metadata = {}

    def save(source, label, citation, terms, scope, files, rows):
        _, url, rights, (name,) = gb.SOURCES[source]
        records = sorted(rows, key=lambda row: row[0] if source == gb.NISMR else int(row[0]))
        data = gb.csv_data([gb.FIELDS, *records])
        list(gb.observations({name: data}))
        metadata[source] = {
            'survey': label, 'source': citation, 'terms': terms, 'scope': scope,
            'url': url, 'terms_url': rights, 'records': len(records),
            'inputs': {k: sha256(v).hexdigest() for k, v in files.items()},
            'inventory_sha256': sha256(data).hexdigest(),
        }
        (output / name).write_bytes(data)

    output.mkdir(exist_ok=True, parents=True)
    data = nrhe.read_bytes()
    save(gb.NRHE, 'NRHE', 'Historic Environment Scotland, National Record of the Historic Environment',
         'Contains Historic Environment Scotland data licensed under the Open Government Licence v3.0.',
         'Site entries classified as cup marked, cup and ring marked or Pictish symbol stones. '
         'Source uncertainties and compound classifications are retained.',
         {'Canmore_Points.zip': data}, sites(data, gb.NRHE))
    with ZipFile(scrap) as archive:
        files = {'MCA_Motifs_Data.csv': archive.read('MCA_Motifs_Data.csv')}
    save(gb.SCRAP, 'ScRAP', 'Barnett et al. (2024), A multiscalar methodology for holistic analysis of '
         'prehistoric rock carvings in Scotland, supplementary file 2, doi:10.1186/s40494-024-01183-8.',
         'Source article terms apply. Only survey facts and reported counts are included.',
         'Study panels with positive counts after excluding modern damage, erasure and unspecified variants.',
         files, scottish_panels(files))
    data = nismr.read_bytes()
    save(gb.NISMR, 'NISMR', 'Department for Communities, Historic Environment Division, '
         'Northern Ireland Sites and Monuments Record, December 2026.',
         'Contains public sector information licensed under the Open Government Licence v3.0.',
         'SMR entries reporting cup marking in the general or edited type. Includes findspots and unlocated '
         'records. The name column gives the edited description. No individual carving counts are inferred.',
         {'https://www.communities-ni.gov.uk/sites/default/files/2026-12/sites-monuments-record.zip': data},
         sites(data, gb.NISMR))
    (output / 'britain-sources.json').write_bytes((json.dumps(metadata, indent=2) + '\n').encode())
    return {s: m['records'] for s, m in metadata.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('nrhe', type=Path, help='Canmore_Points.zip')
    parser.add_argument('scrap', type=Path, help='Supplementary file 2 ZIP')
    parser.add_argument('nismr', type=Path, help='HED sites-monuments-record.zip')
    parser.add_argument('--output', type=Path, default=gb.DIRECTORY)
    print(json.dumps(build(**vars(parser.parse_args()))))
