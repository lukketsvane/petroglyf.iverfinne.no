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
FIELDS = ['lat','lon','country','id','name','region','kind','date_from','date_to','precision_m','geo_level','source_url','motif_summary','archives','traced_figures']

def category(r):
    tags = {v.strip().casefold() for v in (r.get('motif_summary') or '').split(',')}
    kind = (1 if tags & CARVING else 0) | (2 if tags & CUP else 0) | (4 if tags & PAINT else 0)
    if not kind and tags & MOTIFS and 'shfa' in (r.get('archives') or '').split(', '):
        kind = 1
    return kind or 8

def export(records):
    rows, rejected = [], collections.Counter()
    by_country = collections.defaultdict(collections.Counter)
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
        counts = by_country[country]
        counts['total'] += 1
        for k, label in [(1,'carvings'),(2,'cup_marks'),(4,'paintings'),(8,'unclassified')]:
            if kind & k:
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
