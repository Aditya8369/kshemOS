# kshemOS Citizen Digital Safety Guardian Browser Extension

A Manifest V3 browser extension providing real-time client-side protection against fake bank portals, credential harvesters, and Aadhaar OTP phishing. Backed by kshemOS's live Takedown Database and Regional Threat Mesh.

## Key Features

1. **Manifest V3 Dynamic Blocking**:
   - `declarativeNetRequest` rules compiled dynamically from kshemOS's active takedown database and regional threat mesh (`/api/extension/rules`).
   - Automatically drops connections to known phishing domains before network requests leave the browser.

2. **DOM Heuristic Shield**:
   - Analyzes DOM input fields in real time for sensitive Indian banking patterns:
     - ATM / Debit Card PINs
     - Card CVV / CVC numbers
     - NetBanking login & transaction passwords
     - Aadhaar / UIDAI OTP verification fields
   - If detected on an unauthorized, non-bank domain, triggers an immediate high-visibility red takeover screen: **"Warning: Fake Bank Portal Detected by kshemOS"**.

3. **Emergency Kill-Switch Bridge**:
   - Dedicated toolbar button that links directly to the local `EmergencyKillSwitchView.jsx` (`http://localhost:5173/?view=emergency-killswitch`) to freeze cards and lock Aadhaar biometrics if the user suspects they were deceived.
   - Pre-fills the suspect domain and impersonated brand into the mitigation receipt context.

## Runtime Message Contract

Messages exchanged between the background worker, popup, and content script use
the versioned envelope
`{ "protocolVersion": 1, "type": "...", "payload": {} }`. Receivers validate
the complete envelope and payload before performing an action. Unknown message
types, malformed payloads, and unsupported protocol versions return an `ERROR`
response; an unsupported-version response includes `supportedVersion`.
Increment `protocolVersion` when changing the envelope or payload contract.

| Type | Payload |
| --- | --- |
| `OPEN_KILLSWITCH` | Optional `suspectDomain` (string, max 253 characters) and `brand` (string, max 100 characters) |
| `CLOSE_CURRENT_TAB`, `SYNC_RULES`, `GET_STATUS`, `STOP_SECURITY_ALERT`, `GET_PAGE_SECURITY_STATE` | Empty object |
| `PHISHING_PORTAL_DETECTED` | `data` with `hostname`, HTTP(S) `url`, one to 20 `detectedRisks`, and optional `impersonatedBrand` |
| `GET_TAB_THREAT_STATE` | Non-negative integer `tabId` |
| `SPEAK_SECURITY_ALERT` | Non-empty `text`, or `data` in the threat-data shape; optional boolean `force` and string `dedupKey` |

Successful replies use `{ "protocolVersion": 1, "type": "RESPONSE", "payload": {} }`.

## Installation Instructions

1. Open Google Chrome, Microsoft Edge, or Brave Browser.
2. Navigate to `chrome://extensions` (or `edge://extensions`).
3. Enable **Developer Mode** using the toggle switch in the top-right corner.
4. Click **Load unpacked**.
5. Select the `kshemOS/frontend-extension` directory.
6. The extension is now active and monitoring all browser tabs for fraudulent banking portals.

## Voice-First Accessibility Mode

An optional accessibility mode for users with visual impairments, motor difficulties, or anyone who prefers spoken security notifications and voice commands.

### Setup & Preferences

- Open the extension popup and toggle **Voice-First Accessibility** (`OFF` by default).
- Expand **Voice & Language Settings** to choose:
  - **Speech Voice**: Dynamically populated from your browser/OS voices (falls back to system default if unavailable).
  - **Speech Rate**: Adjustable from `0.5x` to `2.0x`.
  - **Preferred Language**: Supported regional & English BCP-47 locales (`en-IN`, `en-US`, `en-GB`, `hi-IN`, `ta-IN`, `te-IN`, `bn-IN`, `mr-IN`).
  - **Auto-read critical warnings**: When enabled alongside Voice Mode, phishing takeover alerts are automatically read aloud.
- All key actions also have 1-click/keyboard **manual alternatives** (`Check Website`, `Read Warning`, `Explain Threat`, `Safety Help`) and playback controls (`Read`, `Repeat`, `Pause`/`Resume`, `Stop`).

### Supported Voice Commands

Click **Listen for Command** to start a single-shot recognition session:

- `"Check this website"` — Inspects the active tab and reads its actual protection verdict.
- `"Read the security warning"` — Reads the active phishing warning and safety steps aloud.
- `"Explain this threat"` — Explains why the current site was flagged (or its monitoring status).
- `"What is my protection status?"` — Announces loaded blocking rules and active tab status.
- `"Open safety help"` — Reads emergency instructions (`1930`, `*99*99*1#`) and available commands.
- `"Repeat that"` — Repeats the last spoken notification.
- `"Stop speaking"` — Stops speech output immediately.
- `"Turn on voice mode"` / `"Turn off voice mode"` — Toggles Voice Mode.

> **Note:** Sensitive actions (such as the Emergency Kill-Switch or closing a tab) are intentionally **never** triggered by voice commands and always require manual confirmation.

### Permissions

- `"tts"` added to `manifest.json` so `chrome.tts` can read critical security warnings aloud (with automatic fallback to `window.speechSynthesis`).
- Microphone access uses the browser's standard Web Speech API prompt only when you explicitly click **Listen for Command**.

### Privacy & Microphone Behavior

- Voice Mode is **OFF by default**.
- There is **no** continuous background microphone listening.
- kshemOS **never** records, stores, or transmits raw audio to its backend.
- Browser speech recognition (`SpeechRecognition` / `webkitSpeechRecognition`) may send audio to your browser vendor's online speech-recognition service for transcription.

### Browser Compatibility

- **Google Chrome & Microsoft Edge**: Full support for `chrome.tts`, `SpeechRecognition` / `webkitSpeechRecognition`, and keyboard/screen-reader navigation.
- **Unsupported environments / Denied microphone**: The extension continues protecting all tabs normally, displays clear permission/support status, and provides full manual & keyboard alternatives.

### Running Automated Extension Tests

```bash
node --test frontend-extension/tests/message-contract.test.js frontend-extension/tests/voice-accessibility.test.js
```

The permission contract test compares `manifest.json` with its reviewed baseline
and reports added or removed API permissions and host patterns. Update the
baseline in the test only when a manifest permission change is intentional.

```bash
node --test frontend-extension/tests/permission-contract.test.mjs
```
