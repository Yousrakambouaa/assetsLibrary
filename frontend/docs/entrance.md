# Interactive horizontal exhibition

Open **http://localhost:5173/**. Explore is one connected exhibition, not a stack
of unrelated landing-page sections or a horizontal carousel. The persistent
application header stays outside the scene and continues to provide route and
search access. The wall keeps Studio Mist `#EAE6F2`, ARCA's existing colors, and
the existing self-hosted fonts. The locally drawn entrance artwork remains
original.

## World and zones

`features/library-wall/scene.ts` owns the logical coordinate system:

| Zone                  | World X | Width | Purpose                                                                 |
| --------------------- | ------: | ----: | ----------------------------------------------------------------------- |
| Entrance              |       0 |  1600 | Identity, original artwork, real library tally and Press Start          |
| Wall studies          |    1600 |  1600 | A small set of reusable object studies and the real asset-browsing link |
| Collection & Workshop |    3200 |  1600 | Functional links to `/assets` and `/workshop`                           |

The complete world is 4800 × 1100 logical units, with the floor beginning at
y=710. `ExhibitionEnvironment` owns the wall, floor, viewport, camera track and
journey progress. `ExhibitionZone` supplies a zone's coordinates to its children.
`WallObject` positions reusable artwork in that zone and keeps arrival/parallax
wrappers separate from the camera. Future categories can extend `ZONES` and use
these same primitives; they should not make separate carousels or scroll roots.

## Desktop camera and native scrolling

On fine-pointer screens at least 1024px wide and 600px tall, when reduced motion
is off, `useHorizontalJourney` attaches one GSAP ScrollTrigger to the world.
ScrollTrigger pins the scene viewport below the sticky application header and
maps the measured horizontal overflow to native vertical document scroll. The
camera moves from x=0 to the negative width of the content beyond the viewport.
Scrolling up reverses the same mapping. No wheel or touch handler takes over
input, and the document's horizontal width stays within the viewport.

Travel is measured from rendered world and viewport dimensions. The scene scales
to the usable height and sets its logical world width; resize, orientation,
header-size and font readiness schedule a ScrollTrigger refresh. A visible
progress bar reports journey completion, and its label indicates the vertical
scroll direction. Journey links target real zone anchors and advance the camera;
regular or modified anchor clicks retain browser behavior. Focus moving to an
offscreen link reveals it in the viewport, preserving keyboard access.

The header remains outside the pin/camera tree. Search's native dialog remains
in the top layer. A resize is deferred while that dialog is open and refreshed
when it closes. On route or responsive-mode cleanup, ScrollTrigger, observers,
listeners, transforms and measured inline styles are reverted.

## Start, destination and real data

Press Start is an anchor to the named `#library-wall` zone in this same world.
Activating it advances to that threshold and moves focus there without a second
scroll jump. Full Collection and Workshop portals link to the existing working
routes. The collection zone closes the exhibition with those routes, rather than
inventing an unsupported feature.

The entrance tally uses the existing asset and category query hooks. It displays
server-returned counts (including a returned zero) and small pending or
unavailable states. Counts are never hardcoded. Existing collection, search,
Vault and Workshop functionality remains available from both the persistent
navigation and exhibition links.

## Mobile, reduced motion and accessibility

Touch/coarse-pointer and narrow viewports, short viewports, and reduced-motion
users receive a responsive linear reading layout from the same scene content.
There is no horizontal drag requirement and no pinned camera. Motion setup uses
GSAP media matching and cleans up when preferences or viewport capabilities
change. Entrance arrival motion is separately scoped to entrance artwork; the
vinyl gently rotates while hovered, then eases to a stop, and remains still when
reduced motion is requested.

The scene has one primary heading and named zone headings/anchors. Visible focus
is retained, focus navigation reveals offscreen horizontal targets, links keep
native keyboard semantics, and decorative SVGs are hidden from assistive
technology. The focus destination is not trapped. Forced-colors styles keep
portals and progress legible. There is no WebGL scene, canvas, continuous
animation loop, external image request or full-screen loading state.

## Local verification

```powershell
cd frontend
npm run build
npm run lint
npm run type-check
npm run format:check
npm test
```

The Playwright-free browser review script at `.qa/horizontal-review.mjs` uses a
local headless Chrome installation and the running Vite app. It checks five
desktop viewports, forward/reverse wheel scrolling, pin and progress, focus
visibility, end portals, mobile and reduced-motion fallback, vinyl motion,
search, route cleanup, overflow and runtime errors. It saves local screenshots
under `.qa/screenshots/`.

## Task 07 extension points and current limits

Task 07 can add category exhibitions as further `ExhibitionZone` instances and
`WallObject` placements in `scene.ts`, extending the same world and measured
camera travel. Keep the entrance's first 1600 units stable, retain one ScrollTrigger
and keep interactive controls in the document's normal focus order. Route links
and category destinations should use real API-backed routes. `WallStudies` is
explicitly a small design study, not a claim that every category is displayed.
There are not yet 15 live category exhibitions, asset-specific preview objects,
audio playback, export or Unity integration. No backend, database, or imported
asset files were changed for the exhibition.
