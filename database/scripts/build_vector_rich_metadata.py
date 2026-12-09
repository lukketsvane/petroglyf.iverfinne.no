"""Backfill rich archaeological metadata across tracing-sources manifests and build metadata.json.gz."""

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parents[2]
TRACING_SOURCES_DIR = REPO_ROOT / "database" / "research" / "tracing-sources"
VECTOR_DATA_DIR = REPO_ROOT / "website" / "public" / "vector-data"
ATLAS_DIR = REPO_ROOT / "website" / "atlas"
SOURCES_MANIFEST_DIR = REPO_ROOT / "database" / "helleristninger" / "sources"
RARAA_OUTLINES_MANIFEST = REPO_ROOT / "database" / ".local" / "raraa-vector-recovery-20261205" / "published-baseline-manifest.json"
STOW_BATCH_JSON = REPO_ROOT / "database" / ".local" / "stow-1930" / "stow-1930-batch.json"
AUDIT_PATH = REPO_ROOT / "database" / "research" / "results" / "vector-metadata-audit.json"

POLICY_RE = re.compile(
    r"creative\s*commons|\bcc\s*by\b|\bcc0\b|public\s+domain|contributor:|licen[cs]|attribution|credit|europeana",
    re.I,
)
MAX_GZIP_BYTES = 500_000


def clean_region(value, country=""):
    if not value:
        return ""
    text = str(value).strip()
    if "http://" in text or "https://" in text or "europeana" in text.lower():
        text = re.sub(r"https?://\S+", "", text).strip()
        words = []
        for w in text.split():
            if w.lower() not in {x.lower() for x in words}:
                words.append(w)
        if country == "SE" and any(w.lower() in {"sverige", "sweden"} for w in words):
            return "Sweden"
        return " ".join(words)
    return text

CLASS_TO_FAMILY = {
    "acrobat_dancer": "human",
    "anthropomorph": "human",
    "hunter_warrior": "human",
    "lur_blower": "human",
    "rider": "human",
    "bronze_age_ship": "vessel",
    "stone_age_boat": "vessel",
    "bear": "animal",
    "bird": "animal",
    "bison": "animal",
    "bovid": "animal",
    "camel": "animal",
    "canid": "animal",
    "caprid": "animal",
    "deer": "animal",
    "elk_moose": "animal",
    "fish": "animal",
    "horse": "animal",
    "lizard": "animal",
    "quadruped_other": "animal",
    "reindeer": "animal",
    "snake": "animal",
    "turtle": "animal",
    "whale_cetacean": "animal",
    "zoomorph": "animal",
    "animal_track": "symbol",
    "axe_weapon": "symbol",
    "chariot_plough": "symbol",
    "circle": "symbol",
    "cross": "symbol",
    "cup_mark": "symbol",
    "dagger": "symbol",
    "footprint": "symbol",
    "geometric": "symbol",
    "geometric_spiral": "symbol",
    "handprint": "symbol",
    "mask": "symbol",
    "ring": "symbol",
    "shield": "symbol",
    "spear": "symbol",
    "sun_wheel": "symbol",
    "swastika": "symbol",
    "tree": "symbol",
    "weapon": "symbol",
    "weapon_figure": "symbol",
    "scene_composite": "scene_or_unclassified",
    "fragment_unreadable": "scene_or_unclassified",
    "unclassified_motif": "scene_or_unclassified",
}

MOTIF_PATTERNS = [
    (re.compile(r"\b(?:longship|ship|boat|vessel|prow)\b", re.I), "bronze_age_ship"),
    (re.compile(r"\b(?:chariot|wagon|cart|plough)\b", re.I), "chariot_plough"),
    (re.compile(r"\b(?:rider|horseman|equestrian)\b", re.I), "rider"),
    (re.compile(r"\b(?:archer|warrior|hunter)\b", re.I), "hunter_warrior"),
    (re.compile(r"\b(?:anthropomorph|human|stick[- ]?figure|stickman|man|woman|figure holding|kneeling figure|horned figure)\b", re.I), "anthropomorph"),
    (re.compile(r"\b(?:elk|moose)\b", re.I), "elk_moose"),
    (re.compile(r"\b(?:reindeer|caribou)\b", re.I), "reindeer"),
    (re.compile(r"\b(?:deer|cervid|stag|antlered)\b", re.I), "deer"),
    (re.compile(r"\b(?:horse|equid)\b", re.I), "horse"),
    (re.compile(r"\b(?:bison|buffalo)\b", re.I), "bison"),
    (re.compile(r"\b(?:bucranium|bull|bovid|cattle|ox)\b", re.I), "bovid"),
    (re.compile(r"\b(?:caprid|ibex|goat|sheep)\b", re.I), "caprid"),
    (re.compile(r"\b(?:canid|wolf|dog|fox)\b", re.I), "canid"),
    (re.compile(r"\b(?:bear)\b", re.I), "bear"),
    (re.compile(r"\b(?:whale|cetacean)\b", re.I), "whale_cetacean"),
    (re.compile(r"\b(?:snake|serpent)\b", re.I), "snake"),
    (re.compile(r"\b(?:lizard|goanna|salamander|alligator|crocodile)\b", re.I), "lizard"),
    (re.compile(r"\b(?:turtle|tortoise)\b", re.I), "turtle"),
    (re.compile(r"\b(?:bird|crane|duck|goose|thunderbird|owl|eagle)\b", re.I), "bird"),
    (re.compile(r"\b(?:fish|salmon)\b", re.I), "fish"),
    (re.compile(r"\b(?:quadruped|eland|antelope|zoomorph|animal)\b", re.I), "quadruped_other"),
    (re.compile(r"\b(?:spiral|double[- ]spiral|scroll)\b", re.I), "geometric_spiral"),
    (re.compile(r"\b(?:sun[- ]?wheel|wheel[- ]cross|spoked wheel|solar)\b", re.I), "sun_wheel"),
    (re.compile(r"\b(?:cup[- ]?mark|united cups|radial cups|cup and ring|cups)\b", re.I), "cup_mark"),
    (re.compile(r"\b(?:concentric|guttered[- ]ring|horseshoe ring|rings?)\b", re.I), "ring"),
    (re.compile(r"\b(?:footprint|foot|sandal)\b", re.I), "footprint"),
    (re.compile(r"\b(?:hand[- ]?stencil|handprint|hand)\b", re.I), "handprint"),
    (re.compile(r"\b(?:swastika)\b", re.I), "swastika"),
    (re.compile(r"\b(?:cross)\b", re.I), "cross"),
    (re.compile(r"\b(?:dagger)\b", re.I), "dagger"),
    (re.compile(r"\b(?:axe|halberd)\b", re.I), "axe_weapon"),
    (re.compile(r"\b(?:shield)\b", re.I), "shield"),
    (re.compile(r"\b(?:spear)\b", re.I), "spear"),
    (re.compile(r"\b(?:mask)\b", re.I), "mask"),
    (re.compile(r"\b(?:tree)\b", re.I), "tree"),
    (re.compile(r"\b(?:circle|disc)\b", re.I), "circle"),
]


def infer_motif_class(text):
    if not text:
        return None
    for pattern, cls_name in MOTIF_PATTERNS:
        if pattern.search(text):
            return cls_name
    return None


def read_svg_viewbox(svg_path):
    root = ET.fromstring(svg_path.read_bytes())
    return root.attrib.get("viewBox", "")


def clean_date(value):
    if value is None:
        return None
    val = int(value)
    return None if val <= -9000 else val


def clean_coord(value):
    if value is None:
        return None
    val = float(value)
    if not (-90.0 <= val <= 90.0):
        return None
    return round(val, 4)


def clean_coords(coords):
    if not isinstance(coords, dict):
        return None, None
    lat, lon = coords.get("lat"), coords.get("lon")
    if lat is None or lon is None:
        return None, None
    lat, lon = float(lat), float(lon)
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None, None
    return round(lat, 4), round(lon, 4)


def load_source_manifests():
    by_sid, by_sha12 = {}, {}
    if not SOURCES_MANIFEST_DIR.is_dir():
        return by_sid, by_sha12
    for manifest in sorted(SOURCES_MANIFEST_DIR.glob("*/manifest.jsonl")):
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("source_id"):
                by_sid[row["source_id"]] = row
            if row.get("sha256"):
                by_sha12[row["sha256"][:12]] = row
    return by_sid, by_sha12


def load_stow_localities():
    if not STOW_BATCH_JSON.is_file():
        return {}
    data = json.loads(STOW_BATCH_JSON.read_text(encoding="utf-8"))
    return {int(p["plate"]): p["locality"] for p in data.get("plates", []) if p.get("plate") and p.get("locality")}


def derive_historical_metadata(filename, rec, stow_plates):
    rid = rec["id"]
    label = rec.get("label") or ""
    loc = rec.get("source_locator") or rec.get("locator") or ""
    motif_id = rec.get("motif_id") or ""
    combined = f"{label} {loc} {motif_id}"

    site = rec.get("site") or None
    region = rec.get("region") or None
    country = rec.get("country") or None
    period = rec.get("period") or None
    technique = rec.get("technique") or None

    if filename.startswith("eurasia-svg-wave"):
        country, region, site = "AM", "Geghama Mountains", "Geghama Mountains"
        period, technique = "bronze_age_to_iron_age", "engraving"
    elif filename == "brunius-1868-wave1.json":
        country, region, site = "SE", "Bohuslän", "Bohuslän (Brunius 1868)"
        period, technique = "bronze_age_agrarian", "engraving"
    elif filename.startswith("holmberg-1848-wave"):
        country, region = "SE", "Bohuslän"
        period, technique = "bronze_age_agrarian", "engraving"
        if "Tanums Härad" in loc:
            site = "Tanum, Bohuslän"
        elif "Qville Härad" in loc:
            site = "Kville, Bohuslän"
        elif "Tossene Socken" in loc:
            site = "Tossene, Sotenäs, Bohuslän"
        elif "Brastads Socken" in loc:
            site = "Brastad, Stångenäs, Bohuslän"
        else:
            site = "Bohuslän"
    elif filename == "achnabreck-triple-spiral.json" or rid.startswith("achnabreck-"):
        country, region, site = "GB", "Argyll, Scotland", "Achnabreck"
        period, technique = "neolithic_to_bronze_age", "engraving"
    elif rid.startswith("ballymenach-"):
        country, region, site = "GB", "Argyll, Scotland", "Ballymeanoch"
        period, technique = "neolithic_to_bronze_age", "engraving"
    elif rid.startswith("depuch-"):
        country, region, site = "AU", "Pilbara, Western Australia", "Depuch Island"
        period, technique = "pre_contact_australia", "engraving"
    elif filename == "simpson-1865-calderstones.json":
        country, region, site = "GB", "Merseyside, England", "Calderstones, Liverpool"
        period, technique = "neolithic_to_bronze_age", "engraving"
    elif filename == "simpson-1867-routing-linn.json":
        country, region, site = "GB", "Northumberland, England", "Roughting Linn"
        period, technique = "neolithic_to_bronze_age", "engraving"
    elif filename == "simpson-1867-table-des-marchands.json":
        country, region, site = "FR", "Morbihan, Brittany", "Table des Marchands, Locmariaquer"
        period, technique = "neolithic", "engraving"
    elif filename == "simpson-1867-wave2.json":
        period, technique = "neolithic_to_bronze_age", "engraving"
        if "Locmariaquer" in label:
            country, region, site = "FR", "Morbihan, Brittany", "Le Butte de César, Locmariaquer"
        elif "Auchnabreach" in label:
            country, region, site = "GB", "Argyll, Scotland", "Achnabreck"
        elif "Northumberland" in label:
            country, region, site = "GB", "Northumberland, England", "Northumberland"
        elif "Doddington" in label:
            country, region, site = "GB", "Northumberland, England", "Doddington Law"
        elif "Doo Cave" in label:
            country, region, site = "GB", "Fife, Scotland", "Doo Cave, Fife"
        elif "Jonathans Cave" in label:
            country, region, site = "GB", "Fife, Scotland", "Jonathan's Cave, Fife"
        elif "Tyness" in label:
            country, region, site = "GB", "Scotland", "Tyness"
        else:
            country, region, site = "GB", "Scotland", "Scotland (Simpson 1867)"
    elif filename in ("tate-1865-wave2.json", "tate-vector-manifest.json"):
        country, region = "GB", "Northumberland, England"
        period, technique = "neolithic_to_bronze_age", "engraving"
        if "cuddys" in rid.lower() or "Cuddy" in label:
            site = "Cuddy's Cove, Northumberland"
        elif "weetwood" in rid.lower():
            site = "Weetwood Moor, Northumberland"
        else:
            site = "Northumberland"
    elif filename == "stow-1905-reviewed-vectors.json":
        country, period = "ZA", "later_stone_age"
        if "thorn-river" in rid:
            region, site, technique = "Eastern Cape", "Thorn River, Cathcart", "painting"
        elif "vaal" in label.lower() or "facsimile" in rid:
            region, site, technique = "Northern Cape", "Vaal–Gumaap", "engraving"
        else:
            region, site, technique = "South Africa", "South Africa (Stow 1905)", "painting"
    elif filename.startswith("stow-1930-"):
        country, period, technique = "ZA", "later_stone_age", "painting"
        m_pl = re.search(r"\bPlate\s+(\d+)\b", loc, re.I)
        pl_no = int(m_pl.group(1)) if m_pl else None
        if filename == "stow-1930-wave2.json":
            m_site = re.search(r"plate \d+,\s*(.+?),\s*monochrome", label, re.I)
            site = m_site.group(1).strip() if m_site else "South Africa (Stow & Bleek 1930)"
            region = "Eastern Cape / Free State"
        elif pl_no and pl_no in stow_plates and pl_no != 5:
            site = stow_plates[pl_no]
            region = "Eastern Cape / Free State"
        else:
            region = "South Africa"
            site = f"Plate {pl_no} (Stow & Bleek 1930)" if pl_no else "South Africa (Stow & Bleek 1930)"
    elif filename.startswith("global-koch-grunberg-1907-wave"):
        period, technique = "pre_columbian_amazonia", "engraving"
        m_place = re.search(r"\(([^()]+)\)\s*$", loc)
        site = m_place.group(1).strip() if m_place else "Upper Rio Negro"
        if "Rio Içána" in site or "Rio Aiarý" in site:
            country, region = "BR", "Upper Rio Negro / Rio Içána, Amazonas"
        else:
            country, region = "BR", "Rio Caiarý-Uaupés, Amazonas"
    elif filename == "americas-svg-wave1.json":
        code = rid.split("-")[2].upper()
        country = code
        if code == "AU":
            region = "New South Wales"
            site = "Ku-ring-gai / Sydney Basin" if "etheridge" in rid else "New South Wales (Mathews 1897)"
            period = "pre_contact_australia"
            technique = "painting" if "pl10" in rid else "engraving"
        elif code == "US":
            if "us-ak" in rid:
                region, site, period, technique = "Southeastern Alaska", "Southeastern Alaska (Tlingit)", "pre_contact_north_america", "engraving"
            else:
                region, site, period, technique = "Washington", "Twana, Puget Sound", "pre_contact_north_america", "engraving"
        elif code in ("GD", "VC", "PR"):
            region = "Lesser Antilles" if code in ("GD", "VC") else "Puerto Rico"
            site = "Mount Rich, Grenada" if "mtrich" in rid else ("Grenada" if code == "GD" else ("St. Vincent" if code == "VC" else "Puerto Rico"))
            period, technique = "taino_ceramic_caribbean", "engraving"
        elif code == "VE":
            region, site, period, technique = "Orinoco Basin", "Caicara del Orinoco", "pre_columbian_south_america", "engraving"
    elif filename == "global-americas-plates-wave6.json":
        code = rid.split("-")[1].upper()
        country = code
        if code == "AR":
            region, site, period, technique = "Northwest Argentina", "Northwest Argentina (Quiroga 1901)", "pre_columbian_andean", "engraving"
        elif code == "BR":
            region = "Rio Grande do Sul" if "virador" in rid else "Amazonas / Pará"
            site = "Virador, Rio Grande do Sul" if "virador" in rid else ("Rio Cuminá" if "cumina" in rid else "Brazil (Koch-Grünberg 1907)")
            period, technique = "pre_columbian_south_america", "engraving"
        elif code == "GP":
            region, site, period, technique = "Guadeloupe", "Guadeloupe", "taino_ceramic_caribbean", "engraving"
        elif code == "GY":
            region, site, period, technique = "Guiana Shield", "Guayana", "pre_columbian_south_america", "engraving"
        elif code == "VC":
            region, site, period, technique = "St. Vincent", "St. Vincent", "taino_ceramic_caribbean", "engraving"
        elif code == "US":
            if "us-az" in rid:
                region, site, period, technique = "Arizona", "Northeastern Arizona", "ancestral_puebloan_hohokam", "painting"
            else:
                region, site, period, technique = "North America", "North America (Mallery 1886)", "pre_contact_north_america", "engraving"
    elif filename == "global-europe-alpine-raa-wave5.json":
        code = rid.split("-")[1].upper()
        country = code
        if code == "AM":
            region, site, period, technique = "Armenian Highlands", "Armenian Highlands", "bronze_age_to_iron_age", "engraving"
        elif code == "FR":
            region, site, period, technique = "Alpes-Maritimes", "Vallée des Merveilles, Mont Bego", "bronze_age", "engraving"
        elif code == "IT":
            if "valcamonica" in rid:
                region, site, period, technique = "Lombardy", "Campanine, Valcamonica", "iron_age", "engraving"
            elif "peradicros" in rid:
                region, site, period, technique = "Piedmont", "Pera di Cros, Traversella", "neolithic_to_bronze_age", "engraving"
            else:
                region, site, period, technique = "Liguria", "Liguria", "bronze_age", "engraving"
        elif code == "SE":
            region, period, technique = "Sweden", "bronze_age_agrarian", "engraving"
            site = "Björksta 237, Frögärde" if "bjorksta" in rid else ("Lofta 520" if "lofta" in rid else "Sweden (RAÄ)")
    elif filename == "global-europe-raa-wave3.json":
        if rid.startswith("global-es-"):
            country, region, site, period, technique = "ES", "Guadalajara", "Cueva de los Casares", "upper_palaeolithic", "engraving"
        elif rid.startswith("global-se-"):
            country, region, site, period, technique = "SE", "Sweden", "Sweden (RAÄ)", "bronze_age_agrarian", "engraving"
        else:
            country, region, site, period, technique = None, "Scandinavia", "Scandinavia (Wellcome M0015074)", "stone_age_hunter", "engraving"
    elif filename == "global-north-america-rock-art-wave4.json":
        code = rid.split("-")[1].upper()
        country = code
        if code == "CA":
            region, site, period, technique = "Nova Scotia", "Kejimkujik Lake", "pre_contact_north_america", "engraving"
        elif "us-ca-santabarbara" in rid:
            region, site, period, technique = "California", "Santa Barbara County", "california_chumash", "painting"
        elif "us-ca-azuza" in rid:
            region, site, period, technique = "California", "Azusa Canyon", "california_chumash", "painting"
        elif "us-az-moki" in rid:
            region, site, period, technique = "Arizona", "Arizona (Moki)", "ancestral_puebloan_hohokam", "engraving"
        elif "samuels-cave" in rid:
            region, site, period, technique = "Wisconsin", "Samuels Cave, La Crosse County", "pre_contact_north_america", "painting"
        elif "tainter-cave" in rid:
            region, site, period, technique = "Wisconsin", "Tainter Cave, Crawford County", "pre_contact_north_america", "charcoal_drawing"
        elif "us-ut-" in rid:
            region, site, period, technique = "Utah", "Sand Island, Utah", "ancestral_puebloan_hohokam", "engraving"
        elif "uncompahgre" in rid:
            region = "Colorado"
            m_site = re.search(r"\b(5ME\d+)\b", rid, re.I)
            site = f"Uncompahgre Plateau ({m_site.group(1).upper()})" if m_site else "Uncompahgre Plateau, Colorado"
            period, technique = "pre_contact_north_america", "engraving"
    elif filename in ("mallery-1893-arizona-fig5.json", "mallery-arizona-6-8.json"):
        country, region, site, period, technique = "US", "Arizona", "Arizona (Mallery 1893)", "ancestral_puebloan_hohokam", "engraving"
    elif filename in ("mallery-1893-wave2.json", "mallery-1893-wave3.json"):
        m_place = re.search(r"\(([^()]+)\)\s*$", loc)
        place = m_place.group(1).strip() if m_place else ""
        if "California" in place:
            country, region, site = "US", "California", place.split(",")[0].strip()
            period, technique = "pre_contact_north_america", "engraving"
        elif "New Mexico" in place:
            country, region, site = "US", "New Mexico", "Rio San Juan, New Mexico"
            period, technique = "ancestral_puebloan_hohokam", "engraving"
        elif "Nevada" in place:
            country, region, site = "US", "Nevada", "Dead Mountain, Nevada"
            period, technique = "great_basin_archaic", "engraving"
        elif "Illinois" in place:
            country, region, site = "US", "Illinois", "Alton, Illinois"
            period, technique = "pre_contact_north_america", "painting"
        elif "New York" in place:
            country, region, site = "US", "New York", "Esopus, New York"
            period, technique = "pre_contact_north_america", "engraving"
        elif "Maine" in place:
            country, region, site = "US", "Maine", "Maine"
            period, technique = "pre_contact_north_america", "engraving"
        elif "Brazil" in place:
            country, region, site = "BR", "Brazil", place.split(",")[0].strip()
            period, technique = "pre_columbian_south_america", "engraving"
        elif "Peru" in place:
            country, region, site = "PE", "Huancavelica", "Huaytará"
            period, technique = "pre_columbian_andean", "engraving"
        elif "Chile" in place:
            country, region, site = "CL", "Central Chile", "Cajón de los Cipreses"
            period, technique = "pre_columbian_andean", "engraving"
        elif "Venezuela" in place:
            country, region, site = "VE", "Orinoco", "Chicagua Rapids"
            period, technique = "pre_columbian_south_america", "engraving"
        elif "Depuch Island" in place:
            country, region, site = "AU", "Pilbara, Western Australia", "Depuch Island"
            period, technique = "pre_contact_australia", "engraving"
        elif "Bantry Bay" in place:
            country, region, site = "AU", "New South Wales", "Bantry Bay, Sydney"
            period, technique = "pre_contact_australia", "engraving"
        elif "France" in place:
            country, region, site = "FR", "Île-de-France", "Épone"
            period, technique = "neolithic", "engraving"
        elif "South Africa" in place or "Léribé" in place:
            country, region, site = "LS", "Leribe District", "Leribe"
            period, technique = "later_stone_age", "painting"

    motif_class = rec.get("motif_class") or infer_motif_class(combined)
    return {
        "site": site,
        "region": region,
        "country": country,
        "motif_class": motif_class,
        "period": period,
        "technique": technique,
    }


def backfill_manifests():
    by_sid, _ = load_source_manifests()
    stow_plates = load_stow_localities()
    updated_files = 0
    total_records = 0
    for path in sorted(TRACING_SOURCES_DIR.glob("*.json")):
        records = json.loads(path.read_text(encoding="utf-8"))
        for rec in records:
            total_records += 1
            svg_path = (path.parent / rec["svg"]).resolve()
            view_box = read_svg_viewbox(svg_path)
            if path.name.startswith(("shfa-wave", "nordic-unimus-wave")):
                m = by_sid.get(rec.get("source_id", ""), {})
                rec["site"] = rec.get("site") or m.get("site") or None
                rec["region"] = m.get("region") or rec.get("region") or None
                rec["country"] = rec.get("country") or m.get("country") or None
                rec["motif_class"] = rec.get("motif_class") or infer_motif_class(rec.get("label") or "")
                rec["period"] = m.get("period") or rec.get("period") or None
                rec["technique"] = rec.get("technique") or "engraving"
                rec["view_box"] = view_box
            else:
                meta = derive_historical_metadata(path.name, rec, stow_plates)
                rec["site"] = meta["site"]
                rec["region"] = meta["region"]
                rec["country"] = meta["country"]
                rec["motif_class"] = meta["motif_class"]
                rec["period"] = meta["period"]
                rec["technique"] = meta["technique"]
                rec["view_box"] = view_box
        path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        updated_files += 1
    return {"updated_files": updated_files, "total_records": total_records}


class DictTable:
    def __init__(self):
        self.values = [""]
        self.index = {"": 0}

    def intern(self, value):
        key = "" if value is None else str(value).strip()
        if key not in self.index:
            self.index[key] = len(self.values)
            self.values.append(key)
        return self.index[key]


def build_metadata():
    index = json.loads((VECTOR_DATA_DIR / "index.json").read_text(encoding="utf-8"))
    fig = json.loads((ATLAS_DIR / "figures.json").read_text(encoding="utf-8"))
    review_figures = json.loads((ATLAS_DIR / "review-figures.json").read_text(encoding="utf-8"))
    by_sid, by_sha12 = load_source_manifests()

    # Load figures.json lookup
    fig_periods = fig["periods"]
    fig_countries = fig["countries"]
    fig_regions = fig["regions"]
    fig_families = fig["families"]
    fig_classes = fig["motif_classes"]
    fig_media = fig["media_types"]
    atlas_by_id = {row[17]: row for row in fig["rows"]}

    # Load tracing-sources/*.json (and any promoted manifests inside vector-data or tracing-sources)
    ts_by_id = {}
    for path in sorted(TRACING_SOURCES_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            for rec in data:
                ts_by_id[rec["id"]] = rec

    # Load RARAA outlines manifest
    outlines_by_id = {}
    if RARAA_OUTLINES_MANIFEST.is_file():
        raraa = json.loads(RARAA_OUTLINES_MANIFEST.read_text(encoding="utf-8"))
        for item in raraa.get("motifs", []):
            outlines_by_id[item["record_id"]] = item["id"]

    countries = DictTable()
    regions = DictTable()
    sites = DictTable()
    families = DictTable()
    classes = DictTable()
    periods = DictTable()
    techniques = DictTable()

    items = {}
    coverage = Counter()
    policy_hits = []

    def check_policy(rec_id, field, value):
        if value and POLICY_RE.search(value):
            policy_hits.append((rec_id, field, value))

    for rec_id, label, group, _chunk_idx in index["records"]:
        check_policy(rec_id, "index_label", label)
        country = region = site = family = motif_class = period = technique = ""
        date_from = date_to = lat = lon = None
        locator = ""

        if group == "figures":
            row = atlas_by_id.get(rec_id)
            if row is not None:
                coverage["figures_matched"] += 1
                lat = clean_coord(row[0])
                lon = round(float(row[1]), 4) if row[1] is not None and -180.0 <= float(row[1]) <= 180.0 else None
                period = fig_periods[row[2]] if row[2] is not None else ""
                country = fig_countries[row[3]] if row[3] is not None else ""
                site = row[4] or ""
                region = clean_region(fig_regions[row[5]] if row[5] is not None else "", country)
                if rec_id in review_figures:
                    family = fig_families[0]
                    motif_class = "unclassified_motif"
                else:
                    family = fig_families[row[6]] if row[6] is not None else ""
                    motif_class = fig_classes[row[7]] if row[7] is not None else ""
                media_type = fig_media[row[15]] if row[15] is not None else ""
                technique = "engraving" if media_type in ("bw_tracing", "rubbing_frottage", "rti_3d", "svg_vector") else ""
                date_from = clean_date(row[13])
                date_to = clean_date(row[14])
            else:
                coverage["figures_unmatched"] += 1
        elif group == "outlines":
            coverage["outlines_matched"] += 1
            raraa_id = outlines_by_id.get(rec_id, "")
            country = "PT"
            region = "Vale do Côa, Alto Douro"
            site = "Vermelhosa, Rocha 1" if raraa_id.startswith("VRM001") else "Vale de José Esteves, Rocha 7"
            period = "iron_age_to_historical"
            technique = "engraving"
            locator = raraa_id
        elif rec_id in ts_by_id:
            coverage[f"{group}_via_tracing_sources"] += 1
            rec = ts_by_id[rec_id]
            country = rec.get("country") or ""
            region = rec.get("region") or ""
            site = rec.get("site") or ""
            motif_class = rec.get("motif_class") or ""
            family = rec.get("family") or (CLASS_TO_FAMILY.get(motif_class, "") if motif_class else "")
            period = rec.get("period") or ""
            technique = rec.get("technique") or ""
            locator = rec.get("source_locator") or rec.get("locator") or rec.get("panel") or ""
            if rec.get("source_id") and rec["source_id"] in by_sid:
                m = by_sid[rec["source_id"]]
                lat, lon = clean_coords(m.get("coordinates"))
                date_from = clean_date(m.get("date_from_year"))
                date_to = clean_date(m.get("date_to_year"))
                region = clean_region(region or m.get("region") or "", country)
                period = period or m.get("period") or ""
                site = site or m.get("site") or ""
                country = country or m.get("country") or ""
        elif group == "illustrations" and rec_id.startswith("hr_"):
            sha12 = rec_id.split("_")[1]
            m = by_sha12.get(sha12)
            if m:
                coverage["illustrations_via_manifest"] += 1
                country = m.get("country") or ""
                region = clean_region(m.get("region") or "", country)
                site = m.get("site") or ""
                period = m.get("period") or ""
                lat, lon = clean_coords(m.get("coordinates"))
                date_from = clean_date(m.get("date_from_year"))
                date_to = clean_date(m.get("date_to_year"))
                title = m.get("title") or ""
                technique = "painting" if m.get("media_type") == "painted_photo" or "paint" in title.lower() else "engraving"
                motif_class = infer_motif_class(title) or ""
                family = CLASS_TO_FAMILY.get(motif_class, "") if motif_class else ""
                locator = title
            else:
                coverage["illustrations_unmatched"] += 1
        else:
            coverage["unmatched"] += 1

        if locator and POLICY_RE.search(locator):
            check_policy(rec_id, "locator", locator)

        items[rec_id] = [
            countries.intern(country),
            regions.intern(region),
            sites.intern(site),
            families.intern(family),
            classes.intern(motif_class),
            periods.intern(period),
            techniques.intern(technique),
            date_from,
            date_to,
            lat,
            lon,
            locator,
        ]

    if len(items) != index["total"]:
        raise ValueError(f"Item count mismatch: {len(items)} != {index['total']}")

    for dict_name, values in (
        ("countries", countries.values),
        ("regions", regions.values),
        ("sites", sites.values),
        ("families", families.values),
        ("classes", classes.values),
        ("periods", periods.values),
        ("techniques", techniques.values),
    ):
        for val in values:
            check_policy(dict_name, dict_name, val)

    if policy_hits:
        raise ValueError(f"Policy regex hits detected: {policy_hits[:10]}")

    payload = {
        "version": 1,
        "total": index["total"],
        "countries": countries.values,
        "regions": regions.values,
        "sites": sites.values,
        "families": families.values,
        "classes": classes.values,
        "periods": periods.values,
        "techniques": techniques.values,
        "items": items,
    }
    raw_bytes = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    gz_bytes = gzip.compress(raw_bytes, compresslevel=9, mtime=0)
    if len(gz_bytes) >= MAX_GZIP_BYTES:
        raise ValueError(f"metadata.json.gz too large: {len(gz_bytes)} >= {MAX_GZIP_BYTES}")

    out_path = VECTOR_DATA_DIR / "metadata.json.gz"
    tmp_path = out_path.with_suffix(".json.gz.tmp")
    tmp_path.write_bytes(gz_bytes)
    tmp_path.replace(out_path)

    audit = {
        "version": 1,
        "total": index["total"],
        "items_count": len(items),
        "raw_bytes": len(raw_bytes),
        "gzip_bytes": len(gz_bytes),
        "policy_hits": 0,
        "dictionary_counts": {
            "countries": len(countries.values) - 1,
            "regions": len(regions.values) - 1,
            "sites": len(sites.values) - 1,
            "families": len(families.values) - 1,
            "classes": len(classes.values) - 1,
            "periods": len(periods.values) - 1,
            "techniques": len(techniques.values) - 1,
        },
        "field_nonempty_counts": {
            "country": sum(1 for v in items.values() if v[0] > 0),
            "region": sum(1 for v in items.values() if v[1] > 0),
            "site": sum(1 for v in items.values() if v[2] > 0),
            "family": sum(1 for v in items.values() if v[3] > 0),
            "motif_class": sum(1 for v in items.values() if v[4] > 0),
            "period": sum(1 for v in items.values() if v[5] > 0),
            "technique": sum(1 for v in items.values() if v[6] > 0),
            "date_from": sum(1 for v in items.values() if v[7] is not None),
            "date_to": sum(1 for v in items.values() if v[8] is not None),
            "coordinates": sum(1 for v in items.values() if v[9] is not None and v[10] is not None),
            "locator": sum(1 for v in items.values() if bool(v[11])),
        },
        "coverage": dict(sorted(coverage.items())),
    }
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIT_PATH.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backfill-manifests", action="store_true", help="Backfill metadata fields across database/research/tracing-sources/*.json")
    args = parser.parse_args()
    result = {}
    if args.backfill_manifests:
        result["backfill"] = backfill_manifests()
    result["metadata"] = build_metadata()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
