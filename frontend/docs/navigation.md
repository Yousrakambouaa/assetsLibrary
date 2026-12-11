# Application navigation and search

Run `npm run dev` from `frontend/`, then open http://localhost:5173. The backend
is needed for live data views. Explore begins an original continuous exhibition:
desktop vertical scrolling moves the camera horizontally, while mobile and
reduced-motion layouts read linearly. See [entrance.md](entrance.md) for the
shared world, camera behavior, interaction and extension points.

## Available routes

| URL                 | Screen                                    |
| ------------------- | ----------------------------------------- |
| `/`                 | Creative entrance / Explore               |
| `/assets`           | Full Collection                           |
| `/assets/:assetId`  | Inspection Room                           |
| `/vault`            | Game Vault                                |
| `/vault/:packageId` | Package contents                          |
| `/workshop`         | Workshop                                  |
| `/collections`      | Saved collections                         |
| `/studio-studies`   | Preserved internal design-system showcase |
| Any other path      | Creative 404 with recovery links          |

Every route has a document title. Feature layouts remain temporary foundations.
Collection, Vault, package contents and Inspection now load real backend data;
Workshop exposes backend/database health. Detail identifiers are verified by
their backend detail endpoints, including 404/422 handling.

`app/route-definitions.ts` centralizes paths and titles. `app/routes.tsx` composes
lazy-loaded pages under `layouts/AppLayout.tsx`. The persistent layout owns the
header, skip link, single main landmark, loading/error boundaries and search.
The showcase keeps its original moodboard composition inside this shell.

## Navigation and accessibility

The wordmark links to Explore. Desktop links expose Explore, Vault and All
Assets alongside search, saved collections and the prominent Workshop link.
On smaller screens a named menu button exposes the same destinations; saved
collections moves into this menu at narrow widths. The Workshop control remains
visible. Active destinations use `aria-current`, a color fill and an underline
or inset mark. Asset and package detail routes retain their parent active state.

All destinations are real links. Browser back/forward and opening links in new
tabs retain their normal behavior. Escape closes the mobile menu and restores
its trigger's focus. Navigating dismisses open menus and search, including when
returning to a previous history entry. Route changes focus the main landmark
without forcing scroll position. A visible-on-focus skip link reaches it.

The header is sticky in the document flow. It installs no scroll listeners,
scene transforms, scroll smoothing or GSAP timelines. Future gallery animations
and Three.js scenes should belong to their feature and clean up on unmount.
Only modal overlays temporarily lock body scrolling using the shared utility.

## Global search foundation

Click Search or press **Ctrl+K / Cmd+K**. The existing native modal foundation
provides a named dialog, inert background, focus containment and scroll locking.
Focus starts in the search input; repeated shortcuts refocus that input rather
than stacking dialogs. Search is not opened over another active studio dialog.
**Escape** closes search even when text is present, returning focus to the
previous control. The standalone showcase search still clears text on Escape.

Press Enter or select **Search collection** to navigate to `/assets?q=...`.
Leading/trailing whitespace is trimmed; an empty query navigates to `/assets`.
Search input is limited to 256 characters. URLSearchParams handles encoding, so
spaces, Unicode, `&`, `/`, `+` and `%` survive submission. For example:

```text
/assets?q=stone+wall
/assets?q=rock+%26+roll
```

Full Collection reads `q` from the URL and displays it as text, including after
refresh or history navigation. Reopening search pre-fills the current query.
No results or counts are fabricated. Full Collection forwards the supported URL
filters, sort and pagination to the backend; facets retain every active filter.
See [api-integration.md](api-integration.md) for supported criteria and errors.

## Palette refinement

The central accent is **Turquoise `#13C4CF`**. Its foreground is Soft Black,
approximately 7.62:1 contrast. A darker mixed teal supports readable accent text.
The page background is **Studio Mist `#EAE6F2`**, a soft lilac neutral with about
13.27:1 contrast against Soft Black. Gallery White and the other brand swatches
remain unchanged. Arcade Blue, Comic Green and Cherry Red add supporting print
colors; selective Pixelify Sans details accompany stronger outlines and static
paper texture. See [design-system.md](design-system.md) for token details.

## Verification and deployment

```powershell
npm run build
npm run lint
npm run type-check
npm run format:check
npm test
```

Tests cover direct routes, titles, links, active states, search shortcut guards,
focus/dismissal, encoded queries, browser history, mobile menus and unknown URLs,
alongside existing component, palette and font contracts. Real Chromium review
covers all routes at 320, 390, 768 and 1440 CSS pixels, native Enter submission,
Ctrl/Cmd shortcuts, native history, reduced motion and horizontal overflow.
Manual screen-reader and cross-browser review remain useful before production.

Vite development and preview servers support direct application URLs. Production
hosting must serve `index.html` for unknown frontend paths while serving actual
static files normally. Keep backend `/api` routing separate. A client-side 404
screen does not itself set the hosting server's HTTP response status.

Additional category exhibitions, live asset previews and export remain future
work. No new dependencies were introduced. Backend code, database and imported
assets are unchanged.
