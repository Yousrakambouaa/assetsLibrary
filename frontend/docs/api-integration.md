# Backend API integration

The running frontend uses real HTTP requests. Mock responses live only under
automated tests. Backend routes, Pydantic schemas and existing response envelopes
were inspected before writing the TypeScript contracts; backend code is unchanged.

## Configuration and startup

From `frontend/`, copy `.env.example` to `.env.local` if needed:

```dotenv
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

Restart Vite after changing public environment values. Production values must
exist before building. Never put secrets in `VITE_` settings. CORS must allow the
frontend origin `http://localhost:5173`; the client uses no credential cookies.
An HTTPS deployment also needs an HTTPS API to avoid mixed-content blocking.

Start the existing backend in its own terminal using its existing virtualenv,
configuration and database, following `backend/README.md`. For the configured
Windows virtualenv, from the repository root:

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

In a separate terminal:

```powershell
cd frontend
npm ci
npm run dev
```

No reimport, migration or database reset is needed. Explore and Studio studies
work independently; API-backed screens show loading/errors if the backend is down.

## Modules and hooks

`services/api/client.ts` provides the typed native-fetch client, URL encoding,
timeout/cancellation, JSON/form handling and normalized `ApiError` information.
`types/api.ts` mirrors actual wire fields, including nullable GUIDs and JSON
metadata. Types are compile-time contracts, not a full runtime schema validator.
Empty/null/non-JSON success bodies are treated as protocol failures, not zero
results. No Axios, schema library or mock server dependency was introduced.

| Domain service               | Existing endpoints                                                                             | Reusable hooks                                                                       |
| ---------------------------- | ---------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| `healthApi`                  | `GET /health`, `/health/db`                                                                    | `useBackendHealth`, `useDatabaseHealth`                                              |
| `assetsApi`                  | `GET /categories`                                                                              | `useCategories`                                                                      |
| `assetsApi`                  | `GET /assets`, `/assets/facets`, `/assets/{id}`                                                | `useAssets`, `useAssetFacets`, `useAsset`                                            |
| `assetsApi`                  | `GET /assets/duplicates`, `/assets/{id}/duplicates`                                            | `useDuplicateGroups`, `useAssetDuplicates`                                           |
| `packagesApi`                | `GET /packages`, `/packages/{id}`, `/packages/{id}/assets`                                     | `usePackages`, `usePackage`, `usePackageAssets`                                      |
| `projectsApi`                | `GET /projects`, `/projects/{id}`                                                              | `useProjects`, `useProject`                                                          |
| `dependenciesApi`            | `GET /assets/{id}/dependencies`, `/dependencies/recursive`, `/dependents`, `/dependency-graph` | `useDependencies`, `useRecursiveDependencies`, `useDependents`, `useDependencyGraph` |
| `packagesApi`, `projectsApi` | `POST /packages/import`, `/projects/import`, `/projects/import/archive`                        | `useImportMutations`                                                                 |

All reads accept an `AbortSignal`; query functions consume TanStack Query's
signal, aborting obsolete/unmounted fetches. IDs are path-encoded. Cache keys
include every filter, ID, sort, pagination and graph parameter. Search and
facets have different response contracts; package contents use full asset
records, whereas global search provides lighter records with provenance.

Query defaults: 30-second freshness, 5-minute unused-cache retention, no refetch
on window focus. Categories stay fresh 5 minutes; health stays fresh 10 seconds
and does not retry. Other reads retry network/timeouts/5xx errors once after
1 second. Cancellation, validation, 4xx and protocol failures are not retried.
Stale data remains labeled when refresh fails. Mutations never retry automatically.
Successful or failed imports invalidate library queries because failed imports
can leave an intentional failed package record on the backend.

Reads time out after 30 seconds. Prepared import services allow 30 minutes for
synchronous upload/extraction/indexing; the backend's own configured limits still
apply. Multipart uploads send one `file` field and let the browser set boundaries.
Local imports send JSON `{ "path": "..." }`; backend allowed-root restrictions
still apply. Mutations accept caller cancellation, but aborting HTTP cannot undo
an import already processing on the server. No upload form invokes these yet.

Network/unavailable errors have safe readable messages; 5xx diagnostics are never
shown. FastAPI 422 field locations/messages are available without copying
submitted values into error objects. Import errors retain optional `package_id`.
Lists distinguish pending/offline, empty, failure and loaded states; failures
offer retry rather than displaying fabricated zero totals.

## Search, pagination and filtering

Full Collection consumes supported query parameters from `/assets?...`:

- `q`: literal case-insensitive phrase in name or path, at most 256 characters.
- `category_id`, `category_slug`, `extension`, `package_id`, `project_id`.
- `min_file_size`, `max_file_size`, `unity_guid`, `sha256`.
- `metadata_status`: `valid`, `missing`, `malformed`, `unsupported`, `not_extracted`.
- `has_duplicates`: `true` or `false`.
- `dependency_status`: `resolved`, `missing`, `ambiguous`, `builtin`, `unresolved`, `none`.
- `created_from`, `created_to`, `imported_from`, `imported_to`: timezone-aware ISO timestamps.
- `sort`: `name`, `relevance`, `file_size`, `created_at`, `updated_at`; `order`: `asc`, `desc`.
- `offset`: 0–1,000,000; `limit`: 1–100. Defaults are 0/20.

Backend search defaults to relevance descending with a phrase, otherwise name
ascending. Backend stable tie-breakers remain authoritative. All filters combine
with AND. UUID, hex and timestamp validation remains authoritative on the backend;
obviously invalid pagination/enums/ranges are rejected before searching. Unrelated
UI URL parameters are ignored, not forwarded to FastAPI's strict query schemas.
Empty extension values are retained to select extensionless assets. Integers in
the frontend are limited to JavaScript's exact safe range; arbitrary 64-bit file
sizes beyond that range are not represented exactly by ordinary JSON numbers.

Examples:

```text
/assets?q=player&category_slug=scripts&extension=cs&sort=relevance&order=desc
/assets?has_duplicates=true&min_file_size=0&limit=10
/assets?metadata_status=missing&dependency_status=missing
/assets?created_from=2026-01-01T00%3A00%3A00Z&sort=created_at&order=desc
```

Previous/Next preserve active filters and `q` in the URL. Facet requests strip
listing offset/limit/sort/order and use `facet_offset`/`facet_limit` instead.
Each facet retains **all active filters, including its own dimension**; counts
cover all matches before asset pagination. Facet choices, package/project listings,
duplicate groups/members, and graph traversal all have their own bounded service
parameters. Projects support `project_type=archived_game|unity_project`.

## Connected temporary screens

- `/assets`: paginated real results, category/provenance details, matching facet
  counts, category total and global identical-content group total.
- `/assets/{id}`: real identity, GUID, fingerprint, preserved metadata JSON,
  duplicates, direct/reverse references and bounded graph JSON/counts. Relationship
  lists show up to 10 items; graph requests depth 3/node limit 100 and labels truncation.
- `/vault`: paginated packages plus the first 20 source projects and provenance.
- `/vault/{id}`: import status/count and paginated indexed resources.
- `/workshop`: backend health and PostgreSQL connectivity checks. No import UI.
- Explore is the spatial entrance and reads real asset/category totals. Studio
  studies and Saved collections retain their existing roles.

Dependency coverage notes and binary-content compatibility warnings come from
the API. Empty dependency results do not prove full coverage of binary assets,
runtime loads, dynamic C# references or external packages. A matching fingerprint
does not establish Unity integration compatibility.

## Automated and live verification

```powershell
npm run build
npm run lint
npm run type-check
npm run format:check
npm test
npm run check:api
# Optional exact persisted dependency count across all registered assets:
npm run check:api:dependencies
```

`check:api` loads the same development `VITE_API_BASE_URL` configuration. It uses
GET requests only, prints actual counts and package names, compares global/facet
asset totals and checks detail/duplicate/dependency routes on an actual returned
asset. `check:api:dependencies` sums direct dependency endpoint totals per asset, using
four concurrent reads at most. It can take time on a large library and assumes
no concurrent import/reindex/delete while comparing totals. No expected library
counts are hardcoded. The backend has no global dependency-count endpoint.

Live verification on December 11, 2026 retrieved **3,691 assets, 15 categories,
3,738 persisted dependency records, 41 duplicate-content groups and one completed
TopDownEngine package**. No project records were registered; this package is a
standalone import. Global search and facet totals agreed. The dependency count
summed direct-reference totals for all 3,691 registered assets. These are observed
values, not application constants; rerun the checker for current values.

Real Chromium review covered all nine route outcomes at 320/390/768/1440px,
with real API results, package/asset details, dependency reads, health, pagination,
keyboard search, browser history, font loading and no runtime errors. The backend
was initially unavailable and later became available; no backend restart, reimport
or settings change was performed by this task. Automated tests use test-only
fixtures independently of the real library.

For manual frontend verification, open Workshop and confirm both health results;
open Vault and an existing package, follow an asset into Inspection, expand its
metadata, and submit a search using Ctrl/Cmd+K. Check the Network panel for the
configured API origin, parameter encoding and CORS. Use Previous/Next, reload a
filtered URL, and navigate back/forward. Stop the backend temporarily to inspect
safe errors/retry, then restart it and retry. Never reimport TopDownEngine just
to test connectivity.

Final Library Wall composition, full filtering/import interfaces, asset previews,
validation APIs, collections APIs and export remain outside this task.
