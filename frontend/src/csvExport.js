const COLUMNS = [
  ["Incident ID", "id"],
  ["Category", "category"],
  ["Severity", "severity"],
  ["Status", "status"],
  ["Region", "region"],
  ["Assigned Officer", "assigned_to"],
];

function escapeCsvValue(value) {
  const rawText = value == null ? "" : String(value);
  const text =
    typeof value === "string" && /^[=+\-@\t\r]/.test(rawText)
      ? `'${rawText}`
      : rawText;
  return /[",\r\n]/.test(text)
    ? `"${text.replace(/"/g, '""')}"`
    : text;
}

export function incidentsToCsv(incidents = []) {
  const rows = [
    COLUMNS.map(([header]) => escapeCsvValue(header)).join(","),
    ...incidents.map((incident) =>
      COLUMNS.map(([, field]) => escapeCsvValue(incident?.[field])).join(",")
    ),
  ];

  return `${rows.join("\r\n")}\r\n`;
}

export function downloadIncidentsCsv(incidents = []) {
  if (!Array.isArray(incidents)) {
    throw new TypeError("Incidents must be an array");
  }

  const csv = incidentsToCsv(incidents);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `incidents-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
