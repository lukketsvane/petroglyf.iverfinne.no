# Development guide

## Boundaries

Work in the local Petroglyf checkout. Pull before editing. Keep the original research snapshot in helleristninger/; build new derived data under data/. Do not commit raw assets, private notes, tokens or generated environments. The jigsaw project is not a dependency of the web app or new research tools after snapshot restoration.

The atlas/ directory contains the existing rendering engines and public data. Keep URLs stable. The Next.js route exposes an allowlist of public JSON files only. Preserve camera behavior, original figure orientation, geographic anchors and existing filter state.

## Research workflow

1. Record source URL, archive, stable identifier, checksum, media type, reported location and attribution.
2. Retain the source as received. Trace and record the processing method and original coordinate system.
3. Review shape fidelity and distinguish archival annotations from carvings. Record exclusions and uncertainty.
4. Rebuild the catalogue and audit changed records. Do not treat an algorithmic agreement score as expert authentication.
5. Regenerate the public register only from validated records using scripts/build_register.py. Do not silently change the meaning of counts.
6. Build a new dataset release candidate, run the checks and document all known limitations.

## Near-term research priorities

- Improve geographic coverage of Denmark, Finland, Åland, Iceland, Greenland and the Faroe Islands using documented sources. Extend the map extent only with real data and documented geography.
- Recover missing source plates and verify checksums, prioritising sources required for review.
- Resolve unlinked figure-to-site records with authoritative identifiers rather than fuzzy guesses.
- Review the 234 known excluded figures, uncertain annotations and independent tracing disagreements; extend documented manual verification.
- Review reported locations and coarse coordinate anomalies.
- Add genuine scale calibration only where supported.
- Prepare a versioned Hugging Face dataset release and a reproducible, source-grouped ML evaluation split.

## Checks and collaboration

Python 3.11 with the pinned research requirements isolates research tooling from global packages. The npm lockfile pins web dependencies. Use the unit tests, full local catalogue/manifest checks, browser regression tests and production build before pushing. Leave unrelated local changes untouched.

Original source-language names and source text are preserved. All new interface text, code identifiers, documentation and release notes are English.

## Scene reconstruction

Retain source frames, individual elements and authored scene memberships independently. Rebuild the local compositions and public scene index with research.scenes export after catalogue changes. See [Scenes](SCENES.md) for evidence and coordinate requirements.
