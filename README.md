<div align="center">
  <img src="docs/media/arca-banner.svg" alt="ARCA Library - Old assets. New stories." width="100%">
</div>

# ARCA Library

**Old assets. New stories.**

ARCA is a centralized game asset management platform for studios that work across multiple Unity projects. It turns scattered archives and project files into a searchable library, preserving provenance and Unity metadata while making reuse easier to validate.

[![React](https://img.shields.io/badge/React-19-13C4CF)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-6-3178C6)](https://www.typescriptlang.org/)
[![Python](https://img.shields.io/badge/Python-3.12+-FFD23F)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.166-009688)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-336791)](https://www.postgresql.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-E52B91.svg)](LICENSE)

## Not your average asset library.

Your studio's assets deserve more than a folder tree. ARCA brings them together in an interactive digital gallery, where every collection becomes something to explore.

<div align="center">
  <img src="docs/media/arca-wall.gif" alt="The Library Wall, an interactive journey through ARCA's asset collections" width="100%">
</div>

*The Library Wall — an interactive journey through ARCA's asset collections.*

## Why ARCA

Studio assets become difficult to manage when they are scattered across old projects and collections:

- previously built effects and animations are hard to locate;
- teams repeatedly create assets that already exist;
- large project directories consume search and inspection time;
- duplicated files split provenance across collections;
- Unity references and GUIDs can break during transfers;
- dependencies are difficult to understand before reuse.

ARCA imports and indexes asset packs, identifies repeated physical files, extracts Unity sidecar and GUID information, exposes dependency relationships, and prepares dependency-aware exports.

## Core capabilities

| Capability | Status |
| --- | --- |
| ZIP, RAR and native `.unitypackage` imports | Implemented |
| Archived and authorized local Unity project imports | Implemented |
| SHA-256 duplicate detection | Implemented |
| Automatic extension-based classification | Implemented |
| Global search and filters | Implemented |
| Unity metadata and GUID extraction | Implemented |
| Direct, reverse and bounded recursive dependency queries | Implemented |
| Asset inspection and relationship views | Implemented |
| Dependency-aware export planning and ZIP or `.unitypackage` export | Implemented |
| Interactive Library Wall and Full Collection | Implemented |
| Game Vault and Import Workshop | Implemented |
| Image, audio, font, model and preview presentation | Partially supported by available asset format and preview pipeline |
| Direct Unity Editor project integration | Optional preview worker; not direct asset synchronization |
| Authentication, multi-user authorization and tenant isolation | Not implemented |

Dependency coverage varies with asset type, Unity serialization format and available source dependencies. Dynamic C# and runtime-loaded references are not fully inferred.

## Explore ARCA

- **Library Wall:** an interactive, horizontal visual gallery organized by asset categories.
- **Full Collection:** bounded search, filters, duplicate views and reusable asset browsing.
- **Game Vault:** package and project provenance.
- **Inspection Room:** asset identity, metadata, previews and relationships.
- **Workshop:** archive and Unity project import workflows.
- **Collections:** saved asset selection and curated collection UI.
- **Export:** dependency-aware planning, validation and downloadable ZIP or Unity package output.

<div align="center">
  <img src="docs/media/full-collection2.png" alt="ARCA Full Collection interface" width="100%">
</div>

## Workflow

```mermaid
flowchart LR
    Import --> Index --> Classify --> Discover --> Inspect --> Validate --> Export --> Reuse
```

ARCA separates physical files from logical reusable assets. Physical files are stored and fingerprinted. Logical assets carry package, project and category provenance. When Unity metadata is available, GUID references are resolved and related files can be inspected recursively within configured bounds.

Preserving Unity `.meta` files and GUIDs matters because a Unity package path can point to a stable identity even when a file moves. ARCA retains package layout and original sidecar metadata rather than regenerating ownership information.

## Architecture

```mermaid
flowchart LR
    Browser[React frontend] --> API[FastAPI backend]
    API --> PostgreSQL[(PostgreSQL)]
    API --> Storage[(Managed local storage)]
    API --> Import[Import and indexing]
    API --> Search[Search and SHA-256 discovery]
    API --> Graph[GUID dependencies]
    API --> Preview[Preview services]
    API --> Export[Export planning and writers]
    Preview --> Unity[Optional Unity Editor worker]
```

See [docs/architecture.md](docs/architecture.md) for the component relationships.

## Technology

**Frontend:** React 19, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, Zustand, GSAP, Framer Motion, Three.js and React Three Fiber.

**Backend:** Python 3.12+, FastAPI, SQLAlchemy, Alembic, PostgreSQL, Pydantic settings.

**Asset processing:** ZIP and RAR extraction, native Unity package parsing, YAML and `.meta` parsing, GUID dependency resolution, SHA-256 fingerprinting and local filesystem storage.

**Testing:** Python `unittest`, Vitest, React Testing Library, ESLint, Prettier and TypeScript project checks.

## Getting started

### Requirements

- Git
- Python 3.12 or later
- Node.js 22.13+ in the 22.x line, 24.x or a newer supported even-numbered release
- npm 10+
- PostgreSQL
- 7-Zip with RAR support for RAR imports
- Unity Editor 6000.3.24f1 for the optional preview worker

### Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Update `backend/.env` with PostgreSQL credentials and storage settings. Create the database, then apply migrations:

```powershell
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
```

API documentation is available at `http://localhost:8000/docs`.

### Frontend

```powershell
cd frontend
npm ci
Copy-Item .env.example .env.local
npm.cmd run dev
```

Open `http://localhost:5173`.

## Usage

1. Start PostgreSQL, the FastAPI server and the Vite application.
2. Open the Workshop.
3. Import a ZIP, RAR or `.unitypackage` file.
4. Wait for indexing to complete.
5. Browse or search the Full Collection.
6. Inspect an asset and review dependencies or previews.
7. Select assets and prepare an export plan.
8. Validate the plan and download a ZIP or native Unity package.

Use only archives and assets that you own or are authorized to redistribute.

## Repository structure

```text
backend/
  app/                 FastAPI application, services and models
  alembic/             Database migrations
  tests/               Backend regression and integration tests
frontend/
  src/                 React application
  docs/                Frontend implementation guides
docs/                  Public architecture and configuration reference
storage/               Local runtime-managed content; ignored by Git
```

## Testing

```powershell
cd backend
python -W error -m unittest discover -s tests -v

cd ../frontend
npm test
npm run lint
npm run type-check
npm run build
npm run format:check
```

## Current limitations

ARCA is actively developed and is not configured as a public multi-user hosting service. Authentication, authorization and tenant isolation are not implemented.
Unity preview and dependency coverage are incomplete for dynamic C#, runtime-loaded references, external packages and incompatible render pipelines.
Local filesystem integration is restricted to configured roots. Commercial Unity assets retain their original licenses and must not be redistributed without permission.

## Roadmap

- Broader Unity preview and compatibility coverage
- Improved C# and runtime reference intelligence
- Unity Editor plugin integration
- Asset versioning and team workflows
- Authentication and access control
- Semantic search
- Cloud or studio-server storage

## Contributing and license

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
ARCA Library source code is licensed under the [MIT License](LICENSE).
Imported third-party assets retain their original licenses and redistribution terms.
