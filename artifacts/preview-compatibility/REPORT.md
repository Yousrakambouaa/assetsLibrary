# Task 12.7A — Preview compatibility audit

## Diagnosis

The 116 blocked prefabs were rejected by ARCA's staging preflight before Unity imported them. This establishes staging and reconstruction as the immediate limits. The two authentic renders from Task 12.6 establish that Unity 6000.3.24f1 can render some of this package in Built-In. The third staged asset, Feedback Demo Sparks, returned an empty capture, so it is a separate runtime or capture investigation. No Editor version change, package installation, rendering run, source edit, application change or script execution was performed for this audit.

## Package provenance and compatibility

The stored TopDownEngine/readme.txt identifies **TopDown Engine 4.1**. The publisher dates it to September 2024, lists **Unity 2022.3.23f1 or higher**, and says the demo cameras use Cinemachine 3 by default, with Cinemachine 2 supported. The 4.2 release introduced the Unity 6 API update and a Unity 6 minimum. This makes 2022.3.23f1 a useful historical comparison target if a specific incompatibility later survives preparation. The current installation is 6000.3.24f1 and already produced working native particle captures. No exact original project Editor patch can be recovered without ProjectVersion.txt. [Publisher release history](https://topdown-engine.moremountains.com/topdown-engine-releases)

The v4-era demos are consistent with Built-In. Local materials reference Standard, additional Built-In shader IDs, and included legacy shaders such as MMToon. The scan found no SRP requirement in the inspected dependency closures. The package contains no project package manifest, package lock, project version file or render-pipeline assignment. URP, HDRP and VFX Graph package defines in the bundled shared tools are optional integration evidence. They do not establish a requirement for these effects. [Publisher pipeline documentation](https://topdown-engine-docs.moremountains.com/index.html)

The package's readme explicitly calls for **2D Tilemap Extras** for certain demos. The release history also identifies **AI Navigation**, which entered the project in 4.0. Assembly defines and source namespaces establish integration with Cinemachine, Input System, Post Processing, TextMesh Pro and Unity UI. The defines express feature gates or minimums, so the exact package versions and requirements per demo remain unresolved. None of the blocked particle entries was observed failing a Unity package resolution step. [Publisher installation notes](https://topdown-engine-docs.moremountains.com/install.html) · [Publisher release history](https://topdown-engine.moremountains.com/topdown-engine-releases)

## All 116 blocked particle prefabs

First rejection from the prior preflight ledger. The last columns count distinct prefabs in each category and overlap.

| Reason | First rejection | Root evidence | Raw dependency closure |
| --- | ---: | ---: | ---: |
| Importer metadata restriction | 80 | 80 | 92 |
| Script-bearing prefab | Joint allowlist rejection below | 99 | 99 |
| Unsupported native component | 29 jointly with scripts | 93 | 99 |
| Shader outside ARCA's Standard-only policy | 7 | 0 | 102 |
| Unresolved dependency GUID | 0 | 31 direct | 51 |
| Ambiguous same-package GUID | 0 | 0 | 0 |
| Confirmed render pipeline incompatibility | 0 | 0 | 0 |
| Confirmed missing Unity package in the visual closure | 0 | 0 | 0 |
| Other screening restrictions | 0 | 0 | 76 |

All 80 root sidecars have a matching GUID and use NativeFormatImporter. Forty-eight have just the importer, GUID and format version fields. Thirty-two add timestamp and license fields. ARCA requires PrefabImporter before examining the prefab components. This is an ARCA schema restriction. Unity acceptance of those sidecars in a preview project was not tested.

The audit followed all same-package GUID references in serialized prefab, material, shader, animation, and controller data and sidecars without executing code. It stopped at executable files. This raw closure intentionally includes nonvisual dependencies, unused material properties and nested gameplay objects. A match is an exposure, not a claim that every dependency is required to reproduce the visuals or that passing the screen guarantees visible output. There are 25 distinct unresolved GUIDs across 51 roots. None was found under the same GUID in any indexed package. Missing project/package records, omitted source resources, and unused slots can all account for individual misses.

Overlaps include 98 script plus native, 82 metadata plus script, 79 metadata plus shader, and 50 shader plus unresolved reference. The other category includes unsupported TGA, controllers and clips, FBX media markers, unsafe paths where detected, and raw closures that would exceed the staging file limit if all references were required. See [per-prefab matrix](matrix.csv) and [per-prefab evidence](blockers.json).

## Representative reconstruction cases

| Entry | Verified source evidence | Why the current preview is incomplete |
| --- | --- | --- |
| Minimal Dude | Standalone mesh, explicit Minimal Character renderer assignment to its cyan Standard material, and distinct Start Screen scene variants with a shared normal texture. | The standalone FBX has no external remap for the cyan variant. The resource exists and is assigned in context. A general resolver must retain variant provenance instead of selecting a similarly named material. |
| Explodude Crate | Mesh with UVs, and a Tanks renderer assignment whose MMToon material uses the original 16×16 diffuse PNG and an available toon ramp. | ARCA's browser approximation preserves diffuse tint and point filtering. The toon ramp and rim model need conversion. A separate MainTex GUID is missing, but the inspected shader samples Diffuse for the visible base color. This is both a real missing reference and a case where raw closure overstates the impact on the supported preview. |
| Colonel | Body FBX, a skinned renderer with 76 bone references and 11 FBX material subasset slots, plus separately indexed rifle and shotgun meshes. | The verified body preview is geometry-only. Subasset ID mapping, bind poses, per-slot material/texture reconstruction, and prefab overrides are unresolved. The evidence does not establish that all original textures are missing. |
| Loft Suit and Loft Tie | Importer remaps and prefab renderer assignments point to different materials in the existing source. | A blanket neutral material or single importer-default material loses verified renderer-specific variants. The current browser mappings cover reviewed fixtures instead of resolving arbitrary context. |
| Koala Plasma Ammo Based and Tank Cannon Bullet | Native particle records coexist with projectile, pooling, weapon, health and feedback behaviours. Both use legacy prefab metadata. | Their authored visual subset can be investigated separately. Shot timing, impact, pool reuse and targeting are gameplay-dependent and should not be implied by a native-only capture. |

[Appearance evidence](../studio-review/appearance-evidence.json) · [Previous crate and Colonel investigation](../render-review/REPORT.md)

## Safe visual-only reconstruction boundary

A future feasibility pass can construct fresh derived objects with a trusted parser rather than importing a raw script-bearing prefab. It would resolve local file IDs, parent/child transforms, nested prefab overrides, material slots, mesh and sprite references, skinning and verified native emitter references. The reconstructed graph would allow only supported visual components and native animation bindings. Animation events, state behaviours, scripts, assemblies, scripted importers and executable callbacks stay excluded. Collision, triggers, physics bodies and audio/UI behaviours need separate handling and should never be inferred as visual requirements. Emitters relying on collision geometry, a moving parent, custom simulation space, or sub-emitters need those dependencies verified before a preview can be called complete.

Loft Death VFX has four play-on-awake flags disabled and already renders under explicit native simulation. Therefore the flag alone is not evidence of scripted visuals. Feedback Demo Sparks has play-on-awake enabled and returned no visible particles in the isolation test. Its cause remains unresolved. The package's MMF_Particles source makes explicit Play and Emit calls, and the inspected weapons contain MMF_Player components. Effects that need event-driven emission, projectile movement, impacts or pooling can show a labeled static or native-motion subset where available. A faithful gameplay timeline cannot be claimed from those serialized links alone.

## Opportunity sizing

These are candidate pools and screening bounds, not projected successful renders and not additive.

- Metadata handling affects 80 roots and 92 raw closures. Seven screen as metadata-only in the raw ledger. Koala collection color variants and Minimal3D explosions are good positive controls.
- Additional shader support affects 102 raw closures. Three screen as shader-only, including Explodudes Walk Particles and Deadline Explosion. Built-In shader ID support should be evaluated separately from custom shader translation.
- Safe visual-only reconstruction affects up to 99 raw closures with MonoBehaviour records. Native component handling affects up to 99, with 98 shared. Neither change alone has a root that screens clear at the full raw closure level. Pruning unrelated gameplay resources could uncover a smaller, higher-value visual subset.
- Improved dependency resolution can make some of the 51 unresolved closures partial by proving an absent slot is unused or nonvisual. Same-GUID recovery from another indexed package produced zero matches. The upper bound of 65 prefabs without an unresolved GUID still includes other blockers.
- No additional preview is currently attributable to a different Editor version, an SRP switch, or installation of a Unity package. Compare the existing Unity 6 Built-In renderer with the documented 2022.3 baseline only after a small, known-complete visual fixture passes preflight and still reproduces a Unity-side failure.

### Counterfactual preflight

A diagnostic reran the unchanged production checks for all 116 entries while substituting the legacy importer header in memory only. It staged nothing and did not launch Unity. **Seven** entries passed every remaining check. **100** next failed on prefab components and **nine** on shaders. The seven are Koala Collection Explosion Red, Blue, Green and Yellow, Minimal3D Explosion, Minimal3D Coin Explosion, and Minimal3D Collection Explosion. These are confirmed staging candidates under the hypothetical normalization, with render compatibility and playback still to be verified.

Of the original 29 component-first rejections, 28 contain both MonoBehaviour and disallowed native types, and one contains MonoBehaviour alone. Of the 102 shader-affected closures, 14 reference only Built-In shaders outside Standard, and 88 include a custom shader. Forty raw closures exceed 32 files if all references are kept. Ten roots have an unresolved GUID in a material, and 48 have one in prefab data. Those subsets overlap, and a material GUID in an unused property may be irrelevant to a supported shader path.
