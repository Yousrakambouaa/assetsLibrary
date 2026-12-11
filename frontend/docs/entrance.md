# Interactive horizontal exhibition

Open **http://localhost:5173/**. Explore is one connected exhibition: on desktop,
native vertical scrolling moves the camera horizontally along the wall. Mobile,
touch and reduced-motion layouts present the same places in a linear reading
order. The persistent app header stays outside the camera. Studio Mist, ARCA's
palette and local fonts remain in place; all new category illustrations are
original CSS or SVG.

## Shared world

`features/library-wall/scene.ts` owns the 11,550 × 1,100 logical world. Its first
1,600 units remain the approved entrance. The floor begins at y=710. Eight
category groupings follow, then the real Collection and Workshop destinations:

| Area                  |     X | Width | Categories                                  |
| --------------------- | ----: | ----: | ------------------------------------------- |
| Entrance              |     0 | 1,600 | ARCA identity, original artwork, live tally |
| The Bookshelf         | 1,600 | 1,100 | Scripts, Documentation, Configuration       |
| Record Corner         | 2,700 |   900 | Audio                                       |
| The Collectibles      | 3,600 | 1,100 | 3D Models, Prefabs                          |
| Motion Studio         | 4,700 |   950 | Animations                                  |
| The Art Wall          | 5,650 | 1,250 | Textures and Images, Fonts, UI              |
| Material Lab          | 6,900 | 1,000 | Materials, Shaders                          |
| World Builder         | 7,900 | 1,150 | Scenes, Unity Data                          |
| Mystery Box           | 9,050 |   900 | Other                                       |
| Collection & Workshop | 9,950 | 1,600 | Existing `/assets` and `/workshop` routes   |

`ExhibitionEnvironment` owns wall, floor, camera, progress and the shared catalog
queries. `ExhibitionZone` gives each area its spatial coordinates. `WallObject`
positions art using local logical coordinates; it keeps arrival wrappers distinct
from camera movement. `category-exhibits.ts` maps each existing backend slug to
one area, artwork type and placement. Its exhaustive TypeScript mapping must
continue to cover every existing backend slug once. These exhibit names are
visual groupings; they do not create database categories.

## Real categories and navigation

The existing `useCategories` hook supplies the actual category IDs, names and
slugs. One cached `useAssetFacets({ facet_limit: 100 })` request supplies counts.
Counts, including zero, come from that response; pending and unavailable counts
are labeled rather than guessed. If the API category is missing or unavailable,
its illustration is visibly disabled and is not presented as a link.

Every object links to the existing Full Collection route using both returned
`category_id` and `category_slug` values. The URL parser and asset search service
apply those filters. Browser back/forward uses normal React Router history. The
fixed exhibition guide includes a compact directory of all categories and their
live counts, so visitors can open any category without traversing the wall.
Entrance, exhibitions and Collection/Workshop remain the three camera jump
points; the full category list lives in its own expandable directory.

## Art and interactions

The Bookshelf has spined books at varied heights on a painted shelf. Record
Corner layers sleeves, a speaker, cassette and turntable deck; the vinyl rotates
about the platter normal on hover and coasts to rest. Collectibles separates an
original robot model from a distinct prefab building on exhibition pedestals.
Motion Studio uses a three-frame character flipbook. World Builder pairs a
terrain, houses, water, trees and sun diorama with an independent Unity-data
manifest. Mystery Box has shipping marks, stickers, tape and an opening lid.
The Art Wall and Material Lab keep their print compositions and add shaded,
physical-looking material samples.

Selected entrance objects are actions: the arcade opens Game Vault, the two
books open their Scripts and Documentation filters, and the record opens Audio.
These destinations use existing routes and current API category IDs/slugs.
Second Life artwork and the pixel flower remain decorative. Patch is an original
button that opens a short dismissible guide; Escape closes it and returns focus.
Hover and keyboard focus labels describe each action.

## Selective 3D and performance

The robot, prefab building, material and shader spheres, diorama and mystery box
are procedural Three.js models. A single React Three Fiber canvas is loaded only
for desktop fine-pointer users with motion enabled. It is shared through Drei
Views, uses demand rendering and a capped device-pixel ratio, and renders only
viewports near the screen. The static SVG/CSS models remain available until the
renderer initializes, and stay visible on touch, reduced-motion, or WebGL failure.
The 3D overlay has no pointer events; the original category links remain the
keyboard and touch targets. There are no external model downloads or per-object
WebGL contexts.

## Camera and lifecycle

On fine-pointer screens at least 1024px wide and 600px tall, when reduced motion
is off, the existing `useHorizontalJourney` attaches one GSAP ScrollTrigger to the
world. It pins the scene below the sticky header and maps measured horizontal
overflow to native vertical document scroll. Scrolling upward reverses that same
mapping. Resize, orientation, header dimensions and font readiness refresh the
travel. The progress indicator remains compact with three useful jump points.

The category directory is not in the camera transform, so it remains usable while
the scene is pinned. The app header and global-search dialog are also outside the
camera. On route changes, responsive-mode changes and unmount, the existing
camera cleanup reverts transforms, pins, resize observers and listeners. Returning
to Explore through browser history restores that entry's scroll/camera position.
The bottom meter is clipped within its rounded frame, uses Lime Pop `#C4F04D`,
and reads the actual ScrollTrigger progress in both directions.

Touch and mobile use a linear layout; reduced motion also uses that static,
keyboard-readable presentation. Leaving Explore unmounts the shared renderer,
unobserves viewports, and restores document scroll behavior. Lost WebGL contexts
reveal the CSS/SVG fallbacks.

Procedural models are illustrative exhibit props, not previews of imported Unity
assets. The renderer is a presentation layer; wall layout, accessible links,
scrolling, category counts and navigation remain DOM/API owned.

No backend, database, migration, imported asset file or dependency changed for
this task. Existing Full Collection, Vault, Workshop and Studio Studies routes
remain the working entry points for library functions.
