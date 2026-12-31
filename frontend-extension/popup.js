/**
 * kshemOS Citizen Digital Safety Guardian - Popup Script
 */

import {
  SUPPORTED_LANGUAGES,
  loadSettings,
  saveSettings,
} from './accessibility/accessibility-settings.js';
import {
  SPEECH_PRIORITY,
  createSpeechController,
  formatProtectionStatus,
  formatSafetyHelp,
  formatThreatExplanation,
  formatThreatWarning,
} from './accessibility/speech-output.js';
import {
  MICROPHONE_PRIVACY_NOTICE,
  VOICE_COMMANDS,
  createVoiceCommandController,
  getMicrophonePermissionStatus,
} from './accessibility/voice-commands.js';
import {
  announceToScreenReader,
  bindEscapeHandler,
  wireAccessibleSwitch,
} from './accessibility/keyboard-navigation.js';

const extensionMessages = globalThis.KSHEMOS_EXTENSION_MESSAGES;

document.addEventListener('DOMContentLoaded', async () => {
  const currentDomainEl = document.getElementById('current-domain');
  const verdictEl = document.getElementById('tab-security-verdict');
  const ruleCountEl = document.getElementById('rule-count');
  const killswitchBtn = document.getElementById('btn-killswitch');
  const syncBtn = document.getElementById('btn-sync');

  // Accessibility UI elements
  const voiceToggleBtn = document.getElementById('btn-voice-toggle');
  const voiceToggleText = document.getElementById('voice-toggle-text');
  const micPermissionPill = document.getElementById('mic-permission-pill');
  const listenBtn = document.getElementById('btn-listen');
  const stopListenBtn = document.getElementById('btn-stop-listen');
  const feedbackEl = document.getElementById('voice-feedback');
  const srLiveRegion = document.getElementById('sr-live-region');

  const speakStatusBtn = document.getElementById('btn-speak-status');
  const repeatBtn = document.getElementById('btn-speech-repeat');
  const pauseBtn = document.getElementById('btn-speech-pause');
  const stopSpeechBtn = document.getElementById('btn-speech-stop');

  const cmdCheckBtn = document.getElementById('btn-cmd-check');
  const cmdWarningBtn = document.getElementById('btn-cmd-warning');
  const cmdExplainBtn = document.getElementById('btn-cmd-explain');
  const cmdHelpBtn = document.getElementById('btn-cmd-help');

  const voiceSelect = document.getElementById('select-voice');
  const rateRange = document.getElementById('range-rate');
  const rateValueEl = document.getElementById('rate-value');
  const langSelect = document.getElementById('select-language');
  const autoReadChk = document.getElementById('chk-auto-read');
  const privacyNoticeEl = document.getElementById('privacy-notice');

  let activeTabId = null;
  const securityState = {
    hostname: '',
    activeRulesCount: 10,
    verdict: 'MONITORED',
    isOfficialWhitelisted: false,
    matchedInDatabase: false,
    detectedRisks: [],
    impersonatedBrand: '',
  };

  if (privacyNoticeEl) {
    privacyNoticeEl.textContent = MICROPHONE_PRIVACY_NOTICE;
  }

  // Initialize Speech Output & Settings
  const speech = createSpeechController();
  let settings = await loadSettings();
  speech.updateSettings(settings);

  function setFeedback(message, variant = 'neutral') {
    if (!feedbackEl) return;
    feedbackEl.textContent = message;
    feedbackEl.className = `voice-feedback${variant !== 'neutral' ? ` ${variant}` : ''}`;
    announceToScreenReader(srLiveRegion, message, variant === 'error' ? 'assertive' : 'polite');
  }

  function applySettingsToUI(next) {
    settings = next;
    speech.updateSettings(next);
    voiceToggleBtn.setAttribute('aria-checked', String(next.voiceModeEnabled));
    voiceToggleText.textContent = next.voiceModeEnabled ? 'ON' : 'OFF';
    rateRange.value = String(next.speechRate);
    rateValueEl.textContent = `${next.speechRate.toFixed(1)}x`;
    langSelect.value = next.preferredLanguage;
    autoReadChk.checked = next.autoReadCriticalWarnings;
    voiceCmdController.setLanguage(next.preferredLanguage);
  }

  // Populate language dropdown
  SUPPORTED_LANGUAGES.forEach((lang) => {
    const opt = document.createElement('option');
    opt.value = lang.code;
    opt.textContent = lang.label;
    langSelect.appendChild(opt);
  });

  // Populate voices dynamically (never hardcoded)
  async function populateVoices() {
    const voices = await speech.getAvailableVoices();
    const currentSelection = settings.selectedVoice;
    voiceSelect.innerHTML = '';

    const defaultOpt = document.createElement('option');
    defaultOpt.value = '';
    defaultOpt.textContent = voices.length ? 'System Default Voice' : 'System Default (No extra voices found)';
    voiceSelect.appendChild(defaultOpt);

    voices.forEach((v) => {
      const opt = document.createElement('option');
      opt.value = v.name;
      opt.textContent = v.lang ? `${v.name} (${v.lang})` : v.name;
      voiceSelect.appendChild(opt);
    });

    const exists = voices.some((v) => v.name === currentSelection);
    voiceSelect.value = exists ? currentSelection : '';
  }

  // Update playback button states
  speech.onStateChange((state) => {
    speakStatusBtn.disabled = !state.supported;
    repeatBtn.disabled = !state.supported || !state.lastMessage;
    stopSpeechBtn.disabled = !state.supported || state.status === 'idle';
    pauseBtn.disabled = !state.supported || state.status === 'idle';
    pauseBtn.textContent = state.status === 'paused' ? '▶ Resume' : '⏸ Pause';
  });

  // Voice Command Controller
  const voiceCmdController = createVoiceCommandController({
    onResult: (match) => {
      if (!match.matched) {
        setFeedback(match.message, 'error');
        if (settings.voiceModeEnabled) {
          speech.speak(match.message, { priority: SPEECH_PRIORITY.HIGH, force: true });
        }
        return;
      }

      setFeedback(`Command recognized: "${match.label}"`, 'success');
      executeCommand(match.command);
    },
    onError: (err) => {
      refreshMicPermission();
      if (err.code !== 'aborted') {
        setFeedback(err.message, 'error');
      } else {
        setFeedback(err.message, 'neutral');
      }
    },
    onStateChange: ({ listening, supported }) => {
      listenBtn.disabled = !supported || listening;
      listenBtn.classList.toggle('listening', listening);
      listenBtn.textContent = listening ? '🎙️ Listening...' : '🎙️ Listen for Command';
      stopListenBtn.disabled = !listening;
      if (listening) {
        setFeedback('Listening... Speak a command or press Stop / Escape.', 'neutral');
      }
    },
  });

  applySettingsToUI(settings);
  await populateVoices();

  async function refreshMicPermission() {
    if (!voiceCmdController.isSupported()) {
      micPermissionPill.textContent = 'UNSUPPORTED';
      micPermissionPill.className = 'status-pill warning';
      listenBtn.disabled = true;
      return;
    }
    const perm = await getMicrophonePermissionStatus();
    if (perm === 'granted') {
      micPermissionPill.textContent = 'GRANTED';
      micPermissionPill.className = 'status-pill';
    } else if (perm === 'denied') {
      micPermissionPill.textContent = 'DENIED';
      micPermissionPill.className = 'status-pill danger';
    } else if (perm === 'prompt') {
      micPermissionPill.textContent = 'PROMPT';
      micPermissionPill.className = 'status-pill neutral';
    } else {
      micPermissionPill.textContent = 'READY';
      micPermissionPill.className = 'status-pill neutral';
    }
  }
  await refreshMicPermission();

  // Helper to speak and show feedback
  function speakAndShow(text, priority = SPEECH_PRIORITY.HIGH, key = '') {
    setFeedback(text, 'neutral');
    speech.speak(text, { priority, key, force: true });
  }

  // Execute a recognized or manual command
  async function executeCommand(commandId) {
    switch (commandId) {
      case VOICE_COMMANDS.CHECK_WEBSITE: {
        await inspectActiveTab();
        const msg = formatProtectionStatus(securityState);
        speakAndShow(msg, SPEECH_PRIORITY.HIGH);
        break;
      }
      case VOICE_COMMANDS.READ_WARNING: {
        if (securityState.verdict === 'PHISHING DETECTED') {
          const msg = formatThreatWarning({
            hostname: securityState.hostname,
            impersonatedBrand: securityState.impersonatedBrand,
            detectedRisks: securityState.detectedRisks,
            isBlockedRule: securityState.matchedInDatabase,
          });
          speakAndShow(msg, SPEECH_PRIORITY.CRITICAL);
        } else {
          const msg = `No active phishing warning on ${securityState.hostname || 'this tab'}. ${formatProtectionStatus(securityState)}`;
          speakAndShow(msg, SPEECH_PRIORITY.HIGH);
        }
        break;
      }
      case VOICE_COMMANDS.EXPLAIN_THREAT: {
        const msg = formatThreatExplanation(securityState);
        speakAndShow(msg, SPEECH_PRIORITY.HIGH);
        break;
      }
      case VOICE_COMMANDS.PROTECTION_STATUS: {
        const msg = formatProtectionStatus(securityState);
        speakAndShow(msg, SPEECH_PRIORITY.HIGH);
        break;
      }
      case VOICE_COMMANDS.OPEN_SAFETY_HELP: {
        const msg = formatSafetyHelp();
        speakAndShow(msg, SPEECH_PRIORITY.NORMAL);
        break;
      }
      case VOICE_COMMANDS.REPEAT: {
        if (!speech.repeat()) {
          const fallback = formatProtectionStatus(securityState);
          speakAndShow(fallback, SPEECH_PRIORITY.HIGH);
        }
        break;
      }
      case VOICE_COMMANDS.STOP_SPEAKING: {
        speech.stop();
        setFeedback('Speech stopped.', 'neutral');
        break;
      }
      case VOICE_COMMANDS.VOICE_MODE_ON: {
        const next = await saveSettings({ voiceModeEnabled: true });
        applySettingsToUI(next);
        speakAndShow('Voice Mode is now turned on.', SPEECH_PRIORITY.HIGH);
        break;
      }
      case VOICE_COMMANDS.VOICE_MODE_OFF: {
        const next = await saveSettings({ voiceModeEnabled: false });
        applySettingsToUI(next);
        speech.stop();
        setFeedback('Voice Mode is now turned off.', 'neutral');
        break;
      }
      default:
        break;
    }
  }

  // 1. Inspect Active Tab Domain & Real Security State
  async function inspectActiveTab() {
    try {
      const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      if (tabs && tabs[0]) {
        activeTabId = tabs[0].id;
        if (tabs[0].url) {
          try {
            const url = new URL(tabs[0].url);
            securityState.hostname = url.hostname.toLowerCase();
          } catch {
            securityState.hostname = '';
          }
        }
        currentDomainEl.innerText = securityState.hostname || 'Local Tab';

        // Query background threat cache + per-tab detected phishing
        const backgroundResponse = await new Promise((resolve) => {
          chrome.runtime.sendMessage(
            extensionMessages.createMessage(
              extensionMessages.MESSAGE_TYPES.GET_TAB_THREAT_STATE,
              { tabId: activeTabId },
            ),
            resolve,
          );
        });
        const parsedBackgroundResponse = extensionMessages.readResponse(backgroundResponse);
        const bgState = parsedBackgroundResponse.ok
          ? parsedBackgroundResponse.payload
          : null;

        if (bgState && bgState.cache) {
          securityState.activeRulesCount = bgState.cache.activeRulesCount || 10;
          ruleCountEl.innerText = `${securityState.activeRulesCount} Active`;
          securityState.matchedInDatabase = (bgState.cache.threatDomains || []).some((d) =>
            securityState.hostname.includes(d)
          );
        }

        if (bgState && bgState.tabThreat) {
          securityState.detectedRisks = bgState.tabThreat.detectedRisks || [];
          securityState.impersonatedBrand = bgState.tabThreat.impersonatedBrand || '';
        }

        // Query content script for real-time DOM scan & whitelist status
        if (activeTabId !== null) {
          const pageState = await new Promise((resolve) => {
            try {
              chrome.tabs.sendMessage(
                activeTabId,
                extensionMessages.createMessage(
                  extensionMessages.MESSAGE_TYPES.GET_PAGE_SECURITY_STATE,
                ),
                (res) => {
                  if (chrome.runtime.lastError) {
                    resolve(null);
                  } else {
                    const response = extensionMessages.readResponse(res);
                    resolve(response.ok ? response.payload : null);
                  }
                }
              );
            } catch {
              resolve(null);
            }
          });

          if (pageState) {
            securityState.isOfficialWhitelisted = Boolean(pageState.isWhitelisted);
            if (Array.isArray(pageState.detectedRisks) && pageState.detectedRisks.length > 0) {
              securityState.detectedRisks = pageState.detectedRisks;
            }
            if (pageState.impersonatedBrand) {
              securityState.impersonatedBrand = pageState.impersonatedBrand;
            }
          }
        }

        const isPhishing =
          securityState.matchedInDatabase || securityState.detectedRisks.length > 0;

        if (isPhishing) {
          securityState.verdict = 'PHISHING DETECTED';
          verdictEl.innerText = 'PHISHING DETECTED';
          verdictEl.className = 'status-pill danger';
          currentDomainEl.style.color = '#fca5a5';
        } else if (securityState.isOfficialWhitelisted) {
          securityState.verdict = 'SAFE_VERIFIED';
          verdictEl.innerText = 'SAFE / VERIFIED';
          verdictEl.className = 'status-pill';
          currentDomainEl.style.color = '#e2e8f0';
        } else {
          securityState.verdict = 'MONITORED';
          verdictEl.innerText = 'MONITORED';
          verdictEl.className = 'status-pill neutral';
          currentDomainEl.style.color = '#e2e8f0';
        }
      }
    } catch {
      currentDomainEl.innerText = 'Browser Navigation Active';
    }
  }

  await inspectActiveTab();

  // Auto-read critical warning on popup open ONLY if Voice Mode + Auto-Read are enabled
  if (
    settings.voiceModeEnabled &&
    settings.autoReadCriticalWarnings &&
    securityState.verdict === 'PHISHING DETECTED'
  ) {
    const warningMsg = formatThreatWarning({
      hostname: securityState.hostname,
      impersonatedBrand: securityState.impersonatedBrand,
      detectedRisks: securityState.detectedRisks,
      isBlockedRule: securityState.matchedInDatabase,
    });
    speech.speak(warningMsg, {
      priority: SPEECH_PRIORITY.CRITICAL,
      key: `popup-phish:${securityState.hostname}`,
    });
  }

  // 2. Emergency Kill-Switch Bridge Button
  killswitchBtn.addEventListener('click', () => {
    const url = `http://localhost:5173/?view=emergency-killswitch${
      securityState.hostname ? `&suspect_domain=${encodeURIComponent(securityState.hostname)}` : ''
    }`;
    chrome.tabs.create({ url });
  });

  // 3. Dynamic Ruleset Synchronization Button
  syncBtn.addEventListener('click', () => {
    syncBtn.innerText = 'Syncing...';
    chrome.runtime.sendMessage(
      extensionMessages.createMessage(extensionMessages.MESSAGE_TYPES.SYNC_RULES),
      (res) => {
        const response = extensionMessages.readResponse(res);
        if (response.ok && response.payload.status === 'SYNCED' && response.payload.data) {
          syncBtn.innerText = '✓ Synced';
          securityState.activeRulesCount = response.payload.data.activeRulesCount;
          ruleCountEl.innerText = `${response.payload.data.activeRulesCount} Active`;
        } else {
          syncBtn.innerText = 'Sync failed';
        }
        setTimeout(() => {
          syncBtn.innerText = '🔄 Sync Mesh';
        }, 1500);
      },
    );
  });

  // 4. Wire Voice-First Accessibility Controls
  wireAccessibleSwitch(voiceToggleBtn, async (checked) => {
    const next = await saveSettings({ voiceModeEnabled: checked });
    applySettingsToUI(next);
    if (checked) {
      speakAndShow(
        'Voice Mode enabled. Press Listen for Command or use the manual accessibility buttons.',
        SPEECH_PRIORITY.HIGH
      );
    } else {
      speech.stop();
      setFeedback('Voice Mode disabled.', 'neutral');
    }
  });

  listenBtn.addEventListener('click', () => {
    voiceCmdController.startListening();
  });

  stopListenBtn.addEventListener('click', () => {
    voiceCmdController.stopListening();
  });

  bindEscapeHandler(document, () => {
    if (voiceCmdController.isListening()) {
      voiceCmdController.stopListening();
    } else {
      speech.stop();
    }
  });

  speakStatusBtn.addEventListener('click', () => executeCommand(VOICE_COMMANDS.PROTECTION_STATUS));
  repeatBtn.addEventListener('click', () => executeCommand(VOICE_COMMANDS.REPEAT));
  pauseBtn.addEventListener('click', () => {
    const state = speech.getState();
    if (state.status === 'paused') {
      speech.resume();
    } else {
      speech.pause();
    }
  });
  stopSpeechBtn.addEventListener('click', () => executeCommand(VOICE_COMMANDS.STOP_SPEAKING));

  cmdCheckBtn.addEventListener('click', () => executeCommand(VOICE_COMMANDS.CHECK_WEBSITE));
  cmdWarningBtn.addEventListener('click', () => executeCommand(VOICE_COMMANDS.READ_WARNING));
  cmdExplainBtn.addEventListener('click', () => executeCommand(VOICE_COMMANDS.EXPLAIN_THREAT));
  cmdHelpBtn.addEventListener('click', () => executeCommand(VOICE_COMMANDS.OPEN_SAFETY_HELP));

  // Settings change listeners
  voiceSelect.addEventListener('change', async () => {
    const next = await saveSettings({ selectedVoice: voiceSelect.value });
    applySettingsToUI(next);
  });

  rateRange.addEventListener('input', () => {
    rateValueEl.textContent = `${Number(rateRange.value).toFixed(1)}x`;
  });

  rateRange.addEventListener('change', async () => {
    const next = await saveSettings({ speechRate: Number(rateRange.value) });
    applySettingsToUI(next);
  });

  langSelect.addEventListener('change', async () => {
    const next = await saveSettings({ preferredLanguage: langSelect.value });
    applySettingsToUI(next);
  });

  autoReadChk.addEventListener('change', async () => {
    const next = await saveSettings({ autoReadCriticalWarnings: autoReadChk.checked });
    applySettingsToUI(next);
  });
});
