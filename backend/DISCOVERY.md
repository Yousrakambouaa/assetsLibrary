# Logical asset discovery

The existing import pipeline indexes files individually so each path, GUID, hash, importer setting and dependency can be inspected. Physical search deliberately matches literal asset names and original paths. A search for VFX therefore matches directory names and related resources and can miss effects whose names and paths lack that literal phrase.

## Data and endpoints

The additive Alembic revision creates `asset_discovery`. It stores one derived presentation record per indexed entry. Logical IDs are deterministic UUIDs based on physical entry IDs. Existing storage objects and index rows stay in place. The nullable override field is separate from computed fields, is honored by the listing, and is preserved on refresh. A future editor can update it independently.

| Endpoint                                      | Use                                                                                                                  |
| --------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `POST /api/v1/packages/{package_id}/discover` | Refresh an already completed import. Returns counts and elapsed time.                                                |
| `GET /api/v1/logical-assets`                  | List primary candidates and independent resources. Supports `package_id`, `kind`, `role`, `q`, `offset` and `limit`. |
| `GET /api/v1/logical-assets/{id}`             | Read entry identity, package/project provenance, preview capability link and documentation references.               |
| `GET /api/v1/logical-assets/{id}/evidence`    | Read computed and effective classifications, confidence, components, importer and discovery evidence.                |
| `GET /api/v1/logical-assets/{id}/files`       | Page associated physical files, including their minimum reference depth and scan status.                             |
| `GET /api/v1/logical-assets/{id}/references`  | Page indexed and supplemental references, including missing, ambiguous, built-in and unindexed GUIDs.                |

Use `role=all` for all evaluated files or request a specific role such as `supporting` or `uncertain`. Existing `/assets` routes remain the technical file API. The Full Collection UI was outside the scope of this backend task.

## Evidence and grouping

- Discovery reads bounded Unity document headers and selected fields. File IDs connect components to GameObjects and distinguish root components from children. Rooted prefabs can qualify through combined render, physics, behaviour, nested prefab, and project-context evidence. The effect rule prioritizes root-owned effects and explicitly excludes common competing evidence for child-only effects.
- Scene settings plus multiple serialized scene objects or prefab instances qualify as an environment candidate. A single nested prefab can inherit a classified source type after a unique link is established. A serialized data object qualifies when its unattached behaviour points to an indexed script definition. Code is never executed.
- Material and animation records qualify on serialized structure. Fonts use container signatures. Textures, audio and models combine signatures with applicable importer metadata. Sprite metadata and incoming references help distinguish independently useful images from supporting inputs. A standalone role can coexist with membership in one or more other entries.
- The association view uses live indexed edges and separately marked supplemental Unity pointers. Supplemental resolution accepts a unique GUID within the package. The discovery pass preserves ambiguous, built-in and unindexed statuses and leaves the dependency index intact. Breadth-first traversal visits a physical file once per logical entry and retains edges that close cycles or point to an already visited file. Membership is based on references. Ancestor documentation links are contextual and do not establish license applicability.
- The preview field links to the existing capability endpoint for live validation. Classification and a recognized format do not guarantee that a file can be previewed or integrated.

## Verification

Run `alembic upgrade head` with the backend's configured environment. Start the API and find the completed TopDownEngine record via `GET /api/v1/packages`. Refresh that record via `POST /api/v1/packages/{package_id}/discover`. This synchronous request can take tens of seconds on the local archive. Repeat it to verify that the candidate counts and logical IDs are stable.

Request `/api/v1/logical-assets?package_id={package_id}&kind=vfx`. Open Loft Death VFX, inspect its evidence and files, and compare it with a raw `/api/v1/assets?package_id={package_id}&q=vfx` search. Compare the Apple data and pickup prefab entries, including their shared files. Request `role=all` and compare its total with the physical asset count.

## Limits

Discovery uses bounded, heuristic recognition rather than full Unity deserialization. Complex wrappers, runtime or binary references, external Unity packages and understated classifications still require review. Named roles express evidence, especially for demos and variants, and carry no compatibility guarantee. Supplemental links are snapshots from the last refresh. The file/reference walk marks any hit limit, and each file carries its own scan status even when the walk completes. Refresh runs transactionally under a lock on the package, and future import orchestration can call the same service after the physical index is committed.

## TopDownEngine result

Package UUID `ff28840c-9ec5-4111-b716-30a53a5b28c0`. Indexed files before and after refresh totaled **3,691**. The API returned **2,062 curated entries**. Consecutive refreshes took 26.0 and 22.4 seconds and returned identical role and kind counts. The sampled first logical ID stayed stable.

| Presentation role | Count |
| ----------------- | ----: |
| supporting        |   742 |
| independent       | 1,064 |
| primary           |   998 |
| uncertain         |   815 |
| internal          |    67 |
| documentation     |     5 |

Candidate kinds include animation 144, audio 141, character 26, environment 71, equipment 57, font 46, gameplay data 56, material 352, model 110, physics material 3, prop 221, sprite 205, texture 63, ui 548, vfx 19. **878** package files had multiple observed incoming sources, including supplemental links. The physical index reports 3,001 partial scans and 690 scans with status scanned.

Literal physical search for `vfx` returned 75 files. The evidence filter `kind=vfx` returned 19 entries, including `ExplodudesWalkParticles.prefab` and `LoftBulletImpact.prefab`. These counts cover different result sets. The effect category remains heuristic for mixed-purpose prefabs. `KoalaDungeonMovingPlatform.prefab` is grouped with props because its root has a sprite renderer and physics components as well as an effect.

| Entry point                                                                                                 | Kind             | Evidence                                                                               | Sample direct associated files                                                                                                                                                                                            |
| ----------------------------------------------------------------------------------------------------------- | ---------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `TopDownEngine/Demos/Loft3D/Prefabs/Props/LoftDeathVFX.prefab`                                              | vfx              | Owned particle-system or visual-effect component in an effect assembly                 | `LoftBlood.mat`, `LoftMuzzleFlare.mat`                                                                                                                                                                                    |
| `TopDownEngine/Demos/Colonel/Colonel.unity`                                                                 | environment      | Scene settings with multiple scene objects or prefab instances                         | `MMAudioListener.cs`, `MMAutoFocus.cs`, `ColonelChargeWeapon.prefab`, `RoundedCorners10Filled.png`, `ColonelAssaultRifleAutoShoot.prefab`, `SelectionBase.cs`, `ColonelAssaultRifleSecondaryAim.prefab`, `Colonel.prefab` |
| `TopDownEngine/Demos/Colonel/Prefabs/PlayableCharacters/Colonel.prefab`                                     | character        | Rooted rendered prefab with character context and animation, rig or component evidence | `Health.cs`, `ColonelFootstep4.wav`, `WeaponModel.cs`, `Minimal3D_2x1Blue 1.mat`, `Circle.png`, `WeaponAutoAimRadiusCircle.cs`, `CharacterDirectionMarker.cs`, `ColonelFootstep2.wav`                                     |
| `TopDownEngine/ThirdParty/MoreMountains/InventoryEngine/Demos/PixelRogue/Resources/Items/Apple.asset`       | gameplay data    | Unattached serialized MonoBehaviour data with a linked MonoScript definition           | `AppleUse.wav`, `Icons.png`, `Apple.prefab`, `HealthBonusItem.cs`                                                                                                                                                         |
| `TopDownEngine/ThirdParty/MoreMountains/InventoryEngine/Demos/PixelRogue/Prefabs/ItemsPickers/Apple.prefab` | prop             | Rooted rendered prefab with physics, behaviour or prop context                         | `Apple.asset`, `AdventurerItems.png`, `ItemPicker.cs`                                                                                                                                                                     |
| `TopDownEngine/Common/Resources/Achievements/AchievementList.asset`                                         | gameplay data    | Unattached serialized MonoBehaviour data with a linked MonoScript definition           | `AchievementIcons.png`, `MMAchievementList.cs`                                                                                                                                                                            |
| `TopDownEngine/ThirdParty/MoreMountains/InventoryEngine/Demos/PixelRogue/Physics/Bouncy.physicsMaterial2D`  | physics material | Recognized Unity material object record                                                | No associated files detected                                                                                                                                                                                              |
| `TopDownEngine/Demos/Minimal3D/Models/MinimalDude.fbx`                                                      | model            | Model container/geometry signature and Unity ModelImporter metadata                    | No associated files detected                                                                                                                                                                                              |
| `TopDownEngine/Common/Sprites/Materials/ButtonPromptBackground.mat`                                         | material         | Recognized Unity material object record                                                | `ButtonPromptBackground.png`                                                                                                                                                                                              |
| `TopDownEngine/Demos/Explodudes/Prefabs/VFX/ExplodudesWalkParticles.prefab`                                 | vfx              | Owned particle-system or visual-effect component in an effect assembly                 | `ExplodudesFootstepsMaterial.mat`                                                                                                                                                                                         |
| `TopDownEngine/Demos/Explodudes/Prefabs/Level/ExplodudesCrate.prefab`                                       | prop             | Rooted rendered prefab with physics, behaviour or prop context                         | `Health.cs`, `ExplodudesCrate.cs`, `MMF_Player.cs`, `ExplodudesCrateMaterial.mat`, `ExplodudeCrate.fbx`, `LoftShotgun.wav`                                                                                                |
| `TopDownEngine/Demos/Colonel/Prefabs/Weapons/ColonelAssaultRifleAutoAim.prefab`                             | equipment        | Rooted equipment prefab with behaviour and rendered, nested or physical components     | `WeaponAim3D.cs`, `LoftSmokeMaterial.mat`, `LoftUIReticle.prefab`, `LoftBulletImpactParticle.mat`, `MMF_Player.cs`, `LoftBulletImpactSpriteMaterial.mat`                                                                  |

The Apple data and pickup prefab are distinct entry points and can participate in each other's dependency graph. Their walks returned seven unique files each. The Colonel scene walk returned 300 files, 20 missing references and 19 supplemental GUIDs without an indexed target in scope. `MinimalDude.fbx` has ModelImporter metadata and a binary FBX signature, with partial physical dependency coverage. Its classification conveys an independently inspectable model candidate.
