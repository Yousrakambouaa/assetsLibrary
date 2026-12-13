# Engine-independent preview verification

## TopDownEngine coverage

The provider sweep evaluated all 2,062 curated logical entries against the existing TopDownEngine 4.1 import. Completed means the provider returned usable preview data or an artifact. Font and audio counts reflect server validation. Browser font rendering and codec playback are separate checks.

| Logical kind | Completed | Total | Output |
| --- | ---: | ---: | --- |
| Sprites | 205 | 205 | Original raster asset, which may be a sprite sheet |
| Textures | 63 | 63 | Aspect-preserving raster preview |
| Props | 65 | 221 | Exact sprite crop |
| Characters | 11 | 26 | Exact sprite crop |
| Equipment | 22 | 57 | Exact sprite crop |
| Animations | 82 | 144 | Timed sprite frames |
| Fonts | 46 | 46 | Original font bytes for the card sampler |
| Audio | 140 | 141 | Original audio content, with duration available for supported WAV files |
| Models | 16 | 110 | Cached geometry thumbnail |
| Physics materials | 3 | 3 | Friction and bounce summary |
| Gameplay data | 36 | 56 | Recognized item or achievement properties |
| Materials | 0 | 352 | Requires a material preview provider |
| UI | 0 | 548 | Current provider does not compose Unity UI hierarchies |
| Environments | 0 | 71 | Requires scene rendering |
| VFX | 0 | 19 | Requires effect simulation |
| **Total** | **689** | **2,062** | One audio source failed validation. Other incomplete entries were unsupported. |

The sweep took 84 seconds on the audit host, including file reads and mixed cache hits. This is a local batch observation. Individual live API checks through the job queue returned Apple in roughly 0.46 seconds and Adventurer Blue Walk in 0.19 seconds. Minimal Dude returned its cached thumbnail in 0.21 seconds. These timings include polling. An isolated empty-cache run measured 146 ms for Apple, 96 ms for Adventurer Blue Walk and 58 ms for Minimal Dude. The next two artifact-cache reads took 28–38 ms for the sprite cases and 13–14 ms for Minimal Dude. These reads include source fingerprinting. A regression test checks that edits to dependency bytes change the artifact key and that a matching key reuses the generated output.

- Apple yielded an 8×8 PNG with 27 nontransparent pixels. Adventurer Blue Walk yielded four 8×8 frames at 0, 62.5, 125 and 187.5 ms, with the authored 250 ms loop period. Coin, Koala and Minimal Wall 2D 24 also produced sprite crops.
- Lato Thin passed font validation. Apple Use returned a 2.304 s duration. Bouncy returned friction 0.4 and bounciness 1. Apple gameplay data linked its pickup prefab, and the achievement list reported five entries.
- Minimal Dude has no external material remap in its FBX sidecar. Some owning prefabs reference both the FBX and a Unity material. Standalone thumbnails use neutral geometry. The renderer does not resolve Unity material or texture bindings, OBJ MTL files, multiple FBX meshes or unsupported mesh formats. The existing viewer remains available.
- Loft Death VFX returned unsupported. The first-frame and animation readers reject incomplete or ambiguous references. The animation provider supports one serialized sprite track and keeps the authored loop flag.

## Manual browser walkthrough

Use the running ARCA frontend with the updated backend and the existing TopDownEngine import. Start from **All Assets** and confirm **Reusable Assets** is selected.

1. Search **Apple.prefab**. Check that the card displays the individual apple with transparency and recognizable pixels. Open the Inspection Room and expand **Advanced Details** to see associated files.
2. Search **AdventurerBlueWalk.anim**. Confirm the card has a still frame. Hover or select **Play animation**, then pause. Scroll it out of view during playback. Turn on reduced motion and confirm only explicit playback starts the loop.
3. Search **Coin.prefab** or **Koala.prefab** for another sprite. Filter to **Fonts** and look for Lato Thin. Open it to confirm the existing interactive font inspector is accessible.
4. Filter to **Audio**. Play Apple Use and start a second audio card. Check that the first stops and that the Apple Use card shows approximately 2.3 seconds.
5. Search **MinimalDude.fbx**. Check the **Geometry only** label and open the interactive viewer. Return to the listing and verify the cached image is reused.
6. Search **Bouncy.physicsMaterial2D**, **Apple.asset**, and **AchievementList.asset** to review the summaries. Search **LoftDeathVFX.prefab** for a truthful unavailable state. Switch to **Technical Files** to confirm the original files are accessible.

The headless Chrome session did not return rendered DOM in this environment. The walkthrough is a manual verification checklist. Server tests validated artifact bytes, and frontend interaction tests exercised the controls without confirming real-browser output.

## Cache behavior

The logical manifest API exposes pending, processing, completed, failed and unsupported states. Generation uses two bounded in-process workers with a 32-job admission limit. Jobs are recreated on demand after a process restart. PNG artifacts and their manifests persist in managed storage under content-addressed keys. Source bytes, sprite sheet bytes, original sidecars and the generator version determine artifact identity. Indexed entry revisions invalidate in-memory results and short-lived job results limit staleness when resolving dependency changes. Source-size, image-pixel, frame-count, mesh and output-size limits bound each job. The cache has no automatic disk pruning or cross-process queue coordination in this version. A later Unity provider can emit the same manifest and artifact formats.
