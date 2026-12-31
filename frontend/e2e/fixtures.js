import { test as base, expect } from '@playwright/test';
import { feed, fixedNow, incident, officerToken, receipt, scanResult } from './synthetic.js';

// A per-test route table, registered BEFORE any page navigation. Unknown
// requests are blocked and fail the test, even if the app has an offline fallback.
export const test = base.extend({
  mockApi: [async ({ context, page, baseURL }, use, testInfo) => {
    const handlers = new Map([
      ['GET /api/advisory/active-banner', () => ({ json: { banner: null } })],
      ['GET /', () => ({ json: { status: 'ok' } })],
      ['POST /api/citizen/tracked-reports', () => ({ json: receipt })],
      ['GET /api/citizen/tracked-reports/receipt', () => ({ json: receipt })],
      ['POST /api/currency/scan', () => ({ json: scanResult })],
      ['GET /api/incidents', () => ({ json: feed })],
      [`GET /api/incidents/${incident.id}/activity`, () => ({ json: [] })],
      ['GET /api/security-events/campaigns', () => ({ json: { campaigns: [] } })],
      ['GET /api/security-events/audit', () => ({ json: { history: [] } })],
      ['GET /api/v1/1930/queue', () => ({ json: [] })],
      ['GET /api/cfcfrms/outbox', () => ({ json: [] })],
    ]);
    const requests = [];
    const unexpected = [];
    const pageErrors = [];
    const origin = new URL(baseURL).origin;

    page.on('pageerror', (error) => pageErrors.push(error.message));
    await page.clock.setFixedTime(fixedNow);
    await context.route('**/*', async (route) => {
      const request = route.request();
      // WebSockets are governed by routeWebSocket below, not HTTP routing.
      if (request.resourceType() === 'websocket') return;
      const url = new URL(request.url());
      const method = request.method();
      const key = `${method} ${url.pathname}`;
      const isFetch = ['xhr', 'fetch'].includes(request.resourceType());
      if (url.origin === origin && (isFetch || url.pathname.startsWith('/api/'))) {
        const handler = handlers.get(key);
        requests.push({ key, body: request.postData(), headers: await request.allHeaders() });
        if (handler) {
          await route.fulfill(await handler(request));
          return;
        }
      } else if (url.origin === origin && method === 'GET') {
        await route.continue();
        return;
      } else if (url.origin === 'https://fonts.googleapis.com' && method === 'GET' &&
                 request.resourceType() === 'stylesheet') {
        // Use local fallback fonts instead of depending on Google Fonts.
        await route.fulfill({ contentType: 'text/css', body: '' });
        return;
      } else if (['data:', 'blob:'].includes(url.protocol)) {
        await route.continue();
        return;
      }

      unexpected.push(`${method} ${url.origin}${url.pathname}`);
      await route.abort('blockedbyclient');
    });
    await context.routeWebSocket('**/*', (socket) => {
      const socketUrl = new URL(socket.url());
      if (socketUrl.host === new URL(origin).host && socketUrl.pathname === '/api/ws/officer-feed') {
        // Keep the officer-feed realtime connection inside the synthetic test boundary.
        socket.close();
        return;
      }
      unexpected.push('WebSocket ' + socket.url());
      socket.close();
    });

    await use({
      set: (key, handler) => handlers.set(key, handler),
      calls: (key) => requests.filter((request) => request.key === key),
      async signInOfficer() {
        await context.addInitScript(({ origin, token }) => {
          if (location.origin === origin) {
            sessionStorage.setItem('kshemos.officer-api-token', token);
          }
        }, { origin, token: officerToken });
      },
    });

    if (unexpected.length || pageErrors.length) {
      await testInfo.attach('network-and-page-errors', {
        body: JSON.stringify({ unexpected, pageErrors }, null, 2),
        contentType: 'application/json',
      });
    }
    expect(unexpected, 'All requests must stay inside the synthetic fixture boundary').toEqual([]);
    expect(pageErrors, 'Uncaught frontend errors').toEqual([]);
  }, { auto: true }],
});

export { expect };

export async function openCitizen(page) {
  await page.goto('/');
  await page.getByRole('navigation', { name: 'Main navigation' })
    .getByRole('button', { name: 'Verify', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Verify before you trust it.' })).toBeVisible();
}

export async function openOfficer(page, mockApi) {
  await mockApi.signInOfficer();
  await page.goto('/');
  await page.getByRole('navigation', { name: 'Main navigation' })
    .getByRole('button', { name: 'Officer', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'One console, every signal.' })).toBeVisible();
}
