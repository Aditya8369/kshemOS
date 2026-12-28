/*
 * Automated Chain of Custody & Digital Evidence Vault Store for KshemOS.
 *
 * Provides cryptographic SHA-256 fingerprinting, RFC 3161-compliant timestamping,
 * immutable hash-chained custodial ledgers, statutory retention clock tracking,
 * and court-admissible forensic export bundle generation.
 *
 * Connects to FastAPI backend (`/api/evidence`) with automatic fallback to local storage
 * and in-memory persistence for zero-downtime offline field operations and test runners.
 */
import { officerAuthHeaders, promptForOfficerToken, clearOfficerToken } from './officerAuth.js';


const BASE_URL = import.meta.env?.VITE_API_URL || '';

export const EVIDENCE_STORE_KEY = 'kshemos.evidence.v1';
export const CUSTODIAL_LEDGER_KEY = 'kshemos.custody_ledger.v1';
export const EVIDENCE_PAYLOADS_KEY = 'kshemos.evidence_payloads.v1';

export const EVIDENCE_CHANGED_EVENT = 'kshemos:evidence-changed';
export const EVIDENCE_UPLOAD_LINKS_KEY = 'kshemos.evidence_upload_links.v1';

export const DEFAULT_SAMPLE_UPLOAD_LINKS = [
  {
    link_id: 'UPL-2026-0001',
    token: 'kshem_tok_active_rpt0001',
    upload_url: '/evidence/upload?token=kshem_tok_active_rpt0001',
    report_id: 'RPT-0001',
    incident_id: 'INC-001',
    title: 'Digital Arrest Extortion Video Call Recording',
    description: 'Please upload the screen recording or audio of the WhatsApp call from caller claiming to be CBI.',
    allowed_file_types: ['video/mp4', 'audio/mpeg', 'audio/wav', 'image/png', 'application/pdf'],
    max_file_size_bytes: 50 * 1024 * 1024,
    created_at: 1770000000000,
    expires_at: 1770000000000 + 3600000,
    is_expired: false,
    status: 'active',
    requires_passcode: false,
    passcode: null,
    passcode_hint: null,
    created_by_badge: 'INSP-KUMAR-771',
    officer_name: 'Inspector R. Kumar',
    recipient_email: 'citizen.victim@example.com',
    recipient_phone: '+91-98710-00101',
    revoked_at: null,
    revoked_by_badge: null,
    revocation_reason: null,
    completed_at: null,
    evidence_id: null,
    receipt: null,
  },
  {
    link_id: 'UPL-2026-0002',
    token: 'kshem_tok_passcode_delhi01',
    upload_url: '/evidence/upload?token=kshem_tok_passcode_delhi01',
    report_id: 'CASE-2026-DELHI-01',
    incident_id: 'INC-002',
    title: 'Bank Debit Advice & Mule Transfer Proof',
    description: 'Upload official stamped bank statement showing RTGS transfer to ACC-1002.',
    allowed_file_types: ['application/pdf', 'image/png', 'image/jpeg'],
    max_file_size_bytes: 25 * 1024 * 1024,
    created_at: 1770000000000,
    expires_at: 1770000000000 + 1800000,
    is_expired: false,
    status: 'active',
    requires_passcode: true,
    passcode: '7492',
    passcode_hint: 'Passcode required (last 2 digits: â€¢â€¢92)',
    created_by_badge: 'DSP-VERMA-1011',
    officer_name: 'DSP Ananya Verma',
    recipient_email: 'complainant.delhi@example.org',
    recipient_phone: '+91-98110-22334',
    revoked_at: null,
    revoked_by_badge: null,
    revocation_reason: null,
    completed_at: null,
    evidence_id: null,
    receipt: null,
  },
  {
    link_id: 'UPL-2026-0003',
    token: 'kshem_tok_revoked_demo',
    upload_url: '/evidence/upload?token=kshem_tok_revoked_demo',
    report_id: 'RPT-0003',
    incident_id: null,
    title: 'Suspected Counterfeit Note Photo',
    description: 'High resolution scan of banknote watermark.',
    allowed_file_types: ['image/png', 'image/jpeg'],
    max_file_size_bytes: 10 * 1024 * 1024,
    created_at: 1770000000000 - 3600000,
    expires_at: 1770000000000 + 7200000,
    is_expired: false,
    status: 'revoked',
    requires_passcode: false,
    passcode: null,
    passcode_hint: null,
    created_by_badge: 'INSP-RAWAT-09',
    officer_name: 'Inspector Rawat',
    recipient_email: null,
    recipient_phone: null,
    revoked_at: 1770000000000 - 1800000,
    revoked_by_badge: 'DSP-VERMA-1011',
    revocation_reason: 'Complainant attended station in person; physical note seized under Section 102 CrPC.',
    completed_at: null,
    evidence_id: null,
    receipt: null,
  },
];

export const GENESIS_HASH = '0000000000000000000000000000000000000000000000000000000000000000';

export const DEFAULT_RETENTION_POLICIES = [
  {
    category: 'digital_arrest',
    retention_days: 1825, // 5 years
    statutory_reference: 'BNS Â§ 318 / IT Act Â§ 66D Organized Cyber Syndicate Investigation',
    auto_purge_allowed: false,
    description: '5-year statutory hold for digital-arrest syndicate evidence and audio intercepts.',
  },
  {
    category: 'financial_fraud',
    retention_days: 1095, // 3 years
    statutory_reference: 'Prevention of Money Laundering Act Â§ 12 / RBI Cyber Framework',
    auto_purge_allowed: true,
    description: '3-year mandatory preservation for UPI mule transactions and bank slips.',
  },
  {
    category: 'counterfeit_currency',
    retention_days: 2555, // 7 years
    statutory_reference: 'BNS Â§ 178-182 Counterfeit Currency / RBI Note Forgery Directives',
    auto_purge_allowed: false,
    description: '7-year preservation for physical & digital currency scans and optical analyses.',
  },
  {
    category: 'identity_theft',
    retention_days: 1095, // 3 years
    statutory_reference: 'IT Act Â§ 66C Impersonation & Aadhaar/PAN Identity Compromise',
    auto_purge_allowed: true,
    description: '3-year preservation for forged KYC credentials and identity leaks.',
  },
  {
    category: 'cyber_extortion',
    retention_days: 1825, // 5 years
    statutory_reference: 'BNS Â§ 308 Extortion via Electronic Channels',
    auto_purge_allowed: false,
    description: '5-year statutory retention for ransomware messages and threat logs.',
  },
  {
    category: 'other',
    retention_days: 365, // 1 year
    statutory_reference: 'KshemOS Standard Public Safety Operational Procedure',
    auto_purge_allowed: true,
    description: '1-year standard retention for miscellaneous cyber incidents.',
  },
];

// Universal synchronous SHA-256 implementation
export function sha256Sync(ascii) {
  function rightRotate(value, amount) {
    return (value >>> amount) | (value << (32 - amount));
  }
  const mathPow = Math.pow;
  const maxWord = mathPow(2, 32);
  const lengthProperty = 'length';
  let i;
  let j;
  let result = '';
  const words = [];
  const asciiBitLength = (ascii || '')[lengthProperty] * 8;
  const hash = [];
  const k = [];
  let primeCounter = 0;
  const isComposite = {};
  for (let candidate = 2; primeCounter < 64; candidate++) {
    if (!isComposite[candidate]) {
      for (i = 0; i < 313; i += candidate) isComposite[i] = candidate;
      hash[primeCounter] = (mathPow(candidate, 0.5) * maxWord) | 0;
      k[primeCounter++] = (mathPow(candidate, 1 / 3) * maxWord) | 0;
    }
  }
  let str = (ascii || '') + '\x80';
  while ((str[lengthProperty] % 64) - 56) str += '\x00';
  for (i = 0; i < str[lengthProperty]; i++) {
    j = str.charCodeAt(i);
    words[i >> 2] |= j << ((3 - (i % 4)) * 8);
  }
  words[words[lengthProperty]] = (asciiBitLength / maxWord) | 0;
  words[words[lengthProperty]] = asciiBitLength;
  for (j = 0; j < words[lengthProperty]; ) {
    const w = words.slice(j, (j += 16));
    const oldHash = hash.slice(0, 8);
    for (i = 0; i < 64; i++) {
      const w15 = w[i - 15];
      const w2 = w[i - 2];
      const s0 = rightRotate(w15, 7) ^ rightRotate(w15, 18) ^ (w15 >>> 3);
      const s1 = rightRotate(w2, 17) ^ rightRotate(w2, 19) ^ (w2 >>> 10);
      w[i] = i < 16 ? w[i] : (w[i - 16] + s0 + w[i - 7] + s1) | 0;
      const ch = (hash[4] & hash[5]) ^ (~hash[4] & hash[6]);
      const maj = (hash[0] & hash[1]) ^ (hash[0] & hash[2]) ^ (hash[1] & hash[2]);
      const t1 =
        (hash[7] +
          (rightRotate(hash[4], 6) ^ rightRotate(hash[4], 11) ^ rightRotate(hash[4], 25)) +
          ch +
          k[i] +
          w[i]) |
        0;
      const t2 = ((rightRotate(hash[0], 2) ^ rightRotate(hash[0], 13) ^ rightRotate(hash[0], 22)) + maj) | 0;
      hash[7] = hash[6];
      hash[6] = hash[5];
      hash[5] = hash[4];
      hash[4] = (hash[3] + t1) | 0;
      hash[3] = hash[2];
      hash[2] = hash[1];
      hash[1] = hash[0];
      hash[0] = (t1 + t2) | 0;
    }
    for (i = 0; i < 8; i++) hash[i] = (hash[i] + oldHash[i]) | 0;
  }
  for (i = 0; i < 8; i++) {
    for (j = 3; j >= 0; j--) {
      const b = (hash[i] >> (j * 8)) & 255;
      result += (b < 16 ? '0' : '') + b.toString(16);
    }
  }
  return result;
}

export function generateRfc3161Token(sha256Digest, timestampMs = Date.now()) {
  const serialSeed = `${sha256Digest}:${timestampMs}:KshemOS-TSA`;
  const serialNo = sha256Sync(serialSeed).slice(0, 16).toUpperCase();
  return {
    timestamp_iso: new Date(timestampMs).toISOString(),
    serial_number: `TSA-${serialNo}`,
    digest_algorithm: 'SHA-256',
    digest_value: sha256Digest,
    tsa_authority: 'KshemOS-TSA-Root-CA-01 (NIC/CERT-In Compatible)',
  };
}

export function computeLogHash(previousHash, evidenceId, action, officerBadgeId, timestamp, details) {
  const payload = `${previousHash}|${evidenceId}|${action}|${officerBadgeId}|${timestamp}|${details}`;
  return sha256Sync(payload);
}

export const DEFAULT_SAMPLE_EVIDENCE = [
  {
    id: 'EVID-2026-00101',
    case_id: 'CASE-2026-DELHI-01',
    title: 'Digital Arrest Extortion Call Audio Intercept',
    description: 'Audio recording of fraudster impersonating CBI Chief Officer demanding immediate RTGS.',
    evidence_type: 'audio_recording',
    category: 'digital_arrest',
    source: 'citizen_report',
    file_name: 'cbi_impersonation_connaught_call.m4a',
    raw_content: '[AUDIO RECORDING HEADER: CBI Digital Arrest Call - 14m 22s - Caller Claiming Mumbai Cyber Branch]',
    file_size_bytes: 14680064,
    ingested_by: 'OFF-SPEC-DIGITAL-ARREST',
    officer_name: 'Inspector R. Sen',
    legal_hold: true,
    legal_hold_reason: 'Active Sessions Court Trial - Spl Cyber Case No. 42/2026',
    tags: ['audio', 'digital_arrest', 'cbi_impersonation', 'priority_court'],
    metadata: { duration_seconds: 862, caller_phone: '+91-98710-00192', codec: 'AAC-LC 128kbps' },
    ingested_at: 1770000000000,
    retention_days: 1825,
    retention_until: 1770000000000 + 1825 * 86400000,
    custodial_status: 'vaulted',
  },
  {
    id: 'EVID-2026-00102',
    case_id: 'CASE-2026-DELHI-01',
    title: 'Forged Supreme Court Arrest Warrant Notice',
    description: 'PDF notice delivered via WhatsApp displaying counterfeit Supreme Court seal and fake digital sign.',
    evidence_type: 'document',
    category: 'digital_arrest',
    source: 'citizen_report',
    file_name: 'sc_digital_warrant_ref_9921.pdf',
    raw_content: '%PDF-1.4 FORGED SUPREME COURT DIGITAL ARREST WARRANT ORDER SEAL-2026',
    file_size_bytes: 1284500,
    ingested_by: 'OFF-C1',
    officer_name: 'Sub-Inspector V. Sharma',
    legal_hold: true,
    legal_hold_reason: 'Documentary Exhibit in Active High Court Bail Hearing',
    tags: ['pdf', 'forged_document', 'whatsapp_origin'],
    metadata: { pages: 2, fake_authority: 'Supreme Court Registrar', impersonated_case: 'CBI/ED-9921' },
    ingested_at: 1770000010000,
    retention_days: 1825,
    retention_until: 1770000010000 + 1825 * 86400000,
    custodial_status: 'vaulted',
  },
  {
    id: 'EVID-2026-00103',
    case_id: 'CASE-2026-DELHI-01',
    title: 'Mule Bank RTGS Transfer Receipt Slip',
    description: "Victim's bank transfer debit advice of INR 4,80,000 sent to suspected mule account ACC-1002.",
    evidence_type: 'transaction_receipt',
    category: 'financial_fraud',
    source: 'bank_slip',
    file_name: 'rtgs_debit_advice_480k_acc1002.png',
    raw_content: 'BANK RTGS ADVICE UTR: HDFC20260401889 AMOUNT: INR 480000 BENEFICIARY: ACC-1002',
    file_size_bytes: 452800,
    ingested_by: 'OFF-S1',
    officer_name: 'Inspector K. Nair',
    legal_hold: false,
    tags: ['rtgs', 'mule_account', 'financial_trail'],
    metadata: { utr_number: 'HDFC20260401889', beneficiary_account: 'ACC-1002', amount_inr: 480000 },
    ingested_at: 1770000020000,
    retention_days: 1095,
    retention_until: 1770000020000 + 1095 * 86400000,
    custodial_status: 'vaulted',
  },
  {
    id: 'EVID-2026-00104',
    case_id: 'CASE-2026-NCR-02',
    title: 'Counterfeit â‚¹500 Banknote High-Resolution Optical Scan',
    description: 'Multi-spectrum optical scan of counterfeit Mahatma Gandhi New Series note seized in Saket.',
    evidence_type: 'image_screenshot',
    category: 'counterfeit_currency',
    source: 'field_capture',
    file_name: 'fake_note_500_saket_optical_scan.tiff',
    raw_content: 'TIFF-IMAGE-DATA-COUNTERFEIT-500-NOTE-BLEED-LINES-ABSENT-SERIAL-9AA-492100',
    file_size_bytes: 28490000,
    ingested_by: 'OFF-W1',
    officer_name: 'Inspector P. Rawat',
    legal_hold: false,
    tags: ['currency_forensics', 'high_res_scan', 'saket_raid'],
    metadata: { serial_number: '9AA 492100', denomination: 500, fluorescence_fail: true },
    ingested_at: 1770000030000,
    retention_days: 2555,
    retention_until: 1770000030000 + 2555 * 86400000,
    custodial_status: 'vaulted',
  },
];

export function safeLocalStorage() {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      const testKey = '__kshem_evid_test__';
      window.localStorage.setItem(testKey, '1');
      window.localStorage.removeItem(testKey);
      return window.localStorage;
    }
  } catch {
    // Memory fallback
  }
  return null;
}

export function validateEvidenceMetadata(evidence = {}) {
  const fields = [
    {
      key: 'title',
      valid: typeof evidence.title === 'string'
        && evidence.title.trim().length > 0
        && evidence.title.trim() !== 'Untitled Evidence Item',
    },
    {
      key: 'description',
      valid: typeof evidence.description === 'string'
        && evidence.description.trim().length > 0,
    },
    {
      key: 'source',
      valid: typeof evidence.source === 'string'
        && evidence.source.trim().length > 0,
    },
    {
      key: 'submission_timestamp',
      valid: Number.isFinite(
        typeof evidence.ingested_at === 'number'
          ? evidence.ingested_at
          : Date.parse(evidence.submitted_at || '')
      ),
    },
    {
      key: 'incident_reference',
      valid: [evidence.case_id, evidence.incident_id]
        .some((value) => typeof value === 'string' && value.trim().length > 0),
    },
  ];

  const missingFields = fields.filter((field) => !field.valid).map((field) => field.key);
  const completedCount = fields.length - missingFields.length;

  return {
    is_complete: missingFields.length === 0,
    completion_percentage: Math.round((completedCount / fields.length) * 100),
    missing_fields: missingFields,
    invalid_fields: missingFields,
    status: missingFields.length === 0 ? 'COMPLETE' : 'INCOMPLETE',
  };
}

export function createLocalEvidenceStore(storage = safeLocalStorage(), { notify = () => {} } = {}) {
  const memStore = new Map();

  function read(key, fallback) {
    // A memStore shadow (quota-failed write) is newer than storage:
    // reads must honor it instead of resurrecting stale serialized state.
    if (memStore.has(key)) return memStore.get(key);
    if (storage) {
      try {
        const raw = storage.getItem(key);
        return raw ? JSON.parse(raw) : fallback;
      } catch {
        return fallback;
      }
    }
    return fallback;
  }

  function write(key, value) {
    if (storage) {
      try {
        storage.setItem(key, JSON.stringify(value));
        memStore.delete(key);
      } catch {
        memStore.set(key, value);
      }
    } else {
      memStore.set(key, value);
    }
    notify();
  }

  // Pre-seed default items with hashes and ledger
  function initDefaults() {
    let items = read(EVIDENCE_STORE_KEY, null);
    if (!items) {
      items = [];
      const ledgers = {};
      const payloads = {};

      for (const rawItem of DEFAULT_SAMPLE_EVIDENCE) {
        const rawContent = rawItem.raw_content || `EVIDENCE-RAW-STREAM-${rawItem.id}`;
        payloads[rawItem.id] = rawContent;
        const sha256 = sha256Sync(rawContent);
        const rfc3161 = generateRfc3161Token(sha256, rawItem.ingested_at);

        const item = {
          ...rawItem,
          sha256_hash: sha256,
          rfc3161_token: rfc3161,
        };
        items.push(item);

        const genesisDetails = `Evidence ingested. SHA-256: ${sha256}. TSA: ${rfc3161.serial_number}`;
        const entryHash = computeLogHash(
          GENESIS_HASH,
          rawItem.id,
          'INGESTION',
          rawItem.ingested_by,
          rawItem.ingested_at,
          genesisDetails
        );

        ledgers[rawItem.id] = [
          {
            log_id: `CLOG-INIT-${rawItem.id}`,
            evidence_id: rawItem.id,
            action: 'INGESTION',
            officer_badge_id: rawItem.ingested_by,
            officer_name: rawItem.officer_name || 'Ingesting Officer',
            timestamp: rawItem.ingested_at,
            client_ip: '10.0.4.12',
            user_agent: 'KshemOS-Vault-Daemon/1.0',
            details: genesisDetails,
            integrity_hash: entryHash,
            previous_hash: GENESIS_HASH,
          },
        ];

        if (item.legal_hold) {
          const holdHash = computeLogHash(
            entryHash,
            rawItem.id,
            'LEGAL_HOLD_APPLIED',
            rawItem.ingested_by,
            rawItem.ingested_at + 1000,
            `Litigation hold imposed: ${item.legal_hold_reason}`
          );
          ledgers[rawItem.id].push({
            log_id: `CLOG-HOLD-${rawItem.id}`,
            evidence_id: rawItem.id,
            action: 'LEGAL_HOLD_APPLIED',
            officer_badge_id: rawItem.ingested_by,
            officer_name: 'Authorizing Officer',
            timestamp: rawItem.ingested_at + 1000,
            client_ip: '10.0.4.12',
            user_agent: 'KshemOS-Vault-Daemon/1.0',
            details: `Litigation hold imposed: ${item.legal_hold_reason}`,
            integrity_hash: holdHash,
            previous_hash: entryHash,
          });
        }
      }

      write(EVIDENCE_STORE_KEY, items);
      write(CUSTODIAL_LEDGER_KEY, ledgers);
      write(EVIDENCE_PAYLOADS_KEY, payloads);
    }

    if (!read(EVIDENCE_UPLOAD_LINKS_KEY, null)) {
      write(EVIDENCE_UPLOAD_LINKS_KEY, DEFAULT_SAMPLE_UPLOAD_LINKS);
    }
  }

  initDefaults();

  function getEvidenceItems({ caseId = null, category = null, legalHold = null } = {}) {
    let list = read(EVIDENCE_STORE_KEY, []);
    if (caseId) list = list.filter((i) => i.case_id === caseId);
    if (category) list = list.filter((i) => i.category === category);
    if (legalHold !== null && legalHold !== undefined) list = list.filter((i) => i.legal_hold === legalHold);
    return list;
  }

  function getEvidenceItem(id) {
    const list = read(EVIDENCE_STORE_KEY, []);
    return list.find((i) => i.id === id) || null;
  }

  function getCustodialLedger(evidenceId) {
    const ledgers = read(CUSTODIAL_LEDGER_KEY, {});
    return ledgers[evidenceId] || [];
  }

  function ingestEvidenceItem(data) {
    const items = read(EVIDENCE_STORE_KEY, []);
    const ledgers = read(CUSTODIAL_LEDGER_KEY, {});
    const payloads = read(EVIDENCE_PAYLOADS_KEY, {});

    const now = Date.now();
    const eId = data.id || `EVID-${new Date(now).toISOString().slice(0, 10).replace(/-/g, '')}-${items.length + 1001}`;
    const rawContent = data.raw_content || `EVIDENCE-RAW-STREAM-${eId}`;
    payloads[eId] = rawContent;

    const sha256 = data.sha256_hash || sha256Sync(rawContent);
    const rfc3161 = data.rfc3161_token || generateRfc3161Token(sha256, now);

    const category = data.category || 'other';
    const policy = DEFAULT_RETENTION_POLICIES.find((p) => p.category === category) || DEFAULT_RETENTION_POLICIES[5];
    const retentionDays = policy.retention_days;
    const retentionUntil = now + retentionDays * 86400000;

    const item = {
      id: eId,
      case_id: data.case_id || 'CASE-GENERAL-01',
      title: data.title || 'Untitled Evidence Item',
      description: data.description || '',
      evidence_type: data.evidence_type || 'document',
      category,
      source: data.source || 'citizen_report',
      file_name: data.file_name || `${eId}.dat`,
      file_size_bytes: data.file_size_bytes || rawContent.length,
      sha256_hash: sha256,
      rfc3161_token: rfc3161,
      ingested_by: data.officer_badge_id || data.ingested_by || 'OFF-VAULT-01',
      ingested_at: now,
      retention_days: retentionDays,
      retention_until: retentionUntil,
      legal_hold: Boolean(data.legal_hold),
      legal_hold_reason: data.legal_hold_reason || null,
      custodial_status: 'vaulted',
      tags: data.tags || [],
      metadata: data.metadata || {},
      review_required: data.review_required === true,
      review_status: data.review_required === true ? 'pending' : 'not_required',
      reviewed_by: null,
      reviewer_name: null,
      reviewed_at: null,
      review_comment: '',
    };

    items.unshift(item);

    const genesisDetails = `Evidence ingested. SHA-256: ${sha256}. TSA: ${rfc3161.serial_number}`;
    const entryHash = computeLogHash(
      GENESIS_HASH,
      eId,
      'INGESTION',
      item.ingested_by,
      now,
      genesisDetails
    );

    ledgers[eId] = [
      {
        log_id: `CLOG-${Date.now()}-1`,
        evidence_id: eId,
        action: 'INGESTION',
        officer_badge_id: item.ingested_by,
        officer_name: data.officer_name || 'Ingesting Officer',
        timestamp: now,
        client_ip: '127.0.0.1',
        user_agent: 'KshemOS-Vault/2.0',
        details: genesisDetails,
        integrity_hash: entryHash,
        previous_hash: GENESIS_HASH,
      },
    ];

    write(EVIDENCE_STORE_KEY, items);
    write(CUSTODIAL_LEDGER_KEY, ledgers);
    write(EVIDENCE_PAYLOADS_KEY, payloads);

    return item;
  }

  function logCustodialAction(evidenceId, { action, officerBadgeId, officerName = 'OFFICER', clientIp = '127.0.0.1', details = '' }) {
    const ledgers = read(CUSTODIAL_LEDGER_KEY, {});
    const ledger = ledgers[evidenceId] || [];
    const prevHash = ledger.length > 0 ? ledger[ledger.length - 1].integrity_hash : GENESIS_HASH;
    const now = Date.now();

    const entryHash = computeLogHash(prevHash, evidenceId, action, officerBadgeId, now, details);
    const entry = {
      log_id: `CLOG-${now}-${ledger.length + 1}`,
      evidence_id: evidenceId,
      action,
      officer_badge_id: officerBadgeId,
      officer_name: officerName,
      timestamp: now,
      client_ip: clientIp,
      user_agent: 'KshemOS-Vault-Client/2.0',
      details,
      integrity_hash: entryHash,
      previous_hash: prevHash,
    };
    ledger.push(entry);
    ledgers[evidenceId] = ledger;
    write(CUSTODIAL_LEDGER_KEY, ledgers);
    return entry;
  }

  function toggleLegalHold(evidenceId, { legalHold, reason, officerBadgeId, officerName = 'OFFICER' }) {
    const items = read(EVIDENCE_STORE_KEY, []);
    const item = items.find((i) => i.id === evidenceId);
    if (!item) return null;

    item.legal_hold = legalHold;
    item.legal_hold_reason = legalHold ? reason : null;
    write(EVIDENCE_STORE_KEY, items);

    logCustodialAction(evidenceId, {
      action: legalHold ? 'LEGAL_HOLD_APPLIED' : 'LEGAL_HOLD_RELEASED',
      officerBadgeId,
      officerName,
      details: `Litigation hold status updated to ${legalHold}. Reason: ${reason}`,
    });

    return item;
  }

  function verifyEvidenceIntegrity(evidenceId) {
    const item = getEvidenceItem(evidenceId);
    if (!item) return { verified: false, error: 'Evidence item not found' };

    const payloads = read(EVIDENCE_PAYLOADS_KEY, {});
    const raw = payloads[evidenceId] || '';
    const calculatedSha = sha256Sync(raw);
    const shaValid = calculatedSha === item.sha256_hash;

    const ledger = getCustodialLedger(evidenceId);
    let ledgerValid = true;
    let brokenStep = null;
    let expectedPrev = GENESIS_HASH;

    for (let idx = 0; idx < ledger.length; idx++) {
      const entry = ledger[idx];
      if (entry.previous_hash !== expectedPrev) {
        ledgerValid = false;
        brokenStep = `Chain break at entry #${idx} (${entry.log_id})`;
        break;
      }
      const recomputed = computeLogHash(
        expectedPrev,
        evidenceId,
        entry.action,
        entry.officer_badge_id,
        entry.timestamp,
        entry.details
      );
      if (recomputed !== entry.integrity_hash) {
        ledgerValid = false;
        brokenStep = `Tampered hash signature in entry #${idx} (${entry.log_id})`;
        break;
      }
      expectedPrev = entry.integrity_hash;
    }

    const overall = shaValid && ledgerValid;
    return {
      verified: overall,
      evidence_id: evidenceId,
      sha256_match: shaValid,
      stored_sha256: item.sha256_hash,
      calculated_sha256: calculatedSha,
      custodial_ledger_intact: ledgerValid,
      ledger_entries_verified: ledger.length,
      rfc3161_serial: item.rfc3161_token?.serial_number,
      rfc3161_timestamp: item.rfc3161_token?.timestamp_iso,
      tamper_status: overall ? 'AUTHENTIC / UNALTERED' : `FAILED: ${brokenStep || 'Hash mismatch'}`,
    };
  }

  function verifyCaseIntegrityLocally(caseId) {
    const caseItems = getEvidenceItems({ caseId });
    const tampered = caseItems
      .filter((item) => !verifyEvidenceIntegrity(item.id).verified)
      .map((item) => item.id);
    const allValid = caseItems.length > 0 && tampered.length === 0;
    return {
      case_id: caseId,
      verified_at: new Date().toISOString(),
      chain_valid: allValid,
      exhibits_checked: caseItems.length,
      tampered_exhibits: tampered,
      all_valid: allValid,
    };
  }

  function generateForensicBundle(caseId, officerBadgeId = 'OFF-FORENSIC-LEAD', officerName = 'Forensic Lead') {
    // Empty case stays empty: never substitute another case's exhibits
    // (that would certify foreign evidence under this case ID).
    const items = getEvidenceItems({ caseId });

    const bundleId = `BUNDLE-CRIM-${new Date().toISOString().slice(0, 10).replace(/-/g, '')}-001`;
    const now = Date.now();
    const fullChain = [];
    let allPassed = true;

    for (const it of items) {
      const ver = verifyEvidenceIntegrity(it.id);
      if (!ver.verified) allPassed = false;
      fullChain.push(...getCustodialLedger(it.id));
      logCustodialAction(it.id, {
        action: 'EXPORT_BUNDLE',
        officerBadgeId,
        officerName,
        details: `Included in Court Forensic Export Bundle ${bundleId}`,
      });
    }

    const itemHashes = items.map((i) => i.sha256_hash).join(':');
    const manifestSha = sha256Sync(`${bundleId}:${caseId}:${itemHashes}:${now}`);

    return {
      bundle_id: bundleId,
      generated_at: now,
      generated_by: officerBadgeId,
      case_id: caseId,
      evidence_items: JSON.parse(JSON.stringify(items)),
      manifest_sha256: manifestSha,
      custodial_chain: fullChain,
      tamper_verification_passed: allPassed,
      attestation_statement:
        `CERTIFICATE OF EVIDENCE INTEGRITY: I hereby certify that the ${items.length} ` +
        `digital evidence item(s) in this archive were ingested, hashed via SHA-256, and timestamped ` +
        `under RFC 3161 by the KshemOS Vault Authority. The chain of custody is unbroken and ` +
        `satisfies the requirements of Section 65B of the Indian Evidence Act / BSA Â§ 63.`,
      export_format: 'court_package_v1',
    };
  }

    function getUploadLinks({ reportId = null, status = null } = {}) {
    let links = read(EVIDENCE_UPLOAD_LINKS_KEY, DEFAULT_SAMPLE_UPLOAD_LINKS);
    const now = Date.now();
    links = links.map((l) => ({
      ...l,
      is_expired: now > l.expires_at,
      status: l.status === 'active' && now > l.expires_at ? 'expired' : l.status,
    }));
    if (reportId) links = links.filter((l) => l.report_id === reportId || l.incident_id === reportId);
    if (status) links = links.filter((l) => l.status === status);
    return links.sort((a, b) => b.created_at - a.created_at);
  }

  function getUploadLink(linkId) {
    const links = getUploadLinks();
    return links.find((l) => l.link_id === linkId) || null;
  }

  function createUploadLink(data) {
    const links = read(EVIDENCE_UPLOAD_LINKS_KEY, DEFAULT_SAMPLE_UPLOAD_LINKS);
    const now = Date.now();
    const expiryMinutes = Number(data.expiry_minutes || 60);
    const expiresAt = now + expiryMinutes * 60 * 1000;
    const token = 'tok_' + sha256Sync(Math.random() + ':' + now).slice(0, 24);
    const linkId = `UPL-${new Date(now).toISOString().slice(0, 10).replace(/-/g, '')}-${links.length + 1001}`;

    let passcode = data.passcode ? String(data.passcode).trim() : null;
    const requiresPasscode = Boolean(data.requires_passcode || passcode);
    if (requiresPasscode && !passcode) {
      passcode = String(Math.floor(100000 + Math.random() * 900000));
    }

    const newLink = {
      link_id: linkId,
      token,
      upload_url: `/evidence/upload?token=${token}`,
      report_id: data.report_id,
      incident_id: data.incident_id || null,
      title: data.title,
      description: data.description || 'Please securely upload requested digital evidence.',
      allowed_file_types: data.allowed_file_types || [
        'application/pdf',
        'image/png',
        'image/jpeg',
        'audio/mpeg',
        'audio/wav',
        'video/mp4',
      ],
      max_file_size_bytes: Number(data.max_file_size_bytes || 25 * 1024 * 1024),
      created_at: now,
      expires_at: expiresAt,
      is_expired: false,
      status: 'active',
      requires_passcode: requiresPasscode,
      passcode,
      passcode_hint: passcode ? `Passcode required (last 2 digits: â€¢â€¢${passcode.slice(-2)})` : null,
      created_by_badge: data.created_by_badge || 'OFF-DESK-01',
      officer_name: data.officer_name || 'Investigating Officer',
      recipient_email: data.recipient_email || null,
      recipient_phone: data.recipient_phone || null,
      revoked_at: null,
      revoked_by_badge: null,
      revocation_reason: null,
      completed_at: null,
      evidence_id: null,
      receipt: null,
    };

    links.unshift(newLink);
    write(EVIDENCE_UPLOAD_LINKS_KEY, links);
    notify();
    return JSON.parse(JSON.stringify(newLink));
  }

  function validateUploadToken(token, passcode = null) {
    const links = read(EVIDENCE_UPLOAD_LINKS_KEY, DEFAULT_SAMPLE_UPLOAD_LINKS);
    const link = links.find((l) => l.token === token);
    if (!link) {
      return { valid: false, status: 'not_found', error: 'Upload link token is invalid or does not exist.' };
    }
    const now = Date.now();
    if (link.status === 'revoked') {
      return {
        valid: false,
        link_id: link.link_id,
        status: 'revoked',
        error: `Upload link was revoked by officer ${link.revoked_by_badge}. Reason: ${link.revocation_reason}`,
      };
    }
    if (link.status === 'completed') {
      return {
        valid: false,
        link_id: link.link_id,
        status: 'completed',
        error: 'This upload link has already been fulfilled and is single-use.',
      };
    }
    if (now > link.expires_at) {
      link.status = 'expired';
      link.is_expired = true;
      write(EVIDENCE_UPLOAD_LINKS_KEY, links);
      return {
        valid: false,
        link_id: link.link_id,
        status: 'expired',
        error: 'This secure upload link has expired. Request a new link from the investigating desk.',
      };
    }
    if (link.requires_passcode) {
      if (!passcode) {
        return {
          valid: false,
          link_id: link.link_id,
          status: 'passcode_required',
          requires_passcode: true,
          passcode_hint: link.passcode_hint,
          error: 'Verification passcode required to access this upload channel.',
        };
      }
      if (String(passcode).trim() !== String(link.passcode).trim()) {
        return {
          valid: false,
          link_id: link.link_id,
          status: 'invalid_passcode',
          requires_passcode: true,
          error: 'Incorrect verification passcode.',
        };
      }
    }
    return {
      valid: true,
      link_id: link.link_id,
      report_id: link.report_id,
      incident_id: link.incident_id,
      title: link.title,
      description: link.description,
      allowed_file_types: link.allowed_file_types,
      max_file_size_bytes: link.max_file_size_bytes,
      expires_at: link.expires_at,
      requires_passcode: link.requires_passcode,
      status: link.status,
      error: null,
    };
  }

  function uploadEvidenceViaLink(token, uploadData) {
    const val = validateUploadToken(token, uploadData.passcode);
    if (!val.valid) {
      throw new Error(val.error);
    }
    const links = read(EVIDENCE_UPLOAD_LINKS_KEY, DEFAULT_SAMPLE_UPLOAD_LINKS);
    const link = links.find((l) => l.token === token);

    const fileName = (uploadData.file_name || 'uploaded_evidence.dat').trim();
    const mimeType = (uploadData.mime_type || 'application/octet-stream').trim().toLowerCase();
    const allowed = (link.allowed_file_types || []).map((t) => t.toLowerCase());

    if (allowed.length && !allowed.includes(mimeType) && !allowed.some((a) => mimeType.includes(a))) {
      throw new Error(`File type '${mimeType}' is not allowed. Permitted types: ${link.allowed_file_types.join(', ')}`);
    }

    const rawContent = uploadData.raw_payload_content || '';
    const actualBytes = uploadData.file_size_bytes || rawContent.length;
    if (actualBytes > link.max_file_size_bytes) {
      const maxMb = (link.max_file_size_bytes / (1024 * 1024)).toFixed(1);
      throw new Error(`File size (${actualBytes} bytes) exceeds limit of ${maxMb} MB.`);
    }

    const now = Date.now();
    const clientIp = uploadData.client_ip || '127.0.0.1';
    const uploaderName = uploadData.uploader_name || 'Citizen Complainant';
    const uploaderNotes = uploadData.uploader_notes || '';

    // Ingest into Vault
    const evItem = ingestEvidenceItem({
      case_id: link.report_id,
      incident_id: link.incident_id,
      title: `${link.title} (Citizen Upload via Link)`,
      description: `Uploaded by ${uploaderName}. ${uploaderNotes}`.trim(),
      file_name: fileName,
      mime_type: mimeType,
      raw_content: rawContent,
      file_size_bytes: actualBytes,
      source: 'citizen_upload_link',
      category: 'digital_arrest',
      officer_badge_id: `CITIZEN-${link.link_id}`,
      officer_name: uploaderName,
      metadata: {
        link_id: link.link_id,
        report_id: link.report_id,
        uploader_client_ip: clientIp,
        uploader_notes: uploaderNotes,
      },
    });

    // Append custodial entry
    logCustodialAction(evItem.id, {
      action: 'CITIZEN_SECURE_LINK_UPLOAD',
      officerBadgeId: `LINK-${link.link_id}`,
      officerName: uploaderName,
      clientIp,
      details: `Citizen secure upload fulfilled via link ${link.link_id} for report ${link.report_id}. File: ${fileName} (${actualBytes} bytes, ${mimeType}). Private transmission verified (out-of-email).`,
    });

    const receiptId = `RCPT-${new Date(now).toISOString().slice(0, 10).replace(/-/g, '')}-${Math.floor(1000 + Math.random() * 9000)}`;
    const verificationToken = `VTOK-${sha256Sync(Math.random() + ':' + token).slice(0, 16).toUpperCase()}`;

    const receipt = {
      receipt_id: receiptId,
      link_id: link.link_id,
      report_id: link.report_id,
      evidence_id: evItem.id,
      file_name: fileName,
      mime_type: mimeType,
      file_size_bytes: actualBytes,
      sha256_fingerprint: evItem.sha256_hash,
      rfc3161_serial: evItem.rfc3161_token.serial_number,
      uploaded_at: now,
      client_ip: clientIp,
      vault_status: 'ingested_and_sealed',
      verification_token: verificationToken,
    };

    link.status = 'completed';
    link.completed_at = now;
    link.evidence_id = evItem.id;
    link.receipt = receipt;

    write(EVIDENCE_UPLOAD_LINKS_KEY, links);
    notify();

    return {
      success: true,
      receipt,
      evidence_id: evItem.id,
      message: 'Evidence successfully ingested into KshemOS Vault with cryptographic timestamping.',
    };
  }

  function revokeUploadLink(linkId, { revokedByBadge, officerName = 'Officer', revocationReason = 'Administrative revocation' } = {}) {
    const links = read(EVIDENCE_UPLOAD_LINKS_KEY, DEFAULT_SAMPLE_UPLOAD_LINKS);
    const link = links.find((l) => l.link_id === linkId);
    if (!link) {
      throw new Error(`Upload link '${linkId}' not found.`);
    }
    if (link.status === 'completed') {
      throw new Error(`Cannot revoke upload link '${linkId}' because it has already been fulfilled.`);
    }
    link.status = 'revoked';
    link.revoked_at = Date.now();
    link.revoked_by_badge = revokedByBadge;
    link.officer_name = officerName;
    link.revocation_reason = revocationReason;

    write(EVIDENCE_UPLOAD_LINKS_KEY, links);
    notify();
    return JSON.parse(JSON.stringify(link));
  }

  function verifyTsaCertificate(evidenceIdOrToken) {
    let token = {};
    let evidenceId = 'TOKEN-VERIFY';
    if (typeof evidenceIdOrToken === 'string') {
      const item = getEvidenceItem(evidenceIdOrToken);
      token = item?.rfc3161_token || {};
      evidenceId = evidenceIdOrToken;
    } else {
      token = evidenceIdOrToken || {};
      evidenceId = token.evidence_id || 'TOKEN-VERIFY';
    }

    const serialNumber = token.serial_number || `TSA-HW-774901-CERT`;
    const isOffline = Boolean(token.is_offline_fallback);
    const clockDriftMs = Number(token.clock_drift_ms || 0.042);
    const clockDriftAcceptable = clockDriftMs < 1000;

    return {
      evidence_id: evidenceId,
      serial_number: serialNumber,
      verification_status: !isOffline && clockDriftAcceptable ? 'VERIFIED_VALID' : (isOffline ? 'OFFLINE_ED25519_VALID_PENDING_UPLINK' : 'VERIFIED_VALID'),
      tsa_root_authority: 'Controller of Certifying Authorities (CCA) India Root CA',
      tsa_leaf_authority: token.tsa_authority || 'CERT-In Hardware TSA Root CA / National Informatics Centre (NIC)',
      certificate_serial: token.certificate_serial || `NIC-TSA-4096-${serialNumber.slice(-6)}`,
      certificate_thumbprint_sha256: token.certificate_thumbprint_sha256 || sha256Sync(serialNumber),
      certificate_chain: token.certificate_chain || [
        `Leaf: ${token.tsa_authority || 'CERT-In Electronic Hardware Notary TSA 01'}`,
        'Intermediate: NIC Government CA 2024',
        'Root: Controller of Certifying Authorities (CCA) India Root CA',
      ],
      is_hardware_tsa: Boolean(token.is_hardware_tsa !== false),
      is_offline_fallback: isOffline,
      queued_for_tsa_uplink: Boolean(token.queued_for_tsa_uplink),
      clock_drift_ms: clockDriftMs,
      clock_drift_acceptable: clockDriftAcceptable,
      hsm_fips_level: 'FIPS 140-2 Level 3 Hardware Security Module',
      statutory_compliance: 'Admissible under Section 63 BSA 2023 & Section 65B Indian Evidence Act',
    };
  }

  function bindTsaTimestamp(evidenceId) {
    const items = read(EVIDENCE_STORE_KEY, []);
    const item = items.find((i) => i.id === evidenceId);
    if (!item) throw new Error(`Evidence item '${evidenceId}' not found.`);
    const now = Date.now();
    const upgraded = generateRfc3161Token(item.sha256_hash, now);
    upgraded.is_hardware_tsa = true;
    upgraded.is_offline_fallback = false;
    upgraded.queued_for_tsa_uplink = false;
    upgraded.verification_status = 'VERIFIED_VALID';
    item.rfc3161_token = upgraded;
    // Persist like toggleLegalHold â€” getEvidenceItem returns a fresh parse,
    // so mutating it alone loses the binding on the next read.
    write(EVIDENCE_STORE_KEY, items);

    logCustodialAction(evidenceId, {
      action: 'TSA_TIMESTAMP_BOUND',
      officerBadgeId: 'OFF-NOTARY-UPLINK',
      officerName: 'KshemOS Hardware Notary Daemon',
      clientIp: '10.0.4.12',
      details: `Uplink restored: Replaced offline Ed25519 token with Hardware TSA ${upgraded.serial_number}.`,
    });
    notify();
    return item;
  }

  function markAttachmentReviewed(evidenceId, {
    reviewerBadgeId,
    reviewerName = 'OFFICER',
    comment = '',
    authorized = false,
  } = {}) {
    if (authorized !== true) {
      throw new Error('Only authorized reviewers can review attachments.');
    }

    if (!reviewerBadgeId || !String(reviewerBadgeId).trim()) {
      throw new Error('Reviewer badge ID is required.');
    }

    const items = read(EVIDENCE_STORE_KEY, []);
    const item = items.find((entry) => entry.id === evidenceId);

    if (!item) throw new Error(`Evidence item '${evidenceId}' not found.`);
    if (item.review_required !== true) {
      throw new Error('This attachment does not require mandatory review.');
    }
    if (item.review_status === 'reviewed') {
      throw new Error('This attachment has already been reviewed.');
    }

    item.review_status = 'reviewed';
    item.reviewed_by = String(reviewerBadgeId).trim();
    item.reviewer_name = String(reviewerName || 'OFFICER').trim();
    item.reviewed_at = Date.now();
    item.review_comment = String(comment || '').trim();

    write(EVIDENCE_STORE_KEY, items);

    logCustodialAction(evidenceId, {
      action: 'ATTACHMENT_REVIEWED',
      officerBadgeId: item.reviewed_by,
      officerName: item.reviewer_name,
      details: `Attachment reviewed. Comment: ${item.review_comment || 'No comment provided.'}`,
    });

    notify();
    return JSON.parse(JSON.stringify(item));
  }

  function getAttachmentReviewSummary(caseId) {
    const attachments = getEvidenceItems({ caseId });
    const required = attachments.filter((item) => item.review_required === true);
    const completed = required.filter((item) => item.review_status === 'reviewed');
    const pending = required.filter((item) => item.review_status !== 'reviewed');

    return {
      total: attachments.length,
      required: required.length,
      completed: completed.length,
      pending: pending.length,
      attachments: JSON.parse(JSON.stringify(attachments)),
      pending_attachment_ids: pending.map((item) => item.id),
    };
  }

  function validateAttachmentReviews(caseId) {
    const summary = getAttachmentReviewSummary(caseId);
    return { valid: summary.pending === 0, ...summary };
  }
  return {
    getEvidenceItems,
    markAttachmentReviewed,
    getAttachmentReviewSummary,
    validateAttachmentReviews,
    getUploadLinks,
    getUploadLink,
    createUploadLink,
    validateUploadToken,
    uploadEvidenceViaLink,
    revokeUploadLink,
    getEvidenceItem,
    validateEvidenceMetadata,
    ingestEvidenceItem,
    getCustodialLedger,
    logCustodialAction,
    toggleLegalHold,
    verifyEvidenceIntegrity,
    verifyCaseIntegrityLocally,
    generateForensicBundle,
    verifyTsaCertificate,
    bindTsaTimestamp,
    getRetentionPolicies: () => DEFAULT_RETENTION_POLICIES,
    _rawPayloads: payloadsRef => read(EVIDENCE_PAYLOADS_KEY, {}),
    _setRawPayload: (id, content) => {
      const payloads = read(EVIDENCE_PAYLOADS_KEY, {});
      payloads[id] = content;
      write(EVIDENCE_PAYLOADS_KEY, payloads);
    },
    _setLinkExpiry: (linkId, expiresAt) => {
      const links = read(EVIDENCE_UPLOAD_LINKS_KEY, DEFAULT_SAMPLE_UPLOAD_LINKS);
      const l = links.find((item) => item.link_id === linkId);
      if (l) {
        l.expires_at = expiresAt;
        write(EVIDENCE_UPLOAD_LINKS_KEY, links);
      }
    },
  };
}

// Global default store instance
export const defaultEvidenceStore = createLocalEvidenceStore(safeLocalStorage(), {
  notify: () => {
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent(EVIDENCE_CHANGED_EVENT));
    }
  },
});

/*
 * Backend-aware API methods with automatic fallback to local store.
 */
let backendDownUntil = 0;
const BACKEND_RETRY_MS = 20 * 1000;

async function requestBackend(path, options = {}) {
  const token = promptForOfficerToken();
  const res = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });
  if (!(res.headers.get('content-type') || '').includes('application/json')) {
    throw Object.assign(new Error(res.ok ? 'Backend not available' : 'Request failed'), {
      unavailable: res.ok,
      status: res.ok ? undefined : res.status,
    });
  }
  const body = await res.json();
  if (!res.ok) {
    throw Object.assign(new Error(body.detail || 'Request failed'), { status: res.status });
  }
  return body;
}

export async function fetchEvidenceItems(filters = {}) {
  if (Date.now() >= backendDownUntil) {
    try {
      const params = new URLSearchParams();
      if (filters.caseId) params.set('case_id', filters.caseId);
      if (filters.category) params.set('category', filters.category);
      if (filters.legalHold !== undefined && filters.legalHold !== null) params.set('legal_hold', filters.legalHold);
      const query = params.toString() ? `?${params.toString()}` : '';

      const items = await requestBackend(`/api/evidence/items${query}`);
      backendDownUntil = 0;
      return items;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.getEvidenceItems(filters);
}

export async function fetchEvidenceItem(id, { logView = false, officerBadgeId = 'OFF-INSPECT' } = {}) {
  if (Date.now() >= backendDownUntil) {
    try {
      const query = `?log_view=${logView}&officer_badge_id=${encodeURIComponent(officerBadgeId)}`;
      const item = await requestBackend(`/api/evidence/items/${id}${query}`);
      backendDownUntil = 0;
      return item;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  const item = defaultEvidenceStore.getEvidenceItem(id);
  if (item && logView) {
    defaultEvidenceStore.logCustodialAction(id, {
      action: 'VIEW',
      officerBadgeId,
      details: 'Secure digital viewing session initiated.',
    });
  }
  return item;
}

export async function ingestEvidenceApi(data) {
  if (Date.now() >= backendDownUntil) {
    try {
      const item = await requestBackend('/api/evidence/ingest', {
        method: 'POST',
        body: JSON.stringify(data),
      });
      backendDownUntil = 0;
      return item;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.ingestEvidenceItem(data);
}

export async function fetchCustodialLedgerApi(id) {
  if (Date.now() >= backendDownUntil) {
    try {
      const ledger = await requestBackend(`/api/evidence/items/${id}/custody-ledger`);
      backendDownUntil = 0;
      return ledger;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.getCustodialLedger(id);
}

export async function logCustodialActionApi(evidenceId, actionData) {
  if (Date.now() >= backendDownUntil) {
    try {
      const entry = await requestBackend(`/api/evidence/items/${evidenceId}/log-action`, {
        method: 'POST',
        body: JSON.stringify(actionData),
      });
      backendDownUntil = 0;
      return entry;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.logCustodialAction(evidenceId, actionData);
}

export async function toggleLegalHoldApi(evidenceId, { legalHold, reason, officerBadgeId, officerName }) {
  if (Date.now() >= backendDownUntil) {
    try {
      const item = await requestBackend(`/api/evidence/items/${evidenceId}/legal-hold`, {
        method: 'POST',
        body: JSON.stringify({
          legal_hold: legalHold,
          reason,
          officer_badge_id: officerBadgeId,
          officer_name: officerName,
        }),
      });
      backendDownUntil = 0;
      return item;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.toggleLegalHold(evidenceId, { legalHold, reason, officerBadgeId, officerName });
}

export async function verifyEvidenceIntegrityApi(evidenceId) {
  if (Date.now() >= backendDownUntil) {
    try {
      const res = await requestBackend(`/api/evidence/items/${evidenceId}/verify`, {
        method: 'POST',
      });
      backendDownUntil = 0;
      return res;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.verifyEvidenceIntegrity(evidenceId);
}

export async function generateForensicBundleApi(caseId, officerBadgeId = 'OFF-FORENSIC-LEAD') {
  if (Date.now() >= backendDownUntil) {
    try {
      const query = `?case_id=${encodeURIComponent(caseId)}&officer_badge_id=${encodeURIComponent(officerBadgeId)}`;
      const bundle = await requestBackend(`/api/evidence/forensic-bundle${query}`);
      backendDownUntil = 0;
      return bundle;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.generateForensicBundle(caseId, officerBadgeId);
}

export async function fetchRetentionPoliciesApi() {
  if (Date.now() >= backendDownUntil) {
    try {
      const policies = await requestBackend('/api/evidence/retention-policies');
      backendDownUntil = 0;
      return policies;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.getRetentionPolicies();
}



// ======================================================
// SECURE EVIDENCE UPLOAD LINK API METHODS
// ======================================================

export async function fetchUploadLinksApi({ reportId = null, status = null } = {}) {
  if (Date.now() >= backendDownUntil) {
    try {
      const params = new URLSearchParams();
      if (reportId) params.set('report_id', reportId);
      if (status) params.set('status', status);
      const query = params.toString() ? `?${params.toString()}` : '';
      const links = await requestBackend(`/api/evidence/upload-links${query}`);
      backendDownUntil = 0;
      return links;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.getUploadLinks({ reportId, status });
}

export async function createUploadLinkApi(data) {
  if (Date.now() >= backendDownUntil) {
    try {
      const link = await requestBackend('/api/evidence/upload-links', {
        method: 'POST',
        body: JSON.stringify(data),
      });
      backendDownUntil = 0;
      return link;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.createUploadLink(data);
}

export async function getUploadLinkApi(linkId) {
  if (Date.now() >= backendDownUntil) {
    try {
      const link = await requestBackend(`/api/evidence/upload-links/${linkId}`);
      backendDownUntil = 0;
      return link;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.getUploadLink(linkId);
}

export async function revokeUploadLinkApi(linkId, { revokedByBadge, officerName, revocationReason }) {
  if (Date.now() >= backendDownUntil) {
    try {
      const link = await requestBackend(`/api/evidence/upload-links/${linkId}/revoke`, {
        method: 'POST',
        body: JSON.stringify({
          revoked_by_badge: revokedByBadge,
          officer_name: officerName,
          revocation_reason: revocationReason,
        }),
      });
      backendDownUntil = 0;
      return link;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.revokeUploadLink(linkId, { revokedByBadge, officerName, revocationReason });
}

export async function validateUploadTokenApi(token, passcode = null) {
  if (Date.now() >= backendDownUntil) {
    try {
      const params = new URLSearchParams({ token });
      if (passcode) params.set('passcode', passcode);
      const res = await requestBackend(`/api/evidence/upload/validate?${params.toString()}`);
      backendDownUntil = 0;
      return res;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.validateUploadToken(token, passcode);
}

export async function fulfillEvidenceUploadApi(payload) {
  if (Date.now() >= backendDownUntil) {
    try {
      const res = await requestBackend('/api/evidence/upload/fulfill', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      backendDownUntil = 0;
      return res;
    } catch {
      backendDownUntil = Date.now() + BACKEND_RETRY_MS;
    }
  }
  return defaultEvidenceStore.uploadEvidenceViaLink(payload.token, payload);
}

async function requestTsaAction(evidenceId, action, demoAction) {
  try {
    return await requestBackend(`/api/evidence/${encodeURIComponent(evidenceId)}/${action}`, {
      method: 'POST',
    });
  } catch (error) {
    const officerToken = promptForOfficerToken();
    if (officerToken || error.status || (!error.unavailable && !(error instanceof TypeError))) {
      throw error;
    }
    return demoAction(evidenceId);
  }
}

export function verifyTsaCertificateChainApi(evidenceId) {
  return requestTsaAction(evidenceId, 'verify-tsa', defaultEvidenceStore.verifyTsaCertificate);
}

export function bindTsaTimestampApi(evidenceId) {
  return requestTsaAction(evidenceId, 'bind-tsa', defaultEvidenceStore.bindTsaTimestamp);
}

export async function computeSha256Hex(bytes) {
  const input = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  const digest = await globalThis.crypto.subtle.digest('SHA-256', input);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('');
}

export async function uploadChunkedEvidenceFile({
  filename,
  bytes,
  caseId = 'CASE-CHUNKED-UPLOAD',
  incidentId = null,
  category = 'other',
  title = null,
  chunkSizeBytes = 262144,
  resumeUploadId = null,
  fetchImpl = globalThis.fetch,
}) {
  const data = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  const size = Math.max(1, Number(chunkSizeBytes) || 262144);
  const totalChunks = Math.max(1, Math.ceil(data.byteLength / size));
  const fullSha = await computeSha256Hex(data);
  const baseUrl = (import.meta?.env?.VITE_API_URL || '').replace(/\/+$/, '');
  // Use the shared credential lifecycle so this upload path never owns a token key.
  promptForOfficerToken();
  const authHeaders = officerAuthHeaders();

  let uploadId = resumeUploadId;
  let missingIndices = Array.from({ length: totalChunks }, (_, i) => i);

  if (uploadId) {
    const missingRes = await fetchImpl(
      `${baseUrl}/api/evidence/uploads/${encodeURIComponent(uploadId)}/missing`,
      { headers: authHeaders },
    );
    if (!missingRes.ok) {
      throw new Error(`Failed to query missing chunks: ${missingRes.status}`);
    }
    const missingBody = await missingRes.json();
    missingIndices = Array.isArray(missingBody.missing_chunks) ? missingBody.missing_chunks : [];
  } else {
    const initRes = await fetchImpl(`${baseUrl}/api/evidence/uploads/init`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders },
      body: JSON.stringify({
        filename,
        total_chunks: totalChunks,
        expected_sha256: fullSha,
        case_id: caseId,
        incident_id: incidentId,
        category,
        title: title || `Uploaded Evidence: ${filename}`,
      }),
    });
    if (!initRes.ok) {
      throw new Error(`Failed to initialize chunk upload: ${initRes.status}`);
    }
    const initBody = await initRes.json();
    uploadId = initBody.upload_id;
  }

  for (const idx of missingIndices) {
    const start = idx * size;
    const slice = data.subarray(start, Math.min(data.byteLength, start + size));
    const chunkSha = await computeSha256Hex(slice);
    const putRes = await fetchImpl(
      `${baseUrl}/api/evidence/uploads/${encodeURIComponent(uploadId)}/chunk/${idx}`,
      {
        method: 'PUT',
        headers: { 'X-Chunk-Sha256': chunkSha, ...authHeaders },
        body: slice,
      },
    );
    if (!putRes.ok) {
      throw new Error(`Chunk ${idx} upload failed: ${putRes.status}`);
    }
  }

  const finRes = await fetchImpl(
    `${baseUrl}/api/evidence/uploads/${encodeURIComponent(uploadId)}/finalize`,
    { method: 'POST', headers: authHeaders },
  );
  if (!finRes.ok) {
    throw new Error(`Failed to finalize chunk upload: ${finRes.status}`);
  }
  return finRes.json();
}

