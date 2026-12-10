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
`source_type` becomes `zip`, `rar` or `unitypackage`; `total_assets` stays zero
until the separate indexing task.
No scripts or binaries from archives are executed.

Configure the following environment settings (relative executable paths resolve
from the repository root):

| Setting | Default |
| --- | --- |
| `IMPORT_MAX_UPLOAD_BYTES` | `536870912` (512 MiB) |
| `IMPORT_MAX_EXTRACTED_BYTES` | `2147483648` (2 GiB) |
| `IMPORT_MAX_FILES` | `10000` (all archive members, including directories and Unity package internal files) |
| `IMPORT_TIMEOUT_SECONDS` | `300` |
| `SEVEN_ZIP_PATH` | Auto-detect `7z`/`7zz` on PATH or `C:/Program Files/7-Zip/7z.exe` on Windows |

RAR requires a full, compatible [7-Zip](https://www.7-zip.org/) installation
with RAR support. The reduced `7za` build may lack RAR codecs. A missing or
unlaunchable executable returns HTTP 503 with configuration guidance. ZIP uses
Python `zipfile`; RAR metadata uses `rarfile`, with 7-Zip streaming each validated
member to stdout. The executable is invoked without a shell, with a processing
deadline, and never gets an archive-controlled destination directory. Native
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
Bad or unsafe archives return 422, unsupported formats 415, limits 413, and
storage/database availability failures 503.

On handled failures, files successfully saved by that import (including its
original archive) are deleted; existing files are never removed on a collision.
Provider deletion may leave empty local directories. Cleanup failures are reported
explicitly. A `failed` package's planned `storage_key` no longer identifies a file.
The existing schema has no import-error-message column, so detailed failure
reasons are returned by the request rather than persisted in a new field.
Database/filesystem operations are not one atomic transaction; a process crash
or database outage can require reconciliation of `processing` packages. No
background job queue, automatic classification, asset records, GUID processing,
dependency resolution or Unity project import is included.

The standard test suite uses isolated temporary storage and a disposable SQLite
table for package tests. Real RAR tests run when 7-Zip is available. To also run
PostgreSQL persistence tests using rollback-only transactions against the existing
schema (no migrations or lasting test records):

```powershell
$env:ARCA_TEST_POSTGRES = "1"
python -W error -m unittest discover -s tests -v
```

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
packages belong on the package endpoint. Asset classification, individual asset
indexing, dependency resolution, native package export and direct editor
integration remain outside this task.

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
commits `processing` before copying; successful Project registration and package
completion are committed together. On handled failures, pending Project rows are
rolled back, the package is marked `failed`, and files written by that import are
removed. Preflight rejections of local directories do not create package rows.

Local sources are opened read-only, never modified, and checked for path escapes,
symlinks, junctions, hard links, special files, case conflicts and changes during
copying. Storage must be outside the source project; this is checked before the
local API initializes storage. Keep source trees stable during imports and give
the server read access only to intended source roots. External files referenced
by a manifest are never read. No directory-browsing or arbitrary file-read API is
provided. Disallowed local paths return 403; invalid or unsafe source projects
return 422; size/count/time limits return 413.

The Unity importer reuses archive detection, member streaming, upload guards,
storage, byte/count/time budgets, and package failure cleanup. No model changes,
migrations, individual asset records, classification, GUID extraction, dependency
resolution, background jobs or direct Unity integration are included. `total_assets`
remains zero. Existing process-crash reconciliation and empty-directory limitations
of package imports also apply. Run all tests using the command above; when
`ARCA_TEST_POSTGRES=1`, Unity Project/Package registration is also verified against
the existing PostgreSQL schema inside rollback-only transactions.
