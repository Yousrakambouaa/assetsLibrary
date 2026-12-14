# Unity static previews

Unity is optional. Regular ARCA installations continue to use native previews and the existing Three.js inspector. To enable static Unity rendering, configure the same database, storage and Unity workspace for the API and worker. Set the options shown in [the backend example environment](.env.example), including the installed Editor executable and `UNITY_PREVIEW_ENABLED=true`. The API starts one managed worker per local workspace by default. Set `UNITY_PREVIEW_AUTOSTART=false` to use a standalone worker under the authorized Windows account, then run `python -m app.services.unity_worker` from the backend directory. The worker also accepts `--once` for a single queue claim. Keep the queue on a local volume shared by the API and worker processes.

ARCA prepares previews after successful import and indexing. Use **Prepare previews** on an existing package in the Vault to start preparation without reimporting. The API queues Unity work only after native evaluation. Exact sprite, audio, font and animation previews keep priority. A model retains its native geometry thumbnail while Unity is queued or if the Unity render fails. The Inspection Room shows Unity provenance and offers retry for failed Unity jobs. The interactive Three.js viewer remains available.

## Scope and safety

The worker stages a bounded subset of indexed assets with original paths and byte-for-byte sidecars, then uses a fresh Built-In scratch project. It combines discovery edges with direct GUID references in supported serialization and importer metadata. Missing, conflicting, cross-package and unsupported inputs stop staging. The worker does not stage custom shaders, scripts, assemblies, native plugins, scripted importers or arbitrary packages. Only the bundled C# renderer is added under Editor. The first release supports static binary FBX, Built-In Standard materials, images needed by those assets, and native prefabs within an explicit component allowlist. Supported particle systems are sampled at several fixed times without gameplay and share one crop across the motion preview.

Unity runs with Package Manager disabled and an inherited environment limited to Windows runtime and licensing essentials. A Windows Job Object bounds memory and cleans up child processes. Input sizes, queue admission, batch size, logs and elapsed time are bounded. This is a data allowlist and process containment boundary. Unity still parses binary and serialized data under the worker account. Run the optional worker under a dedicated low-privilege account or isolated VM for inputs from untrusted sources. The current deployment has no separate process-level filesystem sandbox.

A local SQLite queue tracks leases and survives API or worker restarts. Output keys include the editor and generator versions plus the entry and staged dependency content and sidecars. Reindexing updates queue revisions, while unchanged content resolves to the same cached PNG. Package Manager dependencies, arbitrary shader graphs, script-bearing prefabs, complex scenes, skeletal motion and textured browser export are outside the verified scope.

## Actual TopDownEngine validation

| Asset | Outcome |
| --- | --- |
| MinimalDude.fbx | Unity captured the imported mesh with its imported default material. No external texture or material override was present in its FBX sidecar. [PNG](../artifacts/unity-static-previews/minimal-dude.png) |
| LoftBlood.mat | Unity rendered a Standard material sphere using the original material. [PNG](../artifacts/unity-static-previews/loft-blood.png) |
| LoftDeathVFX.prefab | Unity simulated the serialized native particles and captured them with both original materials. [PNG](../artifacts/unity-static-previews/loft-death-vfx.png) |
| Apple.prefab | The exact native sprite remains the selected preview. |
| Colonel.prefab | Staging rejects the script-bearing prefab before Unity import. |
| Colonel.unity | Scene capture is deferred. Discovery reports 20 missing and 19 unindexed references. |

The static pilot produced **3 of 3** requested Unity captures in one graphics-enabled Editor session. The log confirms Unity Personal, Editor 6000.3.24f1 and Direct3D 11 on Intel HD Graphics 5500. The batch imported only five source files and their sidecars. The cold initial Asset Database refresh took **115.662 s**. The captures took **1,041 ms** for Loft Death VFX, **730 ms** for Loft Blood and **541 ms** for Minimal Dude. [Filtered Editor log](../artifacts/unity-static-previews/editor-log.txt)

Live cached artifact requests returned the three PNGs in approximately 15–32 ms for most reads. The same API selected Apple's native sprite and never requested Unity for it. Colonel's prefab also has two indexed references whose targets are absent from the library. Package-dependent Unity execution remains unverified. The worker intentionally avoids installing the dependencies used by Colonel.

The first run published all three captures but exposed a Windows lock during scratch removal. Cleanup now runs inside the isolated Job Object lifecycle, retries transient file locks, and reports retained scratch directories without marking completed artifacts failed.

## Repeat benchmark

The final worker completed the same three-asset batch in **135.297 s cold** and **26.765 s warm**, including process launch, refresh, capture and exit. The warm benchmark reused the same isolated project and Library cache. Per-asset staging plan construction took **0.046–0.703 s**. Both batch processes exited on their own with code 0 under the Windows memory and process-tree limits. [Benchmark Editor logs](../artifacts/unity-static-previews/benchmark-log.txt)
