# TopDownEngine VFX review

## Catalog audit

The read-only scan covered 3,691 indexed files. Unity class IDs 198 and 199 were present in 119 prefabs and eight scenes. All 19 existing VFX labels were checked against the worker. Another 100 prefabs contained native particle components while carrying a different discovery label. These include effects embedded in gameplay objects, so the component count does not imply 119 standalone reusable effects.

The staging allowlist admitted Loft Death VFX, Feedback Demo Sparks and Koala Loot Explosion. It blocked 116 particle-bearing prefabs. The first blocker was an unfamiliar sidecar or GUID for 80, out-of-allowlist components for 29, and an unsupported material shader for seven. The direct dependency index lists 576 resolved references, 34 built-in references and 26 missing references across those prefabs. Staging can stop before reaching a later dependency failure.

The scan found 96 sprite-reference animation clips and 32 shader files. These are evidence for follow-up, rather than independent effects by themselves. No dedicated VFX Graph asset, VisualEffect component or TrailRenderer record was found in the scanned Unity YAML. The ledger records built-in particle assemblies independently of their names.

## Implementation boundaries

The worker targets 24 samples per second within a four-second capture budget. It uses one shared bound and crop, deterministic seeds, an authored-duration estimate, a visibility-selected poster and bounded cached WebP frames. Empty lead-in and tail frames are allowed. A fully blank or error-shader capture fails validation. Truncated and naturally looping sources are labeled partial; seamless loops have not been established. Motion controls operate on cached assets. The renderer still uses the native prefab allowlist. It excludes imported scripts, custom shaders and unverified dependencies.

VFX purpose terms rank structurally classified effects with matching authored names. The code does not treat a supporting texture name as effect evidence. Newly eligible structural entries appear when discovery updates their records. The database was not bulk reindexed for this review.

The crate's studio lighting profile is now an appearance option rather than a check for the crate ID in the renderer. The reviewed appearance map and cached crate thumbnail remain asset-specific. Generic Unity material-slot resolution and automatic transparent thumbnail export for arbitrary meshes remain unfinished.

## Captured and reviewed

Unity 6000.3.24f1 completed the three-entry cold batch in 170.719 seconds. Loft Death VFX produced 56 frames over 2.333 seconds (59,202 bytes). Koala Loot Explosion produced 54 frames over 2.25 seconds (34,390 bytes). Both are authentic native one-shot visuals. Feedback Demo Sparks staged successfully and produced no visible particles in this isolated playback. Its trigger behavior remains unverified.

For the 119 particle-bearing prefabs, this review verified two authentic motion previews and zero published partial previews. The allowlist blocked 116 and one produced no visible motion. Across the original 19 VFX entries, two were published, one produced no visible motion, and 16 were outside the staging allowlist. These are review outcomes, not evidence that the other assets cannot ever be reconstructed.

Five repeated cached poster requests per effect returned HTTP 200 in 14–42 ms across both assets. Chrome requested 110 WebP frames on the two-effect collection and 56 on the Loft inspection. The linked GIFs record actual Chrome screenshots and illustrate playback and the inspection controls. They do not measure end-to-end 24 fps display throughput.

- [Collection Chrome recording](collection.gif)
- [Loft Inspection Room Chrome recording](inspection-0.gif)
- [Koala Inspection Room Chrome recording](inspection-1.gif)
- [Catalog audit](catalog.csv)
- [Capture manifests](captures.json)
- [Unity batch log](unity-motion.log)

The focused backend suite passed 13 tests. The two focused frontend preview tests, lint, type checking and the production build passed. The current queue now references the two verified artifacts. The approved neutral grey card design and stored source files were preserved.
