# ARCA Library frontend

React + TypeScript + Vite foundation for ARCA's interactive digital library.
Explore at `/` is an original spatial entrance that continues into one
scroll-driven horizontal exhibition. The internal **Studio studies** showcase lives at
`/studio-studies`, preserving its typography, controls and original objects.
Shared application navigation connects the route foundations, with a global
search overlay that carries phrases into `/assets?q=...` for real backend searches.
See [docs/design-system.md](docs/design-system.md) for tokens, component contracts,
font licenses and accessibility rules. See [docs/api-integration.md](docs/api-integration.md)
for the HTTP client, query hooks, backend contracts and live verification.

## Requirements and installation

See [docs/entrance.md](docs/entrance.md) for the interactive category exhibits,
live category navigation, accessibility and Task 08 extension points.

Use Node **22.13+ in the 22.x line**, Node 24.x, or a newer supported even-numbered
release, with **npm 10+**. This setup was verified with Node 22.13.1 and npm 10.9.2.
Use npm for all package operations and commit `package-lock.json` with dependency
changes. No global tooling install is needed.

From the repository root:

```powershell
cd frontend
npm ci
Copy-Item .env.example .env.local
npm run dev
```

On macOS/Linux, use `cp .env.example .env.local` for the copy step.
Open **http://localhost:5173**. Vite uses `strictPort`, so it reports an occupied
port instead of silently moving away from the backend's existing CORS origin.
The backend does not need to run to display or test the showcase.
Run backend development in a separate terminal using its existing instructions;
frontend commands do not start it, migrate its database or touch imported assets.

## Commands

| Command                          | Purpose                                                              |
| -------------------------------- | -------------------------------------------------------------------- |
| `npm run dev`                    | Start Vite on port 5173 with React Fast Refresh                      |
| `npm run build`                  | Check application/tooling TypeScript projects and build to `dist/`   |
| `npm run preview`                | Preview the production build on port 5173; stop the dev server first |
| `npm run lint`                   | ESLint checks with zero warnings permitted                           |
| `npm run type-check`             | Check application, tests and Vite/Vitest configuration types         |
| `npm test`                       | Run Vitest tests once                                                |
| `npm run test:watch`             | Run Vitest in watch mode                                             |
| `npm run check:api`              | Read-only live backend verification                                  |
| `npm run check:api:dependencies` | Include the full persisted dependency count                          |
| `npm run format`                 | Format source, configuration and documentation with Prettier         |
| `npm run format:check`           | Verify formatting without editing files                              |

`npm run preview` is a local verification server, not a production hosting setup.
Production hosting must send app URLs (including detail/deep URLs) to `index.html`.
See [docs/navigation.md](docs/navigation.md) for routing and hosting requirements.

## Environment configuration

`.env.example` contains:

```dotenv
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

Use `.env.local` for machine-specific overrides; restart Vite after changing it.
`src/vite-env.d.ts` declares the public setting's type. `src/app/env.ts` provides
the same development fallback and removes trailing slashes for the HTTP client.
Vite replaces
environment values at build time, so production values must be present before
`npm run build`. **All `VITE_` values are public browser configuration. Never put
database credentials, tokens or other secrets in them.**

Local environment files, `node_modules`, `dist`, `coverage`, Vitest artifacts and
TypeScript build caches are excluded from Git. `.env.example` and the npm lockfile
are intentionally tracked. No backend settings or CORS changes are required.

## Architecture

```text
src/
  app/
    App.tsx              # Application composition and route tree
    routes.tsx           # Lazy route screens under AppLayout
    route-definitions.ts # Route paths/titles and primary navigation links
    App.test.tsx         # React Testing Library showcase smoke test
    env.ts               # Public environment configuration, no HTTP client
    providers.tsx        # Stable TanStack Query provider
    query-client.ts      # Caching and read/mutation retry policy
  assets/fonts/          # Self-hosted WOFF2 files and source manifest
  components/            # ui/, brand/, art/ and reusable navigation primitives
  features/              # Feature-owned components, hooks, state, types and tests
  hooks/                 # API query/import hooks and route disclosure resets
  layouts/AppLayout.tsx  # Persistent header, main landmark, suspense and search
  pages/
    design-system/       # Internal studio moodboard; no router or API calls
    explore/             # Lazy creative entrance composition
    assets/              # Full Collection; preserves query parameters
    inspection/          # Asset route foundation
    vault/               # Game Vault and package contents foundations
    workshop/            # Workshop foundation
    collections/         # Saved collections foundation
    not-found/           # Creative 404 recovery page
  services/api/          # Typed HTTP client and domain endpoint services
  stores/                # Future shared Zustand UI state; currently empty
  styles/
    globals.css          # Tailwind entry, focus and reduced-motion rules
    tokens.css           # Primitive, semantic and component tokens
    fonts.css            # Local @font-face rules with fallback/swap behavior
    components.css       # Interactive and exhibition primitive styles
    showcase.css         # Responsive studio moodboard composition
    application.css      # Navigation, route foundations and URL search layout
    integration.css      # Temporary data lists, metadata and relationship views
  test/
    setup.ts             # jsdom matchers and explicit component cleanup
  types/api.ts           # Actual FastAPI response and parameter contracts
  utils/                 # Small domain-independent utilities
  main.tsx               # BrowserRouter entry and React StrictMode
  vite-env.d.ts          # Typed Vite public environment
```

Unused directories contain `.gitkeep` so they survive a fresh Git checkout.
Do not add speculative business logic to fill these placeholders.

| Prepared feature   | Future responsibility                                   |
| ------------------ | ------------------------------------------------------- |
| `library-wall`     | Spatial category exhibition, discovery and interactions |
| `asset-library`    | Full Collection browsing, filtering and asset lists     |
| `game-vault`       | Archived source games and project provenance            |
| `asset-inspection` | Asset identity, metadata, fingerprints and inspection   |
| `asset-preview`    | Asset-specific preview capabilities                     |
| `workshop`         | Workshop workflow composition                           |
| `search`           | Search controls, criteria and result interactions       |
| `collections`      | Curated asset collections                               |
| `dependencies`     | Dependency inspection and graph interaction             |
| `validation`       | Validation results and review workflows                 |
| `reuse`            | Future asset reuse and integration planning             |

`library-wall/` owns the shared exhibition environment, horizontal camera,
entrance artwork, eight category groupings and Collection/Workshop zones.
`asset-library/category-visuals.ts` contains
the display-only color/name mapping for the existing 15 backend slugs; it creates
no categories and makes no requests. `search/GlobalSearch.tsx` owns the URL-only
overlay. `asset-library/AssetResults.tsx` renders bounded real results and
`asset-inspection/AssetRelationships.tsx` exposes real relationship reads.
The final feature layouts remain placeholders.
See `src/features/README.md` for import/ownership conventions.

Use `@/` for imports from `src`, for example:

```tsx
import { Button } from '@/components/ui';
```

The alias is configured for TypeScript and Vite; Vitest shares Vite's resolution.
Pages compose features, features own their business logic, and shared components
stay independent of specific pages. Query handles server state; Zustand
is available for client/UI state. React Router now owns URLs, navigation and the
shared layout; native fetch uses the configured backend API URL.

## Installed library choices

`package.json` pins direct versions; `package-lock.json` records the full resolved
tree. React 19 is paired with Fiber 9 and Drei 10, following their peer ranges.
React Router 7 and jsdom 27 support the existing Node 22.13 runtime; newer major
lines currently require newer Node patch releases. TypeScript 6.0 remains inside
typescript-eslint's supported range, while TypeScript 7 does not.

| Area                 | Packages                                                                                                                  |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| Rendering            | `react`, `react-dom`                                                                                                      |
| Tooling              | `vite`, `@vitejs/plugin-react`, `typescript`                                                                              |
| Styling              | `tailwindcss`, `@tailwindcss/vite`                                                                                        |
| Navigation and state | `react-router`, `@tanstack/react-query`, `zustand`                                                                        |
| Animation            | `gsap`, `framer-motion`                                                                                                   |
| 3D                   | `three`, `@react-three/fiber`, `@react-three/drei`                                                                        |
| Icons                | `lucide-react`                                                                                                            |
| Types                | `@types/react`, `@types/react-dom`, `@types/three`, `@types/node`                                                         |
| Lint/format          | `eslint`, `@eslint/js`, `typescript-eslint`, React hooks/refresh plugins, `eslint-config-prettier`, `prettier`, `globals` |
| Tests                | `vitest`, `jsdom`, `@testing-library/react`, `@testing-library/dom`, `@testing-library/jest-dom`                          |

Tailwind **4** uses the official Vite plugin and `@import 'tailwindcss'` in the
global stylesheet. It does not use the older Tailwind 3 `init -p`, PostCSS setup
or `@tailwind base/components/utilities` directives. The exact brand palette,
fonts, spacing, breakpoints and shadows are exposed with Tailwind's `@theme` API
in `src/styles/tokens.css`.

Lucide provides accessible named controls with decorative SVG icons. Current
hover/focus and entry animations use CSS tokens with reduced-motion overrides.
GSAP owns the horizontal camera and hover record motion; React Three Fiber and
Drei power the optional procedural exhibition models. Zustand and Framer Motion
remain available for future features; React Router provides navigation. No new
dependencies were needed for this visual refinement. Bowlby One SC is bundled with
its OFL license; Hot Pink adds an artistic accent while preserving Bubblegum.
The Retro Arcade Pop refinement uses Studio Mist `#EAE6F2`, adds Arcade Blue,
Comic Green and Cherry Red, and self-hosts Pixelify Sans for selective edition
details. Existing layout, navigation, handwriting and backend integration remain
intact. See the design-system guide for foreground contrast and texture rules.

## Verification and scope

```powershell
npm run build
npm run lint
npm run type-check
npm test
npm run format:check
```

Tests cover the showcase, buttons, search clear/error behavior, tooltip focus and
Escape dismissal, overlay focus boundaries/restoration and scroll locking,
category mappings, object names/captions, palette contrast and local font rules.
Routing tests cover all screens, active links, URL queries, shortcuts, search
focus, mobile navigation, browser history and unknown-route recovery.
API tests cover request encoding, response/error handling, pagination, filters,
query cancellation/caching, import preparation and temporary data views. Mocks
exist only in automated tests; the running application always requests real data.
Vitest is configured to preserve raw CSS imports for token contract tests. The
dialog tests simulate jsdom's missing native top layer; real browser behavior
should also be checked using the manual checklist in the design-system guide.

ARCA's creative direction is a colorful spatial digital library, inspired by
the exhibition experience at https://www.markys11.co.uk/. The reference could
not be fetched during this work. No source code or proprietary assets were
copied. The exhibition includes original CSS/SVG studies and six procedural 3D
props, rendered through one lazy, demand-driven canvas with responsive static
fallbacks. The arcade, shelf books and entrance vinyl navigate to existing Vault
and live category routes; Patch opens a small dismissible guide. The camera
progress uses the Lime Pop token and browser Back restores the prior camera
position. Asset inspection and collection selection now expose a functional
export dialog backed by the export-plan and archive endpoints. ZIP downloads and
native `.unitypackage` generation are available; Editor import compatibility and
direct destination-project integration still require separate verification.
See [docs/entrance.md](docs/entrance.md) for the current
scene map, rendering strategy and Task 08 extension boundaries. Existing backend
capabilities and imported files are unchanged.
