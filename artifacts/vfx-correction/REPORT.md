# VFX visual regression correction

## Source and regression findings

The earlier Loft Death VFX preview used a dark backdrop. The later 56-frame WebP cache used the neutral grey backdrop intended for ordinary assets. It still advanced through its original captured timing in the browser, but the changed background reduced separation for its light particles. The active manifest referenced the newer grey artifact, so the older hand-framed dark capture was no longer the one displayed.

The four Koala collection prefabs have white initial particle tints and disabled Color over Lifetime modules. Their distinct visible hues come principally from the referenced variant materials. Each authored material has a white base color and Standard emission enabled. The inspected variant render state is opaque with source blend One, destination blend Zero, and depth writes on. Its serialized emission levels include channels above 1. The previous ARGB32 path rendered with HDR disabled. Separate channel clipping at display range explains why the blue, green and yellow variants lost much of their color despite correct material GUID resolution.

The corrected worker renders particles into a half-float target on a dark studio backdrop, then compresses the highlight range using a common scale across RGB channels after Unity's shader and blend evaluation. It leaves source tints, gradients, material assignments, alpha and blend modes untouched. It retains the original 24 samples per second and uses one framing crop across the animation sequence. Poster selection combines foreground coverage with visible color. Ordinary assets retain their existing neutral capture path and collection CSS.

New VFX cache keys include the capture revision. Only the nine reviewed queue results are repointed after generation. The previous immutable artifacts remain available for comparison, and no imported code runs.

[Source materials and particle settings](source-evidence.json) · [Unity batch log](unity-motion.log)

## Visual verification

Unity regenerated all nine effects in a 227.36-second cold batch. Chrome loaded each new sequence in the collection and opened every effect in the Inspection Room. Sampled browser recordings demonstrate playback. They are not a sustained display-frame-rate benchmark. Frame counts and durations stayed the same as the previous cached captures.

All nine decoded sequences retained measurable particle bounds inside the 512×512 frame across their complete timelines. Loft remains a sparse ember burst. Its final playback keeps the full trajectory in view and uses a common backdrop-relative contrast gain for the sparse signals. Its separate close-up poster shows 2,536 measurable foreground pixels versus 311 in the rejected poster at the same 512×512 output size. The red, blue, green, and yellow Koala variants are visually distinct in the final captures. The peach/orange particles common to the variants are from the original shared Loft Collection Explosion material. The native Apple sprite, Adventurer Blue Walk animation, Minimal Dude model poster and Loft Blood material poster returned their previous completed artifact URLs.

The 16 focused backend regression tests passed, including the poster-selection regression. The approved card CSS was not edited. Older cache artifacts remain available for before-and-after review.

[All nine corrected posters](contact-sheet.png) · [Before and after pixel evidence](comparison.csv) · [Complete sequence bounds](sequence-bounds.csv)

### Browser recordings

- Loft Full Collection [before](../vfx-review/collection.gif) and [after](full-collection-loft.gif)
- Koala color variants [before](../legacy-preview-review/koala-collection.gif) and [after](full-collection-koala.gif)
- Minimal3D collection [before](../legacy-preview-review/minimal-collection.gif) and [after](collection-2.gif)
- Loft Inspection Room [before](../vfx-review/inspection-0.gif) and [after](inspect-LoftDeathVFX.gif)
- [Koala Loot](inspect-KoalaLootExplosion.gif)
- Koala Collection [red](inspect-KoalaCollectionExplosionRed.gif), [blue](inspect-KoalaCollectionExplosionBlue.gif), [green](inspect-KoalaCollectionExplosionGreen.gif), and [yellow](inspect-KoalaCollectionExplosionYellow.gif)
- Minimal3D [Explosion](inspect-Minimal3DExplosion.gif), [Coin Explosion](inspect-Minimal3DCoinExplosion.gif), and [Collection Explosion](inspect-Minimal3DCollectionExplosion.gif)
