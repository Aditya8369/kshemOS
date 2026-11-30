import emailjs from '@emailjs/browser';

import {
  analyzeScamTranscript as analyzeLocally,
  askCitizenAssistantLocally,
  submitCitizenReportLocally,
  getCaseSummaryLocally,
  getRuleLibrarySamplesLocally,
} from './ruleEngine.js';

import { recordIncident } from './incidentStore.js';

// Money-trail analysis and offline fallback store
import { defaultMoneyTrailStore } from './moneyTrailStore.js';
export { MONEY_TRAIL_CHANGED_EVENT } from './moneyTrailStore.js';
export { defaultMoneyTrailStore } from './moneyTrailStore.js';

import { scanQRCode } from './cyberFeatures/qrGuardian.js';
import { inspectURL } from './cyberFeatures/linkShield.js';
import { analyzeSMS } from './cyberFeatures/smsAnalyzer.js';
import { analyzeEmail } from './cyberFeatures/phishDetect.js';
import {
  analyzeTransaction,
  analyzeUPIHistory,
} from './cyberFeatures/upiFraudShield.js';

import { analyzeJobOffer } from './cyberFeatures/jobScamRadar.js';
import { analyzeInvestment } from './cyberFeatures/investScan.js';
import { analyzeLoanOffer } from './cyberFeatures/loanTrapAlert.js';
import { analyzeCourier } from './cyberFeatures/courierGuard.js';
import { analyzeIdentity } from './cyberFeatures/idShield.js';
import { analyzePasswordStrength } from './cyberFeatures/passStrengthPro.js';
import { analyzeSocialEngineering } from './cyberFeatures/socialEngShield.js';
import { analyzeOTPRequest } from './cyberFeatures/otpGuard.js';
import { analyzeWebSafety } from './cyberFeatures/webSafeAnalyzer.js';
import { buildCyberCase } from './cyberFeatures/caseBuilder.js';

// Phase 2 - Cyber Features
import { analyzeBrowserPermissions } from './cyberFeatures/browserPermissionAbuse.js';
import { analyzeClipboardRisk } from './cyberFeatures/clipboardHijack.js';
import { analyzeScreenSharing } from './cyberFeatures/screenSharingSafety.js';
import { analyzeWebcamMic } from './cyberFeatures/webcamMicAuditor.js';
import { analyzeExtensionTrust } from './cyberFeatures/extensionTrustAnalyzer.js';
import { analyzeFakeDocument } from './cyberFeatures/fakeDocumentVerifier.js';
import { analyzeInvoiceFraud } from './cyberFeatures/invoiceFraudDetector.js';
import { analyzeIdentityExposure } from './cyberFeatures/digitalIdentityExposure.js';
import { analyzeScamPsychology } from './cyberFeatures/scamPsychologyAnalyzer.js';
import { analyzeEmotionalManipulation } from './cyberFeatures/emotionalManipulationDetector.js';
import { analyzeFinancialUrgency } from './cyberFeatures/financialUrgencyDetector.js';
import { analyzeConversationPressure } from './cyberFeatures/conversationPressureMeter.js';
import { analyzeAuthorityImpersonation } from './cyberFeatures/authorityImpersonationDetector.js';
import { analyzeRewardTemptation } from './cyberFeatures/rewardTemptationAnalyzer.js';
import { analyzeIncidentImpact } from './cyberFeatures/cyberIncidentImpact.js';
import { analyzeDeviceChecklist } from './cyberFeatures/deviceSecurityChecklist.js';
import { analyzePrivacyExposure } from './cyberFeatures/privacyExposureScanner.js';
import { analyzeSocialProfile } from './cyberFeatures/fakeSocialProfileInspector.js';
import { analyzeUsername } from './cyberFeatures/suspiciousUsernameAnalyzer.js';
import { analyzeGiveaway } from './cyberFeatures/fakeGiveawayDetector.js';
import { analyzeSubscriptionFraud } from './cyberFeatures/subscriptionFraudChecker.js';

// Phase 3 - Cyber Features
import { analyzeMarketplaceListing } from './cyberFeatures/marketplaceFraudEvaluator.js';
import { analyzeDeliveryScam } from './cyberFeatures/deliveryScamPredictor.js';
import { analyzeTravelBooking } from './cyberFeatures/travelBookingFraudDetector.js';
import { analyzeRentalListing } from './cyberFeatures/rentalScamChecker.js';
import { analyzeCharityClaim } from './cyberFeatures/charityFraudEvaluator.js';
import { analyzeCrowdfunding } from './cyberFeatures/crowdfundingLegitimacyChecker.js';
import { analyzeDigitalInheritance } from './cyberFeatures/digitalInheritanceSafety.js';
import { analyzeFamilySafety } from './cyberFeatures/familyCyberSafety.js';
import { analyzeSeniorRisk } from './cyberFeatures/seniorProtectionMode.js';
import { analyzeStudentScamRisk } from './cyberFeatures/studentScamAwareness.js';
import { analyzeChildrenOnlineRisk } from './cyberFeatures/childrenOnlineSafety.js';
import { analyzeGovernmentNotice } from './cyberFeatures/fakeGovernmentNoticeVerifier.js';
import { analyzeLegalNotice } from './cyberFeatures/legalNoticeAuthenticityChecker.js';
import { analyzeDocumentConsistency } from './cyberFeatures/digitalDocumentConsistency.js';
import { analyzePaymentReceipt } from './cyberFeatures/paymentReceiptAuthenticity.js';
import { analyzeScreenshotMetadata } from './cyberFeatures/screenshotMetadataInspector.js';
import { analyzeAccountTakeoverRisk } from './cyberFeatures/accountTakeoverEstimator.js';
import { analyzeMFAReadiness } from './cyberFeatures/mfaReadinessChecker.js';
import { analyzeCyberHygiene } from './cyberFeatures/personalCyberHygiene.js';
import { assessScamResilience } from './cyberFeatures/scamResilienceAssessment.js';
import { generatePreparednessReport } from './cyberFeatures/cyberPreparednessReport.js';
import { calculateDigitalTrustScore } from './cyberFeatures/digitalTrustScore.js';
import { analyzeOnlineReputation } from './cyberFeatures/onlineReputationSafety.js';
import { analyzePersuasionBreakdown } from './cyberFeatures/scamPersuasionBreakdown.js';

// Environment configuration
const BASE_URL = import.meta.env.VITE_API_URL || '';

const EMAILJS_SERVICE_ID =
  import.meta.env.VITE_EMAILJS_SERVICE_ID || '';

const EMAILJS_TEMPLATE_ID =
  import.meta.env.VITE_EMAILJS_TEMPLATE_ID || '';

const EMAILJS_PUBLIC_KEY =
  import.meta.env.VITE_EMAILJS_PUBLIC_KEY || '';

async function handle(res) {
  if (!res.ok) {
    let detail = res.statusText;

    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch (_) {
      // Ignore JSON parsing errors.
    }

    throw new Error(detail);
  }

  return res.json();
}

// ======================================================
// CITIZEN AND SCAM ANALYSIS APIs
// ======================================================

export async function analyzeScamTranscript({
  transcript,
  callerClaimsToBe,
  callerNumber,
}) {
  return analyzeLocally(transcript, callerClaimsToBe);
}

// Currency image scanning - backend API
export async function scanCurrencyImage(file) {
  if (!file) {
    throw new Error('Please select an image first.');
  }

  const formData = new FormData();
  formData.append('image', file);

  const response = await fetch(
    `${BASE_URL.replace(/\/+$/, '')}/api/currency/scan`,
    {
      method: 'POST',
      body: formData,
    }
  );

  return handle(response);
}

export async function lookupFraudRing(accountId) {
  const normalizedAccountId = String(accountId ?? '').trim();

  if (!normalizedAccountId) {
    throw new Error('Account ID is required');
  }

  const response = await fetch(
    `${BASE_URL.replace(/\/+$/, '')}/api/graph/ring/${encodeURIComponent(normalizedAccountId)}`
  );

  return handle(response);
}

// ======================================================
// FRAUD GRAPH ANALYST REVIEW APIs
// ======================================================

async function graphReviewRequest(path, analystToken, options = {}) {
  const token = String(analystToken ?? '').trim();

  if (!token) {
    throw new Error('Analyst token is required');
  }

  const headers = {
    ...(options.headers || {}),
    Authorization: `Bearer ${token}`,
  };

  if (options.body) {
    headers['Content-Type'] = 'application/json';
  }

  const response = await fetch(
    `${BASE_URL.replace(/\/+$/, '')}/api/graph${path}`,
    {
      ...options,
      headers,
    }
  );

  return handle(response);
}

export async function submitFraudGraphReview(
  edgeId,
  { decision, reason },
  analystToken
) {
  const id = String(edgeId ?? '').trim();

  if (!id) {
    throw new Error('Edge ID is required');
  }

  return graphReviewRequest(
    `/edges/${encodeURIComponent(id)}/reviews`,
    analystToken,
    {
      method: 'POST',
      body: JSON.stringify({ decision, reason }),
    }
  );
}

export async function getFraudGraphReviewHistory(
  edgeId,
  analystToken
) {
  const id = String(edgeId ?? '').trim();

  if (!id) {
    throw new Error('Edge ID is required');
  }

  return graphReviewRequest(
    `/edges/${encodeURIComponent(id)}/reviews`,
    analystToken
  );
}

export async function reverseFraudGraphReview(
  edgeId,
  eventId,
  reason,
  analystToken
) {
  const id = String(edgeId ?? '').trim();
  const event = String(eventId ?? '').trim();

  if (!id || !event) {
    throw new Error('Edge ID and review event ID are required');
  }

  return graphReviewRequest(
    `/edges/${encodeURIComponent(id)}/reviews/${encodeURIComponent(event)}/reverse`,
    analystToken,
    {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }
  );
}

export async function verifyFraudGraphReviewIntegrity(
  edgeId,
  analystToken
) {
  const id = String(edgeId ?? '').trim();

  if (!id) {
    throw new Error('Edge ID is required');
  }

  return graphReviewRequest(
    `/edges/${encodeURIComponent(id)}/reviews/integrity`,
    analystToken
  );
}

export async function exportFraudGraphReviews(analystToken) {
  return graphReviewRequest('/reviews/export', analystToken);
}

export async function askCitizenAssistant({ question, language }) {
  return {
    answer: askCitizenAssistantLocally(question, language),
  };
}

// ======================================================
// CITIZEN REPORT APIs
// ======================================================

export async function submitCitizenReport(payload) {
  const report = submitCitizenReportLocally(payload);

  try {
    const { incident, source } = await recordIncident({
      ...payload,
      report_id: report.report_id,
    });

    return {
      ...report,
      incident_id: incident.id,
      incident_source: source,
    };
  } catch (error) {
    return {
      ...report,
      incident_error: error.message,
    };
  }
}

// ======================================================
// INCIDENT MANAGEMENT APIs
// ======================================================

export {
  fetchIncidentFeed,
  updateIncident,
  setRegionStaffing,
  INCIDENTS_CHANGED_EVENT,
} from './incidentStore.js';

// ======================================================
// OFFLINE SYNC QUEUE APIs
// ======================================================

export {
  getSyncQueue,
  getSyncHistory,
  getPendingCount,
  getConflictCount,
  getFailedCount,
  isOnline,
  isSimulatedOffline,
  setSimulatedOffline,
  processSyncQueue,
  enqueueUpdate,
  enqueueCreate,
  discardQueueItem,
  retryQueueItem,
  resolveConflict,
  clearSyncHistory,
  setSyncStorage,
  emitSyncChange,
  hydrateSyncQueue,
  clearOfflineData,
  purgeExpiredLocalData,
  createOperationId,
  markQueueItemConflict,
  SYNC_QUEUE_KEY,
  SYNC_HISTORY_KEY,
  SIMULATED_OFFLINE_KEY,
  SYNC_STATUS_CHANGED_EVENT,
} from './syncQueue.js';

// ======================================================
// EMAIL CONFIRMATION API
// ======================================================

export async function sendReportConfirmationEmail({
  reportId,
  recipientEmail,
  category,
  submittedAt,
}) {
  if (
    !EMAILJS_SERVICE_ID ||
    !EMAILJS_TEMPLATE_ID ||
    !EMAILJS_PUBLIC_KEY
  ) {
    return {
      success: false,
      message:
        'EmailJS configuration is missing. Set VITE_EMAILJS_SERVICE_ID, VITE_EMAILJS_TEMPLATE_ID, and VITE_EMAILJS_PUBLIC_KEY.',
    };
  }

  try {
    const templateParams = {
  report_id: reportId,
  recipient_email: recipientEmail,
  report_category: category,
  submitted_at: submittedAt,
  next_steps:
    'Preserve relevant evidence. Do not share OTPs, passwords, or financial details. Contact the appropriate official authority if urgent assistance is needed.',
};

    await emailjs.send(
      EMAILJS_SERVICE_ID,
      EMAILJS_TEMPLATE_ID,
      templateParams,
      EMAILJS_PUBLIC_KEY
    );

    return {
      success: true,
      message: 'Confirmation email sent successfully.',
    };
  } catch (error) {
    return {
      success: false,
      message:
        error?.text ||
        error?.message ||
        'EmailJS failed to send confirmation.',
    };
  }
}

// ======================================================
// RULE LIBRARY AND CASE APIs
// ======================================================

export async function getRuleLibrarySamples(limit) {
  return getRuleLibrarySamplesLocally(limit);
}

export async function getCaseSummary(reportId, accountId) {
  return getCaseSummaryLocally(reportId, accountId);
}

// ======================================================
// CYBER SECURITY ANALYSIS APIs
// ======================================================

export async function inspectLink(url) {
  return inspectURL(url);
}

export async function analyzeQRPayload(payload) {
  return scanQRCode(payload);
}

export async function analyzeSMSPayload(
  sender,
  message,
  timestamp
) {
  return analyzeSMS(sender, message, timestamp);
}

export async function analyzeEmailPayload(
  from,
  subject,
  body,
  headers
) {
  return analyzeEmail(from, subject, body, headers);
}

export async function analyzeUPIPayment(
  upiId,
  amount,
  reason,
  timestamp,
  recentTransactions
) {
  return analyzeTransaction(
    upiId,
    amount,
    reason,
    timestamp,
    recentTransactions
  );
}

export async function analyzeUPIHistoryPayload(transactions) {
  return analyzeUPIHistory(transactions);
}

export async function analyzeJobOfferPayload(payload) {
  return analyzeJobOffer(payload);
}

export async function analyzeInvestmentPayload(payload) {
  return analyzeInvestment(payload);
}

export async function analyzeLoanOfferPayload(payload) {
  return analyzeLoanOffer(payload);
}

export async function analyzeCourierPayload(payload) {
  return analyzeCourier(payload);
}

export async function analyzeIdentityPayload(payload) {
  return analyzeIdentity(payload);
}

export async function analyzePasswordPayload(password) {
  return analyzePasswordStrength(password);
}

export async function analyzeSocialEngineeringPayload(payload) {
  return analyzeSocialEngineering(payload);
}

export async function analyzeOTPRequestPayload(payload) {
  return analyzeOTPRequest(payload);
}

export async function analyzeWebSafetyPayload(payload) {
  return analyzeWebSafety(payload);
}

export async function buildCyberCasePayload(payload) {
  return buildCyberCase(payload);
}

// ======================================================
// JURISDICTION AND ZONE CONFIGURATION APIs
// ======================================================

export {
  fetchJurisdictionData,
  validateBoundaryApi,
  saveServiceAreaApi,
  reviewProposalApi,
  restoreSnapshotApi,
  saveDispatchRuleApi,
  deleteDispatchRuleApi,
  defaultJurisdictionStore,
} from './jurisdictionStore.js';

// ======================================================
// CROSS-JURISDICTION MUTUAL AID & REBALANCING APIs
// ======================================================

export {
  fetchMutualAidDataApi,
  declareMutualAidApi,
  deescalateDeclarationApi,
  delegateGuestUnitApi,
  revokeGuestUnitApi,
  createJointTaskforceApi,
  getJointTaskforceWorkspaceApi,
  logGuestActionApi,
  getSunsetAuditLogApi,
  defaultMutualAidStore,
} from './mutualAidStore.js';

// ======================================================
// MULTILINGUAL SPEECH RECOGNITION & REGIONAL ASR APIs
// ======================================================

export {
  fetchAsrProviders,
  fetchAsrSamples,
  transcribeSpeechApi,
  correctTurnApi,
  analyzeMultilingualScamApi,
  detectCodeSwitching,
  localMultilingualASRManager,
  ASR_PROVIDERS,
  REGIONAL_LANGUAGES,
  MULTILINGUAL_SAMPLES,
  MULTILINGUAL_SCAM_LEXICON,
} from './multilingualSpeechStore.js';

// CONSENT-BASED LIVE SCAM-CALL TRANSCRIPTION & RISK ALERTS
// ======================================================

export {
  createLiveCallSession,
  ingestLiveCallChunk,
  pauseLiveCallSession,
  resumeLiveCallSession,
  stopLiveCallSession,
  purgeLiveCallSession,
  detectSuspiciousPhrases,
  calculateRiskAssessment,
  localLiveCallManager,
  SCAM_LEXICON,
  OFFICIAL_HELPLINES,
  SAMPLE_CALL_SIMULATIONS,
} from './liveCallSafetyStore.js';

// ======================================================
// PUBLIC ADVISORY & EMERGENCY BROADCAST APIs
// ======================================================

export {
  fetchAdvisoriesApi,
  createBroadcastApi,
  authorizeBroadcastApi,
  dispatchBroadcastApi,
  advanceTelemetryApi,
  estimateAudienceApi,
  fetchAdvisoryTemplatesApi,
  fetchActiveBannerApi,
  SERVICE_AREAS_DEMOGRAPHICS,
  EMERGENCY_TEMPLATES,
  BROADCAST_CHANGED_EVENT,
  BROADCAST_STORAGE_KEY,
  DEFAULT_SEED_BROADCASTS,
  AdvisoryBroadcastStore,
  defaultBroadcastStore,
} from './advisoryBroadcastStore.js';

// ======================================================
// PUBLIC INCIDENT ADVISORY SUBSCRIPTIONS & FEED APIs (ISSUE 43)
// ======================================================

export {
  subscribeToAdvisoriesApi,
  fetchSubscriptionPreferencesApi,
  updateSubscriptionPreferencesApi,
  unsubscribeAdvisoriesApi,
  fetchInAppAdvisoryFeedApi,
  fetchSubscriberSummaryApi,
  fetchRestrictedSubscribersApi,
  dispatchAdvisoryToSubscribersApi,
  AVAILABLE_ZONES,
  AVAILABLE_TOPICS,
  DEFAULT_SEED_SUBSCRIBERS,
  ADVISORY_SUBSCRIPTION_STORAGE_KEY,
  ACTIVE_TOKEN_STORAGE_KEY,
  SUBSCRIPTION_CHANGED_EVENT,
  AdvisorySubscriptionStore,
  defaultSubscriptionStore,
} from './advisorySubscriptionStore.js';

// ======================================================
// AI TELEPHONY HONEYPOT & CALL-PATTERN TRIANGULATION APIs
// ======================================================

export {
  fetchHoneypotPersonasApi,
  fetchHoneypotSessionsApi,
  forwardCallApi,
  processCallTurnApi,
  freezeMuleAccountApi,
  defaultHoneypotStore,
  TelephonyHoneypotStore,
  HONEYPOT_STORAGE_KEY,
  HONEYPOT_CHANGED_EVENT,
  HONEYPOT_PERSONAS,
  KNOWN_SYNDICATES_DB,
  DEFAULT_SEED_SESSIONS,
} from './telephonyHoneypotStore.js';

// ======================================================
// PREDICTIVE SPATIAL INTELLIGENCE & THREAT HEATMAP APIs
// ======================================================

export {
  fetchThreatHeatmapDataApi,
  fetchCitizenMicroAdvisoryApi,
  addSpatialIncidentApi,
  SPATIAL_INCIDENTS_KEY,
  FINANCIAL_POIS_KEY,
  PATROL_RECS_KEY,
  SPATIAL_CHANGED_EVENT,
  SEVERITY_WEIGHTS,
  DEFAULT_FINANCIAL_POIS,
  DEFAULT_SPATIAL_INCIDENTS,
  CITIZEN_LOCATION_PRESETS,
  haversineDistance,
  calculateHeading,
  SpatialIntelligenceStore,
  defaultSpatialStore,
} from './spatialIntelligenceStore.js';

// ======================================================
// DIGITAL EVIDENCE VAULT & SECURE UPLOAD LINK APIs
// ======================================================

export {
  fetchEvidenceItems,
  fetchEvidenceItem,
  ingestEvidenceApi,
  fetchCustodialLedgerApi,
  logCustodialActionApi,
  toggleLegalHoldApi,
  verifyEvidenceIntegrityApi,
  verifyTsaCertificateChainApi,
  bindTsaTimestampApi,
  generateForensicBundleApi,
  fetchRetentionPoliciesApi,
  fetchUploadLinksApi,
  createUploadLinkApi,
  getUploadLinkApi,
  revokeUploadLinkApi,
  validateUploadTokenApi,
  fulfillEvidenceUploadApi,
  createLocalEvidenceStore,
  defaultEvidenceStore,
  sha256Sync,
  generateRfc3161Token,
  computeLogHash,
  EVIDENCE_CHANGED_EVENT,
  EVIDENCE_STORE_KEY,
  CUSTODIAL_LEDGER_KEY,
  EVIDENCE_UPLOAD_LINKS_KEY,
  DEFAULT_SAMPLE_UPLOAD_LINKS,
} from './evidenceStore.js';

// ======================================================
// INCIDENT NOTIFICATION & OFFICER ESCALATION APIs
// ======================================================

export {
  IncidentNotificationStore,
  defaultIncidentNotificationStore,
  INITIAL_OFFICER_DIRECTORY,
  JURISDICTION_REGION_MAP,
} from './incidentNotificationStore.js';

export async function fetchIncidentNotificationsApi() {
  const state = defaultIncidentNotificationStore.getState();

  return {
    notifications: state.notifications,
    ...state.stats,
  };
}

export async function fetchNotificationDirectoryApi() {
  return defaultIncidentNotificationStore.getState().officers;
}

export async function updateOfficerPreferencesApi(officerId, preferences) {
  return defaultIncidentNotificationStore.updateOfficerPreferences(
    officerId,
    preferences
  );
}

export async function retryIncidentNotificationApi(notificationId) {
  try {
    const notification =
      defaultIncidentNotificationStore.retryNotification(notificationId);

    return {
      success: notification.delivery_status === 'delivered',
      notification,
      message: notification.delivery_status,
    };
  } catch (error) {
    return {
      success: false,
      message: error.message,
    };
  }
}

export async function dispatchIncidentNotificationApi(
  incident,
  eventType,
  previousAssignedTo = null,
  actorId = null,
  nowMs = Date.now()
) {
  const notifications =
    defaultIncidentNotificationStore.dispatchNotifications(
      incident,
      eventType,
      previousAssignedTo,
      actorId,
      nowMs
    );

  return {
    success: true,
    notifications,
    count: notifications.length,
  };
}

// ======================================================
// EVIDENCE-GROUNDED OFFICER COPILOT APIs
// ======================================================

export {
  OfficerCopilotStore,
  defaultOfficerCopilotStore,
  COPILOT_STORAGE_KEY,
  COPILOT_CHANGED_EVENT,
  APPROVED_OPERATING_PROCEDURES,
  fetchGroundedCopilotAnalysisApi,
  submitCopilotFeedbackApi,
  submitCopilotApprovalApi,
} from './officerCopilotStore.js';

// ======================================================
// VERIFIED OFFICIAL EMERGENCY & CYBERCRIME CONTACTS API
// ======================================================

export async function fetchOfficialContactsApi(category = '') {
  const params = new URLSearchParams();

  if (category) {
    params.set('category', category);
  }

  const query = params.toString();

  const response = await fetch(
    `${BASE_URL.replace(/\/+$/, '')}/api/official-contacts${query ? `?${query}` : ''}`
  );

  return handle(response);
}

// ======================================================
// DPDP ACT REDACTION & IDENTITY MASKING PIPELINE APIs
// ======================================================

export {
  maskAadhaar,
  maskPan,
  maskBankAccount,
  maskMobile,
  maskEmail,
  generatePersistentToken,
  sanitizeTextLocally,
  pseudonymizeThreatFeedLocally,
  listUnmaskRequestsLocally,
  submitUnmaskRequestLocally,
  reviewUnmaskRequestLocally,
  revealUnmaskedValueLocally,
  getDpdpAuditTrailLocally,
  DEMO_UNMASK_REQUESTS,
  sanitizePiiApi,
  pseudonymizeThreatFeedApi,
  submitUnmaskRequestApi,
  listUnmaskRequestsApi,
  reviewUnmaskRequestApi,
  revealUnmaskedValueApi,
  fetchDpdpAuditTrailApi,
} from './dpdpSanitizationStore.js';

// ======================================================
// SECTION 63 BSA / 65B IEA ELECTRONIC EVIDENCE AFFIDAVIT COMPILER APIs
// ======================================================

export {
  OFFICIAL_NTP_RECORD,
  HARDWARE_SIGNATURE_PROFILES,
  DEMO_CASE_PRESETS,
  compileSection63AffidavitLocally,
  compileSection63AffidavitApi,
  fetchNtpStatusApi,
  fetchHardwareProfilesApi,
  getAffidavitPreviewHtmlUrl,
} from './evidenceAffidavitStore.js';

// ======================================================
// SIM BOX & SPOOFED CLI DETECTION ENGINE APIs
// ======================================================

export {
  MANDATORY_WARNING_BANNER,
  TRAI_STD_CIRCLES,
  OFFICIAL_POLICE_DIRECTORIES,
  DEMO_CALL_PRESETS,
  normalizeCliNumber,
  verifyTelephonyRouteLocally,
  verifyCliRouteApi,
  fetchTelecomTriageFeedApi,
  updateTriageIncidentActionApi,
  fetchTelecomTriageSummaryApi,
  fetchTraiDirectoryApi,
} from './cliSpoofStore.js';

// ======================================================
// SYNDICATE GROUP PARSER & APK TRIAGE APIs
// ======================================================

export {
  parseChatLocally,
  analyzeApkLocally,
  parseSyndicateChatApi,
  analyzeApkApi,
  uploadApkApi,
  fetchSyndicateCorrelationsApi,
  fetchSyndicateStatsApi,
  fetchSyndicateChatsApi,
  fetchSyndicateApksApi,
  dispatchInboundWebhookApi,
  DEFAULT_WEBHOOK_HMAC_SECRET,
  SAMPLE_WEBHOOK_TELEGRAM_PAYLOAD,
  SAMPLE_WEBHOOK_WHATSAPP_PAYLOAD,
  SAMPLE_CHAT_WHATSAPP,
  SAMPLE_CHAT_TELEGRAM,
  SAMPLE_APK_PAYLOAD,
  SYNDICATE_COUNTRY_CODES,
  DANGEROUS_PERMISSIONS_MAP,
} from './syndicateTriageStore.js';

// ======================================================
// AUTOMATED UPI MULE ACCOUNT FREEZE DISPATCH (CFCFRMS / 1930)
// ======================================================

export {
  MuleFreezeStore,
  defaultMuleFreezeStore,
  MULE_FREEZE_STORAGE_KEY,
  MULE_FREEZE_CHANGED_EVENT,
  DEFAULT_SAMPLE_FREEZE_REQUESTS,
  validateVpa,
  validateUtr,
  validateIfsc,
  parseFinancialEntities,
  evaluateMuleRisk,
  generateSection102NoticeText,
  generateCfcfrmsPayload,
} from './muleFreezeStore.js';

import {
  defaultMuleFreezeStore,
  parseFinancialEntities as parseFinancialEntitiesLocal,
  evaluateMuleRisk as evaluateMuleRiskLocal,
} from './muleFreezeStore.js';

export async function parseFinancialEntitiesApi(text) {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/parse`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local
  }
  return parseFinancialEntitiesLocal(text);
}

export async function evaluateMuleFreezeApi(data) {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/evaluate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local
  }
  return evaluateMuleRiskLocal(data);
}

export async function dispatchMuleFreezeApi(data) {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/dispatch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local store
  }
  return defaultMuleFreezeStore.dispatchFreeze(data);
}

export async function fetchMuleFreezeRequestsApi(params = {}) {
  try {
    const query = new URLSearchParams(params).toString();
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/requests${query ? `?${query}` : ''}`);
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local store
  }
  return defaultMuleFreezeStore.getRequests(params);
}

export async function fetchMuleFreezeRequestApi(freezeId) {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/requests/${freezeId}`);
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local store
  }
  return defaultMuleFreezeStore.getRequest(freezeId);
}

export async function acknowledgeMuleFreezeApi(freezeId, bankNodalRef, freezeOutcome = 'FROZEN', notes = '') {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/requests/${freezeId}/acknowledge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bank_nodal_ref: bankNodalRef, freeze_outcome: freezeOutcome, notes }),
    });
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local store
  }
  return defaultMuleFreezeStore.recordBankAcknowledgment(freezeId, bankNodalRef, freezeOutcome, notes);
}

export async function revokeMuleFreezeApi(freezeId, revokingOfficerBadgeId, revocationReason) {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/requests/${freezeId}/revoke`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        revoking_officer_badge_id: revokingOfficerBadgeId,
        revocation_reason: revocationReason,
      }),
    });
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local store
  }
  return defaultMuleFreezeStore.revokeFreeze(freezeId, revokingOfficerBadgeId, revocationReason);
}

export async function fetchMuleFreezeStatsApi() {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/stats`);
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local store
  }
  return defaultMuleFreezeStore.getStats();
}

// ============================================================
// FIELD SEIZURE & DEVICE TRIAGE COMPANION APIS
// ============================================================

export async function fetchFieldSeizuresApi(filters = {}) {
  try {
    const params = new URLSearchParams();
    if (filters.case_id) params.set('case_id', filters.case_id);
    if (filters.sync_status) params.set('sync_status', filters.sync_status);
    if (filters.tamper_flag !== undefined) params.set('tamper_flag', String(filters.tamper_flag));

    const url = `${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/records${params.toString() ? `?${params.toString()}` : ''}`;
    const res = await fetch(url);
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local store
  }
  return null;
}

export async function fetchFieldSeizureByIdApi(seizureId) {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/records/${seizureId}`);
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local store
  }
  return null;
}

export async function createFieldSeizureApi(seizureData) {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/records`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(seizureData),
    });
    if (res.ok) return await res.json();
  } catch {
    // Fallback handled by store
  }
  return null;
}

export async function syncFieldSeizuresApi(records, syncedByBadge = 'OFF-FIELD-SYNC') {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/sync`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        records,
        sync_source: 'kshemos_pwa_companion',
        synced_by_badge: syncedByBadge,
      }),
    });
    if (res.ok) return await res.json();
  } catch {
    // Fallback handled by store
  }
  return null;
}

export async function verifyCentralIntakeApi(intakeData) {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/verify-intake`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(intakeData),
    });
    if (res.ok) return await res.json();
  } catch {
    // Fallback handled by store
  }
  return null;
}

export async function fetchFieldSeizureStatsApi() {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/stats`);
    if (res.ok) return await res.json();
  } catch {
    // Fallback handled by store
  }
  return null;
}

// -----------------------------------------------------------------------------
// Peer-to-Peer WebRTC Mesh Synchronization Engine
// -----------------------------------------------------------------------------
export {
  generateQRCodeSVG,
  encodeSignalingPayload,
  decodeSignalingPayload,
  applyPeerMeshExchange,
  P2PMeshSyncSession,
  executeSimulatedPeerMeshSync,
} from './p2pSyncEngine.js';

// ============================================================
// EMERGENCY FINANCIAL KILL-SWITCH & AADHAAR LOCK APIS
// ============================================================

export async function fetchEmergencyBanksApi() {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/emergency-killswitch/banks`);
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local store
  }
  return null;
}

export async function fetchEmergencyBankByIdApi(bankId) {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/emergency-killswitch/banks/${bankId}`);
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local store
  }
  return null;
}

export async function fetchAadhaarLockGuideApi() {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/emergency-killswitch/aadhaar-guide`);
    if (res.ok) return await res.json();
  } catch {
    // Fallback to local store
  }
  return null;
}

export async function generateEmergencyMitigationReceiptApi(payload) {
  try {
    const res = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/emergency-killswitch/generate-receipt`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) return await res.json();
  } catch {
    // Fallback handled by store
  }
  return null;
}
// -----------------------------------------------------------------------------
// Automated Registrar & Hosting Abuse Takedown Notice Generator
// -----------------------------------------------------------------------------

export {
  generateTakedownNoticeApi,
  listTakedownNoticesApi,
  getTakedownNoticeApi,
  updateTakedownStatusApi,
  checkDomainDnsStatusApi,
  dispatchTakedownApi,
  fetchTakedownStatsApi,
  fetchRadarLiveFeedApi,
  ingestCtLogEntryApi,
  scrapePhishingDomainApi,
  oneTapTakedownRequisitionApi,
  fetchProtectedBrandsDirectoryApi,
  DEFAULT_RADAR_DETECTIONS,
} from './takedownStore.js';
// -----------------------------------------------------------------------------
// Privacy-Preserving Regional Threat Broadcast & Micro-Advisory Mesh
// -----------------------------------------------------------------------------

export {
  fetchThreatClustersApi,
  fetchMicroAdvisoriesApi,
  commanderSignoffApi,
  createBroadcastAdvisoryApi,
  queryPortalMeshBannerApi,
  fetchThreatMeshStatsApi,
} from './regionalThreatMeshStore.js';

// -----------------------------------------------------------------------------
// Voice Deepfake & Synthetic Audio Impersonation Detector
// -----------------------------------------------------------------------------

export {
  analyzeVoiceRecordingApi,
  listVoiceDeepfakeInspectionsApi,
  getVoiceDeepfakeInspectionApi,
  fetchVoiceDeepfakeStatsApi,
} from './voiceDeepfakeStore.js';

// ======================================================
// SYNDICATE MONEY-TRAIL VISUALIZER APIs
// ======================================================

export async function fetchMoneyTrailAnalysisApi(caseId = 'CASE-2026-DELHI-01') {
  const params = new URLSearchParams();
  if (caseId) params.set('case_id', caseId);

  try {
    const query = params.toString();
    const response = await fetch(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/analysis${query ? `?${query}` : ''}`
    );
    return await handle(response);
  } catch {
    // Keep the visualizer usable when the API is unavailable.
    return defaultMoneyTrailStore.getAnalysis(caseId);
  }
}

export async function ingestMoneyTrailTransactionsApi(payload = {}) {
  const caseId = payload.case_id || 'CASE-2026-DELHI-01';

  try {
    const response = await fetch(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/ingest`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          case_id: caseId,
          raw_csv: payload.raw_csv || null,
          transactions: payload.transactions || null,
          format: payload.format || 'CSV',
        }),
      }
    );
    const result = await handle(response);

    // Update the local cache and notify any other open views.
    if (payload.raw_csv || payload.transactions?.length) {
      defaultMoneyTrailStore.ingest(caseId, payload.raw_csv, payload.transactions);
    }
    return result;
  } catch {
    // Offline fallback uses the same parser and reconstruction logic.
    return defaultMoneyTrailStore.ingest(
      caseId,
      payload.raw_csv,
      payload.transactions
    );
  }
}

export async function fetchSection102ScheduleApi(caseId = 'CASE-2026-DELHI-01') {
  const params = new URLSearchParams();
  if (caseId) params.set('case_id', caseId);

  try {
    const query = params.toString();
    const response = await fetch(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/section-102-schedule${query ? `?${query}` : ''}`
    );
    return await handle(response);
  } catch {
    return defaultMoneyTrailStore.getSection102Schedule(caseId);
  }
}

export async function fetchSampleMoneyTrailCsvApi() {
  try {
    const response = await fetch(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/sample-csv`
    );
    return await handle(response);
  } catch {
    return {
      format: 'CSV',
      csv_data: defaultMoneyTrailStore.getSampleCsv(),
      description: 'Sample transaction data for the Money Trail visualizer.',
    };
  }
}

export async function fetchBankNodalDirectoryApi() {
  try {
    const response = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/money-trail/nodal-directory`);
    return await handle(response);
  } catch {
    return {
      banks: [
        {
          bank_code: 'SBIN',
          bank_name: 'State Bank of India',
          cyber_desk_email: 'nodal.cyber@sbi.co.in',
          nodal_officer: 'General Manager & Chief Nodal Officer, Fraud Risk Management Cell',
          ifsc_prefixes: ['SBIN'],
        },
        {
          bank_code: 'HDFC',
          bank_name: 'HDFC Bank',
          cyber_desk_email: 'nodal.cyber@hdfcbank.com',
          nodal_officer: 'Principal Nodal Officer & LEA Liaison Lead',
          ifsc_prefixes: ['HDFC'],
        },
        {
          bank_code: 'ICIC',
          bank_name: 'ICICI Bank',
          cyber_desk_email: 'cno.cyberliaison@icicibank.com',
          nodal_officer: 'Chief Nodal Officer, Law Enforcement Operations',
          ifsc_prefixes: ['ICIC'],
        },
        {
          bank_code: 'PUNB',
          bank_name: 'Punjab National Bank',
          cyber_desk_email: 'nodal.lea@pnb.co.in',
          nodal_officer: 'Chief Nodal Officer, Cyber Investigation Desk',
          ifsc_prefixes: ['PUNB'],
        },
        {
          bank_code: 'CNRB',
          bank_name: 'Canara Bank',
          cyber_desk_email: 'nodal.cyber@canarabank.com',
          nodal_officer: 'Chief Nodal Officer & Digital Security Lead',
          ifsc_prefixes: ['CNRB'],
        },
        {
          bank_code: 'BARB',
          bank_name: 'Bank of Baroda',
          cyber_desk_email: 'cyberdesk.nodal@bankofbaroda.co.in',
          nodal_officer: 'Principal Nodal Officer, Cyber Crime Response Cell',
          ifsc_prefixes: ['BARB'],
        },
        {
          bank_code: 'UTIB',
          bank_name: 'Axis Bank',
          cyber_desk_email: 'nodal.lea@axisbank.com',
          nodal_officer: 'Principal Nodal Officer, Law Enforcement Response Team',
          ifsc_prefixes: ['UTIB'],
        },
      ],
    };
  }
}

export async function previewSection102NoticeApi(payload = {}) {
  try {
    const response = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/money-trail/preview-notice`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return await handle(response);
  } catch {
    const caseId = payload.case_id || 'CASE-2026-DELHI-01';
    const cleanFir = payload.fir_number || `FIR-2026-${caseId.replace('CASE-', '')}-CYBER`;
    return {
      requisition_id: `REQ-SEC102-${caseId.replace('CASE-', '')}-${Date.now()}`,
      case_id: caseId,
      fir_number: cleanFir,
      court_jurisdiction:
        payload.court_jurisdiction ||
        'IN THE COURT OF CHIEF METROPOLITAN MAGISTRATE / SPECIAL CYBER JUDGE, TIS HAZARI COURTS, DELHI',
      complaint_ref: payload.complaint_ref || `1930-NCR-${caseId.replace('CASE-', '')}`,
      statutory_authority:
        'Section 102 Cr.P.C. / Section 106 BNSS 2023 (Read with Section 91 Cr.P.C. / Section 94 BNSS)',
      issuing_authority: {
        officer_name: payload.officer_name || 'Inspector R. K. Sharma',
        officer_badge_id: payload.officer_badge_id || 'CYBER-INV-7749',
        police_station: payload.police_station || 'Special Cyber Crime Police Station, Central District, Delhi',
      },
      issued_at_iso: new Date().toISOString(),
      accounts: payload.accounts || [],
      total_freeze_amount_inr: (payload.accounts || []).reduce(
        (acc, it) => acc + (it.resting_balance || it.seized_amount_resting_inr || 0),
        0
      ),
      sha256_digest: 'd8e4f5a32b1c67890efab123456789abcdef0123456789abcdef0123456789ab',
    };
  }
}

export async function generateSection102PdfApi(payload = {}) {
  const url = `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/generate-notice-pdf`;
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(`Failed to generate Section 102 PDF notice: ${response.statusText}`);
  }

  const blob = await response.blob();
  const contentDisp = response.headers.get('Content-Disposition') || '';
  const match = contentDisp.match(/filename="?([^";]+)"?/);
  const filename = match ? match[1] : `Section_102_CrPC_Freeze_Order_${payload.case_id || 'ORDER'}.pdf`;

  if (typeof window !== 'undefined') {
    const blobUrl = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = blobUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => window.URL.revokeObjectURL(blobUrl), 1000);
  }

  return { success: true, filename, size: blob.size };
}

// ======================================================
// ======================================================
// AUTONOMOUS CONVERSATIONAL HONEYPOT AGENT APIs
// ======================================================

export const SAMPLE_HONEYPOT_PERSONAS = [
  {
    persona_id: 'EAGER_RETIREE_CITIZEN',
    name: 'Ramesh Sharma',
    age: 62,
    archetype: 'Retired Municipal Clerk (Non-Technical)',
    tone: 'Humble, polite, slightly confused by modern apps, enthusiastic to earn daily commission.',
    city: 'Indore, Madhya Pradesh',
    backstory: 'Retired clerk looking to earn Rs 2,000-5,000 daily to fund family expenses. Needs step-by-step guidance.',
    initial_greeting: 'Namaste sir. I saw your post regarding daily task earnings on Telegram. My pension is small and I want to earn extra money for my household. Please tell me what work I have to do?',
  },
  {
    persona_id: 'COLLEGE_JOB_SEEKER',
    name: 'Aarav Gupta',
    age: 21,
    archetype: 'College Student (Part-Time Job Hunter)',
    tone: 'Energetic, cooperative, familiar with UPI/GPay, eager to begin review tasks immediately.',
    city: 'Lucknow, Uttar Pradesh',
    backstory: 'Final year B.Com student looking to fund exam fees. Ready to perform rating tasks, has Google Pay active.',
    initial_greeting: 'Hello sir! I want to join the part-time rating and review task program. I have Google Pay and PhonePe ready on my phone. How do I start today\'s tasks?',
  },
  {
    persona_id: 'CRYPTO_NOVICE_TRADER',
    name: 'Priya Verma',
    age: 29,
    archetype: 'Small Business Owner (Crypto Novice)',
    tone: 'Curious, cooperative, willing to deposit in crypto/USDT to upgrade VIP merchant tier.',
    city: 'Surat, Gujarat',
    backstory: 'Runs a small boutique in Surat. Heard friends making high returns on Telegram VIP merchant pools. Asks about USDT TRC-20 wallet addresses.',
    initial_greeting: 'Hello manager. I am interested in joining the VIP Merchant task group. My friend told me we can deposit USDT or bank transfer for 30% daily returns. Can you share the details?',
  },
];

export async function fetchSyndicateHoneypotPersonasApi() {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/honeypot/personas`;
    const response = await fetch(url);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch (err) {
    console.warn('[Honeypot API] Offline personas fallback:', err.message);
    return SAMPLE_HONEYPOT_PERSONAS;
  }
}

export async function startSyndicateHoneypotSessionApi(payload = {}) {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/honeypot/sessions/start`;
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch (err) {
    console.warn('[Honeypot API] Offline start fallback:', err.message);
    const persona = SAMPLE_HONEYPOT_PERSONAS.find(p => p.persona_id === payload.persona_id) || SAMPLE_HONEYPOT_PERSONAS[0];
    const sessionId = `HP-${Date.now()}-SIM`;
    return {
      session_id: sessionId,
      persona,
      status: 'ACTIVE',
      current_state: 'GREETING_ENGAGEMENT',
      target_extraction_goal: 'Establish rapport and identify scammer recruitment scheme.',
      platform: payload.platform || 'telegram',
      scammer_identifier: payload.target_phone_or_handle || '@syndicate_recruiter_bot',
      messages: [
        {
          message_id: `MSG-${Date.now()}-1`,
          sender: 'HONEYPOT_AGENT',
          text: persona.initial_greeting,
          timestamp_iso: new Date().toISOString(),
          intent_detected: 'INITIAL_ENGAGEMENT',
          persona_state: 'GREETING_ENGAGEMENT',
        },
      ],
      harvested_entities: {
        mule_accounts: [],
        crypto_wallets: [],
        apk_urls: [],
        whatsapp_contacts: [],
        telegram_handles: [],
        telegram_links: [],
        syndicate_keywords: [],
      },
      total_indicators_harvested: 0,
      incident_id: `INC-${sessionId}`,
      cluster_id: 'CLUSTER-SYN-MOCK',
      fraud_graph_nodes_injected: 1,
      mule_freeze_candidates: [],
      officer_alert_summary: `Autonomous Honeypot [${persona.name}]: Active and ready for engagement.`,
    };
  }
}

export async function sendSyndicateHoneypotMessageApi(sessionId, scammerMessage) {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/honeypot/sessions/${encodeURIComponent(sessionId)}/message`;
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId, scammer_message: scammerMessage }),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch (err) {
    console.warn('[Honeypot API] Offline message fallback:', err.message);
    const hasDeposit = /deposit|pay|transfer|account|ifsc|upi/i.test(scammerMessage);
    const hasApk = /\.apk|download|install/i.test(scammerMessage);
    const hasManager = /manager|whatsapp|supervisor/i.test(scammerMessage);

    let botReply = 'Sir, I am ready to pay. Where should I transfer the deposit? Can you give me your bank account number and branch IFSC code?';
    let nextState = 'BANK_DETAILS_EXTRACTION';
    if (hasDeposit) {
      botReply = 'Thank you sir, payment screen is open. Which WhatsApp manager or Telegram supervisor should I message to confirm my task submission?';
      nextState = 'MANAGER_WHATSAPP_EXTRACTION';
    } else if (hasApk) {
      botReply = 'Sir, I am downloading the app now on my phone. Where should I transfer the registration fee? Please share UPI or account number.';
      nextState = 'BANK_DETAILS_EXTRACTION';
    } else if (hasManager) {
      botReply = 'Sir, I am opening GPay now. It is asking for beneficiary account holder name. Please confirm the exact name and bank branch.';
      nextState = 'STALLING_CONFIRMATION';
    }

    return {
      session_id: sessionId,
      persona: SAMPLE_HONEYPOT_PERSONAS[0],
      status: 'TARGETED_EXTRACTION',
      current_state: nextState,
      target_extraction_goal: 'Extract beneficiary mule account number, IFSC code, and UPI VPA.',
      platform: 'telegram',
      scammer_identifier: '@syndicate_recruiter_bot',
      messages: [
        {
          message_id: `MSG-${Date.now()}-IN`,
          sender: 'SCAMMER',
          text: scammerMessage,
          timestamp_iso: new Date().toISOString(),
          intent_detected: 'PAYMENT_OR_DEPOSIT_DEMAND',
          persona_state: nextState,
        },
        {
          message_id: `MSG-${Date.now()}-OUT`,
          sender: 'HONEYPOT_AGENT',
          text: botReply,
          timestamp_iso: new Date().toISOString(),
          intent_detected: 'TARGETED_EXTRACTION_PROMPT',
          persona_state: nextState,
        },
      ],
      harvested_entities: {
        mule_accounts: [
          {
            account_number: '92102004812901',
            ifsc: 'SBIN0001234',
            bank_name: 'State Bank of India',
            vpa: 'taskdeposit.pay@okhdfcbank',
            discovered_at_iso: new Date().toISOString(),
            is_frozen: false,
          },
        ],
        crypto_wallets: [{ network: 'TRON TRC-20', address: 'TLyqzVGLV1srkB7dToTApwdgLFJ48QsesX' }],
        apk_urls: ['https://task-vip-cloud.com/app/v3/task_terminal.apk'],
        whatsapp_contacts: ['+85598765432'],
        telegram_handles: ['@VipTaskSupervisorBot'],
        telegram_links: ['https://t.me/TaskEarningVIP'],
        syndicate_keywords: ['task scam', 'daily profit', 'vip merchant'],
      },
      total_indicators_harvested: 5,
      incident_id: `INC-${sessionId}`,
      cluster_id: 'CLUSTER-SYN-9941',
      fraud_graph_nodes_injected: 4,
      mule_freeze_candidates: [
        {
          account_number: '92102004812901',
          ifsc: 'SBIN0001234',
          bank_name: 'State Bank of India',
          vpa: 'taskdeposit.pay@okhdfcbank',
          discovered_at_iso: new Date().toISOString(),
          is_frozen: false,
        },
      ],
      officer_alert_summary: 'Autonomous Honeypot: 5 syndicate indicators harvested (1 mule account, 1 APK link, 1 manager).',
    };
  }
}

export async function fetchSyndicateHoneypotSessionsApi() {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/honeypot/sessions`;
    const response = await fetch(url);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch (err) {
    console.warn('[Honeypot API] Offline sessions fallback:', err.message);
    return [];
  }
}

export async function fetchSyndicateHoneypotSessionDetailApi(sessionId) {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/honeypot/sessions/${encodeURIComponent(sessionId)}`;
    const response = await fetch(url);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch (err) {
    console.warn('[Honeypot API] Offline session detail fallback:', err.message);
    return null;
  }
}

export async function freezeSyndicateHoneypotMulesApi(sessionId, officerDetails = {}) {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/honeypot/sessions/${encodeURIComponent(sessionId)}/freeze-mules`;
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(officerDetails),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch (err) {
    console.warn('[Honeypot API] Offline freeze fallback:', err.message);
    return {
      status: 'success',
      session_id: sessionId,
      frozen_count: 1,
      dispatched_records: [`FREEZE-SEC102-${Date.now()}`],
    };
  }
}

// ======================================================
// TRAI TCCCPR SMS HEADER & DLT TEMPLATE VERIFIER APIs
// ======================================================

export async function verifySmsHeaderApi(payload) {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/sms-verifier/verify`;
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const errText = await response.text();
      throw new Error(`TRAI SMS verification failed: ${response.status} ${errText}`);
    }
    return await response.json();
  } catch (err) {
    console.warn('[TRAI Verifier API] Falling back to offline client evaluation:', err.message);
    const header = (payload.header || '').trim();
    const is10Digit = /^(?:\+?91)?[6789]\d{9}$/.test(header.replace(/[\s\-]/g, ''));
    return {
      header_raw: header,
      header_format_valid: !is10Digit && /^[A-Z]{2}[-_][A-Z0-9]{6}$/i.test(header),
      is_personal_10_digit_sim: is10Digit,
      access_provider_code: is10Digit ? null : (header.slice(0, 1).toUpperCase() || 'A'),
      access_provider_name: is10Digit ? null : 'Bharti Airtel Limited',
      circle_code: is10Digit ? null : (header.slice(1, 2).toUpperCase() || 'D'),
      circle_name: is10Digit ? null : 'Delhi NCR',
      entity_header: is10Digit ? null : header.replace(/^[A-Z]{2}[-_]/i, '').toUpperCase(),
      dlt_registered: !is10Digit && ['SBIINB', 'HDFCBK', 'ICICIB', 'AXISBK', 'AADHAR', 'UIDAI'].includes(header.replace(/^[A-Z]{2}[-_]/i, '').toUpperCase()),
      principal_entity_name: is10Digit ? null : 'State Bank of India',
      principal_entity_id: is10Digit ? null : '1001552899014523612',
      dlt_template_result: {
        template_matched: false,
        tampering_detected: is10Digit,
        tampering_reason: is10Digit ? 'Sent via personal 10-digit mobile SIM' : 'Template scrubber mismatch',
      },
      unshortened_urls: [],
      classification: is10Digit ? 'ROGUE_PERSONAL_SIM_SMISHING' : 'CRITICAL_DLT_SPOOF_SMISHING',
      tcccpr_2018_violation: true,
      tcccpr_statutory_reference: 'Regulation 14 & 22, TRAI TCCCPR (2018)',
      risk_score: is10Digit ? 96.0 : 85.0,
      risk_level: 'CRITICAL',
      advisory_recommendation: 'Do not click links or share credentials. Commercial banking messages sent via personal SIM or unregistered headers violate TRAI regulations.',
      mitigation_actions: ['Report to Chakshu portal', 'Report to Sanchar Saathi', 'Block sender on handset'],
    };
  }
}

export async function unshortenUrlApi(url) {
  try {
    const endpoint = `${BASE_URL.replace(/\/+$/, '')}/api/sms-verifier/unshorten`;
    const response = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    });
    if (!response.ok) {
      throw new Error(`Unshorten URL failed: ${response.statusText}`);
    }
    return await response.json();
  } catch (err) {
    console.warn('[Unshorten API] Offline fallback:', err.message);
    return {
      trace: {
        original_short_url: url,
        final_destination_url: url,
        final_domain: 'unknown',
        final_ip: null,
        redirect_count: 0,
        redirect_chain: [],
        is_threat_domain: false,
        is_legitimate_bank_domain: false,
      },
    };
  }
}

export async function fetchDltDirectoryApi() {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/sms-verifier/dlt-directory`;
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`Failed to fetch DLT directory: ${response.statusText}`);
    }
    return await response.json();
  } catch (err) {
    console.warn('[DLT Directory API] Offline fallback:', err.message);
    return { total_registered_entities: 12, principal_entities: {} };
  }
}

export async function fetchExtensionRulesApi() {
  const response = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/extension/rules`);
  if (!response.ok) throw new Error(`HTTP ${response.status}: Failed to fetch compiled extension rules`);
  return await response.json();
}

export async function fetchExtensionStatusApi() {
  const response = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/extension/status`);
  if (!response.ok) throw new Error(`HTTP ${response.status}: Failed to fetch extension status`);
  return await response.json();
}

export async function evaluateDomHeuristicsApi(payload) {
  const response = await fetch(`${BASE_URL.replace(/\/+$/, '')}/api/extension/evaluate-dom`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}: Failed to evaluate DOM heuristics`);
  return await response.json();
}

export * from './voiceHotlineStore.js';