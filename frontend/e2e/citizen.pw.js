import { test, expect, openCitizen } from './fixtures.js';
import { report, receipt, scanImage, scanResult } from './synthetic.js';

const reportEndpoint = 'POST /api/citizen/tracked-reports';
const scanEndpoint = 'POST /api/currency/scan';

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

  await page.getByRole('textbox', { name: 'Your full name' }).fill(report.reporter_name);
  await page.getByRole('combobox', { name: 'Your region' }).selectOption(report.region);
  await page.getByRole('textbox', { name: 'Describe what happened' }).fill(report.description);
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

test('preserves report input after rejection and permits a corrected retry', async ({ page, mockApi }) => {
  mockApi.set(reportEndpoint, () => ({ status: 422, json: { detail: 'Synthetic rejected report' } }));
  const name = page.getByRole('textbox', { name: 'Your full name' });
  const description = page.getByRole('textbox', { name: 'Describe what happened' });
  const submit = page.getByRole('button', { name: 'Submit citizen report' });
  await name.fill(report.reporter_name);
  await page.getByRole('combobox', { name: 'Your region' }).selectOption(report.region);
  await description.fill(report.description);
  await submit.click();
  await expect(page.getByRole('alert').filter({ hasText: 'The server could not confirm this report.' })).toBeVisible();
  await expect(name).toHaveValue(report.reporter_name);
  await expect(description).toHaveValue(report.description);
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
