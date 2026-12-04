from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import json
import re
from zipfile import ZipFile


INDEX = 'https://helleristninger-nordbornholm.dk/norre-herred/allinge-sandvig-sogn'
SOURCE_ID = 'nordbornholm_hammersholm'
PANEL_SOURCE = SOURCE_ID + '_panels'
MOTIF_SOURCE = SOURCE_ID + '_motifs'
H37_SOURCE = SOURCE_ID + '_h37_motifs'
SNAPSHOT = 'allinge-sandvig.zip'
ROOT_PANEL = re.compile(r'H\d+[A-Z]?')
AREA = re.compile(r'(H\d+)OMR(\d+)')
MOTIF_WORDS = {
    'helleristningsskib': 'ship', 'helleristningsskibe': 'ship', 'skåltegn': 'cup_mark',
    'fodtegn': 'foot', 'kredstegn': 'ring', 'hjulkors': 'wheel_cross', 'heste': 'horse',
}
COUNT = re.compile(r'(?:(ca\.|mindst|højst)\s+)?(\d+)\s+(' + '|'.join(MOTIF_WORDS) + r')\b', re.I)


class Page(HTMLParser):
    def __init__(self, data):
        super().__init__()
        self.blocks = []
        self.links = []
        self.link = None
        self.feed(data.decode('utf-8'))

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.link = (dict(attrs).get('href', ''), [])

    def handle_data(self, data):
        if data.strip():
            self.blocks.append(' '.join(data.split()))
        if self.link:
            self.link[1].append(data)

    def handle_endtag(self, tag):
        if tag == 'a' and self.link:
            self.links.append((self.link[0], ' '.join(''.join(self.link[1]).split())))
            self.link = None


def index_pages(data):
    pattern = r'(?:H\d+[a-z]?(?: Omr\s*\d+)?|Område H\d+|Hist\s*\d+|N\d{8})'
    found = [(re.sub(r'\W', '', label).upper(), url) for url, label in Page(data).links
             if url.startswith(INDEX + '/') and '?' not in url and '#' not in url and re.fullmatch(pattern, label, re.I)]
    pages = dict(found)
    if not pages or len(set(pages.values())) != len(pages) or any(pages[code] != url for code, url in found):
        raise ValueError('Nordbornholm index has missing or conflicting source pages')
    return pages


def stable_json(fields):
    return json.dumps(fields, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def observations(data, unit):
    with ZipFile(BytesIO(data)) as archive:
        source = json.loads(archive.read('manifest.json'))
        index = archive.read('index.html')
        if sha256(index).hexdigest() != source['index_sha256']:
            raise ValueError('Nordbornholm index checksum differs')
        index_records = index_pages(index)
        pages = {}
        for entry in source['pages']:
            code, url = entry['code'], entry['url']
            if code in pages or index_records.get(code) != url or entry['file'] != f'{code}.html':
                raise ValueError(f'Invalid Nordbornholm page identity {code}')
            page = archive.read(entry['file'])
            if sha256(page).hexdigest() != entry['sha256']:
                raise ValueError(f'Nordbornholm source checksum differs for {code}')
            pages[code] = url, ' '.join(Page(page).blocks), entry['sha256']
        if pages.keys() != index_records.keys():
            raise ValueError('Nordbornholm archive is missing indexed pages')
    panels = {}
    for code, value in pages.items():
        panel_code = code.removeprefix('OMRÅDE')
        if ROOT_PANEL.fullmatch(panel_code):
            if panel_code in panels:
                raise ValueError(f'Repeated Nordbornholm panel: {panel_code}')
            panels[panel_code] = value
    if unit == 'panel':
        for code, (url, text, digest) in sorted(panels.items()):
            if not re.search(r'\(\s*' + code + r'\s*\)', text, re.I):
                raise ValueError(f'Nordbornholm panel code missing from the source: {code}')
            summary = re.search(r'\bResum[eé]\s*:\s*(.*?)(?<!\bca)\.(?=\s|$)', text, re.I)
            values = summary.group(1).split(' hvoraf ', 1)[0] if summary else ''
            values = re.split(r'\b(?:hertil|usikkert|usikre)\b', values, maxsplit=1, flags=re.I)[0]
            counts = {}
            for qualifier, number, name in COUNT.findall(values):
                motif = MOTIF_WORDS[name.lower()]
                if motif in counts:
                    raise ValueError(f'Ambiguous source count for {code}: {motif}')
                counts[motif] = {'quantity': int(number), 'qualifier': {'ca.':'approximate','mindst':'minimum','højst':'maximum'}.get(qualifier.lower(),'reported')}
            yield code, code, 'Hammersholm', 'unique', None, stable_json({
                'record_url':url, 'source_sha256':digest, 'classification':'rock_engraving', 'reported_counts':counts,
            })
    elif unit == H37_SOURCE:
        if 'H37' not in panels:
            raise ValueError('Hammersholm H37 is missing from the source snapshot')
        url, text, digest = panels['H37']
        numbers = {int(number) for number in re.findall(r'\bsk[iï]b nr\. (\d+)\b', text, re.I)}
        if (url != f'{INDEX}/h37' or numbers != {1, 2, 3, 4, 5, 6}
                or not re.search(r'muligt enkeltfuret skib \(sk[iï]b nr\. 6\).*?forbundet med en vis usikkerhed', text, re.I)):
            raise ValueError('Hammersholm H37 ship numbering or uncertainty differs from the reviewed source')
        for number in sorted(numbers - {6}):
            record_id = f'H37-{number:02}'
            yield record_id, record_id, 'H37', 'unique', 1, stable_json({
                'source_url': url, 'source_sha256': digest, 'motif_class': 'ship',
            })
    elif unit == 'motif':
        seen = set()
        for code, (url, text, digest) in sorted(pages.items()):
            match = AREA.fullmatch(code)
            if not match or match[1] not in panels:
                continue
            parent, area = match.groups()
            heading = re.search(r'\bOmråde\s+' + area + r'\s+med\s+skib\s+(\d+)\s*[-–]\s*(\d+)\b', text, re.I)
            if not heading:
                continue
            start, finish = map(int, heading.groups())
            sample = re.search(r'Fokus på\s+(\d+)\s+af i alt\s+(\d+)\s+helleristningsskibe', text, re.I)
            if not sample or int(sample[1]) != finish - start + 1 or not 1 <= start <= finish <= int(sample[2]):
                raise ValueError(f'Nordbornholm source numbering differs from its stated coverage: {code}')
            for number in range(start, finish + 1):
                record_id = f'{parent}-ship-{number}'
                if record_id in seen:
                    raise ValueError(f'Repeated Nordbornholm motif ID: {record_id}')
                seen.add(record_id)
                yield record_id, str(number), parent, 'unique', None, stable_json({
                    'record_url':url, 'source_sha256':digest, 'motif_class':'ship', 'source_area':int(area),
                })
        if not seen:
            raise ValueError('No individual figures have source numbering')
    else:
        raise ValueError(f'Unknown Nordbornholm record unit {unit}')


def panel_supplement(files):
    return (row for row in observations(files[SNAPSHOT], 'panel') if row[0] not in {'H72', 'H75'})
