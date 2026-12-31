import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const manifest = JSON.parse(
  readFileSync(new URL('../manifest.json', import.meta.url), 'utf8'),
);

const approvedBaseline = {
  permissions: [
    'activeTab',
    'declarativeNetRequest',
    'declarativeNetRequestFeedback',
    'scripting',
    'storage',
    'tabs',
    'tts',
  ],
  hostPermissions: ['<all_urls>'],
  optionalHostPermissions: [],
  contentScriptMatches: ['<all_urls>'],
  externallyConnectableMatches: [],
  webAccessibleResourceMatches: ['<all_urls>'],
};

function difference(values, reference) {
  const referenceSet = new Set(reference);
  return [...new Set(values)]
    .filter((value) => !referenceSet.has(value))
    .sort();
}

function getContractChanges(actual, approved) {
  const contentScriptMatches = (actual.content_scripts ?? []).flatMap(
    (contentScript) => contentScript.matches ?? [],
  );
  const externallyConnectableMatches =
    actual.externally_connectable?.matches ?? [];
  const webAccessibleResourceMatches = (
    actual.web_accessible_resources ?? []
  ).flatMap((resource) => resource.matches ?? []);

  return {
    addedPermissions: difference(actual.permissions ?? [], approved.permissions),
    removedPermissions: difference(approved.permissions, actual.permissions ?? []),
    addedHostPermissions: difference(
      actual.host_permissions ?? [],
      approved.hostPermissions,
    ),
    removedHostPermissions: difference(
      approved.hostPermissions,
      actual.host_permissions ?? [],
    ),
    addedOptionalHostPermissions: difference(
      actual.optional_host_permissions ?? [],
      approved.optionalHostPermissions,
    ),
    removedOptionalHostPermissions: difference(
      approved.optionalHostPermissions,
      actual.optional_host_permissions ?? [],
    ),
    addedContentScriptMatches: difference(
      contentScriptMatches,
      approved.contentScriptMatches,
    ),
    removedContentScriptMatches: difference(
      approved.contentScriptMatches,
      contentScriptMatches,
    ),
    addedExternallyConnectableMatches: difference(
      externallyConnectableMatches,
      approved.externallyConnectableMatches,
    ),
    removedExternallyConnectableMatches: difference(
      approved.externallyConnectableMatches,
      externallyConnectableMatches,
    ),
    addedWebAccessibleResourceMatches: difference(
      webAccessibleResourceMatches,
      approved.webAccessibleResourceMatches,
    ),
    removedWebAccessibleResourceMatches: difference(
      approved.webAccessibleResourceMatches,
      webAccessibleResourceMatches,
    ),
  };
}

function formatContractChanges(changes) {
  const lines = [
    ['Added permissions', changes.addedPermissions],
    ['Removed permissions', changes.removedPermissions],
    ['Added host patterns', changes.addedHostPermissions],
    ['Removed host patterns', changes.removedHostPermissions],
    ['Added optional host patterns', changes.addedOptionalHostPermissions],
    ['Removed optional host patterns', changes.removedOptionalHostPermissions],
    ['Added content-script host matches', changes.addedContentScriptMatches],
    ['Removed content-script host matches', changes.removedContentScriptMatches],
    [
      'Added externally-connectable host matches',
      changes.addedExternallyConnectableMatches,
    ],
    [
      'Removed externally-connectable host matches',
      changes.removedExternallyConnectableMatches,
    ],
    [
      'Added web-accessible resource host matches',
      changes.addedWebAccessibleResourceMatches,
    ],
    [
      'Removed web-accessible resource host matches',
      changes.removedWebAccessibleResourceMatches,
    ],
  ]
    .filter(([, values]) => values.length > 0)
    .map(([label, values]) => `- ${label}: ${values.join(', ')}`);

  return [
    'Extension permission contract changed.',
    ...lines,
    'Review the manifest change and update the approved baseline only if intentional.',
  ].join('\n');
}

test('manifest permissions and host patterns match the approved baseline', () => {
  const changes = getContractChanges(manifest, approvedBaseline);
  const expected = {
    addedPermissions: [],
    removedPermissions: [],
    addedHostPermissions: [],
    removedHostPermissions: [],
    addedOptionalHostPermissions: [],
    removedOptionalHostPermissions: [],
    addedContentScriptMatches: [],
    removedContentScriptMatches: [],
    addedExternallyConnectableMatches: [],
    removedExternallyConnectableMatches: [],
    addedWebAccessibleResourceMatches: [],
    removedWebAccessibleResourceMatches: [],
  };

  assert.deepEqual(changes, expected, formatContractChanges(changes));
});

test('reports added and removed extension API permissions', () => {
  const changes = getContractChanges(
    {
      permissions: ['storage', 'scripting'],
      host_permissions: ['<all_urls>'],
    },
    {
      permissions: ['storage', 'tabs'],
      hostPermissions: ['<all_urls>'],
    },
  );

  assert.deepEqual(changes.addedPermissions, ['scripting']);
  assert.deepEqual(changes.removedPermissions, ['tabs']);
  const diagnostic = formatContractChanges(changes);
  assert.ok(diagnostic.includes('Added permissions: scripting'));
  assert.ok(diagnostic.includes('Removed permissions: tabs'));
});

test('reports both sides of a host wildcard change', () => {
  const changes = getContractChanges(
    {
      permissions: [],
      host_permissions: ['https://*.example.com/*'],
      optional_host_permissions: [],
      content_scripts: [],
      externally_connectable: {},
      web_accessible_resources: [],
    },
    {
      permissions: [],
      hostPermissions: ['https://example.com/*'],
      optionalHostPermissions: [],
      contentScriptMatches: [],
      externallyConnectableMatches: [],
      webAccessibleResourceMatches: [],
    },
  );

  assert.deepEqual(changes.addedHostPermissions, ['https://*.example.com/*']);
  assert.deepEqual(changes.removedHostPermissions, ['https://example.com/*']);
  const diagnostic = formatContractChanges(changes);
  assert.ok(diagnostic.includes('Added host patterns: https://*.example.com/*'));
  assert.ok(diagnostic.includes('Removed host patterns: https://example.com/*'));
});

test('reports host wildcard changes in content-script matches', () => {
  const changes = getContractChanges(
    {
      permissions: [],
      host_permissions: [],
      optional_host_permissions: [],
      content_scripts: [{ matches: ['https://*.example.com/*'] }],
      externally_connectable: {},
      web_accessible_resources: [],
    },
    {
      permissions: [],
      hostPermissions: [],
      optionalHostPermissions: [],
      contentScriptMatches: ['https://example.com/*'],
      externallyConnectableMatches: [],
      webAccessibleResourceMatches: [],
    },
  );

  assert.deepEqual(
    changes.addedContentScriptMatches,
    ['https://*.example.com/*'],
  );
  assert.deepEqual(
    changes.removedContentScriptMatches,
    ['https://example.com/*'],
  );
});
