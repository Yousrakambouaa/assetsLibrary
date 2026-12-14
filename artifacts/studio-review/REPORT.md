# Studio preview review

The eight-asset review uses the real collection and imported TopDownEngine entries. The visual filter operates on this review set. Regular collection search, filters and pagination still use the logical asset API.

## Appearance evidence

- **Explodude Crate** uses the diffuse PNG referenced by the Tanks scene renderer's assigned material. The GLB embeds the PNG. The toon ramp and custom shader behavior are outside this conversion.
- **Minimal Dude** has no external material remap on the FBX. The Minimal Character prefab explicitly assigns its cyan Standard material. The Start Screen renderer assigns a separate green material with its own normal texture. Geometry, prefab color and scene appearance are offered separately.
- **Colonel** remains an unsupported prefab in the collection. The identified T-pose source and related animation files did not establish a verified complete prefab appearance.
- **Loft models** provide additional evidence of importer remaps and renderer overrides. Those assignments are outside the reviewed conversion set.

The reviewed material mappings are scoped to this import. Three.js exports derived GLBs from the reviewed meshes without launching Unity or executing imported scripts. Blender and FBX2glTF were unavailable locally. General multi-slot reconstruction, shader translation, skeletal clips and transparency export remain unverified. See [renderer evidence](appearance-evidence.json) and the [review URL](review-url.txt).

## Browser captures

- [Desktop collection](studio-desktop.png)
- [Mobile collection](studio-mobile.png)
- [Textured crate inspector](d22f2fc4-462b-5087-9102-fcf746334cc7-inspector.png)
- [Minimal Dude prefab color](minimal-dude-prefab-color.png)
