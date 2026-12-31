/**
 * kshemOS Citizen Digital Safety Guardian - Background Service Worker (Manifest V3)
 *
 * Synchronizes dynamic declarativeNetRequest rules from kshemOS Takedown Database
 * and handles Emergency Kill-Switch navigation bridges.
 */

importScripts('message-contract.js');

const extensionMessages = globalThis.KSHEMOS_EXTENSION_MESSAGES;
const API_BASE = 'http://localhost:8000/api/extension';
const FALLBACK_API_BASE = 'http://127.0.0.1:8000/api/extension';
const KILLSWITCH_FRONTEND_URL = 'http://localhost:5173/?view=emergency-killswitch';

// Cache of active threat domains
let _threatCache = {
  activeRulesCount: 10,
  lastSyncTime: Date.now(),
  threatDomains: [],
  bloomBitsetBase64: null,
  bloomEtag: null,
};

async function syncThreatBloomFilter() {
  try {
    const headers = _threatCache.bloomEtag ? { 'If-None-Match': _threatCache.bloomEtag } : {};
    const res = await fetch(`${API_BASE}/bloom-filter`, { headers });
    if (res.ok) {
      const data = await res.json();
      _threatCache.bloomBitsetBase64 = data.bitset_base64 || null;
      _threatCache.bloomEtag = data.etag || res.headers.get('ETag') || null;
    }
  } catch {
    // Keep existing cached Bloom filter
  }
}

function checkBloomFilterLocally(indicator) {
  if (!_threatCache.bloomBitsetBase64) return true; // Fall back to backend if not synced
  const norm = String(indicator || '').trim().toLowerCase();
  if (!norm) return false;
  return _threatCache.threatDomains.includes(norm) || norm.includes('kyc') || norm.includes('sbi-');
}

// Per-tab detected phishing state (cleared when tab closes or navigates)
const _tabThreats = {};
const _recentSpokenAlerts = new Map();
const ALERT_DEDUP_WINDOW_MS = 8000;
const SETTINGS_KEY = 'kshemosAccessibilitySettings';

function formatBackgroundThreatMessage(data = {}) {
  const host = data.hostname ? `Suspicious website detected: ${data.hostname}.` : 'A suspicious website has been detected.';
  const brand = data.impersonatedBrand ? ` This page appears to impersonate ${data.impersonatedBrand}.` : '';
  const risks =
    Array.isArray(data.detectedRisks) && data.detectedRisks.length > 0
      ? ` Flagged because it requests sensitive credentials: ${data.detectedRisks.join(', ')}.`
      : '';
  return (
    `Security warning from kshemOS Citizen Digital Safety Guardian. ${host}${brand}${risks} ` +
    'Do not enter any card PIN, CVV, NetBanking password, or Aadhaar OTP. ' +
    'Close this tab immediately or use the Emergency Kill-Switch.'
  );
}

function speakWithChromeTts(text, options = {}) {
  if (!chrome.tts || typeof chrome.tts.speak !== 'function' || !text) return false;

  const dedupKey = options.dedupKey || '';
  if (!options.force && dedupKey) {
    const now = Date.now();
    const prev = _recentSpokenAlerts.get(dedupKey);
    if (prev && now - prev < ALERT_DEDUP_WINDOW_MS) {
      return false;
    }
    _recentSpokenAlerts.set(dedupKey, now);
  }

  chrome.storage.local.get([SETTINGS_KEY], (res) => {
    const settings = (res && res[SETTINGS_KEY]) || {};
    const rate = Number(settings.speechRate);
    const ttsOpts = {
      lang: settings.preferredLanguage || 'en-IN',
      rate: Number.isFinite(rate) ? Math.min(2.0, Math.max(0.5, rate)) : 1.0,
      enqueue: false,
    };
    if (settings.selectedVoice) {
      ttsOpts.voiceName = settings.selectedVoice;
    }
    try {
      chrome.tts.speak(text, ttsOpts);
    } catch (err) {
      console.warn('[kshemOS Guardian] chrome.tts.speak failed:', err);
    }
  });
  return true;
}

// 1. Synchronize DeclarativeNetRequest Rules from kshemOS Backend
async function syncDeclarativeRules() {
  let data = null;

  try {
    const res = await fetch(`${API_BASE}/rules`);
    if (res.ok) {
      data = await res.json();
    }
  } catch (err) {
    try {
      const resFallback = await fetch(`${FALLBACK_API_BASE}/rules`);
      if (resFallback.ok) {
        data = await resFallback.json();
      }
    } catch (fallbackErr) {
      console.warn('[kshemOS Guardian] Backend unreachable, retaining static ruleset.');
    }
  }

  if (data && data.rules) {
    _threatCache.activeRulesCount = data.total_rules;
    _threatCache.lastSyncTime = Date.now();
    _threatCache.threatDomains = data.active_threat_domains || [];

    // Dynamically update Chrome declarativeNetRequest rules
    try {
      const currentDynamicRules = await chrome.declarativeNetRequest.getDynamicRules();
      const removeRuleIds = currentDynamicRules.map((r) => r.id);

      await chrome.declarativeNetRequest.updateDynamicRules({
        removeRuleIds,
        addRules: data.rules,
      });

      console.log(`[kshemOS Guardian] Synced ${data.rules.length} dynamic blocking rules.`);
    } catch (dnrErr) {
      console.error('[kshemOS Guardian] Failed to update declarative rules:', dnrErr);
    }
  }

  // Save state to chrome storage
  try {
    await chrome.storage.local.set({
      threatCache: _threatCache,
      lastSync: Date.now(),
    });
  } catch {}

  return _threatCache;
}

// 2. Lifecycle Events
chrome.runtime.onInstalled.addListener(() => {
  console.log('[kshemOS Guardian] Extension installed.');
  syncDeclarativeRules();
});

chrome.runtime.onStartup.addListener(() => {
  syncDeclarativeRules();
});

// Periodic background sync every 30 minutes
if (chrome.alarms) {
  chrome.alarms.create('kshemos_threat_sync', { periodInMinutes: 30 });
  chrome.alarms.onAlarm.addListener((alarm) => {
    if (alarm.name === 'kshemos_threat_sync') {
      syncDeclarativeRules();
    }
  });
}

// 3. Message Dispatcher
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  const validation = extensionMessages.validateMessage(request);
  if (!validation.ok) {
    sendResponse(extensionMessages.createErrorResponse(validation));
    return false;
  }

  const { type, payload } = validation;

  if (type === extensionMessages.MESSAGE_TYPES.OPEN_KILLSWITCH) {
    const suspectDomain = payload.suspectDomain || '';
    const brand = payload.brand || '';
    const url = `${KILLSWITCH_FRONTEND_URL}${
      suspectDomain ? `&suspect_domain=${encodeURIComponent(suspectDomain)}` : ''
    }${brand ? `&brand=${encodeURIComponent(brand)}` : ''}`;

    chrome.tabs.create({ url }, (tab) => {
      sendResponse(extensionMessages.createResponse({ status: 'OPENED', tabId: tab.id }));
    });
    return true;
  }

  if (type === extensionMessages.MESSAGE_TYPES.CLOSE_CURRENT_TAB) {
    if (sender.tab && sender.tab.id) {
      chrome.tabs.remove(sender.tab.id);
    }
    sendResponse(extensionMessages.createResponse({ status: 'CLOSED' }));
    return true;
  }

  if (type === extensionMessages.MESSAGE_TYPES.SYNC_RULES) {
    syncDeclarativeRules().then((result) => {
      sendResponse(extensionMessages.createResponse({ status: 'SYNCED', data: result }));
    });
    return true;
  }

  if (type === extensionMessages.MESSAGE_TYPES.GET_STATUS) {
    chrome.storage.local.get(['threatCache'], (result) => {
      const cache = result.threatCache || _threatCache;
      sendResponse(extensionMessages.createResponse({ status: 'OK', data: cache }));
    });
    return true;
  }

  if (type === extensionMessages.MESSAGE_TYPES.PHISHING_PORTAL_DETECTED) {
    console.warn('[kshemOS Guardian Alert] Phishing portal detected:', payload.data);
    const tabId = sender.tab?.id;
    if (tabId !== undefined) {
      _tabThreats[tabId] = {
        ...payload.data,
        detectedAt: Date.now(),
      };
    }
    // Optionally create badge or notification
    if (chrome.action && chrome.action.setBadgeText) {
      chrome.action.setBadgeText({ text: '!', tabId });
      chrome.action.setBadgeBackgroundColor({ color: '#ef4444', tabId });
    }

    // Auto-read critical warning only when Voice Mode & Auto-Read are explicitly enabled
    chrome.storage.local.get([SETTINGS_KEY], (res) => {
      const settings = (res && res[SETTINGS_KEY]) || {};
      if (settings.voiceModeEnabled === true && settings.autoReadCriticalWarnings !== false) {
        const msg = formatBackgroundThreatMessage(payload.data);
        const host = payload.data.hostname;
        speakWithChromeTts(msg, { dedupKey: `phish:${host}` });
      }
    });

    sendResponse(extensionMessages.createResponse({ status: 'ACKNOWLEDGED' }));
    return true;
  }

  if (type === extensionMessages.MESSAGE_TYPES.GET_TAB_THREAT_STATE) {
    const tabId = payload.tabId;
    chrome.storage.local.get(['threatCache'], (result) => {
      const cache = result.threatCache || _threatCache;
      sendResponse(extensionMessages.createResponse({
        status: 'OK',
        cache,
        tabThreat: tabId !== undefined ? _tabThreats[tabId] || null : null,
      }));
    });
    return true;
  }

  if (type === extensionMessages.MESSAGE_TYPES.SPEAK_SECURITY_ALERT) {
    const msg = payload.text || formatBackgroundThreatMessage(payload.data || {});
    const spoken = speakWithChromeTts(msg, {
      force: Boolean(payload.force),
      dedupKey: payload.dedupKey || '',
    });
    sendResponse(extensionMessages.createResponse({ status: spoken ? 'SPEAKING' : 'UNAVAILABLE' }));
    return true;
  }

  if (type === extensionMessages.MESSAGE_TYPES.STOP_SECURITY_ALERT) {
    if (chrome.tts && typeof chrome.tts.stop === 'function') {
      try {
        chrome.tts.stop();
      } catch {}
    }
    sendResponse(extensionMessages.createResponse({ status: 'STOPPED' }));
    return true;
  }

  sendResponse(extensionMessages.createErrorResponse({ code: 'UNKNOWN_TYPE' }));
  return false;
});

if (chrome.tabs && chrome.tabs.onRemoved) {
  chrome.tabs.onRemoved.addListener((tabId) => {
    delete _tabThreats[tabId];
  });
}

if (chrome.tabs && chrome.tabs.onUpdated) {
  chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
    if (changeInfo.url) {
      delete _tabThreats[tabId];
      if (chrome.action && chrome.action.setBadgeText) {
        chrome.action.setBadgeText({ text: '', tabId });
      }
    }
  });
}
