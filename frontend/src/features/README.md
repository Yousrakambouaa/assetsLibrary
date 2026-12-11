# Feature boundaries

Each feature owns one capability. `asset-library/category-visuals.ts` provides
display tones for the existing backend slugs; it does not seed categories or make
API requests. Add components, hooks,
services, stores, types and colocated tests within a feature as they become useful;
avoid creating empty sublayers for every feature in advance.

- `library-wall`: shared wall/floor, original entrance and eight category
  exhibitions, live category directory, single ScrollTrigger camera, lime
  progress, DOM route portals and shared demand-rendered 3D exhibit props.
  Procedural models use one optional canvas with static mobile/reduced-motion
  fallbacks; keep category data and accessible navigation in the DOM.
- `asset-library`: Full Collection browsing.
- `game-vault`: archived games and project provenance.
- `asset-inspection`: metadata, GUIDs and fingerprints.
- `asset-preview`: file-type-specific previews.
- `workshop`: Workshop composition and workflows.
- `search`: search/filter interactions.
- `collections`: curated collections.
- `dependencies`: dependency relationships and graph interactions.
- `validation`: validation and review workflows.
- `reuse`: reuse planning and future integration workflows.

Pages compose features. Keep reusable UI in `@/components`, domain-independent
helpers in `@/utils`, and shared transport logic in `@/services`. Do not
import a page from a feature. Prefer a feature's explicit public exports over
reaching into another feature's internal files. Add shared types only when more
than one feature actually needs them.

TanStack Query owns remote/cache state; Zustand is available for shared client/UI
state. Do not duplicate the same server cache in both. Route composition lives
in `@/app/routes.tsx`, with the persistent shell in `@/layouts/AppLayout.tsx`.
`search/GlobalSearch.tsx` owns the accessible search overlay. Its URL is consumed
by the Collection page's API queries. Shared endpoint services live in
`@/services/api`, wire types in `@/types/api`, and reusable query/import hooks in
`@/hooks`. Features compose those hooks without duplicating fetch/cache logic.
Imported-asset 3D previews and complete feature workflows remain future work.
