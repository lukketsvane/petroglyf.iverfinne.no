import json
import re
from uuid import UUID

SOURCE = "kmr_cup_mark_counts"
SNAPSHOT = "register-counts.jsonl"
DATASET = "https://pub.raa.se/datauttag/swagger/index.html"
TERMS = "https://www.raa.se/hitta-information/oppna-data/riksantikvarieambetets-oppna-data/"
CUP_WORDS = {"skålgrop", "skålgropar", "älvkvarn", "älvkvarnar"}
PLURAL_CUP_WORDS = {"skålgropar", "älvkvarnar"}
VOCABULARY = (
    "skålgrop|skålgropar|älvkvarn|älvkvarnar|skepp|fotsula|fotsulor|ringfigur|ringfigurer|"
    "människofigur|människofigurer|djurfigur|djurfigurer|hjulkors|ringkors|yxfigur|yxfigurer|korsfigur|korsfigurer"
)
TOKEN = rf"([1-9][0-9]{{0,3}})\s+({VOCABULARY})\b"
ITEM = re.compile(TOKEN, re.IGNORECASE)
COMPOSITION = re.compile(rf"^\s*{TOKEN}(?:(?:,\s*|\s+(?:och|samt)\s+){TOKEN})*", re.IGNORECASE)
NUMBER = r"\d{1,3}(?:[,.]\d+)?(?:\s*[-–]\s*\d{1,3}(?:[,.]\d+)?)?"
DIAMETER = re.compile(
    rf",\s*{NUMBER}\s*cm\s*(?:i\s+)?diam(?:eter)?\.?(?:\s+och\s+{NUMBER}\s*cm\s*(?:i\s+)?dj(?:up(?:a)?)?\.?)?"
    r"\s*(?:\(RAÄ-\d{4}-\d+\))?", re.IGNORECASE)
HEADER = re.compile(
    r"^\s*(?:1\)\s*)?(?:hällristning(?:en)?|skålgropsförekomst(?:en)?|älvkvarnsförekomst(?:en)?)(?=[\s,:.(])",
    re.IGNORECASE)
ANCHOR = re.compile(r"\b(?:bestående\s+av|består\s+av|bestod\s+av)\s+", re.IGNORECASE)
SENTENCE_END = re.compile(r"\.(?:\s+(?=[A-ZÅÄÖ])|(?=$))|\n\s*\n")
NON_PRIMARY = re.compile(
    r"(?:^|[.!?\s])(?:[2-9]|[1-9]\d)\)\s*(?:är[:\s]|[A-ZÅÄÖ])"
    r"|(?:^|[.!?\s])[B-F]\)\s*(?:hällristning|skålgropsförekomst|älvkvarnsförekomst)", re.IGNORECASE)
UNCERTAIN = re.compile(
    r"\b(?:beskrivningen är inte kvalitetssäkrad|osäk(?:er|ert|ra)|eventuell(?:t|a)?|möjlig(?:en|a)?|troligen|"
    r"förmodligen|vittringsgrop\w*|geologisk\w*|naturlig\w*|modern\w*|sentida?\w*|nyhuggen\w*|"
    r"borr(?:hål|grop|märke)\w*|graffiti\w*|ytterligare\s+(?:\d+\s+)?(?:skålgrop|älvkvarn)\w*|"
    r"(?:fler|andra)\s+(?:skålgropar|älvkvarnar)|(?:skålgropar|älvkvarnar)\s+(?:saknas|förstördes))\b", re.IGNORECASE)


def cup_count(description):
    header = HEADER.match(description)
    if not header or "?" in description or NON_PRIMARY.search(description) or UNCERTAIN.search(description):
        return None
    anchor = ANCHOR.search(description, header.end())
    end = SENTENCE_END.search(description, header.end())
    if not anchor or (end and end.start() < anchor.start()):
        return None
    clause = description[anchor.end():end.start() if end else len(description)]
    match = COMPOSITION.match(clause)
    if not match:
        return None
    items = list(ITEM.finditer(match[0]))
    cups = [item for item in items if item[2].lower() in CUP_WORDS]
    tail = clause[match.end():].strip()
    if tail and (len(items) != 1 or not DIAMETER.fullmatch(tail)):
        return None
    if len(cups) == 1 and cups[0][2].lower() in PLURAL_CUP_WORDS and int(cups[0][1]) > 1:
        start, stop = cups[0].span()
        return int(cups[0][1]), anchor.end() + start, anchor.end() + stop
    return None


def observations(files):
    parents = set()
    for line in files[SNAPSHOT].splitlines():
        row = json.loads(line)
        parent = str(UUID(row["uuid"]))
        result = cup_count(row["description"])
        if (parent in parents or not re.fullmatch(r"L\d{4}:\d+", row["register_code"])
                or row["status"] != "Bekräftad i fält" or row["assessment"] != "Fornlämning"
                or row["record_type"] != "Hällristning" or row["damage"] == "Förstörd"
                or not re.fullmatch(r"[0-9a-f]{64}", row["snapshot_sha256"])
                or not result or result != (row["count"], row["start"], row["end"])):
            raise ValueError(f"Invalid KMR cup-mark count for {parent}")
        parents.add(parent)
        evidence = {"motif_class": "cup_mark", "scope": "register_site", "source_row_id": row["fid"],
                    "source_gpkg_sha256": row["snapshot_sha256"],
                    "source_field_char_start": row["start"], "source_field_char_end": row["end"]}
        yield f"raa_kmr:{parent}:cup_mark_count", row["register_code"], parent, "unique", result[0], json.dumps(
            evidence, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if not parents:
        raise ValueError("Empty KMR cup-mark count inventory")
