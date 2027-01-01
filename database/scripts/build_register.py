import collections
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
COUNTRIES = {
    'NO': (57.5, 71.6, 4, 32),
    'SE': (55, 69.5, 10, 25),
    'DK': (54.4, 58, 7.5, 16),
    'FI': (59.5, 70.2, 19, 32),
}
CARVING = {'helleristning', 'hällristning', 'slipt bergkunst', 'kalliopiirrokset', 'kaiverrukset'}
CUP = {'skålgrop', 'kuppikalliot', 'kuppikivet'}
PAINT = {'hellemaleri', 'hulemaleri', 'hällmålning', 'kalliomaalaukset'}
MOTIFS = {'acrobat_dancer', 'adorant', 'anthropomorph', 'axe', 'axe_bearer', 'axe_weapon', 'bear', 'bird', 'bronze_age_ship', 'chariot_wagon', 'circle', 'concentric_circle', 'cross', 'dancer', 'deer', 'dog_canine', 'double_spiral', 'elk_head_staff_bearer', 'elk_moose', 'fish', 'footprint', 'frame_figure', 'handprint', 'horse', 'human_procession', 'labyrinth', 'net_figure', 'plough', 'quadruped_animal', 'rider', 'spear_bearer', 'spiral', 'stone_age_boat', 'sun_wheel', 'warrior', 'weapon'}
NOT_ROCK_ART = {'se:carving gourd material gourd hoarding patterns drawing drawing drawing dr'}  # a photograph of a gourd from the Congo
WRONG_POINT = {'shfa:52'}  # on Zealand by its name, in Jutland by its point
# Names and types of the Danish places in the register's own words. Europeana, where they come from, gives the names in machine English.
DENMARK = ROOT/'research/results/places-denmark-20270101.json'
# What the whole place is called in the Norwegian register, where a part had only "Gruppe A" or a number for a name.
NORWAY = ROOT/'research/results/places-norway-20270101.json'
# Numbers a picture archive took from the wrong parish, and carvings the Swedish register calls medieval, later or recent.
SWEDEN = ROOT/'research/results/places-sweden-20270101.json'
DANISH = {'Helleristning/billedsten': 1, 'Skåltegn': 2}
REGISTERS = ('raa:', 'askeladden:', 'fi:museovirasto_', 'dk:kuas_')
KNOWN_AS = {'raa:L1979:7007': 'Hästhallen', 'raa:L1977:9967': 'Hägvide', 'raa:L1964:6294': 'Högsbyn', 'raa:L2017:3383': 'Slagsta'}  # the register has only a number
FIELDS = ['lat','lon','country','id','name','region','kind','date_from','date_to','precision_m','geo_level','source_url','motif_summary','archives','traced_figures']

def category(r):
    tags = {v.strip().casefold() for v in (r.get('motif_summary') or '').split(',')}
    kind = (1 if tags & CARVING else 0) | (2 if tags & CUP else 0) | (4 if tags & PAINT else 0)
    if not kind and tags & MOTIFS and 'shfa' in (r.get('archives') or '').split(', '):
        kind = 1
    return kind or 8

def settled(rows, rejected):
    """One row for each place: Europeana and the picture archives list again what a national register has."""
    danish, norwegian, swedish = (json.loads(path.read_text(encoding='utf8')) for path in (DENMARK, NORWAY, SWEDEN))
    registered = [row for row in rows if row[3].startswith(REGISTERS)]
    first, places = {(*row[:3], row[4].casefold()): row for row in registered}, []
    by_id = {row[3]: row for row in rows}
    for uid, other in swedish['another_parish'].items():
        if uid in by_id and other['right'] in by_id:
            by_id[other['right']][14] += by_id[uid][14]
            by_id[uid][14] = 0
    for row in rows:
        lat, lon, country, uid, name = row[:5]
        twin = first.setdefault((lat, lon, country, name.casefold()), row)
        again = twin is not row and not uid.startswith(REGISTERS)
        if uid.startswith('wm:'):  # a pin from a picture archive; one has only the country for a name
            again = name == 'Sweden' or any(math.hypot(r[0]-lat, (r[1]-lon)*math.cos(math.radians(lat)))*111.2 < .1 for r in registered)
        elif again and not twin[3].startswith(REGISTERS):  # two pictures of one place
            words = [w for r in (twin, row) for w in r[12].split(', ') if w and w != 'unclassified_motif']
            twin[12] = ', '.join(dict.fromkeys(words)) or twin[12]
            twin[6] = (twin[6] | row[6]) & 7 or 8
            twin[14] += row[14]
        if again:
            rejected['listed_twice'] += 1
        elif uid in NOT_ROCK_ART or uid in danish['no_rock_art'] or uid in swedish['recent']:
            rejected['not_rock_art'] += 1
        elif uid in WRONG_POINT:
            rejected['missing_or_unverified_coordinates'] += 1
        elif uid in swedish['another_parish'] and 'raa_fornsok' not in row[13]:
            rejected['another_parish'] += 1
        else:
            places.append(row)
    for row in places:
        if row[3] in danish['places']:
            row[4], row[12] = danish['places'][row[3]]
            row[6] = DANISH.get(row[12], 8)
        elif row[3] in norwegian['places']:
            row[4] = norwegian['places'][row[3]]
        elif row[3] in KNOWN_AS:
            row[4] = f'{KNOWN_AS[row[3]]}, {row[4]}'
        elif row[3] in swedish['later']:
            row[12], row[7], row[8] = swedish['later'][row[3]]
            row[6] = 1
    return places

def export(records):
    rows, rejected = [], collections.Counter()
    ids = set()
    for r in records:
        country = r.get('country')
        if country not in COUNTRIES:
            rejected['outside_scope'] += 1
            continue
        lat, lon = r.get('lat'), r.get('lon')
        if not all(isinstance(v, (int,float)) and math.isfinite(v) for v in (lat,lon)) or r.get('geo_level') not in ('site_centroid','panel_exact'):
            rejected['missing_or_unverified_coordinates'] += 1
            continue
        south, north, west, east = COUNTRIES[country]
        if not (south <= lat <= north and west <= lon <= east):
            rejected['outside_country_bounds'] += 1
            continue
        url = r.get('source_url') or ''
        u = urlsplit(url)
        if u.scheme not in ('http','https') or not u.netloc or u.username or u.password:
            rejected['missing_public_source'] += 1
            continue
        uid = r['site_uid']
        if uid in ids:
            raise ValueError(f'Duplicate site ID: {uid}')
        ids.add(uid)
        kind = category(r)
        rows.append([round(lat,6),round(lon,6),country,uid,r.get('site_name') or '',r.get('region_or_fylke') or '',kind,r.get('date_from_year'),r.get('date_to_year'),r.get('geo_precision_m'),r['geo_level'],url,r.get('motif_summary') or '',r.get('archives') or '',r.get('traced_figure_count') or 0])
    return published(rows, rejected)

def published(rows, rejected):
    rows, by_country = settled(rows, rejected), collections.defaultdict(collections.Counter)
    for row in rows:
        counts = by_country[row[2]]
        counts['total'] += 1
        for k, label in [(1,'carvings'),(2,'cup_marks'),(4,'paintings'),(8,'unclassified')]:
            if row[6] & k:
                counts[label] += 1
    return {'fields':FIELDS,'rows':rows,'summary':dict(by_country),'excluded':dict(rejected)}

def main():
    path = ROOT/'helleristninger/dataset/sites.jsonl'
    with path.open(encoding='utf-8-sig') as f:
        data = export(json.loads(line) for line in f if line.strip())
    target = ROOT.parent/'website/atlas/register.json'
    target.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    print(json.dumps({'total':len(data['rows']),'summary':data['summary'],'excluded':data['excluded']},ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
