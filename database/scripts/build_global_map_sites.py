#!/usr/bin/env python3
"""Build compact global rock-art site layer (website/atlas/global-sites.json)
from website/public/vector-data/metadata.json.gz.
"""

from __future__ import annotations

import gzip
import json
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
META_PATH = ROOT / "website" / "public" / "vector-data" / "metadata.json.gz"
OUT_PATH = ROOT / "website" / "atlas" / "global-sites.json"

# metadata.json.gz families: ['', 'scene_or_unclassified', 'human', 'animal', 'symbol', 'vessel']
# atlas FAM order: 0=unclassified, 1=human, 2=boat, 3=animal, 4=symbol
FAM_MAP = {0: 0, 1: 0, 2: 1, 3: 3, 4: 4, 5: 2}
PAGE = re.compile(r" \(p\. \d[^()]*\)|, p\. \d[^()]*(?=\))")


def shared_name(names: Counter[str]) -> str:
    """The longest beginning of a name that at least half of the drawings at a point share.

    One point can stand for a whole mountain: 1,765 drawings from 81 named sites hang on one point in the Brandberg.
    """
    begins: Counter[str] = Counter()
    for name, n in names.items():
        words = name.split(" ")
        for i in range(len(words)):
            begins[" ".join(words[: i + 1])] += n
    best = max((part for part, n in begins.items() if 2 * n >= names.total()), key=len, default="")
    return best if best in names else re.sub(r"\s*\([^)]*$", "", best).rstrip(" ,/—&-")


def main() -> None:
    with gzip.open(META_PATH, "rt", encoding="utf-8") as fh:
        meta = json.load(fh)

    countries_lut = meta.get("countries", [])
    regions_lut = meta.get("regions", [])
    sites_lut = meta.get("sites", [])

    by_coord: dict[str, dict] = {}
    geo_items = 0
    for _vid, v in meta.get("items", {}).items():
        lat, lng = v[9], v[10]
        if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)):
            continue
        if not (math.isfinite(lat) and math.isfinite(lng)) or (lat == 0 and lng == 0):
            continue
        if lat < -85 or lat > 85 or lng < -180 or lng > 180:
            continue
        geo_items += 1
        key = f"{lat:.4f},{lng:.4f}"
        country = countries_lut[v[0]] if 0 <= v[0] < len(countries_lut) else ""
        region = regions_lut[v[1]] if 0 <= v[1] < len(regions_lut) else ""
        site = (sites_lut[v[2]] if 0 <= v[2] < len(sites_lut) else "") or (v[11] or "")
        rec = by_coord.get(key)
        if rec is None:
            rec = {
                "lat": round(lat, 4),
                "lng": round(lng, 4),
                "c": country,
                "names": Counter(),
                "region": region,
                "n": 0,
                "fam_mask": 0,
                "from": math.inf,
                "to": -math.inf,
            }
            by_coord[key] = rec
        rec["n"] += 1
        rec["names"][PAGE.sub("", site)] += 1
        if not rec["region"] and region:
            rec["region"] = region
        f_idx = FAM_MAP.get(v[3], 0)
        rec["fam_mask"] |= 1 << f_idx
        if isinstance(v[7], (int, float)) and math.isfinite(v[7]):
            rec["from"] = min(rec["from"], v[7])
        if isinstance(v[8], (int, float)) and math.isfinite(v[8]):
            rec["to"] = max(rec["to"], v[8])

    for r in by_coord.values():
        r["site"] = shared_name(r["names"])
    rows = [
        [
            r["lat"],
            r["lng"],
            r["c"],
            r["site"],
            r["region"],
            r["n"],
            r["fam_mask"],
            int(r["from"]) if math.isfinite(r["from"]) else None,
            int(r["to"]) if math.isfinite(r["to"]) else None,
        ]
        for r in sorted(by_coord.values(), key=lambda x: (-x["n"], x["c"], x["site"]))
    ]
    payload = {
        "columns": ["lat", "lng", "country", "site", "region", "count", "fam_mask", "date_from", "date_to"],
        "rows": rows,
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    distinct_countries = sorted({r[2] for r in rows if r[2]})
    print(
        f"Wrote {OUT_PATH.relative_to(ROOT)}: {len(rows)} geocoded sites "
        f"({geo_items} items, {len(distinct_countries)} countries, {OUT_PATH.stat().st_size / 1024:.1f} KB)"
    )


if __name__ == "__main__":
    main()
