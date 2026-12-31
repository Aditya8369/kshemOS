import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const EXT_DIR = path.resolve(__dirname, '..');
const contractSource = fs.readFileSync(path.join(EXT_DIR, 'message-contract.js'), 'utf8');

function loadContract(context = {}) {
  vm.createContext(context);
  vm.runInContext(contractSource, context);
  return context.KSHEMOS_EXTENSION_MESSAGES;
}

function createBackgroundHarness() {
  const effects = { tabsCreated: 0, storageReads: 0 };
  const listeners = {};
  const event = (name) => ({
    addListener(listener) {
      listeners[name] = listener;
    },
  });
  const chrome = {
    runtime: {
      onInstalled: event('onInstalled'),
      onStartup: event('onStartup'),
      onMessage: event('onMessage'),
    },
    alarms: {
      create() {},
      onAlarm: event('onAlarm'),
    },
    tabs: {
      create(_options, callback) {
        effects.tabsCreated += 1;
        callback({ id: 42 });
      },
      remove() {},
      onRemoved: event('onRemoved'),
      onUpdated: event('onUpdated'),
    },
    storage: {
      local: {
        get(_keys, callback) {
          effects.storageReads += 1;
          callback({});
        },
        async set() {},
      },
    },
    action: {
      setBadgeText() {},
      setBadgeBackgroundColor() {},
    },
    tts: {
      speak() {},
      stop() {},
    },
  };
  const context = vm.createContext({
    chrome,
    console: { log() {}, warn() {}, error() {} },
  });
  context.importScripts = () => vm.runInContext(contractSource, context);
  const backgroundSource = fs.readFileSync(path.join(EXT_DIR, 'background.js'), 'utf8');
  vm.runInContext(backgroundSource, context);

  return {
    contract: context.KSHEMOS_EXTENSION_MESSAGES,
    effects,
    onMessage: listeners.onMessage,
  };
}

test('creates and validates every documented runtime message shape', () => {
  const contract = loadContract();
  const { MESSAGE_TYPES } = contract;
  const threatData = {
    hostname: 'example.test',
    url: 'https://example.test/login',
    detectedRisks: ['ATM / Debit Card PIN'],
    impersonatedBrand: null,
  };
  const examples = [
    [MESSAGE_TYPES.OPEN_KILLSWITCH, { suspectDomain: 'example.test', brand: 'SBI' }],
    [MESSAGE_TYPES.CLOSE_CURRENT_TAB, {}],
    [MESSAGE_TYPES.SYNC_RULES, {}],
    [MESSAGE_TYPES.GET_STATUS, {}],
    [MESSAGE_TYPES.PHISHING_PORTAL_DETECTED, { data: threatData }],
    [MESSAGE_TYPES.GET_TAB_THREAT_STATE, { tabId: 42 }],
    [MESSAGE_TYPES.SPEAK_SECURITY_ALERT, { text: 'Suspicious page detected', force: true }],
    [MESSAGE_TYPES.STOP_SECURITY_ALERT, {}],
    [MESSAGE_TYPES.GET_PAGE_SECURITY_STATE, {}],
  ];

  assert.equal(examples.length, Object.keys(MESSAGE_TYPES).length);
  for (const [type, payload] of examples) {
    const message = contract.createMessage(type, payload);
    const validation = contract.validateMessage(message);
    assert.equal(message.protocolVersion, contract.PROTOCOL_VERSION);
    assert.equal(validation.ok, true, type);
    assert.equal(validation.type, type);
  }
});

test('rejects malformed, unknown, and unsupported messages with distinct errors', () => {
  const contract = loadContract();

  assert.equal(contract.validateMessage(null).code, 'INVALID_ENVELOPE');
  assert.equal(
    contract.validateMessage({
      protocolVersion: 1,
      type: 'GET_TAB_THREAT_STATE',
      payload: { tabId: -1 },
    }).code,
    'INVALID_PAYLOAD',
  );
  assert.equal(
    contract.validateMessage({
      protocolVersion: 1,
      type: 'NOT_A_MESSAGE',
      payload: {},
    }).code,
    'UNKNOWN_TYPE',
  );
  const unsupported = contract.validateMessage({
    protocolVersion: 2,
    type: 'SYNC_RULES',
    payload: {},
  });
  assert.equal(unsupported.code, 'UNSUPPORTED_VERSION');
  assert.equal(unsupported.supportedVersion, contract.PROTOCOL_VERSION);
  assert.throws(
    () => contract.createMessage('SYNC_RULES', { unexpected: true }),
    /INVALID_PAYLOAD/,
  );
});

test('rejects invalid and unsupported background messages before side effects', () => {
  const { contract, effects, onMessage } = createBackgroundHarness();
  const responses = [];

  const malformedResult = onMessage(
    {
      protocolVersion: contract.PROTOCOL_VERSION,
      type: contract.MESSAGE_TYPES.OPEN_KILLSWITCH,
      payload: { suspectDomain: ['not', 'a', 'domain'] },
    },
    {},
    (response) => responses.push(contract.readResponse(response)),
  );
  const unsupportedResult = onMessage(
    {
      protocolVersion: 2,
      type: contract.MESSAGE_TYPES.OPEN_KILLSWITCH,
      payload: {},
    },
    {},
    (response) => responses.push(contract.readResponse(response)),
  );
  const unknownResult = onMessage(
    {
      protocolVersion: contract.PROTOCOL_VERSION,
      type: 'NOT_A_MESSAGE',
      payload: {},
    },
    {},
    (response) => responses.push(contract.readResponse(response)),
  );

  assert.equal(malformedResult, false);
  assert.equal(unsupportedResult, false);
  assert.equal(unknownResult, false);
  assert.equal(responses[0].ok, false);
  assert.equal(responses[0].code, 'INVALID_PAYLOAD');
  assert.equal(responses[1].ok, false);
  assert.equal(responses[1].code, 'UNSUPPORTED_VERSION');
  assert.equal(responses[1].payload.supportedVersion, contract.PROTOCOL_VERSION);
  assert.equal(responses[2].ok, false);
  assert.equal(responses[2].code, 'UNKNOWN_TYPE');
  assert.equal(effects.tabsCreated, 0);
  assert.equal(effects.storageReads, 0);
});

test('returns a versioned response for a valid background message', () => {
  const { contract, effects, onMessage } = createBackgroundHarness();
  let response;

  const keepChannelOpen = onMessage(
    contract.createMessage(contract.MESSAGE_TYPES.OPEN_KILLSWITCH, {
      suspectDomain: 'example.test',
      brand: 'SBI',
    }),
    {},
    (value) => {
      response = contract.readResponse(value);
    },
  );

  assert.equal(keepChannelOpen, true);
  assert.equal(effects.tabsCreated, 1);
  assert.equal(response.ok, true);
  assert.equal(response.payload.status, 'OPENED');
  assert.equal(response.payload.tabId, 42);
});

test('rejects responses with malformed envelopes or incompatible versions', () => {
  const contract = loadContract();
  assert.equal(contract.readResponse({}).code, 'INVALID_ENVELOPE');
  assert.equal(
    contract.readResponse({
      protocolVersion: 2,
      type: 'RESPONSE',
      payload: {},
    }).code,
    'UNSUPPORTED_VERSION',
  );
});
