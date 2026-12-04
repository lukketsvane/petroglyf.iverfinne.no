# Scenes, compositions and individual motifs

Petroglyf preserves both individual tracings and the larger spatial compositions to which they belong. The scientific catalogue distinguishes what is recorded from what is interpreted.

## Three distinct levels

1. **Source frame:** one documented source image, identified by its source SHA-256. Its coordinate system is native image pixels, with x increasing rightwards and y downwards.
2. **Source composition:** a reassembly of existing traced regions in that frame, using their original crop offsets. It does not assert that every depicted motif belongs to a single archaeological scene. Completeness is unknown.
3. **Observed scene or motif group:** an explicitly authored interpretation with evidence, review status and optional parent scene. A scene can contain other scenes. Individual elements can belong to multiple observed scenes without copying their geometry.

For example, an image showing a group of boats can be preserved as one source composition. An individual boat is an element; its occupants may be independently traced elements linked to the boat by part_of relationships. A reviewer may also define a narrower observed scene containing several boats. Those relationships are not inferred merely because the shapes share a photograph.

## Schema (catalogue version 2)

| Table | Purpose |
|---|---|
| source_frames | Source identity, frame dimensions, coordinate system and coverage status |
| scenes | Source compositions, observed scenes and nested motif groups; evidence and review status |
| elements | Independent element identity, original figure reference or independent manual path, motif class and affine transform |
| scene_members | Many-to-many element membership, with evidence |
| element_relations | Explicit component and cross-source motif identity assertions |
| scene_relations | Explicit cross-source same-scene assertions |
| ingestions, ingested_elements | Validated Figma submissions replayed into the catalogue (version 3); see [Data model](DATA_MODEL.md) |

The element_geometry view resolves an archived element to its canonical figure path, or a manual element to its independently recorded path. Render each path separately with its fill rule and affine matrix (a b c d e f). Combining paths into a single even-odd fill can incorrectly cancel overlapping regions.

For archived, uncalibrated native-pixel crops, the transform is matrix(1 0 0 1 crop_x crop_y). It restores relative position and orientation without rescaling the figure. The builder verifies crop and viewBox agreement. Calibrated or differently transformed geometry must receive a separately validated transform before automatic placement is extended to it.

Reported frame dimensions are joined by source hash. When dimensions conflict with the actual crop extent, the observed extent is retained and flagged. Neither perspective photographs nor source plates establish metric scale on the rock surface. Cross-image same-scene links do not register or stitch the images; that needs independent spatial evidence.

## Authoring reviewed observations

Elements of kind `figma_trace` come only from the ingestion registry and belong to their frame's `candidate_composition` scene; they are a second, unreconciled representation of the source frame, so count one representation per frame, never both. Their geometry never enters research/scene_annotations.json, which is public. Authored scenes and relations may refer to them by element ID.

Add evidence-based observations to research/scene_annotations.json. Existing source compositions and archived elements are generated automatically. Author new scene IDs, a valid frame ID, an optional parent scene ID, kind, review status, description and evidence. Author manual elements with their own path and affine transform. Add scene membership and component relations explicitly.

The accepted relation values are part_of and same_motif_as for elements, and same_scene_as for scenes. A part_of relation connects elements in the same frame. Cross-frame identity assertions are distinct from containment. Nesting must be acyclic. Evidence is required for authored records; candidate status does not imply expert validation.

Do not invent membership, physical coordinates, dates, scale, missing parts or cross-image registrations. Source-language names remain unchanged. Use English for newly authored interpretation and documentation.

## Reproduction

From the repository root:

~~~powershell
.\.venv\Scripts\python.exe -m research.catalog build
.\.venv\Scripts\python.exe -m research.scenes export
.\.venv\Scripts\python.exe -m research.catalog check
.\.venv\Scripts\python.exe -m research.scenes check
.\.venv\Scripts\python.exe -m research.release build
.\.venv\Scripts\python.exe -m research.release check
~~~

The local vector compositions and their checksum manifest are under data/scenes/. The public /scenes/ explorer uses only the existing eligible atlas shapes, with an individually loadable JSON payload for each source frame under public/scene-data/. Each payload retains the exact archived path, native viewBox, affine transform, source attribution and trace-review status. The index includes payload checksums. The workspace can fit the observed geometry, show the full source frame, pan and zoom, isolate individual elements, and export a composition or element SVG with provenance metadata.

The first reconstruction pass includes 3,937 source compositions, of which 3,526 contain multiple archived regions. The database retains 26,260 archived elements; known exclusions are withheld from the composition SVGs and release candidate. There are 98 frames at the legacy 24-region extraction cap. No complete archaeological scene count or reviewed semantic grouping is claimed by this automatic pass.

## Future validation

Review source imagery and scene boundaries, record partial and missing elements, separate modern annotation from ancient motifs, and register multiple source observations only when their correspondence can be documented. Keep the original source, extracted region, interpreted component and scene membership distinct.

## Review workbench

Run research.workbench check to verify the public payload hashes and compare every exported path and transform with the local catalogue. The scenes export also regenerates data/scene-review-queue.csv, covering all source frames. The queue distinguishes reviewable sources from missing originals, and flags major tracing disagreements, dimension conflicts, known exclusions and legacy crop limits. Its order is a practical review priority, not an archaeological confidence ranking. New ingestion candidates are not automatically promoted to the public atlas.
