# Frontend route performance budgets

The shell and home page remain eager; non-home views are loaded through React
`lazy` and a route-scoped Suspense/error boundary. Existing view identifiers,
portal selection, token links and navigation props are retained. The shell stays
available during a route load or error. A rejected lazy import may be cached by
React: navigate home or reload the application rather than pretending that simply
re-rendering retries a failed module download.

## Reproducing the measurements

From the repository root, with Node 22 (the CI runtime) or a supported newer
version, and the checked-in npm lockfile:

```sh
npm ci
npm run build
npm --workspace=frontend run perf:budget
npm --workspace=frontend test
```

The budget check reads Vite's production `frontend/dist/.vite/manifest.json`.
For each configured route it walks the entry and the route's dynamic entry,
recursively following **static** imports and including their emitted CSS.
Files shared by several chunks count only once per route. It sums individual
minified asset sizes and independently gzips each asset with zlib level 9.
The limit applies to total compressed JS + CSS bytes for a cold route. All
numbers are bytes, not estimated timings. A missing manifest, missing route/asset,
or an eager regression of a selected dynamic entry also fails the check.
The CI job uploads `route-budgets.json` with measured totals and asset filenames,
including when a numeric threshold fails.

### Baseline versus split build

Baseline: commit `43fe3b313567387a6ba5755a919fc7c940170760`, production build
with only Vite manifest generation enabled for the baseline measurement.
Both builds used the same locked dependencies and Node 24.24.0 / npm 11.21.3
locally. Before splitting, every route used the single eager entry closure:
2,845,276 raw JS bytes, 660,664 gzip JS bytes and 29,560 gzip CSS bytes.

| Cold route | Before (gzip JS+CSS) | After (gzip JS+CSS) | Limit |
| --- | ---: | ---: | ---: |
| Home | 690224 | 243860 | 275000 |
| Citizen portal | 690224 | 253169 | 290000 |
| Officer portal | 690224 | 453541 | 510000 |
| Toolbox | 690224 | 249723 | 285000 |
| Evidence vault | 690224 | 293876 | 335000 |
| Money trail | 690224 | 262411 | 300000 |

The home closure drops by approximately 64.7% in this build. Thresholds leave
roughly 12–15% headroom above the measured split build; keep them explicit in
`frontend/performance-budgets.json`. A change to a threshold should be reviewed
alongside the report, explaining which dependency or route changed and why.
These are bounded representative route budgets, not an exhaustive audit of
every tool. Vite's own displayed gzip values may differ because its compression
settings differ. The shared bundle still warrants future optimization.

To reproduce the before measurement on a clean baseline checkout, enable
`build: { manifest: true }` in its Vite config, install the locked dependencies,
build it, and run the new script against the baseline dist with a config containing
only the `index.html` entry and a single home route (with a generous limit).
The eager closure applies to all baseline routes.

## Route loading checks and browser profiling

Unit tests verify the fallback status, recovery actions, route wiring,
deduplication/static cycles, missing assets/routes, and a deliberate regression
that exits nonzero. For repeatable manual navigation profiling:

1. Build and launch `npm --workspace=frontend run preview -- --host 127.0.0.1`.
2. Use a fresh browser context, open DevTools Network, disable cache and choose
   a documented throttling preset (e.g. Slow 4G); filter JS and CSS.
3. Load home, then use the shell to open the toolbox, citizen and officer
   portals and evidence vault. Repeat with a fresh context for each cold route.
   Direct links such as `?view=toolbox` and `?view=money-trail` also work;
   officer can be reached through `?view=officer`.
4. Confirm the loading status appears for delayed chunks, the shell remains
   usable, and the selected view renders. Block a selected lazy JS asset in
   DevTools, then navigate to it in a fresh context: the error panel should
   offer home and reload. Unblock the asset before reloading.
5. Record browser version, throttle setting and cold/warm conditions. Repeat
   each scenario three times if collecting timing data and report the median.

No live API credentials or backend service are required to measure build
assets. The measurement excludes images/fonts, HTML, API responses, subsequent
in-view dynamic imports, request headers, caching effects, parsing/rendering
time and runtime network behavior. It is not a real-user performance or
low-end-device latency claim. The browser checklist is a manual procedure,
not an automated browser timing assertion.
