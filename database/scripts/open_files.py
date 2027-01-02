"""Write the workbook, the table and the map layers that people can open, using only the Python standard library."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
import gzip
from hashlib import sha256
import json
from operator import itemgetter
import os
from pathlib import Path
import re
from string import ascii_uppercase as LETTERS
import subprocess
from urllib.parse import unquote
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


WEBSITE = Path(__file__).resolve().parents[2] / 'website'
COUNTRIES = {
    'AM': 'Armenia', 'AR': 'Argentina', 'AU': 'Australia', 'AW': 'Aruba', 'AZ': 'Azerbaijan', 'BQ': 'Bonaire',
    'BO': 'Bolivia', 'BR': 'Brazil', 'BS': 'Bahamas', 'CA': 'Canada', 'CH': 'Switzerland', 'CL': 'Chile',
    'CN': 'China', 'CO': 'Colombia', 'CU': 'Cuba', 'CW': 'Curaçao', 'DJ': 'Djibouti', 'DK': 'Denmark', 'DO': 'Dominican Republic', 'DZ': 'Algeria', 'EG': 'Egypt', 'ER': 'Eritrea', 'ES': 'Spain',
    'ET': 'Ethiopia', 'FI': 'Finland', 'FJ': 'Fiji', 'FR': 'France',
    'GB': 'United Kingdom', 'GD': 'Grenada', 'GP': 'Guadeloupe', 'GY': 'Guyana', 'ID': 'Indonesia', 'IE': 'Ireland', 'IM': 'Isle of Man',
    'IN': 'India', 'IR': 'Iran', 'IT': 'Italy', 'JO': 'Jordan', 'KG': 'Kyrgyzstan', 'KH': 'Cambodia', 'KR': 'South Korea', 'KZ': 'Kazakhstan', 'LA': 'Laos', 'LS': 'Lesotho',
    'LY': 'Libya', 'MA': 'Morocco', 'MM': 'Myanmar', 'MN': 'Mongolia', 'MT': 'Malta', 'MW': 'Malawi', 'MX': 'Mexico', 'MY': 'Malaysia', 'NA': 'Namibia', 'NE': 'Niger', 'NI': 'Nicaragua', 'NO': 'Norway',
    'NO/SE': 'Norway or Sweden', 'PE': 'Peru', 'PF': 'French Polynesia', 'PG': 'Papua New Guinea', 'PK': 'Pakistan', 'PR': 'Puerto Rico', 'PT': 'Portugal', 'RU': 'Russia',
    'SA': 'Saudi Arabia', 'SD': 'Sudan', 'SE': 'Sweden', 'SO': 'Somalia', 'SR': 'Suriname', 'SV': 'El Salvador', 'TH': 'Thailand', 'TJ': 'Tajikistan', 'TO': 'Tonga', 'TR': 'Türkiye', 'TZ': 'Tanzania', 'US': 'United States', 'UZ': 'Uzbekistan',
    'VC': 'St. Vincent & Grenadines', 'VE': 'Venezuela', 'VU': 'Vanuatu', 'ZA': 'South Africa', 'ZW': 'Zimbabwe'
}
# The words of the library page (website/app/vectors/english-labels.mjs) for these codes.
FAMILIES = {
    'animal': 'animals', 'human': 'people', 'vessel': 'ships and boats', 'symbol': 'signs and symbols',
    'scene_or_unclassified': 'scenes, or no name yet'
}
TECHNIQUES = {
    'pecking': 'pecked', 'engraving': 'carved or engraved', 'painting': 'painted', 'engraved_and_painted': 'engraved and painted',
    'incised': 'cut in fine lines', 'pecked_and_incised': 'pecked and cut in fine lines', 'charcoal_drawing': 'drawn with charcoal'
}
# What stands in front of the number of a picture, for each archive.
PICTURES = {
    'altarockart': 'Alta Museum tracing', 'shfa': 'SHFA image', 'unimus': 'Unimus picture', 'wikimedia': 'Wikimedia Commons picture',
    'zenodo_shfa': 'SHFA 3D data, Zenodo', 'digitaltmuseum': 'Bohuslän Museum picture',
    'museovirasto_europeana': 'Finnish Heritage Agency, Europeana item', 'kuas_europeana': 'Danish heritage agency, Europeana item',
    'europeana': 'Museum of World Culture, Europeana item'
}
KINDS = {'carvings': 1, 'cup_marks': 2, 'paintings': 4, 'not_stated': 8}


def read(name):
    data = (WEBSITE / name).read_bytes()
    return json.loads(gzip.decompress(data) if name.endswith('.gz') else data)


def swedish_pictures():
    """For each picture of the Swedish archive who made it, and the year, in brackets to stand behind its number."""
    record = read('../database/research/results/shfa-pictures-20270101.json')
    words = ([maker is not None and record['makers'][maker], year and str(year)] for maker, year, _ in record['pictures'].values())
    return {number: f" ({', '.join(filter(None, both))})" if any(both) else '' for number, both in zip(record['pictures'], words)}


def archive_pictures(made):
    """For each drawing from the picture archives: the picture in words, and what gave the drawing its name."""
    figures = read('atlas/figures.json')
    found = {}
    for values in figures['rows']:
        row = dict(zip(figures['fields'], values))
        archive = figures['archives'][row['archive']]
        number = unquote(re.sub(r'^http.*/(item|html)/|\?.*', '', row['url_id']))  # some archives give a whole address
        named = 'archive' if figures['motif_sources'][row['motif_source']] == 'archive' else 'AI model'
        found[row['id']] = f"{PICTURES[archive]} {number}{made.get(number, '') if archive == 'shfa' else ''}", named
    return found


def source_words(key, locator, work, made):
    """For a drawing from a book, a survey or an archive that was added later: where it was cut from."""
    later = re.match(r'(shfa|wikimedia|unimus)(-[a-z]+)?-(\d+)-', key)
    if later:  # the number of the picture stands in the ID
        archive, museum, number = later.groups('')
        place = re.sub(r'^\w+ \((shfa_|unimus:)[^)]*\), ', '', locator)
        number += made.get(number, '') if archive == 'shfa' else ''
        return f"{PICTURES[archive]}{museum.replace('-', ' ').upper()} {number}, {place}"
    if ' ' in locator:
        return locator
    return f'{work}: {locator}' if locator else work  # a bare code says too little


def rounded(degrees):
    """To two decimals. A half goes away from zero as on the pages, while round() would go to the even digit."""
    return None if degrees is None else float(Decimal(degrees).quantize(Decimal('0.01'), ROUND_HALF_UP))


def drawings():
    index, meta = read('public/vector-data/index.json'), read('public/vector-data/metadata.json.gz')
    collections, names, made = read('app/collections.json'), read('app/vectors/plain-names.json'), swedish_pictures()
    pictures = archive_pictures(made)
    lists = [meta[name] for name in ('countries', 'regions', 'sites', 'families', 'classes', 'periods', 'techniques')]
    for key, _, group, _ in index['records']:
        *numbers, date_from, date_to, latitude, longitude, locator = meta['items'][key]
        country, region, place, family, motif, period, technique = (words[n] for words, n in zip(lists, numbers))
        collection, size = collections[group], meta['sizes_mm'].get(key, {})
        named, dated = collection['named'], collection['dated']
        if group == 'figures':
            source, named = pictures[key]
            if re.match(r'L\d|Askeladden', locator):  # the number of the place in the national register
                source += ', ' + locator
        else:
            source = source_words(key, locator, collection['source'], made)
            if re.search(r', engraving \d+:\d+ \(', locator):  # checked against the book, whose own word stands in the brackets
                named = 'source'
        if dated == 'name' and motif == 'unclassified_motif':  # no name, so nothing follows from it
            dated = 'collection'
        yield {
            'id': key,
            'country_code': country,
            'country': COUNTRIES.get(country, country),
            'region': region,
            'place': place,
            'name': names.get(motif, {}).get('name') or motif.replace('_', ' '),
            'class': motif,
            'name_basis': 'none' if motif == 'unclassified_motif' else named,
            'family': FAMILIES.get(family, family),
            'period': period,
            'date_from': date_from,
            'date_to': date_to,
            'date_basis': 'none' if date_from is None and date_to is None else dated,
            'technique': TECHNIQUES.get(technique, technique),
            # About a kilometre, the same for every country: some places are better not pointed out.
            'latitude': rounded(latitude),
            'longitude': rounded(longitude),
            'source': source,
            'collection': collection['title'],
            'height_mm': size.get('height'),
            'width_mm': size.get('width'),
            'svg_file': f'{group}/{key}.svg'
        }


def nordic_places():
    register, types = read('atlas/register.json'), read('public/catalogue-data/sweden-map.json')
    for values in register['rows']:
        row = dict(zip(register['fields'], values))
        kind, noted = row['kind'], types.get(row['id'], [])
        # The register calls every Swedish place a carving. The types noted there tell where it is cup marks, as on the map.
        if kind == KINDS['carvings'] and 'Cup mark' in noted:
            kind = KINDS['cup_marks'] | (KINDS['carvings'] if len(noted) > 1 else 0)
        yield {
            'id': row['id'],
            'name': row['name'],
            'country_code': row['country'],
            'region': row['region'],
            **{name: 'yes' if kind & bit else 'no' for name, bit in KINDS.items()},
            'recorded_types': '; '.join(noted),
            'register_words': row['motif_summary'].replace('_', ' '),
            'date_from': row['date_from'],
            'date_to': row['date_to'],
            'latitude': row['lat'],
            'longitude': row['lon'],
            'position': 'the panel' if row['geo_level'] == 'panel_exact' else 'centre of the place',
            'precision_m': int(row['precision_m']),
            'register_link': row['source_url'].split('?utm_')[0]
        }


def drawing_places(rows):
    """One point for each position that drawings share. Those with the most drawings come first, so they lie lowest on a map."""
    points = defaultdict(lambda: {name: Counter() for name in ('place', 'region', 'country_code', 'country', 'family')})
    for row in rows:
        if row['latitude'] is not None:
            for name, counts in points[row['longitude'], row['latitude']].items():
                # Without the page of the book that some places have behind them: "Scotland (Allen 1903 Part III, p. 9)".
                counts[re.sub(r' \([^()]*(\b\d{4}\b|\bp\.)[^()]*\)$', '', row[name])] += 1
    for (longitude, latitude), found in sorted(points.items(), key=lambda point: -sum(point[1]['family'].values())):
        words = {name: [word for word, _ in counts.most_common()] for name, counts in found.items()}
        more = len(words['place']) - 5
        yield longitude, latitude, {
            'places': '; '.join(words['place'][:5]) + (f' and {more} more' if more > 0 else ''),
            **{name: '; '.join(words[name]) for name in ('region', 'country_code', 'country')},
            'drawings': sum(found['family'].values()),
            **{re.sub('[^a-z]+', '_', family): found['family'][family] for family in FAMILIES.values()},
            'latitude': latitude,
            'longitude': longitude
        }


# The styles of the workbook: plain, a heading, text that runs over several lines, and the title.
PLAIN, HEADING, TEXT, TITLE = '', ' s="1"', ' s="2"', ' s="3"'
SHEETS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
OFFICE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PACKAGE = 'http://schemas.openxmlformats.org/package/2006'
STYLES = f'''<styleSheet xmlns="{SHEETS}">
<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font>
<font><b/><sz val="18"/><name val="Calibri"/></font></fonts>
<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>'''
UNPRINTABLE = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f]')  # XML has no place for these
WIDTHS = {
    'id': 30, 'country': 20, 'region': 34, 'place': 36, 'name': 28, 'class': 22, 'family': 24, 'period': 32, 'technique': 24,
    'source': 60, 'source_url': 60, 'collection': 48, 'svg_file': 50, 'recorded_types': 32, 'register_words': 28, 'position': 20, 'register_link': 60
}


def read_me(columns, drawing_count, country_count, place_count, maker, dataset=None):
    # The same version as on the pages of the site (website/app/library.js).
    today = datetime.now(timezone.utc)
    commit = os.environ.get('VERCEL_GIT_COMMIT_SHA') or subprocess.run(
        ['git', 'rev-parse', 'HEAD'], cwd=WEBSITE, capture_output=True, text=True, check=True).stdout
    hub = f'https://huggingface.co/datasets/{dataset}' if dataset else None
    lines = [
        ('What this is', f'Petroglyf is a free library of {drawing_count:,} drawings of rock carvings and paintings from {country_count} '
                         f'countries and territories, with a register of {place_count:,} places in the Nordic countries.'),
        ('', 'Almost every drawing is an outline that a computer program cut out of a picture somebody else had made, such as a '
             'printed plate, a tracing on plastic or a rubbing.'),
        ('', 'One carving can have several drawings, and a large site can have several entries in the registers, so the number of rows '
             'is not a number of carvings or sites.'),
        ('How far to trust it', 'Use the names to search, and do not take them as identifications.'),
        ('', 'The years are a range for a tradition, a region or a site, hardly ever for the single figure.'),
        ('', 'No check by a rock art specialist is recorded, so go back to the source named on a drawing before you build on it.'),
        ('What you may do', 'We ask for no payment and no credit. What we share is outlines, not the pictures they were cut from. '
                            'Those belong to the archives and books named on the drawings.'),
        ('How to refer to it', f'{maker} ({today.year}). Petroglyf, a library of rock art drawings. Version of {today.day} {today:%B %Y} '
                               f'({commit[:9]}). {hub or "https://petroglyf.iverfinne.no"}'),
        ('', 'The library changes. The letters and numbers in brackets name the version that this file was made from. It is kept at '
             f'https://github.com/lukketsvane/petroglyf.iverfinne.no/tree/{commit[:9]}, so others can find exactly what you used.'),
        ('', 'For one drawing, add its ID and the source named on it.' if hub else
             'For one drawing, add its ID, the source named on it and its own address, https://petroglyf.iverfinne.no/vectors/?inspect=ID.'),
        ('Positions', 'The positions of the drawings are rounded to two decimals, about a kilometre, in the same way for every country. '
                      'A point stands for a site, a parish or a region, never for the exact spot of a carving, and some places are better '
                      'not pointed out. The Nordic places keep the position that the public registers give.'),
        ('Mistakes', f'If something is wrong, or should not be shown, tell us: {hub}/discussions or '
                     'https://github.com/lukketsvane/petroglyf.iverfinne.no/issues/new' if hub else
                     'If something is wrong, or should not be shown, tell us: https://petroglyf.iverfinne.no/about/#wrong')
    ]
    yield [TITLE], ['Petroglyf']
    yield from (([HEADING, TEXT], line) for line in lines)
    for key, sheet in (('drawings', 'Drawings'), ('places', 'Nordic places')):
        yield [], []
        yield [HEADING] * 3, [f'Columns of {sheet}', 'What they hold', 'An empty cell means']
        yield from (([HEADING, TEXT, TEXT], [column['name'], column['meaning'], column['empty']]) for column in columns[key])


def table(names, rows):
    heading, plain = [HEADING] * len(names), [PLAIN] * len(names)
    return [(heading, names)] + [(plain, row) for row in rows]


def sheet_xml(widths, rows, strings, area):
    """One sheet, piece by piece. Every text stands once in the workbook, and a cell holds its number."""
    view = '<sheetView showGridLines="0" workbookViewId="0"/>'
    if area:
        view = '<sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView>'
    columns = ''.join(f'<col min="{n}" max="{n}" width="{width}" customWidth="1"/>' for n, width in enumerate(widths, 1))
    yield f'<worksheet xmlns="{SHEETS}"><sheetViews>{view}</sheetViews><cols>{columns}</cols><sheetData>'
    for n, (styles, values) in enumerate(rows, 1):
        cells = ''
        for letter, style, value in zip(LETTERS, styles, values):
            if isinstance(value, str) and value:
                cells += f'<c r="{letter}{n}"{style} t="s"><v>{strings[value]}</v></c>'
            elif value not in (None, ''):
                cells += f'<c r="{letter}{n}"{style}><v>{value}</v></c>'
        yield f'<row r="{n}">{cells}</row>'
    yield '</sheetData>' + (f'<autoFilter ref="{area}"/>' if area else '') + '</worksheet>'


def strings_xml(strings):
    yield f'<sst xmlns="{SHEETS}" uniqueCount="{len(strings)}">'
    yield from (f'<si><t>{escape(UNPRINTABLE.sub("", text))}</t></si>' for text in strings)
    yield '</sst>'


def write_workbook(path, sheets):
    """sheets: for each one its name, the widths of its columns, its rows, and whether it is a table to filter."""
    strings = defaultdict(lambda: len(strings))
    areas = [f'A1:{LETTERS[len(widths) - 1]}{len(rows)}' if filtered else '' for _, widths, rows, filtered in sheets]
    parts = [('worksheet', f'worksheets/sheet{n}.xml') for n in range(1, len(sheets) + 1)]
    parts += [('styles', 'styles.xml'), ('sharedStrings', 'sharedStrings.xml')]
    kind = 'application/vnd.openxmlformats-officedocument.spreadsheetml'
    types = ''.join(f'<Override PartName="/xl/{name}" ContentType="{kind}.{part}+xml"/>'
                    for part, name in [('sheet.main', 'workbook.xml'), *parts])
    links = ''.join(f'<Relationship Id="rId{n}" Type="{OFFICE}/{part}" Target="{name}"/>' for n, (part, name) in enumerate(parts, 1))
    entries = names = ''
    for n, ((sheet, *_), area) in enumerate(zip(sheets, areas), 1):
        entries += f'<sheet name="{sheet}" sheetId="{n}" r:id="rId{n}"/>'
        if area:  # Excel wants the area of the filter buttons here as well
            area = re.sub('[A-Z]+', r'$\g<0>$', area)
            names += f'<definedName name="_xlnm._FilterDatabase" localSheetId="{n - 1}" hidden="1">\'{sheet}\'!{area}</definedName>'

    with ZipFile(path, 'w') as book:
        def write(name, pieces):
            entry = ZipInfo(name)
            entry.compress_type = ZIP_DEFLATED
            with book.open(entry, 'w') as out:
                out.write(b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n')
                for piece in pieces:
                    out.write(piece.encode())

        write('[Content_Types].xml', [f'<Types xmlns="{PACKAGE}/content-types"><Default Extension="rels" ContentType="application/vnd.'
                                      f'openxmlformats-package.relationships+xml"/>{types}</Types>'])
        write('_rels/.rels', [f'<Relationships xmlns="{PACKAGE}/relationships"><Relationship Id="rId1" Type="{OFFICE}/officeDocument" '
                              'Target="xl/workbook.xml"/></Relationships>'])
        write('xl/_rels/workbook.xml.rels', [f'<Relationships xmlns="{PACKAGE}/relationships">{links}</Relationships>'])
        write('xl/workbook.xml', [f'<workbook xmlns="{SHEETS}" xmlns:r="{OFFICE}"><sheets>{entries}</sheets>'
                                  f'<definedNames>{names}</definedNames></workbook>'])
        write('xl/styles.xml', [STYLES])
        for (_, widths, rows, _), area, (_, name) in zip(sheets, areas, parts):
            write(f'xl/{name}', sheet_xml(widths, rows, strings, area))
        write('xl/sharedStrings.xml', strings_xml(strings))


def write_layer(path, name, description, points):
    """A map layer in the GeoJSON format: for each point its longitude, its latitude and what is known about it."""
    with path.open('w', encoding='utf8', newline='\n') as out:
        head = json.dumps({'type': 'FeatureCollection', 'name': name, 'description': description}, ensure_ascii=False)
        out.write(head[:-1] + ', "features": [')
        for n, (longitude, latitude, facts) in enumerate(points):
            feature = {
                'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [longitude, latitude]},
                'properties': {key: None if value == '' else value for key, value in facts.items()}
            }
            out.write((',\n' if n else '\n') + json.dumps(feature, ensure_ascii=False, separators=(',', ':')))
        out.write('\n]}\n')


def write_files(output, maker='Iver Finne', dataset=None, links=None):
    output.mkdir(parents=True, exist_ok=True)
    columns = json.loads(json.dumps(read('app/data-columns.json')))
    all_drawings = list(drawings())
    if links is not None:
        where = [c['name'] for c in columns['drawings']].index('source') + 1
        columns['drawings'].insert(where, {
            'name': 'source_url',
            'meaning': 'The address of the picture, the page or the book that the drawing was cut from.',
            'empty': 'We have no address on the web for the source.'
        })
        for row in all_drawings:
            row['source_url'] = links.get(row['id']) or ''
    if dataset:
        hub = f'https://huggingface.co/datasets/{dataset}'
        for column in columns['drawings']:
            if column['name'] == 'id':
                column['meaning'] = 'The ID of the drawing.'
            elif column['name'] == 'source':
                column['meaning'] = column['meaning'].replace(
                    'Where a collection holds several books or papers, the page of the drawing on the site names them.',
                    'Where a collection holds several books or papers, source_url leads to the one it is from, and the table collections names them.')
            elif column['name'] == 'svg_file':
                column['meaning'] = column['meaning'].replace(
                    'https://petroglyf.iverfinne.no/vector-data/tracings.zip', f'{hub}/resolve/main/tracings.zip')
    drawing_names, place_names = ([column['name'] for column in columns[key]] for key in ('drawings', 'places'))
    drawing_rows = [[row[name] for name in drawing_names] for row in all_drawings]
    drawing_rows.sort(key=itemgetter(*map(drawing_names.index, ('country', 'region', 'place', 'id'))))  # one rock after the other
    place_rows = [[row[name] for name in place_names] for row in nordic_places()]
    countries = {row[drawing_names.index('country_code')] for row in drawing_rows} - {'', 'NO/SE'}
    workbook, drawing_table, place_layer, drawing_layer = files = [output / name for name in (
        'petroglyf.xlsx', 'petroglyf-drawings.csv', 'petroglyf-nordic-places.geojson', 'petroglyf-drawing-places.geojson')]

    write_workbook(workbook, [
        ('Read me', [22, 90, 42], list(read_me(columns, len(drawing_rows), len(countries), len(place_rows), maker, dataset)), False),
        ('Drawings', [WIDTHS.get(name, 14) for name in drawing_names], table(drawing_names, drawing_rows), True),
        ('Nordic places', [WIDTHS.get(name, 14) for name in place_names], table(place_names, place_rows), True)
    ])
    with drawing_table.open('w', encoding='utf-8-sig', newline='') as out:  # with the mark that makes Excel read the letters right
        csv.writer(out).writerows([drawing_names, *drawing_rows])
    places = (dict(zip(place_names, row)) for row in place_rows)
    write_layer(place_layer, 'Nordic places', 'Places with rock art in the public registers and archives of Sweden, Norway, Finland and '
                'Denmark. The sheet Read me in petroglyf.xlsx says what the columns hold.',
                ((place.pop('longitude'), place.pop('latitude'), place) for place in places))
    write_layer(drawing_layer, 'Places of the drawings', 'A point stands for a site, a parish or a region, never for the exact spot of a '
                'carving. It is rounded to two decimals, about a kilometre. The drawings at a point are the rows of petroglyf-drawings.csv '
                'with the same latitude and longitude.', drawing_places(dict(zip(drawing_names, row)) for row in drawing_rows))

    archive = output.resolve().parent / 'vector-data' / 'tracings.zip'
    if archive.exists():
        files.append(archive)
    with (output / 'SHA256SUMS.txt').open('w', encoding='ascii', newline='\n') as sums:
        for path in files:
            check = sha256()
            with path.open('rb') as stream:
                for block in iter(lambda: stream.read(2 ** 20), b''):
                    check.update(block)
            sums.write(f'{check.hexdigest()}  {path.name}\n')
    return len(drawing_rows), len(place_rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    folder = parser.parse_args().output
    drawing_count, place_count = write_files(folder)
    print(f'{drawing_count:,} drawings and {place_count:,} Nordic places in {folder}')
