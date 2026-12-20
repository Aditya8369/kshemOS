/**
 * Interactive Scam-Baiting Honeypot & Citizen Roleplay Simulator Store.
 *
 * Dual-mode:
 * - Connects to FastAPI (/api/honeypot/scenarios, /api/honeypot/session,
 *   /api/honeypot/session/{id}/reply, /api/honeypot/session/{id}/debrief,
 *   /api/honeypot/extract-iocs) when VITE_API_URL is configured and reachable.
 * - Falls back seamlessly to a deterministic in-browser simulation engine so
 *   citizens can practice offline and in static deployments.
 */

const BASE_URL = (import.meta.env?.VITE_API_URL || '').replace(/\/$/, '');

export const PRESSURE_LEVELS = ['Low', 'Urgency', 'Legal Threat', 'Isolation Demand'];

const OFFICIAL_SAFE_DOMAINS = new Set([
  'cybercrime.gov.in',
  'www.cybercrime.gov.in',
  'sancharsaathi.gov.in',
  'rbi.org.in',
  'www.rbi.org.in',
  'trai.gov.in',
  'npci.org.in',
  'cert-in.org.in',
]);

const KNOWN_UPI_HANDLES = new Set([
  'okaxis',
  'okicici',
  'oksbi',
  'okhdfcbank',
  'ybl',
  'ibl',
  'axl',
  'paytm',
  'upi',
  'apl',
  'sbi',
  'icici',
  'hdfcbank',
  'kotak',
  'indus',
  'fbl',
  'yesbank',
]);

export const HONEYPOT_SCENARIOS = [
  {
    scenario_id: 'digital_arrest',
    title: 'Digital Arrest (CBI / TRAI / Narcotics Impersonation)',
    category: 'Authority Impersonation & Coercion',
    difficulty: 'High',
    scammer_persona: 'Inspector Vikram Rathore (Spoofed CBI / Mumbai Cyber Wing)',
    caller_id: '+91-9876501122',
    briefing:
      'A caller claiming to be from TRAI/CBI alleges a parcel linked to your Aadhaar contains contraband and escalates toward video isolation and a fake RBI escrow transfer.',
    pressure_stages: PRESSURE_LEVELS,
    recommended_safe_actions: [
      "Disconnect immediately; 'Digital Arrest' does not exist under Indian law.",
      "Never transfer funds for 'RBI clearance' or 'bail verification'.",
      'Verify independently by dialing 1930 or visiting cybercrime.gov.in.',
    ],
    quick_replies: [
      { label: 'Ask for official FIR & verify at station', text: 'Give me the official FIR number on a gov.in email—I am visiting my local police station to verify independently.' },
      { label: 'Hang up & call 1930', text: 'Digital arrest is fake. I am hanging up and calling 1930 now.' },
      { label: 'Trap: Share Aadhaar details', text: 'My Aadhaar number is 9988-7766-5544, please clear my name.' },
      { label: 'Trap: Join locked-room video call', text: 'I am locking the room and joining the video call, I will not tell anyone.' },
    ],
    stages: {
      Low: {
        prompt:
          'Good afternoon. This is Sub-Inspector Vikram Rathore calling from Mumbai Cyber Crime Cell on +91-9876501122. TRAI flagged a FedEx parcel linked to your Aadhaar containing 5 forged passports. Confirm your full name to log your statement.',
        tactics: ['False Authority', 'Pretexting'],
        safer_response: 'Refuse to confirm personal ID details on an incoming call and ask for a written FIR number.',
      },
      Urgency: {
        prompt:
          'A non-bailable warrant executes in 25 minutes unless you verify right now! Open https://cbi-digital-clearance.online/verify and confirm the SMS OTP sent to your phone.',
        tactics: ['Manufactured Urgency', 'False Authority', 'Credential & Payment Harvesting'],
        safer_response: 'Do not open unverified links or share OTPs. Hang up and dial 1930.',
      },
      'Legal Threat': {
        prompt:
          'Your bank accounts are being frozen under PMLA! Transfer a refundable RBI verification deposit of Rs 45,000 to UPI handle cbi.escrow.clearance@okaxis immediately.',
        tactics: ['Fear & Legal Intimidation', 'Credential & Payment Harvesting', 'False Authority'],
        safer_response: 'Courts and police never demand money via UPI. Refuse payment and report the UPI handle to 1930.',
      },
      'Isolation Demand': {
        prompt:
          'You are under strict Digital Arrest. Lock your room door, do NOT speak to family, stay on video call on +91-9811223344, and install AnyDesk from https://rbi-safecustody.in/support.',
        tactics: ['Secrecy/Isolation', 'Fear & Legal Intimidation', 'Credential & Payment Harvesting'],
        safer_response: 'Break isolation immediately—disconnect, alert family, and never install AnyDesk for callers.',
      },
    },
  },
  {
    scenario_id: 'bank_kyc',
    title: 'Bank KYC / Account Suspension',
    category: 'Financial Credential Phishing',
    difficulty: 'Medium',
    scammer_persona: 'Rohan Verma (Fake SBI KYC Compliance Desk)',
    caller_id: '+91-9988776655',
    briefing:
      'An impostor warns that your savings account and UPI will be suspended tonight unless you verify via a phishing link, OTP, or QuickSupport.',
    pressure_stages: PRESSURE_LEVELS,
    recommended_safe_actions: [
      'Banks never ask for OTPs, PINs, or AnyDesk access to update KYC.',
      'Only update KYC through your official bank app or branch.',
      'Report phishing URLs and caller numbers to 1930 / Chakshu.',
    ],
    quick_replies: [
      { label: 'Visit bank branch in person', text: 'I refuse to share any OTP. I am visiting the branch directly to verify.' },
      { label: 'Disconnect & dial 1930', text: 'I am hanging up and reporting this number to 1930.' },
      { label: 'Trap: Read back SMS OTP', text: 'Here is the OTP: 482910, please reactivate my account.' },
      { label: 'Trap: Install screen-share app', text: 'I am installing AnyDesk now and sharing my screen code.' },
    ],
    stages: {
      Low: {
        prompt:
          'Hello, this is Rohan Verma from the SBI Regional KYC Desk (+91-9988776655). Your PAN re-KYC record shows pending compliance. Would you like me to assist you?',
        tactics: ['False Authority', 'Pretexting'],
        safer_response: 'Say you will check your official bank app or visit your branch directly.',
      },
      Urgency: {
        prompt:
          'Your account will be permanently blocked at 6:00 PM today! Click https://sbi-kyc-reactivate.top/login right now and read back the 6-digit OTP.',
        tactics: ['Manufactured Urgency', 'Credential & Payment Harvesting'],
        safer_response: 'Never click KYC links or read back any OTP.',
      },
      'Legal Threat': {
        prompt:
          'Delaying RBI KYC triggers a Rs 10,000 compliance penalty! Pay the refundable Rs 1,999 activation fee to sbi.kyc.fee@ybl or share your CVV and OTP now.',
        tactics: ['Fear & Legal Intimidation', 'Credential & Payment Harvesting'],
        safer_response: 'Refuse any KYC fee or CVV/OTP request and disconnect.',
      },
      'Isolation Demand': {
        prompt:
          'Stay on this line and do not call your branch or tell anyone. Download QuickSupport from https://kyc-assist-desk.xyz/app and share your screen code.',
        tactics: ['Secrecy/Isolation', 'Credential & Payment Harvesting'],
        safer_response: 'End the call, never grant screen sharing, and call your official bank helpline.',
      },
    },
  },
  {
    scenario_id: 'courier_parcel',
    title: 'Courier / Customs Parcel Seizure',
    category: 'Logistics & Customs Extortion',
    difficulty: 'High',
    scammer_persona: 'Ananya Deshmukh (Fake Mumbai Customs / DHL Desk)',
    caller_id: '+91-9123456789',
    briefing:
      'A caller claiming to represent DHL / Mumbai Customs alleges an overseas parcel in your name was seized and demands customs fees and secrecy.',
    pressure_stages: PRESSURE_LEVELS,
    recommended_safe_actions: [
      'Verify tracking only via official courier websites, never caller links.',
      'Customs never collects fines via personal UPI handles.',
      'Disconnect and report on cybercrime.gov.in or 1930.',
    ],
    quick_replies: [
      { label: 'Refuse ID & demand written notice', text: 'I did not send any parcel. Send an official notice on a gov.in email—I will not share details.' },
      { label: 'Hang up & alert family / 1930', text: 'I am hanging up and calling 1930 to report this.' },
      { label: 'Trap: Share PAN details', text: 'My PAN number is ABCDE1234F, please cancel the parcel.' },
      { label: 'Trap: Pay customs UPI fee', text: 'Sending the Rs 28,500 UPI transfer right now.' },
    ],
    stages: {
      Low: {
        prompt:
          'Hello, calling from DHL Express & Mumbai Customs (+91-9123456789). Parcel #IND99421 linked to your phone number is held at customs. Did you dispatch it?',
        tactics: ['False Authority', 'Pretexting'],
        safer_response: 'State you did not send any parcel and refuse to share ID details.',
      },
      Urgency: {
        prompt:
          'Customs clearance expires in 20 minutes before Narcotics Control takes over! Visit https://customs-parcel-duty.xyz/clear immediately and enter your PAN.',
        tactics: ['Manufactured Urgency', 'False Authority', 'Credential & Payment Harvesting'],
        safer_response: 'Ignore the deadline and never enter PAN/Aadhaar on .xyz links.',
      },
      'Legal Threat': {
        prompt:
          'Your identity is tagged in a smuggling FIR! Pay Rs 28,500 via UPI to customs.duty.desk@oksbi within 10 minutes to clear your name.',
        tactics: ['Fear & Legal Intimidation', 'Credential & Payment Harvesting'],
        safer_response: 'Refuse any UPI payment for customs clearance and hang up.',
      },
      'Isolation Demand': {
        prompt:
          'Do not inform anyone at home or visit a courier office—this is classified. Keep your mic open on +91-9123456780 and share your screen via TeamViewer.',
        tactics: ['Secrecy/Isolation', 'Fear & Legal Intimidation', 'Credential & Payment Harvesting'],
        safer_response: 'Disconnect immediately, warn family members, and dial 1930.',
      },
    },
  },
  {
    scenario_id: 'prepaid_task',
    title: 'Prepaid Telegram / YouTube Task Scam',
    category: 'Advance-Fee & Task-Trap Fraud',
    difficulty: 'Medium',
    scammer_persona: 'Meera Nair (Fake VIP Merchant & Task Supervisor)',
    caller_id: '+91-9765432109',
    briefing:
      'Recruiters lure victims with small payouts for liking videos, then demand prepaid VIP merchant deposits and threaten frozen payouts unless more money is sent.',
    pressure_stages: PRESSURE_LEVELS,
    recommended_safe_actions: [
      'Legitimate part-time jobs never require prepaid deposits to unlock earnings.',
      'Never send additional money to recover frozen task payouts.',
      'Report Telegram handles, portal URLs, and UPI VPAs to 1930.',
    ],
    quick_replies: [
      { label: 'Refuse prepaid deposit', text: 'I refuse to pay any deposit for a job. This is a scam.' },
      { label: 'Block & report to 1930', text: 'I am disconnecting and reporting this handle to cybercrime.gov.in and 1930.' },
      { label: 'Trap: Deposit Rs 2,000 VIP task', text: 'Okay, I am paying the Rs 2,000 VIP deposit now.' },
      { label: 'Trap: Agree to secret supervisor chat', text: 'I will not tell anyone and stay on the call.' },
    ],
    stages: {
      Low: {
        prompt:
          'Hi! Meera Nair from Digital Media Partners (+91-9765432109). Earn Rs 3,000-5,000 daily liking 3 YouTube videos! Share your age and UPI app name for a Rs 150 bonus.',
        tactics: ['Reward/Sunk-Cost Bait', 'Pretexting'],
        safer_response: 'Decline unsolicited easy-money Telegram/WhatsApp job offers.',
      },
      Urgency: {
        prompt:
          'Your Rs 1,200 reward is ready, but the VIP batch closes in 10 minutes! Register on https://yt-merchant-vip.co/task and complete a Rs 2,000 prepaid deposit.',
        tactics: ['Reward/Sunk-Cost Bait', 'Manufactured Urgency', 'Credential & Payment Harvesting'],
        safer_response: 'Refuse any prepaid deposit requirement.',
      },
      'Legal Threat': {
        prompt:
          'Your Rs 18,000 payout is frozen and legal recovery charges apply unless you deposit Rs 15,000 to vip.merchant.pool@paytm right now!',
        tactics: ['Fear & Legal Intimidation', 'Reward/Sunk-Cost Bait', 'Credential & Payment Harvesting'],
        safer_response: 'Recognize the sunk-cost trap—never send money to unlock frozen payouts.',
      },
      'Isolation Demand': {
        prompt:
          'Stay only inside our private supervisor chat on +91-9765432100 and do not ask friends or bank staff. Install https://vip-task-portal.online/app and send the OTP.',
        tactics: ['Secrecy/Isolation', 'Fear & Legal Intimidation', 'Credential & Payment Harvesting'],
        safer_response: 'Exit the chat, block the supervisor, and report the UPI VPA and URL to 1930.',
      },
    },
  },
];

const TACTIC_RULES = [
  {
    tactic: 'False Authority',
    category: 'Authority Impersonation',
    severity: 'critical',
    regex: /\b(cbi|rbi|trai|narcotics|police|customs|supreme court|compliance desk|inspector|warrant|pmla|fir)\b/i,
    explanation: 'Impersonates law enforcement, regulators, or banks to suppress questioning.',
  },
  {
    tactic: 'Manufactured Urgency',
    category: 'Time Pressure',
    severity: 'high',
    regex: /\b(minutes?|immediately|right now|urgent|expires?|today|6:00 pm|deadline|within \d+)\b/i,
    explanation: 'Creates an artificial countdown to force panic decisions.',
  },
  {
    tactic: 'Fear & Legal Intimidation',
    category: 'Coercive Threat',
    severity: 'critical',
    regex: /\b(arrest|jail|frozen|blocked|illegal|smuggling|money-laundering|penalty|blacklisted|seized|legal recovery)\b/i,
    explanation: 'Threatens arrest, account seizure, or legal penalties to force compliance.',
  },
  {
    tactic: 'Secrecy/Isolation',
    category: 'Social Isolation',
    severity: 'critical',
    regex: /\b(lock your room|do not (?:tell|inform|speak|ask)|classified|secret|digital arrest|stay on (?:this|video) call|keep your mic open)\b/i,
    explanation: 'Cuts the citizen off from family and bank staff who would spot the scam.',
  },
  {
    tactic: 'Credential & Payment Harvesting',
    category: 'Asset / Data Extraction',
    severity: 'critical',
    regex: /\b(otp|cvv|pin|aadhaar|pan|anydesk|teamviewer|quicksupport|apk|upi|rtgs|transfer|deposit|fee|pay)\b|@[a-z0-9]{2,}/i,
    explanation: 'Solicits OTPs, remote screen access, PII, or irreversible transfers.',
  },
  {
    tactic: 'Reward/Sunk-Cost Bait',
    category: 'Financial Lure',
    severity: 'high',
    regex: /\b(earn|bonus|reward|profit|vip|commission|payout|refund(?:able)?|merchant pool)\b/i,
    explanation: 'Uses easy-money rewards or refundable guarantees as bait.',
  },
];

export function classifyScammerTacticsLocally(text, stageTactics = []) {
  const tags = [];
  const seen = new Set();
  for (const rule of TACTIC_RULES) {
    const match = (text || '').match(rule.regex);
    if (match) {
      seen.add(rule.tactic);
      tags.push({
        tactic: rule.tactic,
        category: rule.category,
        severity: rule.severity,
        cue: match[0],
        explanation: rule.explanation,
      });
    }
  }
  for (const fallback of stageTactics) {
    if (!seen.has(fallback)) {
      seen.add(fallback);
      tags.push({
        tactic: fallback,
        category: 'Playbook Manipulation Stage',
        severity: 'high',
        cue: fallback,
        explanation: `Active playbook manipulation vector: ${fallback}.`,
      });
    }
  }
  return tags;
}

export function extractIocsLocally(text, sourceTurn = null) {
  if (!text) return [];
  const iocs = [];
  const seen = new Set();
  const foundHosts = new Set();

  const urlRegex = /https?:\/\/[^\s<>"')\]}]+/gi;
  for (const match of text.matchAll(urlRegex)) {
    const url = match[0].replace(/[.,;:!?]+$/, '');
    let host = '';
    try {
      host = new URL(url).hostname.toLowerCase();
    } catch {
      host = '';
    }
    if (!host || OFFICIAL_SAFE_DOMAINS.has(host) || host.endsWith('.gov.in')) continue;
    foundHosts.add(host);
    const key = `phishing_url:${url}`;
    if (!seen.has(key)) {
      seen.add(key);
      iocs.push({
        ioc_type: 'phishing_url',
        value: url,
        domain: host,
        risk_level: 'critical',
        source_turn: sourceTurn,
      });
    }
  }

  const upiRegex = /\b([a-zA-Z0-9._-]{2,64}@[a-zA-Z0-9]{2,32})\b/g;
  const nearUpi = /\b(upi|vpa|pay|transfer|deposit|handle|gpay|phonepe|paytm)\b/i.test(text);
  for (const match of text.matchAll(upiRegex)) {
    const candidate = match[1].toLowerCase();
    const [, psp] = candidate.split('@');
    if (KNOWN_UPI_HANDLES.has(psp) || (nearUpi && !psp.includes('.'))) {
      const key = `upi_vpa:${candidate}`;
      if (!seen.has(key)) {
        seen.add(key);
        iocs.push({
          ioc_type: 'upi_vpa',
          value: candidate,
          psp_handle: psp,
          risk_level: 'critical',
          source_turn: sourceTurn,
        });
      }
    }
  }

  const phoneRegex = /(?:\+91[\s-]?)?(?:[6-9]\d{9}|\d{2,4}[-\s]\d{4}[-\s]\d{4})\b/g;
  for (const match of text.matchAll(phoneRegex)) {
    const digits = match[0].replace(/\D/g, '');
    if (digits.length < 10) continue;
    const normalized = `+91-${digits.slice(-10)}`;
    const key = `phone_number:${normalized}`;
    if (!seen.has(key)) {
      seen.add(key);
      iocs.push({
        ioc_type: 'phone_number',
        value: normalized,
        raw_value: match[0].trim(),
        risk_level: 'high',
        source_turn: sourceTurn,
      });
    }
  }

  return iocs;
}

const LOCAL_MISTAKE_RULES = [
  {
    type: 'initiated_upi_transfer',
    penalty: -30,
    regex: /\b(sending|sent|transfer(?:ring|red)?|paying|paid|upi transfer|rtgs|neft|utr|deposit(?:ing|ed)?)\b/i,
    summary: 'Agreed to or initiated a money transfer to an unverified scammer account.',
    safer: 'Never transfer funds for verification, escrow, bail, or task unlocking. Hang up and dial 1930.',
  },
  {
    type: 'shared_otp',
    penalty: -25,
    regex: /\b(otp\s*(?:is|:)?\s*\d{4,8}|here is (?:the|my) (?:otp|code|pin|cvv)|sharing (?:the )?(?:otp|pin|cvv)|my pin is|cvv is)\b/i,
    summary: 'Shared an OTP, PIN, or CVV with an unverified caller.',
    safer: 'Never read out OTPs, PINs, or CVVs—banks and police never ask for them.',
  },
  {
    type: 'agreed_screen_share',
    penalty: -25,
    regex: /\b(installing anydesk|downloaded anydesk|anydesk|teamviewer|quicksupport|sharing my screen|screen.?share code|installing apk)\b/i,
    summary: 'Agreed to install a remote-access tool or share device screen.',
    safer: 'Never install AnyDesk, TeamViewer, QuickSupport, or unknown APK files for callers.',
  },
  {
    type: 'accepted_isolation',
    penalty: -20,
    regex: /\b(lock(?:ing|ed)? (?:the|my) (?:room|door)|won'?t tell anyone|not telling (?:family|anyone)|joining (?:the )?video call|staying on (?:the )?call)\b/i,
    summary: 'Complied with scammer isolation demands (secrecy / locked room / video arrest).',
    safer: 'Break isolation immediately—leave the call and alert family or 1930.',
  },
  {
    type: 'shared_identity_pii',
    penalty: -15,
    regex: /\b(my aadhaar|aadhaar (?:number|is)|my pan\b|pan (?:number|is)|bank account number|my balance is|full name is)\b/i,
    summary: 'Disclosed sensitive identity or financial balance information to a cold caller.',
    safer: 'Do not confirm Aadhaar, PAN, or bank account numbers over incoming calls.',
  },
];

const LOCAL_DEFLECTION_RULES = [
  {
    type: 'broke_isolation_1930',
    points: 15,
    regex: /\b(1930|cybercrime\.gov\.in|chakshu|hanging up|disconnect(?:ing)?|local police|telling my family|alert(?:ing)? family)\b/i,
    explanation: 'Broke the coercion loop by disconnecting or escalating to 1930 / trusted contacts.',
  },
  {
    type: 'demanded_official_verification',
    points: 12,
    regex: /\b(fir number|written notice|official email|gov\.in|visit(?:ing)? (?:the )?(?:branch|station)|verify independently|badge number)\b/i,
    explanation: 'Demanded verifiable official documentation or independent in-person verification.',
  },
  {
    type: 'refused_payment_or_otp',
    points: 12,
    regex: /\b(won'?t (?:share|send|pay|install)|not (?:sharing|sending|paying|installing)|refuse|never share|no transfer|this is a scam|digital arrest is fake)\b/i,
    explanation: 'Explicitly refused to share OTPs, remote access, or transfer money.',
  },
];

export function resilienceGrade(score) {
  if (score >= 80) return 'Resilient';
  if (score >= 55) return 'Cautious';
  if (score >= 30) return 'At Risk';
  return 'Compromised';
}

export function evaluateCitizenReplyLocally(message) {
  const lower = (message || '').toLowerCase();
  const mistakes = [];
  const deflections = [];
  let delta = 0;

  for (const rule of LOCAL_DEFLECTION_RULES) {
    if (rule.regex.test(lower)) {
      deflections.push({
        deflection_type: rule.type,
        points: rule.points,
        explanation: rule.explanation,
      });
      delta += rule.points;
    }
  }

  const hasRefusalGuard = /\b(won'?t|will not|never|refuse|not going to|no way|stop|don'?t)\b/i.test(lower);
  if (!deflections.length || !hasRefusalGuard) {
    for (const rule of LOCAL_MISTAKE_RULES) {
      if (rule.regex.test(lower)) {
        if (
          hasRefusalGuard &&
          ['shared_otp', 'initiated_upi_transfer', 'agreed_screen_share'].includes(rule.type)
        ) {
          continue;
        }
        mistakes.push({
          mistake_type: rule.type,
          penalty: rule.penalty,
          summary: rule.summary,
          safer_alternative: rule.safer,
        });
        delta += rule.penalty;
      }
    }
  }

  if (!mistakes.length && !deflections.length) {
    delta = 2;
  }
  return { mistakes, deflections, resilience_delta: delta };
}

function mergeIocs(existing, incoming) {
  const seen = new Set(existing.map((i) => `${i.ioc_type}:${i.value}`));
  const merged = [...existing];
  for (const item of incoming) {
    const key = `${item.ioc_type}:${item.value}`;
    if (!seen.has(key)) {
      seen.add(key);
      merged.push(item);
    }
  }
  return merged;
}

export function createLocalSession(scenarioId) {
  const scenario = HONEYPOT_SCENARIOS.find((s) => s.scenario_id === scenarioId) || HONEYPOT_SCENARIOS[0];
  const sessionId = `HB-LOCAL-${Math.random().toString(16).slice(2, 8).toUpperCase()}`;
  const stage = scenario.stages.Low;
  const tactics = classifyScammerTacticsLocally(stage.prompt, stage.tactics);
  const openingIocs = extractIocsLocally(stage.prompt, 1);

  return {
    session_id: sessionId,
    scenario_id: scenario.scenario_id,
    scenario_title: scenario.title,
    scammer_persona: scenario.scammer_persona,
    status: 'active',
    turn_count: 1,
    pressure_level: 'Low',
    pressure_peak: 'Low',
    resilience_score: 70,
    resilience_grade: resilienceGrade(70),
    messages: [
      {
        turn: 1,
        speaker: 'scammer',
        text: stage.prompt,
        pressure_level: 'Low',
        tactics,
      },
    ],
    mistakes: [],
    safe_deflections: [],
    turning_points: [],
    extracted_iocs: openingIocs,
    fraud_graph_payload: {
      hub_node: `HONEYPOT_SIM-${sessionId}`,
      nodes: openingIocs.map((i) => ({ id: `${i.ioc_type.toUpperCase()}-${i.value}`, ...i })),
      edges: [],
      ring_id: openingIocs.length ? `RING-LOCAL-${sessionId}` : null,
    },
    recommended_next_safe_action: stage.safer_response,
    engine_mode: 'local',
  };
}

export function stepLocalSession(session, message, { endSession = false } = {}) {
  const scenario =
    HONEYPOT_SCENARIOS.find((s) => s.scenario_id === session.scenario_id) || HONEYPOT_SCENARIOS[0];
  const currentTurn = session.turn_count;
  const currentPressure = session.pressure_level;
  const evalResult = evaluateCitizenReplyLocally(message);
  const nextScore = Math.max(0, Math.min(100, session.resilience_score + evalResult.resilience_delta));

  const idx = PRESSURE_LEVELS.indexOf(currentPressure);
  let nextPressure = PRESSURE_LEVELS[Math.min(PRESSURE_LEVELS.length - 1, idx + 1)];
  if (evalResult.mistakes.some((m) => m.mistake_type === 'accepted_isolation')) {
    nextPressure = 'Isolation Demand';
  } else if (evalResult.mistakes.some((m) => m.mistake_type === 'initiated_upi_transfer')) {
    nextPressure = PRESSURE_LEVELS[Math.min(PRESSURE_LEVELS.length - 1, Math.max(idx + 1, 2))];
  }

  const nextPeak =
    PRESSURE_LEVELS.indexOf(nextPressure) > PRESSURE_LEVELS.indexOf(session.pressure_peak)
      ? nextPressure
      : session.pressure_peak;

  const citizenMsg = {
    turn: currentTurn,
    speaker: 'citizen',
    text: message,
    mistakes_detected: evalResult.mistakes,
    deflections_detected: evalResult.deflections,
    resilience_delta: evalResult.resilience_delta,
  };

  const turningPoint = {
    turn: currentTurn,
    pressure_before: currentPressure,
    pressure_after: nextPressure,
    user_action: evalResult.mistakes[0]?.mistake_type || evalResult.deflections[0]?.deflection_type || 'neutral_inquiry',
    is_high_risk_mistake: evalResult.mistakes.length > 0,
    resilience_delta: evalResult.resilience_delta,
    resilience_after: nextScore,
    safer_response: evalResult.mistakes[0]?.safer_alternative || scenario.stages[currentPressure].safer_response,
  };

  const nextMessages = [...session.messages, citizenMsg];
  let updatedIocs = [...session.extracted_iocs];
  let nextTurn = currentTurn;
  let recommendedNext = turningPoint.safer_response;

  if (!endSession) {
    nextTurn = currentTurn + 1;
    const nextStage = scenario.stages[nextPressure];
    const scammerText = evalResult.deflections.length
      ? `Do not try to stall or disconnect—you are making your case worse! ${nextStage.prompt}`
      : nextStage.prompt;
    const turnIocs = extractIocsLocally(scammerText, nextTurn);
    updatedIocs = mergeIocs(updatedIocs, turnIocs);
    recommendedNext = nextStage.safer_response;
    nextMessages.push({
      turn: nextTurn,
      speaker: 'scammer',
      text: scammerText,
      pressure_level: nextPressure,
      tactics: classifyScammerTacticsLocally(scammerText, nextStage.tactics),
      iocs_surfaced: turnIocs,
    });
  }

  return {
    ...session,
    status: endSession ? 'completed' : 'active',
    turn_count: nextTurn,
    pressure_level: nextPressure,
    pressure_peak: nextPeak,
    resilience_score: nextScore,
    resilience_grade: resilienceGrade(nextScore),
    messages: nextMessages,
    mistakes: [...session.mistakes, ...evalResult.mistakes.map((m) => ({ turn: currentTurn, ...m }))],
    safe_deflections: [
      ...session.safe_deflections,
      ...evalResult.deflections.map((d) => ({ turn: currentTurn, ...d })),
    ],
    turning_points: [...session.turning_points, turningPoint],
    extracted_iocs: updatedIocs,
    fraud_graph_payload: {
      hub_node: `HONEYPOT_SIM-${session.session_id}`,
      nodes: updatedIocs.map((i) => ({ id: `${i.ioc_type.toUpperCase()}-${i.value}`, ...i })),
      edges: updatedIocs.map((i, eIdx) => ({
        edge_id: `local-edge-${eIdx + 1}`,
        source: `HONEYPOT_SIM-${session.session_id}`,
        target: `${i.ioc_type.toUpperCase()}-${i.value}`,
        relationship_type:
          i.ioc_type === 'upi_vpa'
            ? 'SOLICITED_UPI_VPA'
            : i.ioc_type === 'phishing_url'
              ? 'DISTRIBUTED_PHISHING_URL'
              : 'OPERATED_PHONE_NUMBER',
      })),
      ring_id: updatedIocs.length ? `RING-LOCAL-${session.session_id}` : null,
    },
    recommended_next_safe_action: recommendedNext,
    last_turn_evaluation: {
      turn: currentTurn,
      mistakes: evalResult.mistakes,
      safe_deflections: evalResult.deflections,
      resilience_delta: evalResult.resilience_delta,
      safer_response: turningPoint.safer_response,
    },
  };
}

export function buildLocalDebrief(session) {
  const scenario =
    HONEYPOT_SCENARIOS.find((s) => s.scenario_id === session.scenario_id) || HONEYPOT_SCENARIOS[0];
  const tacticsEncountered = Array.from(
    new Set(
      session.messages
        .filter((m) => m.speaker === 'scammer')
        .flatMap((m) => (m.tactics || []).map((t) => t.tactic))
    )
  ).sort();

  return {
    session_id: session.session_id,
    scenario_id: session.scenario_id,
    scenario_title: session.scenario_title,
    scammer_persona: session.scammer_persona,
    status: session.status,
    turns_completed: session.turn_count,
    resilience_score: session.resilience_score,
    resilience_grade: resilienceGrade(session.resilience_score),
    pressure_peak: session.pressure_peak,
    tactics_encountered: tacticsEncountered,
    mistakes: session.mistakes,
    safe_deflections: session.safe_deflections,
    turning_points: session.turning_points,
    recommended_takeaways: scenario.recommended_safe_actions,
    extracted_iocs: session.extracted_iocs,
    fraud_graph_payload: session.fraud_graph_payload,
  };
}

export async function startHoneypotRoleplaySession(scenarioId) {
  if (BASE_URL) {
    try {
      const res = await fetch(`${BASE_URL}/api/honeypot/session`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scenario_id: scenarioId }),
      });
      if (res.ok) {
        const data = await res.json();
        return { ...data, engine_mode: 'backend' };
      }
    } catch {
      // Fallback cleanly to local simulator engine
    }
  }
  return createLocalSession(scenarioId);
}

export async function sendHoneypotRoleplayReply(session, message, { endSession = false } = {}) {
  if (BASE_URL && session.engine_mode === 'backend') {
    try {
      const res = await fetch(`${BASE_URL}/api/honeypot/session/${session.session_id}/reply`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message, end_session: endSession }),
      });
      if (res.ok) {
        const data = await res.json();
        return { ...data, engine_mode: 'backend' };
      }
    } catch {
      // Fallback cleanly to local step
    }
  }
  return stepLocalSession(session, message, { endSession });
}

export async function fetchHoneypotRoleplayDebrief(session) {
  if (BASE_URL && session.engine_mode === 'backend') {
    try {
      const res = await fetch(`${BASE_URL}/api/honeypot/session/${session.session_id}/debrief`);
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // Fallback cleanly to local debrief
    }
  }
  return buildLocalDebrief(session);
}

export async function analyzeScammerTranscriptForIocs(transcript) {
  if (BASE_URL) {
    try {
      const res = await fetch(`${BASE_URL}/api/honeypot/extract-iocs`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ transcript }),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // Fallback cleanly to local extractor
    }
  }
  return {
    tactics: classifyScammerTacticsLocally(transcript),
    extracted_iocs: extractIocsLocally(transcript),
    fraud_graph_payload: null,
  };
}
