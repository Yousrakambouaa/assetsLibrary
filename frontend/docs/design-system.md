# ARCA! — Studio studies

ARCA is a curious creative library: expressive headlines, printed paper, saturated
color, handmade notes and objects that suggest a second life for an old idea.
The voice is playful, useful and encouraging. Keep labels clear and use short,
concrete language. The identity is **ARCA!**; the tagline is **Old assets. New
stories.** The tilted turquoise exclamation mark is a typographic signature, not a
copied logo or a proprietary illustration.

The internal showcase lives at **http://localhost:5173/studio-studies** inside
the shared application layout. Explore at `/` is the original creative entrance
described in [entrance.md](entrance.md). The showcase's sample search only echoes local input. Save, retry, empty-state,
modal and drawer controls demonstrate local state; they never call the backend.

## Preview and interaction checks

From the repository root:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173/studio-studies. If Vite is already running, use that server instead
of starting a second process. Scroll through palette, type, controls, categories,
objects and feedback studies. Try these checks:

1. Press Tab to expose the skip link and follow it to the main content.
2. Type in the search study; clear with its named icon button or Escape.
3. Tab to Save; the tooltip describes the action. Escape dismisses the tooltip.
4. Open a modal or drawer. Focus starts on its title; Tab/Shift+Tab remain inside.
   Close with Escape or its close control; focus returns to the opener.
5. Confirm disabled/busy buttons do not activate. Retry/empty-state demo actions
   update the local polite status message near the control study.
6. Resize to 320, 390, 768 and 1440 CSS pixels. Content should reflow without
   horizontal page scrolling. Check at 200% browser zoom as well.
7. Enable the operating system's reduced-motion setting. Loading retains a text
   label, and animated rotation/entry/hover movement is suppressed.

For production verification, run `npm run build`, stop the dev server, then run
`npm run preview` on the same port. Backend/database services are unnecessary.

## Token layers and Tailwind

The source of truth is `src/styles/tokens.css`:

- **Primitives** in `@theme static`: exact palette values, six font stacks,
  typography scale, spacing unit, responsive breakpoints, radii and ink shadows.
- **Semantic aliases** in `:root`: Studio Mist surface, ink, muted ink, accent, readable
  accent ink, rules, line heights, focus rings and motion timings.
- **Component tokens**: control height, button foreground/background/radius,
  input/background, overlay backdrop and frame width.

Tailwind 4 creates utilities such as `bg-bubblegum`, `text-soft-black`,
`font-display`, `font-interface`, `font-handwritten`, `font-mono`, `text-heading`,
`rounded-stamp` and `shadow-ink`. CSS components reference the same variables.
Use semantic aliases for functional controls; avoid raw brand values outside
the token source. Decorative object geometry can have its own dimensions without
creating one-off palette values.

| Color         | Token suffix    | Exact value | Normal-size foreground |
| ------------- | --------------- | ----------- | ---------------------- |
| Gallery White | `gallery-white` | `#F2F0E9`   | Soft Black             |
| Soft Black    | `soft-black`    | `#202020`   | Gallery White          |
| Bubblegum     | `bubblegum`     | `#FF70A6`   | Soft Black             |
| Hot Pink      | `hot-pink`      | `#E52B91`   | Deep Black `#000000`   |
| Sunshine      | `sunshine`      | `#FFD23F`   | Soft Black             |
| Turquoise     | `turquoise`     | `#13C4CF`   | Soft Black             |
| Lime Pop      | `lime-pop`      | `#C4F04D`   | Soft Black             |
| Tangerine     | `tangerine`     | `#FF633C`   | Soft Black             |
| Lavender      | `lavender`      | `#B69CFF`   | Soft Black             |
| Arcade Blue   | `arcade-blue`   | `#008DC4`   | Deep Black `#000000`   |
| Comic Green   | `comic-green`   | `#42AD53`   | Soft Black             |
| Cherry Red    | `cherry-red`    | `#EF4050`   | Deep Black `#000000`   |

Every `[data-tone]` establishes `--tone` and `--on-tone`. Use both together.
Turquoise replaces the former blue accent throughout components, category tones,
posters and the original sculpture. Every other brand color is unchanged.
Soft Black on Turquoise is approximately **7.62:1**; white on Turquoise is only
2.14:1, so `--on-accent` now uses Soft Black. `--ink-accent` mixes 30% Turquoise
with 70% Soft Black for readable annotations and large text alike (about 7.25:1
on the new background). Poster lettering also uses dark ink rather than a
low-contrast lime/turquoise pairing. Focus outlines remain dark and offset;
hover surfaces retain dark foregrounds. Color never replaces a name or status.

The application background is **Studio Mist (`#EAE6F2`)**, a soft lilac neutral
exposed as `--color-studio-mist` and selected by `--surface`. It restores the earlier
Studio Mist surface without changing the Gallery White brand swatch (`#F2F0E9`), which
remains available for labels, artwork and contrasting ink on black. Dark ink on
Studio Mist measures approximately 13.27:1. The twelve-color swatch strip remains
the brand palette; Studio Mist is the application surface alongside it.

### Typography and fonts

| Role                             | Family              | Hosted weights   | Fallback                |
| -------------------------------- | ------------------- | ---------------- | ----------------------- |
| Artistic headlines and posters   | Bowlby One SC       | 400              | Arial Black, sans-serif |
| Secondary headings/wordmark      | Bricolage Grotesque | 200–800 variable | Arial Black, sans-serif |
| Interface and body               | Space Grotesk       | 300–700 variable | Segoe UI, sans-serif    |
| Handwritten annotation           | Permanent Marker    | 400              | Comic Sans MS, cursive  |
| Technical facts/specimen labels  | JetBrains Mono      | 100–800 variable | Consolas, monospace     |
| Selective arcade/edition details | Pixelify Sans       | 400–700 variable | Courier New, monospace  |

Fonts are self-hosted WOFF2 in `src/assets/fonts/`. `fonts.css` uses `font-display:
swap` and explicit Latin/Latin-ext unicode ranges so only needed subsets load.
Permanent Marker includes Latin only; unsupported glyphs use the fallback stack.
Variable fonts are normal style only; no separate italic files were added.
No Google Fonts/CDN browser request is necessary. Source URLs and byte sizes
are retained in `src/assets/fonts/sources.json`.

Bowlby One SC, Pixelify Sans, Bricolage Grotesque, Space Grotesk and JetBrains Mono use SIL OFL 1.1. Permanent
Marker uses Apache 2.0. Original license text is bundled in
`public/font-licenses/` and copied into production output. Fonts are unmodified
upstream webfont files. Sources:

- [Bricolage license](https://raw.githubusercontent.com/google/fonts/main/ofl/bricolagegrotesque/OFL.txt)
- [Bowlby One SC license](https://raw.githubusercontent.com/google/fonts/main/ofl/bowlbyonesc/OFL.txt)
- [Pixelify Sans license](https://raw.githubusercontent.com/google/fonts/main/ofl/pixelifysans/OFL.txt)
- [Space Grotesk license](https://raw.githubusercontent.com/google/fonts/main/ofl/spacegrotesk/OFL.txt)
- [Permanent Marker license](https://raw.githubusercontent.com/google/fonts/main/apache/permanentmarker/LICENSE.txt)
- [JetBrains Mono license](https://raw.githubusercontent.com/google/fonts/main/ofl/jetbrainsmono/OFL.txt)

The type scale uses 12px captions, 14px labels, 16px body, fluid 18–22px lead,
32–72px secondary section headings, 36–88px artistic hero display (34px at narrow mobile widths),
and 18–26px annotations. Body line-height is 1.6; display is 0.93 and headings
1.04. Tight headline tracking is deliberate; technical information remains
monospaced and comfortably spaced. Very small edition lettering on decorative
objects is artwork; each meaningful object also has a caption or accessible name.

Task 04 preserves the existing layout and artwork while adding Hot Pink to the
palette, round sticker and decorative spark. Sunshine, Turquoise, Lavender and
Lime Pop remain expressive object colors; Bubblegum is still available unchanged.
Hot Pink is not readable normal-size text against either Soft Black or white,
so its solid tone uses a deeper black foreground (about 5.09:1). Use that tone
pair for small lettering; reserve raw pink for decoration, not body copy.

`--font-artistic` selects self-hosted Bowlby One SC for major route/exhibition
titles and poster statements. `--font-display` retains Bricolage Grotesque for
secondary headings and the existing wordmark. Permanent Marker, Space Grotesk
and JetBrains Mono retain their existing roles and files. Bowlby is normal 400
only; do not synthesize heavier weights. Its Latin and Latin-ext WOFF2 subsets,
source URLs/byte sizes and OFL license are bundled locally. The wider small-cap
letterforms use smaller responsive sizes and deliberate wrapping; the twelve
palette swatches use six columns on desktop and three at narrower widths.

The additional Retro Arcade Pop refinement is isolated in `styles/retro-pop.css`
and the central tokens. Existing composition, controls, artwork geometry,
routes and API functionality stay intact. Turquoise/Hot Pink exhibition lettering
has a dark outline and Sunshine offset shadow. Browsers without text-stroke
retain dark ink, and forced-color/print modes remove the treatment. Functional UI
continues to use Space Grotesk; technical values remain in JetBrains Mono.

Pixelify Sans is self-hosted with Latin/Latin-ext subsets, a source manifest and
its complete OFL license. Use `--font-pixel` only for edition stamps, decorative
record labels, the temporary-foundation stamp and the typography study. It does
not replace Permanent Marker handwriting, navigation or technical metadata.

Arcade Blue and Cherry Red need Deep Black for normal text (approximately 5.61:1
and 5.52:1); Comic Green with Soft Black is approximately 5.69:1. These supporting
colors appear in the palette, book/record studies and doodles. Existing fifteen
category mappings are unchanged. Static CSS microdots suggest printed paper and
poster halftones without images, animation or page overlays. Forced-color and
print modes remove texture. Borders and offset shadows strengthen printed edges;
all text-bearing objects keep explicit contrasting foregrounds.

### Space, borders, depth and breakpoints

The spacing base is 4px. Named variables provide 4/8/12/16/24/32/48/64px steps.
Page gutters range from 20px to 80px; sections from 64px to 128px. The composition
caps at 1440px. Fine rules are 1px, bold control borders 2px. Rounded stamps use
4px, soft overlays 12px, pill controls a full radius. Hard offset shadows suggest
printed cutouts rather than glowing floating panels.

Tailwind breakpoints are `xs=368`, `sm=640`, `md=768`, `lg=1024`, `xl=1280`, `2xl=1536`
CSS pixels. The specimen layout uses Tailwind's `@variant max-xs/max-sm/max-md/max-lg`
rules so responsive thresholds come from these centralized tokens. The moodboard progressively stacks
at small widths. Its swatch strip is a token comparison, and its object studies
are staggered editorial compositions, not a proposed card grid for the Library Wall.

### Motion and accessibility

Durations: instant 100ms, fast 160ms, normal 240ms, slow 420ms, loading 1200ms.
The reusable curves are `--ease-playful` (`0.2, 0.8, 0.2, 1`) and `--ease-settle`
(`0.16, 1, 0.3, 1`). Hover lift is 3px; press feedback moves 2px. Decorative
tilts are static, modest and do not drive reading order. Hover-only movement is
restricted to devices that support hover. Focus has its own visible state.

`prefers-reduced-motion: reduce` shortens transitions/entry animations, stops
repeating animation after one near-instant iteration, and suppresses animated
press/focus/hover transforms. Static object tilts remain. Essential actions never
require motion, hover or timed reactions. Existing GSAP/Framer/Three dependencies
are not needed by these primitives; no new dependency was installed.

Controls use native buttons/inputs, explicit accessible names, minimum 44px
interactive targets (most controls are 48px), a 3px focus outline with 4px offset,
and a surface-colored separation ring. Native disabled semantics prevent activation.
Busy actions keep visible text and `aria-busy`. Search errors have linked text and
`aria-invalid`. Loading/error states use status/alert semantics. Decorative doodles
are hidden from assistive technology. Forced-color modes retain control borders
and visible focus. Contrast tests check each supported solid tone/foreground pair.

Native `<dialog>.showModal()` gives modal top-layer behavior and inert background.
Both modal and drawer associate titles/descriptions, focus their title initially
(or an explicitly supplied `initialFocusRef`, as in global search),
support Escape/cancel/close controls, wrap Tab at boundaries, lock body scrolling,
and restore opener focus. The page stays scrollable inside a long dialog. The
native `open` attribute is intentionally managed by the browser API rather than
React's nonmodal `open` property. These foundations target current browsers with
native dialog support; no legacy browser polyfill was added.

Tooltip controls retain their own accessible names. Extra noninteractive text is
described on hover/focus, is pointer-reachable, and dismisses with Escape. Never
put essential instructions only in a tooltip. The shared application's skip link
goes to its single main landmark, including on the showcase route.

## Components and artistic primitives

| Component                    | Module                               | Contract                                                                    |
| ---------------------------- | ------------------------------------ | --------------------------------------------------------------------------- |
| `Wordmark`                   | `components/brand/Wordmark.tsx`      | Named ARCA! mark, small/large variants; no link behavior                    |
| `CategoryLabel`              | `components/brand/CategoryLabel.tsx` | Text plus mapped tone, safe Other fallback                                  |
| `Button`                     | `components/ui/Button.tsx`           | Primary/secondary, native props, disabled/busy; defaults to `type=button`   |
| `IconButton`                 | same                                 | Required `label`, native pressed/disabled props                             |
| `SearchInput`                | `components/ui/SearchInput.tsx`      | Controlled `value`/`onValueChange`, visible label, hint/error, clear/Escape |
| `Tooltip`                    | `components/ui/Tooltip.tsx`          | One focusable trigger; noninteractive descriptive content                   |
| `LoadingIndicator`           | `components/ui/Feedback.tsx`         | Persistent text status and decorative spinner                               |
| `EmptyState` / `ErrorState`  | same                                 | Text explanation plus optional action/retry callback                        |
| `Modal` / `Drawer`           | `components/ui/Overlay.tsx`          | Controlled `open`, `onClose`, `title`, optional description and content     |
| `Sticker`                    | `components/art/Marks.tsx`           | burst/round/tape shapes, readable tone pairing; noninteractive              |
| `Annotation` / `Doodle`      | same                                 | Handwritten text; original spark/arrow/loop/flower SVG                      |
| `FramedPoster`               | `components/art/Objects.tsx`         | Composable print content, tone and figure caption                           |
| `Book` / `Bookshelf`         | same                                 | CSS spine/pages/cover, readable object name and shelf caption               |
| `VinylRecord`                | same                                 | CSS grooves/label and accessible figure description                         |
| `Pedestal` / `LoopSculpture` | same                                 | CSS plinth and original SVG sculpture; no 3D renderer                       |
| `MaterialSample`             | same                                 | Grid/dot/stripe textures, tone and caption                                  |

Example composition:

```tsx
import { Button, Modal } from '@/components/ui';
import { FramedPoster, Sticker } from '@/components/art';
import { CategoryLabel } from '@/components/brand/CategoryLabel';

<FramedPoster title="An original print" tone="turquoise">
  <Sticker tone="sunshine">A good idea.</Sticker>
</FramedPoster>;

<CategoryLabel slug="scripts" />;
<Button variant="secondary" onClick={openStudy}>
  Take a closer look
</Button>;
<Modal open={open} onClose={closeStudy} title="A closer look">
  Study content
</Modal>;
```

Keep future feature workflows outside shared primitives. State changes belong to
consumers. The showcase provides only local demos, not a fake save API, real
collection management or a search integration.

## Category color mapping

`src/features/asset-library/category-visuals.ts` mirrors the backend's 15 existing
slugs. It is display configuration, not a database seed or a new taxonomy.

| Slug              | Tone          |
| ----------------- | ------------- |
| `scripts`         | Turquoise     |
| `3d-models`       | Tangerine     |
| `textures-images` | Bubblegum     |
| `audio`           | Lavender      |
| `animations`      | Sunshine      |
| `materials`       | Lime Pop      |
| `prefabs`         | Turquoise     |
| `scenes`          | Lavender      |
| `shaders`         | Tangerine     |
| `fonts`           | Bubblegum     |
| `unity-data`      | Lime Pop      |
| `ui`              | Sunshine      |
| `documentation`   | Gallery White |
| `configuration`   | Turquoise     |
| `other`           | Gallery White |

The category mapping reuses its established tones across 15 categories; Hot Pink
is an additional artistic accent without changing those mappings. Always
show category names. Unknown keys, including inherited object property names,
fall back to Other safely. No backend categories, models or files were modified.

## Verification and limitations

```powershell
npm run build
npm run lint
npm run type-check
npm run format:check
npm test
```

The component suite includes button semantics, search value/clear/error behavior,
tooltip focus/Escape, both overlay variants, focus restoration/wrapping, shared
scroll lock, category names and exact slugs, accessible object names, original
doodle semantics, exact palette, contrast, motion policies and local font rules.
jsdom simulates the native dialog open flag; it does not implement browser top
layer/inert behavior or prove visual accessibility. Real Chromium checks also
verify responsive overflow, local font loading, native modal focus/Escape and
reduced motion. Manual screen-reader, forced-color and cross-browser review
remain useful before these primitives enter production workflows.

The reference website was inaccessible through the browsing tool. The implementation
uses the user's exhibition direction and original SVG/CSS artwork; no proprietary
artwork or source was copied. Application routing and navigation are now in place.
The full Library Wall, API integration,
asset previews, live 3D, final exhibition composition and dark theme are not part
of this task. The existing backend, database and imported asset storage are untouched.
