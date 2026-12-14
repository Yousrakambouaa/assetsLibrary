# Day 2 interface reliability

The shared query view distinguishes unavailable reads, missing items, offline pauses and timeouts. It offers safe read retries and retains the last loaded data on refresh errors. Empty search, collection and route states have usable navigation. If a page throws during render, the route boundary offers an in-app retry and links to working pages without reloading the tab.

The shared notice area announces selection changes, offline status and import outcomes that arrive while browsing elsewhere. Clearing a selection confirms through the existing accessible modal, with focus on Cancel and Escape support. Page and overlay entry fades and button transitions run only when reduced motion is off. Initial reads can show a lightweight skeleton.

Chrome verification exercised selection, cancel and confirm, a simulated HTTP 503 and successful retry to an empty search, a real missing asset, an invalid route, offline and reconnect events, and reduced motion. A real disposable ZIP import finished while the user was on Game Vault. Its notification returned to the preserved Workshop result. Request timeouts and network errors are covered by the API client tests. No request was intentionally left pending in Chrome to exercise a full production timeout.

- [Clear selection confirmation](clear-confirmation.png)
- [Library unavailable](service-unavailable.png)
- [Empty search after retry](empty-search-after-retry.png)
- [Missing asset](missing-asset.png)
- [Invalid route](invalid-route.png)
- [Offline notice](offline.png)
- [Import completes while browsing](import-completed-while-browsing.png)

Active import tracking is scoped to in-app navigation in the same open tab. Reloading or closing that tab can lose the client-side tracker, and Workshop history remains the source for reconciliation. Saved collection persistence remains future work. No preview, asset card, Library Wall, database or Day 3 changes were made.
