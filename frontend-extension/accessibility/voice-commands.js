/**
 * kshemOS Citizen Digital Safety Guardian - Voice Command Module
 *
 * Explicit, privacy-first voice command recognition using the browser's
 * SpeechRecognition API and deterministic predefined phrase matching.
 * Never listens continuously in the background and never executes sensitive
 * actions from ambiguous voice input.
 */

export const VOICE_COMMANDS = Object.freeze({
  CHECK_WEBSITE: 'CHECK_WEBSITE',
  READ_WARNING: 'READ_WARNING',
  EXPLAIN_THREAT: 'EXPLAIN_THREAT',
  PROTECTION_STATUS: 'PROTECTION_STATUS',
  OPEN_SAFETY_HELP: 'OPEN_SAFETY_HELP',
  REPEAT: 'REPEAT',
  STOP_SPEAKING: 'STOP_SPEAKING',
  VOICE_MODE_ON: 'VOICE_MODE_ON',
  VOICE_MODE_OFF: 'VOICE_MODE_OFF',
});

export const MICROPHONE_PRIVACY_NOTICE =
  'Microphone access only starts when you click Listen. kshemOS never records, stores, or sends audio to its backend. Note: your browser may use an online speech-recognition service to transcribe your command.';

const COMMAND_PHRASES = [
  {
    id: VOICE_COMMANDS.CHECK_WEBSITE,
    label: 'Check this website',
    phrases: [
      'check this website',
      'check website',
      'check this site',
      'check this page',
      'scan this website',
      'scan website',
      'scan this page',
      'is this website safe',
      'is this site safe',
    ],
  },
  {
    id: VOICE_COMMANDS.READ_WARNING,
    label: 'Read the security warning',
    phrases: [
      'read the security warning',
      'read security warning',
      'read the warning',
      'read warning',
      'read alert',
    ],
  },
  {
    id: VOICE_COMMANDS.EXPLAIN_THREAT,
    label: 'Explain this threat',
    phrases: [
      'explain this threat',
      'explain threat',
      'explain the threat',
      'why was this flagged',
      'why is this flagged',
      'why is this dangerous',
    ],
  },
  {
    id: VOICE_COMMANDS.PROTECTION_STATUS,
    label: 'What is my protection status',
    phrases: [
      'what is my protection status',
      'protection status',
      'my protection status',
      'check protection status',
      'am i protected',
    ],
  },
  {
    id: VOICE_COMMANDS.OPEN_SAFETY_HELP,
    label: 'Open safety help',
    phrases: [
      'open safety help',
      'safety help',
      'open help',
      'emergency help',
      'what can i say',
    ],
  },
  {
    id: VOICE_COMMANDS.REPEAT,
    label: 'Repeat that',
    phrases: ['repeat that', 'repeat', 'say that again', 'say again'],
  },
  {
    id: VOICE_COMMANDS.STOP_SPEAKING,
    label: 'Stop speaking',
    phrases: ['stop speaking', 'stop talking', 'be quiet', 'silence', 'mute'],
  },
  {
    id: VOICE_COMMANDS.VOICE_MODE_ON,
    label: 'Turn on voice mode',
    phrases: ['turn on voice mode', 'enable voice mode', 'voice mode on', 'start voice mode'],
  },
  {
    id: VOICE_COMMANDS.VOICE_MODE_OFF,
    label: 'Turn off voice mode',
    phrases: ['turn off voice mode', 'disable voice mode', 'voice mode off', 'stop voice mode'],
  },
];

// Sensitive actions that must NEVER be triggered via voice input
const SENSITIVE_KEYWORDS = ['kill switch', 'killswitch', 'freeze card', 'lock aadhaar', 'close tab', 'delete'];

/**
 * Normalize recognized speech transcript for deterministic matching.
 * @param {string} text
 * @returns {string}
 */
export function normalizeTranscript(text) {
  if (typeof text !== 'string') return '';
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

/**
 * Match a normalized transcript against predefined safe commands.
 * @param {string} transcript
 * @param {number} [confidence=1]
 */
export function matchVoiceCommand(transcript, confidence = 1) {
  const normalized = normalizeTranscript(transcript);
  if (!normalized) {
    return {
      matched: false,
      reason: 'empty',
      transcript: '',
      message: 'No speech was detected. Please try again or use the buttons below.',
    };
  }

  // Guard against ambiguous or sensitive-action phrases
  if (SENSITIVE_KEYWORDS.some((kw) => normalized.includes(kw))) {
    return {
      matched: false,
      reason: 'sensitive_requires_manual',
      transcript: normalized,
      message:
        'For your safety, sensitive actions like Emergency Kill-Switch or closing tabs require manual button confirmation.',
    };
  }

  if (typeof confidence === 'number' && confidence > 0 && confidence < 0.35) {
    return {
      matched: false,
      reason: 'ambiguous',
      transcript: normalized,
      message: `Heard "${normalized}", but confidence was too low. Please repeat clearly or use a manual button.`,
    };
  }

  // Exact match first
  for (const cmd of COMMAND_PHRASES) {
    if (cmd.phrases.includes(normalized)) {
      return {
        matched: true,
        command: cmd.id,
        label: cmd.label,
        transcript: normalized,
      };
    }
  }

  // Bounded substring match: ensure only ONE command matches to avoid ambiguity
  const candidates = COMMAND_PHRASES.filter((cmd) =>
    cmd.phrases.some((phrase) => normalized.includes(phrase))
  );

  if (candidates.length === 1) {
    return {
      matched: true,
      command: candidates[0].id,
      label: candidates[0].label,
      transcript: normalized,
    };
  }

  if (candidates.length > 1) {
    return {
      matched: false,
      reason: 'ambiguous',
      transcript: normalized,
      message: `Command "${normalized}" was ambiguous. Please say one clear command such as "Check this website" or "What is my protection status".`,
    };
  }

  return {
    matched: false,
    reason: 'unrecognized',
    transcript: normalized,
    message: `Unrecognized command: "${normalized}". Try "Check this website", "Read the security warning", or "Open safety help".`,
  };
}

/**
 * Query browser microphone permission status without triggering a prompt.
 * @param {object} [permissionsApi]
 * @returns {Promise<'granted'|'denied'|'prompt'|'unavailable'>}
 */
export async function getMicrophonePermissionStatus(
  permissionsApi = typeof navigator !== 'undefined' ? navigator.permissions : null
) {
  if (!permissionsApi || typeof permissionsApi.query !== 'function') {
    return 'unavailable';
  }
  try {
    const status = await permissionsApi.query({ name: 'microphone' });
    if (status && (status.state === 'granted' || status.state === 'denied' || status.state === 'prompt')) {
      return status.state;
    }
    return 'unavailable';
  } catch {
    return 'unavailable';
  }
}

/**
 * Create a voice command recognition session controller.
 */
export function createVoiceCommandController({
  SpeechRecognitionCtor = typeof window !== 'undefined'
    ? window.SpeechRecognition || window.webkitSpeechRecognition || null
    : null,
  onResult = () => {},
  onError = () => {},
  onStateChange = () => {},
} = {}) {
  let recognition = null;
  let listening = false;
  let language = 'en-IN';

  function isSupported() {
    return typeof SpeechRecognitionCtor === 'function';
  }

  function setListening(next) {
    listening = next;
    onStateChange({ listening, supported: isSupported() });
  }

  function setLanguage(lang) {
    if (typeof lang === 'string' && lang.trim()) {
      language = lang.trim();
    }
  }

  function mapRecognitionError(errorCode) {
    switch (errorCode) {
      case 'not-allowed':
      case 'service-not-allowed':
        return {
          code: 'permission-denied',
          message:
            'Microphone permission was denied. Enable microphone access in browser site settings or use the manual buttons below.',
        };
      case 'no-speech':
        return {
          code: 'no-speech',
          message: 'No speech was heard. Click Listen and speak clearly.',
        };
      case 'audio-capture':
        return {
          code: 'no-microphone',
          message: 'No microphone was found. Check your audio input device or use manual controls.',
        };
      case 'network':
        return {
          code: 'network',
          message:
            'Speech recognition service is unreachable right now. Use the manual buttons below.',
        };
      case 'aborted':
        return {
          code: 'aborted',
          message: 'Listening stopped.',
        };
      default:
        return {
          code: errorCode || 'unknown',
          message: 'Voice recognition encountered an error. Please use the manual buttons below.',
        };
    }
  }

  /**
   * Explicitly start a single-shot speech recognition session.
   */
  function startListening() {
    if (!isSupported()) {
      onError({
        code: 'unsupported',
        message:
          'Speech recognition is not supported in this browser. All features remain available via keyboard and buttons.',
      });
      return false;
    }

    if (listening) return true;

    try {
      recognition = new SpeechRecognitionCtor();
      recognition.lang = language;
      recognition.continuous = false;
      recognition.interimResults = false;
      recognition.maxAlternatives = 3;

      recognition.onstart = () => {
        setListening(true);
      };

      recognition.onresult = (event) => {
        const resultItem = event?.results?.[0]?.[0];
        const transcript = resultItem?.transcript || '';
        const confidence = typeof resultItem?.confidence === 'number' ? resultItem.confidence : 1;
        const match = matchVoiceCommand(transcript, confidence);
        onResult(match);
      };

      recognition.onerror = (event) => {
        const mapped = mapRecognitionError(event?.error);
        setListening(false);
        onError(mapped);
      };

      recognition.onend = () => {
        setListening(false);
      };

      setListening(true);
      recognition.start();
      return true;
    } catch {
      setListening(false);
      onError({
        code: 'start-failed',
        message: 'Could not start speech recognition. Please use the manual controls.',
      });
      return false;
    }
  }

  function stopListening() {
    if (recognition && typeof recognition.stop === 'function') {
      try {
        recognition.stop();
      } catch {
        // Ignore
      }
    }
    setListening(false);
  }

  return {
    isSupported,
    isListening: () => listening,
    setLanguage,
    startListening,
    stopListening,
  };
}
