from collections import Counter
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sqlite3
import struct
from uuid import UUID
from xml.etree import ElementTree as ET
import zipfile
from zipfile import ZipFile

from .ingest import path_geometry
from . import ardales
from . import bohuslan
from . import britain
from . import ireland
from . import sweden
from . import kmr_motif_counts
from . import toro_muerto
from . import nordbornholm
from . import rock_island
from . import sulawesi
from . import numbered_surveys

RARAA_OUTLINE_SOURCES = ("raraa_jose_esteves_7", "raraa_vermelhosa_1")
COVA_DONES_PAPERS = {
    "2023": "https://doi.org/10.15184/aqy.2023.133",
    "2025": "https://doi.org/10.1007/s10816-025-09718-4",
}
SIMANYA_GRAN_PAPER = "https://doi.org/10.1016/j.jasrep.2024.104626"
ORINOCO_PAPER = "https://doi.org/10.15184/aqy.2024.55"
LOWER_PECOS_PAPER = "https://doi.org/10.1126/sciadv.adx7205"
BEAST_TECHNIQUES = {
    "Rock art": "unspecified",
    "Rock art (painting)": "painting",
    "Rock art (engraved and painted)": "engraving_and_painting",
    "Rock art (petroglyph)": "engraving",
}


SOURCES = {
    **bohuslan.SOURCES,
    **britain.SOURCES,
    **ireland.SOURCES,
    **sweden.SOURCES,
    "twyfelfontein_kinahan_2005": (
        "rock_art_surface",
        "https://whc.unesco.org/uploads/nominations/1255.pdf#page=136",
        "https://whc.unesco.org/uploads/nominations/1255.pdf#page=136",
        ("twyfelfontein-kinahan-2005-panels.csv",),
    ),
    "cardiel_strobel_guichon_2018": (
        "rock_art_surface",
        "https://repositorio.filo.uba.ar/entities/publication/e57e30ac-8b3b-430d-a23c-2f19254aea53",
        "https://repositorio.filo.uba.ar/entities/publication/e57e30ac-8b3b-430d-a23c-2f19254aea53",
        ("cardiel-strobel-guichon-2018-panels.csv",),
    ),
    "simanya_gran_2024": ("individual_motif", SIMANYA_GRAN_PAPER, SIMANYA_GRAN_PAPER, ("simanya-gran-2024.csv",)),
    "orinoco_riris_2024": ("individual_motif", ORINOCO_PAPER, ORINOCO_PAPER, ("orinoco-riris-2024.csv",)),
    "lower_pecos_steelman_2025": (
        "individual_motif", LOWER_PECOS_PAPER, LOWER_PECOS_PAPER,
        ("lower-pecos-steelman-2025.csv", "lower-pecos-steelman-2025-s1.csv"),
    ),
    sulawesi.SOURCE: ("individual_motif", sulawesi.PAPER, sulawesi.PAPER, (sulawesi.SNAPSHOT,)),
    "kvennavika_mantere_2026": (
        "individual_motif",
        "https://doi.org/10.3368/aa.60.2.129",
        "https://doi.org/10.3368/aa.60.2.129",
        ("kvennavika-mantere-2026.csv",),
    ),
    "cova_dones": (
        "individual_motif",
        COVA_DONES_PAPERS["2023"],
        "https://www.cambridge.org/core/journals/antiquity/information/about-this-journal/open-access",
        ("cova-dones-2023.csv",),
    ),
    ardales.SOURCE: ("individual_motif", ardales.PUBLISHER, ardales.PUBLISHER, (ardales.SNAPSHOT,)),
    kmr_motif_counts.SOURCE: ("panel_motif_count", kmr_motif_counts.DATASET, kmr_motif_counts.TERMS, (kmr_motif_counts.SNAPSHOT,)),
    toro_muerto.SOURCE: ("rock_art_rock", toro_muerto.INDEX, toro_muerto.PROJECT, (toro_muerto.SNAPSHOT,)),
    "pictish_class_i_sproat": (
        "individual_motif",
        "https://richardsproat.com/data/non-linguistic-symbols/",
        "https://www.apache.org/licenses/LICENSE-2.0",
        ("Pictish.xml",),
    ),
    "pictish_class_ii_sproat": (
        "individual_motif",
        "https://richardsproat.com/data/non-linguistic-symbols/",
        "https://www.apache.org/licenses/LICENSE-2.0",
        ("Pictish.xml",),
    ),
    nordbornholm.PANEL_SOURCE: (
        "rock_art_surface", nordbornholm.INDEX,
        "https://helleristninger-nordbornholm.dk/projektet/det-aktuelle-projekt", (nordbornholm.SNAPSHOT,),
    ),
    nordbornholm.H37_SOURCE: (
        "individual_motif", f"{nordbornholm.INDEX}/h37",
        "https://helleristninger-nordbornholm.dk/projektet/det-aktuelle-projekt", (nordbornholm.SNAPSHOT,),
    ),
    "shfa_archive_documents": (
        "rock_art_document",
        "https://shfa.dh.gu.se/api/gallery/",
        "https://www.gu.se/en/shfa/about-us",
        ("documents.jsonl", "gallery-pages.json"),
    ),
    "nordbornholm_motifs": (
        "individual_motif",
        "https://helleristninger-nordbornholm.dk/norre-herred/allinge-sandvig-sogn/h72",
        "https://helleristninger-nordbornholm.dk/projektet/det-aktuelle-projekt",
        ("numbered-motifs.csv",),
    ),
    "bohuslan_report_16": (
        "panel_motif_count",
        "https://hallristning.se/filer/Tanum.pdf",
        "https://hallristning.se/filer/Tanum.pdf",
        ("panels.csv",),
    ),
    "hirada": (
        "individual_motif",
        "https://www.hirada.org/api/apply-filters",
        "https://www.hirada.org/about",
        ("motifs.json",),
    ),
    "hirada_surfaces": (
        "rock_art_surface",
        "https://www.hirada.org/api/apply-filters",
        "https://www.hirada.org/about",
        ("surfaces.jsonl",),
    ),
    "hirada_scenes": (
        "rock_art_scene",
        "https://www.hirada.org/api/apply-filters",
        "https://www.hirada.org/about",
        ("scenes.jsonl",),
    ),
    "hirada_rocks": (
        "rock_art_rock",
        "https://www.hirada.org/api/apply-filters",
        "https://www.hirada.org/about",
        ("rocks.jsonl",),
    ),
    "hirada_sites": (
        "rock_art_site",
        "https://www.hirada.org/",
        "https://www.hirada.org/about",
        ("sites.jsonl",),
    ),
    "hirada_zones": (
        "rock_art_zone",
        "https://www.hirada.org/",
        "https://www.hirada.org/about",
        ("zones.jsonl",),
    ),
    "era": (
        "panel_motif_count",
        "https://doi.org/10.5284/1138794",
        "https://archaeologydataservice.ac.uk/about/policies/use-access-to-data/ads-terms-of-use-and-access/",
        ("ERA_PANELS.csv", "ERA_MOTIFS.csv", "ERA_MOTIF_TYPES.csv"),
    ),
    "moyano": (
        "individual_motif",
        "https://doi.org/10.5281/zenodo.22644490",
        "https://creativecommons.org/licenses/by-nc-sa/4.0/",
        ("vector-snapshot.zip",),
    ),
    "raraa_vermelhosa": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/QROJWY",
        "https://datarepositorium.uminho.pt/dataset.xhtml?persistentId=doi%3A10.34622%2Fdatarepositorium%2FQROJWY",
        ("motifs.csv",),
    ),
    "raraa_meijapao": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/CGN80B",
        "https://datarepositorium.uminho.pt/dataset.xhtml?persistentId=doi%3A10.34622%2Fdatarepositorium%2FCGN80B",
        ("motifs.csv",),
    ),
    "raraa_meijapao_xml": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/KZEINV",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("motivo.xml", "afloramento.xml"),
    ),
    "raraa_jose_esteves_3": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/XCHSEP",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("sheets.json",) + tuple(f"output_{i}.jpeg" for i in range(1, 11)),
    ),
    "raraa_jose_esteves_7": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/4WXFR0",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("sheets.json",) + tuple(f"VZE-Rocha07_{i}.jpeg" for i in range(1, 67)),
    ),
    "raraa_vermelhosa_1": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/B1ZQ8S",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("sheets.json",) + tuple(f"Atlas Vermelhosa 001- motivos{i:02d}.pdf" for i in range(1, 21)),
    ),
    "raraa_jose_esteves_8": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/PONZKO",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("sheets.json",) + tuple(f"VZE-rocha08_{i}.jpeg" for i in range(1, 22)),
    ),
    "raraa_jose_esteves_19": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/XQGWV8",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("sheets.json",) + tuple(f"VZE-Rocha19_{i}.jpeg" for i in range(1, 64)),
    ),
    "finch_kimberley_motifs": (
        "individual_motif",
        "https://doi.org/10.1038/s41562-020-01041-0",
        "https://www.nature.com/articles/s41562-020-01041-0",
        ("motifs.json",),
    ),
    "chufin_graphic_motifs": (
        "individual_motif",
        "https://doi.org/10.1515/opar-2025-0072",
        "https://www.degruyterbrill.com/document/doi/10.1515/opar-2025-0072/html",
        ("table3.json",),
    ),
    "doro_nawas_ras8_o": (
        "individual_motif",
        "https://doi.org/10.1371/journal.pone.0289560.g007",
        "https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0289560",
        ("fig7-original.tif", "motifs.csv"),
    ),
    "rivero_2024_parietal": (
        "individual_motif",
        "https://doi.org/10.1017/S0959774323000471",
        "https://www.cambridge.org/core/journals/cambridge-archaeological-journal/article/wounded-animals-and-where-to-find-them-the-symbolism-of-hunting-in-palaeolithic-art/6C91582F900A99E809BC0620A7FC41B9",
        ("S0959774323000471sup001.docx", "motifs.csv"),
    ),
    "amakhee_4": (
        "individual_motif",
        "https://doi.org/10.15184/aqy.2020.246",
        "https://www.cambridge.org/core/journals/antiquity/article/amakhee-4-a-newly-documented-rock-art-site-in-the-swaga-swaga-game-reserve/E7EACF28F4EA1BEFC3C8142F34353C49",
        ("anamakhee.pdf", "motifs.csv"),
    ),
    "cantabrique_1911": (
        "individual_motif",
        "https://centrodeestudiosmontaneses.com/wp-content/uploads/DOC_CEM/BIBLIOTECA/EDICION_OTROS/les-cavernes-de-la-region-cantabrique-cem_1911.pdf",
        "https://centrodeestudiosmontaneses.com/raros-interesantes-y-curiosos/",
        ("cantabrique-1911.pdf", "motifs.csv"),
    ),
    "pasiega_1913": (
        "individual_motif",
        "https://archive.org/details/lapasiegapuentev00breu",
        "https://catalogue.bnf.fr/ark:/12148/cb31029690j",
        ("lapasiegapuentev00breu.pdf", "table-pages.txt", "motifs.jsonl"),
    ),
    rock_island.SOURCE: ("individual_motif", rock_island.REPORT, rock_island.REPORT, (rock_island.SNAPSHOT,)),
    "magdalenian_gus": (
        "individual_motif",
        "https://doi.org/10.1007/s12520-024-02007-3",
        "https://github.com/inakiintxaurbe/spatial-organization-patterns-related-to-magdalenian-cave-art/tree/e10b9473b10538f892b0bead144e582e63530cfc",
        ("Table_GUs.xlsx",),
    ),
    "beast_rock_art": (
        "panel_motif_count",
        "https://doi.org/10.7910/DVN/FYQ2F4",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("BEAST.xlsx",),
    ),
    "kokentau_shelters": (
        "rock_art_surface",
        "https://doi.org/10.5281/zenodo.18665683",
        "https://creativecommons.org/licenses/by/4.0/",
        ("Kokentau_Attributes.xlsx", "Kokentau_Attributes.geojson"),
    ),
    "kuuku_iyu": (
        "individual_motif",
        "https://doi.org/10.5281/zenodo.15694058",
        "https://zenodo.org/records/12730323",
        ("Marshall2018v03.csv",),
    ),
    "wadi_al_ajal": (
        "rock_art_surface",
        "https://doi.org/10.7488/ds/2609",
        "https://datashare.ed.ac.uk/items/c975d85d-ed74-4567-a4e0-7f7ac03a2098",
        ("7_DATABASE_FINAL_2019.xlsx",),
    ),
    "wadi_al_ajal_motifs": (
        "individual_motif",
        "https://doi.org/10.7488/ds/2609",
        "https://datashare.ed.ac.uk/items/c975d85d-ed74-4567-a4e0-7f7ac03a2098",
        ("motifs.jsonl",),
    ),
    "musayqira_andreae": (
        "individual_motif",
        "https://onlinelibrary.wiley.com/doi/full/10.1111/aae.12191",
        "https://creativecommons.org/licenses/by-nc-nd/4.0/",
        ("motifs.csv",),
    ),
    "kilwa_sakaka_andreae": (
        "individual_motif",
        "https://onlinelibrary.wiley.com/doi/10.1111/aae.12167",
        "https://creativecommons.org/licenses/by/4.0/",
        ("motifs.csv",),
    ),
    "owens_rose_andreae": (
        "individual_motif",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC7405993/",
        "https://creativecommons.org/licenses/by/4.0/",
        ("motifs.csv",),
    ),
    "scrap": (
        "panel_motif_count",
        "https://doi.org/10.1186/s40494-024-01183-8",
        "https://www.nature.com/articles/s40494-024-01183-8",
        ("MCA_Motifs_Data.csv",),
    ),
    "awunbarna": (
        "individual_motif",
        "https://doi.org/10.1080/03122417.2024.2397899",
        "https://digital.library.adelaide.edu.au/items/004c9970-12db-4579-a7f5-21752a773e81",
        ("table1.csv",),
    ),
    "rupe_magna": (
        "individual_motif",
        "https://doi.org/10.5281/zenodo.21300390",
        "https://zenodo.org/records/21300390",
        ("record.json",),
    ),
    "irish_nms": (
        "rock_art_surface",
        "https://heritagedata.maps.arcgis.com/sharing/rest/content/items/c1723d27615347f5aae767c65489de62/data",
        "https://creativecommons.org/licenses/by/4.0/",
        ("irish_nms_prehistoric_rock_art.csv",),
    ),
    "rings_in_the_rock": (
        "rock_art_surface",
        "https://doi.org/10.5281/zenodo.24136769",
        "https://creativecommons.org/licenses/by/4.0/",
        ("carved_rocks.csv",),
    ),
    "lower_amur": (
        "rock_art_surface",
        "https://aurockart.ru/catalog/",
        "https://aurockart.ru/project/",
        ("surface-inventory.json",),
    ),
    "seradina_r12": (
        "panel_motif_count",
        "https://doi.org/10.6084/m9.figshare.7195055",
        "https://creativecommons.org/licenses/by/4.0/",
        ("CatalogoSintetico_ver_online.xlsx",),
    ),
    "unesco_iberian_sites": (
        "rock_art_site",
        "https://doi.org/10.5281/zenodo.10641626 ; https://doi.org/10.5281/zenodo.10641663",
        "https://creativecommons.org/licenses/by/4.0/",
        ("Rock_Art_of_the_Mediterranean_Basin_on_the_Iberian_Peninsula.gpkg", "Prehistoric_Rock_Art_Sites_in_the_Coa_Valley_and_Siega_Verde.gpkg"),
    ),
    "sicg_iphan_rupestre": (
        "rock_art_site",
        "https://geoserver.iphan.gov.br/geoserver/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=SICG:sitios",
        "https://www.gov.br/iphan/pt-br/acesso-a-informacao/dados-abertos",
        ("sitios_rupestre.json",),
    ),
    "lindosa": (
        "rock_art_surface",
        "https://doi.org/10.5281/zenodo.22279475",
        "https://creativecommons.org/licenses/by/4.0/",
        ("Tables.zip",),
    ),
    "askeladden_bergkunst": (
        "rock_art_site",
        "https://api.ra.no/LokaliteterEnkeltminnerOgSikringssoner/collections/enkeltminner",
        "https://data.norge.no/nlod",
        ("page1.json", "page2.json", "page3.json", "page4.json", "page5.json", "kodeliste_enkeltminneart.json", "kodeliste_kulturminnekategori.json"),
    ),
    "askeladden_cup_motifs": (
        "individual_motif",
        "https://api.ra.no/LokaliteterEnkeltminnerOgSikringssoner/collections/enkeltminner",
        "https://data.norge.no/nlod",
        ("motifs.jsonl",),
    ),
    "askeladden_figure_motifs": (
        "individual_motif",
        "https://api.ra.no/LokaliteterEnkeltminnerOgSikringssoner/collections/enkeltminner",
        "https://data.norge.no/nlod",
        ("motifs.jsonl",),
    ),
    "museovirasto_kalliotaide": (
        "rock_art_site",
        "https://mverkkodatashare.blob.core.windows.net/share/tutkija.zip",
        "https://creativecommons.org/licenses/by/4.0/",
        ("tutkija.zip",),
    ),
    "kmr_rock_art_se": (
        "rock_art_site",
        "https://inspire-raa.metria.se/geoserver/Kulturhistoriska_lamningar/wfs",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("kmr_rockart_part1.json", "kmr_rockart_part2.json", "kmr_rockart_part3.json", "kmr_rockart_part4.json", "kmr_rockart_part5.json"),
    ),
    "kmr_ostergotland_motifs": (
        "individual_motif",
        "https://pub.raa.se/nedladdning/datauttag/lamningar_v1/lan/",
        "https://www.raa.se/hitta-information/oppna-data/riksantikvarieambetets-oppna-data/",
        ("motifs.jsonl", "register-excerpts.jsonl"),
    ),
    "kmr_uppsala_motifs": (
        "individual_motif",
        "https://pub.raa.se/nedladdning/datauttag/lamningar_v1/lan/l%c3%a4mningar_l%c3%a4n_uppsala.gpkg",
        "https://www.raa.se/hitta-information/oppna-data/riksantikvarieambetets-oppna-data/",
        ("motifs.jsonl", "register-excerpts.jsonl"),
    ),
    "kmr_sodermanland_motifs": (
        "individual_motif",
        "https://pub.raa.se/nedladdning/datauttag/lamningar_v1/lan/l%c3%a4mningar_l%c3%a4n_s%c3%b6dermanland.gpkg",
        "https://www.raa.se/hitta-information/oppna-data/riksantikvarieambetets-oppna-data/",
        ("motifs.jsonl", "register-excerpts.jsonl"),
    ),
    "kmr_vastmanland_motifs": (
        "individual_motif",
        "https://pub.raa.se/nedladdning/datauttag/lamningar_v1/lan/l%c3%a4mningar_l%c3%a4n_v%c3%a4stmanland.gpkg",
        "https://www.raa.se/hitta-information/oppna-data/riksantikvarieambetets-oppna-data/",
        ("motifs.jsonl", "register-excerpts.jsonl"),
    ),
    "kmr_sweden_motifs": (
        "individual_motif",
        "https://pub.raa.se/nedladdning/datauttag/lamningar_v1/l%C3%A4mningar_sverige.gpkg",
        "https://www.raa.se/hitta-information/oppna-data/riksantikvarieambetets-oppna-data/",
        ("motifs.jsonl", "register-excerpts.jsonl"),
    ),
    "kmr_sweden_non_cup_motifs": (
        "individual_motif",
        "https://pub.raa.se/nedladdning/datauttag/lamningar_v1/l%C3%A4mningar_sverige.gpkg",
        "https://www.raa.se/hitta-information/oppna-data/riksantikvarieambetets-oppna-data/",
        ("motifs.jsonl", "register-excerpts.jsonl"),
    ),
    "kmr_sweden_written_cup_motifs": (
        "individual_motif",
        "https://pub.raa.se/nedladdning/datauttag/lamningar_v1/l%C3%A4mningar_sverige.gpkg",
        "https://www.raa.se/hitta-information/oppna-data/riksantikvarieambetets-oppna-data/",
        ("motifs.jsonl", "register-excerpts.jsonl"),
    ),
    "kmr_sweden_specialist_motifs": (
        "individual_motif",
        "https://pub.raa.se/nedladdning/datauttag/lamningar_v1/l%C3%A4mningar_sverige.gpkg",
        "https://www.raa.se/hitta-information/oppna-data/riksantikvarieambetets-oppna-data/",
        ("motifs.jsonl", "register-excerpts.jsonl"),
    ),
    "ff_rock_art_dk": (
        "rock_art_site",
        "https://www.kulturarv.dk/ffgeoserver/public/wfs",
        "https://slks.dk/omraader/kulturarv/databaserne/rettigheder-til-data/",
        ("ff_punkt_fredet_rockart.json", "ff_punkt_ikkefredet_rockart.json", "ff_punkt_marin_rockart.json", "ff_areal_alle_rockart.json"),
    ),
    "raraa_vermelhosa_sites": (
        "rock_art_site",
        "https://doi.org/10.34622/datarepositorium/CQ42YJ",
        "https://doi.org/10.34622/datarepositorium/CQ42YJ",
        ("siteV1_1.rdf",),
    ),
    "raraa_vermelhosa_outcrops": (
        "rock_art_rock",
        "https://doi.org/10.34622/datarepositorium/CQ42YJ",
        "https://doi.org/10.34622/datarepositorium/CQ42YJ",
        ("outcropV2_1.rdf", "siteV1_1.rdf", "sceneV2_1.rdf", "motifV2_1.rdf"),
    ),
    "raraa_vermelhosa_scenes": (
        "rock_art_scene",
        "https://doi.org/10.34622/datarepositorium/CQ42YJ",
        "https://doi.org/10.34622/datarepositorium/CQ42YJ",
        ("sceneV2_1.rdf", "outcropV2_1.rdf", "motifV2_1.rdf"),
    ),
    "pleistocene_rock_art": (
        "rock_art_site",
        "https://doi.org/10.5281/zenodo.18912270",
        "https://zenodo.org/records/18912270",
        ("Rock_Art.gpkg", "Possible_Rock_Art.gpkg"),
    ),
    "khatm_al_melaha": (
        "rock_art_surface",
        "https://zenodo.org/api/records?q=(%22Khatm+Al+Melaha%22+OR+%22Khatm+al+Melaha%22)+AND+%22Petroglyph%22&type=dataset",
        "https://zenodo.org/",
        ("records.json",),
    ),
}
if repeated_sources := numbered_surveys.SOURCES.keys() & SOURCES.keys():
    raise ValueError(f"Duplicate source observation IDs: {', '.join(sorted(repeated_sources))}")
SOURCES = {**numbered_surveys.SOURCES, **SOURCES}

SCHEMA = """
CREATE TABLE external_sources (
    source_id TEXT PRIMARY KEY NOT NULL,
    record_kind TEXT NOT NULL CHECK(record_kind IN (
        'individual_motif','panel_motif_count','rock_art_surface','rock_art_scene','rock_art_rock','rock_art_site','rock_art_zone','rock_art_document','site_motif_presence'
    )),
    source_url TEXT NOT NULL,
    terms_url TEXT NOT NULL,
    input_sha256 TEXT NOT NULL
);
CREATE TABLE source_observations (
    source_id TEXT NOT NULL REFERENCES external_sources(source_id),
    record_id TEXT NOT NULL,
    record_code TEXT NOT NULL,
    parent_id TEXT NOT NULL,
    identity_status TEXT NOT NULL CHECK(identity_status IN ('unique','conflict')),
    reported_count INTEGER CHECK(reported_count > 0),
    attributes TEXT NOT NULL,
    PRIMARY KEY(source_id, record_id, record_code, parent_id, attributes)
);
CREATE INDEX source_observations_code ON source_observations(source_id, record_code);
CREATE INDEX source_observations_parent ON source_observations(source_id, parent_id);
"""


def inputs(archive):
    base = archive / "metadata/source-observations"
    yield from britain.inventories()
    yield from bohuslan.inventories()
    yield from ireland.inventories()
    yield from sweden.inventories()
    for source_id, (_, _, _, names) in SOURCES.items():
        if source_id in bohuslan.SOURCES or source_id in ireland.SOURCES or source_id in sweden.SOURCES:
            continue
        if source_id in britain.SOURCES:
            if source_id == britain.ERA:
                paths = [base / 'era' / name for name in names]
                if all(path.is_file() for path in paths):
                    yield source_id, {path.name: path.read_bytes() for path in paths}
            continue
        if source_id in numbered_surveys.SOURCES:
            yield source_id, numbered_surveys.inventory(source_id)
            continue
        if source_id in {"cova_dones", "simanya_gran_2024", "orinoco_riris_2024", "lower_pecos_steelman_2025",
                         "cardiel_strobel_guichon_2018", "twyfelfontein_kinahan_2005"}:
            directory = Path(__file__).with_name("source-inventories")
            yield source_id, {name: (directory / name).read_bytes().replace(b"\r\n", b"\n") for name in names}
            continue
        if source_id == rock_island.SOURCE:
            yield source_id, {rock_island.SNAPSHOT: rock_island.inventory()}
            continue
        if source_id == sulawesi.SOURCE:
            yield source_id, {sulawesi.SNAPSHOT: sulawesi.inventory()}
            continue
        if source_id == "kvennavika_mantere_2026":
            path = Path(__file__).with_name("source-inventories") / names[0]
            yield source_id, {path.name: path.read_bytes().replace(b"\r\n", b"\n")}
            continue
        directory = nordbornholm.SOURCE_ID if source_id in {nordbornholm.PANEL_SOURCE, nordbornholm.H37_SOURCE} else source_id
        if source_id == "pictish_class_ii_sproat":
            directory = "pictish_class_i_sproat"
        paths = [base / directory / name for name in names]
        if source_id in RARAA_OUTLINE_SOURCES and paths[0].is_file():
            listed = {row["filename"] for row in json.loads(paths[0].read_bytes())["records"]}
            if not listed or listed - set(names[1:]):
                raise ValueError(f"Invalid RARAA sheet inventory: {source_id}")
            paths = [paths[0], *(path for path in paths[1:] if path.name in listed)]
            outlines = base / source_id / "outlines.json"
            if outlines.is_file():
                paths.append(outlines)
        if source_id == "wadi_al_ajal_motifs" and paths[0].is_file():
            paths.append(base / "wadi_al_ajal" / "7_DATABASE_FINAL_2019.xlsx")
        if source_id in {"askeladden_cup_motifs", "askeladden_figure_motifs"} and paths[0].is_file():
            paths.extend(base / "askeladden_bergkunst" / name for name in ASKELADDEN_PAGES)
        measured = base / source_id / "measurements.csv"
        if source_id == "bohuslan_report_16" and measured.is_file():
            paths.append(measured)
        drawings = base / source_id / "source-drawings.zip"
        if source_id == "wadi_al_ajal" and drawings.is_file():
            paths.append(drawings)
        zone_links = base / source_id / "rock-zone-links.jsonl"
        if source_id == "hirada_rocks" and zone_links.is_file():
            paths.append(zone_links)
        if any(path.is_file() for path in paths):
            yield source_id, {path.name: path.read_bytes() for path in paths}


def fingerprint(sources, *, include_registrations=False):
    checksums = {
        source: {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
        for source, files in sources.items()
    }
    if include_registrations:
        for source in sources.keys() & numbered_surveys.REGISTRATION_CHECKSUMS.keys():
            name, checksum = numbered_surveys.REGISTRATION_CHECKSUMS[source]
            checksums[source][name] = checksum
    return checksums


def canonical(attributes):
    return json.dumps(attributes, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def hirada(files):
    entries = set()
    for row in json.loads(files["motifs.json"]):
        record_id = str(UUID(row["id"]))
        code = row["motif_code"].strip()
        parent_id = str(UUID(row["surface_id"]))
        if not re.match(r"^[A-Z]{3}-.+(?:-|\.)Mo\d+", code):
            raise ValueError(f"Invalid HiRADa motif code: {code!r}")
        keys = (
            "scene_id", "height", "width", "motif_size_id", "motif_direction_id", "motif_drawing_id",
            "production_technique_id", "uncertain_technique", "patina_id", "motif_category_id",
            "uncertain_category", "motif_identification_id", "uncertain_motif", "number_in_group",
            "motif_style_id", "uncertain_style", "period_id", "uncertain_period",
        )
        attributes = {key: None if row[key] == -999 else row[key] for key in keys}
        if attributes["scene_id"] is not None:
            attributes["scene_id"] = str(UUID(attributes["scene_id"]))
        entries.add((record_id, code, parent_id, canonical(attributes)))
    if not entries:
        raise ValueError("Empty HiRADa motif response")
    ids = Counter(row[0] for row in entries)
    codes = Counter(row[1] for row in entries)
    for record_id, code, parent_id, attributes in sorted(entries):
        yield record_id, code, parent_id, "unique" if ids[record_id] == codes[code] == 1 else "conflict", None, attributes


def hirada_surfaces(files):
    seen_ids, seen_codes = set(), set()
    for line in files["surfaces.jsonl"].splitlines():
        row = json.loads(line)
        record_id = str(UUID(row["record_id"]))
        code = row["observed_surface_code_prefix"]
        accepted, conflicts = row["accepted_motif_links"], row["conflicting_motif_links"]
        if (record_id in seen_ids or code in seen_codes or not re.fullmatch(r"[A-Z]{3}-.+[-.]Su[0-9]+", code)
                or row["source_id"] != "hirada" or row["record_kind"] != "rock_art_surface"
                or type(accepted) is not int or type(conflicts) is not int
                or accepted < 0 or conflicts < 0 or accepted + conflicts == 0):
            raise ValueError(f"Invalid or repeated HiRADa surface identity: {record_id!r}")
        seen_ids.add(record_id)
        seen_codes.add(code)
        attributes = {"motif_source_id": "hirada", "code_provenance": "observed_motif_code_prefix",
                      "accepted_motif_links": accepted, "conflicting_motif_links": conflicts}
        yield record_id, code, "hirada", "unique", None, canonical(attributes)
    if not seen_ids:
        raise ValueError("Empty HiRADa surface inventory")


def verify_hirada_surface_links(db):
    pattern = re.compile(r"([A-Z]{3}-.+[-.]Su[0-9]+)[-.]Mo[0-9]+.*")
    motif_links = Counter()
    for identifier, code, status in db.execute(
        "SELECT parent_id,record_code,identity_status FROM source_observations WHERE source_id='hirada'"
    ):
        prefix = pattern.fullmatch(code)
        if not prefix:
            raise ValueError(f"HiRADa motif code has no surface prefix: {code!r}")
        motif_links[identifier, prefix[1], status] += 1
    surface_links = {}
    for identifier, prefix, attributes in db.execute(
        "SELECT record_id,record_code,attributes FROM source_observations WHERE source_id='hirada_surfaces'"
    ):
        values = json.loads(attributes)
        for status, field in (("unique", "accepted_motif_links"), ("conflict", "conflicting_motif_links")):
            if values[field]:
                surface_links[identifier, prefix, status] = values[field]
    if motif_links != surface_links:
        raise ValueError("HiRADa surface snapshot differs from the motif parent links")


def hirada_scenes(files):
    for line in files["scenes.jsonl"].splitlines():
        row = json.loads(line)
        record_id = str(UUID(row["record_id"]))
        surface = str(UUID(row["parent_surface_id"]))
        if row["source_id"] != "hirada" or row["record_kind"] != "rock_art_scene" or type(row["motif_link_count"]) is not int:
            raise ValueError(f"Invalid HiRADa scene identity: {record_id}")
        attributes = {key: row[key] for key in ("observed_rock_code_prefix", "motif_link_count")}
        yield record_id, record_id, surface, "unique", None, canonical(attributes)


def hirada_rocks(files):
    links = {}
    for line in files.get("rock-zone-links.jsonl", b"").splitlines():
        row = json.loads(line)
        prefix = row["observed_rock_code_prefix"]
        if prefix in links:
            raise ValueError(f"Repeated HiRADa rock-zone link: {prefix}")
        links[prefix] = str(UUID(row["zone_id"]))
    if "rock-zone-links.jsonl" in files and not links:
        raise ValueError("Empty HiRADa rock-zone crosswalk")
    for line in files["rocks.jsonl"].splitlines():
        row = json.loads(line)
        code = row["observed_rock_code_prefix"]
        if row["source_id"] != "hirada" or row["record_kind"] != "rock_art_rock" or not isinstance(row["child_surface_ids"], list):
            raise ValueError(f"Invalid HiRADa rock identity: {code}")
        attributes = {"child_surface_ids": row["child_surface_ids"], "code_provenance": "observed_motif_code_prefix"}
        yield code, code, links.pop(code, "hirada"), "unique", None, canonical(attributes)
    if links:
        raise ValueError("HiRADa rock-zone crosswalk includes unknown rock codes")


def hirada_sites(files):
    seen = set()
    for line in files["sites.jsonl"].splitlines():
        row = json.loads(line)
        code, region = row["record_code"], row["region_code"]
        if (not code.startswith(region + "-") or code in seen or row["record_kind"] != "rock_art_site"
                or row["map_class"] not in (1, 2, 3) or row["source_url"] != f"https://www.hirada.org/sites/{code}"):
            raise ValueError(f"Invalid or repeated HiRADa site: {code}")
        seen.add(code)
        yield code, code, region, "unique", None, canonical({
            "site_name": row["site_name"], "map_class": row["map_class"], "source_url": row["source_url"],
        })


def hirada_zones(files):
    identifiers, codes = set(), set()
    for line in files["zones.jsonl"].splitlines():
        row = json.loads(line)
        record_id = str(UUID(row["record_id"]))
        code, site = row["record_code"], row["site_code"]
        if (not re.fullmatch(re.escape(site) + r"[-.]Zo[0-9]+", code)
                or record_id in identifiers or code in codes or row["record_kind"] != "rock_art_zone"
                or row["source_url"] != f"https://www.hirada.org/sites/{site}"):
            raise ValueError(f"Invalid or repeated HiRADa zone: {code}")
        identifiers.add(record_id)
        codes.add(code)
        yield record_id, code, site, "unique", None, canonical({
            "zone_name": row["zone_name"], "source_url": row["source_url"],
        })


def verify_hirada_site_zone_links(db):
    sites = {row[0] for row in db.execute("SELECT record_id FROM source_observations WHERE source_id='hirada_sites'")}
    zones = {}
    for record_id, code, site in db.execute(
        "SELECT record_id,record_code,parent_id FROM source_observations WHERE source_id='hirada_zones'"
    ):
        if site not in sites:
            raise ValueError(f"HiRADa zone has an unknown parent site: {code}")
        zones[code] = record_id
    rocks = db.execute("SELECT record_code,parent_id FROM source_observations WHERE source_id='hirada_rocks'").fetchall()
    if not rocks or any(zones.get(re.split(r"[-.]Ro", rock)[0]) != zone for rock, zone in rocks):
        raise ValueError("HiRADa rock-zone links differ from the publisher zone codes")


def verify_hirada_hierarchy(db):
    code_pattern = re.compile(r"([A-Z]{3}-.+?[-.]Ro[0-9]+)[-.]Su[0-9]+[-.]Mo[0-9]+.*")
    surfaces, rocks, scenes = {}, {}, Counter()
    for surface, code, attributes in db.execute(
        "SELECT parent_id,record_code,attributes FROM source_observations WHERE source_id='hirada'"
    ):
        match = code_pattern.fullmatch(code)
        if not match or surfaces.setdefault(surface, match[1]) != match[1]:
            raise ValueError(f"HiRADa surface has conflicting or missing rock evidence: {surface}")
        rock = match[1]
        rocks.setdefault(rock, set()).add(surface)
        scene = json.loads(attributes)["scene_id"]
        if scene is not None:
            scenes[scene, surface, rock] += 1
    expected_scenes = {(scene, surface, rock, count) for (scene, surface, rock), count in scenes.items()}
    expected_rocks = {(rock, tuple(sorted(children))) for rock, children in rocks.items()}
    actual_scenes = []
    for scene, surface, attributes in db.execute(
        "SELECT record_id,parent_id,attributes FROM source_observations WHERE source_id='hirada_scenes'"
    ):
        values = json.loads(attributes)
        actual_scenes.append((scene, surface, values["observed_rock_code_prefix"], values["motif_link_count"]))
    actual_rocks = [(rock, tuple(json.loads(attributes)["child_surface_ids"]))
                    for rock, attributes in db.execute(
                        "SELECT record_id,attributes FROM source_observations WHERE source_id='hirada_rocks'")]
    surface_ids = {row[0] for row in db.execute(
        "SELECT record_id FROM source_observations WHERE source_id='hirada_surfaces'")}
    if (not expected_scenes or surface_ids != surfaces.keys()
            or len({row[0] for row in actual_scenes}) != len(actual_scenes)
            or set(actual_scenes) != expected_scenes or set(actual_rocks) != expected_rocks):
        raise ValueError("HiRADa scene or rock snapshot differs from the motif hierarchy")


def csv_rows(data, delimiter=",", legacy_encoding="cp1252"):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode(legacy_encoding)
    return csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)


def bohuslan_report_16(files):
    measurements = {}
    if "measurements.csv" in files:
        if hashlib.sha256(files["measurements.csv"]).hexdigest() != "51f2dd06815fb820185fea0d6c9e877409c87f35f42486d5d0acbb686386b17f":
            raise ValueError("Bohuslän measurements differ from the reviewed transcription")
        measurements = {row["kmr_lamning_id"]: row for row in csv_rows(files["measurements.csv"])}
    seen = set()
    for row in csv_rows(files["panels.csv"]):
        kmr = row["kmr_lamning_id"]
        count, page = int(row["cup_marks_reported"]), int(row["report_printed_page"])
        if (not re.fullmatch(r"L[0-9]{4}:[0-9]+", kmr) or kmr in seen or count <= 0 or page <= 0
                or row["report_url"] != SOURCES["bohuslan_report_16"][1]):
            raise ValueError(f"Invalid Bohuslän cupmark observation: {kmr}")
        seen.add(kmr)
        parent = f"raa:{kmr}"
        attributes = {"motif_type": "cupmark", "report_printed_page": page, "report_url": row["report_url"],
                      "report_sha256": "185d0d8a59b8340b2fa71e532e48d10300af5a194bc037fe5d63089f2a774e7b"}
        if "measurements.csv" in files:
            measured = measurements.pop(kmr)
            if any(measured[key] != row[key] for key in row) or measured["catalogue_site_uid"] != parent:
                raise ValueError(f"Bohuslän source tables disagree for {kmr}")
            for key in ("carved_area_length_m", "carved_area_width_m", "cup_diameter_min_cm", "cup_diameter_max_cm",
                        "cup_depth_min_cm", "cup_depth_max_cm"):
                attributes[key] = float(measured[key])
            for key in ("sweref_99_tm_northing_m", "sweref_99_tm_easting_m"):
                attributes[key] = int(measured[key])
            for key in ("raa_id", "locality", "national_registry_url", "other_reported_figures", "observation_note"):
                attributes[key] = measured[key] or None
        yield f"{kmr}:cupmarks", kmr, parent, "unique", count, canonical(attributes)
    if not seen or measurements:
        raise ValueError("Incomplete Bohuslän panel transcription")


def era(files):
    panels = {row["PANEL_ID"]: row for row in csv_rows(files["ERA_PANELS.csv"])}
    types = {row["MOTIF_TYPE_ID"]: row["NAME"] for row in csv_rows(files["ERA_MOTIF_TYPES.csv"])}
    declared = set()
    for row in csv_rows(files["ERA_MOTIFS.csv"]):
        panel_id, type_id = row["PANEL_ID"], row["MOTIF_TYPE_ID"]
        panel = panels[panel_id]
        if type_id not in types:
            raise ValueError(f"Unknown ERA motif type: {type_id}")
        if panel["IS_PUBLIC"] != "1" or not row["VALUE"].strip():
            continue
        count = int(row["VALUE"])
        if count <= 0:
            continue
        record_id = f"{panel_id}:{type_id}"
        parent_id = panel["ERA_ID"].strip()
        code = f"{parent_id}:{type_id}"
        if not parent_id or code in declared:
            raise ValueError(f"Ambiguous ERA panel and motif type: {code}")
        declared.add(code)
        yield record_id, code, parent_id, "unique", count, canonical({
            "panel_id": panel_id,
            "panel_version": panel["VERSION"],
            "motif_type_id": type_id,
            "motif_type": types[type_id],
        })
    if not declared:
        raise ValueError("No public positive ERA motif counts")


def era_panels(files):
    panels = {}
    for _, _, parent, _, _, attributes in era(files):
        record = json.loads(attributes)
        code = record['panel_id']
        if panels.setdefault(parent, code) != code:
            raise ValueError(f'Inconsistent public ERA versions: {parent}')
    for parent, code in sorted(panels.items()):
        yield parent, code, '', 'unique', None, canonical({'country': 'GB', 'nation': 'England'})


def moyano(files):
    ns = "{http://www.w3.org/2000/svg}"
    panels, seen = {}, set()
    with ZipFile(io.BytesIO(files["vector-snapshot.zip"])) as snapshot:
        manifest = json.loads(snapshot.read("manifest.json"))
        if manifest["doi"] != "10.5281/zenodo.22644490" or manifest["commercial_ok"] != 0:
            raise ValueError("Unexpected Moyano source or reuse terms")
        source_digests = manifest["source_file_sha256"]
        if not source_digests or any(not re.fullmatch("[0-9a-f]{64}", v) for v in source_digests.values()):
            raise ValueError("Missing Moyano source file checksums")
        for panel in manifest["panels"]:
            key = panel["panel_id"]
            data = snapshot.read(panel["svg_path"])
            root = ET.fromstring(data)
            box = [float(value) for value in panel["view_box"].split()]
            paths = list(root.iter(ns + "path"))
            by_id = {path.attrib["id"]: path for path in paths}
            if (key in panels or hashlib.sha256(data).hexdigest() != panel["svg_sha256"]
                    or root.tag != ns + "svg" or root.get("data-panel-id") != key
                    or root.get("viewBox") != panel["view_box"] or panel["orientation"] != "north-up"
                    or len(box) != 4 or not all(math.isfinite(value) for value in box)
                    or min(box[2:]) <= 0 or any(node.get("transform") for node in root.iter())
                    or len(by_id) != len(paths) or len(paths) != panel["figure_count"]):
                raise ValueError(f"Invalid Moyano vector panel: {key}")
            panels[key] = (panel, box, by_id)
        for row in manifest["figures"]:
            record_id, parent_id = row["digarvid"], row["lamningsnr"]
            panel, (x, y, width, height), paths = panels[parent_id]
            path = paths.pop(row["panel_path_id"])
            geometry = path.attrib["d"]
            digest = hashlib.sha256(geometry.encode()).hexdigest()
            x0, y0, x1, y1 = path_geometry(geometry)["bounds"]
            if (record_id in seen or path.get("data-digarvid") != record_id or digest != row["panel_path_sha256"]
                    or path.get("fill-rule") != row["fill_rule"] or row["panel_svg_path"] != panel["svg_path"]
                    or not (x - .001 <= x0 < x1 <= x + width + .001 and y - .001 <= y0 < y1 <= y + height + .001)):
                raise ValueError(f"Invalid Moyano motif geometry: {record_id}")
            seen.add(record_id)
            attributes = {key: row[key] for key in (
                "source_dataset", "geometry_origin", "motif_family", "motif_class", "moyano_type",
                "moyano_subtype", "phase", "date_from_year", "date_to_year", "fill_rule", "site_uid",
            )}
            attributes.update(geometry_d=geometry, geometry_sha256=digest, panel_svg_sha256=panel["svg_sha256"],
                              view_box_mm=panel["view_box"], orientation=panel["orientation"],
                              archived_figures_on_panel=panel["existing_catalog_figure_count"])
            yield record_id, record_id, parent_id, "unique", None, canonical(attributes)
        if not seen or any(paths for _, _, paths in panels.values()):
            raise ValueError("Moyano motif manifest does not cover every panel path")


def raraa(files):
    seen = set()
    for row in csv_rows(files["motifs.csv"], delimiter=";", legacy_encoding="cp850"):
        record_id = row["n_inventario_mot"].strip()
        if not re.fullmatch(r"(?:VRM003|MJ001)-\d+", record_id) or record_id in seen:
            raise ValueError(f"Invalid or repeated RARAA inventory ID: {record_id!r}")
        seen.add(record_id)
        keys = ("estilo", "tecnica", "patine", "grupo", "tipo", "sub_tipo", "motivo_figura")
        attributes = {key: row[key].strip() or None for key in keys}
        yield record_id, record_id, record_id.split("-")[0], "unique", None, canonical(attributes)
    if not seen:
        raise ValueError("Empty RARAA motif inventory")


def raraa_meijapao_xml(files):
    selected = {"MJ001-018", "MJ002-001", "MJ002-002", "MJ003-001", "MJ003-002", "MJ003-003"}
    parents = {}
    parent_keys = ("id_mon", "id_ed", "id_material")
    for rock in ET.fromstring(files["afloramento.xml"]).findall("RECORD"):
        key = tuple(rock.attrib[field] for field in parent_keys)
        if key in parents:
            raise ValueError(f"Repeated RARAA outcrop key: {key}")
        parents[key] = rock.attrib["n_inventario"].strip()
    seen = set()
    for motif in ET.fromstring(files["motivo.xml"]).findall("RECORD"):
        row = motif.attrib
        record_id = row["n_inventario_mot"].strip()
        if record_id not in selected:
            continue
        parent = parents[tuple(row[field] for field in parent_keys)]
        if record_id in seen or parent != record_id.split("-")[0]:
            raise ValueError(f"Repeated or mislinked RARAA motif: {record_id}")
        seen.add(record_id)
        fields = ("id_motivo", "descricao", "cronologia", "estilo", "tecnica", "patine",
                  "grupo", "tipo", "sub_tipo", "motivo_figura")
        attributes = {field: None if row[field].strip() in ("", "NULL") else row[field].strip() for field in fields}
        yield record_id, record_id, parent, "unique", None, canonical(attributes)
    if seen != selected:
        raise ValueError(f"Missing RARAA inventory IDs: {sorted(selected - seen)}")


def raraa_jose_esteves_8(files):
    return raraa_rock_sheets(files, "VZE008", range(1, 22))


def raraa_jose_esteves_19(files):
    numbers = [i for i in range(1, 65) if i not in (22, 38, 56, 58)]
    return raraa_rock_sheets(files, "VZE019", numbers, ("VZE019-023", "VZE019-023", "VZE019-030"))


def raraa_rock_sheets(files, outcrop, numbers=None, repeated=()):
    available = set(files) - {"sheets.json", "outlines.json"}
    rows = json.loads(files["sheets.json"])["records"]
    outlines = {}
    for outline in json.loads(files.get("outlines.json", b"[]")):
        record_id = outline["id"]
        if record_id in outlines:
            raise ValueError(f"Repeated RARAA outline: {record_id}")
        outlines[record_id] = outline
    if numbers is None:
        expected = Counter(row["inventory_id"] for row in rows)
        repeated = {record for record, count in expected.items() if count > 1}
    else:
        expected = Counter(f"{outcrop}-{n:03d}" for n in numbers)
        expected.update(repeated)
    accessions = set()
    for row in rows:
        record_id, name, file_id = row["inventory_id"], row["filename"], row["dataverse_file_id"]
        if (expected[record_id] <= 0 or row["outcrop_id"] != outcrop or name not in available or file_id in accessions
                or not re.fullmatch(rf"{outcrop}-[0-9]{{3}}", record_id)
                or row["download_url"] != f"https://datarepositorium.uminho.pt/api/access/datafile/{file_id}"
                or hashlib.sha256(files[name]).hexdigest() != row["sha256"]):
            raise ValueError(f"Invalid RARAA inventory sheet: {record_id}")
        expected[record_id] -= 1
        accessions.add(file_id)
        available.remove(name)
        attributes = {key: row[key] for key in ("dataverse_file_id", "filename", "sha256", "download_url")}
        attributes.update(grupo=row["group"], tipo=row["type"], sub_tipo=row["subtype"], descricao=row["description"])
        status = "conflict" if record_id in repeated else "unique"
        if record_id in outlines:
            outline = outlines.pop(record_id)
            x0, y0, x1, y1 = path_geometry(outline["path_d"])["bounds"]
            if (status != "unique" or outline["source_sha256"] != row["sha256"]
                    or hashlib.sha256(outline["path_d"].encode()).hexdigest() != outline["path_sha256"]
                    or not re.fullmatch(r"[0-9a-f]{64}", outline["figma_svg_sha256"])
                    or not re.fullmatch(r"[0-9]+:[0-9]+", outline["figma_node_id"])
                    or type(outline["width_px"]) is not int or type(outline["height_px"]) is not int
                    or not (0 <= x0 < x1 <= outline["width_px"] and 0 <= y0 < y1 <= outline["height_px"])):
                raise ValueError(f"Invalid RARAA outline: {record_id}")
            attributes["outline"] = outline
        yield record_id, record_id, row["outcrop_id"], status, None, canonical(attributes)
    if available or outlines or any(expected.values()):
        raise ValueError(f"Incomplete RARAA inventory for {outcrop}")


def kuuku_iyu(files):
    seen, source_ids = set(), set()
    for row in csv_rows(files["Marshall2018v03.csv"]):
        record_id, site, panel, source_id = (row[k].strip() for k in ("MotifID", "Site", "Panel", "ID"))
        parent_id = f"{site}-{panel}"
        if (not site or not panel or not source_id.isdigit()
                or not record_id.casefold().startswith(parent_id.casefold() + "-")
                or record_id in seen or source_id in source_ids):
            raise ValueError(f"Invalid or repeated Kuuku I'yu motif ID: {record_id!r}")
        seen.add(record_id)
        source_ids.add(source_id)
        attributes = {key: row[key].strip() or None for key in (
            "GeneralTechnique", "Specific_technique", "Colour primary", "Category", "General Type",
            "Specific Type", "Contrast state", "Superimposition/Reiterative practice",
        )}
        attributes["source_row_id"] = source_id
        yield record_id, record_id, parent_id, "unique", None, canonical(attributes)
    if not seen:
        raise ValueError("Empty Kuuku I'yu motif inventory")


def xlsx_first_sheet_rows(workbook):
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with ZipFile(io.BytesIO(workbook)) as book:
        strings = ["".join(node.text or "" for node in entry.iter(ns + "t"))
                   for entry in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        rows = ET.fromstring(book.read("xl/worksheets/sheet1.xml")).iter(ns + "row")
        for row in rows:
            values = {}
            for cell in row.findall(ns + "c"):
                value = cell.findtext(ns + "v")
                if value is not None:
                    column = re.match(r"[A-Z]+", cell.attrib["r"]).group()
                    values[column] = strings[int(value)] if cell.get("t") == "s" else value
            yield row.attrib["r"], values


def finch_kimberley_motifs(files):
    data = files["motifs.json"]
    if hashlib.sha256(data).hexdigest() != "7433779f54083260a979f2067879d7acb5570b62973db828d31e9a3f23a05712":
        raise ValueError("Unexpected Finch Kimberley motif inventory checksum")
    records = json.loads(data)["records"]
    if len(records) != 16:
        raise ValueError("Incomplete Finch Kimberley motif inventory")
    seen = set()
    for row in records:
        record_id = row["motif_id"]
        prefix = row["encoded_site_prefix"]
        aliases = row.get("published_id_variants", [])
        identity = {value.replace("-", "_") for value in [record_id, *aliases]}
        if (not re.fullmatch(r"[A-Z]{2}\d+[A-Z]?_\d{2}", record_id)
                or prefix != record_id.split("_")[0] or identity != {record_id} or record_id in seen):
            raise ValueError(f"Invalid Finch Kimberley motif identity: {record_id}")
        seen.add(record_id)
        attributes = {key: row[key] for key in ("nest_sample_codes", "evidence_url", "published_id_variants",
                                               "variant_evidence_url") if key in row}
        yield record_id, record_id, prefix, "unique", None, canonical(attributes)


PASIEGA_PLAN_OCR = {
    "i": "1", "g": "9", "io": "10", "ii": "11", "[3": "13", "i5": "15",
    "i(S": "18", "3g": "39", "q5": "45", "6H": "68", "6()": "69",
}
PASIEGA_MOTIF_TERMS = {
    "horse": r"cheval",
    "deer": r"cerf|biche",
    "bison": r"bison",
    "bovid": r"bœuf|bovidé",
    "caprid": r"capridé|bouquetins?|isard|le plus à droite",
    "ungulate": r"isard ou cervidé",
    "tectiform": r"tectiforme",
    "ramified_sign": r"signe rouge très ramifié",
}


def chufin_graphic_motifs(files):
    data = files["table3.json"]
    if hashlib.sha256(data).hexdigest() != "b9f4aeb1d0688fe07c856badd49710bc15c650f3e686c9131524abad5028edb2":
        raise ValueError("Unexpected Chufín graphic-unit inventory checksum")
    inventory = json.loads(data)
    records = [row for row in inventory["records"] if row["record_kind"] == "individual_motif"]
    if len(records) != 14 or len({row["record_id"] for row in records}) != 14:
        raise ValueError("Incomplete Chufín motif inventory")
    for row in records:
        record_id, parent_id = row["record_id"], row["parent_id"]
        if parent_id != "CHU.D.I" or not re.fullmatch(r"CHU\.D\.I\.\d{2}", record_id):
            raise ValueError(f"Invalid Chufín motif identity: {record_id}")
        attributes = {key: row[key] for key in ("theme", "technique", "previously_documented")}
        attributes["source_table"] = inventory["source_table"]
        yield record_id, record_id, parent_id, "unique", None, canonical(attributes)


def twyfelfontein_kinahan_panels(files):
    data = files["twyfelfontein-kinahan-2005-panels.csv"]
    if hashlib.sha256(data).hexdigest() != "6a71522430bd5677dac586e1f428ffa4df4ba5defc5a353dc296cdc22dbf89a5":
        raise ValueError("Unexpected Twyfelfontein panel inventory")
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        panel = row["panel_id"]
        yield f"twyfelfontein:{panel}", panel, "twyfelfontein:core-area", "unique", None, canonical({
            "panel_id": panel, "source_locator": row["source_locator"],
        })


def cardiel_strobel_panels(files):
    data = files["cardiel-strobel-guichon-2018-panels.csv"]
    if hashlib.sha256(data).hexdigest() != "979f1914eafd81f8f4046bf0607e17dfa9d5687a9346122d5c7322589718ac18":
        raise ValueError("Unexpected Cardiel–Strobel panel inventory")
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        sector, site, panel = (row[key] for key in ("sector", "site", "panel"))
        parent = f"cardiel-strobel:{sector}:{site}"
        yield f"{parent}:{panel}", panel, parent, "unique", None, canonical({
            "sector": sector, "site_code": site, "panel_code": panel,
            "reported_redundancy_index": float(row["redundancy_index"]),
            "reported_type_quantity": int(row["reported_quantity"]),
            "source_locator": f"Appendix 3, p. {row['printed_page']}",
        })


def doro_nawas_ras8_o(files):
    figure, inventory = files["fig7-original.tif"], files["motifs.csv"]
    if (hashlib.sha256(figure).hexdigest() != "24bf2131c1d07c895e9dc903e4c7e148251cd34c30b0d1463737d9c771a51dd5"
            or hashlib.sha256(inventory).hexdigest() != "f8a1e267712c14da3b5be3a577e0f6802932a7b32756f39241d0bc7c1613fb79"):
        raise ValueError("Unexpected Doro! nawas plate or reviewed engraving inventory")
    for row in csv.DictReader(io.StringIO(inventory.decode("utf-8"))):
        number = row["engraving_id"]
        yield f"doro-nawas:ras8-o:{number}", number, "doro-nawas:ras8-o", "unique", None, canonical({
            "site_name": "Doro! nawas", "panel_id": "RAS 8-O", "publication_figure": 7,
            "technique": "engraving", "label_pixel": [int(row["label_x"]), int(row["label_y"])],
        })


def cova_dones(files):
    reader = csv.DictReader(io.StringIO(files["cova-dones-2023.csv"].decode("utf-8")))
    if reader.fieldnames != ["record_id", "parent_id", "motif_class", "source_url", "evidence"]:
        raise ValueError("Unexpected Cova Dones inventory fields")
    ids, locators = set(), set()
    for row in reader:
        if None in row:
            raise ValueError("Unexpected Cova Dones inventory fields")
        record, parent, classification, source_url, evidence = row.values()
        locator = (source_url, evidence)
        identity = re.fullmatch(r"cova-dones:(2023|2025):fig\d+(?:[a-z]|-\d+)", record or "")
        if (not identity or record in ids or parent != "cova-dones"
                or classification not in {"bovid", "horse", "deer", "meander"}
                or source_url != COVA_DONES_PAPERS[identity[1]] or not evidence or locator in locators):
            raise ValueError(f"Invalid or repeated Cova Dones motif: {record!r}")
        ids.add(record)
        locators.add(locator)
        yield record, record, parent, "unique", 1, canonical({
            "site_name": "Cova Dones", "motif_class": classification,
            "source_url": source_url, "evidence": evidence,
        })
    if not ids:
        raise ValueError("Empty Cova Dones inventory")


def simanya_gran_2024(files):
    data = files["simanya-gran-2024.csv"]
    if hashlib.sha256(data).hexdigest() != "81514bd4f10107cd354353b899a539e855ce9b4a00c83fdf1e7bba75ea7ad805":
        raise ValueError("Unexpected reviewed Simanya Gran inventory")
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        record = row["record_id"]
        yield record, record.split(":")[1], row["parent_id"], "unique", 1, canonical({
            "site_name": "Simanya Gran", "motif_class": row["motif_class"].replace(" ", "_"),
            "source_url": row["source_url"], "evidence": row["evidence"],
        })


def orinoco_riris_2024(files):
    data = files["orinoco-riris-2024.csv"]
    if hashlib.sha256(data).hexdigest() != "f2c5277b2babc224efa238f685dd87dba5894a86a5b473e966198723a5d2ad18":
        raise ValueError("Unexpected reviewed Orinoco inventory")
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        record = row["motif_id"]
        yield record, row["figure_item"], record.rsplit(":", 1)[0], "unique", 1, canonical({
            "site_name": row["site_name"], "motif_class": row["motif_type"], "technique": row["technique"],
            "publication_figure": int(row["publication_figure"]), "figure_item": row["figure_item"],
            "approximate_length_m": int(row["approximate_length_m"]), "source_url": row["source_url"],
        })


def lower_pecos_steelman_2025(files):
    data = files["lower-pecos-steelman-2025.csv"]
    dated = files["lower-pecos-steelman-2025-s1.csv"]
    if (hashlib.sha256(data).hexdigest() != "66956b5c20e854cf2504f4696eba612a77ef71a16045ccc94ee40ca40f78039b"
            or hashlib.sha256(dated).hexdigest() != "02363ef13e0f086584423e99e45e1edf8ec69a7a6a6283abd67575ef3ee52551"):
        raise ValueError("Unexpected reviewed Lower Pecos inventory")
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        attributes = {key: row[key] for key in ("source_locator", "analysis_id", "technique", "source_url")}
        if row["main_figure"]:
            attributes.update(main_figure=int(row["main_figure"]), main_figure_item=row["main_figure_item"])
        yield row["motif_id"], row["source_figure_id"], row["site_id"], "unique", 1, canonical(attributes)
    for row in csv.DictReader(io.StringIO(dated.decode("utf-8"))):
        attributes = {key: value for key, value in row.items() if key not in {"motif_id", "site_id", "source_figure_id"}}
        yield row["motif_id"], row["source_figure_id"], row["site_id"], "unique", 1, canonical(attributes)


def kvennavika_mantere_2026(files):
    data = files["kvennavika-mantere-2026.csv"]
    if hashlib.sha256(data).hexdigest() != "418803689490c1c284842e440946a22f6d41fe65febe8d4542cc820b0eab54d3":
        raise ValueError("Unexpected reviewed Kvennavika motif inventory")
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        number = int(row["figure_number"])
        panel = row["register_id"]
        record = f"kvennavika:fig5:{number:02}"
        yield record, record, panel, "unique", 1, canonical({
            "site_name": row["site"], "motif_class": row["motif_class"],
            "publication_figure": row["source_figure"], "figure_number": number,
        })


def rivero_2024_parietal(files):
    supplement, inventory = files["S0959774323000471sup001.docx"], files["motifs.csv"]
    if (hashlib.sha256(supplement).hexdigest() != "6af25568d2affc70c898767b83285556ef42660729a61d3230c0f67ba3760dc3"
            or hashlib.sha256(inventory).hexdigest() != "187c51cc86933f879cf784b3ebee473fbe43f348274d312a90988c0611bb7d96"):
        raise ValueError("Unexpected Rivero et al. supplement or reviewed motif inventory")
    with ZipFile(io.BytesIO(supplement)) as archive:
        document = ET.fromstring(archive.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    table = document.find("w:body/w:tbl", ns)
    source = [[" ".join("".join(t.text or "" for t in cell.findall(".//w:t", ns)).split())
               for cell in row.findall("w:tc", ns)] for row in table.findall("w:tr", ns)]
    if source[0] != ["Site", "Code", "Chronology", "Bibliography"]:
        raise ValueError("Unexpected Rivero et al. Table S1 columns")
    appearances = Counter((site, code) for site, code, _, _ in source[1:])
    for row in csv.DictReader(io.StringIO(inventory.decode("utf-8"))):
        position = int(row["s1_row"])
        site, code, period, reference = source[position]
        if (site, code) != (row["site_name"], row["motif_code"]) or appearances[site, code] != 1:
            raise ValueError(f"Unmatched Rivero et al. Table S1 row: {position}")
        parent = f"rivero2024:{site}"
        yield f"{parent}:{code}", code, parent, "unique", None, canonical({
            "site_name": site, "source_table": "S1", "source_row": position,
            "reported_period": period, "inventory_reference": reference,
        })


def amakhee_4(files):
    pdf, inventory = files["anamakhee.pdf"], files["motifs.csv"]
    if (hashlib.sha256(pdf).hexdigest() != "2fee37fecb2caf93d9d7b92a0451458bcc3e8e20fbc2cb96441ce99aa6541517"
            or hashlib.sha256(inventory).hexdigest() != "522216bf0178623d6797fc919ef1f819a5b25652a729a187b169f812384e6276"):
        raise ValueError("Unexpected Amak'hee 4 survey or reviewed motif inventory")
    for row in csv.DictReader(io.StringIO(inventory.decode("utf-8"))):
        number = row["motif_number"]
        yield f"amakhee4:{number}", number, "amakhee4:panel", "unique", None, canonical({
            "site_name": "Amak'hee 4", "publication_figure": 3, "pdf_page": 4,
            "reported_taxon": row["reported_taxon"] or None,
        })


def cantabrique_1911(files):
    pdf, inventory = files["cantabrique-1911.pdf"], files["motifs.csv"]
    if (hashlib.sha256(pdf).hexdigest() != "44366e3761e2ff09dc273d35d05766131d8960d0833049c3efa22199a9262949"
            or hashlib.sha256(inventory).hexdigest() != "4ddbe816699abb3204b68dbff24b27c3e45db7dba5400012890ea709a096bfcb"):
        raise ValueError("Unexpected Cantabrian survey or reviewed motif inventory")
    for row in csv.DictReader(io.StringIO(inventory.decode("utf-8-sig"))):
        figure, part = int(row["figure"]), int(row["part"])
        parent = f"cantabrique1911:figure:{figure}"
        record = f"{parent}:{part}"
        yield record, record, parent, "unique", None, canonical({
            "site_name": row["site_name"], "motif_class": row["motif_class"],
            "figure": figure, "part": part, "printed_page": int(row["printed_page"]),
            "index_pdf_page": int(row["index_pdf_page"]),
        })


def pasiega_1913(files):
    pdf = hashlib.sha256(files["lapasiegapuentev00breu.pdf"]).hexdigest()
    table = files["table-pages.txt"]
    require_hashes = (
        "7fef480aee6bf2332071c0edf1f1946c5a9685478a76795a31499e84a32e05e7",
        "d61819a272e36f2a01fe4a901794dfd62ad882ee97a8e89c04f45f9274b299ac",
    )
    if (pdf, hashlib.sha256(table).hexdigest()) != require_hashes:
        raise ValueError("Unexpected La Pasiega survey or inventory transcription")
    pages = [page.splitlines() for page in table.decode("utf-8").split("\x0c")]
    seen, used = set(), set()
    for line in files["motifs.jsonl"].splitlines():
        row = json.loads(line)
        page, first, last = row["pdf_page"], row["first_line"], row["end_line"]
        group, part, motif = row["plan_group"], row["part"], row["motif_class"]
        parent = f"pasiega1913:plan:{group}"
        record = f"pasiega1913:{group}:{part}"
        if (not 75 <= page <= 78 or not 0 <= first < last <= len(pages[page - 75])
                or not re.fullmatch(r"\d{1,2}[ab]?", group) or type(part) is not int or part < 1
                or record in seen or row["record_id"] != record or row["parent_id"] != parent
                or motif not in PASIEGA_MOTIF_TERMS):
            raise ValueError(f"Invalid La Pasiega inventory record: {record}")
        entry = " ".join(" ".join(pages[page - 75][first:last]).split())
        label = entry.split()[0]
        start, end = row["word_span"]
        locator = (page, first, start, end)
        if (PASIEGA_PLAN_OCR.get(label, label) != group or not 0 <= start < end <= len(entry)
                or locator in used or not re.search(rf"\b(?:{PASIEGA_MOTIF_TERMS[motif]})\b", entry[start:end], re.I)):
            raise ValueError(f"Invalid La Pasiega figure locator: {record}")
        seen.add(record)
        used.add(locator)
        yield record, record, parent, "unique", None, canonical({
            "site_name": "La Pasiega", "motif_class": motif, "plan_group": group,
            "pdf_page": page, "inventory_line": first + 1, "word_span": [start, end],
        })
    if not seen:
        raise ValueError("Empty La Pasiega motif inventory")


def beast_rock_art(files):
    def normalize(value):
        return " ".join(value.casefold().split())

    sheet = iter(xlsx_first_sheet_rows(files["BEAST.xlsx"]))
    _, labels = next(sheet)
    expected = {"A": "Entry", "C": "Common_Name", "F": "Depiction type/Object", "G": "Number_shown",
                "H": "Region", "I": "Site", "J": "Context", "U": "Bibliography"}
    if any(labels.get(col) != name for col, name in expected.items()):
        raise ValueError("Unexpected BEAST workbook columns")
    rows = []
    ids, contexts, sites = set(), Counter(), Counter()
    for _, original in sheet:
        if original.get("F") not in BEAST_TECHNIQUES:
            continue
        row = {key: value.strip() for key, value in original.items()}
        identity = row["A"]
        if not identity.isdecimal() or identity in ids or not all(row.get(k) for k in "CGHIU"):
            raise ValueError(f"Missing or repeated BEAST record: {identity}")
        ids.add(identity)
        place = normalize(row["H"]), normalize(row["I"])
        taxon = normalize(row.get("B") or row["C"])
        context = normalize(row.get("J", ""))
        key = (*place, taxon)
        sites[key] += 1
        contexts[(*key, context)] += 1
        rows.append((identity, place, key, context, row))
    for identity, place, key, context, row in rows:
        repeated = contexts[(*key, context)] > 1 or (contexts[(*key, "")] > 0 and sites[key] > 1)
        parent = hashlib.sha256(canonical(place).encode()).hexdigest()
        count = int(row["G"]) if re.fullmatch(r"[1-9][0-9]*", row["G"]) else None
        attributes = {labels[col]: value for col, value in row.items() if col in labels and col != "A"}
        attributes["publication_eligible"] = bool(context and not repeated
                                                 and not re.search(r"\brecent\b", row.get("S", ""), re.IGNORECASE))
        yield f"beast:{identity}", identity, f"beast:site:{parent}", "conflict" if repeated else "unique", count, canonical(attributes)
    if len(rows) != 2082:
        raise ValueError(f"Unexpected BEAST rock-art row count: {len(rows)}")


def kokentau_shelters(files):
    sheet = iter(xlsx_first_sheet_rows(files["Kokentau_Attributes.xlsx"]))
    _, labels = next(sheet)
    fields = ("Anthropomorphic stick figures", "Panel-bodied anthropomorphs", "Zoomorphs",
              "Geometric motifs", "Undetermined motifs")
    expected = ("Number", "N", "E", "Amount of figures", *fields, "Files")
    if tuple(labels.get(k, "").strip() for k in "ABCDEFGHIJ") != expected:
        raise ValueError("Unexpected Kokentau inventory columns")
    mapping = json.loads(files["Kokentau_Attributes.geojson"])
    if mapping["type"] != "FeatureCollection" or mapping["crs"]["properties"]["name"] != "urn:ogc:def:crs:OGC:1.3:CRS84":
        raise ValueError("Unexpected Kokentau map")
    features = {}
    for feature in mapping["features"]:
        identity = feature["properties"]["Number"]
        if identity in features or feature["geometry"]["type"] != "Point":
            raise ValueError(f"Repeated or invalid Kokentau map feature: {identity}")
        features[identity] = feature
    total_figures = total_shelters = 0
    outcrops = set()
    for _, row in sheet:
        shelter = row["A"]
        if shelter not in features or not re.fullmatch(r"[1-9][0-9]*-[1-9][0-9]*", shelter):
            raise ValueError(f"Unlinked or repeated Kokentau shelter: {shelter}")
        outcrop, number = map(int, shelter.split("-"))
        feature = features.pop(shelter)
        properties = feature["properties"]
        figures = int(row["D"])
        counts = {field: int(row[col]) for col, field in zip("EFGHI", fields)}
        lon, lat = map(float, (row["C"], row["B"]))
        gx, gy = feature["geometry"]["coordinates"]
        images = row["J"].splitlines()
        prefix = f"out{outcrop:02d}_sh{number:02d}_"
        if (not (49 < lat < 51 and 78 < lon < 81) or not all(math.isclose(a, b, abs_tol=1e-8, rel_tol=0)
                for a, b in ((lon, gx), (lat, gy), (lon, properties["E"]), (lat, properties["N"])))
                or figures <= 0 or any(n < 0 for n in counts.values()) or figures != sum(counts.values())
                or any(properties[k] != value for k, value in counts.items())
                or properties["Amount of figures"] != figures or properties["Files"] != row["J"]
                or not any(image.casefold().startswith(prefix) for image in images)):
            raise ValueError(f"Inconsistent Kokentau inventory for shelter {shelter}")
        total_shelters += 1
        total_figures += figures
        outcrops.add(outcrop)
        attributes = {"lon": lon, "lat": lat, "motif_counts": counts, "source_files": images}
        yield f"kokentau:{shelter}", shelter, f"kokentau:outcrop:{outcrop}", "unique", figures, canonical(attributes)
    if features or (total_shelters, len(outcrops), total_figures) != (75, 34, 702):
        raise ValueError("Incomplete Kokentau shelter map or attributes")


def ardales_2006_reviewed(files):
    for identifier, (panel, classification) in sorted(ardales.reviewed_motifs(files).items()):
        yield identifier, identifier, panel, "unique", None, canonical({"country": "ES", "motif_class": classification})


def magdalenian_gus(files):
    rows = iter(xlsx_first_sheet_rows(files["Table_GUs.xlsx"]))
    _, headings = next(rows)
    columns = ("GU", "Cave", "Last. Inv.", "Reference", "Page (Fig.)", "Theme", "Tehcnique (s)",
               "Surface", "Surface texture", "Format", "Finishing grade", "Orientation", "Inclination",
               "Use of morphologies", "Bounded canvas", "Length", "Height", "Dimension")
    if tuple(headings.get(c) for c in "ABCDEFGHIJKLMNOPQR") != columns:
        raise ValueError("Unexpected Magdalenian graphic-unit workbook headers")
    caves = {"S": "Santimamiñe", "Lum": "Lumentxa", "Atr": "Atxurra", "Ek": "Ekain", "Al": "Altxerri",
             "AitIV": "Aitzbitarte IV", "AitV": "Aitzbitarte V", "Alk": "Alkerdi 1", "Etx": "Etxeberri"}
    seen = set()
    for source_row, values in rows:
        record_id = values["A"]
        cave, sector, panel, number = record_id.split(".")
        if (record_id in seen or caves.get(cave) != values["B"] or not sector or not panel or not number.isdecimal()
                or any(not values.get(k) for k in "DFG")):
            raise ValueError(f"Invalid Magdalenian graphic unit: {record_id}")
        seen.add(record_id)
        attributes = {headings[k]: v for k, v in values.items() if k in headings and k != "A"}
        attributes.update(source_row=int(source_row), country="FR" if cave == "Etx" else "ES")
        yield record_id, record_id, f"{cave}.{sector}.{panel}", "unique", None, canonical(attributes)
    if not seen:
        raise ValueError("Empty Magdalenian graphic-unit inventory")


def wadi_al_ajal(files):
    fields = {
        "E": "Topographic Context", "G": "Orientation", "H": "Vertical Location",
        "I": "Inclination (degrees)", "J": "Stylistic Group",
    }
    entries = {}
    alias_found = False
    for _, values in xlsx_first_sheet_rows(files["7_DATABASE_FINAL_2019.xlsx"]):
        values = {key: value.strip() for key, value in values.items()}
        area, panel = values.get("A", ""), values.get("B", "")
        if (area, panel) == ("Area Code", "Panel No"):
            if any(values.get(k) != label for k, label in fields.items()):
                raise ValueError("Unexpected Wadi al-Ajal workbook headers")
            continue
        if not panel and not values.get("C") and not values.get("D"):
            continue
        record_id = f"{area}:{panel}"
        if not re.fullmatch(r"[A-Z]+", area) or not re.match(r"\d", panel) or record_id in entries:
            raise ValueError(f"Invalid or repeated Wadi al-Ajal panel ID: {record_id!r}")
        if record_id == "ZIN:902.57" and "902.64" in values.get("F", "") and not values.get("C") and not values.get("D"):
            alias_found = True
            continue
        entries[record_id] = (area, {label: values.get(k) or None for k, label in fields.items()})
    if not entries:
        raise ValueError("Empty Wadi al-Ajal surface inventory")
    if alias_found:
        entries["ZIN:902.64"][1]["alternate_record_id"] = "ZIN:902.57"
    if "source-drawings.zip" in files:
        bind_wadi_drawings(entries, files["source-drawings.zip"])
    for record_id, (area, attributes) in entries.items():
        yield record_id, record_id, area, "unique", None, canonical(attributes)


def wadi_al_ajal_motifs(files):
    workbook_name = "7_DATABASE_FINAL_2019.xlsx"
    workbook = files[workbook_name]
    digest = hashlib.sha256(workbook).hexdigest()
    cells = dict(xlsx_first_sheet_rows(workbook))
    surfaces = {record[0] for record in wadi_al_ajal({workbook_name: workbook})}
    source_url = SOURCES["wadi_al_ajal_motifs"][1]
    seen, spans = set(), {}
    for line in files["motifs.jsonl"].splitlines():
        row = json.loads(line)
        record_id, parent = row["record_id"], row["parent_surface_id"]
        cell = re.fullmatch(r"catalogue!F([1-9]\d*)", row["source_cell"])
        original = cells.get(cell[1], {}) if cell else {}
        source_parent = f"{original.get('A', '').strip()}:{original.get('B', '').strip()}"
        description = original.get("F", "")
        start, end = row["source_cell_char_start"], row["source_cell_char_end"]
        evidence = row["evidence_method"]
        technique = row["production_technique"]
        motif = row["reported_motif_class"]
        if (record_id in seen or not record_id.startswith(f"wadi_al_ajal:{parent}:")
                or parent not in surfaces or parent != source_parent
                or row["record_kind"] != "individual_motif" or row["source_url"] != source_url
                or row["source_workbook_sha256"] != digest
                or type(start) is not int or type(end) is not int or not 0 <= start < end <= len(description)
                or not isinstance(technique, str) or not technique.strip()
                or technique.split(" and ")[0] not in description[start:end].lower()
                or not isinstance(motif, str) or not motif.strip()
                or not re.fullmatch(r"publisher_catalogue_explicit_singular_[a-z_]+_engraving", evidence)):
            raise ValueError(f"Invalid Wadi motif evidence: {record_id}")
        intervals = spans.setdefault(row["source_cell"], [])
        if any(start < old_end and old_start < end for old_start, old_end in intervals):
            raise ValueError(f"Overlapping Wadi motif evidence: {record_id}")
        intervals.append((start, end))
        seen.add(record_id)
        attributes = {key: row[key] for key in (
            "reported_motif_class", "production_technique", "evidence_method", "source_cell",
            "source_cell_char_start", "source_cell_char_end",
        )}
        yield record_id, record_id, parent, "unique", None, canonical(attributes)
    if not seen:
        raise ValueError("Empty Wadi al-Ajal motif evidence")


def andreae_survey_motifs(files, source_id):
    source_url = SOURCES[source_id][1]
    table, prefix, survey = {
        "musayqira_andreae": ("aae12191-tbl-0001", "musayqira", "musayqira"),
        "kilwa_sakaka_andreae": ("aae12167-tbl-0002", "andreae-2020", "kilwa-sakaka-survey"),
        "owens_rose_andreae": ("pone.0235421.t006", "andreae-owens-rose-2020", "owens-rose-survey"),
    }[source_id]
    statuses = {"source_identified_motif", "uncertain_motif_identity", "source_conflict", "text_modern_or_mixed",
                "compound_or_uncertain", "non_motif_grinding_feature", "source_reworking_or_overlap_check"}
    seen, included = set(), 0
    for row in csv_rows(files["motifs.csv"]):
        record_id, status = row["id"], row["status"]
        motif = row["source_motif_class"].strip()
        if source_id == "musayqira_andreae":
            panel, number = row["panel"], row["source_element_number"]
            code, parent = f"{panel}:{number}", f"{survey}:{panel}"
            valid_code = panel in {"EP", "WP"} and bool(re.fullmatch(r"[1-9]\d*", number))
        else:
            code, parent = row["source_element_id"], survey
            valid_code = bool(re.fullmatch(r"[A-Z][A-Z0-9]*(?:-[1-9]\d*[a-zA-Z]?)*", code))
        if (not valid_code or record_id != f"{prefix}:{code}" or record_id in seen or not motif
                or row["evidence"] != f"{source_url}#{table}" or status not in statuses):
            raise ValueError(f"Invalid published survey motif: {record_id}")
        seen.add(record_id)
        if status == "source_identified_motif":
            included += 1
            yield record_id, code, parent, "unique", None, canonical({
                "reported_motif_class": motif,
                "evidence_url": row["evidence"],
            })
    if not included:
        raise ValueError(f"Empty published survey motif evidence: {source_id}")


def bind_wadi_drawings(entries, data):
    ns = "{http://www.w3.org/2000/svg}"
    allowed = {"svg", "path", "g", "defs", "clipPath", "use", "pattern", "rect", "mask",
               "linearGradient", "radialGradient", "stop"}
    seen, checked_pdfs = set(), set()
    with ZipFile(io.BytesIO(data)) as drawings:
        for record in json.loads(drawings.read("manifest.json")):
            digest, page = record["pdf_sha256"], record.get("page_number")
            scope = record["scope"]
            pdf_name = f"sources/{digest}.pdf"
            surfaces = record["surface_ids"]
            if (not re.fullmatch(r"[0-9a-f]{64}", digest)
                    or not surfaces or set(surfaces) - entries.keys() or len(set(surfaces)) != len(surfaces)
                    or (digest, page) in seen or record["source_pdf_file"] != pdf_name):
                raise ValueError(f"Invalid or repeated Wadi drawing identity: {record['source_entry']}")
            seen.add((digest, page))
            if digest not in checked_pdfs:
                pdf = drawings.read(pdf_name)
                if not pdf.startswith(b"%PDF") or hashlib.sha256(pdf).hexdigest() != digest:
                    raise ValueError(f"Invalid Wadi source PDF: {pdf_name}")
                checked_pdfs.add(digest)
            if scope in {"source_pdf_only", "overlapping_source_pdf_only"} and page is None and "svg_file" not in record:
                for surface in surfaces:
                    entries[surface][1].setdefault("source_pdfs", []).append(record)
                continue
            name = f"drawings/{digest}-{page}.svg"
            if scope != "native_vector_layer" or type(page) is not int or page < 1 or record.get("svg_file") != name:
                raise ValueError(f"Invalid Wadi drawing page identity: {record['source_entry']}")
            svg = drawings.read(name)
            if b"<!" in svg or hashlib.sha256(svg).hexdigest() != record["svg_sha256"]:
                raise ValueError(f"Invalid Wadi drawing checksum or XML: {name}")
            root = ET.fromstring(svg)
            box = [float(v) for v in root.get("viewBox", "").split()]
            if (root.tag != ns + "svg" or len(box) != 4 or not all(math.isfinite(v) for v in box)
                    or min(box[2:]) <= 0 or root.get("viewBox") != record["view_box_pt"]
                    or not record["native_paths"] or len(list(root.iter(ns + "path"))) != record["native_paths"]):
                raise ValueError(f"Invalid Wadi drawing page frame: {name}")
            for node in root.iter():
                if not node.tag.startswith(ns) or node.tag.removeprefix(ns) not in allowed:
                    raise ValueError(f"Unsupported Wadi drawing content: {name}")
                for key, value in node.attrib.items():
                    if (key.lower().startswith("on") or key.rsplit("}", 1)[-1] == "href" and not value.startswith("#")
                            or any(not url.startswith("#") for url in re.findall(r"url\(\s*([^)]*)\)", value))):
                        raise ValueError(f"External or active SVG content in Wadi drawing: {name}")
            attachment = {**record, "svg": svg.decode("utf8")}
            for surface in surfaces:
                entries[surface][1].setdefault("source_drawings", []).append(attachment)
    if not seen:
        raise ValueError("Empty Wadi al-Ajal drawing bundle")


def scrap(files):
    rows = csv_rows(files["MCA_Motifs_Data.csv"])
    headings = rows.fieldnames
    types = headings[headings.index("CUP"):headings.index("Motif behaviour - LINEAR ROW OF CUPS (3+)")]
    excluded = {
        "PRESENCE OF MODERN GRAFFITI", "INCISED DAMAGE / PLOUGH MARKS",
        "ERASED FEATURES", "OTHER VARIANTS (SEE NOTES)",
    }
    if len(types) != 190 or len(set(types)) != len(types) or not excluded.issubset(types):
        raise ValueError("Unexpected ScRAP motif classification columns")
    seen = set()
    for row in rows:
        panel = row["SCRAP ID"].strip()
        if not panel.isdecimal() or panel in seen or None in row:
            raise ValueError(f"Invalid or repeated ScRAP panel ID: {panel!r}")
        seen.add(panel)
        for motif_type in types:
            if motif_type in excluded:
                continue
            count = row[motif_type].strip()
            if not count:
                continue
            if not count.isdecimal():
                raise ValueError(f"Unexpected ScRAP motif count for panel {panel}: {count!r}")
            if int(count) == 0:
                continue
            record_id = f"{panel}:{motif_type}"
            attributes = {"motif_type": motif_type, "canmore_id": row["CANMORE"].strip() or None}
            yield record_id, record_id, panel, "unique", int(count), canonical(attributes)
    if not seen:
        raise ValueError("Empty ScRAP motif count inventory")


def awunbarna(files):
    seen = set()
    for row in csv_rows(files["table1.csv"]):
        record_id, site, category = (row[k].strip() for k in ("No", "Site No", "Category"))
        if not record_id.isdecimal() or not site.isdecimal() or not category or record_id in seen:
            raise ValueError(f"Invalid or repeated Awunbarna Table 1 ID: {record_id!r}")
        seen.add(record_id)
        attributes = {"source_table": 1, "category": category, "documented_pigment": "blue"}
        yield record_id, record_id, f"AW{site}", "unique", None, canonical(attributes)
    if seen != {str(i) for i in range(1, 27)}:
        raise ValueError("Awunbarna Table 1 is incomplete")


def rupe_magna(files):
    record = json.loads(files["record.json"])
    if record["doi"] != "10.5281/zenodo.21300390":
        raise ValueError("Unexpected Rupe Magna deposit")
    captures = {}
    for file in record["files"]:
        match = re.fullmatch(r"(F\d{2})_(RTI-\d{2})\.zip", file["key"])
        if match:
            figure, session = match.groups()
            if any(item["session"] == session for item in captures.get(figure, [])):
                raise ValueError(f"Repeated Rupe Magna session: {figure}/{session}")
            captures.setdefault(figure, []).append({"session": session, "checksum": file["checksum"]})
    if set(captures) != {f"F{i:02d}" for i in range(1, 12)} or sum(map(len, captures.values())) != 24:
        raise ValueError("Rupe Magna figure or session inventory is incomplete")
    for figure, sessions in sorted(captures.items()):
        attributes = {"technique": "engraving", "rti_captures": sorted(sessions, key=lambda item: item["session"])}
        yield figure, figure, "Rupe Magna", "unique", None, canonical(attributes)


def irish_nms(files):
    seen_ids, seen_codes = set(), set()
    entries = []
    for row in csv_rows(files["irish_nms_prehistoric_rock_art.csv"]):
        record_id = row["ENTITY_ID"].strip()
        code = row["SMRS"].strip()
        county = row["COUNTY"].strip()
        obj_id, itm_e, itm_n = (row[k].strip() for k in ("OBJECTID", "ITM_E", "ITM_N"))
        lat, lon = float(row["LATITUDE"]), float(row["LONGITUDE"])
        if (not record_id or not code or not county or record_id in seen_ids or code in seen_codes
                or not (obj_id.isdecimal() and itm_e.isdecimal() and itm_n.isdecimal())
                or not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180)):
            raise ValueError(f"Invalid or repeated Irish NMS rock art record: {record_id!r}")
        seen_ids.add(record_id)
        seen_codes.add(code)
        attributes = {
            "objectid": int(obj_id),
            "class_code": row["CLASS_CODE"].strip() or None,
            "monument_type": row["MONUMENT_T"].strip() or None,
            "county": county,
            "townland": row["TOWNLAND"].strip() or None,
            "zone_id": row["ZONE_ID"].strip() or None,
            "website_link": row["WEBSITE_LI"].strip() or None,
            "latitude": lat,
            "longitude": lon,
            "itm_e": int(itm_e),
            "itm_n": int(itm_n),
        }
        entries.append((record_id, code, county, "unique", None, canonical(attributes)))
    if not entries:
        raise ValueError("Empty Irish NMS rock art inventory")
    for entry in sorted(entries):
        yield entry


def rings_in_the_rock(files):
    atlantic_regions = {"Galicia", "Northern Portugal", "Wales", "Brittany"}
    expected_regions = atlantic_regions | {"Scotland", "Ireland", "England"}
    seen = set()
    entries = []
    for row in csv_rows(files["carved_rocks.csv"]):
        region = row["region"].strip()
        if region not in expected_regions:
            raise ValueError(f"Unexpected Rings in the Rock region: {region!r}")
        if region not in atlantic_regions:
            continue
        upstream = row["source"].strip()
        code = row["record_id"].strip()
        possible_raw = row["possible"].strip()
        if not upstream or not code or possible_raw not in ("True", "False"):
            raise ValueError(f"Invalid Rings in the Rock record: {upstream!r}:{code!r}")
        record_id = f"{upstream}:{code}"
        if record_id in seen:
            raise ValueError(f"Repeated Rings in the Rock record: {record_id!r}")
        seen.add(record_id)
        area = row["area"].strip() or None
        parent_id = f"{region}:{area}" if area else region
        attributes = {
            "region": region,
            "area": area,
            "name": row["name"].strip() or None,
            "record_type": row["record_type"].strip() or None,
            "upstream_source": upstream,
            "record_url": row["record_url"].strip() or None,
            "possible": possible_raw == "True",
        }
        entries.append((record_id, code, parent_id, "unique", None, canonical(attributes)))
    if not entries:
        raise ValueError("Empty Rings in the Rock Atlantic Europe inventory")
    for entry in sorted(entries):
        yield entry


def lower_amur(files):
    seen = set()
    for row in json.loads(files["surface-inventory.json"]):
        record_id, site = row["record_id"], row["site_code"]
        context = row["physical_context"]
        if (record_id in seen or not re.fullmatch(r"PN-[A-Z][0-9]{2}-[0-9]{3}-[0-9]{3}", record_id)
                or not re.fullmatch(r"PN-[A-Z][0-9]{2}-[0-9]{3}", site)
                or row["record_type"] != "documented_object_or_surface"
                or row["publisher_source_url"] != SOURCES["lower_amur"][1]
                or context not in {"detached_or_displaced_block", "bedrock_outcrop", "unspecified"}
                or (row["publisher_observation_status"] or "").strip().casefold() == "никогда не существовал"):
            raise ValueError(f"Invalid or repeated Lower Amur inventory record: {record_id}")
        seen.add(record_id)
        fields = ("site_name", "publisher_rows", "aliases", "publisher_observation_status", "object_character",
                  "publisher_image_references", "surface_model_url", "physical_context", "publisher_physical_type")
        attributes = {key: row[key] for key in fields}
        attributes["identifier_site_code"] = record_id.rsplit("-", 1)[0]
        yield record_id, record_id, site, "unique", None, canonical(attributes)
    if not seen:
        raise ValueError("Empty Lower Amur inventory")


def seradina_r12(files):
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    panel = "Seradina I R. 12"
    with ZipFile(io.BytesIO(files["CatalogoSintetico_ver_online.xlsx"])) as book:
        strings = ["".join(node.text or "" for node in entry.iter(ns + "t"))
                   for entry in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
        rows = {}
        for row in sheet.iter(ns + "row"):
            cells = {}
            for cell in row:
                value = cell.findtext(ns + "v")
                if value is not None:
                    column = re.match(r"[A-Z]+", cell.attrib["r"]).group()
                    cells[column] = (strings[int(value)] if cell.get("t") == "s" else value).strip()
            rows[int(row.attrib["r"])] = cells
    categories, subs, totals = rows.get(1, {}), rows.get(2, {}), rows.get(3, {})
    if (categories.get("A") != "Categoria" or subs.get("A") != "Sotto-categoria"
            or totals.get("A") != "Totale" or set(rows) - {1, 2, 3}):
        raise ValueError("Unexpected Seradina R. 12 catalogue layout")
    columns = [c for c in subs if c != "A"]
    if columns != [chr(ord("B") + i) for i in range(len(columns))]:
        raise ValueError("Non-contiguous Seradina R. 12 columns")
    category, seen, total = None, set(), 0
    for column in columns:
        category = categories.get(column, category)
        name = subs[column]
        if not category or not name or name in seen:
            raise ValueError(f"Invalid or repeated Seradina R. 12 sub-category: {name!r}")
        if not re.fullmatch(r"[1-9]\d*", totals.get(column, "")):
            raise ValueError(f"Invalid Seradina R. 12 count: {name!r}")
        seen.add(name)
        count = int(totals[column])
        total += count
        yield f"SERADINA-I-R12:{name}", name, panel, "unique", count, canonical({
            "categoria": category, "sotto_categoria": name, "roccia": panel,
            "valle": "Valcamonica (BS)",
        })
    if not seen:
        raise ValueError("Empty Seradina R. 12 catalogue")
    if str(total) != totals.get(chr(ord("B") + len(columns)), ""):
        raise ValueError("Seradina R. 12 counts do not match the published total")


_UNESCO_FILES = {
    "Rock_Art_of_the_Mediterranean_Basin_on_the_Iberian_Peninsula.gpkg": (
        "874", "Rock Art of the Mediterranean Basin on the Iberian Peninsula", {"Spain"}, 758),
    "Prehistoric_Rock_Art_Sites_in_the_Coa_Valley_and_Siega_Verde.gpkg": (
        "866", "Prehistoric Rock Art Sites in the Côa Valley and Siega Verde", {"Portugal", "Spain"}, 17),
}


def _dms(text, positive, negative):
    match = re.fullmatch(rf"([{positive}{negative}])(\d{{1,3}}) (\d{{1,2}}) (\d{{1,2}}(?:\.\d+)?)", text)
    if not match:
        raise ValueError(f"Invalid UNESCO coordinate: {text!r}")
    hemi, deg, minute, second = match.groups()
    value = int(deg) + int(minute) / 60 + float(second) / 3600
    return -value if hemi == negative else value


def unesco_iberian_sites(files):
    seen = set()
    for name, (prop, title, states, expected) in _UNESCO_FILES.items():
        data = bytearray(files[name])
        if data[:16] != b"SQLite format 3\x00":
            raise ValueError(f"Not a GeoPackage: {name}")
        data[18] = data[19] = 1
        conn = sqlite3.connect(":memory:")
        conn.deserialize(bytes(data))
        tables = [r[0] for r in conn.execute(
            "select table_name from gpkg_contents where data_type='features'")]
        if len(tables) != 1:
            raise ValueError(f"Unexpected UNESCO GeoPackage layers: {tables}")
        table = tables[0]
        if not table.startswith("UNESCO World Heritage - "):
            raise ValueError(f"Unexpected UNESCO layer: {table!r}")
        cur = conn.execute(f'select * from "{table}"')
        cols = [d[0] for d in cur.description]
        lat_key, lon_key = ("lat y", "lon x")
        for key in ("ID", "Name & Location", "State Party", "Coordinates", lat_key, lon_key):
            if key not in cols:
                raise ValueError(f"Missing UNESCO column: {key}")
        count = 0
        for values in cur:
            row = dict(zip(cols, values))
            record_id = (row["ID"] or "").strip()
            if not re.fullmatch(rf"{prop}(?:bis)?-\d{{3}}", record_id) or record_id in seen:
                raise ValueError(f"Invalid or repeated UNESCO record: {record_id!r}")
            seen.add(record_id)
            site = (row["Name & Location"] or "").strip()
            state = (row["State Party"] or "").strip()
            if not site or state not in states:
                raise ValueError(f"Invalid UNESCO site or State Party: {record_id!r}")
            lat_dms = (row["Coordinates"] or "").strip()
            lon_dms = (row[[c for c in cols if c in ("Coordinates_1", "field_5")][0]] or "").strip()
            lat, lon = row[lat_key], row[lon_key]
            if not isinstance(lat, float) or not isinstance(lon, float):
                raise ValueError(f"Missing UNESCO decimal coordinates: {record_id!r}")
            want_lat, want_lon = _dms(lat_dms, "N", "S"), _dms(lon_dms, "E", "W")
            if abs(lon - want_lat) < 1e-5:
                lat, lon = lon, lat
            hemisphere_differs = False
            if abs(lat - want_lat) > 1e-5:
                raise ValueError(f"Inconsistent UNESCO coordinates: {record_id!r}")
            if abs(lon - want_lon) > 1e-5:
                if abs(lon + want_lon) > 1e-5:
                    raise ValueError(f"Inconsistent UNESCO coordinates: {record_id!r}")
                hemisphere_differs = True
            attributes = {
                "whc_property_id": prop,
                "whc_property": title,
                "name_and_location": site,
                "state_party": state,
                "latitude_dms": lat_dms,
                "longitude_dms": lon_dms,
                "latitude": lat,
                "longitude": lon,
                "record_url": f"https://whc.unesco.org/en/list/{prop}/",
            }
            if hemisphere_differs:
                attributes["coordinate_note"] = "longitude hemisphere letter and decimal sign differ in source"
            if "Property" in cols and (row["Property"] or "").strip():
                attributes["property_area"] = row["Property"].strip()
            if "Buffer Zone" in cols and (row["Buffer Zone"] or "").strip():
                attributes["buffer_zone_area"] = row["Buffer Zone"].strip()
            count += 1
            yield record_id, record_id, prop, "unique", None, canonical(attributes)
        if count != expected:
            raise ValueError(f"Unexpected UNESCO record count for {name}: {count}")
    if not seen:
        raise ValueError("Empty UNESCO Iberian inventory")


SICG_NEGATED = frozenset({
    "PI2210003BAST00001", "PE2602803BAST00003", "PE2616001BAST00009", "PR4127502BAST00009",
    "PR4128534BAST00004", "PB2501302BAST00003", "PE2606507BAST00002", "BA2926905BAST00003",
    "BA2921609BAST00003", "MG3146503BAST00053", "PI2208304BAST00069", "RR1400704BAST00011",
})


SICG_CLASSES = frozenset({
    "Pré-colonial", "Pré-colonial e Histórico", "Sem classificação", "Histórico", "Pré-contato", "De contato",
})


def sicg_iphan_rupestre(files):
    data = json.loads(files["sitios_rupestre.json"])
    if data.get("type") != "FeatureCollection" or data["crs"]["properties"]["name"] != "urn:ogc:def:crs:EPSG::4674":
        raise ValueError("Unexpected SICG IPHAN response")
    seen, ids, dropped = set(), set(), set()
    for feature in data["features"]:
        row = feature["properties"]
        record_id = (row["co_iphan"] or "").strip()
        if not re.fullmatch(r"[A-Z]{2}\d{7}BAST\d{5}", record_id) or record_id in seen:
            raise ValueError(f"Invalid or repeated SICG IPHAN record: {record_id!r}")
        if row["ds_natureza"] != "Bem Arqueológico" or row["ds_tipo_bem"] != "Sítio" or row["ds_classificacao"] not in SICG_CLASSES:
            raise ValueError(f"Unexpected SICG IPHAN classification: {record_id}")
        name, synthesis = (row["identificacao_bem"] or "").strip(), row["sintese_bem"] or ""
        in_name = "rupestre" in name.lower()
        if not in_name and "rupestre" not in synthesis.lower():
            raise ValueError(f"SICG IPHAN record without rupestre term: {record_id}")
        seen.add(record_id)
        if not isinstance(row["id_bem"], int) or row["id_bem"] in ids:
            raise ValueError(f"Invalid or repeated SICG IPHAN id_bem: {row['id_bem']!r}")
        ids.add(row["id_bem"])
        if record_id in SICG_NEGATED:
            dropped.add(record_id)
            continue
        geometry = feature["geometry"]
        if geometry is None or geometry["type"] != "Point":
            raise ValueError(f"Missing SICG IPHAN point: {record_id}")
        lon, lat = geometry["coordinates"]
        if not (math.isfinite(lon) and math.isfinite(lat) and -75 < lon < -30 and -35 < lat < 6):
            raise ValueError(f"SICG IPHAN coordinates outside Brazil: {record_id}")
        attributes = {
            "id_bem": row["id_bem"], "identificacao_bem": name or None,
            "no_logradouro": (row["no_logradouro"] or "").strip() or None,
            "ds_natureza": row["ds_natureza"], "ds_classificacao": row["ds_classificacao"],
            "ds_tipo_bem": row["ds_tipo_bem"], "dt_cadastro": row["dt_cadastro"],
            "rupestre_term_in": "identificacao_bem" if in_name else "sintese_bem",
            "lon": lon, "lat": lat, "crs": "EPSG:4674",
        }
        yield record_id, record_id, record_id[:9], "unique", None, canonical(attributes)
    if not seen or dropped != SICG_NEGATED:
        raise ValueError("Empty or unexpected SICG IPHAN rock-art inventory")


def lindosa(files):
    with ZipFile(io.BytesIO(files["Tables.zip"])) as tables:
        rows = list(csv_rows(tables.read("lindosa_summary.csv")))
    seen, group = set(), None
    for row in rows:
        record_id, panel = row["ID"].strip(), row["Panel"].strip()
        group = row["Group"].strip() or group
        captures = row["Captures"].strip()
        if (not record_id.isdecimal() or record_id in seen or not group or not panel
                or not captures.isdecimal() or int(captures) <= 0):
            raise ValueError(f"Invalid or repeated La Lindosa panel: {record_id!r}")
        lat, lon = float(row["Lat"]), float(row["Lon"])
        if not (math.isfinite(lat) and math.isfinite(lon) and 1 < lat < 4 and -74 < lon < -71):
            raise ValueError(f"La Lindosa coordinates outside Guaviare: {record_id}")
        seen.add(record_id)
        attributes = {
            "group": group, "panel": panel, "alt_name": row["Alt"].strip() or None,
            "photo_captures": int(captures), "lat": row["Lat"].strip(), "lon": row["Lon"].strip(),
        }
        yield record_id, f"{group} {panel}", group, "unique", None, canonical(attributes)
    if seen != {str(i) for i in range(1, 17)}:
        raise ValueError("La Lindosa panel inventory is incomplete")


ASKELADDEN_ROCK_ART_CATEGORY = "E-BER"


ASKELADDEN_ROCK_ART_ART = {"1101", "1102", "1103", "1104", "1105", "1106", "1107"}


ASKELADDEN_PAGES = tuple(f"page{i}.json" for i in range(1, 6))
ASKELADDEN_SINGLE = (
    r"(?im)(?:\A|(?<=[.!:\n]))\s*(?:\d{4}:\s*)?(?:"
    r"det (?:er|ble|vart) (?:registrert|funnet|funne|påvist|observert|dokumentert)\s+"
    r"|det (?:finnes|finst|ligger)\s+|(?:registrert|funnet|funne|påvist|observert)\s+)?"
    r"(?P<number>1|én|éin|eitt|en|ei|ein)\s+"
    r"(?:(?:enkeltliggende|enkeltståande|enkeltstående|eneste|einaste|tydelig|tydeleg|sikker|liten|stor|godt markert)\s+){0,2}"
)
ASKELADDEN_ASSERTED = r"\b(?!\s*(?:\?|eller|som kan være|som kan vere))"
ASKELADDEN_ONE_CUP = re.compile(ASKELADDEN_SINGLE + "skålgrop" + ASKELADDEN_ASSERTED)
ASKELADDEN_CUP_CONFLICT = re.compile(
    r"(?i)\b(?:[2-9][0-9]*|1[0-9]+|to|tre|fire|fem|seks|sju|syv|åtte|ni|ti|flere|fleire|mange|nokre|noen)\s+"
    r"(?:(?:mulige|moglege|sikre|tydelige)\s+)?(?:skålgroper|groper)\b"
    r"|\b(?:ikkje|ikke)\s+(?:gjenfunnet|gjenfunne|attfunne|påvist|skålgrop)"
    r"|\b(?:naturleg|naturlig)(?:e)?\s+(?:dannelse|danning|grop|fordypning|forseinking)"
    r"|\b(?:usikker|tvilsom|uviss|mogleg|mulig|antatt|truleg|trolig)\s+(?:skålgrop|bergkunst|helleristning)"
    r"|\b(?:ytterligere|ytterlegare|andre)\s+(?:(?:mulige|moglege)\s+)?skålgrop(?:er)?\b"
)
ASKELADDEN_FIGURE_TERMS = {
    "boat": (r"skipsfigur|båtfigur|skipsristning|båtristning|skip|båt", r"skipsfigurer|båtfigurer|skip|båter"),
    "human": (r"menneskefigur", r"menneskefigurer"),
    "animal": (r"dyrefigur", r"dyrefigurer"),
    "footprint": (r"fotsåle", r"fotsåler"),
    "wheel_cross": (r"hjulkors", r"hjulkors"),
}
ASKELADDEN_FIGURE_UNCERTAIN = re.compile(
    r"(?i)\b(?:mulig(?:ens)?|mogleg(?:vis)?|sannsynlig(?:vis)?|truleg|trolig|usikker|antatt|kan være|kan vere)\b"
)
ASKELADDEN_LOST = re.compile(r"(?i)\b(?:ikke|ikkje)\s+(?:gjenfunnet|gjenfunne|attfunne|påvist)")


def askeladden_bergkunst(files):
    arts = {i["codevalue"]: i["label"] for i in json.loads(files["kodeliste_enkeltminneart.json"])["containeditems"]}
    cats = {i["codevalue"]: i["label"] for i in json.loads(files["kodeliste_kulturminnekategori.json"])["containeditems"]}
    seen = set()
    for name in ASKELADDEN_PAGES:
        page = json.loads(files[name])
        if page.get("type") != "FeatureCollection" or page["numberReturned"] != len(page["features"]):
            raise ValueError(f"Invalid Askeladden page: {name}")
        for feature in page["features"]:
            props = feature["properties"]
            record_id = (props["kulturminneId"] or "").strip()
            if (not re.fullmatch(r"\d+-\d+", record_id) or record_id in seen or feature.get("id") != record_id
                    or props["lokalId"] != record_id):
                raise ValueError(f"Invalid or repeated Askeladden record: {record_id!r}")
            category, art = props["enkeltminnekategori"], props["enkeltminneart"]
            if category not in cats or art not in arts:
                raise ValueError(f"Unknown Askeladden vocabulary: {record_id}: {category!r} {art!r}")
            if category != ASKELADDEN_ROCK_ART_CATEGORY and art not in ASKELADDEN_ROCK_ART_ART:
                raise ValueError(f"Not an Askeladden rock-art record: {record_id}")
            if not isinstance(props["lokalitetId"], int) or props["lokalitetId"] <= 0:
                raise ValueError(f"Invalid Askeladden lokalitet-ID: {record_id}")
            seen.add(record_id)
            geometry = feature["geometry"]
            if geometry is not None and (geometry["type"] != "MultiPolygon" or not geometry["coordinates"]):
                raise ValueError(f"Unexpected Askeladden geometry: {record_id}")
            attributes = {
                "kulturminne_id": record_id,
                "lokalitet_id": props["lokalitetId"],
                "navn": props["navn"],
                "enkeltminnekategori": category,
                "enkeltminnekategori_label": cats[category],
                "enkeltminneart": art,
                "enkeltminneart_label": arts[art],
                "kommune_nummer": props["kommune"],
                "datering_code": props["datering"],
                "dateringskvalitet": props["dateringskvalitet"],
                "dateringsmetode": props["dateringsmetode"],
                "opphav": props["opphav"],
                "vernetype": props["vernetype"],
                "vernelov": props["vernelov"],
                "verneparagraf": props["verneparagraf"],
                "vernedato": props["vernedato"],
                "malemetode_code": props["målemetode"],
                "noyaktighet": props["nøyaktighet"],
                "oppdateringsdato": props["oppdateringsdato"],
                "link_askeladden": props["linkAskeladden"],
                "link_kulturminnesok": props["linkKulturminnesøk"],
                "geometry_type": geometry["type"] if geometry else None,
                "coordinates": geometry["coordinates"] if geometry else None,
                "coordinate_reference_system": "OGC:CRS84 (longitude, latitude, degrees; content-crs header of api.ra.no)",
            }
            yield record_id, record_id, str(props["lokalitetId"]), "unique", None, canonical(attributes)
    if not seen:
        raise ValueError("Empty Askeladden rock-art inventory")


MJ_ROCK_ART_SUBTYPES = ("kalliomaalaukset", "kalliopiirrokset", "kuppikivet", "kuppikalliot")


MJ_LAJI = {
    "kiinteä muinaisjäännös", "muu kulttuuriperintökohde", "mahdollinen muinaisjäännös", "löytöpaikka",
    "luonnonmuodostuma", "muu kohde", "poistettu kiinteä muinaisjäännös (ei rauhoitettu)", "havaintokohde",
}


def askeladden_cup_span(properties):
    if properties.get("enkeltminneart") != "1104" or properties.get("vernetype") != "AUT":
        return None
    description = properties.get("informasjon") or ""
    matches = list(ASKELADDEN_ONE_CUP.finditer(description))
    if len(matches) == 1 and not ASKELADDEN_CUP_CONFLICT.search(description):
        match = matches[0]
        return [match.start("number"), match.end()]


def askeladden_figure_span(properties, motif_class):
    if properties.get("enkeltminneart") != "1102" or properties.get("vernetype") != "AUT":
        return None
    singular, plural = ASKELADDEN_FIGURE_TERMS[motif_class]
    description = properties.get("informasjon") or ""
    matches = list(re.finditer(ASKELADDEN_SINGLE + f"(?:{singular})" + ASKELADDEN_ASSERTED, description))
    competing = rf"(?i)\b(?:[2-9][0-9]*|1[0-9]+|to|tre|fire|fem|seks|sju|syv|åtte|ni|ti|flere|fleire|mange|ytterligere|ytterlegare)\s+(?:(?:sikre|mulige|tydelige|små|store)\s+)?(?:{plural})\b"
    if len(matches) != 1 or ASKELADDEN_LOST.search(description) or re.search(competing, description):
        return None
    match = matches[0]
    continuation = re.split(r"[,.;:]|\b(?:og|samt)\b", description[match.end():], maxsplit=1)[0]
    if not ASKELADDEN_FIGURE_UNCERTAIN.search(continuation):
        return [match.start("number"), match.end()]


def askeladden_motifs(files, cup_marks):
    originals = {
        (name, feature["id"]): feature["properties"]
        for name in ASKELADDEN_PAGES
        for feature in json.loads(files[name])["features"]
    }
    seen = set()
    for line in files["motifs.jsonl"].splitlines():
        row = json.loads(line)
        parent = row["register_id"]
        motif_class = "cup_mark" if cup_marks else row["motif_class"]
        record = f"askeladden:{parent}:{motif_class}"
        original = originals.get((row["page"], parent), {})
        span = askeladden_cup_span(original) if cup_marks else askeladden_figure_span(original, motif_class)
        if (record in seen or row["record_id"] != record or not re.fullmatch(r"\d+-\d+", parent)
                or original.get("kulturminneId") != parent or original.get("lokalitetId") != row["locality_id"]
                or span is None or span != row["source_span"]):
            raise ValueError(f"Invalid Askeladden cup-mark evidence: {record}")
        seen.add(record)
        yield record, record, parent, "unique", None, canonical({
            "motif_class": motif_class, "locality_id": row["locality_id"],
            "page": row["page"], "source_span": span,
        })
    if not seen:
        raise ValueError("Empty Askeladden motif evidence")


def askeladden_cup_motifs(files):
    return askeladden_motifs(files, cup_marks=True)


def gpkg_point(blob):
    if blob is None or blob[:2] != b"GP":
        raise ValueError("Invalid GeoPackage geometry header")
    envelope = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(blob[3] >> 1) & 7]
    wkb = blob[8 + envelope:]
    order = "<" if wkb[0] == 1 else ">"
    if struct.unpack(order + "I", wkb[1:5])[0] != 1:
        raise ValueError("Expected a point geometry")
    x, y = struct.unpack(order + "dd", wkb[5:21])
    if not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError("Non-finite point coordinates")
    return x, y


def museovirasto_kalliotaide(files):
    with zipfile.ZipFile(io.BytesIO(files["tutkija.zip"])) as archive:
        data = archive.read("arkeologiset_kohteet_piste_t.gpkg")
    db = sqlite3.connect(":memory:")
    db.deserialize(data)
    table = "arkeologiset_kohteet_piste_t"
    srs = db.execute("select srs_id, geometry_type_name from gpkg_geometry_columns where table_name=?", (table,)).fetchall()
    if srs != [(3067, "POINT")]:
        raise ValueError(f"Unexpected Museovirasto geometry column: {srs!r}")
    seen = set()
    query = ("select mjtunnus, inspireID, kohdenimi, kunta, Laji, tyyppi, alatyyppi, ajoitus, vedenalainen, "
             "paikannustapa, paikannustarkkuus, url, x, y, geom, luontipvm, muutospvm from " + table + " order by mjtunnus")
    for (mj, inspire, name, kunta, laji, tyyppi, alatyyppi, ajoitus, water, how, accuracy, url, x, y, geom,
         created, changed) in db.execute(query):
        subtypes = [part.strip() for part in (alatyyppi or "").split(",")]
        matched = [part for part in subtypes if part in MJ_ROCK_ART_SUBTYPES]
        if not matched:
            continue
        record_id = str(mj)
        if not isinstance(mj, int) or mj <= 0 or record_id in seen:
            raise ValueError(f"Invalid or repeated Museovirasto mjtunnus: {record_id!r}")
        if laji not in MJ_LAJI:
            raise ValueError(f"Unknown Museovirasto laji: {record_id}: {laji!r}")
        if not url or not url.startswith("https://www.kyppi.fi/"):
            raise ValueError(f"Missing Museovirasto record URL: {record_id}")
        if not (kunta or "").strip():
            raise ValueError(f"Missing Museovirasto municipality: {record_id}")
        seen.add(record_id)
        if laji == "luonnonmuodostuma":
            continue
        gx, gy = gpkg_point(geom)
        attributes = {
            "mjtunnus": mj,
            "inspire_id": inspire,
            "kohdenimi": name,
            "kunta": kunta,
            "laji": laji,
            "tyyppi": tyyppi,
            "alatyyppi": alatyyppi,
            "matched_alatyyppi": matched,
            "ajoitus": ajoitus or None,
            "vedenalainen": water or None,
            "paikannustapa": how,
            "paikannustarkkuus": accuracy,
            "luontipvm": created,
            "muutospvm": changed,
            "url": url,
            "geom_x": gx,
            "geom_y": gy,
            "x": x,
            "y": y,
            "coordinate_reference_system": "EPSG:3067 (ETRS89 / TM35FIN(E,N), metres; GeoPackage srs_id 3067)",
        }
        yield record_id, record_id, kunta.strip(), "unique", None, canonical(attributes)
    if not seen:
        raise ValueError("Empty Museovirasto rock-art inventory")


KMR_ROCK_ART_TYPES = {"Hällristning", "Hällmålning", "Bildristning"}


KMR_RETIRED = {"Utgår på grund av felregistrering", "Överförd till annan lämning"}
KMR_STATUS = {"Bekräftad i fält", "Uppgift om lämning, ej bekräftad i fält"} | KMR_RETIRED


KMR_ASSESSMENT = {
    "Fornlämning", "Övrig kulturhistorisk lämning", "Ingen antikvarisk bedömning", "Möjlig fornlämning",
}


KMR_URL = re.compile(
    r"^https://pub\.raa\.se/visa/objekt/lamning/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$")


KMR_CRS = "urn:ogc:def:crs:EPSG::4326"


KMR_SHARED = ("lamningstyp", "raa_nummer", "lamningsnummer", "lamningsnamn", "lan", "kommun",
              "antikvariskbedomning", "aktualitetstatus")


DK_TYPES = {"Helleristning/billedsten", "Skåltegn"}


DK_CRS = "urn:ogc:def:crs:EPSG::25832"


DK_URL = "http://www.kulturarv.dk/fundogfortidsminder/Lokalitet/"


DK_SHARED = ("anlaegstype", "stednr", "loknr", "sbext", "frednr", "datering", "url")


def _finite(values):
    return all(isinstance(v, (int, float)) and math.isfinite(v) for v in values)


def _features(data, crs, label):
    collection = json.loads(data.decode("utf-8"))
    if collection.get("type") != "FeatureCollection" or collection["numberReturned"] != len(collection["features"]):
        raise ValueError(f"Invalid {label} FeatureCollection")
    if collection["features"] and collection["crs"]["properties"]["name"] != crs:
        raise ValueError(f"Unexpected {label} coordinate reference system")
    return collection["features"]


def _walk(coordinates):
    if coordinates and isinstance(coordinates[0], (int, float)):
        yield coordinates
    else:
        for part in coordinates:
            yield from _walk(part)


def _bbox(geometry):
    points = list(_walk(geometry["coordinates"]))
    if not points or any(len(p) != 2 or not _finite(p) for p in points):
        raise ValueError("Invalid geometry coordinates")
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return [min(xs), min(ys), max(xs), max(ys)]


def kmr_rock_art_se(files):
    parts, pk_seen = {}, set()
    for name in SOURCES["kmr_rock_art_se"][3]:
        for feature in _features(files[name], KMR_CRS, "KMR"):
            p, geometry = feature["properties"], feature["geometry"]
            match = KMR_URL.match(p["url"] or "")
            pk_id = p["pk_id"]
            if (not match or not pk_id or pk_id in pk_seen or p["lamningstyp"] not in KMR_ROCK_ART_TYPES
                    or p["aktualitetstatus"] not in KMR_STATUS or p["antikvariskbedomning"] not in KMR_ASSESSMENT
                    or not p["lan"] or not p["kommun"] or not p["lamningsnummer"]
                    or geometry["type"] not in ("Point", "LineString", "Polygon")):
                raise ValueError(f"Invalid or repeated KMR rock-art feature: {pk_id!r}")
            pk_seen.add(pk_id)
            if geometry["type"] == "Point":
                coordinates = geometry["coordinates"]
                if len(coordinates) != 2 or not _finite(coordinates):
                    raise ValueError(f"Invalid KMR point: {pk_id}")
                part = {"pk_id": pk_id, "geometry_type": "Point", "coordinates": coordinates}
            else:
                part = {"pk_id": pk_id, "geometry_type": geometry["type"], "bbox": _bbox(geometry)}
                if [round(v, 8) for v in part["bbox"]] != [round(v, 8) for v in feature["bbox"]]:
                    raise ValueError(f"KMR bbox mismatch: {pk_id}")
            parts.setdefault(match.group(1), []).append((p, part))
    for record_id, group in parts.items():
        first = group[0][0]
        if any(any(p[k] != first[k] for k in KMR_SHARED) for p, _ in group):
            raise ValueError(f"Inconsistent KMR parts for lamning {record_id}")
        if first["aktualitetstatus"] in KMR_RETIRED:
            continue
        geometries = sorted((part for _, part in group), key=lambda part: part["pk_id"])
        raa_nummer = first["raa_nummer"] or None
        yield record_id, raa_nummer or first["lamningsnummer"], first["kommun"], "unique", None, canonical({
            "lamnings_id": record_id,
            "raa_nummer": raa_nummer,
            "lamningsnummer": first["lamningsnummer"],
            "lamningstyp": first["lamningstyp"],
            "lamningsnamn": first["lamningsnamn"] or None,
            "lan": first["lan"],
            "kommun": first["kommun"],
            "antikvarisk_bedomning": first["antikvariskbedomning"],
            "aktualitetsstatus": first["aktualitetstatus"],
            "record_url": first["url"],
            "crs": "EPSG:4326 (WGS 84, lon/lat in decimal degrees, as served by the WFS with srsName=EPSG:4326)",
            "geometry_parts": len(geometries),
            "geometries": geometries,
        })
    if not parts:
        raise ValueError("Empty KMR rock-art inventory")


KMR_NON_CUP_TERMS = {"ship": "skepp", "foot": "fotsula", "ring": "ringfigur", "human": "människofigur"}


KMR_SPECIALIST_TERMS = {"animal": "djurfigur", "wheel_cross": "hjulkors", "ring_cross": "ringkors",
                        "weapon_figure": "yxfigur", "cross": "korsfigur"}


def kmr_ostergotland_motifs(files, *, non_cup=False, quantity="1", non_cup_terms=KMR_NON_CUP_TERMS):
    excerpts = {}
    for line in files["register-excerpts.jsonl"].splitlines():
        row = json.loads(line)
        row_id = row["fid"]
        if row_id in excerpts:
            raise ValueError(f"Repeated KMR evidence row: {row_id}")
        excerpts[row_id] = row
    seen = set()
    for line in files["motifs.jsonl"].splitlines():
        row = json.loads(line)
        record_id = row["record_id"]
        original = excerpts.pop(row["source_row_id"], {})
        parent = str(UUID(row["register_uuid"]))
        description = original.get("beskrivning", "")
        start, end = row["source_field_char_start"], row["source_field_char_end"]
        motif_class = row["motif_class"]
        term = non_cup_terms.get(motif_class) if non_cup else r"(?:skålgrop|älvkvarn)"
        if (record_id != f"raa_kmr:{parent}:{motif_class}" or record_id in seen
                or not term or (not non_cup and motif_class != "cup_mark")
                or (non_cup and (row.get("reported_motif_word") != term or original.get("skadestatus") == "Förstörd"))
                or row["record_kind"] != "individual_motif"
                or row["dedup_status"] != "no_exact_catalogue_geometry_match"
                or row["unlinked_archive_geography_same_municipality_or_parish"] is not False
                or original.get("uuid") != parent or original.get("lamningsnummer") != row["register_lamningsnummer"]
                or original.get("raa_nummer") != row["register_raa_nummer"]
                or original.get("aktualitetstatus") != "Bekräftad i fält"
                or original.get("antikvariskbedomning") != "Fornlämning"
                or original.get("lamningstyp") != "Hällristning"
                or original.get("source_gpkg_sha256") != row["source_gpkg_sha256"]
                or not re.fullmatch(r"[0-9a-f]{64}", row["source_gpkg_sha256"])
                or type(start) is not int or type(end) is not int or not 0 <= start < end <= len(description)
                or not re.fullmatch(rf"{quantity}\s+{term}", description[start:end], re.IGNORECASE)):
            raise ValueError(f"Invalid KMR motif evidence: {record_id}")
        seen.add(record_id)
        yield record_id, row["register_lamningsnummer"], parent, "unique", None, canonical({
            "motif_class": row["motif_class"], "source_url": original["url"],
            "source_row_id": row["source_row_id"], "source_gpkg_sha256": row["source_gpkg_sha256"],
            "source_field_char_start": start, "source_field_char_end": end,
        })
    if not seen or excerpts:
        raise ValueError("Incomplete KMR motif evidence")


def ff_rock_art_dk(files):
    records = {}
    for name, layer in (("ff_punkt_fredet_rockart.json", "punkt_fredet"),
                        ("ff_punkt_ikkefredet_rockart.json", "punkt_ikkefredet")):
        for feature in _features(files[name], DK_CRS, "FF"):
            p, geometry = feature["properties"], feature["geometry"]
            key = p["systemnr"]
            if (not isinstance(key, int) or key <= 0 or key in records or p["anlaegstype"] not in DK_TYPES
                    or geometry["type"] != "Point" or len(geometry["coordinates"]) != 2
                    or not _finite(geometry["coordinates"]) or p["url"] != f"{DK_URL}{key}"
                    or not p["stednr"] or not isinstance(p["loknr"], int)
                    or (layer == "punkt_fredet" and not p["frednr"])):
                raise ValueError(f"Invalid or repeated FF rock-art point: {key!r}")
            records[key] = {"p": p, "layer": layer, "coordinates": geometry["coordinates"],
                            "marin": False, "areal": []}
    if not records:
        raise ValueError("Empty FF rock-art inventory")
    for feature in _features(files["ff_punkt_marin_rockart.json"], DK_CRS, "FF marin"):
        p = feature["properties"]
        record = records.get(p["systemnr"])
        if (record is None or any(record["p"][k] != p[k] for k in DK_SHARED)
                or record["coordinates"] != feature["geometry"]["coordinates"]):
            raise ValueError(f"FF marin point without matching land point: {p['systemnr']!r}")
        record["marin"] = True
    for feature in _features(files["ff_areal_alle_rockart.json"], DK_CRS, "FF areal"):
        p, geometry = feature["properties"], feature["geometry"]
        record = records.get(p["systemnr"])
        if (record is None or geometry["type"] != "Polygon" or any(record["p"][k] != p[k] for k in DK_SHARED)
                or p["lokalitet_areal_lbnr"] is None):
            raise ValueError(f"FF areal feature without matching point: {p['systemnr']!r}")
        record["areal"].append({"lokalitet_areal_lbnr": p["lokalitet_areal_lbnr"], "bbox": _bbox(geometry)})
    for key in sorted(records):
        record = records[key]
        p = record["p"]
        areal = sorted(record["areal"], key=lambda a: a["lokalitet_areal_lbnr"])
        if len({a["lokalitet_areal_lbnr"] for a in areal}) != len(areal):
            raise ValueError(f"Repeated FF areal part: {key}")
        yield str(key), f"{p['stednr']}-{p['loknr']}", p["stednr"], "unique", None, canonical({
            "systemnummer": key,
            "stednr": p["stednr"],
            "loknr": p["loknr"],
            "sbext": p["sbext"] or None,
            "fredningsnummer": p["frednr"] or None,
            "anlaegstype": p["anlaegstype"],
            "datering": p["datering"],
            "layer": record["layer"],
            "also_in_punkt_marin": record["marin"],
            "record_url": p["url"],
            "lokalitet_punkt_lbnr": p["lokalitet_punkt_lbnr"],
            "crs": "EPSG:25832 (ETRS89 / UTM zone 32N, easting/northing in metres, as served by the WFS)",
            "point": record["coordinates"],
            "areal_parts": areal,
        })


_DOI = "https://doi.org/10.34622/datarepositorium/CQ42YJ"


_NS = {
    "rdf": "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}",
    "ao": "{https://ariadne-infrastructure.eu/aocat/}",
    "raraa": "{https://doi.org/10.34622/datarepositorium/VVCF9M#}",
    "cidoc": "{http://www.cidoc-crm.org/cidoc-crm/}",
    "dbo": "{http://dbpedia.org/ontology/}",
}


_VOCAB = "https://doi.org/10.34622/datarepositorium/2SGCAG#"


_TYPES = {
    "site": "http://cidoc-crm.org/cidoc-crm/7.1.1/E27_Site",
    "outcrop": "http://cidoc-crm.org/cidoc-crm/7.1.1/E26_Physical_Feature",
    "scene": "https://doi.org/10.34622/datarepositorium/VVCF9M#Scene",
    "motif": "https://doi.org/10.34622/datarepositorium/VVCF9M#Motif",
}


def _raraa_rdf_nodes(data, kind):
    root = ET.fromstring(data)
    rdf = _NS["rdf"]
    if root.tag != rdf + "RDF":
        raise ValueError("Not RARAA RDF/XML")
    nodes, head = {}, 0
    for node in root:
        about = node.get(rdf + "about", "")
        if about == _DOI:
            head += 1
            continue
        types = [t.get(rdf + "resource") for t in node.findall(rdf + "type")]
        if types != [_TYPES[kind]] or not about or about in nodes:
            raise ValueError(f"Invalid or repeated RARAA RDF node: {about!r}")
        props = {}
        for child in node:
            if child.tag == rdf + "type":
                continue
            local = child.tag.split("}")[1]
            value = child.get(rdf + "resource")
            if value is None:
                value = (child.text or "").strip()
            elif value.startswith(_VOCAB):
                value = value[len(_VOCAB):]
            elif "datarepositorium/2SGCAG#" in value:
                raise ValueError(f"Unknown RARAA vocabulary: {value}")
            props.setdefault(local, []).append(value)
        nodes[about] = props
    if head != 1 or not nodes:
        raise ValueError("Empty or malformed RARAA RDF file")
    return nodes


def _raraa_rdf_model(files, need):
    motifs, by_doi = {}, {}
    for about, props in _raraa_rdf_nodes(files["motifV2_1.rdf"], "motif").items():
        ids = props.get("has_original_id", [])
        if len(ids) != 1 or not re.fullmatch(r"(?:VRM003|MJ001)-\d+", ids[0]) or ids[0] in motifs:
            raise ValueError(f"Invalid or repeated RARAA motif ID: {ids!r}")
        motifs[ids[0]] = about
        by_doi[about] = ids[0]
    scenes = _raraa_rdf_nodes(files["sceneV2_1.rdf"], "scene") if "sceneV2_1.rdf" in need else {}
    outcrops = _raraa_rdf_nodes(files["outcropV2_1.rdf"], "outcrop") if "outcropV2_1.rdf" in need else {}
    return motifs, by_doi, scenes, outcrops


def _raraa_rdf_links(parts, by_doi):
    scene_refs = [p for p in parts if p.startswith("#")]
    motif_ids = []
    for p in parts:
        if not p.startswith("#"):
            if p not in by_doi:
                raise ValueError(f"RARAA part is not a known motif: {p}")
            motif_ids.append(by_doi[p])
    return scene_refs, motif_ids


def raraa_vermelhosa_sites(files):
    nodes = _raraa_rdf_nodes(files["siteV1_1.rdf"], "site")
    for about, props in nodes.items():
        ids = props.get("has_original_id", [])
        if len(ids) != 1 or not ids[0] or len(props.get("siteName", [])) != 1:
            raise ValueError(f"Invalid RARAA site: {about!r}")
        yield ids[0], ids[0], (props.get("municipality") or [None])[0], "unique", None, canonical({
            "site_name": props["siteName"][0],
            "municipality": (props.get("municipality") or [None])[0],
            "condition": (props.get("P44_has_condition") or [None])[0],
            "outcrop_refs": sorted(props.get("has_part", [])),
        })


def raraa_vermelhosa_outcrops(files):
    sites = _raraa_rdf_nodes(files["siteV1_1.rdf"], "site")
    motifs, by_doi, scenes, outcrops = _raraa_rdf_model(files, {"outcropV2_1.rdf", "sceneV2_1.rdf"})
    site_of = {}
    for about, props in sites.items():
        for ref in props.get("has_part", []):
            if ref in site_of:
                raise ValueError(f"RARAA outcrop in two sites: {ref}")
            site_of[ref] = props["has_original_id"][0]
    scene_ids = {about: props["has_original_id"][0] for about, props in scenes.items()}
    seen = set()
    for about, props in outcrops.items():
        ids = props.get("has_original_id", [])
        alias = [i for i in ids if re.fullmatch(r"Af\d+", i)]
        codes = [i for i in ids if i not in alias]
        if len(codes) != 1 or len(alias) != 1 or about != "#" + alias[0]:
            raise ValueError(f"Invalid RARAA outcrop: {about!r}")
        record_id = codes[0]
        if record_id in seen:
            raise ValueError(f"Invalid or repeated RARAA outcrop: {record_id!r}")
        seen.add(record_id)
        scene_refs, motif_ids = _raraa_rdf_links(props.get("has_part", []), by_doi)
        if any(ref not in scene_ids for ref in scene_refs) or len(set(motif_ids)) != len(motif_ids):
            raise ValueError(f"Invalid RARAA outcrop parts: {record_id!r}")
        keys = ("geologicalSupportType", "lithology", "lithologyFormation", "P44_has_condition",
                "surfaceMorphology", "surfaceAppearance", "modificationTerm", "inclinaion",
                "inclinaionStratigraphy", "color")
        attributes = {key: (props.get(key) or [None])[0] for key in keys}
        attributes.update(afloramento_id=alias[0], site_id=site_of.get(about),
                          scene_ids=sorted(scene_ids[r] for r in scene_refs),
                          linked_motif_count=len(motif_ids),
                          linked_motif_id_first=min(motif_ids) if motif_ids else None,
                          linked_motif_id_last=max(motif_ids) if motif_ids else None)
        yield record_id, alias[0], site_of.get(about, ""), "unique", None, canonical(attributes)
    if not seen:
        raise ValueError("Empty RARAA outcrop inventory")


def raraa_vermelhosa_scenes(files):
    motifs, by_doi, scenes, outcrops = _raraa_rdf_model(files, {"outcropV2_1.rdf", "sceneV2_1.rdf"})
    parent_of = {}
    for about, props in outcrops.items():
        code = [i for i in props["has_original_id"] if not re.fullmatch(r"Af\d+", i)][0]
        for ref in props.get("has_part", []):
            if ref.startswith("#"):
                if ref in parent_of:
                    raise ValueError(f"RARAA scene in two outcrops: {ref}")
                parent_of[ref] = code
    seen = set()
    for about, props in scenes.items():
        ids = props.get("has_original_id", [])
        if len(ids) != 1 or not re.fullmatch(r"(?:VRM003|MJ001)_[A-Z]", ids[0]) or ids[0] in seen \
                or about not in parent_of or len(props.get("sceneName", [])) != 1:
            raise ValueError(f"Invalid or repeated RARAA scene: {ids!r}")
        seen.add(ids[0])
        scene_refs, motif_ids = _raraa_rdf_links(props.get("has_part", []), by_doi)
        if scene_refs or not motif_ids or len(set(motif_ids)) != len(motif_ids):
            raise ValueError(f"Invalid RARAA scene parts: {ids[0]!r}")
        yield ids[0], ids[0], parent_of[about], "unique", None, canonical({
            "scene_name": props["sceneName"][0],
            "scene_label": props["has_description"][0] if props.get("has_description") else None,
            "motif_ids": sorted(motif_ids),
            "motif_count": len(motif_ids),
            "outcrop_id": parent_of[about],
        })
    if not seen:
        raise ValueError("Empty RARAA scene inventory")


def _gpkg_point(blob):
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < 29:
        raise ValueError("Invalid GeoPackage point blob")
    magic, _, flags, srs_id = struct.unpack("<2sBBi", blob[:8])
    if magic != b"GP" or srs_id != 4326 or (flags & 0x10):
        raise ValueError(f"Unsupported GeoPackage header or SRS: srs_id={srs_id}")
    env_sizes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
    env_ind = (flags >> 1) & 0x07
    if env_ind not in env_sizes:
        raise ValueError(f"Invalid GeoPackage envelope indicator: {env_ind}")
    wkb = blob[8 + env_sizes[env_ind]:]
    if len(wkb) < 21 or wkb[0] not in (0, 1):
        raise ValueError("Invalid GeoPackage WKB geometry")
    bo = "<" if wkb[0] == 1 else ">"
    wkb_type = struct.unpack(bo + "I", wkb[1:5])[0]
    if wkb_type != 1:
        raise ValueError(f"Expected WKB Point (1), got {wkb_type}")
    lon, lat = struct.unpack(bo + "dd", wkb[5:21])
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError(f"Invalid WGS84 coordinates: ({lat}, {lon})")
    return lat, lon, srs_id


def pleistocene_rock_art(files):
    layers = (
        ("Rock_Art.gpkg", "Rock_Art", "Name", False),
        ("Possible_Rock_Art.gpkg", "Possible_Rock_Art", "Site", True),
    )
    seen = set()
    entries = []
    for filename, table, name_col, possible in layers:
        if filename not in files:
            raise ValueError(f"Missing Pleistocene rock art GeoPackage: {filename}")
        db = sqlite3.connect(":memory:")
        try:
            db.deserialize(files[filename])
            layer_count = 0
            for fid, geom, raw_name in db.execute(f'SELECT fid, geom, "{name_col}" FROM "{table}" ORDER BY fid'):
                site_name = (raw_name or "").strip()
                if type(fid) is not int or fid <= 0 or not site_name:
                    raise ValueError(f"Invalid Pleistocene rock art record in {table}: fid={fid!r}")
                record_id = f"{table}:{fid}"
                if record_id in seen:
                    raise ValueError(f"Repeated Pleistocene rock art record: {record_id!r}")
                lat, lon, srs_id = _gpkg_point(geom)
                seen.add(record_id)
                layer_count += 1
                attributes = {
                    "layer": table,
                    "fid": fid,
                    "site_name": site_name,
                    "possible": possible,
                    "latitude": lat,
                    "longitude": lon,
                    "srs_id": srs_id,
                }
                entries.append((record_id, site_name, table, "unique", None, canonical(attributes)))
            if not layer_count:
                raise ValueError(f"Empty Pleistocene rock art layer: {table}")
        finally:
            db.close()
    for entry in sorted(entries):
        yield entry


def khatm_al_melaha(files):
    seen_ids, seen_dois = set(), set()
    entries = []
    for row in json.loads(files["records.json"]):
        concept_id = str(row["conceptrecid"]).strip()
        zenodo_id = row["id"]
        doi = row["doi"].strip()
        title = row["title"].strip()
        record_url = row["record_url"].strip()
        file_count = row["file_count"]
        mesh_checksum = row.get("mesh_checksum")
        if (not concept_id.isdecimal() or type(zenodo_id) is not int or zenodo_id <= 0
                or not re.fullmatch(r"10\.5281/zenodo\.\d+", doi) or not title
                or record_url != f"https://zenodo.org/records/{zenodo_id}"
                or type(file_count) is not int or file_count <= 0
                or (mesh_checksum is not None and not re.fullmatch(r"md5:[0-9a-f]{32}", mesh_checksum))
                or concept_id in seen_ids or doi in seen_dois):
            raise ValueError(f"Invalid or repeated Khatm Al Melaha record: {concept_id!r}")
        seen_ids.add(concept_id)
        seen_dois.add(doi)
        attributes = {
            "zenodo_id": zenodo_id,
            "concept_doi": row.get("conceptdoi"),
            "title": title,
            "publication_date": row.get("publication_date"),
            "record_url": record_url,
            "mesh_file": row.get("mesh_file"),
            "mesh_checksum": mesh_checksum,
            "mesh_size": row.get("mesh_size"),
            "file_count": file_count,
        }
        entries.append((concept_id, doi, "Khatm Al Melaha", "unique", None, canonical(attributes)))
    if not entries:
        raise ValueError("Empty Khatm Al Melaha inventory")
    for entry in sorted(entries):
        yield entry


def nordbornholm_motifs(files):
    seen = set()
    for row in csv.DictReader(io.StringIO(files["numbered-motifs.csv"].decode("utf-8-sig"))):
        record, panel = row["record_id"], row["panel_id"]
        status, url, digest = row["evidence_status"], row["source_url"], row["source_sha256"]
        valid = (panel in {"H72", "H75"} and re.fullmatch(panel + r"-[0-9]{2}", record)
                 and record not in seen and row["motif_class"] == "ship"
                 and status in {"documented", "possible_sketch"} and re.fullmatch(r"[0-9a-f]{64}", digest)
                 and url.startswith(("https://helleristninger-nordbornholm.dk/", "https://bornholmsmuseum.dk/")))
        if not valid:
            raise ValueError("Invalid or repeated Nordbornholm motif: " + record)
        seen.add(record)
        if status == "documented":
            yield record, record, panel, "unique", 1, canonical(row)


def shfa_archive_documents(files, archived):
    manifest = json.loads(files["gallery-pages.json"])
    lines = files["documents.jsonl"].splitlines()
    if manifest["endpoint"] != SOURCES["shfa_archive_documents"][1] or manifest["count"] != len(lines) or not lines:
        raise ValueError("Incomplete SHFA gallery inventory")
    pages = {page["page"]: page["rows"] for page in manifest["pages"]}
    if (set(pages) != set(range(1, len(pages) + 1))
            or any(not re.fullmatch(r"[a-f0-9]{64}", page["sha256"]) for page in manifest["pages"])):
        raise ValueError("Invalid SHFA gallery page manifest")
    ids, uuids, counts = set(), set(), Counter()
    for line in lines:
        row = json.loads(line)
        item, site, kind = row["id"], row["site_id"], row["type_id"]
        uid = UUID(row["uuid"])
        if (type(item) is not int or item < 1 or item in ids or uid in uuids
                or any(value is not None and (type(value) is not int or value < 1) for value in (site, kind))):
            raise ValueError(f"Invalid SHFA gallery document identity: {item}")
        ids.add(item)
        uuids.add(uid)
        counts[row["gallery_page"]] += 1
        record = f"shfa_{item}"
        if record not in archived:
            attributes = row | {"source_url": f"https://shfa.dh.gu.se/image/{item}"}
            yield record, str(item), f"shfa:site:{site}" if site else "", "unique", None, canonical(attributes)
    if counts != pages:
        raise ValueError("SHFA gallery document counts do not match the page manifest")


def pictish_symbols(files, stone_class="I"):
    def listed_units(container, prefix=()):
        for index, node in enumerate(container, 1):
            position = (*prefix, index)
            if node.tag in {"line", "side"}:
                yield from listed_units(node, position)
            elif node.tag in {"symbol", "symbolUnit"}:
                yield position, node

    data = files["Pictish.xml"]
    if (stone_class == "II" and hashlib.sha256(data).hexdigest()
            != "98b7b63f8e49bcf1aeee5c0fb53f3c0626e11a02b36e98218a0ed21dfff106f5"):
        raise ValueError("Unexpected reviewed Pictish Class II corpus")
    stones = set()
    for stone in ET.fromstring(data).findall(f"./entry/document[@class='{stone_class}']"):
        region = stone.attrib["region"].strip()
        name = stone.findtext("description", "").strip()
        parent = canonical([region, name])
        if not region or not name or parent in stones:
            raise ValueError(f"Missing or repeated Class {stone_class} stone: {parent}")
        stones.add(parent)
        for position, unit in listed_units(stone.find("docText")):
            if any(item.get("reliability") or item.tag == "alternative" for item in unit.iter()):
                continue
            components = [title.text.strip() for title in unit.iter("title") if title.text and title.text.strip()]
            if not components:
                raise ValueError(f"Missing Class {stone_class} symbol title: {parent}")
            record = canonical([region, name, *position])
            yield record, record, parent, "unique", 1, canonical({
                "motif_class": "incised_symbol" if stone_class == "I" else "relief_symbol",
                "period": "early_medieval", "stone_class": stone_class,
                "region": region, "stone": name, "position": position, "components": components,
            })


def apply(db, sources):
    db.executescript(SCHEMA)
    checksums = fingerprint(sources)
    for source_id, files in sources.items():
        record_kind, source_url, terms_url, _ = SOURCES[source_id]
        db.execute("INSERT INTO external_sources VALUES (?,?,?,?,?)",
                   (source_id, record_kind, source_url, terms_url, canonical(checksums[source_id])))
        load = {
            bohuslan.SOURCE: bohuslan.observations,
            **dict.fromkeys(britain.SOURCES, britain.observations),
            **dict.fromkeys(ireland.SOURCES, ireland.observations),
            **dict.fromkeys(sweden.SOURCES, sweden.observations),
            britain.ERA: era_panels,
            **dict.fromkeys(numbered_surveys.SOURCES, numbered_surveys.observations),
            "cardiel_strobel_guichon_2018": cardiel_strobel_panels,
            "twyfelfontein_kinahan_2005": twyfelfontein_kinahan_panels,
            "simanya_gran_2024": simanya_gran_2024,
            "orinoco_riris_2024": orinoco_riris_2024,
            "lower_pecos_steelman_2025": lower_pecos_steelman_2025,
            "kvennavika_mantere_2026": kvennavika_mantere_2026,
            "cova_dones": cova_dones,
            toro_muerto.SOURCE: toro_muerto.outcrops,
            nordbornholm.PANEL_SOURCE: nordbornholm.panel_supplement,
            nordbornholm.H37_SOURCE: lambda f: nordbornholm.observations(f[nordbornholm.SNAPSHOT], nordbornholm.H37_SOURCE),
            "shfa_archive_documents": lambda f: shfa_archive_documents(f, {
                row[0] for row in db.execute("SELECT source_id FROM sources WHERE source_archive='shfa'")
            }),
            "hirada": hirada, "hirada_surfaces": hirada_surfaces, "hirada_scenes": hirada_scenes, "hirada_rocks": hirada_rocks,
            "hirada_sites": hirada_sites, "hirada_zones": hirada_zones,
            "bohuslan_report_16": bohuslan_report_16, "era": era, "moyano": moyano, "raraa_vermelhosa": raraa,
            "raraa_meijapao": raraa, "raraa_meijapao_xml": raraa_meijapao_xml,
            "raraa_jose_esteves_3": lambda f: raraa_rock_sheets(f, "VZE003", (1, 2, 3, 4, 5, 6, 7, 8, 10, 11)),
            "raraa_jose_esteves_7": lambda f: raraa_rock_sheets(f, "VZE007"),
            "raraa_vermelhosa_1": lambda f: raraa_rock_sheets(f, "VRM001"),
            "raraa_jose_esteves_8": raraa_jose_esteves_8,
            "raraa_jose_esteves_19": raraa_jose_esteves_19,
            "finch_kimberley_motifs": finch_kimberley_motifs, "chufin_graphic_motifs": chufin_graphic_motifs,
            "doro_nawas_ras8_o": doro_nawas_ras8_o, "rivero_2024_parietal": rivero_2024_parietal,
            "amakhee_4": amakhee_4, "cantabrique_1911": cantabrique_1911,
            ardales.SOURCE: ardales_2006_reviewed,
            kmr_motif_counts.SOURCE: kmr_motif_counts.observations,
            "pasiega_1913": pasiega_1913, "magdalenian_gus": magdalenian_gus, "kuuku_iyu": kuuku_iyu,
            "kokentau_shelters": kokentau_shelters, "beast_rock_art": beast_rock_art,
            rock_island.SOURCE: rock_island.observations,
            sulawesi.SOURCE: sulawesi.observations,
            "wadi_al_ajal": wadi_al_ajal, "wadi_al_ajal_motifs": wadi_al_ajal_motifs,
            "musayqira_andreae": lambda f: andreae_survey_motifs(f, "musayqira_andreae"),
            "kilwa_sakaka_andreae": lambda f: andreae_survey_motifs(f, "kilwa_sakaka_andreae"),
            "owens_rose_andreae": lambda f: andreae_survey_motifs(f, "owens_rose_andreae"),
            "scrap": scrap, "awunbarna": awunbarna, "rupe_magna": rupe_magna,
            "irish_nms": irish_nms, "rings_in_the_rock": rings_in_the_rock, "lower_amur": lower_amur,
            "seradina_r12": seradina_r12, "unesco_iberian_sites": unesco_iberian_sites,
            "sicg_iphan_rupestre": sicg_iphan_rupestre, "lindosa": lindosa,
            "askeladden_bergkunst": askeladden_bergkunst, "museovirasto_kalliotaide": museovirasto_kalliotaide,
            "askeladden_cup_motifs": askeladden_cup_motifs,
            "askeladden_figure_motifs": lambda f: askeladden_motifs(f, cup_marks=False),
            "kmr_rock_art_se": kmr_rock_art_se, "kmr_ostergotland_motifs": kmr_ostergotland_motifs,
            "kmr_uppsala_motifs": kmr_ostergotland_motifs, "kmr_sodermanland_motifs": kmr_ostergotland_motifs,
            "kmr_vastmanland_motifs": kmr_ostergotland_motifs,
            "kmr_sweden_motifs": kmr_ostergotland_motifs,
            "kmr_sweden_non_cup_motifs": lambda files: kmr_ostergotland_motifs(files, non_cup=True),
            "kmr_sweden_written_cup_motifs": lambda files: kmr_ostergotland_motifs(files, quantity="en"),
            "kmr_sweden_specialist_motifs": lambda files: kmr_ostergotland_motifs(
                files, non_cup=True, non_cup_terms=KMR_SPECIALIST_TERMS),
            "ff_rock_art_dk": ff_rock_art_dk,
            "nordbornholm_motifs": nordbornholm_motifs,
            "pictish_class_i_sproat": pictish_symbols,
            "pictish_class_ii_sproat": lambda files: pictish_symbols(files, "II"),
            "raraa_vermelhosa_sites": raraa_vermelhosa_sites, "raraa_vermelhosa_outcrops": raraa_vermelhosa_outcrops,
            "raraa_vermelhosa_scenes": raraa_vermelhosa_scenes,
            "pleistocene_rock_art": pleistocene_rock_art, "khatm_al_melaha": khatm_al_melaha,
        }[source_id]
        db.executemany("INSERT INTO source_observations VALUES (?,?,?,?,?,?,?)",
                       ((source_id, *record) for record in load(files)))
    if ireland.SOURCES.keys() & sources.keys():
        ireland.verify_links(db, sources)
    if {"kmr_sweden_motifs", "kmr_sweden_non_cup_motifs", "kmr_sweden_written_cup_motifs",
        "kmr_sweden_specialist_motifs", kmr_motif_counts.SOURCE} & sources.keys():
        invalid = db.execute("""
            SELECT motif.record_id FROM source_observations AS motif
            LEFT JOIN source_observations AS site ON site.source_id='kmr_rock_art_se' AND site.record_id=motif.parent_id
                AND site.identity_status='unique'
            LEFT JOIN source_observations AS prior ON prior.source_id GLOB 'kmr_*_motifs'
                AND prior.source_id!=motif.source_id AND prior.record_id=motif.record_id
            WHERE motif.source_id IN ('kmr_sweden_motifs', 'kmr_sweden_non_cup_motifs',
                'kmr_sweden_written_cup_motifs', 'kmr_sweden_specialist_motifs', ?) AND (
                site.record_id IS NULL OR prior.record_id IS NOT NULL
                OR json_extract(site.attributes,'$.lamningsnummer') IS NOT motif.record_code
                OR json_extract(site.attributes,'$.lamningstyp') IS NOT 'Hällristning'
                OR json_extract(site.attributes,'$.aktualitetsstatus') IS NOT 'Bekräftad i fält'
                OR json_extract(site.attributes,'$.antikvarisk_bedomning') IS NOT 'Fornlämning')
            LIMIT 1
        """, (kmr_motif_counts.SOURCE,)).fetchone()
        if invalid:
            raise ValueError(f"Unlinked or repeated KMR motif: {invalid[0]}")
    if "hirada_surfaces" in sources:
        verify_hirada_surface_links(db)
    if "hirada_scenes" in sources or "hirada_rocks" in sources:
        verify_hirada_hierarchy(db)
    if "hirada_sites" in sources or "hirada_zones" in sources or "rock-zone-links.jsonl" in sources.get("hirada_rocks", {}):
        verify_hirada_site_zone_links(db)


def summary(db):
    return {
        source: {"record_kind": kind, "unique_records": unique, "conflicted_rows": conflicts}
        for source, kind, unique, conflicts in db.execute("""
            SELECT source_id, record_kind, sum(identity_status='unique'), sum(identity_status='conflict')
            FROM source_observations JOIN external_sources USING(source_id)
            GROUP BY source_id, record_kind ORDER BY source_id
        """)
    }
