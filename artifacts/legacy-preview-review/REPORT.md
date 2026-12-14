# Legacy Unity prefab metadata review

ARCA recognizes the legacy store-export prefab sidecar only when it matches the narrow verified schema. It checks the format version, matching GUID, optional timestamp and license, root file ID, and the absence of remapped external objects and nonempty custom fields. Duplicate or unknown fields, malformed documents and scripted importers are rejected. Only the derived scratch metadata is normalized. Prefab serialization and dependency checks still apply after normalization. Original source bytes and sidecars are preserved.

Old metadata-only rejections are reconsidered against the new validator without invalidating completed native, Unity or GLB artifacts. The existing SQLite preview queue retains ownership and retry fencing. The library database schema and neutral collection styling were left alone.

Preflight across all 119 particle-containing TopDownEngine prefabs now admits 10 and blocks 109. Seven previously blocked entries became eligible. Built-In Unity 6000.3.24f1 launched in an isolated scratch project and reported successful captures for all seven entries. The cold batch took 221.328 seconds including Editor startup, asset import and exit. Per-entry capture took 0.740–7.068 seconds. Post-processing independently checks visibility, frame integrity and the output budget before publishing a motion preview.

[Preflight coverage](coverage.csv) · [Unity batch log](unity-motion.log)

## Verified results

| TopDownEngine prefab | Frames | Seconds | Cached frame bytes | Appearance check |
| --- | ---: | ---: | ---: | --- |
| Koala Collection Explosion Red | 54 | 2.250 | 40,884 | Red tint present in part of the sequence |
| Koala Collection Explosion Blue | 54 | 2.250 | 35,884 | Blue tint was not distinguishable in the sampled capture |
| Koala Collection Explosion Green | 54 | 2.250 | 35,886 | Green tint was not distinguishable in the sampled capture |
| Koala Collection Explosion Yellow | 54 | 2.250 | 35,890 | Yellow tint was not distinguishable in the sampled capture |
| Minimal3D Explosion | 57 | 2.375 | 55,206 | Visible debris. Warm material tint is muted in the capture |
| Minimal3D Coin Explosion | 12 | 0.500 | 15,984 | Gold/yellow tint visible |
| Minimal3D Collection Explosion | 51 | 2.125 | 34,418 | Visible burst. Warm material tint is muted in the capture |

All seven captured visible native emission, had nonempty centered poster bounds, and published WebP thumbnails served by the real preview endpoint. The original renderer material GUIDs resolved to their stored materials. Original materials were used, but the output did not consistently preserve their perceived colors. The near-white captures are a rendering fidelity gap, not an importer failure. The existing capture renderer was preserved for this task. First poster requests during this verification took approximately 2.1–3.0 seconds under concurrent load. These are HTTP measurements, not a sustained browser frame-rate benchmark.

Updated cumulative coverage of the 119 particle-containing prefabs is **9 authentic motion artifacts**, including seven from this pass, **1 eligible prefab with no visible capture** (Feedback Demo Sparks, from the previous pass), and **109 blocked in staging**. Authentic here means native captured emission. It does not imply a faithful color match. No visual-only prefab reconstruction or catalog-wide regeneration was performed.

The focused backend regression suite passed 20 tests. It covers legacy format validation, duplicate and malformed fields, GUID mismatches, scripted importers, existing modern sidecars, and one-time replay of old metadata rejections. The Chrome recordings show the filtered Full Collection, the Minimal3D studio selection, and representative entries in the Inspection Room.

[Cached poster contact sheet](posters.png) · [Per-asset verification](verification.csv) · [Motion color samples](local-motion-colors.json)

- [Koala Full Collection playback](koala-collection.gif)
- [Minimal3D collection playback](minimal-collection.gif)
- [Koala Inspection Room playback](inspection-0.gif)
- [Minimal3D Inspection Room playback](inspection-1.gif)
