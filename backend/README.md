# ARCA Library backend

Run commands from `backend` with the existing Python 3.12 virtual environment active.

```powershell
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

The application reuses `app.config.settings`, the existing `.env`, and
`app.database.engine`. Starting it does not create tables or run migrations.

| URL | Purpose |
| --- | --- |
| `/` | Application information |
| `/api/v1/health` | Application liveness; does not access PostgreSQL |
| `/api/v1/health/db` | Readiness probe using `SELECT 1`; returns 503 on database failure |
| `/docs` | Swagger UI |
| `/redoc` | ReDoc |
| `/openapi.json` | OpenAPI schema |
| `POST /api/v1/packages/import` | Import one ZIP, RAR or native UNITYPACKAGE archive |
| `GET /api/v1/packages` | List packages using `offset` and `limit` (maximum 100) |
| `GET /api/v1/packages/{package_id}` | Package details and import status |
| `POST /api/v1/projects/import` | Snapshot a local Unity source project from an allowed directory |
| `POST /api/v1/projects/import/archive` | Snapshot a Unity source project from ZIP or RAR |
| `GET /api/v1/projects` | Paginated projects; optional `project_type` filter |
| `GET /api/v1/projects/{project_id}` | Project metadata and associated package status |
| `POST /api/v1/packages/{package_id}/index` | Index/reindex a completed package transactionally |
| `GET /api/v1/categories` | Seed missing standard categories idempotently and list categories |
| `GET /api/v1/packages/{package_id}/assets` | Paginated indexed resources (`offset`, `limit`, maximum 100) |
| `GET /api/v1/assets/{asset_id}` | Asset details and category |
| `GET /api/v1/assets/duplicates` | Paginated SHA-256 duplicate groups with bounded member pages |
| `GET /api/v1/assets/{asset_id}/duplicates` | Paginated other assets matching the selected asset's content |
| `GET /api/v1/assets` | Global keyword search and combined asset/provenance/status filters |
| `GET /api/v1/assets/facets` | Bounded category/extension/package/project choices with matching counts |
| `GET /api/v1/assets/{asset_id}/dependencies` | Paginated direct GUID references with resolution and scan coverage |
| `GET /api/v1/assets/{asset_id}/dependencies/recursive` | Bounded recursive dependency graph |
| `GET /api/v1/assets/{asset_id}/dependents` | Paginated resolved reverse references |
| `GET /api/v1/assets/{asset_id}/dependency-graph` | Unique nodes/edges, unresolved placeholders and detected cycles |
| `POST /api/v1/packages/{package_id}/resolve-dependencies` | Extract/reconcile registered package references transactionally |
| `POST /api/v1/exports/plans` | Prepare a dependency-aware plan from logical and/or physical asset IDs |
| `GET /api/v1/exports/plans/{plan_id}` | Inspect a persisted preparation plan for a connected Unity project |
| `POST /api/v1/exports` | Revalidate and generate a ZIP or native Unity package |
| `GET /api/v1/exports/{export_id}` | Read persisted export status and validation |
| `GET /api/v1/exports/{export_id}/manifest` | Read the companion export manifest |
| `GET /api/v1/exports/{export_id}/download` | Stream a completed archive |

`CORS_ORIGINS` defaults to `["http://localhost:5173"]`. Override it with a JSON
array in the environment or the existing `.env`, for example:

```dotenv
CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]
LOG_LEVEL=INFO
```

Versioned routes are registered in `app/api/v1/router.py`. Endpoints delegate
application logic to `services`, and database access belongs in `repositories`.
Pydantic response contracts live in `schemas`; shared infrastructure lives in `core`.

Run automated tests (database probes are mocked; PostgreSQL is not required):

```powershell
python -m unittest discover -s tests -v
```

## Storage

`STORAGE_PROVIDER=local` uses `STORAGE_ROOT=storage`, resolved from the repository
root regardless of the terminal's working directory. Absolute roots are also
supported. The root and `archives/`, `packages/`, `thumbnails/`, `exports/`, and
`temp/` are created when the provider is first requested, not at application import.
The server must control this directory and its parent directories.

```python
from app.storage import get_storage_provider

storage = get_storage_provider()
with open("example.png", "rb") as source:
    key = storage.save("packages/package-id/Textures/example.png", source)
with storage.open(key) as source:
    header = source.read(16)
for chunk in storage.stream(key):
    pass  # Send or process each bounded chunk.
size = storage.get_size(key)
sha256 = storage.calculate_sha256(key)
exists = storage.exists(key)
storage.delete(key)
```

Keys use forward slashes and retain filename spelling and nested directories.
Absolute paths, traversal, symlinks, junctions, and filenames incompatible with
Windows are rejected. Duplicate saves raise `StorageFileExistsError`; missing
reads/deletes raise `StorageFileNotFoundError`. Callers own input streams and
returned readers; close streaming iterators when stopping consumption early.
Writes use bounded reads, flush and sync a temporary file in the destination
directory, then publish via an exclusive hard link. The filesystem must support
hard links; unsupported operations fail without replacing existing files.

## Package imports

Upload exactly one multipart `file` with a `.zip`, `.rar` or `.unitypackage`
filename. Signatures must match the suffix, and archive content is validated.
Swagger UI at `/docs` includes the file-upload control.

```powershell
curl.exe -F "file=@C:/Assets/MyPack.zip" http://localhost:8000/api/v1/packages/import
curl.exe -F "file=@C:/Assets/MyPack.unitypackage" http://localhost:8000/api/v1/packages/import
curl.exe "http://localhost:8000/api/v1/packages?offset=0&limit=20"
curl.exe http://localhost:8000/api/v1/packages/PACKAGE_UUID
```

Successful uploads return HTTP 201 and a package with `import_status=completed`.
The request waits for completion while extraction and database work run in a
worker thread. The package is committed as `processing` before extraction, so
other requests can query progress. Handled failures retain a `failed` package
record and return its `package_id` with a sanitized error. Uploads rejected before
orchestration (for example, excessive request size) do not create a package.

Original archives are stored at `archives/{package_id}/{original_filename}`.
Each ordinary member is stored at `packages/{package_id}/{original_path}` with
spelling, directory structure and `.meta` contents preserved. Native Unity packages
reconstruct this path from each GUID record's `pathname`, as described below.
Empty directory entries are validated but not materialized as objects.
`source_type` becomes `zip`, `rar` or `unitypackage`; resources are automatically
classified and indexed before `completed` is committed. `total_assets` is the
number of actual indexed files, excluding `.meta` sidecars and directories.
No scripts or binaries from archives are executed.

Configure the following environment settings (relative executable paths resolve
from the repository root):

| Setting | Default |
| --- | --- |
| `IMPORT_MAX_UPLOAD_BYTES` | `536870912` (512 MiB) |
| `IMPORT_MAX_EXTRACTED_BYTES` | `2147483648` (2 GiB) |
| `IMPORT_MAX_FILES` | `10000` (all archive members, including directories and Unity package internal files) |
| `IMPORT_TIMEOUT_SECONDS` | `900` (upload staging, local project copy and separate indexing deadlines; recommended for large Unity packs) |
| `IMPORT_EXTRACTION_TIMEOUT_SECONDS` | `900` (fresh archive extraction budget; 15 minutes recommended for large Unity packs) |
| `SEVEN_ZIP_PATH` | Auto-detect `7z`/`7zz` on PATH or `C:/Program Files/7-Zip/7z.exe` on Windows |

RAR requires a full, compatible [7-Zip](https://www.7-zip.org/) installation
with RAR support. The reduced `7za` build may lack RAR codecs. A missing or
unlaunchable executable returns HTTP 503 with configuration guidance. ZIP uses
Python `zipfile`; RAR metadata uses `rarfile`, with **one** 7-Zip subprocess streaming
all selected members to stdout in archive order. This avoids one process per file
and repeated solid-block decoding. The executable is invoked without a shell,
with a processing deadline, and never gets an archive-controlled destination directory. Native
Unity packages use standard-library `gzip` and `tarfile`; no 7-Zip installation
or additional Python dependencies are needed for them.

Limits apply both to declared metadata and actual extracted bytes. Multipart
requests are limited while receiving (including requests without Content-Length),
allow one file and no text fields, and spool larger uploads to disk. The request
envelope is capped at the archive byte limit plus 64 KiB; multipart headers are
capped at 16 KiB and archive metadata at 16 MiB. File contents are copied in
chunks of at most 1 MiB through temporary files, not loaded wholesale into RAM.
Temporary disk space is required for the uploaded archive and the current member.

The importer rejects traversal, absolute/device/alternate-stream names, duplicate
and case-conflicting paths, file/directory conflicts, links, junctions, special
files, encrypted archives, multi-volume archives and unsupported compression.
ZIP stored/deflate/bzip2/LZMA methods and ZIP64 directories are supported. Native
Unity packages have the additional validation and staging rules described below.
Bad or unsafe archives return 422, unsupported formats 415, size/count/metadata
limits 413, and server processing timeouts or storage/database availability failures 503.

On handled failures, files successfully saved by that import (including its
original archive) are deleted; existing files are never removed on a collision.
Provider deletion may leave empty local directories. Cleanup failures are reported
explicitly. A `failed` package's planned `storage_key` no longer identifies a file.
The existing schema has no import-error-message column, so detailed failure
reasons are returned by the request rather than persisted in a new field.
Database/filesystem operations are not one atomic transaction; a process crash
or database outage can require reconciliation of `processing` packages. Automatic
classification, indexing, Unity sidecar metadata and GUID extraction are included.
Serialized GUID dependency extraction and scoped resolution are included.
Background jobs, advanced content analysis and GUID conflict resolution are deferred.

The standard test suite uses isolated temporary storage and a disposable SQLite
schema copied from PostgreSQL metadata for package tests. Real RAR tests run when
7-Zip is available. To also run PostgreSQL persistence and contention tests:

```powershell
$env:ARCA_TEST_POSTGRES = "1"
python -W error -m unittest discover -s tests -v
```

PostgreSQL persistence tests use rollback-only transactions. Cross-session lock
tests briefly commit test-only package/asset rows, then remove them in `finally`.
Category concurrency tests idempotently seed the standard categories. They do not
change the schema or existing user category labels.

## Native .unitypackage imports
Use the existing `POST /api/v1/packages/import` endpoint with a `.unitypackage`
file. It must have a gzip signature and decompress to a valid tar stream with
Unity's per-GUID record layout; renaming an arbitrary archive is insufficient.
The gzip trailer/CRC, tar header checksums, tar end markers and all GUID records
are checked before reconstructed files are saved. The existing workflow records
`source_type=unitypackage` with `processing`, `completed` or `failed` status.

Each record is a 32-character hexadecimal GUID directory containing:

| Member | Handling |
| --- | --- |
| `pathname` | Required UTF-8 project-relative path; first line is used, with an optional UTF-8 BOM and CRLF supported |
| `asset.meta` | Required UTF-8 metadata whose top-level `guid` matches the directory; original bytes are copied unchanged |
| `asset` | Required file contents for ordinary assets; absent or an empty placeholder for folders |
| `preview.png` | Optional preview bytes, copied separately without decoding or executing content |

Ordinary files become `packages/{package_id}/{pathname}` and their metadata
becomes `packages/{package_id}/{pathname}.meta`. Folder records require
`folderAsset: yes` (or the equivalent true/1 flag), preserve their `.meta`, and
never create a fake file at the folder pathname. This preserves folder identity
and empty-folder metadata using the existing file-oriented storage interface.
Unity can reconstruct an empty folder from its `.meta`, as described in
[Unity's metadata documentation](https://docs.unity.cn/2023.3/Documentation/Manual/AssetMetadata.html).
The importer does not generate or alter GUIDs. Optional previews are preserved at
`thumbnails/{package_id}/{guid}/preview.png`; they are not mixed into the asset
tree. The original archive retains the unmodified GUID layout, pathname bytes,
and all included export annotations.

All records are validated before publishing reconstructed files. Duplicate GUID
members/directories, differing case spellings, duplicate reconstructed paths,
file/folder conflicts, and collisions involving generated `.meta` sidecars are
rejected. Pathnames and raw tar names/prefixes must pass the existing traversal
and portable Windows filename checks. Links, devices, FIFOs, sparse files and
other special tar entries are rejected. Only `asset`, `asset.meta`, `pathname`
and optional `preview.png` members are accepted inside GUID directories. Missing
or inconsistent metadata fails the whole import, with normal compensating cleanup.

The existing upload, extracted-byte, member-count and processing-time settings
apply. For native packages, `IMPORT_MAX_EXTRACTED_BYTES` counts **all member
payloads**, including pathname text, metadata and previews. `IMPORT_MAX_FILES`
counts raw tar headers, including explicit GUID directories; one logical asset
usually needs three file members plus its optional directory and preview entries.
Pathname files are capped at 4 KiB, individual metadata files at 2 MiB, and tar
headers at 16 MiB total. Gzip expansion is also bounded by the extracted-byte
limit plus limited tar framing overhead (1024 bytes per permitted member and
one 10 KiB final tar record). These limits are checked during processing.

Large data is copied in chunks of at most 1 MiB. A temporary uncompressed tar is
staged on disk to support interleaved/out-of-order records, complete validation,
and bounded member reads. Allow temporary disk space for this tar, the uploaded
archive, and the current staged member. Temporary files close on handled failures;
the shared workflow removes published asset, metadata, preview and archive files
belonging to the failed import.

Supported native packages use ordinary USTAR, GNU or legacy tar member headers.
PAX/extended name headers and unfamiliar Unity GUID members are rejected with a
clear unsupported-format response. Missing folder metadata is rejected rather
than synthesized. Empty directory objects are not materialized. Previews are
stored as opaque bytes. The implementation is covered by generated native-format
fixtures; it does not launch Unity to validate a re-import. Complete Unity source
project imports remain ZIP/RAR operations on the project endpoints; native asset
packages belong on the package endpoint. Reconstructed asset files are classified
and indexed automatically; folder sidecars and previews remain outside the asset
index. Dependency resolution, native package export and direct editor integration
remain deferred.

## Unity source project imports

Both Unity import endpoints create **archived source snapshots** with
`Project.project_type=archived_game`, including imports from local directories.
`unity_project` remains reserved for connected destination projects in the future
Reuse Studio. These endpoints never connect to Unity, run the editor, or register
a source as a connected destination. Listings can distinguish the two with
`?project_type=archived_game` or `?project_type=unity_project`.

Local imports are disabled by default. Explicitly configure source roots in the
environment or existing `.env` (a JSON array; relative roots resolve from the
repository root):

```dotenv
UNITY_IMPORT_ALLOWED_ROOTS=["C:/Studio/UnitySources"]
```

Then submit an absolute project directory inside one of those roots:

```json
{"path": "C:/Studio/UnitySources/MyGame"}
```

Send that JSON to `POST /api/v1/projects/import`. For an archive, send one multipart
`file` to the archive endpoint, which also has an upload control in Swagger UI:

```powershell
curl.exe -F "file=@C:/Backups/MyGame.rar" http://localhost:8000/api/v1/projects/import/archive
curl.exe "http://localhost:8000/api/v1/projects?offset=0&limit=20&project_type=archived_game"
```

The source must contain an `Assets/` directory and a valid
`ProjectSettings/ProjectVersion.txt`. This importer requires
`Packages/manifest.json` for Unity 2018 and later, and whenever a `Packages/`
directory exists; older sources without that directory are supported. The
[Unity project manifest](https://docs.unity.com/en-us/engine/6000.3/manual/packages-list/managing-packages-manifest/upm-manifest-prj)
declares package dependencies. Declarations are retained as `{name, version}`
objects, including Git and `file:` declarations, without installing, downloading,
or traversing external package locations. The copied manifest and lock files are
preserved verbatim.

The project name comes from a safely readable `productName` scalar in
`ProjectSettings/ProjectSettings.asset`, falling back to the local folder name,
archive wrapper folder name, or archive filename. Metadata reads are bounded to
2 MiB per file. Unity editor versions, including Unity 6 (`6000.x`), are recorded.
Render pipeline detection is conservative: an explicit default SRP reference is
recorded as `scriptable`; an explicit null default without non-null quality
overrides is `builtin`; unavailable or ambiguous settings remain null. URP/HDRP
package declarations alone never determine the active pipeline. Unity supports
[quality-level pipeline overrides](https://docs.unity.cn/2023.2/Documentation/ScriptReference/Rendering.GraphicsSettings-defaultRenderPipeline.html),
and this task deliberately does not resolve asset GUIDs or identify referenced
pipeline assets.

Only `Assets/`, `Packages/`, `ProjectSettings/`, and their root `.meta` files are
copied to `packages/{package_id}/`, preserving paths relative to the Unity root
and all included `.meta` contents. Root-level `Library`, `Temp`, `Logs`, `obj`,
`UserSettings` and other non-source data are excluded. A folder named `Temp`
inside `Assets` is preserved as actual source content. Empty directories are
validated but are not materialized as storage objects.

Archives can contain the project at their root or inside wrapper directories.
Ambiguous archives with multiple independent Unity roots are rejected. The
shared archive engine validates **all** archive paths/types, including excluded
entries, before selection. Only selected source files are expanded; extracted
byte limits apply to those files. Archive entry-count and metadata limits still
apply to the whole archive. The original archive remains under
`archives/{package_id}/{original_filename}` and may itself contain generated data.

The associated package has `source_type=unity_project_local`, `unity_project_zip`
or `unity_project_rar`. Local source provenance is retained in `Project.local_path`;
archive provenance is `archive:<archive_storage_key>#<root_inside_archive>`.
This field is provenance for an `archived_game`, not a destination connection.
All responses include the associated package status. The shared import workflow
commits `processing` before copying; successful Project registration, resource
indexing, asset count and package completion are committed together. On handled
failures, pending Project and Asset rows are
rolled back, the package is marked `failed`, and files written by that import are
removed. Preflight rejections of local directories do not create package rows.

Local sources are opened read-only, never modified, and checked for path escapes,
symlinks, junctions, hard links, special files, case conflicts and changes during
copying. Storage must be outside the source project; this is checked before the
local API initializes storage. Keep source trees stable during imports and give
the server read access only to intended source roots. External files referenced
by a manifest are never read. No directory-browsing or arbitrary file-read API is
provided. Disallowed local paths return 403; invalid or unsafe source projects
return 422; size/count limits return 413 and processing timeouts return 503.

The Unity importer reuses archive detection, member streaming, upload guards,
storage, byte/count/time budgets, package failure cleanup and automatic resource
classification/indexing and Unity sidecar metadata extraction. No model changes or
migrations are needed. Serialized GUID dependency resolution is included; background jobs and direct Unity
integration are deferred.
`total_assets` reflects all indexed source files. Existing process-crash
reconciliation and empty-directory limitations
of package imports also apply. Run all tests using the command above; when
`ARCA_TEST_POSTGRES=1`, Unity Project/Package registration is also verified against
the existing PostgreSQL schema inside rollback-only transactions.

## Asset classification and indexing

Every successful ZIP, RAR, native Unity package, local Unity project, and archived
Unity project import automatically indexes its stored resources. Classification
rules live in `app/services/indexing/registry.py` and match filename extensions
case-insensitively. The original filename spelling, nested hierarchy and bytes
are preserved; database extensions use lowercase with a leading dot. Files
without an extension use an empty extension string, and unknown extensions fall
back to `other`. Extension rules are deliberately content-independent: an FBX
with animation is classified as a model, and a PNG used by UI as an image.

| Stable slug | Category | Example extensions |
| --- | --- | --- |
| `scripts` | Scripts | `.cs`, `.js`, `.lua`, `.py` |
| `3d-models` | 3D Models | `.fbx`, `.obj`, `.blend`, `.gltf`, `.glb` |
| `textures-images` | Textures and Images | `.png`, `.jpg`, `.tga`, `.psd`, `.exr` |
| `audio` | Audio | `.wav`, `.mp3`, `.ogg`, `.flac` |
| `animations` | Animations | `.anim`, `.controller`, `.overridecontroller` |
| `materials` | Materials | `.mat`, `.physicmaterial`, `.physicsmaterial2d` |
| `prefabs` | Prefabs | `.prefab` |
| `scenes` | Scenes | `.unity` |
| `shaders` | Shaders | `.shader`, `.shadergraph`, `.hlsl`, `.compute` |
| `fonts` | Fonts | `.ttf`, `.otf`, `.woff`, `.fnt` |
| `unity-data` | Unity Data | `.asset`, `.playable`, `.spriteatlas`, `.bundle` |
| `ui` | UI | `.uxml`, `.uss` |
| `documentation` | Documentation | `.txt`, `.md`, `.pdf`, `.html` |
| `configuration` | Configuration | `.json`, `.yaml`, `.xml`, `.asmdef` |
| `other` | Other | Unknown or absent extensions |

`ClassificationRegistry.register(CategoryDefinition(...))` adds new categories and
extension rules. Duplicate slugs, overlapping extensions, and `.meta` classification
are rejected. Seeding uses the existing unique category slug constraint and
`ON CONFLICT DO NOTHING`; it fills missing categories on indexing or category
listing, preserves existing IDs/labels/icons, and safely handles concurrent seeds.
No database connection is needed merely to start the API or check liveness.

The scanner uses `StorageProvider.list_files(prefix)` to recursively enumerate
`packages/{package_id}/` through the storage abstraction. Future providers must
implement confined recursive listing alongside existing read/size operations.
The local implementation validates every path, refuses symlinks and junctions,
and excludes directories. It rejects incomplete storage writes. Indexing does not
scan the original source, `archives/`, or `thumbnails/`; a preview supplied as an
ordinary resource inside a generic ZIP/RAR is still an actual resource file.

Every non-`.meta` resource gets an internal UUID, package/category foreign keys,
original filename, lowercase extension, original relative path, storage key and
file size. A matching sidecar becomes `meta_storage_key` using a case-insensitive
path match. Orphan and folder `.meta` files remain stored but are never independent
Asset rows. Missing sidecars are allowed. The read API exposes `asset_metadata` as
`metadata`, including the `unity_metadata` extraction result described below.
Validated sidecar GUIDs populate `unity_guid`. Actual asset bytes are fingerprinted
into `sha256` during every indexing pass, including reindexing of legacy assets.
Unrelated metadata and annotations survive reindexing.

For older packages or an explicit refresh:

```powershell
curl.exe -X POST http://localhost:8000/api/v1/packages/PACKAGE_UUID/index
curl.exe http://localhost:8000/api/v1/categories
curl.exe "http://localhost:8000/api/v1/packages/PACKAGE_UUID/assets?offset=0&limit=20"
curl.exe http://localhost:8000/api/v1/assets/ASSET_UUID
```

Reindex returns HTTP 200 with the updated package. Asset lists are ordered by
original relative path and UUID; missing packages/assets return 404 and invalid
pagination returns 422. Category listing returns a flat array. Asset responses
include category details, resource/sidecar keys, size, extracted Unity GUID,
extraction status and importer metadata.

Indexing holds a PostgreSQL `FOR UPDATE NOWAIT` lock on the package until commit.
Overlapping requests return 409 immediately and can be retried. Imports must
finish before manual reindexing: `pending`, `processing` and `failed` packages
return 409. Rows are matched by `(package_id, original_path)` and updated in place;
repeating an unchanged scan preserves IDs, timestamps, tags, collections, integration
history and custom metadata. Added files receive new rows. Sidecar, file-size,
GUID, SHA-256 and extractor-owned metadata changes are refreshed without replacing IDs.
The category is recalculated
from the current registry. Nothing is deduplicated by content or GUID.

If an already indexed resource disappears or changes its pathname, reindexing
returns 409 and retains the previous index/count. It never deletes asset history
to reconcile external storage mutations; restore the source file before retrying.
Changes in resource names/sizes during scanning also fail safely. Treat stored
resources as immutable while indexing: hashing refreshes fingerprints even for
same-size edits made before a reindex, but it cannot guarantee an atomic view if
external processes mutate files during hashing or after the scan.

The index, category seeds and `packages.total_assets` are committed together;
empty and sidecar-only packages have zero assets. During import they share the
Project/package completion transaction. Failed indexing rolls back all pending
asset changes and counts; a failed import also performs normal file cleanup and
marks its package failed. A failed manual reindex leaves the last committed
index and completed status intact. Storage/database failures return sanitized 503
responses; invalid, conflicting, missing or excessive resources return 409.
The scanner reuses `IMPORT_MAX_FILES`, `IMPORT_MAX_EXTRACTED_BYTES` and
`IMPORT_TIMEOUT_SECONDS` as scan limits. These count resource files including
sidecars. Assets and metadata rows remain bounded by those limits.

No database models or migrations were changed. SHA-256 content fingerprints and
read-only duplicate discovery and serialized GUID dependency resolution are included. GUID conflict resolution,
semantic search, generated thumbnails and AI classification are
deferred. PostgreSQL is the production
concurrency target; disposable SQLite copies are used for offline tests.

## Unity .meta metadata and GUID extraction

Every indexing pass reads associated `.meta` sidecars through the storage provider.
This includes all import formats and manual reindexing through the existing
`POST /api/v1/packages/{package_id}/index` endpoint. Asset detail and package asset
listing responses already expose `unity_guid` and `metadata`, so no new endpoint
or migration is required. Original sidecars are opened read-only and preserved
byte-for-byte. Folder and orphan sidecars remain in storage without independent
Asset rows.

The top-level `guid` must contain exactly 32 hexadecimal characters. Quoted values,
UTF-8 BOM and CRLF are supported. Numeric-looking GUIDs retain all leading zeroes;
the database value uses lowercase hex. No artificial GUID is generated. Identical
GUIDs are permitted across packages and across different resource paths, as allowed
by the current nonunique column. This task does not resolve GUID conflicts or
follow GUID references inside importer settings.

Extraction stores the following owned fields under `metadata.unity_metadata`:

```json
{
  "unity_metadata": {
    "extractor_version": 1,
    "status": "valid",
    "guid": "0123456789abcdef0123456789abcdef",
    "file_format_version": 2,
    "importer_type": "TextureImporter",
    "importer_properties": {
      "textureType": 0,
      "maxTextureSize": 2048,
      "mipmaps": {"enableMipMap": 1}
    },
    "properties": {"timeCreated": 1600000000},
    "reason": null
  }
}
```

| Status | Meaning |
| --- | --- |
| `valid` | Bounded YAML mapping with a valid GUID and supported optional version/importer |
| `missing` | No matching sidecar, or the sidecar was not found |
| `malformed` | Invalid encoding/YAML/GUID, duplicate keys or inconsistent field shapes |
| `unsupported` | Oversized/over-complex metadata, unsupported YAML features, future version or unknown importer |

Statuses and stable reason codes are per-asset data, not import failures. Invalid
metadata never gets a guessed GUID. For otherwise readable metadata with a future
format version or unknown importer, the validated GUID and JSON-safe properties
are retained with `unsupported` status. Unsupported syntax or parser limits yield
no reliable GUID. Optional version and importer fields can be absent: GUID-only
metadata is valid. Versions 1 and 2 are supported. Storage permission/I/O failures
are infrastructure failures instead: they abort indexing and use the existing
transaction rollback and import cleanup handling. A sidecar disappearing during
inventory verification still causes a storage-change conflict.

Supported profiles include `TextureImporter`, `ModelImporter`, `AudioImporter`,
`MonoImporter`, `DefaultImporter`, `NativeFormatImporter`, `PrefabImporter`, shader
importers, font importers, assembly importers, video, plugins and `ScriptedImporter`.
The allow-list is in `services/unity_metadata/importers.py`. Nested settings are
preserved as JSON data: texture/sprite/mipmap/platform settings, model scale/mesh/
animation/material settings, audio sample/load/compression settings, script execution
order/default references, and other importer properties. These are declarations
from the sidecar, not an evaluation of Unity defaults or imported asset contents.
Dates remain strings; large or non-decimal integer forms remain strings to avoid
precision loss and YAML octal surprises. References are retained as data only.

Parsing uses the existing PyYAML dependency to compose nodes, without invoking
YAML object constructors. Limits are fixed at 2 MiB per sidecar, 64 KiB per read,
32 node nesting levels, 20,000 nodes and 128 Ki characters per scalar. Existing
indexing time limits also apply. Explicit YAML tags, anchors, aliases, merge keys,
complex mapping keys, nonfinite numbers and multiple documents are not supported;
duplicate mapping keys are malformed. These choices prevent object construction,
alias expansion and ambiguous identities. Native `.unitypackage` reconstruction
retains its earlier stricter archive/layout/identity validation before indexing.

Reindexing owns and replaces only `unity_guid` and the documented extraction
fields within `unity_metadata`; unrelated top-level JSON, user annotations and
unrecognized keys such as `unity_metadata.notes` are preserved. Importer property
trees are extractor-owned and refreshed as a whole, so keep user annotations
outside them. If a legacy non-object value occupies `unity_metadata`, it is retained
as `unity_metadata.previous_value`. Repeated unchanged extraction is idempotent.
When metadata is removed or becomes malformed, stale extracted GUIDs/settings are
cleared and the new status is recorded. Existing asset IDs, relationships,
annotations remain intact. SHA-256 is independently refreshed from asset content
on each indexing pass. Legacy GUIDs without a currently valid
source are cleared as well. GUID/metadata updates share the package's indexing
transaction and row lock; failed indexing leaves the last committed values intact.

The automated suite covers all import formats, Unity importer profiles, safe YAML
limits and hostile syntax, missing/malformed/unsupported sidecars, byte preservation,
cross-package GUID reuse, reindex transitions, existing APIs and PostgreSQL JSONB
persistence. Metadata extraction does not compare GUIDs for integration
compatibility. A separate dependency stage runs after GUID registration, as described
below. SHA-256 fingerprinting and duplicate discovery are described below; semantic search and Unity editor integration
remain deferred.

## SHA-256 fingerprints and content duplicate discovery

Every indexed asset is fingerprinted from its actual stored content using the
existing `StorageProvider.calculate_sha256` utility. Reads are bounded to 1 MiB
chunks and use constant-size hashing state. Associated `.meta` bytes are excluded.
Hashes are lowercase 64-character hexadecimal strings in the existing, nonunique
`assets.sha256` column. Empty files receive the standard SHA-256 of empty input;
they can form duplicate groups too.

Fingerprinting is automatic for ZIP, RAR, native Unity packages, local Unity
projects and archived Unity projects. Each reindex recomputes hashes, including
null, outdated or incorrect legacy fingerprints. Use the existing
`POST /api/v1/packages/{package_id}/index` to backfill earlier imports. Fingerprints
are also present in asset details and package asset listing responses. Files,
metadata, GUIDs, annotations and asset IDs remain unchanged by duplicate discovery.
No content is deleted, merged or physically deduplicated.

```powershell
curl.exe -X POST http://localhost:8000/api/v1/packages/PACKAGE_UUID/index
curl.exe "http://localhost:8000/api/v1/assets/duplicates?offset=0&limit=20&member_offset=0&member_limit=20"
curl.exe "http://localhost:8000/api/v1/assets/ASSET_UUID/duplicates?offset=0&limit=20"
```

`GET /api/v1/assets/duplicates` returns groups with at least two non-null, equal
SHA-256 fingerprints. `offset` and `limit` paginate groups in ascending hash order.
`member_offset` and `member_limit` independently bound the assets included within
each group; these apply equally to every group on the requested page. Defaults
are 0/20 and limits are capped at 100. Members are ordered by package UUID,
original relative path and asset UUID. The response shape is:

```json
{
  "items": [
    {
      "sha256": "<64 lowercase hexadecimal characters>",
      "asset_count": 5,
      "assets": ["<bounded DuplicateAssetInfo objects>"],
      "member_offset": 0,
      "member_limit": 2,
      "has_more_members": true
    }
  ],
  "total": 1,
  "offset": 0,
  "limit": 20,
  "comparison": "binary_content_only",
  "compatibility_note": "Matching SHA-256 fingerprints identify identical asset bytes. Unity metadata, GUIDs and dependencies may differ; integration compatibility is not established."
}
```

`total` counts duplicate **groups**, and each `asset_count` counts all matching
assets even when its returned member page is smaller. An out-of-range group
offset returns an empty `items` array while preserving `total`. An out-of-range
member offset returns the group with empty `assets` and its full `asset_count`.

`GET /api/v1/assets/{asset_id}/duplicates` returns the requested `asset_id`, its
`sha256`, `fingerprint_status`, and an `items` page of **other** matching assets.
Here `total` counts matching assets excluding the requested asset. Defaults are
`offset=0`, `limit=20`, with `limit` capped at 100. An existing asset without a
fingerprint returns HTTP 200, `sha256=null`, `fingerprint_status=not_calculated`,
and an empty page; nulls are never treated as a shared fingerprint. Reindex its
package to calculate the hash. An absent asset returns 404, invalid UUIDs or
pagination return 422, and database failures return sanitized 503 responses.
The static group route is registered before the dynamic UUID route.

Each duplicate asset object includes `id`, `name`, `package_id`, `original_path`,
`file_size`, `unity_guid`, and nested package information (`id`, `name`,
`source_type`). The package includes `project=null` or its associated project's
`id`, `name` and `project_type`. Matches can cross packages, projects, extensions,
filenames or GUIDs. Equal GUIDs with different binary content are not content
duplicates. Each response explicitly identifies the comparison as
`binary_content_only`: equal asset bytes do not imply equal `.meta` import
settings, dependencies, or Unity integration compatibility.

The repository uses SQL `GROUP BY sha256 HAVING count(*) > 1` and hash equality
lookups against the existing SHA-256 index. It performs no pairwise asset
comparisons. A window function limits members for only the selected hash groups.
Each endpoint uses one SQL statement, keeping group/match totals and paged
provenance on a single database snapshot and avoiding per-asset queries. Full
sidecar JSON is not loaded merely to build duplicate responses. Group and member
pagination keep response size bounded, although global group counts still require
database aggregation over fingerprinted assets.

Fingerprint updates share the package indexing transaction and PostgreSQL row lock
with asset/category/metadata/count updates. Time limits are checked between chunks,
the number of streamed bytes must match the inventoried asset size, and readers
are closed on failure. A read failure rolls back even flushed hash changes. Manual
reindex failures retain the last committed index; automatic import failures use
normal package failure status and file cleanup. Existing overlapping-index requests
still return 409. Old unindexed packages and externally modified storage require
reindexing before their hashes can participate reliably in detection. Detection
reads the committed index, not live storage. Store content immutably while indexing;
this task does not provide filesystem-wide snapshots or background backfills.

Hashes serve as the content-equality key; detection does not perform a second
byte-for-byte comparison or resolve theoretical hash collisions. No schema,
migration, credential or dependency changes are required. No automatic deletion,
merging, physical deduplication, GUID conflict resolution,
semantic search or direct Unity integration is included.

## Unity serialized dependency extraction and resolution

Every import format and every package reindex now runs dependency extraction
**after all package assets and GUIDs have been flushed**. The service is in
`app/services/dependencies/`; indexed database queries live in
`app/repositories/dependencies.py`. Existing models and migrations are unchanged.

Supported text formats include `.prefab`, `.unity`, `.mat`, `.asset`, `.anim`,
`.controller`, `.overridecontroller`, `.playable`, `.mask`, `.rendertexture`,
`.cubemap`, `.flare`, `.physicsmaterial`, `.physicmaterial`, `.physicsmaterial2d`,
`.terrainlayer`, `.lighting`, `.guiskin`, `.spriteatlas`, `.spriteatlasv2`,
`.shadervariants` and `.fontsettings`, case-insensitively. Associated `.meta`
files are inspected for nested references even when asset content is unsupported,
such as an FBX model's external material references. Folder-only metadata remains
in storage and is not represented as an asset or graph source.

The parser composes YAML nodes without deserializing objects. It handles Unity's
`%TAG !u!` syntax, multiple object documents, object anchors and `stripped` headers.
It inspects actual mapping keys rather than matching GUID-like text in comments
or quoted descriptions. Valid GUID values are normalized to lowercase 32-character
hexadecimal strings; local `fileID`-only references and all-zero null GUIDs do not
create external dependencies. A sidecar's root identity `guid` is excluded.
Explicit references to an asset's own GUID in serialized content remain real edges
and can form self cycles. The two known Unity built-in resource GUIDs
`0000000000000000e000000000000000` and `0000000000000000f000000000000000`
are recorded as built-ins without selecting library assets.

Dependency records use `serialized_guid` or `meta_guid` types. Repeated references
to a GUID within the same source/type collapse into one record; occurrences across
asset and sidecar retain their distinct types. Unchanged source/GUID/type records
keep their UUIDs. Removed references are removed transactionally; unrelated
dependency types, user annotations, asset IDs, metadata, files and relationships
are preserved.

### Deterministic GUID resolution

Resolution uses the existing GUID, package and dependency indexes. In priority order:

1. If candidates exist in the source package, select only its unique candidate.
2. Otherwise consider packages belonging to the same non-null source project.
3. Otherwise consider completed packages across the global library.

At the first scope containing candidates, more than one candidate means
`ambiguous`, with a null target; there is no fallback or arbitrary selection.
An empty global scope means `missing`. A single candidate means `resolved`.
Known built-ins use `builtin` and a null target. Failed/pending packages are not
resolution candidates; the package currently completing its import participates
inside its own transaction. SHA-256 equality does not disambiguate GUIDs or prove
Unity integration compatibility.

On registration or GUID changes, reconciliation selects existing managed
dependency rows only for affected GUIDs, including old identities and newly
extracted references. It updates missing, resolved and ambiguous states without
rereading other package files or rebuilding the whole library graph. Candidate
queries check at most two matches per scope to establish ambiguity and process
affected GUIDs in batches. Database row results and writes are streamed/flushed
in bounded batches.

Package row locks remain in place. A nonblocking PostgreSQL transaction advisory
lock additionally serializes GUID registration and dependency reconciliation
across packages. Conflicting indexing/resolution writes return 409 and should be
retried after the current writer commits. Reads do not take this writer lock.
SQLite is used for disposable tests; PostgreSQL is the supported production
concurrency implementation. All writers of asset GUIDs/dependencies must use this
service to participate in this protocol.

### Scan coverage and safety limits

`GET /api/v1/assets/{asset_id}` exposes coverage under `metadata.dependency_scan`:

```json
{
  "extractor_version": 1,
  "status": "scanned",
  "asset": {"status": "scanned", "reason": null, "reference_count": 2, "invalid_references": 0, "local_references": 1},
  "meta": {"status": "scanned", "reason": null, "reference_count": 0, "invalid_references": 0, "local_references": 0},
  "reference_count": 2
}
```

The overall status is `scanned`, `partial`, `malformed` or `unsupported`;
dependency read responses report legacy assets without this namespace as
`not_scanned`. Asset and meta substatuses distinguish missing sidecars, invalid
GUID references, malformed YAML, binary/non-UTF-8 content and size/complexity limits.
`scanned` with zero references means no references were detected in the supported
serialized inputs. It does not establish complete Unity dependency coverage.
Valid references alongside malformed GUID fields can still be recorded, with
incomplete coverage reported. Syntax errors make that input unscanned; valid
references from the other input can still be retained.

Configuration (also shown in `.env.example`):

| Setting | Default | Purpose |
| --- | --- | --- |
| `DEPENDENCY_MAX_ASSET_BYTES` | 16777216 | Maximum supported serialized asset bytes parsed |
| `DEPENDENCY_MAX_REFERENCES_PER_ASSET` | 10000 | Maximum combined distinct GUID/type records per asset |
| `DEPENDENCY_MAX_DEPTH` | 32 | Maximum graph hops from the root |
| `DEPENDENCY_MAX_NODES` | 1000 | Maximum returned nodes, including root and unresolved placeholders |
| `DEPENDENCY_MAX_EDGES` | 10000 | Maximum returned edges |

Reads use chunks no larger than 64 KiB. Sidecars retain the existing 2 MiB cap;
parsing also caps depth at 64, nodes at 100,000, documents at 10,000 and scalar
length at 256 KiB. YAML aliases, nested anchors and arbitrary explicit tags are
unsupported. No constructors or imported code execute. Extraction shares
`IMPORT_TIMEOUT_SECONDS` with indexing; size changes, missing registered files,
storage errors or database failures roll back even flushed updates and remote
reconciliations. Automatic import failures retain normal failed status and cleanup.
Original files and sidecars are never edited. Storage must remain stable during
processing; same-size concurrent external edits are not protected by a filesystem
snapshot.

### Dependency API workflow

For existing imported packages, execute either the existing
`POST /api/v1/packages/{package_id}/index` to refresh identities/hashes/references,
or `POST /api/v1/packages/{package_id}/resolve-dependencies` to rescan registered
asset and sidecar references without rehashing or refreshing identity GUIDs.
Reindex first if files were added or GUID identities changed. The resolution
response reports package scan/status counts plus the number of changed
resolutions across affected library references. No automatic background backfill
is performed.

Direct references and reverse dependents use `offset=0&limit=20` by default, with
`limit` capped at 100. Each item includes reference ID/type/GUID/status, source
identity, optional target identity, category and package/project provenance.
Reverse lookup uses resolved target IDs; ambiguous candidates are not reported
as confirmed dependents. Multiple reference types can produce multiple edges from
the same dependent asset.

Both graph endpoints return the same breadth-first traversal. `max_depth` and
`max_nodes` query parameters can lower configured limits (`max_depth=0` returns
only the root). Requests above configured limits return 422. Responses contain
`nodes`, `edges`, `cycles`, `cycle_detected`, `truncated`, `limits_reached` and
effective limits. Nodes have stable string IDs and `kind=asset` or `reference`;
each edge's `source` and `target` identify returned nodes, suitable for later
React Flow mapping. Asset nodes include category, provenance and scan coverage.
Reference placeholders represent missing, ambiguous and built-in GUIDs with
explicit status. Nodes are unique, edges retain persisted reference UUIDs, and
visited-node tracking prevents infinite traversal.

Cycle detection is iterative. `cycles` contains strongly connected sets of asset
node IDs (including self cycles), and `cyclic` marks edges inside those sets.
It does not enumerate every possible cycle path. A truncated graph only reports
cycles in its returned portion; inspect `limits_reached` before assuming closure.
Graph and reference reads use the current database index and do not scan storage.

Tests cover all import formats, safe Unity YAML, direct and indirect references,
resolution precedence and ambiguity, reconciliation without library file rescans,
cycles/diamonds, reverse lookup, graph/pagination limits, rollback and PostgreSQL
cross-package contention. Run the complete suite with the command near the top
of this README and `ARCA_TEST_POSTGRES=1` to include live PostgreSQL checks.

Coverage excludes complete binary Unity dependencies, runtime-loaded resources,
dynamic C# references, and unresolved external Unity package content. This engine
does not implement GUID conflict resolution, advanced validation, export,
frontend visualization or direct Unity integration.

## Global asset search and filtering

`GET /api/v1/assets` reads the registered asset index across all packages and
projects. No files are opened, hashes recalculated or records changed. The route
delegates to `app/services/search.py` and `app/repositories/search.py`; validated
query/response contracts are in `app/schemas/search.py`. Both `/assets` and the
static `/assets/facets` route are registered before the asset UUID routes.
Existing duplicate, detail, dependency and package asset endpoints remain intact.

### Search parameters

Every supplied filter combines using **AND**. A syntactically valid unknown
category, package, project, GUID or hash returns 200 with no matches. If category
ID and slug are both given they must match the same category. Filters are single
values rather than multi-select arrays.

| Parameter | Meaning |
| --- | --- |
| `q` | Literal case-insensitive phrase in asset name or original path, maximum 256 characters; surrounding whitespace is trimmed and a blank query lists all matching assets |
| `category_id`, `category_slug` | Exact category UUID and/or stable slug; slug is normalized to lowercase |
| `extension` | One extension, normalized to lowercase and a leading dot (`cs` and `.CS` select `.cs`); an empty value selects extensionless files |
| `package_id`, `project_id` | Exact provenance UUIDs; project filters exclude packages without a project |
| `min_file_size`, `max_file_size` | Inclusive byte bounds, from zero through signed 64-bit maximum; lower cannot exceed upper |
| `unity_guid` | Exact 32-character hexadecimal GUID; uppercase input is normalized to lowercase |
| `sha256` | Exact 64-character hexadecimal content hash; uppercase input is normalized to lowercase |
| `metadata_status` | `valid`, `missing`, `malformed`, `unsupported` or `not_extracted`, from Unity sidecar metadata extraction |
| `has_duplicates` | Boolean; another asset anywhere in the library has the same non-null SHA-256, independently of all other search filters |
| `dependency_status` | At least one outgoing reference row is `resolved`, `missing`, `ambiguous`, `builtin` or legacy `unresolved`; `none` means no outgoing rows |
| `created_from`, `created_to` | Inclusive asset creation timestamp bounds |
| `imported_from`, `imported_to` | Inclusive package creation/import registration timestamp bounds, not import completion times |
| `sort` | `name`, `relevance`, `file_size`, `created_at` or `updated_at` |
| `order` | `asc` or `desc` |
| `offset`, `limit` | Defaults 0 and 20; offset is capped at 1,000,000 and limit at 100 |

Dates must be ISO 8601 timestamps with timezone, for example
`2026-01-01T00:00:00Z` or `2026-01-01T01:00:00+01:00`; use the Swagger parameter
fields or URL-encode `+` as `%2B` in raw query URLs. Date-only, naive timestamps,
reversed ranges, invalid UUIDs/hashes, invalid enums, control characters, unsafe
extension/slug syntax and unknown query keys return 422. Keywords may contain
quotes, Unicode, `%`, `_`, slashes and SQL-like text; these are parameterized
literal search text, not SQL or wildcard syntax.

`metadata_status=missing` means extraction ran and recorded a missing sidecar.
`not_extracted` includes absent, null, malformed-shaped or unrecognized legacy
status values; it is distinct from a scan reporting malformed sidecar content.
This is the Unity **metadata extraction** status, not `dependency_scan` coverage.
`dependency_status=none` does not prove complete dependency coverage: unsupported
binary or legacy unscanned assets can have no recorded reference rows. Null
fingerprints have no known duplicates and therefore match `has_duplicates=false`.
Hash matches remain a binary-content comparison, not Unity integration validation.

### Ranking, ordering and pagination

Keyword search treats `q` as one literal phrase, not tokens or a semantic query.
Relevance is deterministic: exact name 60, name prefix 50, name substring 40,
exact original path 30, path prefix 20, path substring 10. With no keyword,
relevance is zero. The default sort is relevance descending when `q` is present,
otherwise name ascending. An explicit relevance sort defaults to descending;
other sorts default to ascending. `order` can override either direction.

Name sorting is case-insensitive. Every sort appends ascending lowercase name,
original-case name, original path and UUID tie-breakers. This preserves stable
pagination for an unchanged index, even for identical names in different packages.
PostgreSQL collation determines Unicode case folding/order; no accent-insensitive
search or custom locale behavior is claimed. Offset pagination does not freeze
the index across separate requests; concurrent imports or reindexing can shift
subsequent pages.

Responses include `items`, `total`, `offset`, `limit`, `has_more`, `next_offset`,
`previous_offset` and effective `sort`/`order`. Each compact item includes UUID,
name, category UUID/name/slug, extension, original path, size, package/project
provenance, Unity GUID, SHA-256, metadata status, duplicate presence, relevance,
asset creation/update timestamps and package import registration timestamp.
Large metadata documents and storage paths are omitted; use the existing asset
detail endpoint for full metadata. Empty or past-end pages retain the correct
total in the same SQL statement snapshot.

Example queries (use Swagger's **Try it out** fields to fill real UUIDs):

```text
GET /api/v1/assets?q=player&category_slug=scripts&extension=cs
GET /api/v1/assets?category_slug=textures-images&min_file_size=1048576&sort=file_size&order=desc
GET /api/v1/assets?has_duplicates=true&metadata_status=valid&limit=20&offset=0
GET /api/v1/assets?dependency_status=missing&sort=created_at&order=desc
GET /api/v1/assets?created_from=2026-01-01T00:00:00Z&imported_to=2026-12-31T23:59:59Z
GET /api/v1/assets?extension=
```

### Facet behavior

`GET /api/v1/assets/facets` accepts the same keyword and asset filters. **All
active filters remain applied, including the facet's own dimension**. For example,
`category_slug=scripts` returns only matching script-category choices, rather
than showing unrelated categories with that filter removed. This conjunctive
behavior makes every count describe the same filtered asset set.

Facets count all matching assets before asset pagination. They return
`total_assets`, `unassigned_project_assets`, `filtering_behavior=all_active_filters`
and `categories`, `extensions`, `packages`, `projects`. Each dimension is a page
with `items`, `total` distinct matching values, `offset`, `limit` and `has_more`.
Category choices include ID/name/slug/count, extensions include extension/count,
and package/project choices include ID/name/count. Distinct UUIDs remain separate
choices even if their names match. Extensionless assets appear as `extension=""`.
Assets without project associations contribute to the other dimensions and
`unassigned_project_assets`, but create no null project choice. Zero-count
choices are omitted.

Use `facet_offset` (default 0, maximum 1,000,000) and `facet_limit` (default and
maximum 100) to bound each dimension independently. Each dimension is ordered by
matching count descending, then case-insensitive name, original-case name and
value/UUID. A shared offset is applied independently to each list; it does not
discard matching assets before counting. Listing-only parameters (`offset`,
`limit`, `sort`, `order`) are rejected on the facet endpoint. Even past the final
facet page, total assets and distinct value totals remain available.

```text
GET /api/v1/assets/facets?q=player
GET /api/v1/assets/facets?category_slug=scripts&dependency_status=missing
GET /api/v1/assets/facets?has_duplicates=true&facet_limit=20&facet_offset=0
```

### Database behavior and limitations

Search uses one parameterized SQL statement for counts, bounded results and
provenance; facet aggregation uses one statement for all four bounded dimensions.
Many-to-one joins and correlated `EXISTS` checks avoid N+1 queries and duplicate
asset rows when multiple dependency references match. Matching reference types
and statuses are checked without joining all dependency rows into the result.
Duplicate presence uses the existing SHA-256 index, and category, extension,
package, project and GUID filters reuse their existing indexes. No full-library
asset list or metadata documents are loaded into application memory. Errors return
sanitized 503 responses without driver details, credentials or connection strings.

No indexes, models, migrations, credentials or installed dependencies were
changed. Ordinary B-tree indexes do not accelerate arbitrary case-insensitive
substring searches; keyword, JSONB status, size/date filtering and some sorts or
facet counts can scan/sort matching database rows. For a substantially larger
library, measure real query plans first; possible later proposals include trigram
indexes for name/path and indexes for frequently used JSONB/date/size filters.
Those would require separate approval and a migration before implementation.
This API does not add AI search, semantic embeddings, Elasticsearch, frontend
interfaces or thumbnails.

The search test suite covers literal keywords, ranking, combined filters, legacy
metadata, duplicate/dependency semantics, deterministic sorting and pagination,
conjunctive facets and bounds, validation and sanitized errors. PostgreSQL tests
exercise actual `ILIKE`, JSONB extraction, timezone ranges, facets and provenance
inside rollback-only transactions. Run all tests using the documented command
with `ARCA_TEST_POSTGRES=1` to include these checks.

## Large RAR packs: extraction performance and retrying a timeout

The former RAR loop launched one 7-Zip process for each file under the shared
`IMPORT_TIMEOUT_SECONDS=300` deadline. A pack with 7,988 files therefore required
7,988 decoder launches. Solid archives made that strategy especially expensive:
extracting isolated later files can require decoding earlier data from their solid
block again. The `TopDownEngine.rar` examined in Downloads is **not solid**, so
process startup/archive reopening overhead alone was sufficient to exhaust the
old budget. Its headers contain 7,988 files (3,691 actual assets and 4,297 sidecars),
607 directory records and 435,007,173 declared uncompressed bytes.

RAR extraction now uses `app/services/importer/rar_stream.py`:

- Validate the entire header/path/member plan before starting the decoder.
- Start a single 7-Zip decoder for all selected files, reusing the solid stream.
- Never let 7-Zip write archive-controlled paths to disk. Frame its stdout using
  validated file sizes, in archive order, with reads no larger than 1 MiB.
- Validate each member's CRC32 and BLAKE2sp when those checksums are present;
  reject short, excess or reordered/corrupt output and any nonzero decoder exit.
- Stage one member at a time, then publish through the existing exclusive,
  atomic storage save. File counts and declared/running byte limits still apply.
- Archived Unity project selection uses a bounded UTF-8 include list with literal,
  case-sensitive names. Generated files remain excluded; thousands of filenames
  never become command-line arguments. Selected files retain archive ordering.
- A watchdog kills and reaps a stalled decoder at the deadline, including while
  Python is blocked reading stdout. Pipe readers, staging files and selection
  lists close on failure. The import workflow removes published files and the
  original archive, rolls back pending assets/dependencies/projects, and retains
  a `failed` package record with zero assets. Cleanup failures are reported.

All existing traversal, unsafe Windows filename, duplicate/case conflict,
symlink/hard-link/junction, encrypted/multivolume, file count and byte-limit checks
remain enabled. No extracted scripts or binaries execute. Storage publication
still never overwrites existing files. Empty parent directories may remain after
cleanup; process crashes and storage outages can still require reconciliation.

### Configuration and retry steps

Use the following settings for this pack. Defaults already allow its compressed
size, total entries (including directories) and uncompressed size:

```dotenv
IMPORT_EXTRACTION_TIMEOUT_SECONDS=900
IMPORT_TIMEOUT_SECONDS=900
IMPORT_MAX_UPLOAD_BYTES=536870912
IMPORT_MAX_EXTRACTED_BYTES=2147483648
IMPORT_MAX_FILES=10000
```

The new extraction timer starts after upload staging and original-archive storage.
It covers header validation, decoding and storage publication. ZIP and native
Unity package extraction use the same fresh extraction setting. The existing
`IMPORT_TIMEOUT_SECONDS=300` still bounds upload staging/local project copying
and the indexing phase independently. For this pack, also set
`IMPORT_TIMEOUT_SECONDS=900`; its metadata/indexing phase approached the default
300-second budget in verification. This is separate from
increasing extraction time. Neither setting disables the deadline. Time limits
cannot preempt every blocking storage/database operation, but decoder pipe reads
have a kill watchdog and all copying loops check their deadline.

1. Stop the existing Uvicorn process with Ctrl+C.
2. Add or update the settings above in `backend/.env`, preserving database entries.
   Alternatively, in the same PowerShell terminal used to start the backend:

   ```powershell
   $env:IMPORT_EXTRACTION_TIMEOUT_SECONDS = "900"
   # Allow enough time for this pack's separate metadata/indexing phase:
   $env:IMPORT_TIMEOUT_SECONDS = "900"
   $env:LOG_LEVEL = "INFO"
   # From the repository root, with the existing venv:
   .\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
   ```

3. Open `http://localhost:8000/docs`, expand `POST /api/v1/packages/import`, choose
   **Try it out**, select `TopDownEngine.rar`, and choose **Execute** once.
4. Wait for the synchronous response. Expect HTTP 201, `import_status=completed`
   and `total_assets=3691` for this archive. Sidecars remain stored but are not
   independently indexed. A retry creates a new package UUID; do not reindex the
   failed package because its files were cleaned up.
5. Use `GET /api/v1/packages/{new_package_id}` and
   `GET /api/v1/packages/{new_package_id}/assets?limit=100&offset=0` to verify it.

Extraction logs contain the package UUID, format, solid flag, selected file count,
`duration_seconds`, effective `timeout_seconds`, entries, extracted bytes and
completion/failure status. They omit filenames, temporary paths and connection
strings. The extraction duration does not include later metadata/indexing work.
HTTP 413 remains reserved for payload/size/count limits. A server processing
timeout now returns sanitized HTTP 503 with the package UUID; it is not HTTP 408
(client request receive timeout) or HTTP 504 (a gateway waiting on another server).

Tests in `tests/test_rar_performance.py` cover the one-process contract with 1,500
files, real RAR3/RAR5/solid fixtures, literal selection, bounds, CRC/BLAKE2sp,
timeouts/process termination, duration logging and cleanup/database consistency.
An optional real-pack verification imports into temporary storage and rolls back
an outer PostgreSQL transaction. Run it or the full suite with:

```powershell
cd backend
$env:ARCA_TEST_POSTGRES = "1"
$env:ARCA_TEST_LARGE_RAR_PATH = "/absolute/path/to/TopDownEngine.rar"
python -W error -m unittest discover -s tests -v
```

The optional benchmark reports extraction and complete import duration plus file,
asset and subprocess counts. It does not retain an imported package or change
models, migrations or the source archive.

On this Windows environment, the real pack verification completed extraction in
52.531 seconds and the full import in 351.437 seconds, using one decoder, storing
all 7,988 files and registering 3,691 assets. These measurements include the
existing safe filesystem operations and actual PostgreSQL indexing, metadata,
hashing and dependency stages; they are observations, not latency guarantees.
The failed attempt shown in the original report was also checked: its record was
`failed`, with zero assets/dependencies and no remaining archive or resource files.

## Dependency-aware export preparation and downloads

`POST /api/v1/exports/plans` accepts logical reusable asset IDs, physical asset IDs,
or both. It returns the selected entries, bounded recursive dependencies, original
relative paths, asset and folder `.meta` files, actual file sizes, provenance,
missing/ambiguous references, path/GUID conflicts, source project package
declarations and indexed license references. Shared resources are included once
by storage identity; SHA-256 equality never merges distinct paths or Unity
identities. Unresolved required references, missing source files and path/GUID
collisions block packaging. Incomplete scans are warnings and compatibility stays
explicitly unassessed.

For a validation-only plan, submit for example:

```powershell
curl.exe -X POST http://localhost:8000/api/v1/exports/plans `
  -H "Content-Type: application/json" `
  -d '{"logical_asset_ids":["LOGICAL_ASSET_UUID"],"export_format":"zip"}'
```

You may instead pass `asset_ids`, or combine both lists. `export_format` accepts
`zip`, `unitypackage`, or `unity_project`. ZIP paths are mapped into `Assets/` if
the imported package did not already use an `Assets/` or `Packages/` root. The
manifest reports transformed archive paths alongside original library paths.
For `unity_project`, also provide a connected
`target_project_id`; the response includes a `plan_id`, and prepared history is
recorded through the existing `integration_jobs`/`integration_items` tables.
Inspect the saved plan with:

```powershell
curl.exe http://localhost:8000/api/v1/exports/plans/PLAN_UUID
```

Each request is bounded to 100 selected IDs, 5,000 assets, 10,000 dependency
references and 20,000 manifest files; broader plans return HTTP 422.

Validation-only ZIP/native plans are returned in the POST response and are not
persisted. Generated export status and manifests are persisted in the configured
storage provider (the existing schema requires every IntegrationJob to target a
project). The planner reuses bounded dependency membership and does not modify source files.
Dependency collection covers observed serialized GUID references only; binary
Unity resources, dynamic/runtime references and external packages may be missed.
A plan is never a compatibility certification. If ZIP assets lack original
metadata, generation is blocked unless the caller sets `allow_new_unity_guid` to
true. In that case the ZIP omits a synthetic sidecar, and Unity may assign a GUID
on import; ARCA does not invent or silently replace GUIDs. Native `.unitypackage`
generation always requires original, valid asset and folder metadata.

Generate a real ZIP or native package with the same selection body:

```powershell
curl.exe -X POST http://localhost:8000/api/v1/exports `
  -H "Content-Type: application/json" `
  -d '{"logical_asset_ids":["LOGICAL_ASSET_UUID"],"export_format":"zip"}'
```

The response includes an `export_id`, a terminal `completed`, `blocked` or
`failed` status, validation results, and archive size when complete. Generation
revalidates source file sizes, SHA-256 values, Unity metadata/GUIDs, path
collisions, dependency gaps, project declarations and compatibility evidence.
Shared dependency files are included once by source key and destination path;
equal content hashes never merge distinct Unity identities. Source streams are
hashed again while each archive is written, and archives are staged before
exclusive publication.

```powershell
curl.exe http://localhost:8000/api/v1/exports/EXPORT_UUID
curl.exe http://localhost:8000/api/v1/exports/EXPORT_UUID/manifest
curl.exe -o arca-export.zip http://localhost:8000/api/v1/exports/EXPORT_UUID/download
```

ZIP files preserve Unity-relative assets and `.meta` files and include
`ARCA-EXPORT-MANIFEST.json`. Native `.unitypackage` files use Unity's gzip/tar
GUID-directory records; the manifest is available from the companion API route
because extra top-level records are not assumed safe for Unity's native parser.
Direct project writing and destination conflict resolution are not implemented.
The backend round-trip tests validate the native archive structure with ARCA's
bounded Unity package importer. Import in Unity Editor is a separate compatibility
check; an export remains explicitly unverified until imported and checked in a
disposable project with the intended Unity version and render pipeline.
