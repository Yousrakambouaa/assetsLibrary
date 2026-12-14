# Preview lifecycle correction

## Findings from the running application

Chrome was connected to the existing ARCA frontend on port 5173 and API on port 8000. The preview endpoint was sampled for Colonel Charge2 Bullet, Apple, Minimal Dude, Loft Blood and Loft Death VFX. All five initially returned pending in 14–19 ms, including entries with existing artifacts. The old native manifest cache lived in API memory and expired quickly. The endpoint waited for native recomputation before looking up an already completed or unsupported Unity result. In the baseline Chrome trace, Colonel returned pending and then unsupported. A separate sample took 2.9 seconds to return the same terminal result.

The original SQLite snapshot contained five completed jobs and 50 unsupported jobs, with no duplicate logical IDs in that snapshot. The API and worker resolved the same workspace. The problem was therefore not a second cache directory or evidence of widespread duplicate SQLite inserts. Polling ran every 650 ms while a result was pending or processing and had no time budget. With Unity enabled and the standalone worker absent, the API had no heartbeat to distinguish offline work from active processing. During the correction, a consumer also marked a new job as an indexed-asset change after taking it from the shared legacy queue. Generator-specific queue tables now prevent new jobs from being claimed by an older consumer.

- [Baseline Colonel Chrome trace](before-colonel-network.json)
- [Corrected API timings](api-timing.csv)
- [Full catalog audit by type](coverage.csv)

## Changes and operational behavior

Native outcomes persist across API restarts and share a reservation with background preparation. Existing Unity artifacts can appear while native evaluation is still warming. The browser polls visible pending cards with a finite backoff and keeps showing any usable preview. An offline worker and unsupported file types have distinct terminal fallbacks. An abandoned Unity lease is recoverable and fails after two abandoned attempts. A configured, enabled Windows Unity provider starts a single managed worker for its workspace. Operators can disable autostart and run the standalone worker instead.

After a successful import or index transaction, ARCA schedules discovery and native preparation in bounded chunks, primary reusable entries first. In the Vault package page, **Prepare previews** enrolls existing packages without reimporting. The package UI reports the native pass and Unity progress separately. The existing TopDownEngine package reached **2,062 of 2,062 entries checked**. Unity can continue to process the eligible remainder. A stale preparation lease was recovered during verification and the checkpoint resumed from 624 entries.

The root preflight rejects unsupported native components, scenes, and unsupported material shaders before creating more Unity rendering work. Only allowlisted source bytes and sidecars enter Unity scratch projects. VFX captures use timed deterministic simulation, preserve the original particle materials, and use one crop for the entire 0.86-second loop. The model importer keeps verified material remaps. Minimal Dude's standalone FBX has no verified external material assignment and is labeled geometry. Its nearby namesake material appears as a separate asset. Exact sprite animation and native media remain available.

## Browser review and coverage

These captures are from actual Chrome running against the local application.

- [Sprite gallery](sprite-collection.png) and [Apple](apple.png)
- [Colonel terminal fallback](colonel-terminal.png)
- [Minimal Dude model and material](minimal-dude.png) and [Loft Blood](loft-blood.png)
- [Loft Death VFX](loft-death-vfx.png) and [motion playback](loft-motion.png)
- [Adventurer Blue Walk](sprite-animation.png)
- [Vault preparation progress](package-progress.png)

The 2,062-entry audit snapshot found **399 authentic visual previews**, **115 partial visuals**, **39 semantic summaries**, **140 playable audio previews**, **275 pending**, **2 failed**, and **1,092 unsupported**. The other imports named TopDownEngine or TopDownEnginek had zero indexed entries. Audio playback is tracked separately from visual coverage. Exact raster assets, authored sprite sequences, rendered font samples, supported material spheres, and native particle captures count as authentic. A sprite extracted from a prefab or a geometry-only model counts conservatively as partial. The preflight sweep rejected 638 further non-renderable candidates without starting Unity for them.

During active preparation, the five named manifest endpoints had median wall times of **65–154 ms** over five requests each. Apple returned its native sprite, Minimal Dude returned Unity geometry, Loft Blood returned the Unity material sphere, Loft Death VFX returned five timed unity frames, and Colonel returned unsupported. The three corrected Unity captures shared a 176.625-second cold batch. This time was separate from browsing. Current coverage, especially for UI, characters, scenes, and unsupported shader families, does not establish marketplace-quality visuals for the full catalog.

Script-bearing prefab reconstruction, skeletal playback and scene rendering remain unverified. Colonel’s scene has 20 missing and 19 unindexed references. Neither imported scripts nor packages were executed to improve coverage. Original stored assets were unchanged. Automated Chrome capture is evidence for review, and user approval is still pending.

## Regression checks

The focused backend run reported 70 tests with one skip. Five importer tests passed after adding the post-index preparation assertion. All 199 frontend tests passed. Lint, type checking, the production build, and `git diff --check` passed. Vite reported a 652 kB minified viewer chunk. The [filtered Unity batch log](unity-batch.txt) records a successful Direct3D 11 batch with Unity Personal.
