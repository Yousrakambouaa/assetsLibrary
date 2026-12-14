# Day 2 responsive and performance verification

## Responsive result

Chrome exercised seven major page paths at 1440, 1280, 768 and 390 CSS pixels. The sweep covered Library Wall, Full Collection, search/filter results, Inspection Room, Game Vault and package detail, and Workshop. It recorded zero document-level horizontal overflow across all 28 post-change visits. The 390 px logical Inspection Room previously overflowed by 309 px because its detail preview's intrinsic aspect width exceeded the parent. The detail preview now respects the container width. Asset card and Library Wall styling were preserved.

[Mobile Inspection Room before](before-inspection-390.png) · [Mobile Inspection Room after](after-inspection-390.png) · [Mobile Full Collection](after-collection-390.png) · [Mobile Workshop](after-workshop-390.png) · [Mobile search overlay](global-search-mobile.png) · [Mobile selection](selection-mobile.png)

## Browser timings and request counts

The sample uses the local Vite development server and real TopDownEngine catalog. Browser readiness is the first relevant route heading or result card, not full page completion. API counts use the same 450 ms observation window after readiness. The same browser process was reused. In-flight preview requests and development reloads can vary across runs. The comparison is directional evidence, not a production speed guarantee.

| Route | Median readiness before | After | API responses across four widths, before → after |
| --- | ---: | ---: | ---: |
| Library Wall | 1.73 s | 2.58 s | 5 → 4 |
| Full Collection | 2.00 s | 2.65 s | 23 → 21 |
| Filtered VFX search | 2.00 s | 1.67 s | 18 → 14 |
| Inspection Room | 0.92 s | 1.09 s | 20 → 18 |
| Game Vault | 0.92 s | 1.16 s | 12 → 13 |
| Workshop | 0.91 s | 1.54 s | 20 → 20 |

Filtered VFX search stopped requesting unused category records (4 → 0). Workshop stopped requesting the inactive Projects history (4 → 0). Other calls during the Workshop observation window meant the total did not improve in this sample. Logical inspection only fetches the physical entry when its preview is used or the source disclosure is opened. Existing pagination, lazy thumbnails, visibility-based preview loading and query cache policies remain in place.

[Per-width browser comparison](browser-comparison.csv) · [Baseline browser trace](before.json) · [After browser trace](after.json)

## Backend audit

Python probes using localhost incurred an approximately two-second connection penalty in this environment. Explicit IPv4 removes it. Under the initial three-client sample, endpoint medians were 130 ms for the first logical page, 306 ms for a deep offset, 135 ms for VFX search, 130 ms for sprite filtering, 70 ms for facets and 67 ms for package files. Under later concurrent frontend and test activity, the same endpoints were slower, including 564 ms for the first page and 1.38 s at the deep offset. No backend code changed between those runs.

In-process SQL profiling showed three statements per logical listing, one count, one ordered page, and one batched dependency count. There was no N+1 in this path. The deep-page SQL read was about 65 ms in the inspected sample. Sorting and exact counts remain potential scaling limits, but the timing spread did not justify a database change in this task.

A disposable one-file import returned HTTP 201 in 928 ms while simultaneous TopDownEngine API probes returned HTTP 200. With disposable preview preparation in progress, TopDownEngine listing and package-file queries returned HTTP 200 in 244 ms and 86 ms. The small fixture tests availability under concurrent work. They do not establish large-import throughput or render capacity.

[Backend IPv4 baseline](backend-before-ipv4.json) · [Later load sample](backend-after-ipv4.json) · [Import and preparation sample](concurrent-import.json)

No preview rendering, database schema, saved assets, or Day 3 functionality was changed.
