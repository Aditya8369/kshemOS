# Frontend browser compatibility

Issue #800 provides a deliberately small, deterministic end-to-end suite
against the built Vite application. It complements, not replaces, the existing
Node frontend unit tests and backend pytest suite.

## Run locally

Use Node 22 (22.12+ for Vite 8) and npm. From the repository root:

```sh
npm ci
cd frontend
npx --no-install playwright install --with-deps chromium firefox webkit
npm run test:e2e
```

Select one engine with `npm run test:e2e -- --project=firefox`, or select a
single scenario with `npm run test:e2e -- --project=webkit -g "uploads a synthetic image"`.
Playwright builds the application and serves it on loopback port 4173; stop
any existing server on that port. The existing `npm test` still runs Node tests;
the `*.pw.js` files have their own Playwright discovery pattern.

## Coverage and limitations

All seven scenarios run on all three desktop engines in separate CI jobs
(21 executions, two workers per job, no retries).

| Workflow | Assertions |
| --- | --- |
| Citizen navigation | Verify active navigation; enter emergency view and return |
| Scam checker and assistant | Empty input disables action; local analysis and advice render |
| Citizen report | Validation blocks requests; corrected fields submit; no email consent means no delivery |
| Report recovery | HTTP 422 shows error, preserves inputs, allows successful retry |
| Currency scan | Disabled without file; synthetic PNG preview, 503 error, successful retry |
| Officer operations | Mock-authenticated feed, filter, drill into and close an incident |
| Officer recovery | HTTP 500 displays warning; next real poll restores feed |

Chromium represents the Blink engine, Firefox the Gecko engine, and Playwright
WebKit the WebKit engine on Linux, **not** a shipping Safari release or physical
iOS/macOS device. The suite uses a common desktop viewport, en-IN locale,
Asia/Kolkata timezone, fixed wall-clock date, and reduced motion. It asserts
semantic UI outcomes, not pixel equivalence, exact browser-native error text,
clipboard permissions, camera/microphone hardware, or mobile gestures.
It does not test real authentication, external email, fraud model accuracy,
or backend integration. No engine-specific skips are currently configured.

## Fixtures and isolation

`frontend/e2e/fixtures.js` registers per-test network handlers before loading
the application. Only exact method/path combinations are mocked; all other
API, external HTTP and WebSocket requests are blocked and fail the test.
Google Fonts CSS is replaced with an empty local response for reproducibility.
Service workers are blocked so they cannot bypass routing. All browser
contexts start fresh. The officer fixture uses a fake session-storage token,
never a production credential. The report and image payloads are synthetic;
there is no backend, third-party delivery, or genuine currency image.

Use the per-test `mockApi.set` handler to simulate error/success states, and
`mockApi.calls` to assert requests. Use role/label locators and web-first
assertions rather than fixed sleeps; test recovery through actual UI behavior
and avoid retrying mutating requests automatically. Add exact endpoint mocks
for new workflows instead of globally returning success for unknown requests.

## CI and reproduction

The GitHub Actions workflow runs each engine independently on pull requests
and main pushes affecting the frontend or workspace dependency files; it can
also be started manually. It uses the committed lockfile and installs only
the selected engine. Fail-fast is disabled, so one engine cannot stop another.

Failed jobs upload `playwright-<engine>-<attempt>` for 14 days, containing
the HTML report, screenshots, trace ZIP and any attached network/page errors.
Download from the failed run's Artifacts section. From `frontend/`:

```sh
npm run test:e2e:report
npx --no-install playwright show-trace path/to/trace.zip
npm run test:e2e -- --project=webkit -g "recovers from an officer feed error"
```

Use the same commit and locked dependencies for reproduction. Unexpected
requests and uncaught page errors are attached to the report. Do not publish
artifacts from tests using real data; keep new fixtures synthetic.
