import csv
import hashlib
import io
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


INVENTORIES = Path(__file__).with_name("source-inventories")
REGISTRATION_SUFFIX = ".survey.json"


DATASETS = {
    "infiernillo-mosna-2018.csv": (
        "infiernillo_mosna_2018",
        "https://www.academia.edu/39350834/ANTI_NUEVA_ERA",
        "3130c3f454ef3832d0937604d8e0b69ccd0b6cfcdb6f194464990945b26d9d06",
        "painting",
    ),
    "qurini-arenas-2015.csv": (
        "qurini_arenas_2015",
        "https://www.academia.edu/13005137/Boletin_SIARB_29_Julio_2015",
        "34c0ee8a3fac20243036db3d4137b523f7307d2c0b015f8262462cd18a71cbcf",
        "painting",
    ),
    "rinconada-boman-ruiz-2007.csv": (
        "rinconada_boman_ruiz_2007",
        "https://elaboremos.com.ar/H-puna-00-completo.pdf#page=70",
        "aa9170d10d14e8d068a5a3e6e07c747f2c2a0ebe3de9a5dc75c41465502d9fde",
        "painting",
    ),
    "ariquilda-briones-chacama-1987.csv": (
        "ariquilda_briones_chacama_1987",
        "https://www.chungara.cl/Vols/1987/Vol18/Arte_rupestre_de_Ariquilda.pdf",
        "a995248dacab830d86836a238c7923556e73ac602b4addf3398141cc8b88df4b",
        "geoglyph",
    ),
    "armintxe-gonzalez-sainz-2020.csv": (
        "armintxe_gonzalez_sainz_2020",
        "https://www.bizkaia.eus/fitxategiak/04/ondarea/Kobie/PDF/7/KOBIE_BAI_8_web-1.pdf",
        "8614e54827208ae4a7adfc2786fcff90851d824910e9d11b89324473f44c0944",
        "engraving",
    ),
    "fuente-trucho-handpas-2018.csv": (
        "fuente_trucho_handpas_2018",
        "https://www.academia.edu/46916548/HANDPAS_5_CUEVA_DE_LA_FUENTE_DEL_TRUCHO_",
        "1f9cd24b933825a47ebb1e4e70ac4efad776fd00edbbe216edeba6bcfa6ae996",
        "painting",
    ),
    "pamparaqay-hostnig-2013.csv": (
        "pamparaqay_hostnig_2013",
        "https://www.rupestreweb.info/cebadapata.html",
        "6c6898423e7f106c3d602040e02a65f591253020ea34e28ba70468847264efba",
        "painting",
    ),
    "cajoncito-grezzana-2022.csv": (
        "cajoncito_grezzana_2022",
        "https://plarci.org/index.php/lazarandadeideas/article/download/1340/1379/6518",
        "98b34ac813406a45c402897de03cfd3a4e551d0e03ebdde87da1cfd98139eba8",
        "engraving",
    ),
    "chucamarca-strecker-taboada-2021.csv": (
        "chucamarca_strecker_taboada_2021",
        "https://siarb-bolivia.org/wp-content/uploads/2022/02/BOLETIN-35.pdf",
        "e926c82071fb8741ae1eb5cec981eb1e5e3b1eb0e652efd5c1c1331431d1aa23",
        "painting",
    ),
    "qelwacocha-van-dalen-gutierrez-2023.csv": (
        "qelwacocha_van_dalen_gutierrez_2023",
        "https://www.academia.edu/113279071/Las_quillcas_de_Qelwacocha_y_el_arte_rupestre_de_Pomacanchi_provincia_de_Acomayo_Cusco",
        "985ce888b0a7cb075caf35b89ea7321abc186ce22da40a7e7e182130ac64ea40",
        "painting",
    ),
    "cantabrian-red-animals-garate-2010.csv": (
        "cantabrian_red_animals_garate_2010",
        "https://www.aranzadi.eus/fileadmin/docs/Munibe/2010001454.pdf",
        "15b6e5ee5826d64bd04f2da680b9ce987f43e651ce38008700a482b622d5d834",
        "painting",
    ),
    "buen-aire-mateo-saura-2005.csv": (
        "buen_aire_mateo_saura_2005",
        "https://www.cervantesvirtual.com/descargaPdf/verdolay-revista-del-museo-arqueologico-de-murcia--0/024301_0001.pdf#page=47",
        "48efe496922ef61b4a32a15d000c47ee8a6cb4cc48ae23d964c36c4ab833f25a",
        "painting",
    ),
    "nepena-miranda-vidal-2022.csv": (
        "nepena_miranda_vidal_2022",
        "https://repositorio.unasam.edu.pe/backend/api/core/bitstreams/437f49d6-3b16-45f9-9c95-8be7a4961a48/content",
        "18c0f088350547979f124814dd83580458dc66d410ef1ba337f081b88630c520",
        "engraving",
    ),
    "iglesiamachay-hostnig-2012.csv": (
        "iglesiamachay_hostnig_2012",
        "https://www.rupestreweb.info/pamparaqay1.html",
        "39d270ed4dbf56e05a05e624ec4a416a03844dbc5f5f6d50cffd13a9767eb870",
        "painting",
    ),
    "tito-bustillo-balbin-moure-1981.csv": (
        "tito_bustillo_balbin_moure_1981",
        "https://uvadoc.uva.es/handle/10324/12634",
        "025411ca5e007251ede18ac3180b84a72db9840dfff70107d46a3d403c620b17",
        "painting",
    ),
    "cogul-rubio-vinas-2022.csv": (
        "cogul_rubio_vinas_2022",
        "https://patrimoni.gencat.cat/es/monumentos/monuments/conjunto-rupestre-de-la-roca-dels-moros-el-cogul/visita-virtual-es/visita-libre/",
        "4967943b6c2eb812d68ec272ea793a75d798dfb4650babf651e48c97294e7c09",
        "painting",
    ),
    "macusani-corani-hostnig-2012.csv": (
        "macusani_corani_hostnig_2012",
        "https://sc4d781a1876a2547.jimcontent.com/download/version/1469480587/module/10801703760/name/Rainer%20Hostnig.pdf",
        "9dd6b3d9acc2c5ff69c5e51878057491fdcce24c5dff7441cd7a265659a739ae",
        "painting",
    ),
    "tarapaca-berenguer-2013.csv": (
        "tarapaca_berenguer_2013",
        "https://www.academia.edu/8284464/",
        "c19686181260370988b683e632dfa27b104bf0aae094d6b6547f4006990ab81e",
        "painting",
    ),
    "chilma-bajo-argoti-2025.csv": (
        "chilma_bajo_argoti_2025",
        "https://revistas.patrimoniocultural.gob.ec/ojs/index.php/Strata/article/download/110/244/1311",
        "99ee67eaae214c93c6505396e5af9c27dfb6a48575debbc4e114206d63e7cda7",
        "engraving",
    ),
    "macashca-tamara-2017.csv": (
        "macashca_tamara_2017",
        "https://repositorio.unasam.edu.pe/backend/api/core/bitstreams/f9f8a626-b7c1-469c-8227-e856a7744673/content",
        "4683ed2461edd9ca6cd8cc03f04500f5929696afd77aa9f05a3842f2af7ec2b2",
        "painting",
    ),
    "las-monedas-wisher-2024.csv": (
        "las_monedas_wisher_2024",
        "https://doi.org/10.1017/S0959774323000288",
        "027e22b48316b4e4f0a00053935d3182f09f3b3db7acd5e2b0e31a1ff8d4bcf1",
        "charcoal_drawing",
    ),
    "cova-dels-cavalls-villaverde-2002.csv": (
        "cova_dels_cavalls_villaverde_2002",
        "https://www.academia.edu/61517446/La_Cova_dels_Cavalls_en_el_Barranc_de_la_Valltorta",
        "046e46eef457dcff6979602b1ad49d81409aea817a532ea08fc9ef1f905c487b",
        "painting",
    ),
    "covaron-pedroses-martinez-2020.csv": (
        "covaron_pedroses_martinez_2020",
        "https://oai.e-spacio.uned.es/server/api/core/bitstreams/930dd056-ef32-4dff-a2da-3c268800b793/content",
        "9e7fbb17bc069e560ad73b1a505e04fefc9d8cded180a6eda65e5f59cbfe0838",
        "painting",
    ),
    "remosillo-baldellou-1996.csv": (
        "remosillo_baldellou_1996",
        "https://revistas.iea.es/index.php/BLK/article/download/744/743",
        "e447aaad3d9ac9cf144c29f71f163db62cced21d9b0e8bc111325ceb49fc7b0d",
        "painting",
    ),
    "rocotuyoc-norabuena-2020.csv": (
        "rocotuyoc_norabuena_2020",
        "https://repositorio.unasam.edu.pe/backend/api/core/bitstreams/ecd010e6-9a7b-4082-9fa2-a7a1639946ef/content",
        "9dc1293233cfc6b35294156f17648567d7f16eed4ee932cc1a475d7ab85cbd2b",
        "painting",
    ),
    "maltravieso-collado-2022.csv": (
        "maltravieso_collado_2022",
        "https://www.academia.edu/123257121/ARTE_RUPESTRE_PALEOL%C3%8DTICO_EN_LA_CUEVA_DE_MALTRAVIESO_C%C3%81CERES_ESPA%C3%91A",
        "b9261b8487498f39ab38bda51258ad30be00fe8cd82fd02b3c8c98bb0acf79b3",
        "painting",
    ),
    "pangoa-van-dalen-2012.csv": (
        "pangoa_van_dalen_2012",
        "https://doi.org/10.70748/ba.11.2012.211",
        "61320b9e95a702b295c2ee9feda1217955e1feaa8303bae635584d238a702849",
        "engraving",
    ),
    "sasaima-martinez-2006.csv": (
        "sasaima_martinez_2006",
        "https://www.rupestreweb.info/sasaima2.html",
        "a6b36c0447be982c6b44e624e6e98c17d49eb78b66a422d81b089168d93b8215",
        "engraving",
    ),
    "luichupampa-echevarria-castillo-2024.csv": (
        "luichupampa_echevarria_castillo_2024",
        "https://doi.org/10.70748/ba.v10i30.117",
        "91b829695968b517ca729be8b646b6ff2bef6ca3561035d7dfb7edebec4a9fbb",
        "engraving",
    ),
    "monfrague-central-collado-2015.csv": (
        "monfrague_central_collado_2015",
        "https://www.academia.edu/15476961/Corpus_de_arte_rupestre_en_Extremadura_Vol_III_Arte_Rupestre_en_el_Parque_Nacional_de_Monfrag%C3%BCe_el_Sector_Central",
        "3f8f402c02702a8d47372bf07ad5244d6bbd44646a62feafc1c1eb6aaa3e3a9a",
        "painting",
    ),
    "la-sarga-hernandez-2002.csv": (
        "la_sarga_hernandez_2002",
        "https://www.alcoi.org/export/sites/default/es/areas/cultura/museo/descargas/publi_monografias/SARGA_03r_CATALOGO.pdf",
        "fd5ebdb2f35328b065544572f0fcbfcdb2bb530c9016e6fb9e1590884dc8057f",
        "painting",
    ),
    "shunte-rodriguez-2021.csv": (
        "shunte_rodriguez_2021",
        "https://hdl.handle.net/20.500.12672/17892",
        "de3130e40810dab15424cf73cb4d0d6c18e2ba17810333ce6d3892f5eb8d9f62",
        "engraving",
    ),
    "remigia-mas-josep-domingo-2005.csv": (
        "remigia_mas_josep_domingo_2005",
        "https://www.academia.edu/129777849/T%C3%A9cnica_y_ejecuci%C3%B3n_de_la_figura_en_el_arte_rupestre_levantino",
        "a3eb5ea8b342deebe9388e24b79085f49285920cd120c136d0308215d21e4d5f",
        "painting",
    ),
    "jaqkechia-hancco-cusiatau-2024.csv": (
        "jaqkechia_hancco_cusiatau_2024",
        "https://hdl.handle.net/20.500.12918/9506",
        "45d828d4741aa979a5b81642b6db7632eca72940b08d3de6fb45900db7c87c99",
        "painting",
    ),
    "gatico-ballester-2018.csv": (
        "gatico_ballester_2018",
        "https://boletin.scha.cl/index.php/boletin/article/view/596",
        "ea044e11fca7867d6ec7bc012678b8af3dac3199ae01d39214f8dd091bccf109",
        "engraving",
    ),
    "coves-civil-domingo-2005.csv": (
        "coves_civil_domingo_2005",
        "https://www.academia.edu/129777849/T%C3%A9cnica_y_ejecuci%C3%B3n_de_la_figura_en_el_arte_rupestre_levantino",
        "da91b3dc9051aad3d5b9a87b6a27a932c39f63ad5a2240c06a014c4946b08f5e",
        "painting",
    ),
    "saltadora-domingo-2007.csv": (
        "saltadora_domingo_2007",
        "https://www.academia.edu/5638949/Los_Abrigos_VII_VIII_y_IX_de_les_Coves_de_la_Saltadora",
        "215a163c49d447fec3cf181b02d726d242b9d8630062d07a36e47dbc5704db19",
        "painting",
    ),
    "orozas-fauconnier-2024.csv": (
        "orozas_fauconnier_2024",
        "https://siarb-bolivia.org/wp-content/uploads/2024/11/bol38.pdf#page=44",
        "87b51bb1671a5595ef8d405e56b0784230e0fd6834b6659ac1972e219edbfbae",
        "engraving",
    ),
    "central-iberian-signs-triguero-2024.csv": (
        "central_iberian_signs_triguero_2024",
        "https://www.academia.edu/117301964/SIGNOS_RUPESTRES_PALEOL%C3%8DTICOS_EN_EL_CENTRO_PENINSULAR_La_cueva_de_Los_Casares_como_caso_de_estudio",
        "bed972ee5729ed62622b38ff1e11b5e8a899d7013cde59277f8b5b6968ba090e",
        "engraving",
    ),
    "hurtado-ballereau-niemeyer-1999.csv": (
        "hurtado_ballereau_niemeyer_1999",
        "https://www.chungara.cl/Vols/1999/Vol31-2/Los_sitios_rupestres_del_valle_del_rio_Hurtado.pdf",
        "96b3e0a763f61b26b53aac7400f8724909e841ede3bc91a7c52ce0d3f7132d26",
        "engraving",
    ),
    "pangal2-vera-1982.csv": (
        "pangal2_vera_1982",
        "https://www.mhnv.gob.cl/sites/www.mhnv.gob.cl/files/2021-11/1982%20%28Vol.%2015%29.pdf#page=11",
        "6037d6750491f30fe7df8f00bec23ff8668372139b115b707edff2e3b401579b",
        "engraving",
    ),
    "castle-hot-springs-wright-2026.csv": (
        "castle_hot_springs_wright_2026",
        "https://www.academia.edu/169489537/A_Study_of_Indigenous_Rock_Imagery_at_Castle_Hot_Springs_Castle_Creek_Central_Arizona",
        "add5a3c3f8f0ce50e9f6b74d509a04c6b23441616f334cf41a01ed6abc61a9f8",
        "engraving",
    ),
    "los-casares-triguero-2024.csv": (
        "los_casares_triguero_2024",
        "https://www.academia.edu/117301964/SIGNOS_RUPESTRES_PALEOL%C3%8DTICOS_EN_EL_CENTRO_PENINSULAR_La_cueva_de_Los_Casares_como_caso_de_estudio",
        "855f5c34cd8ff2bfc6697f55b142993ea254ebc49ae0f952e65a50f58ce17cd4",
        "engraving",
    ),
    "la-griega-corchon-2012.csv": (
        "la_griega_corchon_2012",
        "https://revistas.uned.es/index.php/ETFI/article/download/5358/10267/15328",
        "6d0541f88e439bd61d8b0d04cea5777ba2e1eecab76a75a973c92794a76b83a2",
        "engraving",
    ),
    "catazho-granja-2014.csv": (
        "catazho_granja_2014",
        "https://repositorio.puce.edu.ec/bitstreams/dd4a4b54-f344-42c6-a29c-3cdd6054cfd3/download",
        "f89040f0e7cefec96031ea0e51b457b890da9c1edce42de66b064edb65476500",
        "engraving",
    ),
    "catazho-mosquera-2014.csv": (
        "catazho_mosquera_2014",
        "https://repositorio.puce.edu.ec/handle/123456789/21264",
        "1af6a2c77736ea91def3e596dbead5ebed608a6cd0b073e24eee58096569c20c",
        "engraving",
    ),
    "siega-verde-alcolea-balbin-2006.csv": (
        "siega_verde_alcolea_balbin_2006",
        "https://www.academia.edu/103994607/SIEGA_VERDE_LIBRO_EDITADO",
        "4341c40e42c34256a26983fe4ad082ec31118e994acd1ca9ff9a2776e35280a4",
        "engraving",
    ),
    "alula-guagnin-2026.csv": (
        "alula_guagnin_2026_figures",
        "https://doi.org/10.1111/aae.70015",
        "3afdc5247d431b0d01128353b2cb4879aafe3e0c5e8249d20035716bea429b04",
        "engraving",
    ),
    "gardete-gomes-2004.csv": (
        "gardete_gomes_2004",
        "https://dialnet.unirioja.es/descarga/articulo/1039224.pdf",
        "b2409b2843a76ee87d5c9bce374af4cd5f6529d16195ad56d4b28eb47fd245ab",
        "engraving",
    ),
    "dalakngalarr-james-2017.csv": (
        "dalakngalarr_james_2017",
        "https://press-files.anu.edu.au/downloads/press/n3991/html/ch13.xhtml?page=19&referer=",
        "2527a317102a74a2f9d54f848d71b75d11cd83ab285ad6e9e6204e1683a40be2",
        "painting",
    ),
    "escoural-gdh-numbered.csv": (
        "escoural_gdh_numbered",
        "https://gdh.org/search/?_site=gruta-do-escoural",
        "5f5d15bb5663aed89ac94d4561bc149112690fe265a678c0e0377924cb8c1686",
        "painting",
    ),
    "karnatukul-mcdonald-2018.csv": (
        "karnatukul_mcdonald_2018",
        "https://doi.org/10.1371/journal.pone.0202511",
        "c6cd09a13f2b66f05c6ef5084889a1819c4db1db3559a99219eb8ceebb387278",
        "painting",
    ),
    "borologa-stout-gunn-2019.csv": (
        "borologa_stout_gunn_2019",
        "https://doi.org/10.1080/03122417.2019.1681129",
        "05d5844378e1f783d619120068e06af2790bfe5a76481832343a483f01e8f039",
        "painting",
    ),
    "kybra-gunn-2011.csv": (
        "kybra_gunn_2011",
        "https://www.rswa.org.au/wp-content/uploads/2023/10/ROY20SOC2094.420GUNN20557-58120LOW.pdf",
        "c6b638d75c65366da3edbe51e8552833894e7217bed37c7a7d9693c834d755fc",
        "engraving",
    ),
    "namoradas-gomes-2025.csv": (
        "namoradas_gomes_2025",
        "https://www.museuarqueologicodocarmo.pt/publicacoes/outras_publicacoes/Estudos%20Sobre%20Arte%20Rupestre/EstArteRupestre_artigo7_MVG.pdf",
        "ca4806b0db33a7c7c3a528c2f9b74c6ecba259c695958328be2103c5db931339",
        "engraving",
    ),
    "jose-esteves-80-santos-2025.csv": (
        "jose_esteves_80_santos_2025",
        "https://www.museuarqueologicodocarmo.pt/publicacoes/outras_publicacoes/Estudos%20Sobre%20Arte%20Rupestre/EstArteRupestre_artigo5_ATS.pdf",
        "122b5d5ae8bc27950e24862e49128b9d84dc524e4a288f9be0d2eb666a600a4c",
        "engraving",
    ),
    "fariseu-rock9-aubry-2025.csv": (
        "fariseu_rock9_aubry_2025",
        "https://www.museuarqueologicodocarmo.pt/publicacoes/outras_publicacoes/Estudos%20Sobre%20Arte%20Rupestre/EstArteRupestre_artigo4_TA.pdf",
        "e7b197c8dea6a494f069b69f6cb0b59b4fdc58dadf34faee2c9d2d35245bc057",
        "engraving",
    ),
    "fariseu-santos-2021.csv": (
        "fariseu_santos_2021",
        "https://hdl.handle.net/10400.26/38284",
        "42913d92456f56cfe62b80466cf51adfc1be16b2dc76c667002e6d462fb766e6",
        "engraving",
    ),
    "bangudae-lee-2017.csv": (
        "bangudae_lee_2017",
        "https://www.academia.edu/35760912/Bangudae_Petroglyphs_and_Prehistoric_Whaling_pdf",
        "3cf69cd88e6759984b73ac061002978ff0a2c8b89e0751b5843080388cb8b521",
        "engraving",
    ),
    "nemiscau-vaillancourt-2003.csv": (
        "nemiscau_vaillancourt_2003",
        "https://www.collectionscanada.ca/obj/s4/f2/dsk3/QQLA/TC-QQLA-20920.pdf",
        "d1b20f594bdd6ba75bc7eecf9bd0f10037ae0a3b9c01cab5b7f5a9450cf76bd2",
        "painting",
    ),
    "jebel-rat-bravin-2023.csv": (
        "jebel_rat_bravin_2023",
        "https://www.academia.edu/101724261/Les_cavaliers_du_Maroc_dans_lart_rupestre_du_Haut_Atlas_et_de_la_vall%C3%A9e_du_Draa",
        "2a31e10f813a8024ce5aa10e8d73018c9af24567a221a1d9a3f5a7493b8457de",
        "engraving",
    ),
    "foum-chenna-bravin-2023.csv": (
        "foum_chenna_bravin_2023",
        "https://www.academia.edu/101724261/Les_cavaliers_du_Maroc_dans_lart_rupestre_du_Haut_Atlas_et_de_la_vall%C3%A9e_du_Draa",
        "be436f6e3389699e4452de1cc64b406ae9c0274dcd1dfcefe706c9abf4edcfa8",
        "engraving",
    ),
    "sud-maroc-wolff-ewague-2021.csv": (
        "sud_maroc_wolff_ewague_2021",
        "https://revues.imist.ma/index.php/BAM/fr_CA/article/download/33026/17032",
        "5cb78f513b9ef0d49b2f56cf87d99aed34b5f750f00866cfac574698e6bda11c",
        "engraving",
    ),
    "adrar-metgourine-searight-2001.csv": (
        "adrar_metgourine_searight_2001",
        "https://eprints.bournemouth.ac.uk/381/1/Searight%2CSusan_Ph.D._2001.pdf#page=290",
        "45152503fdaf2508de56189fc8808547134a6fa0c055d8a7179c5d6cbbbd934a",
        "engraving",
    ),
    "oum-aleg-searight-2001.csv": (
        "oum_aleg_searight_2001",
        "https://eprints.bournemouth.ac.uk/381/",
        "89df7183c87f6ee03578193fd6bfc3b51800727781f6c8b4d30361d6e89c5c84",
        "engraving",
    ),
    "ouaoufnoute-ewague-hoarau-2010.csv": (
        "ouaoufnoute_ewague_hoarau_2010",
        "https://www.icomos.org/images/Doc_centre/PDF/INORA/Inora_56_2010_1_small.pdf#page=16",
        "a6b805f7c6e867f90f81ba37f64c83b116134883b2cb2b588ea15391af487fb2",
        "engraving",
    ),
    "demnate-luquet-1967.csv": (
        "demnate_luquet_1967",
        "https://wp-test.insap.ac.ma/wp-content/uploads/2021/09/019-Gravures_rupestres_de_la_region.pdf",
        "828680eaf4ca529c288910b9eacbe9e67a25db69e503ab7c0757ede71e8e7213",
        "engraving",
    ),
    "haut-atlas-ewague-2013.csv": (
        "haut_atlas_ewague_2013",
        "https://doi.org/10.1016/j.anthro.2013.02.003",
        "24bde1c6dba95c2b337b3535c8b87486cf13f5c35cfe12e1199ff1e5656147fa",
        "engraving",
    ),
    "oukaimeden-jodin-1966.csv": (
        "oukaimeden_jodin_1966",
        "https://wp-test.insap.ac.ma/wp-content/uploads/2021/10/003-les-gravures-rupestres.pdf",
        "028102399b905172bd977816421e614d28d1e7ae384f5529bd6502cb4431a064",
        "engraving",
    ),
    "mont-bego-masson-mourey-2015.csv": (
        "mont_bego_masson_mourey_2015",
        "https://www.academia.edu/32072081",
        "3021309714638088f628af8cd28ec56b8bb00aae7a86fa51cd5a50a512dc1be9",
        "engraving",
    ),
    "nawarla-gabarnmang-e1-2017.csv": (
        "nawarla_gabarnmang_e1_2017",
        "https://doi.org/10.22459/TA47.11.2017.11",
        "f5f177cae4f9c99ce62a948babb8a34cef9a25cb71b8d7f6c7e9210231677c7f",
        "painting",
    ),
    "nawarla-gabarnmang-gunn-thesis-2016.csv": (
        "nawarla_gabarnmang_gunn_thesis_2016",
        "https://doi.org/10.4225/03/5923bf596e2ce",
        "4d50821d6145e6038e3d0faedb5ceb0293b4e2bdc308f873f1934846c8312f7b",
        "painting",
    ),
    "namforsen-bradon-2011.csv": (
        "namforsen_bradon_2011",
        "https://umu.diva-portal.org/smash/get/diva2:497241/FULLTEXT01.pdf",
        "d436c0cedad806883f8197159270ff9f9315f2303356d82ae47268bcaced9f3c",
        "engraving",
    ),
    "brandberg-naib5-pager.csv": (
        "brandberg_naib5_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "4fa3ae2d1648aa6ab0e804f3894af2cbca09eb14100120b2e5a4c979d8d07846",
        "painting",
    ),
    "namforsen-laxon-noton-2011.csv": (
        "namforsen_laxon_noton_2011",
        "https://umu.diva-portal.org/smash/get/diva2:497241/FULLTEXT01.pdf",
        "e2267a4a2460b66e049b9565ba5d8a5ab99462ff00b8a0bf77655b31e56bae9a",
        "engraving",
    ),
    "brandberg-naib19-pager.csv": (
        "brandberg_naib19_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "6893322fef7ae331ab71601b6a807e3cdc4fa73bb790606e39e2287f03b1f2a9",
        "painting",
    ),
    "brandberg-naib10-pager.csv": (
        "brandberg_naib10_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "12174c4ba012ea0168ae5b1a3d8bb41802bad6b99f8bf19169b26d1684a75347",
        "painting",
    ),
    "brandberg-naib24-pager.csv": (
        "brandberg_naib24_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "f4aafa334e82dd0d9fdb30591d391bd3f8212b74e1b61981efa050bda52e633f",
        "painting",
    ),
    "brandberg-naib15-pager.csv": (
        "brandberg_naib15_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "607a2e48daa83b42dfa8af0c0db5e8b2a21b2b52a61027598d851d14114ebdc6",
        "painting",
    ),
    "brandberg-naib23-pager.csv": (
        "brandberg_naib23_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "1ea6b1f9b30a92bfbe66b9cbc8cf77d9c4a03df2a493affcc2f53b7afd5ce6fc",
        "painting",
    ),
    "brandberg-naib1-pager.csv": (
        "brandberg_naib1_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "d49bb626e2adc1becfe4df7c571f240751052176471ef1879a6bda5b22d75315",
        "painting",
    ),
    "brandberg-naib13-pager.csv": (
        "brandberg_naib13_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "6829471427005349231586d77825a5f5c5eb1c6dc6e1632a2242ff8764909ba5",
        "painting",
    ),
    "brandberg-raiders1-pager.csv": (
        "brandberg_raiders1_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "6a4cdda33f82a8f65f0dd1d1d9e06a60c14e611cf0f4d99f58f88d67332d3157",
        "painting",
    ),
    "dampier-skew-valley-lorblanchet-2018.csv": (
        "dampier_skew_valley_lorblanchet_2018",
        "https://doi.org/10.3853/j.1835-4211.27.2018.1689",
        "b8b9b74449659e5c103a442cd98448aad015a8ec199242c19b9dce8e6ccf275e",
        "engraving",
    ),
    "punchayhuanca-castillo-2023.csv": (
        "punchayhuanca_castillo_2023",
        "https://repositorio.unasam.edu.pe/backend/api/core/bitstreams/18753564-443c-495b-8ce4-60fd20445991/content",
        "216f6d7ca8033419e4d24122f5de879a296f9bed96aa4612c23c2f426d9e18c3",
        "engraving",
    ),
    "las-labradas-medina-2026.csv": (
        "las_labradas_medina_2026",
        "https://www.academia.edu/181232832/El_palimpsesto_en_Las_Labradas_registro_iconogr%C3%A1fico_de_arte_rupestre",
        "7aba38be23d5e6df9743e965a7762d6f2071a8cebb47814feb77027bee61a3d0",
        "engraving",
    ),
    "brandberg-porters1-pager.csv": (
        "brandberg_porters1_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "9d655aa10089e2afe23588e56196d881a8b7e70fa8bf0a5dddb3f9a85b9d4342",
        "painting",
    ),
    "danish-hand-signs-hansen-2019.csv": (
        "danish_hand_signs_hansen_2019",
        "https://www.academia.edu/44636664/Handtegnets_udstrakte_fingre_En_anderledes_tilgang_til_tydningen_af_bronzealdermotiverne",
        "8f4db85eae04dabeccb87f52740f9fda8202470960fd0854fafd8ff5e546ff8b",
        "engraving",
    ),
    "brandberg-naib6-pager.csv": (
        "brandberg_naib6_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "7ed50d0f1bfb585e42e4ff784c292648795fa6d6f8d0e83ee344cf06329474a1",
        "painting",
    ),
    "brandberg-naib7-pager.csv": (
        "brandberg_naib7_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "113c2a5e7a7cba060bc448c14eb3c9aa9e990cb6d32471e034024a9690eb1859",
        "painting",
    ),
    "brandberg-naib8-pager.csv": (
        "brandberg_naib8_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "ba33985217bdb21c2fd92a0f5605f4706b704b8bf8fcaba47e1b77703a7bf586",
        "painting",
    ),
    "brandberg-naib9-pager.csv": (
        "brandberg_naib9_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "0d9192abe5311b97a826cb20a842014a350838569909d0c0dfce19b319d0dca8",
        "painting",
    ),
    "brandberg-naib17-pager.csv": (
        "brandberg_naib17_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "43efb2b5ca50c9e2c4c0c19e58ec607b93e30ea6897ab91a3397ca84e4359c8d",
        "painting",
    ),
    "brandberg-naib18-pager.csv": (
        "brandberg_naib18_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "ff43f215ac8963aaaa887188c55a165efcb8bcf9da51deff1cda6f65540e6f2c",
        "painting",
    ),
    "brandberg-raiders4-pager.csv": (
        "brandberg_raiders4_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "c37fd3c1362ac12fac1ff0e5dba8e8c3e8abb89ac9cab26b792b282b8b68900e",
        "painting",
    ),
    "brandberg-naib21-pager.csv": (
        "brandberg_naib21_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "86feda8dcda307a5f1a4600e45e1128196dc7527e095f11ff263d54ba4c31d77",
        "painting",
    ),
    "brandberg-naib22-pager.csv": (
        "brandberg_naib22_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "a4d73ef102cc3481d2c7880f414a56e46ff55dfdb8e4a4f96aae683cad3c8625",
        "painting",
    ),
    "brandberg-naib25-pager.csv": (
        "brandberg_naib25_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "49e983dc98e73a876fe593cf21a9f6922725cb43f983d3912f9651fe379ebd79",
        "painting",
    ),
    "brandberg-naib26-pager.csv": (
        "brandberg_naib26_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "85271990618e0ec294bc43fd619b4199bfd4e15d8a4620b5d59956981386cff1",
        "painting",
    ),
    "brandberg-naib27-pager.csv": (
        "brandberg_naib27_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "20e937474f4ac7e2fb5c9accbd8bad28eaeeed95f182cd8ccaafba04faa6dd58",
        "painting",
    ),
    "brandberg-naib28-pager.csv": (
        "brandberg_naib28_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "d0dc4d5f03fe98dcadbe16e5ffc3ef81929b4aa4ebb91f670de507f3f2ca18c7",
        "painting",
    ),
    "brandberg-naib20-pager.csv": (
        "brandberg_naib20_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "8a65a6a31b88e8062e9fa8671cfc7d60026ed804d3ecfe0a7276d2ff2f9ff578",
        "painting",
    ),
    "brandberg-naib2-pager.csv": (
        "brandberg_naib2_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "57de82c03fbbfc5ce0358e4890b44adb1d9a960d9d2dfa45d64c443607047581",
        "painting",
    ),
    "brandberg-naib3-pager.csv": (
        "brandberg_naib3_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "215ebecac354c715bde74e336b8461ba647aa9b0c57ae2904cd013e0432266af",
        "painting",
    ),
    "brandberg-naib12-pager.csv": (
        "brandberg_naib12_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "16b383edff3c70f4bd920c575b2df1c49a799292922258339fe03cb06fa6e68d",
        "painting",
    ),
    "brandberg-naib14-pager.csv": (
        "brandberg_naib14_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "efd85f27b7e6ad017f19364e572968e5d9444602216fd37e69837bab71f5fa47",
        "painting",
    ),
    "brandberg-naib16-pager.csv": (
        "brandberg_naib16_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "cc8775256881f47f29bcbb6f1392f74d9bdad66634646d58cdf85cbf4dfc39e9",
        "painting",
    ),
    "brandberg-maerchen1-pager.csv": (
        "brandberg_maerchen1_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "45f2e5d51152d4b8a33bcf279de8dd58db5a6598f66c59fc8bf6595d2124a793",
        "painting",
    ),
    "brandberg-dome-gwasira-2011.csv": (
        "brandberg_dome_gwasira_2011",
        "https://kups.ub.uni-koeln.de/7976/",
        "ac44024ec506d119466e3b2d5bfc80b0a5882a7a793b0bb324ddfadd2deea9b7",
        "engraving",
    ),
    "erongo-mauran-2019.csv": (
        "erongo_mauran_2019",
        "https://doi.org/10.1007/s12520-019-00787-7",
        "b08cf1a1ebab01a6b78b57a935818f65e9e18ac2f72dfa44cd57d60dd8727d3f",
        "painting",
    ),
    "brandberg-hungorob1-pager.csv": (
        "brandberg_hungorob1_pager",
        "https://hbi.uni-koeln.de/files/media/PDF/Buecher/AP4.pdf#page=56",
        "435f64775a00356f5cb52f5c9ea70203a4db304d437af16186912b9c8da1fb33",
        "painting",
    ),
    "brandberg-hungorob2-pager.csv": (
        "brandberg_hungorob2_pager",
        "https://hbi.uni-koeln.de/files/media/PDF/Buecher/AP4.pdf#page=59",
        "69c03ae947b0c46d902134da9fc4db397319490517e733a6da86f936c56c6211",
        "painting",
    ),
    "brandberg-hungorob3-pager.csv": (
        "brandberg_hungorob3_pager",
        "https://hbi.uni-koeln.de/files/media/PDF/Buecher/AP4.pdf#page=62",
        "f215f60236c47ab73b54d4f311dae8e4393042ad1b321893eea4eaa027488cb9",
        "painting",
    ),
    "brandberg-hungorob4-pager.csv": (
        "brandberg_hungorob4_pager",
        "https://hbi.uni-koeln.de/files/media/PDF/Buecher/AP4.pdf#page=79",
        "6748421a9268afce9e79a40d8f83b05de8f34e58ee9b8468d21e90c65a691b89",
        "painting",
    ),
    "brandberg-hungorob5-pager.csv": (
        "brandberg_hungorob5_pager",
        "https://hbi.uni-koeln.de/files/media/PDF/Buecher/AP4.pdf#page=81",
        "8345139ddce813291d39a625eae6982681b32b70db9c64bcd3f97b13d60e48d5",
        "painting",
    ),
    "brandberg-hungorob6-pager.csv": (
        "brandberg_hungorob6_pager",
        "https://hbi.uni-koeln.de/files/media/PDF/Buecher/AP4.pdf#page=83",
        "2c9fd268124e4eb5d45bf181b56a62b35a2ae30a644b1de02c2d61b607bd7dde",
        "painting",
    ),
    "brandberg-hungorob7-pager.csv": (
        "brandberg_hungorob7_pager",
        "https://hbi.uni-koeln.de/files/media/PDF/Buecher/AP4.pdf#page=85",
        "ac7f398808ecbe13293e601293834080565d701c136e14fc72622a072cae1f96",
        "painting",
    ),
    "brandberg-naib58-pager.csv": (
        "brandberg_naib58_pager",
        "https://doi.org/10.18716/hbi/ap12",
        "c1e19fcad091b926e7747ff00cfbdc9bf222f34f3a84df5206faa4df59decd93",
        "painting",
    ),
}


def load_registrations(directory, legacy):
    datasets = dict(legacy)
    filenames = {filename.casefold() for filename in datasets}
    source_ids = {source_id for source_id, *_ in datasets.values()}
    if len(source_ids) != len(datasets) or len(filenames) != len(datasets):
        raise ValueError("Duplicate numbered survey registration in legacy registry")
    checksums = {}
    for path in sorted(directory.glob(f"*{REGISTRATION_SUFFIX}")):
        name = path.name.removesuffix(REGISTRATION_SUFFIX)
        filename = f"{name}.csv"
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
            raise ValueError(f"Invalid numbered survey registration filename: {path.name}")
        data = path.read_bytes().replace(b"\r\n", b"\n")
        try:
            fields = json.loads(data)
            if not isinstance(fields, dict) or fields.keys() != {"source_id", "url", "sha256", "technique"}:
                raise ValueError("expected source_id, url, sha256 and technique")
            source_id, url, checksum, technique = (fields[key] for key in ("source_id", "url", "sha256", "technique"))
            if not all(isinstance(value, str) for value in fields.values()):
                raise ValueError("registration fields must be strings")
            if not re.fullmatch(r"[a-z][a-z0-9_]*", source_id):
                raise ValueError("invalid source_id")
            parsed_url = urlsplit(url)
            if parsed_url.scheme not in {"http", "https"} or not parsed_url.hostname or re.search(r"\s", url):
                raise ValueError("invalid url")
            if not re.fullmatch(r"[0-9a-f]{64}", checksum):
                raise ValueError("invalid sha256")
            if technique not in {"painting", "engraving", "charcoal_drawing", "engraving_and_painting", "geoglyph"}:
                raise ValueError("invalid technique")
        except ValueError as exc:
            raise ValueError(f"Invalid numbered survey registration {path.name}: {exc}") from exc
        if filename.casefold() in filenames or source_id in source_ids:
            raise ValueError(f"Duplicate numbered survey filename or source ID: {path.name} ({source_id})")
        if not (directory / filename).is_file():
            raise ValueError(f"Missing numbered survey inventory for {path.name}: {filename}")
        datasets[filename] = (source_id, url, checksum, technique)
        filenames.add(filename.casefold())
        source_ids.add(source_id)
        checksums[source_id] = (path.name, hashlib.sha256(data).hexdigest())
    return datasets, checksums


DATASETS, REGISTRATION_CHECKSUMS = load_registrations(INVENTORIES, DATASETS)
SOURCES = {
    source: ("individual_motif", url, url, (filename,))
    for filename, (source, url, _, _) in DATASETS.items()
}


def inventory(source_id):
    filename, = SOURCES[source_id][3]
    data = (INVENTORIES / filename).read_bytes()
    return {filename: data.replace(b"\r\n", b"\n")}


def observations(files):
    (filename, data), = files.items()
    _, _, checksum, technique = DATASETS[filename]
    if hashlib.sha256(data).hexdigest() != checksum:
        raise ValueError(f"Unexpected numbered survey inventory: {filename}")
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        attributes = {
            "motif_class": row["motif_class"] or None,
            "reported_motif_class": row["reported_motif_class"],
            "source_locator": row["source_locator"],
            "technique": row.get("technique", technique),
        }
        for field in ("reported_form", "reported_colour", "reported_phase", "reported_assemblage",
                      "sample_locator", "cams_sample_id", "lab_sample_id", "date_rcybp", "cal_bp_95", "cal_bp_68_3"):
            if row.get(field):
                attributes[field] = row[field]
        for field in ("reported_length_cm", "reported_height_cm"):
            if row.get(field):
                attributes[field] = int(row[field])
        yield (row["record_id"], row["source_code"], row["parent_id"], "unique", 1,
               json.dumps(attributes, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
