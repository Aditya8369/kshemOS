export function getReportReceiptFilename(reportId) {
  const safeId = String(reportId || 'report')
    .trim()
    .replace(/[^a-zA-Z0-9_-]/g, '-');
  return `kshemos-report-${safeId || 'report'}.txt`;
}

export function formatReportReceiptText(result, { region = '', category = '' } = {}) {
  if (!result) return '';

  const lines = [
    'KshemOS Citizen Report Receipt',
    '==============================',
  ];

  if (result.report_id) lines.push(`Report ID: ${result.report_id}`);
  if (result.incident_id) lines.push(`Incident ID: ${result.incident_id}`);
  if (region) lines.push(`Region: ${region}`);
  if (category) lines.push(`Category: ${category}`);
  if (result.status) lines.push(`Status: ${result.status}`);
  if (result.submitted_at) {
    const dt = new Date(result.submitted_at);
    if (!Number.isNaN(dt.getTime())) {
      lines.push(`Submitted At: ${dt.toISOString()}`);
    }
  }

  if (result.acknowledgement) {
    lines.push('', 'Acknowledgement', '---------------', result.acknowledgement);
  }

  if (result.draft_fir) {
    lines.push('', 'Draft FIR Statement', '-------------------', result.draft_fir);
  }

  lines.push(
    '',
    'Next Steps',
    '----------',
    '- Preserve all digital evidence (screenshots, call recordings, transaction references).',
    '- Keep your Report ID confidential and reference it during cyber cell or 1930 helpline follow-ups.'
  );

  return lines.join('\n');
}
