import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  DEFAULT_ACCESSIBILITY_SETTINGS,
  loadSettings,
  saveSettings,
  sanitizeLanguage,
  sanitizeSpeechRate,
} from '../accessibility/accessibility-settings.js';
import {
  SPEECH_PRIORITY,
  createSpeechController,
  formatProtectionStatus,
  formatSafetyHelp,
  formatThreatExplanation,
  formatThreatWarning,
} from '../accessibility/speech-output.js';
import {
  VOICE_COMMANDS,
  createVoiceCommandController,
  getMicrophonePermissionStatus,
  matchVoiceCommand,
  normalizeTranscript,
} from '../accessibility/voice-commands.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const EXT_DIR = path.resolve(__dirname, '..');

function createMockStorage(initial = {}) {
  const store = { ...initial };
  return {
    get(keys, cb) {
      const out = {};
      for (const k of keys) {
        if (k in store) out[k] = store[k];
      }
      cb(out);
    },
    set(obj, cb) {
      Object.assign(store, obj);
      if (cb) cb();
    },
    _dump: () => store,
  };
}

function createMockChromeTts(voices = [{ voiceName: 'Google हिन्दी', lang: 'hi-IN' }]) {
  const spoken = [];
  let paused = false;
  let stopped = false;
  let lastOpts = null;

  return {
    spoken,
    get paused() {
      return paused;
    },
    get stopped() {
      return stopped;
    },
    getVoices(cb) {
      cb(voices);
    },
    speak(text, opts) {
      stopped = false;
      paused = false;
      lastOpts = opts;
      spoken.push({ text, opts });
    },
    pause() {
      paused = true;
      if (lastOpts?.onEvent) lastOpts.onEvent({ type: 'pause' });
    },
    resume() {
      paused = false;
      if (lastOpts?.onEvent) lastOpts.onEvent({ type: 'resume' });
    },
    stop() {
      stopped = true;
      if (lastOpts?.onEvent) lastOpts.onEvent({ type: 'interrupted' });
    },
    _finishCurrent() {
      if (lastOpts?.onEvent) lastOpts.onEvent({ type: 'end' });
    },
  };
}

// ---------------------------------------------------------------------------
// 1. Accessibility Settings Tests
// ---------------------------------------------------------------------------

test('Voice Mode is OFF by default and settings persist & restore cleanly', async () => {
  const storage = createMockStorage();
  const initial = await loadSettings(storage);
  assert.equal(initial.voiceModeEnabled, false);
  assert.equal(initial.speechRate, DEFAULT_ACCESSIBILITY_SETTINGS.speechRate);

  const saved = await saveSettings(
    {
      voiceModeEnabled: true,
      speechRate: 1.4,
      preferredLanguage: 'hi-IN',
      selectedVoice: 'Google हिन्दी',
      autoReadCriticalWarnings: false,
    },
    storage
  );
  assert.equal(saved.voiceModeEnabled, true);
  assert.equal(saved.speechRate, 1.4);
  assert.equal(saved.preferredLanguage, 'hi-IN');
  assert.equal(saved.autoReadCriticalWarnings, false);

  const reloaded = await loadSettings(storage);
  assert.deepEqual(reloaded, saved);
});

test('Speech rate is clamped and unsupported languages fall back gracefully', () => {
  assert.equal(sanitizeSpeechRate(0.1), 0.5);
  assert.equal(sanitizeSpeechRate(5.0), 2.0);
  assert.equal(sanitizeSpeechRate('invalid'), 1.0);
  assert.equal(sanitizeLanguage('xx-UNKNOWN'), 'en-IN');
  assert.equal(sanitizeLanguage('hi'), 'hi-IN');
});

// ---------------------------------------------------------------------------
// 2. Speech Output & Security Message Tests
// ---------------------------------------------------------------------------

test('Threat warning, explanation, and protection status are accurate and never fabricate safety', () => {
  const warning = formatThreatWarning({
    hostname: 'sbi-kyc-fake.top',
    impersonatedBrand: 'State Bank of India (SBI)',
    detectedRisks: ['ATM / Debit Card PIN'],
  });
  assert.match(warning, /sbi-kyc-fake\.top/);
  assert.match(warning, /State Bank of India/);
  assert.match(warning, /ATM \/ Debit Card PIN/);
  assert.match(warning, /1930/);

  const explanation = formatThreatExplanation({
    hostname: 'sbi-kyc-fake.top',
    matchedInDatabase: true,
    impersonatedBrand: 'State Bank of India (SBI)',
    detectedRisks: ['Card CVV / Security Code'],
  });
  assert.match(explanation, /takedown ruleset/);
  assert.match(explanation, /Card CVV/);

  // Unverified general website must NOT be announced as safe
  const unverifiedStatus = formatProtectionStatus({
    activeRulesCount: 12,
    hostname: 'example.com',
    verdict: 'MONITORED',
    isOfficialWhitelisted: false,
  });
  assert.match(unverifiedStatus, /not on the verified official bank list/);
  assert.doesNotMatch(unverifiedStatus, /website is safe/i);

  // Whitelisted official domain IS announced as verified
  const verifiedStatus = formatProtectionStatus({
    activeRulesCount: 12,
    hostname: 'onlinesbi.sbi',
    verdict: 'SAFE_VERIFIED',
    isOfficialWhitelisted: true,
  });
  assert.match(verifiedStatus, /verified official banking and government portal list/);

  assert.match(formatSafetyHelp(), /1930/);
});

test('Speech controller supports repeat, pause, resume, stop, and prevents duplicate warnings', async () => {
  let fakeNow = 1000;
  const mockTts = createMockChromeTts([{ voiceName: 'Test Voice', lang: 'en-IN' }]);
  const controller = createSpeechController({
    chromeTts: mockTts,
    webSpeech: null,
    now: () => fakeNow,
    dedupWindowMs: 5000,
  });

  // First announcement succeeds
  const first = controller.speak('Suspicious site detected', {
    priority: SPEECH_PRIORITY.CRITICAL,
    key: 'warn:evil.top',
  });
  assert.equal(first, true);
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(mockTts.spoken.length, 1);

  // Duplicate within cooldown is prevented
  const dup = controller.speak('Suspicious site detected', {
    priority: SPEECH_PRIORITY.CRITICAL,
    key: 'warn:evil.top',
  });
  assert.equal(dup, false);

  // Pause & resume work
  assert.equal(controller.pause(), true);
  assert.equal(controller.getState().status, 'paused');
  assert.equal(controller.resume(), true);
  assert.equal(controller.getState().status, 'speaking');

  // Repeat bypasses deduplication
  mockTts._finishCurrent();
  assert.equal(controller.repeat(), true);
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(mockTts.spoken.length, 2);

  // Stop clears state
  controller.stop();
  assert.equal(controller.getState().status, 'idle');
  assert.equal(mockTts.stopped, true);
});

test('Speech controller falls back to Web Speech API and handles unavailable voice gracefully', async () => {
  const spokenUtterances = [];
  const mockWebSpeech = {
    getVoices: () => [{ name: 'Edge English', lang: 'en-IN', localService: true }],
    speak: (u) => spokenUtterances.push(u),
    cancel: () => {},
    pause: () => {},
    resume: () => {},
  };
  class MockUtterance {
    constructor(text) {
      this.text = text;
      this.lang = '';
      this.rate = 1;
      this.voice = null;
    }
  }

  const controller = createSpeechController({
    chromeTts: null,
    webSpeech: mockWebSpeech,
    UtteranceCtor: MockUtterance,
  });
  controller.updateSettings({
    selectedVoice: 'NonExistentDeviceVoice',
    preferredLanguage: 'en-IN',
    speechRate: 1.2,
  });

  const ok = controller.speak('Protection active', { priority: SPEECH_PRIORITY.HIGH });
  assert.equal(ok, true);
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(spokenUtterances.length, 1);
  assert.equal(spokenUtterances[0].voice.name, 'Edge English');
  assert.equal(spokenUtterances[0].rate, 1.2);
});

// ---------------------------------------------------------------------------
// 3. Voice Command Recognition & Privacy Tests
// ---------------------------------------------------------------------------

test('All supported voice commands match accurately after normalization', () => {
  const cases = [
    ['Check this website.', VOICE_COMMANDS.CHECK_WEBSITE],
    ['Read the security warning!', VOICE_COMMANDS.READ_WARNING],
    ['Explain this threat?', VOICE_COMMANDS.EXPLAIN_THREAT],
    ['What is my protection status?', VOICE_COMMANDS.PROTECTION_STATUS],
    ['Open safety help', VOICE_COMMANDS.OPEN_SAFETY_HELP],
    ['Repeat that', VOICE_COMMANDS.REPEAT],
    ['Stop speaking', VOICE_COMMANDS.STOP_SPEAKING],
    ['Turn on voice mode', VOICE_COMMANDS.VOICE_MODE_ON],
    ['Turn off voice mode', VOICE_COMMANDS.VOICE_MODE_OFF],
  ];

  for (const [input, expected] of cases) {
    const res = matchVoiceCommand(input);
    assert.equal(res.matched, true, `Expected "${input}" to match`);
    assert.equal(res.command, expected);
  }
  assert.equal(normalizeTranscript('  Check, This Website!! '), 'check this website');
});

test('Invalid, ambiguous, and sensitive commands do not execute actions', () => {
  const invalid = matchVoiceCommand('order a pizza');
  assert.equal(invalid.matched, false);
  assert.equal(invalid.reason, 'unrecognized');

  const sensitive = matchVoiceCommand('activate kill switch now');
  assert.equal(sensitive.matched, false);
  assert.equal(sensitive.reason, 'sensitive_requires_manual');

  const lowConfidence = matchVoiceCommand('check this website', 0.2);
  assert.equal(lowConfidence.matched, false);
  assert.equal(lowConfidence.reason, 'ambiguous');
});

test('Voice command controller handles unsupported environments, permission denial, and explicit-only listening', async () => {
  const errors = [];
  const unsupportedCtrl = createVoiceCommandController({
    SpeechRecognitionCtor: null,
    onError: (e) => errors.push(e),
  });
  assert.equal(unsupportedCtrl.isSupported(), false);
  assert.equal(unsupportedCtrl.startListening(), false);
  assert.equal(errors[0].code, 'unsupported');

  // Mock SpeechRecognition to verify continuous=false and error mapping
  let instance = null;
  class MockRecognition {
    constructor() {
      instance = this;
      this.continuous = true;
    }
    start() {}
    stop() {}
  }

  const mappedErrors = [];
  const ctrl = createVoiceCommandController({
    SpeechRecognitionCtor: MockRecognition,
    onError: (e) => mappedErrors.push(e),
  });
  assert.equal(ctrl.startListening(), true);
  assert.equal(instance.continuous, false);

  instance.onerror({ error: 'not-allowed' });
  assert.equal(mappedErrors[0].code, 'permission-denied');
  assert.equal(ctrl.isListening(), false);

  const permDenied = await getMicrophonePermissionStatus({
    query: async () => ({ state: 'denied' }),
  });
  assert.equal(permDenied, 'denied');
});

// ---------------------------------------------------------------------------
// 4. Manifest V3 & Accessibility Markup Regression Checks
// ---------------------------------------------------------------------------

test('Manifest V3 configuration and script references are valid', () => {
  const manifest = JSON.parse(fs.readFileSync(path.join(EXT_DIR, 'manifest.json'), 'utf8'));
  assert.equal(manifest.manifest_version, 3);
  assert.ok(manifest.permissions.includes('tts'), 'tts permission must be present');
  assert.ok(manifest.permissions.includes('storage'), 'storage permission must be present');
  assert.ok(fs.existsSync(path.join(EXT_DIR, manifest.background.service_worker)));
  assert.ok(fs.existsSync(path.join(EXT_DIR, manifest.action.default_popup)));
});

test('Popup and takeover HTML include semantic landmarks, ARIA attributes, and focus indicators', () => {
  const popupHtml = fs.readFileSync(path.join(EXT_DIR, 'popup.html'), 'utf8');
  assert.match(popupHtml, /<header/i);
  assert.match(popupHtml, /<main/i);
  assert.match(popupHtml, /<footer/i);
  assert.match(popupHtml, /role="switch"/);
  assert.match(popupHtml, /aria-checked="false"/);
  assert.match(popupHtml, /aria-live="polite"/);
  assert.match(popupHtml, /:focus-visible/);
  assert.match(popupHtml, /type="module" src="popup\.js"/);

  const takeoverHtml = fs.readFileSync(path.join(EXT_DIR, 'takeover.html'), 'utf8');
  assert.match(takeoverHtml, /role="alertdialog"/);
  assert.match(takeoverHtml, /:focus-visible/);
  assert.match(takeoverHtml, /type="module" src="takeover\.js"/);
});
