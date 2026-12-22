"""Extract named surfaces and scoped counts after build_sweden.py writes the site inventory."""
import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research import sweden as se
from research.sweden import (COUNT, COUNTS, COUNT_FIELDS, NUMERIC, REPORTS, SCOPE, SUBUNIT,
                             SURFACE, SURFACES, SURFACE_FIELDS, TERM_IDS, TERM_INDEX,
                             count_key, public_id, require, surface_key)
from scripts.build_sweden import digest, flag, write_csv

HEADER = re.compile(r'^\s*(?:1\)\s*)?(?:hällristning(?:en|sområde|område)?|skålgropsförekomst(?:en)?|älvkvarnsförekomst(?:en)?)(?=[\s,:.(])', re.I)
SITE_HEADER = re.compile(r'^\s*(?:1\)\s*)?(?:svärdslipningssten|svärdslipningshäll|häll med sliprännor|hällristning(?:en)?|skålgropsförekomst(?:en)?|älvkvarnsförekomst(?:en)?)(?=[\s,:.(])', re.I)
DECLARED = re.compile(r'\b(?P<n>[2-9]|[1-9][0-9])\s+(?:häll)?ristnings?ytor\b', re.I)
LABEL = r'(?:[1-9][0-9]?|[A-Z])'
ELEMENT = r'(?:Hällristning(?:s?yta)?|Skålgropsförekomst|Älvkvarnsförekomst)'
EDGES = [
    rf'\b(?:Hällristnings?yta|Hällristning,?\s+yta|Yta)\s+\(?(?P<label>{LABEL})\)?\s*(?=[,:.])',
    rf'\b(?:Hällristning|Skålgropsförekomst|Älvkvarnsförekomst)\s+\((?P<label>{LABEL})\)\s*(?=[,:.])',
    rf'\b{ELEMENT}\s+(?P<label>[A-Z])\s*(?=[,:.])',
    rf'\b(?P<label>{LABEL})[.,:)]\s+{ELEMENT}\s*(?=[,: ])',
]
EDGES = [re.compile(p) for p in EDGES]


def named_surfaces(text):
    if not HEADER.match(text):
        return []
    totals = list(DECLARED.finditer(text))
    if len(totals) != 1 or totals[0].start() > 220:
        return []
    total = totals[0]
    if re.search(r'(?:\bca\.?|\bcirka|\bomkring|\bungefär|[-–\d])\s*$',text[:total.start()],re.I):
        return []
    n = int(total['n'])
    for label_re in EDGES:
        found = list(label_re.finditer(text, total.end()))
        if len(found) != n:
            continue
        names = [m['label'] for m in found]
        if names != [str(i+1) for i in range(n)] and names != [chr(i+65) for i in range(n)]:
            continue
        out = []
        for i, m in enumerate(found):
            end = found[i+1].start() if i+1 < n else len(text)
            out.append((m['label'], m.start(), end, m.end(), total))
        return out
    return []


ANCHOR = re.compile(r'\b(?:bestående\s+av|består\s+av)\s+', re.I)
END = re.compile(r'\.(?=\s|[A-ZÅÄÖ]|$)|\n\s*\n|;')
UNCERTAINTY = re.compile(
    r"\?|kvalitetssäkrad|\b(?:osäk\w*|eventuell\w*|möjlig\w*|trolig\w*|sannolikt|förmodligen|"
    r"vittringsgrop\w*|geologisk\w*|naturlig\w*|modern\w*|sentida?\w*|nyhuggen\w*|"
    r"borr(?:hål|grop|märke)\w*|graffiti\w*|nyupptäck\w*|ytterligare|tillkom\w*|"
    r"fler|minst|färre|maximalt|åtminstone|utg(?:år|ick)|senare|borttagen\w*|förstörd\w*|utplån\w*)\b", re.I)
NON_PRIMARY = re.compile(
    r'(?:^|[.!?\s])(?:[2-9]|[1-9]\d)\)\s*(?:är[:\s]|[A-ZÅÄÖ])|'
    r'(?:^|[.!?\s])(?:[B-F]\)|[Yy]ta\s+[\dA-Z])|(?:häll)?ristnings?ytor|'
    r'\b(?:Förekomst|[pP]lats|[gG]rupp)\s+[2-9B-Z]\b|hällristningsområde', re.I)
DIMENSION = re.compile(
    r'^\s*[:,.]\s*(?:(?:[Hh]ällristning|[Ss]kålgropsförekomst|[Ää]lvkvarnsförekomst)[,.]*\s*)?'
    r'(?P<start>(?P<approx>ca\s+)?(?P<first>\d{1,2}(?:[.,]\d{1,3})?)\s*[x×]\s*'
    r'(?P<second>\d{1,2}(?:[.,]\d{1,3})?)\s*m\b)(?!\s*[x×])')


def dims(text, head, anchor):
    m = DIMENSION.match(text[head:anchor])
    if not m:
        return ()
    def mm(name):
        value = Decimal(m[name].replace(',', '.')) * 1000
        if value <= 0 or value > 100000 or value != int(value):
            raise ValueError('Invalid named surface dimension')
        return int(value)
    return mm('first'), mm('second'), 'approximate' if m['approx'] else 'reported', head+m.start('start'), head+m.end('start')


FILLERS = (
    'böjd linje', 'böjda linjer', 'linjer och fragment', 'ormvindlingar', 'benpar', 'huggen yta',
    'människofigur', 'människa', 'djurfigur', 'fotsula', 'fotsulefigur', 'fågelfigur', 'vagnsfigur', 'vagn',
    'obestämbar figur', 'ränna', 'rännformig fördjupning', 'slipränna', 'slipyta', 'skeppsfigur',
    'avlång fördjupning', 'ramfigur', 'spårstämpel', 'cirkelfigur', 'cirkel', 'ringfigur', 'ring',
    'skålgrop', 'älvkvarn', 'fragment', 'övrig figur', 'övriga figurer', 'fragmentarisk figur',
    'övrigt bestämbar figur', 'övrigt bestämbara figurer', 'huggna linjer', 'huggen linje',
    'linjer', 'linje', 'streck', 'uthuggen yta', 'uthuggna ytor', 'helt uthuggen yta', 'helt uthuggna ytor',
    'hjulkors', 'kors', 'korsfigur', 'korsfigurer', 'ringkors', 'båglinje', 'båglinjer',
    'oval skålgrop', 'ovala skålgropar', 'avlång skålgrop', 'avlånga skålgropar', 'runda skålgropar',
    'fragmentariska figurer', 'fågel', 'fåglar', 'yxa', 'yxor', 'skiva', 'skivor',
    'ormfigur', 'fotfigur', 'fotfigurer', 'spjut', 'svärd', 'yxfigur', 'yxfigurer',
    'klövspår', 'hjul', 'ben', 'båge', 'bågar', 'trädfigur', 'trädfigurer', 'fyrfotadjur', 'orm',
    'händer', 'hand', 'ormar', 'fyrfota djur', 't-formig figur', 'båt', 'båtar')
TERMS = sorted([*NUMERIC.keys(), *FILLERS], key=lambda w: (-len(w), w))
TOKEN = re.compile(r'(?P<number>[1-9]\d{0,3})\s+(?P<word>' + '|'.join(
    w.replace(' ', r'\s+') for w in TERMS) + r')\b', re.I)
SEP = re.compile(r'\s*(?:,\s*(?:(?:och|samt)\s+)?|\s+(?:och|samt)\s+)', re.I)
MEASURE_END = re.compile(
    r',\s*\d{1,3}(?:[.,]\d+)?(?:\s*[-–]\s*\d{1,3}(?:[.,]\d+)?)?\s*(?:cm|m)'
    r'\s+(?:i\s+)?(?:diam(?:eter)?|l(?:ånga)?|stora|br(?:eda)?)\b',
    re.I)


def block_counts(text, start, end, official, allow_cups):
    stop = END.search(text, start, end)
    if stop:
        end = stop.start()
    clause = text[start:end].rstrip()
    pos = 0
    items = []
    while True:
        m = TOKEN.match(clause, pos)
        if not m:
            return []
        items.append(m)
        if m.end() == len(clause):
            break
        if (len(items) == 1 and MEASURE_END.match(clause, m.end())
                and not TOKEN.search(clause, m.end())):
            break
        sep = SEP.match(clause, m.end())
        if not sep:
            return []
        pos = sep.end()
    output = []
    singles = {
        'människofigur':'human', 'människa':'human', 'skeppsfigur':'ship',
        'fotsula':'footprint', 'fotsulefigur':'footprint', 'djurfigur':'animal', 'cirkel':'circle',
        'cirkelfigur':'circle', 'ringfigur':'circle', 'ring':'circle', 'ränna':'channel_depression',
        'rännformig fördjupning':'channel_depression', 'slipränna':'grinding_groove',
        'slipyta':'grinding_surface', 'avlång fördjupning':'elongated_depression', 'fågelfigur':'bird',
        'vagn':'cart', 'vagnsfigur':'cart', 'ramfigur':'frame', 'spårstämpel':'track',
        'obestämbar figur':'undetermined', 'skålgrop':'cup_mark', 'älvkvarn':'cup_mark',
    }
    tokens = [' '.join(m['word'].lower().split()) for m in items]
    broad_counts = Counter(NUMERIC[t][2] if t in NUMERIC else singles.get(t) for t in tokens)
    for m in items:
        word = ' '.join(m['word'].lower().split())
        qty = int(m['number'])
        if word not in NUMERIC or qty < 2:
            continue
        key, label, broad = NUMERIC[word]
        if broad not in official or broad_counts[broad] != 1 or (broad == 'cup_mark' and not allow_cups):
            continue
        if broad == 'cup_mark' and len(re.findall(r'(?:skålgrop|älvkvarn)',clause,re.I)) != 1:
            continue
        output.append((key, qty, word, start + m.start(), start + m.end(), broad))
    return output


def extract(text, official):
    if not text or UNCERTAINTY.search(text):
        return [], []
    labels = named_surfaces(text)
    surfaces = []
    result = []
    if labels:
        for label, start, end, head, total in labels:
            m = ANCHOR.search(text, head, end)
            if not m or m.start()-head > 120:
                return [], []
            measured = dims(text, head, m.start())
            surfaces.append((label, total['n'], total.start(), total.end(), start, head, *(
                measured or ('', '', '', '', ''))))
            for item in block_counts(text, m.end(), end, official, True):
                result.append((label, *item))
    elif SITE_HEADER.match(text) and not NON_PRIMARY.search(text):
        head = SITE_HEADER.match(text).end()
        anchor = ANCHOR.search(text, head)
        end = END.search(text, head)
        if (anchor and (not end or end.start() > anchor.start() or not text[end.end():anchor.start()].strip())
                and not ANCHOR.search(text, anchor.end())):
            for item in block_counts(text, anchor.end(), len(text), official, False):
                result.append(('', *item))
    return surfaces, result


def prior_record_labels(inventories):
    with (inventories / 'bohuslan-counts.csv').open(encoding='utf-8',newline='') as f:
        prior = list(csv.DictReader(f))
    named = {r['source_label'].split(' Yta')[0] for r in prior if r['source_scope']=='named_surface'}
    labels = {r['source_label'].split(' Yta')[0] for r in prior}
    labels.update(label.split(':')[0] for label in set(labels) if not se.NUM.fullmatch(label))
    with (inventories / 'bohuslan-report-16.csv').open(encoding='utf-8',newline='') as f:
        labels.update(r['kmr_lamning_id'] for r in csv.DictReader(f))
    return named, labels


def direct_evidence(gpkg, directory):
    kmr = directory / se.SNAPSHOT
    metadata = json.loads((directory / se.METADATA).read_bytes())
    require(digest(gpkg) == metadata['source_sha256'] == se.SHA, 'Unexpected KMR data version')
    require(digest(kmr) == metadata['inventory_sha256'], 'Changed source type inventory')
    parents = {}
    official = defaultdict(set)
    with kmr.open(encoding='utf-8',newline='') as f:
        for row in csv.DictReader(f):
            if row['record_type'] != 'Hällristning' or row['description_flag'] != 'no_flag':
                continue
            fid = int(row['site_fid'])
            official[fid].add(row['category'])
            parents[fid] = row
    conn = sqlite3.connect(gpkg.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)
    conn.execute('PRAGMA query_only=ON')
    try:
        for fid in sorted(parents):
            row = parents[fid]
            key = row['uuid']
            number = row['register_number']
            src = conn.execute("""SELECT beskrivning,lamningstyp,aktualitetstatus,antikvariskbedomning,skadestatus,
                                 uuid,lamningsnummer FROM lamning WHERE fid=?""", (fid,)).fetchone()
            require(src and src[1:4] == ('Hällristning','Bekräftad i fält','Fornlämning') and src[4]!='Förstörd'
                    and src[5:] == (key,number) and flag(src[0]) == 'no_flag', f'Unverified site {number}')
            yield key, number, row['raa_number'], fid, src[0], official[fid]
    finally:
        conn.close()


def extract_tables(source, inventories, out):
    prior_named, historical = prior_record_labels(inventories)
    named, count_rows = [], []
    excluded = Counter()
    keys, totals, category_counts, type_counts = set(), {}, Counter(), Counter()
    for key, number, raa, fid, text, official in source:
        labels, counts = extract(text, official)
        if not labels and not counts:
            continue
        if raa in prior_named or number in prior_named:
            excluded['surfaces_prior_named_records'] += len(labels)
            excluded['counts_prior_named_records'] += len(counts)
            continue
        if {number,raa,raa.split(':')[0]} & historical:
            excluded['counts_prior_bohuslan_coverage'] += len(counts)
            counts = []
        common = [key, number, fid, sha256(text.encode('utf-8')).hexdigest()]
        for row in labels:
            label, total, begin, finish, header, after, first, second, precision, start, end = row
            require(DECLARED.fullmatch(text[begin:finish]) and int(total)==len(labels)
                    and label in text[header:after], f'Unmatched composition heading at {number}')
            if first:
                check = DIMENSION.match(text[after:])
                require(check and text[start:end] == check['start'], f'Scale mismatch at {number}')
            identity = public_id(SURFACE, surface_key(key, label))
            require(identity not in keys, f'Duplicate surface {number} {label}')
            keys.add(identity)
            totals[key] = int(total)
            named.append([*common, *row])
        for label, token, quantity, term, start, end, site_token in counts:
            require(label or token!='cup_mark', 'Site cup statement overlapping legacy coverage')
            require(site_token in official and quantity >= 2, 'Unsupported site or singular motif')
            evidence = TOKEN.fullmatch(text[start:end])
            require(evidence and int(evidence['number']) == quantity and
                       ' '.join(evidence['word'].lower().split()) == term, 'Source wording mismatch')
            identity = public_id(COUNT, count_key(key, label, token))
            ref = public_id(SURFACE, surface_key(key, label)) if label else ''
            require(not ref or ref in keys, 'Unlinked quantitative observation')
            require(identity not in keys, 'Duplicate quantitative observation')
            keys.add(identity)
            scope = SUBUNIT if label else SCOPE
            type_counts[scope] += 1
            category_counts[token] += 1
            count_rows.append([*common, label, token, quantity, TERM_IDS[term], start, end, site_token])
    require(named and count_rows and sum(totals.values()) == len(named), 'Incomplete surface inventory')
    require(len(keys) == len(named)+len(count_rows), 'Duplicate identities')
    out.mkdir(parents=True,exist_ok=True)
    write_csv(out / SURFACES, SURFACE_FIELDS, sorted(named))
    write_csv(out / COUNTS, COUNT_FIELDS, sorted(count_rows))
    meta = {
        'schema': 1, 'url': se.SERIES, 'terms': se.TERMS, 'source_sha256': se.SHA,
        'field': 'lamning.beskrivning', 'offsets': 'Zero-based Unicode code points with exclusive end.',
        'surfaces': {
            'source': SURFACE, 'kind': 'rock_art_surface', 'rows': len(named), 'sites': len(totals),
            'dimensions': sum(bool(r[-1]) for r in named), 'inventory_sha256': digest(out / SURFACES),
            'scope': SUBUNIT, 'unit': 'Each row names a distinct rock-art surface in a site description. Only complete, explicitly labelled sequences matching the reported total are included.',
            'scale': 'Pairs in the surface heading are given in original order, converted from metres to millimetres. Block dimensions and missing units are excluded.',
        },
        'counts': {
            'source': COUNT, 'kind': 'panel_motif_count', 'rows': len(count_rows),
            'sites': len({r[0] for r in count_rows}), 'inventory_sha256': digest(out / COUNTS),
            'by_scope': type_counts, 'by_category': category_counts,
            'unit': 'A directly reported plural quantity for one category at a single site or one explicitly named surface. Numeric quantities are never expanded to individual motifs. A count can concern a narrower category than its associated site type.',
            'terms': TERM_INDEX,
        },
        'excluded': excluded,
        'criteria': [
            'Exact join to the checked site type inventory, field-confirmed rock carving and ancient monument.',
            'No description warning, question mark or selected indications of uncertainty, modern alteration or destruction.',
            'No named surfaces already reported by the Bohuslän count survey on the same labelled site.',
            'No site-wide cup counts, no counts at sites matching prior Bohuslän inventory labels or report 16 register numbers.',
            'Source statements identify recorded units. Physical overlap between different registers remains possible.',
        ],
    }
    (out / REPORTS).write_text(json.dumps(meta, indent=2, ensure_ascii=False,sort_keys=True)+'\n',encoding='utf-8')
    print('Named surfaces',len(named),'sites',len(totals),'with dimensions',meta['surfaces']['dimensions'])
    print('Counts',len(count_rows),'sites',meta['counts']['sites'],type_counts,category_counts,excluded)
    for source, (_, _, _, filenames) in se.SOURCES.items():
        if source != se.SOURCE:
            files = {f: (out / f).read_bytes().replace(b'\r\n', b'\n') for f in filenames}
            list(se.report_entries(files))
    return meta


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gpkg', type=Path)
    parser.add_argument('out', type=Path, help='Directory containing the checked site inventory')
    parser.add_argument('--inventories', type=Path, default=se.DIRECTORY,
                        help='Directory containing prior Bohuslän inventories')
    args = parser.parse_args()
    extract_tables(direct_evidence(args.gpkg, args.out), args.inventories, args.out)
