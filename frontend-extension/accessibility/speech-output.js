/**
 * kshemOS Citizen Digital Safety Guardian - Speech Output Module
 *
 * Provides prioritized, deduplicated Text-to-Speech notifications using chrome.tts
 * with automatic fallback to window.speechSynthesis.
 */

import { DEFAULT_ACCESSIBILITY_SETTINGS, sanitizeSpeechRate } from './accessibility-settings.js';

export const SPEECH_PRIORITY = Object.freeze({
  CRITICAL: 3,
  HIGH: 2,
  NORMAL: 1,
});

const DEFAULT_DEDUP_WINDOW_MS = 8000;

/**
 * Format a suspicious/phishing website warning for speech output.
 * Never fabricates threat details; uses only observed detection fields.
 */
export function formatThreatWarning({
  hostname = '',
  impersonatedBrand = '',
  detectedRisks = [],
  isBlockedRule = false,
} = {}) {
  const parts = ['Security warning from kshemOS Citizen Digital Safety Guardian.'];

  if (hostname) {
    parts.push(`Suspicious website detected: ${hostname}.`);
  } else {
    parts.push('A suspicious website has been detected.');
  }

  if (impersonatedBrand) {
    parts.push(`This page appears to impersonate ${impersonatedBrand}.`);
  }

  if (Array.isArray(detectedRisks) && detectedRisks.length > 0) {
    parts.push(`Flagged because it requests sensitive credentials: ${detectedRisks.join(', ')}.`);
  } else if (isBlockedRule) {
    parts.push('This domain is listed in the kshemOS active phishing takedown database.');
  }

  parts.push(
    'Do not enter any card PIN, CVV, NetBanking password, or Aadhaar OTP. ' +
      'Close this tab immediately or use the Emergency Kill-Switch. ' +
      'For urgent help, call the National Cyber Crime Helpline 1930 or dial star 99 star 99 star 1 hash to freeze Aadhaar payments.'
  );

  return parts.join(' ');
}

/**
 * Format protection status accurately based on actual extension & tab state.
 * Never claims a website is safe unless verified by the whitelist/backend.
 */
export function formatProtectionStatus({
  activeRulesCount = 0,
  hostname = '',
  verdict = 'MONITORED',
  isOfficialWhitelisted = false,
  detectedRisks = [],
  impersonatedBrand = '',
} = {}) {
  const parts = [
    `kshemOS protection is active with ${activeRulesCount} blocking rules loaded.`,
  ];

  if (!hostname) {
    parts.push('No active web page domain is currently selected.');
    return parts.join(' ');
  }

  if (verdict === 'PHISHING DETECTED' || (Array.isArray(detectedRisks) && detectedRisks.length > 0)) {
    parts.push(
      `Alert: ${hostname} is flagged as a phishing threat${
        impersonatedBrand ? ` impersonating ${impersonatedBrand}` : ''
      }. Do not enter sensitive information.`
    );
  } else if (isOfficialWhitelisted || verdict === 'SAFE_VERIFIED') {
    parts.push(`${hostname} is on the verified official banking and government portal list.`);
  } else {
    parts.push(
      `Current website ${hostname} is being monitored. No immediate credential-harvesting threats were detected, though it is not on the verified official bank list.`
    );
  }

  return parts.join(' ');
}

/**
 * Explain why the current website was flagged (or its actual monitoring state).
 */
export function formatThreatExplanation({
  hostname = '',
  verdict = 'MONITORED',
  detectedRisks = [],
  impersonatedBrand = '',
  matchedInDatabase = false,
  isOfficialWhitelisted = false,
} = {}) {
  if (!hostname) {
    return 'No website domain is available to explain on this tab.';
  }

  const reasons = [];
  if (matchedInDatabase) {
    reasons.push('it matches a known phishing domain in the kshemOS takedown ruleset');
  }
  if (impersonatedBrand) {
    reasons.push(`its content references ${impersonatedBrand} on an unverified domain`);
  }
  if (Array.isArray(detectedRisks) && detectedRisks.length > 0) {
    reasons.push(`it contains forms asking for ${detectedRisks.join(', ')}`);
  }

  if (reasons.length > 0) {
    return `Why ${hostname} was flagged: ${reasons.join('; ')}. Official banks never ask for PINs, CVVs, or Aadhaar OTPs on third-party domains.`;
  }

  if (isOfficialWhitelisted || verdict === 'SAFE_VERIFIED') {
    return `${hostname} was not flagged because it is on the kshemOS verified official banking and government domain list.`;
  }

  return `${hostname} has not been flagged for phishing or credential harvesting, and is actively monitored by the kshemOS DOM Heuristic Shield.`;
}

/**
 * Concise spoken safety help and available voice commands.
 */
export function formatSafetyHelp() {
  return (
    'kshemOS Safety Help. If you entered a PIN, CVV, or Aadhaar OTP on a suspicious site, ' +
    'press the Emergency Kill-Switch button, call the National Cyber Crime Helpline 1930, ' +
    'or dial star 99 star 99 star 1 hash to lock Aadhaar AePS transactions. ' +
    'Supported voice commands include: Check this website, Read the security warning, ' +
    'Explain this threat, What is my protection status, Repeat that, Stop speaking, ' +
    'and Turn off voice mode.'
  );
}

/**
 * Create a SpeechOutputController with injectable TTS backends for testability.
 */
export function createSpeechController({
  chromeTts = typeof chrome !== 'undefined' && chrome.tts ? chrome.tts : null,
  webSpeech = typeof window !== 'undefined' && 'speechSynthesis' in window ? window.speechSynthesis : null,
  UtteranceCtor = typeof window !== 'undefined' && 'SpeechSynthesisUtterance' in window
    ? window.SpeechSynthesisUtterance
    : null,
  dedupWindowMs = DEFAULT_DEDUP_WINDOW_MS,
  now = () => Date.now(),
} = {}) {
  let settings = { ...DEFAULT_ACCESSIBILITY_SETTINGS };
  let status = 'idle'; // 'idle' | 'speaking' | 'paused'
  let lastMessage = null; // { text, options }
  let activeItem = null;
  let queue = [];
  let recentAnnouncements = new Map(); // key -> timestamp
  let currentWebUtterance = null;
  const listeners = new Set();

  function getEngine() {
    if (chromeTts && typeof chromeTts.speak === 'function') return 'chrome.tts';
    if (webSpeech && typeof webSpeech.speak === 'function' && UtteranceCtor) return 'speechSynthesis';
    return 'none';
  }

  function emitState() {
    const snapshot = getState();
    for (const cb of listeners) {
      try {
        cb(snapshot);
      } catch {
        // Ignore listener errors
      }
    }
  }

  function getState() {
    return {
      status,
      lastMessage: lastMessage ? lastMessage.text : '',
      queueLength: queue.length,
      engine: getEngine(),
      supported: getEngine() !== 'none',
    };
  }

  function updateSettings(nextSettings) {
    settings = { ...settings, ...(nextSettings || {}) };
  }

  async function getAvailableVoices() {
    const engine = getEngine();
    if (engine === 'chrome.tts' && typeof chromeTts.getVoices === 'function') {
      return new Promise((resolve) => {
        try {
          chromeTts.getVoices((voices) => {
            const list = Array.isArray(voices) ? voices : [];
            resolve(
              list.map((v) => ({
                name: v.voiceName || '',
                lang: v.lang || '',
                remote: Boolean(v.remote),
              })).filter((v) => v.name)
            );
          });
        } catch {
          resolve([]);
        }
      });
    }

    if (engine === 'speechSynthesis' && typeof webSpeech.getVoices === 'function') {
      const voices = webSpeech.getVoices() || [];
      return voices
        .map((v) => ({
          name: v.name || '',
          lang: v.lang || '',
          remote: v.localService === false,
        }))
        .filter((v) => v.name);
    }

    return [];
  }

  async function resolveVoiceName(preferredName, lang) {
    const voices = await getAvailableVoices();
    if (!voices.length) return '';

    if (preferredName) {
      const exact = voices.find((v) => v.name === preferredName);
      if (exact) return exact.name;
    }

    if (lang) {
      const exactLang = voices.find((v) => v.lang.toLowerCase() === lang.toLowerCase());
      if (exactLang) return exactLang.name;
      const base = lang.split('-')[0].toLowerCase();
      const baseLang = voices.find((v) => v.lang.toLowerCase().startsWith(`${base}-`) || v.lang.toLowerCase() === base);
      if (baseLang) return baseLang.name;
    }

    return '';
  }

  function isDuplicate(key, text, force) {
    if (force) return false;
    const dedupKey = key || text.trim().toLowerCase();
    const ts = now();

    // Prune expired entries
    for (const [k, prevTs] of recentAnnouncements.entries()) {
      if (ts - prevTs > dedupWindowMs) {
        recentAnnouncements.delete(k);
      }
    }

    if (activeItem && (activeItem.dedupKey === dedupKey)) {
      return true;
    }
    if (queue.some((item) => item.dedupKey === dedupKey)) {
      return true;
    }

    const lastTs = recentAnnouncements.get(dedupKey);
    if (lastTs !== undefined && ts - lastTs < dedupWindowMs) {
      return true;
    }

    return false;
  }

  function markAnnounced(dedupKey) {
    recentAnnouncements.set(dedupKey, now());
  }

  function processNext() {
    if (activeItem || queue.length === 0) {
      if (!activeItem && queue.length === 0) {
        status = 'idle';
        emitState();
      }
      return;
    }

    const item = queue.shift();
    activeItem = item;
    lastMessage = { text: item.text, options: item.options };
    status = 'speaking';
    markAnnounced(item.dedupKey);
    emitState();

    startEngineSpeak(item);
  }

  async function startEngineSpeak(item) {
    const engine = getEngine();
    if (engine === 'none') {
      activeItem = null;
      status = 'idle';
      emitState();
      return;
    }

    const lang = item.options.lang || settings.preferredLanguage || 'en-IN';
    const rate = sanitizeSpeechRate(item.options.rate ?? settings.speechRate);
    const requestedVoice = item.options.voiceName ?? settings.selectedVoice;
    const resolvedVoice = await resolveVoiceName(requestedVoice, lang);

    // Guard in case stop() was called while resolving voices
    if (activeItem !== item) return;

    const finishItem = () => {
      if (activeItem === item) {
        activeItem = null;
        currentWebUtterance = null;
        status = 'idle';
        processNext();
      }
    };

    if (engine === 'chrome.tts') {
      const ttsOptions = {
        lang,
        rate,
        enqueue: false,
        onEvent: (event) => {
          if (!event) return;
          if (event.type === 'pause') {
            status = 'paused';
            emitState();
          } else if (event.type === 'resume') {
            status = 'speaking';
            emitState();
          } else if (
            event.type === 'end' ||
            event.type === 'interrupted' ||
            event.type === 'cancelled' ||
            event.type === 'error'
          ) {
            finishItem();
          }
        },
      };
      if (resolvedVoice) {
        ttsOptions.voiceName = resolvedVoice;
      }

      try {
        chromeTts.speak(item.text, ttsOptions);
      } catch {
        finishItem();
      }
      return;
    }

    if (engine === 'speechSynthesis') {
      try {
        const utterance = new UtteranceCtor(item.text);
        utterance.lang = lang;
        utterance.rate = rate;
        if (resolvedVoice && typeof webSpeech.getVoices === 'function') {
          const matched = (webSpeech.getVoices() || []).find((v) => v.name === resolvedVoice);
          if (matched) utterance.voice = matched;
        }
        utterance.onend = finishItem;
        utterance.onerror = finishItem;
        currentWebUtterance = utterance;
        webSpeech.cancel();
        webSpeech.speak(utterance);
      } catch {
        finishItem();
      }
    }
  }

  function interruptCurrentEngine() {
    const engine = getEngine();
    activeItem = null;
    currentWebUtterance = null;
    if (engine === 'chrome.tts' && typeof chromeTts.stop === 'function') {
      try {
        chromeTts.stop();
      } catch {
        // Ignore
      }
    } else if (engine === 'speechSynthesis' && typeof webSpeech.cancel === 'function') {
      try {
        webSpeech.cancel();
      } catch {
        // Ignore
      }
    }
  }

  /**
   * Enqueue or immediately speak text.
   * @param {string} text
   * @param {{ priority?: number, key?: string, force?: boolean, rate?: number, lang?: string, voiceName?: string }} options
   * @returns {boolean} Whether the message was queued/spoken (false if empty, unsupported, or deduplicated)
   */
  function speak(text, options = {}) {
    const cleanText = typeof text === 'string' ? text.trim() : '';
    if (!cleanText || getEngine() === 'none') return false;

    const priority = options.priority ?? SPEECH_PRIORITY.NORMAL;
    const dedupKey = options.key || cleanText.toLowerCase();
    if (isDuplicate(dedupKey, cleanText, Boolean(options.force))) {
      return false;
    }

    const item = {
      text: cleanText,
      priority,
      dedupKey,
      options,
    };

    // Critical announcements preempt lower-priority speech
    if (priority >= SPEECH_PRIORITY.CRITICAL && activeItem && activeItem.priority < SPEECH_PRIORITY.CRITICAL) {
      queue.unshift(item);
      interruptCurrentEngine();
      processNext();
      return true;
    }

    // Insert sorted by descending priority (FIFO within same priority)
    const insertIdx = queue.findIndex((q) => q.priority < priority);
    if (insertIdx === -1) {
      queue.push(item);
    } else {
      queue.splice(insertIdx, 0, item);
    }

    if (!activeItem) {
      processNext();
    } else {
      emitState();
    }
    return true;
  }

  function repeat() {
    if (!lastMessage) return false;
    return speak(lastMessage.text, {
      ...(lastMessage.options || {}),
      force: true,
      priority: SPEECH_PRIORITY.HIGH,
    });
  }

  function pause() {
    const engine = getEngine();
    if (status !== 'speaking') return false;
    if (engine === 'chrome.tts' && typeof chromeTts.pause === 'function') {
      chromeTts.pause();
      status = 'paused';
      emitState();
      return true;
    }
    if (engine === 'speechSynthesis' && typeof webSpeech.pause === 'function') {
      webSpeech.pause();
      status = 'paused';
      emitState();
      return true;
    }
    return false;
  }

  function resume() {
    const engine = getEngine();
    if (status !== 'paused') return false;
    if (engine === 'chrome.tts' && typeof chromeTts.resume === 'function') {
      chromeTts.resume();
      status = 'speaking';
      emitState();
      return true;
    }
    if (engine === 'speechSynthesis' && typeof webSpeech.resume === 'function') {
      webSpeech.resume();
      status = 'speaking';
      emitState();
      return true;
    }
    return false;
  }

  function stop() {
    queue = [];
    interruptCurrentEngine();
    status = 'idle';
    emitState();
  }

  function onStateChange(cb) {
    listeners.add(cb);
    return () => listeners.delete(cb);
  }

  return {
    speak,
    repeat,
    pause,
    resume,
    stop,
    getState,
    getAvailableVoices,
    updateSettings,
    onStateChange,
    // Exposed for unit testing
    _getCurrentUtterance: () => currentWebUtterance,
  };
}
