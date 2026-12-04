from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import json
import re
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from zipfile import ZipFile


INDEX = 'https://toro-muerto.com/base-de-datos/'
PROJECT = 'https://toro-muerto.com/sobre-el-proyecto/'
SOURCE = 'toro_muerto_outcrops'
SNAPSHOT = 'stone-index.zip'
PAGE_SIZE = 100
PAGING = re.compile(r'\bElementos\s+(\d+)\s*…\s*(\d+)\s+de\s+(\d+)\b')


def page_url(number):
    return INDEX + '?' + urlencode({'dest':'piedra_list', 'sort':'numero', 'ord':'asc', 'pagina':number})


class StoneIndex(HTMLParser):
    def __init__(self, data):
        super().__init__()
        self.text = []
        self.links = []
        self.rows = []
        self.in_table = False
        self.row = None
        self.cell = None
        self.feed(data.decode('utf-8'))

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == 'table' and 'results' in fields.get('class', '').split():
            self.in_table = True
        if tag == 'tr' and self.in_table:
            self.row = []
        if tag == 'td' and self.row is not None:
            self.cell = ([], [])
        if tag == 'a' and fields.get('href'):
            url = urljoin(INDEX, fields['href'])
            self.links.append(url)
            if self.cell is not None:
                self.cell[1].append(url)

    def handle_data(self, data):
        self.text.append(data)
        if self.cell is not None:
            self.cell[0].append(data)

    def handle_endtag(self, tag):
        if tag == 'td' and self.cell is not None:
            words, links = self.cell
            self.row.append((' '.join(''.join(words).split()), links))
            self.cell = None
        if tag == 'tr' and self.row is not None:
            if self.row:
                self.rows.append(self.row)
            self.row = None
        if tag == 'table' and self.in_table:
            self.in_table = False


def index_page(data):
    page = StoneIndex(data)
    ranks = set(PAGING.findall(' '.join(page.text)))
    if len(ranks) != 1:
        raise ValueError('Missing or conflicting Toro Muerto pagination totals')
    start, end, total = map(int, ranks.pop())
    if not 1 <= start <= end <= total or len(page.rows) != end - start + 1:
        raise ValueError('Toro Muerto page has an incomplete row range')
    rows = []
    for row in page.rows:
        if len(row) != 4:
            raise ValueError('Unexpected Toro Muerto index columns')
        (number, links), _, (reported_faces, _), _ = row
        if not re.fullmatch(r'[1-9][0-9]*', number) or len(set(links)) != 1:
            raise ValueError('Missing or ambiguous Toro Muerto stone identity')
        detail = links[0]
        parsed = urlsplit(detail)
        params = parse_qs(parsed.query)
        ids = params.get('id', [])
        if parsed._replace(query='', fragment='').geturl() != INDEX or params.get('dest') != ['piedra'] or len(ids) != 1 or not re.fullmatch(r'[1-9][0-9]*', ids[0]):
            raise ValueError('Unknown Toro Muerto detail record identity')
        count = re.fullmatch(r'(\d+) caras?', reported_faces)
        if not count and reported_faces not in {'–', '-', '—'}:
            raise ValueError('Unknown Toro Muerto decorated-face value')
        rows.append((number, ids[0], int(count[1]) if count else None, detail))
    return (start, end, total), rows, page.links


def verified_outcrops(data):
    with ZipFile(BytesIO(data)) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        pages = manifest['pages']
        total = manifest['total']
        if type(total) is not int or total < 1 or len(pages) != (total+PAGE_SIZE-1)//PAGE_SIZE:
            raise ValueError('Incomplete Toro Muerto snapshot')
        seen_numbers, seen_ids = set(), set()
        for position, page in enumerate(pages, 1):
            name = f'{position:02d}.html'
            if page['name'] != name or page['url'] != (INDEX if position == 1 else page_url(position)):
                raise ValueError('Unexpected Toro Muerto page order or URL')
            body = archive.read(name)
            if sha256(body).hexdigest() != page['sha256']:
                raise ValueError(f'Toro Muerto source checksum differs for {name}')
            ranks, rows, _ = index_page(body)
            if ranks != ((position-1)*PAGE_SIZE+1, min(total,position*PAGE_SIZE), total):
                raise ValueError(f'Toro Muerto pagination changed at {name}')
            for number, identity, faces, detail in rows:
                if number in seen_numbers or identity in seen_ids:
                    raise ValueError(f'Repeated Toro Muerto stone or detail ID: {number}')
                seen_numbers.add(number)
                seen_ids.add(identity)
                if faces:
                    yield number, number, 'Toro Muerto', 'unique', None, json.dumps({
                        'classification':'rock_engraving', 'decorated_face_count':faces,
                        'record_url':detail, 'source_sha256':page['sha256'],
                    },sort_keys=True,separators=(',',':'))
        if len(seen_ids) != total:
            raise ValueError('Toro Muerto snapshot does not cover the published index')


def outcrops(files):
    return verified_outcrops(files[SNAPSHOT])
