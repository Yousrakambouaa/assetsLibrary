# Three-asset rendering review

## Explodude Crate

The Tanks scene renderer assigns TankCrateMaterial to the Explodude Crate mesh. The geometry has one exported primitive and 132 UV entries. The original UV ranges are approximately 0.007–0.995 and 0.004–0.996. The assigned MMToon shader samples a 16×16 grayscale diffuse PNG with point filtering, multiplies it by the serialized diffuse tint and evaluates a toon ramp. The assigned material has zero emission force. Its separate MainTex reference is absent, and the reviewed shader's diffuse path uses Diffuse.

The old preview used linear texture filtering, omitted the diffuse tint, and added strong studio fill. The new GLB embeds the original PNG, point filtering and the serialized diffuse tint. It preserves positions, normals and UVs. The toon ramp and rim lighting remain outside the GLB approximation. The thumbnail comes from the Three.js canvas with real alpha. Chrome exercised orbit on the textured model.

## Colonel

The prefab's body SkinnedMeshRenderer resolves to Colonel@T-Pose.fbx and serializes 76 bone references and eleven FBX material subasset slots. The equipment meshes resolve separately to Loft Assault Rifle and Loft Shotgun. The verified viewer displays the source body geometry in bind pose. Prefab-specific material subasset mapping, textures, equipment transforms and runtime pose remain unverified. The prefab stays outside the Unity staging allowlist. Its inspector links to the safe body mesh view.

## Loft Death VFX

Across the five existing 512×512 captures, visible particle bounds span x=53–462 and y=100–415 using a 23-level threshold against the background. A shared 442-pixel crop adds roughly 16% magnification and keeps these bounds in frame. The poster uses the 0.54-second capture. The existing five frames and 0.86-second loop retain their timing. This adjusts the framing of the existing capture sequence. No new Unity simulation was run.
