import { test, expect, openOfficer } from './fixtures.js';
import { feed, incident, officerToken } from './synthetic.js';

const endpoint = 'GET /api/incidents';

test('opens the officer incident feed, filters and drills into a synthetic case', async ({ page, mockApi }) => {
  await openOfficer(page, mockApi);
  await expect(page.getByText('HQ Synced Feed', { exact: true })).toBeVisible();
  const list = page.getByRole('list', { name: 'Incident cases list' });
  const row = list.getByRole('button', { name: new RegExp(incident.id) });
  await expect(row).toBeVisible();
  const filter = page.getByRole('textbox', { name: 'Filter incidents by keyword or ID' });
  await filter.fill('NO-SUCH-E2E-CASE');
  await expect(page.getByRole('region', { name: 'No matching incidents feedback' })).toBeVisible();
  await filter.fill(incident.id);
  await row.click();
  await expect(page.getByRole('heading', { name: incident.title })).toBeVisible();
  await page.getByRole('button', { name: 'Close case detail and return to the list' }).click();
  await expect(page.getByRole('heading', { name: incident.title })).toHaveCount(0);
  expect(mockApi.calls(endpoint).length).toBeGreaterThan(0);
  expect(mockApi.calls(endpoint)[0].headers.authorization).toBe(`Bearer ${officerToken}`);
});

test('recovers from an officer feed error on the next scheduled refresh', async ({ page, mockApi }) => {
  mockApi.set(endpoint, () => ({ status: 500, json: { detail: 'Synthetic incident feed error' } }));
  await openOfficer(page, mockApi);
  await expect(page.getByText('Could not load incidents: Synthetic incident feed error')).toBeVisible();
  mockApi.set(endpoint, () => ({ json: feed }));
  // useIncidentFeed refreshes every five seconds; wait for the UI rather than sleeping.
  await expect(page.getByText('HQ Synced Feed', { exact: true })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole('list', { name: 'Incident cases list' })).toContainText(incident.id);
  await expect(page.getByText('Could not load incidents: Synthetic incident feed error')).toHaveCount(0);
  expect(mockApi.calls(endpoint).length).toBeGreaterThanOrEqual(2);
});
