import { loadSettings } from './accessibility/accessibility-settings.js';
import {
  createSpeechController,
  formatThreatWarning,
  SPEECH_PRIORITY,
} from './accessibility/speech-output.js';
import { announceToScreenReader } from './accessibility/keyboard-navigation.js';

document.addEventListener('DOMContentLoaded', async () => {
  const readBtn = document.getElementById('btn-read-warning');
  const stopBtn = document.getElementById('btn-stop-warning');
  const liveEl = document.getElementById('sr-status');

  const speech = createSpeechController();
  const settings = await loadSettings();
  speech.updateSettings(settings);

  const params = new URLSearchParams(window.location.search);
  const blockedHost = params.get('domain') || '';

  const warningText = formatThreatWarning({
    hostname: blockedHost,
    isBlockedRule: true,
  });

  speech.onStateChange((state) => {
    if (readBtn) {
      readBtn.disabled = !state.supported;
    }
    if (stopBtn) {
      stopBtn.disabled = state.status === 'idle';
    }
  });

  if (readBtn) {
    readBtn.addEventListener('click', () => {
      const ok = speech.speak(warningText, {
        priority: SPEECH_PRIORITY.CRITICAL,
        force: true,
      });
      announceToScreenReader(
        liveEl,
        ok ? 'Reading security warning aloud.' : 'Speech output is unavailable in this browser.',
        'polite'
      );
    });
  }

  if (stopBtn) {
    stopBtn.addEventListener('click', () => {
      speech.stop();
      announceToScreenReader(liveEl, 'Stopped reading security warning.', 'polite');
    });
  }

  if (settings.voiceModeEnabled && settings.autoReadCriticalWarnings) {
    speech.speak(warningText, {
      priority: SPEECH_PRIORITY.CRITICAL,
      key: `takeover:${blockedHost || 'blocked'}`,
    });
  }
});
