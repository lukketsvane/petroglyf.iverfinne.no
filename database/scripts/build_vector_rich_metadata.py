"""Backfill rich archaeological metadata across tracing-sources manifests and build metadata.json.gz."""

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

if __package__:
    from .open_files import rounded
else:
    from open_files import rounded

REPO_ROOT = Path(__file__).resolve().parents[2]
TRACING_SOURCES_DIR = REPO_ROOT / "database" / "research" / "tracing-sources"
VECTOR_DATA_DIR = REPO_ROOT / "website" / "public" / "vector-data"
ATLAS_DIR = REPO_ROOT / "website" / "atlas"
SOURCES_MANIFEST_DIR = REPO_ROOT / "database" / "helleristninger" / "sources"
ENRICH_DIR = REPO_ROOT / "database" / ".local" / "swarm-dataset-v2" / "metadata-enricher"
RARAA_OUTLINES_MANIFEST = REPO_ROOT / "database" / ".local" / "raraa-vector-recovery-20261205" / "published-baseline-manifest.json"
STOW_BATCH_JSON = REPO_ROOT / "database" / ".local" / "stow-1930" / "stow-1930-batch.json"
AUDIT_PATH = REPO_ROOT / "database" / "research" / "results" / "vector-metadata-audit.json"
WITHDRAWN_NAMES_PATH = REPO_ROOT / "database" / "research" / "results" / "names-withdrawn-20270101.json"
PLACES_SETTLED_PATH = REPO_ROOT / "database" / "research" / "results" / "places-settled-20270101.json"
DATES_SETTLED_PATH = REPO_ROOT / "database" / "research" / "results" / "dates-settled-20270101.json"

POLICY_RE = re.compile(
    r"creative\s*commons|\bcc\s*by\b|\bcc0\b|public\s+domain|contributor:|licen[cs]|attribution|credit|europeana",
    re.I,
)
MAX_GZIP_BYTES = 1_500_000

CANONICAL_FAMILIES = (
    "animal",
    "human",
    "vessel",
    "symbol",
    "scene_or_unclassified",
)
CANONICAL_FAMILY_SET = frozenset(CANONICAL_FAMILIES)

FAMILY_ALIASES = {
    "animal": "animal",
    "animals": "animal",
    "fauna": "animal",
    "zoomorph": "animal",
    "zoomorphic": "animal",
    "quadruped": "animal",
    "human": "human",
    "humans": "human",
    "anthropomorph": "human",
    "anthropomorphic": "human",
    "person": "human",
    "people": "human",
    "vessel": "vessel",
    "vessels": "vessel",
    "boat": "vessel",
    "boats": "vessel",
    "ship": "vessel",
    "ships": "vessel",
    "watercraft": "vessel",
    "symbol": "symbol",
    "symbols": "symbol",
    "geometric": "symbol",
    "sign": "symbol",
    "signs": "symbol",
    "artifact": "symbol",
    "artifacts": "symbol",
    "artefact": "symbol",
    "artefacts": "symbol",
    "object": "symbol",
    "objects": "symbol",
    "weapon": "symbol",
    "weapons": "symbol",
    "tool": "symbol",
    "tools": "symbol",
    "structure": "symbol",
    "architecture": "symbol",
    "scene_or_unclassified": "scene_or_unclassified",
    "scene": "scene_or_unclassified",
    "scenes": "scene_or_unclassified",
    "composite": "scene_or_unclassified",
    "unclassified": "scene_or_unclassified",
    "unknown": "scene_or_unclassified",
    "other": "scene_or_unclassified",
    "fragment": "scene_or_unclassified",
    "misc": "scene_or_unclassified",
    "miscellaneous": "scene_or_unclassified",
}

CANONICAL_TECHNIQUES = (
    "pecking",
    "engraving",
    "painting",
    "engraved_and_painted",
    "incised",
    "pecked_and_incised",
    "abraded",
    "bas_relief",
    "stencil",
    "charcoal_drawing",
    "geoglyph",
    "cupule",
)
CANONICAL_TECHNIQUE_SET = frozenset(CANONICAL_TECHNIQUES)

VALID_ISO2_COUNTRIES = frozenset(
    {
        "AD", "AE", "AF", "AG", "AI", "AL", "AM", "AO", "AQ", "AR", "AS", "AT",
        "AU", "AW", "AX", "AZ", "BA", "BB", "BD", "BE", "BF", "BG", "BH", "BI",
        "BJ", "BL", "BM", "BN", "BO", "BQ", "BR", "BS", "BT", "BV", "BW", "BY",
        "BZ", "CA", "CC", "CD", "CF", "CG", "CH", "CI", "CK", "CL", "CM", "CN",
        "CO", "CR", "CU", "CV", "CW", "CX", "CY", "CZ", "DE", "DJ", "DK", "DM",
        "DO", "DZ", "EC", "EE", "EG", "EH", "ER", "ES", "ET", "FI", "FJ", "FK",
        "FM", "FO", "FR", "GA", "GB", "GD", "GE", "GF", "GG", "GH", "GI", "GL",
        "GM", "GN", "GP", "GQ", "GR", "GS", "GT", "GU", "GW", "GY", "HK", "HM",
        "HN", "HR", "HT", "HU", "ID", "IE", "IL", "IM", "IN", "IO", "IQ", "IR",
        "IS", "IT", "JE", "JM", "JO", "JP", "KE", "KG", "KH", "KI", "KM", "KN",
        "KP", "KR", "KW", "KY", "KZ", "LA", "LB", "LC", "LI", "LK", "LR", "LS",
        "LT", "LU", "LV", "LY", "MA", "MC", "MD", "ME", "MF", "MG", "MH", "MK",
        "ML", "MM", "MN", "MO", "MP", "MQ", "MR", "MS", "MT", "MU", "MV", "MW",
        "MX", "MY", "MZ", "NA", "NC", "NE", "NF", "NG", "NI", "NL", "NO", "NP",
        "NR", "NU", "NZ", "OM", "PA", "PE", "PF", "PG", "PH", "PK", "PL", "PM",
        "PN", "PR", "PS", "PT", "PW", "PY", "QA", "RE", "RO", "RS", "RU", "RW",
        "SA", "SB", "SC", "SD", "SE", "SG", "SH", "SI", "SJ", "SK", "SL", "SM",
        "SN", "SO", "SR", "SS", "ST", "SV", "SX", "SY", "SZ", "TC", "TD", "TF",
        "TG", "TH", "TJ", "TK", "TL", "TM", "TN", "TO", "TR", "TT", "TV", "TW",
        "TZ", "UA", "UG", "UM", "US", "UY", "UZ", "VA", "VC", "VE", "VG", "VI",
        "VN", "VU", "WF", "WS", "XK", "YE", "YT", "ZA", "ZM", "ZW",
    }
)

COUNTRY_ALIASES = {
    # Common names & historical/regional names
    "algeria": "DZ",
    "angola": "AO",
    "aotearoa": "NZ",
    "argentina": "AR",
    "armenia": "AM",
    "australia": "AU",
    "austria": "AT",
    "azerbaijan": "AZ",
    "bahamas": "BS",
    "bolivia": "BO",
    "botswana": "BW",
    "brazil": "BR",
    "brasil": "BR",
    "britain": "GB",
    "bulgaria": "BG",
    "canada": "CA",
    "chad": "TD",
    "chile": "CL",
    "china": "CN",
    "colombia": "CO",
    "costa rica": "CR",
    "cuba": "CU",
    "czech republic": "CZ",
    "czechia": "CZ",
    "denmark": "DK",
    "danmark": "DK",
    "dominican republic": "DO",
    "easter island": "CL",
    "ecuador": "EC",
    "egypt": "EG",
    "england": "GB",
    "ethiopia": "ET",
    "fiji": "FJ",
    "finland": "FI",
    "france": "FR",
    "french polynesia": "PF",
    "georgia": "GE",
    "germany": "DE",
    "great britain": "GB",
    "greece": "GR",
    "grenada": "GD",
    "guadeloupe": "GP",
    "guatemala": "GT",
    "guyana": "GY",
    "haiti": "HT",
    "hawaii": "US",
    "iceland": "IS",
    "india": "IN",
    "indonesia": "ID",
    "iran": "IR",
    "islamic republic of iran": "IR",
    "iraq": "IQ",
    "ireland": "IE",
    "republic of ireland": "IE",
    "isle of man": "IM",
    "israel": "IL",
    "italy": "IT",
    "jamaica": "JM",
    "japan": "JP",
    "jordan": "JO",
    "kazakhstan": "KZ",
    "kenya": "KE",
    "korea": "KR",
    "south korea": "KR",
    "republic of korea": "KR",
    "kyrgyzstan": "KG",
    "kyrgyz republic": "KG",
    "lesotho": "LS",
    "libya": "LY",
    "malaysia": "MY",
    "mali": "ML",
    "mauritania": "MR",
    "mexico": "MX",
    "mongolia": "MN",
    "morocco": "MA",
    "mozambique": "MZ",
    "namibia": "NA",
    "nepal": "NP",
    "netherlands": "NL",
    "new caledonia": "NC",
    "new zealand": "NZ",
    "nicaragua": "NI",
    "niger": "NE",
    "nigeria": "NG",
    "northern ireland": "GB",
    "norway": "NO",
    "norge": "NO",
    "oman": "OM",
    "pakistan": "PK",
    "panama": "PA",
    "papua new guinea": "PG",
    "paraguay": "PY",
    "peru": "PE",
    "perú": "PE",
    "philippines": "PH",
    "poland": "PL",
    "portugal": "PT",
    "puerto rico": "PR",
    "rapa nui": "CL",
    "russia": "RU",
    "russian federation": "RU",
    "saint vincent": "VC",
    "st. vincent": "VC",
    "st vincent": "VC",
    "saint vincent and the grenadines": "VC",
    "saudi arabia": "SA",
    "scotland": "GB",
    "siberia": "RU",
    "somalia": "SO",
    "somaliland": "SO",
    "south africa": "ZA",
    "spain": "ES",
    "sri lanka": "LK",
    "sudan": "SD",
    "suriname": "SR",
    "sweden": "SE",
    "sverige": "SE",
    "switzerland": "CH",
    "syria": "SY",
    "tajikistan": "TJ",
    "tanzania": "TZ",
    "thailand": "TH",
    "tunisia": "TN",
    "turkey": "TR",
    "türkiye": "TR",
    "turkmenistan": "TM",
    "uk": "GB",
    "u.k.": "GB",
    "ukraine": "UA",
    "united arab emirates": "AE",
    "united kingdom": "GB",
    "united states": "US",
    "united states of america": "US",
    "usa": "US",
    "u.s.a.": "US",
    "uruguay": "UY",
    "uzbekistan": "UZ",
    "vanuatu": "VU",
    "venezuela": "VE",
    "wales": "GB",
    "western sahara": "EH",
    "yemen": "YE",
    "zambia": "ZM",
    "zimbabwe": "ZW",
    # Common ISO-3 alpha-3 codes
    "arg": "AR",
    "arm": "AM",
    "aus": "AU",
    "aze": "AZ",
    "bra": "BR",
    "can": "CA",
    "chl": "CL",
    "chn": "CN",
    "col": "CO",
    "dnk": "DK",
    "dza": "DZ",
    "egy": "EG",
    "esp": "ES",
    "fin": "FI",
    "fra": "FR",
    "gbr": "GB",
    "geo": "GE",
    "ind": "IN",
    "irl": "IE",
    "irn": "IR",
    "ita": "IT",
    "jor": "JO",
    "kaz": "KZ",
    "kgz": "KG",
    "kor": "KR",
    "lby": "LY",
    "lso": "LS",
    "mar": "MA",
    "mex": "MX",
    "mng": "MN",
    "nam": "NA",
    "nor": "NO",
    "nzl": "NZ",
    "pak": "PK",
    "per": "PE",
    "prt": "PT",
    "rus": "RU",
    "sau": "SA",
    "sdn": "SD",
    "swe": "SE",
    "tjk": "TJ",
    "tur": "TR",
    "uzb": "UZ",
    "ven": "VE",
    "zaf": "ZA",
    "zwe": "ZW",
}

EMPTY_COUNTRY_TOKENS = frozenset({"", "none", "null", "n/a", "unknown", "unattributed", "unspecified", "-"})

MOTIF_CLASS_ALIASES = {
    "chariot": "chariot_plough",
    "dog_wolf": "canid",
    "elk_cervid": "elk_moose",
    "felid": "feline_predator",
    "geometric_symbol": "geometric",
    "hand": "handprint",
    "ibex_caprid": "caprid",
    "mask_face": "mask",
    "object_weapon": "weapon",
    "serpent": "snake",
    "spiral": "geometric_spiral",
    "stupa_buddhist": "stupa",
    "tamga_symbol": "tamga",
}

PERIOD_EXACT_ALIASES = {
    "bronze_age_agrarian": "Nordic Bronze Age",
    "nordic_bronze_age": "Nordic Bronze Age",
    "stone_age_hunter": "Nordic Stone Age (Hunter-Gatherer)",
    "bronze_age": "Bronze Age",
    "iron_age": "Iron Age",
    "neolithic": "Neolithic",
    "mesolithic": "Mesolithic",
    "chalcolithic": "Chalcolithic",
    "eneolithic": "Eneolithic",
    "paleolithic": "Paleolithic",
    "palaeolithic": "Paleolithic",
    "upper_palaeolithic": "Upper Paleolithic",
    "upper_paleolithic": "Upper Paleolithic",
    "later_stone_age": "Later Stone Age",
    "early_iron_age": "Early Iron Age",
    "late_bronze_age": "Late Bronze Age",
    "early_bronze_age": "Early Bronze Age",
    "middle_bronze_age": "Middle Bronze Age",
    "bronze_age_to_iron_age": "Bronze Age – Iron Age",
    "bronze age to iron age": "Bronze Age – Iron Age",
    "bronze age - iron age": "Bronze Age – Iron Age",
    "bronze age – iron age": "Bronze Age – Iron Age",
    "bronze age - early iron age": "Bronze Age – Early Iron Age",
    "bronze age – early iron age": "Bronze Age – Early Iron Age",
    "bronze age - historic": "Bronze Age – Historic",
    "bronze age – historic": "Bronze Age – Historic",
    "neolithic_to_bronze_age": "Neolithic – Bronze Age",
    "neolithic to bronze age": "Neolithic – Bronze Age",
    "neolithic - bronze age": "Neolithic – Bronze Age",
    "neolithic – bronze age": "Neolithic – Bronze Age",
    "neolithic - early iron age": "Neolithic – Early Iron Age",
    "neolithic – early iron age": "Neolithic – Early Iron Age",
    "neolithic-eneolithic": "Neolithic – Eneolithic",
    "neolithic - eneolithic": "Neolithic – Eneolithic",
    "mesolithic_to_neolithic": "Mesolithic – Neolithic",
    "mesolithic to neolithic": "Mesolithic – Neolithic",
    "iron_age_to_historical": "Iron Age – Historic",
    "iron age to historical": "Iron Age – Historic",
    "iron age - historic": "Iron Age – Historic",
    "iron age – historic": "Iron Age – Historic",
    "bronze_age_okunev": "Bronze Age (Okunev)",
    "bronze age (okunev - karasuk)": "Bronze Age (Okunev / Karasuk)",
    "bronze age (okunev / karasuk)": "Bronze Age (Okunev / Karasuk)",
    "iron_age_saka": "Iron Age (Saka)",
    "pictish_early_historic": "Pictish / Early Historic",
    "pre_contact_north_america": "Pre-Contact North America",
    "pre_contact_australia": "Pre-Contact Australia",
    "pre_columbian_andean": "Pre-Columbian Andean",
    "pre_columbian_south_america": "Pre-Columbian South America",
    "pre_columbian_amazonia": "Pre-Columbian Amazonia",
    "pre_columbian_central_america": "Pre-Columbian Central America",
    "mesoamerican_precolumbian": "Pre-Columbian Mesoamerica",
    "ancestral_puebloan_hohokam": "Ancestral Puebloan / Hohokam",
    "ancestral_puebloan_rosa_phase": "Ancestral Puebloan (Rosa Phase)",
    "navajo_gobernador_phase": "Navajo (Gobernador Phase)",
    "taino_ceramic_caribbean": "Taíno / Ceramic Caribbean",
    "great_basin_archaic": "Great Basin Archaic",
    "great_basin_coso": "Great Basin (Coso)",
    "great_basin_california": "Great Basin / California",
    "california_chumash": "California Chumash",
    "fremont_puebloan": "Fremont / Puebloan",
    "dinwoody_plains": "Dinwoody / Plains",
    "woodland_algonquian": "Woodland / Algonquian",
    "columbia_plateau": "Columbia Plateau",
    "greek and roman periods": "Graeco-Roman Period",
    "graeco-roman period": "Graeco-Roman Period",
    "historic / buddhist — bronze age": "Bronze Age – Historic / Buddhist",
    "mixed": "Mixed",
    "multi-period": "Mixed",
    "multiperiod": "Mixed",
    "unknown": "Unknown",
    "undated": "Unknown",
    "unspecified": "Unknown",
    "holocene": "Holocene",
    "pleistocene": "Pleistocene",
    "historic": "Historic",
    "historical": "Historic",
    "medieval": "Medieval",
    "early medieval": "Early Medieval",
}

DEFAULT_PERIOD_DATES = {
    "Neolithic – Eneolithic": {"date_from": -4500, "date_to": -2000},
    "Copper to Early Bronze Age (Mont Bego rock engraving tradition)": {"date_from": -3300, "date_to": -1800},
    "Neolithic to Iron Age (Valcamonica rock engraving tradition)": {"date_from": -5000, "date_to": -16},
    "Neolithic to Iron Age (Alpine & Western European rock art)": {"date_from": -5000, "date_to": -16},
    "Neolithic to Iron Age (Valcamonica & Alpine rock art)": {"date_from": -5000, "date_to": -16},
    "Iron Age (Camunian Style IV2, late 7th–mid 5th c. BCE)": {"date_from": -625, "date_to": -450},
    "Epipaleolithic to Neolithic (Iberian Levantine rock art)": {"date_from": -8000, "date_to": -3000},
    "Upper Paleolithic (Magdalenian)": {"date_from": -17000, "date_to": -11000},
    "Upper Paleolithic (Solutrean – Magdalenian)": {"date_from": -20000, "date_to": -10000},
    "Upper Paleolithic to Epipaleolithic / Levantine": {"date_from": -18000, "date_to": -4000},
    "Upper Paleolithic (Franco-Cantabrian)": {"date_from": -35000, "date_to": -11000},
    "Early Iron Age (Camunian Style IV1, 9th–7th c. BCE)": {"date_from": -900, "date_to": -600},
    "Copper to Bronze Age (Camunian Style III)": {"date_from": -3300, "date_to": -1000},
    "Neolithic (Macroschematic and Iberian Levantine rock art)": {"date_from": -5500, "date_to": -3000},
    "Iron Age (Camunian Style IV3, mid 5th–4th c. BCE)": {"date_from": -450, "date_to": -300},
    "Iron Age (Camunian Style IV4–IV5, 4th–1st c. BCE)": {"date_from": -400, "date_to": -16},
    "Neolithic to Copper Age (Valcamonica)": {"date_from": -5000, "date_to": -2200},
    "Iron Age (Valcamonica rock engraving tradition)": {"date_from": -900, "date_to": -16},
    "Iron Age (Camunian Style IV)": {"date_from": -900, "date_to": -16},
    # General fallback ranges for standard macro-periods if absent from period_dates.json
    "Paleolithic": {"date_from": -45000, "date_to": -10000},
    "Upper Paleolithic": {"date_from": -35000, "date_to": -10000},
    "Mesolithic": {"date_from": -10000, "date_to": -4500},
    "Mesolithic – Neolithic": {"date_from": -8000, "date_to": -3000},
    "Mesolithic – Chalcolithic": {"date_from": -8000, "date_to": -1500},
    "Neolithic": {"date_from": -5500, "date_to": -2200},
    "Neolithic (Passage Tomb Tradition)": {"date_from": -3500, "date_to": -2500},
    "Neolithic – Bronze Age": {"date_from": -4000, "date_to": -800},
    "Neolithic – Iron Age": {"date_from": -4500, "date_to": 400},
    "Neolithic – Early Iron Age": {"date_from": -4000, "date_to": 1000},
    "Neolithic – Early Medieval": {"date_from": -4000, "date_to": 1000},
    "Chalcolithic": {"date_from": -4500, "date_to": -2500},
    "Chalcolithic – Early Historic": {"date_from": -3000, "date_to": 600},
    "Eneolithic": {"date_from": -4500, "date_to": -2500},
    "Early Bronze Age": {"date_from": -3300, "date_to": -2000},
    "Middle Bronze Age": {"date_from": -2000, "date_to": -1500},
    "Late Bronze Age": {"date_from": -1500, "date_to": -800},
    "Bronze Age": {"date_from": -2500, "date_to": -800},
    "Nordic Bronze Age": {"date_from": -1700, "date_to": -500},
    "Nordic Stone Age (Hunter-Gatherer)": {"date_from": -5000, "date_to": -1800},
    "Bronze Age – Iron Age": {"date_from": -3500, "date_to": -500},
    "Bronze Age – Early Iron Age": {"date_from": -3000, "date_to": 900},
    "Bronze Age – Early Medieval": {"date_from": -2500, "date_to": 1000},
    "Bronze Age – Historic": {"date_from": -2000, "date_to": 1000},
    "Early Iron Age": {"date_from": -900, "date_to": -200},
    "Iron Age": {"date_from": -800, "date_to": 400},
    "Iron Age – Historic": {"date_from": -500, "date_to": 1000},
    "Pictish / Early Historic": {"date_from": 400, "date_to": 900},
    "Later Stone Age": {"date_from": -3000, "date_to": 1850},
    "Later Stone Age (San rock painting tradition)": {"date_from": -3000, "date_to": 1850},
    "Holocene": {"date_from": -9700, "date_to": 1850},
    "Pleistocene – Holocene": {"date_from": -15000, "date_to": 1900},
}

_SMALL_PERIOD_WORDS = frozenset({"and", "of", "in", "to", "the", "for", "or", "at", "by", "c."})
_UPPER_PERIOD_TOKENS = frozenset({"bce", "ce", "bc", "ad", "nsw", "i", "ii", "iii", "iv", "v", "vi"})

_TECH_PAINT_RE = re.compile(r"\b(?:paint(?:ed|ing)?|pictograph\w*|pigment|ochre|polychrome|tempera)\b", re.I)
_TECH_ENGRAVE_RE = re.compile(
    r"\b(?:peck(?:ed|ing)?|engrav(?:ed|ing)|petroglyph\w*|carv(?:ed|ing)|bruis(?:ed|ing)|incis(?:ed|ing|ion)|pound(?:ed|ing)|abrad(?:ed|ing)|percussion)\b",
    re.I,
)
_TECH_PECK_RE = re.compile(r"\b(?:peck(?:ed|ing)?|pound(?:ed|ing)|bruis(?:ed|ing)|percussion)\b", re.I)
_TECH_INCISE_RE = re.compile(r"\b(?:incis(?:ed|ing|ion)|filiform|scratch(?:ed|ing)|fine[- ]?line|groov(?:ed|ing))\b", re.I)
_TECH_STENCIL_RE = re.compile(r"\b(?:stencil\w*|spray(?:ed|ing)?|blown\s+pigment)\b", re.I)
_TECH_GEOGLYPH_RE = re.compile(r"\b(?:geoglyph\w*|intaglio\w*|petroform\w*)\b", re.I)
_TECH_RELIEF_RE = re.compile(r"\b(?:bas[- ]?relief|low[- ]?relief|high[- ]?relief|sunken[- ]?relief|relief|sculpt(?:ed|ure))\b", re.I)
_TECH_CHARCOAL_RE = re.compile(r"\b(?:charcoal|crayon|dry[- ]?pigment)\b", re.I)
_TECH_ABRADE_RE = re.compile(r"\b(?:abrad(?:ed|ing)|abrasion|rubb(?:ed|ing)|polish(?:ed|ing)|ground[- ]?groove)\b", re.I)
_TECH_CUPULE_RE = re.compile(r"\b(?:cupule\w*|drill(?:ed|ing))\b", re.I)
_TECH_GENERIC_ENGRAVE_RE = re.compile(r"\b(?:engrav(?:ed|ing)|petroglyph\w*|carv(?:ed|ing)|chisel(?:ed|ing)|hammer(?:ed|ing))\b", re.I)


def normalize_country(value):
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    low = text.lower()
    if low in EMPTY_COUNTRY_TOKENS:
        return ""
    if text == "NON_NORDIC":
        return "NON_NORDIC"
    if "/" in text:
        parts = [normalize_country(p) for p in text.split("/") if p.strip()]
        if parts and all(p in VALID_ISO2_COUNTRIES for p in parts):
            deduped = []
            for p in parts:
                if p not in deduped:
                    deduped.append(p)
            return "/".join(deduped)
        return ""
    upper = text.upper()
    if upper in VALID_ISO2_COUNTRIES:
        return upper
    alias = COUNTRY_ALIASES.get(re.sub(r"\s+", " ", low))
    if alias:
        return alias
    return ""


def normalize_motif_class(value):
    if value is None:
        return ""
    text = re.sub(r"[\s\-]+", "_", str(value).strip().lower())
    text = re.sub(r"_+", "_", text).strip("_")
    if not text:
        return ""
    return MOTIF_CLASS_ALIASES.get(text, text)


def normalize_family(value, motif_class="", class_to_family=None, fallback="scene_or_unclassified"):
    norm_cls = normalize_motif_class(motif_class)
    if value is not None:
        key = re.sub(r"[\s\-]+", "_", str(value).strip().lower()).strip("_")
        if key in CANONICAL_FAMILY_SET:
            return key
        if key in FAMILY_ALIASES:
            return FAMILY_ALIASES[key]
    if norm_cls and class_to_family:
        mapped = class_to_family.get(norm_cls)
        if mapped in CANONICAL_FAMILY_SET:
            return mapped
        if mapped in FAMILY_ALIASES:
            return FAMILY_ALIASES[mapped]
    return fallback if fallback in CANONICAL_FAMILY_SET else "scene_or_unclassified"


def normalize_technique(value):
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    low = re.sub(r"[_\s]+", " ", text.lower()).strip()
    if low in ("none", "null", "n/a", "unknown", "-"):
        return ""
    if low in CANONICAL_TECHNIQUE_SET:
        return low
    # Check multi-modal combinations first
    has_paint = bool(_TECH_PAINT_RE.search(low))
    has_engrave = bool(_TECH_ENGRAVE_RE.search(low))
    if has_paint and has_engrave:
        return "engraved_and_painted"
    if _TECH_PECK_RE.search(low) and _TECH_INCISE_RE.search(low):
        return "pecked_and_incised"
    if _TECH_STENCIL_RE.search(low):
        return "stencil"
    if _TECH_GEOGLYPH_RE.search(low):
        return "geoglyph"
    if _TECH_RELIEF_RE.search(low):
        return "bas_relief"
    if _TECH_CHARCOAL_RE.search(low):
        return "charcoal_drawing"
    if _TECH_ABRADE_RE.search(low):
        return "abraded"
    if _TECH_CUPULE_RE.search(low):
        return "cupule"
    if _TECH_INCISE_RE.search(low):
        return "incised"
    if _TECH_PECK_RE.search(low):
        return "pecking"
    if has_paint:
        return "painting"
    if _TECH_GENERIC_ENGRAVE_RE.search(low):
        return "engraving"
    return "other"


def _title_case_period_phrase(text):
    words = text.split()
    out = []
    for idx, word in enumerate(words):
        low = word.lower()
        if low in _UPPER_PERIOD_TOKENS:
            out.append(word.upper())
        elif idx > 0 and low in _SMALL_PERIOD_WORDS:
            out.append(low)
        elif "-" in word and not word.startswith("-"):
            out.append("-".join(p.capitalize() for p in word.split("-")))
        else:
            out.append(word[:1].upper() + word[1:].lower())
    return " ".join(out)


def normalize_period(value):
    if value is None:
        return ""
    text = re.sub(r"\s+", " ", str(value).strip())
    if not text:
        return ""
    low = text.lower()
    if low in ("none", "null", "n/a", "-"):
        return ""
    exact = PERIOD_EXACT_ALIASES.get(low) or PERIOD_EXACT_ALIASES.get(low.replace(" ", "_"))
    if exact:
        return exact

    # Standardize British Palaeolithic -> Paleolithic for consistency
    text = re.sub(r"\bEpipalaeolithic\b", "Epipaleolithic", text)
    text = re.sub(r"\bepipalaeolithic\b", "Epipaleolithic", text)
    text = re.sub(r"\bPalaeolithic\b", "Paleolithic", text)
    text = re.sub(r"\bpalaeolithic\b", "Paleolithic", text)

    # Convert unknown snake_case tokens into clean Title Case phrases
    if "_" in text and " " not in text:
        spaced = text.replace("_", " ")
        spaced = re.sub(r"\s+to\s+", " – ", spaced, flags=re.I)
        parts = [_title_case_period_phrase(p.strip()) for p in spaced.split(" – ")]
        text = " – ".join(parts)
        return PERIOD_EXACT_ALIASES.get(text.lower(), text)

    # Normalize spaced hyphens / em-dashes between periods to en-dash
    text = re.sub(r"\s+[—–-]\s+", " – ", text)
    # Normalize compact date/century/style ranges to en-dash
    text = re.sub(r"(\d(?:st|nd|rd|th)?)\s*[-—]\s*((?:mid\s+)?\d)", r"\1–\2", text, flags=re.I)
    text = re.sub(r"\b(IV\d)\s*[-—]\s*(IV\d)\b", r"\1–\2", text)
    # Specific compact hyphenated compound ranges
    text = re.sub(r"\bNeolithic\s*-\s*Eneolithic\b", "Neolithic – Eneolithic", text, flags=re.I)
    text = re.sub(r"\bEarly\s+[–-]\s+Middle\b", "Early–Middle", text)
    text = re.sub(r"\bKarasuk\s+[–-]\s+Tagar\b", "Karasuk–Tagar", text)
    text = re.sub(r"\bEl Molle\s+[–-]\s+Diaguita\b", "El Molle–Diaguita", text)
    text = re.sub(r"\bOkunev\s+[–-]\s+Karasuk\b", "Okunev / Karasuk", text)

    # Re-check exact aliases after dash/spelling normalization
    exact = PERIOD_EXACT_ALIASES.get(text.lower()) or PERIOD_EXACT_ALIASES.get(text.lower().replace(" ", "_"))
    if exact:
        return exact
    return text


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
    "boat": "vessel",
    "antelope": "animal",
    "bear": "animal",
    "beluga_whale": "animal",
    "bird": "animal",
    "bison": "animal",
    "boar": "animal",
    "bovid": "animal",
    "camel": "animal",
    "canid": "animal",
    "caprid": "animal",
    "deer": "animal",
    "elephant": "animal",
    "elk_moose": "animal",
    "equid": "animal",
    "feline_predator": "animal",
    "fish": "animal",
    "giraffe": "animal",
    "horse": "animal",
    "lizard": "animal",
    "pictish_beast": "animal",
    "quadruped_other": "animal",
    "reindeer": "animal",
    "snake": "animal",
    "turtle": "animal",
    "whale_cetacean": "animal",
    "zoomorph": "animal",
    "buddhist_figure": "human",
    "skier": "human",
    "animal_track": "symbol",
    "architecture": "symbol",
    "axe_weapon": "symbol",
    "chariot_plough": "symbol",
    "circle": "symbol",
    "comb": "symbol",
    "concentric_circle": "symbol",
    "coptic_anagram": "symbol",
    "crescent": "symbol",
    "cross": "symbol",
    "cup_mark": "symbol",
    "dagger": "symbol",
    "floral_vase": "symbol",
    "footprint": "symbol",
    "geometric": "symbol",
    "geometric_spiral": "symbol",
    "geometric_star": "symbol",
    "handprint": "symbol",
    "horned_altar": "symbol",
    "hut_structure": "symbol",
    "loop": "symbol",
    "mask": "symbol",
    "mirror": "symbol",
    "offering_table": "symbol",
    "pentagram": "symbol",
    "pictish_symbol": "symbol",
    "ring": "symbol",
    "shield": "symbol",
    "solar_symbol": "symbol",
    "spear": "symbol",
    "stupa": "symbol",
    "sun_wheel": "symbol",
    "swastika": "symbol",
    "tamga": "symbol",
    "tectiform": "symbol",
    "tool": "symbol",
    "tree": "symbol",
    "tribal_mark": "symbol",
    "trident": "symbol",
    "triskele": "symbol",
    "vulva": "symbol",
    "weapon": "symbol",
    "weapon_figure": "symbol",
    "scene_composite": "scene_or_unclassified",
    "fragment_unreadable": "scene_or_unclassified",
    "non_motif_artifact": "scene_or_unclassified",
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


def clean_date(value, *, min_year=-100000, max_year=2050):
    if value is None or value == "":
        return None
    try:
        val = int(value)
    except (TypeError, ValueError):
        return None
    if val in (-9999, -99999) or val < min_year or val > max_year:
        return None
    return val


def clean_coord(value):
    if value is None:
        return None
    val = float(value)
    if not (-90.0 <= val <= 90.0):
        return None
    return round(val, 4)


def valid_coords(lat, lon):
    if lat is None or lon is None:
        return None
    lat_f, lon_f = float(lat), float(lon)
    if -90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0 and not (lat_f == 0.0 and lon_f == 0.0):
        return (round(lat_f, 4), round(lon_f, 4))
    return None


def clean_coords(coords):
    if not isinstance(coords, dict):
        return None, None
    c_pair = valid_coords(coords.get("lat"), coords.get("lon"))
    return c_pair if c_pair else (None, None)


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


def withdrawn_names(records, figures):
    """IDs whose name was a guess. They are published without one; the record says why and how it was tested."""
    record = json.loads(WITHDRAWN_NAMES_PATH.read_text(encoding="utf-8"))
    review = json.loads((AUDIT_PATH.parent / record["review"]).read_text(encoding="utf-8"))
    unreadable, recognised = set(review["not_discernible"]), set(review["discernible"]) | set(review["duplicate"])
    looked_at = {row[17] for row in figures["rows"] if figures["motif_sources"][row[18]] != "archive"} - unreadable
    vouched, seen = recognised | looked_at, set(record["one_by_one"]["drawings"])
    return {
        rec_id for rec_id, _label, group, _chunk_idx in records
        if group in record["collections"] or rec_id in seen or group == "figures" and rec_id not in vouched
    }


TECHNIQUES_OF = {
    "carved": ("engraving", "pecking", "incised", "pecked_and_incised"),
    "painted": ("painting", "charcoal_drawing"),
    "both": ("engraved_and_painted",),
}


def settled_technique(filed, made):
    """The filed word when it agrees with the book, else the plain word for what the book says. A book that says nothing leaves no word for both."""
    if made in TECHNIQUES_OF:
        return filed if filed in TECHNIQUES_OF[made] else TECHNIQUES_OF[made][0]
    return "" if filed == "engraved_and_painted" else filed


def settled_region(region, rules):
    """The county the national register files a parish under."""
    for rule in rules:
        if region.startswith(rule["from"]) if rule.get("start") else region == rule["from"]:
            return rule["to"] + region[len(rule["from"]):]
    return region


REFERENCE = re.compile(r"\s*\((?=[^()]*(?:\b(?:1[6-9]|20)\d\d\b|\bpp?\. ?\d|\bVol\. ?\d|\bcorpus\b))[^()]*\)")


def without_reference(site):
    """A place name is a place. The book and page it was cut from stand in the locator."""
    return REFERENCE.sub("", re.sub(r", p\. \d+(?=\))", "", site)).strip()


NORDIC = {"SE", "NO", "DK", "FI", "NO/SE"}
# The picture list of the map knows four kinds of period. These ranges have a name of their own.
NORDIC_PERIODS = {
    (-5200, -200): "Nordic Stone Age – Early Metal Age",
    (-1700, -200): "Nordic Bronze Age – Early Iron Age",
    (-1100, -200): "Early Metal Age",
}


def published_point(country, lat, lon):
    """Only the Nordic registers publish where each carving is. Any other point is given to about a kilometre; its source record keeps the rest."""
    return (lat, lon) if country in NORDIC else (rounded(lat), rounded(lon))


def build_metadata():
    index = json.loads((VECTOR_DATA_DIR / "index.json").read_text(encoding="utf-8"))
    fig = json.loads((ATLAS_DIR / "figures.json").read_text(encoding="utf-8"))
    review_figures = json.loads((ATLAS_DIR / "review-figures.json").read_text(encoding="utf-8"))
    withdrawn = withdrawn_names(index["records"], fig)
    places = json.loads(PLACES_SETTLED_PATH.read_text(encoding="utf-8"))
    settled = {rec_id: figure for figure in places["figures"] for rec_id in figure["ids"]}
    dates = json.loads(DATES_SETTLED_PATH.read_text(encoding="utf-8"))
    dated = {rec_id: row["now"] for row in dates["rows"] for rec_id in row.get("ids", ())}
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

    # Load verified enrichment lookup tables when present
    site_coords = {}
    source_id_coords = {}
    site_coords_path = ENRICH_DIR / "site_coordinates.json"
    if site_coords_path.is_file():
        sc_data = json.loads(site_coords_path.read_text(encoding="utf-8"))
        site_coords = sc_data.get("sites", {})
        source_id_coords = sc_data.get("source_ids", {})

    period_dates = {}
    norm_period_dates = {
        normalize_period(k): v for k, v in DEFAULT_PERIOD_DATES.items() if normalize_period(k)
    }
    period_dates_path = ENRICH_DIR / "period_dates.json"
    if period_dates_path.is_file():
        period_dates = json.loads(period_dates_path.read_text(encoding="utf-8"))
        for raw_p, entry in period_dates.items():
            norm_p = normalize_period(raw_p)
            if norm_p:
                norm_period_dates[norm_p] = entry

    country_fixes = {}
    country_fixes_path = ENRICH_DIR / "country_fixes.json"
    if country_fixes_path.is_file():
        country_fixes = json.loads(country_fixes_path.read_text(encoding="utf-8"))

    fig_locators = {}
    fig_locators_path = ENRICH_DIR / "figure_locators.json"
    if fig_locators_path.is_file():
        fig_locators = json.loads(fig_locators_path.read_text(encoding="utf-8"))

    class_to_family = dict(CLASS_TO_FAMILY)
    compiled_patterns = MOTIF_PATTERNS
    fallback_class = "unclassified_motif"
    fallback_family = "scene_or_unclassified"
    motif_rules_path = ENRICH_DIR / "motif_rules.json"
    if motif_rules_path.is_file():
        mr = json.loads(motif_rules_path.read_text(encoding="utf-8"))
        class_to_family.update(mr.get("class_to_family", {}))
        if mr.get("patterns"):
            compiled_patterns = [(re.compile(p["pattern"], re.I), p["motif_class"]) for p in mr["patterns"]]
        fb = mr.get("fallback", {})
        fallback_class = fb.get("motif_class", fallback_class)
        fallback_family = fb.get("family", fallback_family)

    enrichment_loaded = all(
        p.is_file()
        for p in (site_coords_path, period_dates_path, country_fixes_path, fig_locators_path, motif_rules_path)
    )

    def infer_class(text):
        if not text:
            return None
        for pattern, cls_name in compiled_patterns:
            if pattern.search(text):
                return cls_name
        return None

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
                c_pair = valid_coords(row[0], row[1])
                if c_pair:
                    lat, lon = c_pair
                period = fig_periods[row[2]] if row[2] is not None else ""
                country = fig_countries[row[3]] if row[3] is not None else ""
                site = row[4] or ""
                region = clean_region(fig_regions[row[5]] if row[5] is not None else "", country)
                if rec_id in review_figures:
                    family = fig_families[0]
                    motif_class = fallback_class
                else:
                    family = fig_families[row[6]] if row[6] is not None else ""
                    motif_class = fig_classes[row[7]] if row[7] is not None else ""
                media_type = fig_media[row[15]] if row[15] is not None else ""
                technique = "engraving" if media_type in ("bw_tracing", "rubbing_frottage", "rti_3d", "svg_vector") else ""
                date_from = clean_date(row[13], min_year=-8999)
                date_to = clean_date(row[14], min_year=-8999)
                period = NORDIC_PERIODS.get((date_from, date_to), period)
            else:
                coverage["figures_unmatched"] += 1
            locator = fig_locators.get(rec_id, "")
        elif group == "outlines":
            coverage["outlines_matched"] += 1
            raraa_id = outlines_by_id.get(rec_id, "")
            country = "PT"
            region = "Vale do Côa, Alto Douro"
            site = "Vermelhosa, Rocha 1" if raraa_id.startswith("VRM001") else "Vale de José Esteves, Rocha 7"
            period = "iron_age_to_historical"
            technique = "engraving"
            locator = raraa_id
            motif_class = fallback_class
            family = fallback_family
        elif rec_id in ts_by_id:
            coverage[f"{group}_via_tracing_sources"] += 1
            rec = ts_by_id[rec_id]
            country = rec.get("country") or ""
            region = rec.get("region") or ""
            site = rec.get("site") or ""
            motif_class = normalize_motif_class(rec.get("motif_class") or "")
            family = rec.get("family") or (class_to_family.get(motif_class, "") if motif_class else "")
            period = rec.get("period") or ""
            technique = rec.get("technique") or ""
            locator = rec.get("source_locator") or rec.get("locator") or rec.get("panel") or ""
            if isinstance(rec.get("coordinates"), dict):
                c_pair = valid_coords(rec["coordinates"].get("lat"), rec["coordinates"].get("lon"))
                if c_pair:
                    lat, lon = c_pair
            if lat is None or lon is None:
                raw_lat = rec.get("lat") if rec.get("lat") is not None else rec.get("latitude")
                raw_lon = rec.get("lon") if rec.get("lon") is not None else rec.get("longitude")
                c_pair = valid_coords(raw_lat, raw_lon)
                if c_pair:
                    lat, lon = c_pair
            date_from = clean_date(rec.get("date_from"))
            date_to = clean_date(rec.get("date_to"))
            sid = rec.get("source_id") or ""
            if sid and sid in by_sid:
                m = by_sid[sid]
                if lat is None and isinstance(m.get("coordinates"), dict):
                    c_pair = valid_coords(m["coordinates"].get("lat"), m["coordinates"].get("lon"))
                    if c_pair:
                        lat, lon = c_pair
                if date_from is None:
                    date_from = clean_date(m.get("date_from_year"))
                if date_to is None:
                    date_to = clean_date(m.get("date_to_year"))
                region = clean_region(region or m.get("region") or "", country)
                period = period or m.get("period") or ""
                site = site or m.get("site") or ""
                country = country or m.get("country") or ""
                if not locator:
                    raw_loc = (m.get("raa_id") or m.get("title") or sid or "").strip()
                    if raw_loc and not POLICY_RE.search(raw_loc):
                        locator = raw_loc
                    elif sid:
                        locator = sid
            else:
                region = clean_region(region, country)
            if not locator and sid:
                locator = sid
            if not motif_class:
                motif_class = normalize_motif_class(infer_class(f"{label} {locator}") or fallback_class)
            family = family or class_to_family.get(motif_class, "")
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
                motif_class = infer_class(f"{label} {title}") or fallback_class
                family = class_to_family.get(motif_class, fallback_family)
                locator = title if title and not POLICY_RE.search(title) else (m.get("source_id") or "")
            else:
                coverage["illustrations_unmatched"] += 1
        else:
            coverage["unmatched"] += 1

        if not country and rec_id in country_fixes:
            country = country_fixes[rec_id]["country"]

        raw_period = period
        country = normalize_country(country)
        period = normalize_period(period)
        technique = normalize_technique(technique)

        if lat is None or lon is None:
            sid_rec = ts_by_id.get(rec_id, {}).get("source_id", "")
            if sid_rec and sid_rec in source_id_coords:
                lat = source_id_coords[sid_rec]["lat"]
                lon = source_id_coords[sid_rec]["lon"]
            elif site and site in site_coords:
                lat = site_coords[site]["lat"]
                lon = site_coords[site]["lon"]

        pd_entry = norm_period_dates.get(period) or period_dates.get(raw_period)
        if (date_from is None or date_to is None or date_from > date_to) and pd_entry is not None:
            if date_from is None and date_to is None:
                date_from = pd_entry["date_from"]
                date_to = pd_entry["date_to"]
            elif date_from is None:
                if pd_entry["date_from"] <= date_to:
                    date_from = pd_entry["date_from"]
                else:
                    date_from = pd_entry["date_from"]
                    date_to = pd_entry["date_to"]
            elif date_to is None:
                if date_from <= pd_entry["date_to"]:
                    date_to = pd_entry["date_to"]
                else:
                    date_from = pd_entry["date_from"]
                    date_to = pd_entry["date_to"]
            elif date_from > date_to:
                date_from = pd_entry["date_from"]
                date_to = pd_entry["date_to"]

        if date_from is not None and date_to is not None and date_from > date_to:
            raise ValueError(f"Inverted date range on {rec_id}: {date_from} > {date_to}")

        motif_class = normalize_motif_class(motif_class)
        if not motif_class:
            motif_class = normalize_motif_class(infer_class(f"{label} {locator}") or fallback_class)
        family = normalize_family(family, motif_class=motif_class, class_to_family=class_to_family, fallback=fallback_family)
        if rec_id in withdrawn and motif_class not in ("fragment_unreadable", "non_motif_artifact"):
            motif_class, family = fallback_class, fallback_family

        figure = settled.get(rec_id)
        if figure:  # read from the book itself, so it wins over every list
            country, region, site = figure["country"], clean_region(figure["region"], figure["country"]), figure["site"]
            lat, lon = figure["lat"], figure["lon"]
            technique = settled_technique(technique, figure["made"])
            if "period" in figure:
                period, date_from, date_to = normalize_period(figure["period"]), figure["date_from"], figure["date_to"]
            if "locator" in figure:
                locator = locator.replace(*figure["locator"])
        if rec_id in dated:  # where no source record carries the change
            now = dated[rec_id]
            period, date_from, date_to = normalize_period(now["period"]), now["from"], now["to"]
            technique = normalize_technique(now.get("technique", technique))
        region = settled_region(region, places["regions"])
        site = without_reference(site)
        if lat is not None:
            lat, lon = published_point(country, lat, lon)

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

    invalid_families = [f for f in families.values[1:] if f not in CANONICAL_FAMILY_SET]
    if invalid_families:
        raise ValueError(f"Non-canonical families detected: {invalid_families}")

    invalid_techniques = [t for t in techniques.values[1:] if t not in CANONICAL_TECHNIQUE_SET and t != "other"]
    if invalid_techniques:
        raise ValueError(f"Non-canonical techniques detected: {invalid_techniques}")

    invalid_countries = [
        c for c in countries.values[1:]
        if c != "NON_NORDIC" and not all(part in VALID_ISO2_COUNTRIES for part in c.split("/"))
    ]
    if invalid_countries:
        raise ValueError(f"Non-canonical countries detected: {invalid_countries}")

    country_filled = sum(1 for v in items.values() if v[0] > 0)
    family_filled = sum(1 for v in items.values() if v[3] > 0)
    class_filled = sum(1 for v in items.values() if v[4] > 0)
    if enrichment_loaded:
        no_country = sum(1 for rec_id in items if rec_id in settled and not settled[rec_id]["country"])
        if country_filled + no_country != index["total"]:
            raise ValueError(f"Country coverage below 100%: {country_filled} != {index['total']}")
        if family_filled != index["total"]:
            raise ValueError(f"Family coverage below 100%: {family_filled} != {index['total']}")
        if class_filled != index["total"]:
            raise ValueError(f"Motif class coverage below 100%: {class_filled} != {index['total']}")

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
        "sizes_mm": {k: rec["reported_size_mm"] for k, rec in ts_by_id.items()
                     if k in items and "reported_size_mm" in rec},
    }
    return write_metadata(payload, coverage, VECTOR_DATA_DIR, AUDIT_PATH)


METADATA_KEYS = ("countries", "regions", "sites", "families", "classes", "periods", "techniques")


def write_metadata(payload, coverage, directory, audit_path):
    items = payload["items"]
    if len(items) != payload["total"]:
        raise ValueError("Mismatched metadata row count")
    for key, size in payload.get("sizes_mm", {}).items():
        if (key not in items or set(size) != {"height", "width"} or not any(size.values())
                or any(v is not None and (type(v) is not int or v <= 0) for v in size.values())):
            raise ValueError(f"Invalid reported metric dimensions for {key}")
    raw_bytes = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    gz_bytes = gzip.compress(raw_bytes, compresslevel=9, mtime=0)
    if len(gz_bytes) >= MAX_GZIP_BYTES:
        raise ValueError(f"metadata.json.gz too large: {len(gz_bytes)} >= {MAX_GZIP_BYTES}")

    out_path = directory / "metadata.json.gz"
    tmp_path = out_path.with_suffix(".json.gz.tmp")
    tmp_path.write_bytes(gz_bytes)
    tmp_path.replace(out_path)

    audit = {
        "version": 1,
        "total": payload["total"],
        "items_count": len(items),
        "raw_bytes": len(raw_bytes),
        "gzip_bytes": len(gz_bytes),
        "policy_hits": 0,
        "dictionary_counts": {key: len(payload[key]) - 1 for key in METADATA_KEYS},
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
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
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
