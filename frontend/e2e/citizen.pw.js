import { readFile } from 'node:fs/promises';
import { test, expect, openCitizen } from './fixtures.js';
import { report, receipt, incident, scanImage, scanResult } from './synthetic.js';

const reportEndpoint = 'POST /api/citizen/tracked-reports';
const scanEndpoint = 'POST /api/currency/scan';

async function fillReport(page) {
  await page.getByRole('textbox', { name: 'Your full name' }).fill(report.reporter_name);
  await page.getByRole('combobox', { name: 'Your region' }).selectOption(report.region);
  await page.getByRole('textbox', { name: 'Describe what happened' }).fill(report.description);
}

test.beforeEach(async ({ page }) => {
  await openCitizen(page);
});

test('navigates to the emergency view and back to citizen verification', async ({ page }) => {
  const verify = page.getByRole('navigation', { name: 'Main navigation' })
    .getByRole('button', { name: /^Verify/ });
  await expect(verify).toHaveAttribute('aria-current', 'page');
  await page.getByRole('button', { name: 'Open Emergency Kill-Switch' }).click();
  await expect(page.getByRole('heading', { name: /Immediate Bank & Aadhaar Kill-Switch/ })).toBeVisible();
  await verify.click();
  await expect(page.getByRole('heading', { name: 'File a report' })).toBeVisible();
});

test('validates and runs the local scam checker and assistant', async ({ page }) => {
  const transcript = page.getByRole('textbox', { name: 'Paste the suspicious call transcript' });
  const check = page.getByRole('button', { name: 'Check this call' });
  await transcript.fill('   ');
  await expect(check).toBeDisabled();
  await page.getByRole('button', { name: 'Digital arrest', exact: true }).click();
  await expect(check).toBeEnabled();
  await check.click();
  await expect(page.getByText(/(?:high|critical) risk assessment/i, { exact: true })).toBeVisible();
  await expect(page.getByText('Evidence summary', { exact: true })).toBeVisible();

  const question = page.getByRole('textbox', { name: 'Question for citizen assistant' });
  const ask = page.getByRole('button', { name: 'Ask citizen assistant' });
  await expect(ask).toBeDisabled();
  await question.fill('Is it safe to share a verification code with an unexpected caller?');
  await ask.click();
  await expect(page.getByText(/Never share a one-time password|Do not share OTPs/)).toBeVisible();
});

test('rejects invalid reports, then submits corrected data without email delivery', async ({ page, mockApi }) => {
  const submit = page.getByRole('button', { name: 'Submit citizen report' });
  await submit.click();
  await expect(page.getByText('Please correct the highlighted fields before submitting.')).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Your full name' })).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByRole('combobox', { name: 'Your region' })).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByRole('textbox', { name: 'Describe what happened' })).toHaveAttribute('aria-invalid', 'true');
  expect(mockApi.calls(reportEndpoint)).toHaveLength(0);
  await expect(page.getByRole('button', { name: 'Copy summary' })).toHaveCount(0);

  await fillReport(page);
  await page.getByRole('textbox', { name: 'Your email address for confirmation' }).fill('invalid-email');
  await submit.click();
  await expect(page.getByText('Please enter a valid email address.')).toBeVisible();
  expect(mockApi.calls(reportEndpoint)).toHaveLength(0);

  await page.getByRole('textbox', { name: 'Your email address for confirmation' }).fill('citizen@example.invalid');
  await submit.click();
  await expect(page.getByText('Report submitted successfully!')).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: 'Report submitted successfully!' }))
    .toContainText(receipt.report_id);
  await expect(page.getByText('Confirmation email not sent because consent was not provided.')).toBeVisible();
  const calls = mockApi.calls(reportEndpoint);
  expect(calls).toHaveLength(1);
  expect(JSON.parse(calls[0].body)).toEqual(report);
  expect(calls[0].headers['tracking-token']).toMatch(/^[\da-f-]{36}$/i);
  await expect(page.getByText('Open receipt', { exact: true })).toBeVisible();
});

test('keeps the submitted receipt and confirmation stable after edits', async ({ page, mockApi }) => {
  const first = { ...receipt, incident_id: incident.id };
  const nextReport = { ...report, region: 'South Zone', category: 'fraud_tx' };
  mockApi.set(reportEndpoint, () => ({ json: first }));
  // Capture writes without requesting OS clipboard permissions in any browser.
  await page.evaluate(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: async (text) => { window.copiedSummary = text; } },
    });
  });

  const submit = page.getByRole('button', { name: 'Submit citizen report' });
  const confirmation = page.getByRole('status').filter({ hasText: 'Report submitted successfully!' });
  const region = page.getByRole('combobox', { name: 'Your region' });
  const category = page.getByRole('combobox', { name: 'Incident category' });
  await fillReport(page);
  await submit.click();
  await expect(confirmation).toContainText(first.report_id);
  await region.selectOption(nextReport.region);
  await category.selectOption(nextReport.category);
  const calls = mockApi.calls(reportEndpoint);
  expect(calls).toHaveLength(1);
  expect(JSON.parse(calls[0].body)).toEqual(report);

  async function checkReceipt(expected, submitted) {
    await confirmation.getByRole('button', { name: 'Copy summary' }).click();
    await expect(confirmation).toContainText('Copied!');
    const copied = await page.evaluate(() => window.copiedSummary);
    const downloadPromise = page.waitForEvent('download');
    await confirmation.getByRole('button', { name: 'Download .txt' }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toBe(`kshemos-report-${expected.report_id}.txt`);
    expect(await readFile(await download.path(), 'utf8')).toBe(copied);
    expect(copied).toContain(`Report ID: ${expected.report_id}\nIncident ID: ${expected.incident_id}`);
    expect(copied).toContain(`Submitted At: ${new Date(expected.submitted_at).toISOString()}`);
    expect(copied).toContain('Your report was received by kshemOS.');
    expect(copied).toContain('Draft FIR Statement');
    expect(copied).toContain(report.description);
    expect(copied).toContain(`Region: ${submitted.region}\nCategory: ${submitted.category}`);
    await expect(confirmation).toContainText(`for the ${submitted.region} cyber desk`);
  }

  await checkReceipt(first, report);
  const second = { ...receipt, report_id: 'RPT-E2E-002', incident_id: 'INC-E2E-002', category: nextReport.category };
  mockApi.set(reportEndpoint, () => ({ json: second }));
  mockApi.set('GET /api/citizen/tracked-reports/receipt', (request) => ({
    json: request.headers()['tracking-token'] === calls[0].headers['tracking-token'] ? first : second,
  }));
  await submit.click();
  await expect(confirmation).toContainText(second.report_id);
  expect(mockApi.calls(reportEndpoint).map(({ body }) => JSON.parse(body))).toEqual([report, nextReport]);
  await expect(confirmation).not.toContainText('Copied!');
  await checkReceipt(second, nextReport);

  await confirmation.getByRole('button', { name: 'File another report' }).click();
  await expect(confirmation).toHaveCount(0);
  await expect(page.getByRole('button', { name: /Copy summary|Download \.txt/ })).toHaveCount(0);
  await expect(region).toHaveValue('');
  await expect(category).toHaveValue(report.category);
  await expect(page.getByText(first.report_id, { exact: true })).toBeVisible();
  await expect(page.getByText(second.report_id, { exact: true })).toBeVisible();
});

test('keeps an offline report private and syncs the original input on reconnect', async ({ page, context, mockApi }) => {
  await fillReport(page);
  await page.getByRole('textbox', { name: 'Your email address for confirmation' }).fill('citizen@example.invalid');
  await page.getByRole('checkbox', { name: /I agree to receive a confirmation email/ }).check();
  await context.setOffline(true);
  await page.getByRole('button', { name: 'Submit citizen report' }).click();
  await expect(page.getByRole('heading', { name: 'Pending sync' })).toBeVisible();
  await expect(page.getByText('Report saved on this device')).toBeVisible();
  await expect(page.getByRole('button', { name: /Copy summary|Download \.txt|Copy reference|Download reference/ })).toHaveCount(0);
  await expect(page.getByText(/EmailJS configuration is missing/)).toHaveCount(0);
  expect(mockApi.calls(reportEndpoint)).toHaveLength(0);

  await page.getByRole('combobox', { name: 'Your region' }).selectOption('South Zone');
  await page.getByRole('combobox', { name: 'Incident category' }).selectOption('fraud_tx');
  await context.setOffline(false);
  await expect(page.getByText('Open receipt', { exact: true })).toBeVisible();
  await expect(page.getByText(receipt.report_id, { exact: true })).toBeVisible();
  const calls = mockApi.calls(reportEndpoint);
  expect(calls).toHaveLength(1);
  expect(JSON.parse(calls[0].body)).toEqual(report);
});

test('does not replace a receipt with a false success when the server returns null', async ({ page, mockApi }) => {
  const submit = page.getByRole('button', { name: 'Submit citizen report' });
  await fillReport(page);
  await submit.click();
  await expect(page.getByText('Report submitted successfully!')).toBeVisible();
  mockApi.set(reportEndpoint, () => ({ json: null }));
  await submit.click();
  await expect(page.getByText('The server could not confirm this report.')).toBeVisible();
  await expect(page.getByRole('button', { name: /Copy summary|Download \.txt/ })).toHaveCount(0);
  await expect(page.getByRole('textbox', { name: 'Describe what happened' })).toHaveValue(report.description);
  await expect(page.getByText('Open receipt', { exact: true })).toHaveCount(1);
});

test('preserves report input after rejection and permits a corrected retry', async ({ page, mockApi }) => {
  mockApi.set(reportEndpoint, () => ({ status: 422, json: { detail: 'Synthetic rejected report' } }));
  const name = page.getByRole('textbox', { name: 'Your full name' });
  const description = page.getByRole('textbox', { name: 'Describe what happened' });
  const submit = page.getByRole('button', { name: 'Submit citizen report' });
  await fillReport(page);
  await submit.click();
  await expect(page.getByRole('alert').filter({ hasText: 'The server could not confirm this report.' })).toBeVisible();
  await expect(name).toHaveValue(report.reporter_name);
  await expect(description).toHaveValue(report.description);
  await expect(page.getByRole('button', { name: 'Download .txt' })).toHaveCount(0);
  await expect(submit).toBeEnabled();
  mockApi.set(reportEndpoint, () => ({ json: receipt }));
  await submit.click();
  await expect(page.getByText('Report submitted successfully!')).toBeVisible();
  await expect(page.getByText('The server could not confirm this report.')).toHaveCount(0);
  expect(mockApi.calls(reportEndpoint)).toHaveLength(2);
});

test('uploads a synthetic image, shows a scan failure, then recovers', async ({ page, mockApi }) => {
  const scan = page.getByRole('button', { name: 'Scan note' });
  await expect(scan).toBeDisabled();
  await page.getByLabel('Upload currency note image to scan').setInputFiles(scanImage);
  const preview = page.getByRole('img', { name: 'Uploaded note' });
  await expect(preview).toBeVisible();
  await expect.poll(() => preview.evaluate((image) => image.naturalWidth)).toBe(1);

  mockApi.set(scanEndpoint, () => ({ status: 503, json: { detail: 'Synthetic scan unavailable' } }));
  await scan.click();
  await expect(page.getByText('Synthetic scan unavailable')).toBeVisible();
  await expect(scan).toBeEnabled();
  mockApi.set(scanEndpoint, () => ({ json: scanResult }));
  await scan.click();
  await expect(page.getByText('Synthetic image quality fixture')).toBeVisible();
  await expect(page.getByText('Synthetic scan unavailable')).toHaveCount(0);
  const calls = mockApi.calls(scanEndpoint);
  expect(calls).toHaveLength(2);
  expect(calls[0].headers['content-type']).toContain('multipart/form-data');
});
