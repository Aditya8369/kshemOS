import test from "node:test";
import assert from "node:assert/strict";
import { incidentsToCsv } from "./csvExport.js";

test("exports the required headers and incident fields", () => {
  const csv = incidentsToCsv([{
    id: "INC-001",
    category: "Fire",
    severity: "High",
    status: "new",
    region: "Central Zone",
    assigned_to: "Officer A",
  }]);

  assert.equal(
    csv,
    "Incident ID,Category,Severity,Status,Region,Assigned Officer\r\n" +
    "INC-001,Fire,High,new,Central Zone,Officer A\r\n"
  );
});

test("escapes commas, quotes and newlines", () => {
  const csv = incidentsToCsv([{
    id: 'INC,"002"',
    category: "Fire, Rescue",
    severity: "High",
    status: "new",
    region: "Central\nZone",
    assigned_to: null,
  }]);

  assert.match(csv, /"INC,""002"""/);
  assert.match(csv, /"Fire, Rescue"/);
  assert.match(csv, /"Central\nZone"/);
});

test("handles empty incidents with headers only", () => {
  assert.equal(
    incidentsToCsv([]),
    "Incident ID,Category,Severity,Status,Region,Assigned Officer\r\n"
  );
});

test("handles missing incident fields", () => {
  assert.equal(
    incidentsToCsv([{}]),
    "Incident ID,Category,Severity,Status,Region,Assigned Officer\r\n,,,,,\r\n"
  );
});

test("neutralizes formula-like string values", () => {
  const csv = incidentsToCsv([{
    id: "=2+2",
    category: "+Fire",
    severity: "-High",
    status: "@new",
    region: "\tCentral Zone",
    assigned_to: "Officer A",
  }]);

  assert.match(csv, /'=2\+2,'\+Fire,'-High,'@new,'\tCentral Zone,Officer A/);
});

test("does not prefix numeric values", () => {
  const csv = incidentsToCsv([{ id: -42 }]);

  assert.match(csv, /\r\n-42,,,,,\r\n$/);
});
