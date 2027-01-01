# Dataset release workflow

## Local catalogue

~~~powershell
.\.venv\Scripts\python.exe -m research.catalog build
.\.venv\Scripts\python.exe -m research.catalog check
~~~

The builder creates data/catalog.sqlite3 atomically. It validates primary keys, foreign keys, source hashes, date order, the archived trace agreement statuses, original SVG path equality and available raw-file hashes. It reports coordinate issues rather than silently repairing the archived data.

## Hugging Face release candidate

The dataset on Hugging Face is made from the files of the site by `scripts/hub_dataset.py`. The package below was the one before it, and is kept for research on the private catalogue.

~~~powershell
.\.venv\Scripts\python.exe -m research.release build
.\.venv\Scripts\python.exe -m research.release check
~~~

Default destination: data/releases/v0.2.0-draft/.

The package contains:

- figures.parquet: derived geometry and linked metadata, with uncertainty and attribution.
- sites.parquet: recorded locations, including records without coordinates.
- sources.parquet: source metadata and availability status only.
- dual_trace_qa.parquet: comparisons linked to included figures.
- source_frames, scenes, elements, scene_members, element_relations and scene_relations Parquet tables: source-coordinate compositions, element geometry references and explicit scene/component relationships.
- README.md: English dataset card with ten Hugging Face configurations.
- MANIFEST.json: input fingerprints, row counts, quality summary and SHA-256 for every payload file.

No raw images, overlay images, private filesystem paths or source credentials belong in the package. The build withholds known atlas exclusions and geometry mismatches. Other review and disagreement statuses are explicit. The original archive retains every record.

The exporter refuses to overwrite an existing release. Use --output for a separate candidate; change the documented release version before a new public version is created.

## Publication checklist

1. Confirm the final dataset owner, repository name, version and source-attribution policy.
2. Review the quality report, unresolved source/site links, source terms and sensitive location policy.
3. Run all catalogue and release checks. Confirm the exact payload manifest.
4. Authenticate to Hugging Face locally using the account owner's normal login workflow. Never commit access tokens.
5. Upload only the reviewed release directory to a private dataset repository first; verify all configurations, record counts and download hashes. Publish after final review.
6. Record the actual Hub repository ID, immutable revision and release date in the project documentation. Do not invent a DOI or published version.

The initial draft has been built locally; it has not been uploaded.

For ML experiments, make a new source- and site-grouped split. The dataset-card train split is a loading convention, not a scientifically independent evaluation partition.
