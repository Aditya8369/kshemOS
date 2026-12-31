import emailjs from '@emailjs/browser';

import { officerAuthHeaders, promptForOfficerToken } from './officerAuth.js';
import {
  fetchWithTimeout,
  isRequestInterruption,
} from './apiRequest.js';
import {
  analyzeScamTranscript as analyzeLocally,
  askCitizenAssistantLocally,
  submitCitizenReportLocally,
  getCaseSummaryLocally,
  getRuleLibrarySamplesLocally,
} from './ruleEngine.js';

import {
  sealNfcHardwareTokenLocally,
  verifyNfcHardwareTokenLocally,
  recordCustodyHandoverLocally,
  getCustodyLedgerLocally,
} from './fieldSeizureStore.js';

// Money-trail analysis and offline fallback store
import { defaultMoneyTrailStore } from './moneyTrailStore.js';
export { MONEY_TRAIL_CHANGED_EVENT } from './moneyTrailStore.js';
export { defaultMoneyTrailStore } from './moneyTrailStore.js';

export {
  getSecureDraftWriteStatus,
  retryFailedSecureDraftWrites,
  SECURE_DRAFT_WRITE_STATUS_CHANGED_EVENT,
} from './secureDraftStore.js';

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

function rethrowRequestInterruption(error) {
  if (isRequestInterruption(error)) {
    throw error;
  }
}

export function getOfficerAuthHeaders() {
  return officerAuthHeaders();
}

export async function authorizedFetch(url, options = {}) {
  const headers = {
    ...getOfficerAuthHeaders(),
    ...(options.headers || {}),
  };
  return fetchWithTimeout(url, { ...options, headers });
}

async function handle(res) {
  if (!res.ok) {
    let detail = res.statusText;

    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch (_) {
      // Ignore JSON parsing errors.
    }

    const retryAfter = res.headers?.get?.('Retry-After');
    if (res.status === 429 && retryAfter) {
      detail = `${detail} (Retry after ${retryAfter}s)`;
    }

    const error = new Error(detail);
    error.status = res.status;
    if (retryAfter) {
      error.retryAfter = Number(retryAfter);
    }
    throw error;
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
export async function scanCurrencyImage(file, requestOptions = {}) {
  if (!file) {
    throw new Error('Please select an image first.');
  }

  const formData = new FormData();
  formData.append('image', file);

  const response = await fetchWithTimeout(
    `${BASE_URL.replace(/\/+$/, '')}/api/currency/scan`,
    {
      ...requestOptions,
      method: 'POST',
      body: formData,
    }
  );

  return handle(response);
}

export async function lookupFraudRing(accountId, analystToken, requestOptions = {}) {
  const normalizedAccountId = String(accountId ?? '').trim();

  if (!normalizedAccountId) {
    throw new Error('Account ID is required');
  }

  return graphReviewRequest(
    `/ring/${encodeURIComponent(normalizedAccountId)}`,
    analystToken,
    requestOptions
  );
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

  const response = await fetchWithTimeout(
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
  analystToken,
  requestOptions = {}
) {
  const id = String(edgeId ?? '').trim();

  if (!id) {
    throw new Error('Edge ID is required');
  }

  return graphReviewRequest(
    `/edges/${encodeURIComponent(id)}/reviews`,
    analystToken,
    {
      ...requestOptions,
      method: 'POST',
      body: JSON.stringify({ decision, reason }),
    }
  );
}

export async function getFraudGraphReviewHistory(
  edgeId,
  analystToken,
  requestOptions = {}
) {
  const id = String(edgeId ?? '').trim();

  if (!id) {
    throw new Error('Edge ID is required');
  }

  return graphReviewRequest(
    `/edges/${encodeURIComponent(id)}/reviews`,
    analystToken,
    requestOptions
  );
}

export async function reverseFraudGraphReview(
  edgeId,
  eventId,
  reason,
  analystToken,
  requestOptions = {}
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
      ...requestOptions,
      method: 'POST',
      body: JSON.stringify({ reason }),
    }
  );
}

export async function verifyFraudGraphReviewIntegrity(
  edgeId,
  analystToken,
  requestOptions = {}
) {
  const id = String(edgeId ?? '').trim();

  if (!id) {
    throw new Error('Edge ID is required');
  }

  return graphReviewRequest(
    `/edges/${encodeURIComponent(id)}/reviews/integrity`,
    analystToken,
    requestOptions
  );
}

export async function exportFraudGraphReviews(analystToken, requestOptions = {}) {
  return graphReviewRequest('/reviews/export', analystToken, requestOptions);
}

export async function askCitizenAssistant({ question, language }) {
  return {
    answer: askCitizenAssistantLocally(question, language),
  };
}

// ======================================================
// CITIZEN REPORT APIs
// ======================================================

export async function submitCitizenReport(payload, requestOptions = {}) {
  const trackingToken = crypto.randomUUID();
  const receipt = await syncCitizenReport(
    { trackingToken, pending: payload },
    requestOptions
  );
  return {
    ...receipt,
    draft_fir: submitCitizenReportLocally(payload).draft_fir.replace(/^Report ID: .*\n/, ''),
    trackingToken,
    acknowledgement: receipt.pending
      ? 'Saved on this device. Your report will sync when the service is available.'
      : 'Your report was received by kshemOS.',
  };
}

export async function syncCitizenReport(report, requestOptions = {}) {
  const { trackingToken, pending } = report;
  if (!trackingToken || globalThis.navigator?.onLine === false) {
    return pending ? { ...report, status: 'pending' } : report;
  }
  let response;
  try {
    response = await fetchWithTimeout(`${import.meta.env?.VITE_API_URL || ''}/api/citizen/tracked-reports${pending ? '' : '/receipt'}`, {
      ...requestOptions,
      method: pending ? 'POST' : 'GET',
      headers: { 'Content-Type': 'application/json', 'Tracking-Token': trackingToken },
      body: pending ? JSON.stringify(pending) : undefined,
    });
  } catch (error) {
    rethrowRequestInterruption(error);
    return pending ? { ...report, status: 'pending' } : report;
  }
  if (response.status >= 500) return pending ? { ...report, status: 'pending' } : report;
  if (!response.ok) throw new Error('The server could not confirm this report.');
  return { ...await response.json(), trackingToken };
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
  getSyncDiagnostics,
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
  clearSyncDiagnostics,
  setSyncStorage,
  emitSyncChange,
  hydrateSyncQueue,
  clearOfflineData,
  purgeExpiredLocalData,
  createOperationId,
  markQueueItemConflict,
  ENCRYPTED_DRAFT_KEYS,
  SYNC_QUEUE_KEY,
  SYNC_HISTORY_KEY,
  SYNC_DIAGNOSTICS_KEY,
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

import {
  fetchIncidentNotificationsBackend,
  fetchNotificationDirectoryBackend,
  updateOfficerPreferencesBackend,
  retryIncidentNotificationBackend,
  dispatchIncidentNotificationBackend,
} from './incidentNotificationStore.js';

export async function fetchIncidentNotificationsApi() {
  try {
    return await fetchIncidentNotificationsBackend();
  } catch {
    const state = defaultIncidentNotificationStore.getState();
    return {
      notifications: state.notifications,
      ...state.stats,
    };
  }
}

export async function fetchNotificationDirectoryApi() {
  try {
    return await fetchNotificationDirectoryBackend();
  } catch {
    return defaultIncidentNotificationStore.getState().officers;
  }
}

export async function updateOfficerPreferencesApi(officerId, preferences) {
  try {
    return await updateOfficerPreferencesBackend(officerId, preferences);
  } catch {
    return defaultIncidentNotificationStore.updateOfficerPreferences(
      officerId,
      preferences
    );
  }
}

export async function retryIncidentNotificationApi(notificationId) {
  try {
    return await retryIncidentNotificationBackend(notificationId);
  } catch {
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
}

export async function dispatchIncidentNotificationApi(
  incident,
  eventType,
  previousAssignedTo = null,
  actorId = null,
  nowMs = Date.now()
) {
  try {
    return await dispatchIncidentNotificationBackend(incident.id, eventType);
  } catch {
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

export async function fetchOfficialContactsApi(category = '', requestOptions = {}) {
  const params = new URLSearchParams();

  if (category) {
    params.set('category', category);
  }

  const query = params.toString();

  const response = await fetchWithTimeout(
    `${BASE_URL.replace(/\/+$/, '')}/api/official-contacts${query ? `?${query}` : ''}`,
    requestOptions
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
  normalizeParseResponse,
  normalizeStatsResponse,
} from './muleFreezeStore.js';

export async function parseFinancialEntitiesApi(text, requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/parse`, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    if (res.ok) return normalizeParseResponse(await res.json());
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local
  }
  return parseFinancialEntitiesLocal(text);
}

export async function evaluateMuleFreezeApi(data, requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/evaluate`, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local
  }
  return evaluateMuleRiskLocal(data);
}

export async function dispatchMuleFreezeApi(data, requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/dispatch`, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...getOfficerAuthHeaders() },
      body: JSON.stringify(data),
    });
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local store
  }
  return defaultMuleFreezeStore.dispatchFreeze(data);
}

export async function fetchMuleFreezeRequestsApi(params = {}, requestOptions = {}) {
  try {
    const query = new URLSearchParams(params).toString();
    const res = await fetchWithTimeout(
      `${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/requests${query ? `?${query}` : ''}`,
      requestOptions
    );
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local store
  }
  return defaultMuleFreezeStore.getRequests(params);
}

export async function fetchMuleFreezeRequestApi(freezeId, requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(
      `${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/requests/${freezeId}`,
      requestOptions
    );
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local store
  }
  return defaultMuleFreezeStore.getRequest(freezeId);
}

export async function acknowledgeMuleFreezeApi(freezeId, bankNodalRef, freezeOutcome = 'FROZEN', notes = '', requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/requests/${freezeId}/acknowledge`, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...getOfficerAuthHeaders() },
      body: JSON.stringify({ bank_nodal_ref: bankNodalRef, freeze_outcome: freezeOutcome, notes }),
    });
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local store
  }
  return defaultMuleFreezeStore.recordBankAcknowledgment(freezeId, bankNodalRef, freezeOutcome, notes);
}

export async function revokeMuleFreezeApi(freezeId, revokingOfficerBadgeId, revocationReason, requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(`${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/requests/${freezeId}/revoke`, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...getOfficerAuthHeaders() },
      body: JSON.stringify({
        revoking_officer_badge_id: revokingOfficerBadgeId,
        revocation_reason: revocationReason,
      }),
    });
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local store
  }
  return defaultMuleFreezeStore.revokeFreeze(freezeId, revokingOfficerBadgeId, revocationReason);
}

export async function fetchMuleFreezeStatsApi(requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(
      `${BASE_URL.replace(/\/+$/, '')}/api/mule-freeze/stats`,
      requestOptions
    );
    if (res.ok) return normalizeStatsResponse(await res.json());
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local store
  }
  return defaultMuleFreezeStore.getStats();
}

// ============================================================
// FIELD SEIZURE & DEVICE TRIAGE COMPANION APIS
// ============================================================

export async function fetchFieldSeizuresApi(filters = {}, requestOptions = {}) {
  try {
    const params = new URLSearchParams();
    if (filters.case_id) params.set('case_id', filters.case_id);
    if (filters.sync_status) params.set('sync_status', filters.sync_status);
    if (filters.tamper_flag !== undefined) params.set('tamper_flag', String(filters.tamper_flag));

    const url = `${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/records${params.toString() ? `?${params.toString()}` : ''}`;
    const res = await fetchWithTimeout(url, requestOptions);
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local store
  }
  return null;
}

export async function fetchFieldSeizureByIdApi(seizureId, requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(
      `${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/records/${seizureId}`,
      requestOptions
    );
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local store
  }
  return null;
}

export async function createFieldSeizureApi(seizureData, requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(`${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/records`, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(seizureData),
    });
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback handled by store
  }
  return null;
}

export async function syncFieldSeizuresApi(records, syncedByBadge = 'OFF-FIELD-SYNC', requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(`${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/sync`, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        records,
        sync_source: 'kshemos_pwa_companion',
        synced_by_badge: syncedByBadge,
      }),
    });
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback handled by store
  }
  return null;
}

export async function verifyCentralIntakeApi(intakeData, requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(`${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/verify-intake`, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(intakeData),
    });
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback handled by store
  }
  return null;
}

export async function fetchFieldSeizureStatsApi(requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(
      `${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/stats`,
      requestOptions
    );
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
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

export async function fetchEmergencyBanksApi(requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(
      `${BASE_URL.replace(/\/+$/, '')}/api/emergency-killswitch/banks`,
      requestOptions
    );
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local store
  }
  return null;
}

export async function fetchEmergencyBankByIdApi(bankId, requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(
      `${BASE_URL.replace(/\/+$/, '')}/api/emergency-killswitch/banks/${bankId}`,
      requestOptions
    );
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local store
  }
  return null;
}

export async function fetchAadhaarLockGuideApi(requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(
      `${BASE_URL.replace(/\/+$/, '')}/api/emergency-killswitch/aadhaar-guide`,
      requestOptions
    );
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
    // Fallback to local store
  }
  return null;
}

export async function generateEmergencyMitigationReceiptApi(payload, requestOptions = {}) {
  try {
    const res = await fetchWithTimeout(`${BASE_URL.replace(/\/+$/, '')}/api/emergency-killswitch/generate-receipt`, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) return await res.json();
  } catch (error) {
    rethrowRequestInterruption(error);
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

async function moneyTrailRequest(url, options = {}) {
  const token = promptForOfficerToken();
  let response;
  try {
    response = await fetchWithTimeout(url, {
      ...options,
      headers: { ...options.headers, ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    });
  } catch (error) {
    rethrowRequestInterruption(error);
    if (!BASE_URL) throw Object.assign(error, { offlineDemo: true });
    throw error;
  }
  if (!BASE_URL && response.headers.get('content-type')?.includes('text/html') &&
      (response.ok || response.status === 404)) {
    throw Object.assign(new Error('Offline demo'), { offlineDemo: true });
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : `Money Trail request failed (${response.status})`);
  }
  return response;
}

export async function fetchMoneyTrailAnalysisApi(caseId = 'CASE-2026-DELHI-01', requestOptions = {}) {
  const params = new URLSearchParams();
  if (caseId) params.set('case_id', caseId);

  try {
    const query = params.toString();
    const response = await moneyTrailRequest(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/analysis${query ? `?${query}` : ''}`,
      requestOptions
    );
    return await handle(response);
  } catch (error) {
    if (!error.offlineDemo) throw error;
    // Keep the visualizer usable when the API is unavailable.
    return defaultMoneyTrailStore.getAnalysis(caseId);
  }
}

export async function ingestMoneyTrailTransactionsApi(payload = {}, requestOptions = {}) {
  const caseId = payload.case_id || 'CASE-2026-DELHI-01';

  try {
    const response = await moneyTrailRequest(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/ingest`,
      {
        ...requestOptions,
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          case_id: caseId,
          raw_csv: payload.raw_csv || null,
          transactions: payload.transactions || null,
          format: payload.format || (payload.transactions ? 'JSON' : 'CSV'),
        }),
      }
    );
    const result = await handle(response);

    return result;
  } catch (error) {
    if (!error.offlineDemo) throw error;
    // Offline fallback uses the same parser and reconstruction logic.
    return defaultMoneyTrailStore.ingest(
      caseId,
      payload.raw_csv,
      payload.transactions
    );
  }
}

export async function fetchSection102ScheduleApi(caseId = 'CASE-2026-DELHI-01', requestOptions = {}) {
  const params = new URLSearchParams();
  if (caseId) params.set('case_id', caseId);

  try {
    const query = params.toString();
    const response = await moneyTrailRequest(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/section-102-schedule${query ? `?${query}` : ''}`,
      requestOptions
    );
    return await handle(response);
  } catch (error) {
    if (!error.offlineDemo) throw error;
    return defaultMoneyTrailStore.getSection102Schedule(caseId);
  }
}

export async function fetchSampleMoneyTrailCsvApi(requestOptions = {}) {
  try {
    const response = await fetchWithTimeout(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/sample-csv`,
      requestOptions
    );
    return await handle(response);
  } catch (error) {
    rethrowRequestInterruption(error);
    return {
      format: 'CSV',
      csv_data: defaultMoneyTrailStore.getSampleCsv(),
      description: 'Sample transaction data for the Money Trail visualizer.',
    };
  }
}

export async function fetchBankNodalDirectoryApi(requestOptions = {}) {
  try {
    const response = await fetchWithTimeout(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/nodal-directory`,
      requestOptions
    );
    return await handle(response);
  } catch (error) {
    rethrowRequestInterruption(error);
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

export async function previewSection102NoticeApi(payload = {}, requestOptions = {}) {
  try {
    const response = await moneyTrailRequest(`${BASE_URL.replace(/\/+$/, '')}/api/money-trail/preview-notice`, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return await handle(response);
  } catch (error) {
    if (!error.offlineDemo) throw error;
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

export async function generateSection102PdfApi(payload = {}, requestOptions = {}) {
  const url = `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/generate-notice-pdf`;
  const response = await moneyTrailRequest(url, {
    ...requestOptions,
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

export async function fetchNetworkClusterAnalysisApi(caseId = 'CASE-2026-DELHI-01', requestOptions = {}) {
  const params = new URLSearchParams();
  if (caseId) params.set('case_id', caseId);

  try {
    const query = params.toString();
    const response = await moneyTrailRequest(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/cluster-analysis${query ? `?${query}` : ''}`,
      requestOptions
    );
    return await handle(response);
  } catch (error) {
    if (!error.offlineDemo) throw error;
    return defaultMoneyTrailStore.getNetworkClusterAnalysis(caseId);
  }
}

export async function fetchPmlaSection12StrApi(caseId = 'CASE-2026-DELHI-01', requestOptions = {}) {
  const params = new URLSearchParams();
  if (caseId) params.set('case_id', caseId);

  try {
    const query = params.toString();
    const response = await moneyTrailRequest(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/pmla-str${query ? `?${query}` : ''}`,
      requestOptions
    );
    return await handle(response);
  } catch (error) {
    if (!error.offlineDemo) throw error;
    return defaultMoneyTrailStore.generatePmlaSection12Str(caseId);
  }
}

export async function exportPmlaSection12StrApi(payload = {}, requestOptions = {}) {
  const caseId = payload.case_id || 'CASE-2026-DELHI-01';

  try {
    const response = await moneyTrailRequest(
      `${BASE_URL.replace(/\/+$/, '')}/api/money-trail/pmla-str/export`,
      {
        ...requestOptions,
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }
    );
    return await handle(response);
  } catch (error) {
    if (!error.offlineDemo) throw error;
    return defaultMoneyTrailStore.generatePmlaSection12Str(caseId, payload);
  }
}

// ---------------------------------------------------------------------
// CRYPTOGRAPHIC EVIDENCE CHAIN-OF-CUSTODY NFC TOKEN & LEDGER APIS
// ---------------------------------------------------------------------

export async function issueNfcChallengeApi(seizureId, nfcTokenUid, officerBadge = 'OFFICER', requestOptions = {}) {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/nfc/challenge`;
    const res = await fetchWithTimeout(url, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        seizure_id: seizureId,
        nfc_token_uid: nfcTokenUid,
        officer_badge: officerBadge,
      }),
    });
    return await handle(res);
  } catch (error) {
    rethrowRequestInterruption(error);
    const nonce = Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join('');
    return {
      seizure_id: seizureId,
      nfc_token_uid: (nfcTokenUid || '').toUpperCase(),
      challenge_nonce: nonce,
      challenge_issued_at_iso: new Date().toISOString(),
      expected_algorithm: 'AES-128-CMAC',
    };
  }
}

export async function sealNfcTokenApi(payload, requestOptions = {}) {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/nfc/seal`;
    const res = await fetchWithTimeout(url, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return await handle(res);
  } catch (error) {
    rethrowRequestInterruption(error);
    return sealNfcHardwareTokenLocally(payload);
  }
}

export async function verifyNfcTokenApi(payload, requestOptions = {}) {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/nfc/verify`;
    const res = await fetchWithTimeout(url, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return await handle(res);
  } catch (error) {
    rethrowRequestInterruption(error);
    return verifyNfcHardwareTokenLocally(payload);
  }
}

export async function recordCustodyHandoverApi(payload, requestOptions = {}) {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/custody/handover`;
    const res = await fetchWithTimeout(url, {
      ...requestOptions,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return await handle(res);
  } catch (error) {
    rethrowRequestInterruption(error);
    return recordCustodyHandoverLocally(payload);
  }
}

export async function getCustodyLedgerApi(seizureId, requestOptions = {}) {
  try {
    const url = `${BASE_URL.replace(/\/+$/, '')}/api/field-seizure/records/${seizureId}/custody-ledger`;
    const res = await fetchWithTimeout(url, requestOptions);
    return await handle(res);
  } catch (error) {
    rethrowRequestInterruption(error);
    return getCustodyLedgerLocally(seizureId);
  }
}


// ======================================================
// SMS HEADER VERIFICATION & URL UNSHORTENING
// ======================================================

export async function verifySmsHeaderApi(payload = {}, requestOptions = {}) {
  const response = await fetchWithTimeout(`${BASE_URL.replace(/\/+$/, '')}/api/sms-verifier/verify`, {
    ...requestOptions,
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return handle(response);
}

export async function unshortenUrlApi(inputUrl, requestOptions = {}) {
  const value = String(inputUrl || '').trim();
  let parsed;
  try {
    parsed = new URL(value);
  } catch {
    throw new Error('Enter a valid absolute URL.');
  }
  if (!['http:', 'https:'].includes(parsed.protocol)) {
    throw new Error('Only HTTP and HTTPS URLs can be inspected.');
  }

  const response = await fetchWithTimeout(`${BASE_URL.replace(/\/+$/, '')}/api/sms-verifier/unshorten`, {
    ...requestOptions,
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url: value }),
  });
  return handle(response);
}

// ======================================================
// SYNDICATE CONVERSATIONAL HONEYPOT DEMO APIs
// ======================================================

export const SAMPLE_HONEYPOT_PERSONAS = [
  {
    id: 'EAGER_RETIREE_CITIZEN',
    name: 'Eager Retiree Citizen',
    profile: 'A cautious retiree who asks the operator to repeat payment and account details.',
    target_extraction_goal: 'Collect payment handles and suspicious links for review.',
  },
  {
    id: 'SMALL_BUSINESS_OWNER',
    name: 'Small Business Owner',
    profile: 'A business owner who asks for written details before taking action.',
    target_extraction_goal: 'Capture the claimed organization, payment route, and contact handles.',
  },
  {
    id: 'JOB_SEEKER',
    name: 'Job Seeker',
    profile: 'A job seeker who requests the advertised role and onboarding terms.',
    target_extraction_goal: 'Record recruitment claims, deposit requests, and delivered links.',
  },
];

const syndicateHoneypotSessions = new Map();

export async function fetchSyndicateHoneypotPersonasApi() {
  return SAMPLE_HONEYPOT_PERSONAS;
}

export async function fetchSyndicateHoneypotSessionsApi() {
  return Array.from(syndicateHoneypotSessions.values());
}

export async function fetchSyndicateHoneypotSessionDetailApi(sessionId) {
  return syndicateHoneypotSessions.get(sessionId) || null;
}

export async function startSyndicateHoneypotSessionApi(payload = {}) {
  const persona = SAMPLE_HONEYPOT_PERSONAS.find((item) => item.id === payload.persona_id)
    || SAMPLE_HONEYPOT_PERSONAS[0];
  const now = new Date().toISOString();
  const sessionId = `SYN-HONEY-${Date.now().toString(36).toUpperCase()}`;
  const session = {
    session_id: sessionId,
    status: 'active',
    current_state: 'LISTENING',
    target_extraction_goal: persona.target_extraction_goal,
    persona,
    platform: payload.platform || 'telegram',
    target_phone_or_handle: payload.target_phone_or_handle || '',
    officer_badge: payload.officer_badge || 'OFFICER-SYS',
    started_at: now,
    messages: [{
      message_id: `${sessionId}-welcome`,
      sender: 'HONEYPOT_AGENT',
      text: `Demo session started as ${persona.name}. Use the sample scammer responses or enter a message to test local extraction.`,
      timestamp_iso: now,
      intent_detected: 'SESSION_STARTED',
    }],
    total_indicators_harvested: 0,
    harvested_entities: {
      mule_accounts: [],
      apk_urls: [],
      whatsapp_contacts: [],
      telegram_handles: [],
      crypto_wallets: [],
    },
    incident_id: null,
    fraud_graph_nodes_injected: 0,
    cluster_id: null,
  };
  syndicateHoneypotSessions.set(sessionId, session);
  return session;
}

export async function sendSyndicateHoneypotMessageApi(sessionId, message) {
  const session = syndicateHoneypotSessions.get(sessionId);
  if (!session) throw new Error('Honeypot session not found. Start a new demo session.');
  const text = String(message || '').trim();
  if (!text) throw new Error('Enter a message to analyze.');

  const now = new Date().toISOString();
  const entities = session.harvested_entities;
  const accountMatches = [...text.matchAll(/(?:a\/c|account|acct)\s*[:#-]?\s*(\d{9,18})/gi)].map((m) => m[1]);
  const apkUrls = text.match(/https?:\/\/[^\s]+\.apk(?:\?[^\s]*)?/gi) || [];
  const whatsapp = text.match(/(?:https?:\/\/)?(?:wa\.me\/\d+|chat\.whatsapp\.com\/[^\s]+)/gi) || [];
  const telegram = text.match(/@[a-zA-Z0-9_]{4,32}/g) || [];
  const crypto = text.match(/\b(?:0x[a-fA-F0-9]{40}|T[1-9A-HJ-NP-Za-km-z]{33})\b/g) || [];
  const upi = text.match(/[a-zA-Z0-9._-]+@[a-zA-Z0-9]+/g) || [];

  for (const account of accountMatches) {
    if (!entities.mule_accounts.some((item) => item.account_number === account)) {
      entities.mule_accounts.push({ account_number: account, bank_name: 'Unverified', ifsc: '', is_frozen: false });
    }
  }
  for (const item of apkUrls) if (!entities.apk_urls.includes(item)) entities.apk_urls.push(item);
  for (const item of whatsapp) if (!entities.whatsapp_contacts.includes(item)) entities.whatsapp_contacts.push(item);
  for (const item of telegram) if (!entities.telegram_handles.includes(item)) entities.telegram_handles.push(item);
  for (const item of crypto) if (!entities.crypto_wallets.some((entry) => (entry.address || entry) === item)) entities.crypto_wallets.push({ address: item, network: item.startsWith('0x') ? 'EVM' : 'TRON' });

  const indicators = accountMatches.length + apkUrls.length + whatsapp.length + telegram.length + crypto.length + upi.length;
  session.messages = [...session.messages,
    { message_id: `${sessionId}-${session.messages.length + 1}`, sender: 'SCAMMER', text, timestamp_iso: now, intent_detected: indicators ? 'INDICATORS_FOUND' : 'MESSAGE_RECORDED' },
    { message_id: `${sessionId}-${session.messages.length + 2}`, sender: 'HONEYPOT_AGENT', text: indicators ? 'Please repeat the details slowly so I can write them down accurately.' : 'Could you provide the exact payment or contact details in writing?', timestamp_iso: now, intent_detected: 'DETAILS_REQUESTED' },
  ];
  session.total_indicators_harvested = entities.mule_accounts.length + entities.apk_urls.length + entities.whatsapp_contacts.length + entities.telegram_handles.length + entities.crypto_wallets.length;
  session.current_state = indicators ? 'INDICATORS_CAPTURED' : 'CONVERSATION_ACTIVE';
  session.updated_at = now;
  syndicateHoneypotSessions.set(sessionId, session);
  return session;
}

export async function freezeSyndicateHoneypotMulesApi(sessionId, officer = {}) {
  const session = syndicateHoneypotSessions.get(sessionId);
  if (!session) throw new Error('Honeypot session not found.');
  return {
    status: 'demo_only',
    message: 'Local demo only. No bank, account, or payment network was contacted or frozen.',
    session_id: sessionId,
    officer,
    mule_accounts_reviewed: session.harvested_entities.mule_accounts.length,
  };
}

export async function getIncidentActivity(incidentId, requestOptions = {}) {
  const response = await authorizedFetch(
    `${BASE_URL}/api/incidents/${encodeURIComponent(incidentId)}/activity`,
    requestOptions
  );
  return handle(response);
}
