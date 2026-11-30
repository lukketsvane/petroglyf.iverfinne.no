# Petroglyf

Hovudprosjekt for nordisk bergkunst: kjeldeinnsamling, forskingsdatabase, vektorisering, kvalitetssikring, kart og formutforsking.

## Lokalt

`helleristninger/` er det lokale forskingsarkivet, med `dataset/figures.jsonl`, `dataset/sites.jsonl`, Parquet-filer, `scientific_record/svg/`, kjeldemanifest, analyse- og sporingsverktøy. `MIGRATION_MANIFEST.json` dokumenterer Git-revisjonen, SHA-256 og manglande råfiler. Arkivet er ikkje offentleg publisert og er ekskludert frå Git.

`Helleristningsatlas/` inneheld den kuraterte atlasgeometrien og dei eksisterande visningsmotorane. Next.js App Router i `app/` rendrar kartet, formutforskinga og dei offentlege JSON-rutene. Råmateriale og uavklarte figurar skal ikkje automatisk overførast dit. Lokalitetar og individuelle figurar er ulike typar registreringar; koordinatar, kjelder, lisensar og kvalitet må bevarast.

## Import

På ei ny maskin med jigsaw-repoet i nabomappa, hent kjelderevisjonen med `git fetch origin main` i kjelderepoet. Frå dette prosjektet:

```powershell
python scripts/import_research.py
```

Importen les forskingsfilene frå `origin/main` utan å endre kjelderepoet sitt arbeidsområde. Han sjekkar Git-objekthashar og råfilhashar, og nektar å overskrive eit eksisterande forskingsarkiv.

## Nettstad

```powershell
npm ci
npm run dev
```

Kart: `http://localhost:3000/`. Formutforsking: `/view/`. Køyr `npm test` mot den aktive utviklingsserveren, eller set `ATLAS_URL` til ei anna utgåve. `npm run build` eksporterer den statiske Next.js-appen til `out/`, som Vercel publiserer frå `main`. Det lokale forskingsarkivet blir ikkje med.

`python scripts/build_register.py` byggjer det offentlege registerlaget frå forskingsdatabasen. Registrerte lokalitetar er skilde frå teikna motiv, med kjelde og oppgjeven koordinatpresisjon.

## Dekningsmål

Alle offentleg dokumenterte helleristningar i Noreg, Sverige, Danmark, Finland, Åland, Island, Grønland og Færøyane. Kartfesting skal byggje på dokumenterte koordinatar, ikkje gjetta plasseringar. Skålgroper, hellemåleri, arkivannotasjonar og uavklarte figurar skal skiljast frå sikre ristningar. Full nordisk dekning er ikkje oppnådd.
