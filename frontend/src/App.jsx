import { lazy, Suspense, useState } from 'react';
import Shell from './components/Shell';
import HomePage from './components/HomePage';
import { RouteErrorBoundary, RouteLoading } from './components/RouteBoundary.js';

// Load each non-home view only when it is selected.
const CitizenPortal = lazy(() => import('./components/CitizenPortal'));
const OfficerCommandCenter = lazy(() => import('./components/OfficerCommandCenter'));
const AwarenessPage = lazy(() => import('./components/AwarenessPage'));
const ScamAwarenessQuiz = lazy(() => import('./components/ScamAwarenessQuiz'));
const MotivationPage = lazy(() => import('./components/MotivationPage'));
const AboutPage = lazy(() => import('./components/AboutPage'));
const ContactPage = lazy(() => import('./components/ContactPage'));
const HowItWorksPage = lazy(() => import('./components/HowItWorksPage'));
const ScamExamplesPage = lazy(() => import('./components/ScamExamplesPage'));
const SafetyTipsPage = lazy(() => import('./components/SafetyTipsPage'));
const ThreatLibraryPage = lazy(() => import('./components/ThreatLibraryPage'));
const ScamIntelligencePage = lazy(() => import('./components/ScamIntelligencePage'));
const QRGuardianView = lazy(() => import('./components/QRGuardianView'));
const LinkShieldView = lazy(() => import('./components/LinkShieldView'));
const SMSAnalyzerView = lazy(() => import('./components/SMSAnalyzerView'));
const PhishDetectView = lazy(() => import('./components/PhishDetectView'));
const UPIFraudShieldView = lazy(() => import('./components/UPIFraudShieldView'));
const JobScamRadarView = lazy(() => import('./components/JobScamRadarView'));
const InvestScanView = lazy(() => import('./components/InvestScanView'));
const LoanTrapAlertView = lazy(() => import('./components/LoanTrapAlertView'));
const CourierGuardView = lazy(() => import('./components/CourierGuardView'));
const IDShieldView = lazy(() => import('./components/IDShieldView'));
const PassStrengthProView = lazy(() => import('./components/PassStrengthProView'));
const SocialEngShieldView = lazy(() => import('./components/SocialEngShieldView'));
const OTPGuardView = lazy(() => import('./components/OTPGuardView'));
const WebSafeAnalyzerView = lazy(() => import('./components/WebSafeAnalyzerView'));
const CyberCaseBuilderView = lazy(() => import('./components/CyberCaseBuilderView'));
const CyberToolboxPage = lazy(() => import('./components/CyberToolboxPage'));
const BrowserPermissionAbuseView = lazy(() => import('./components/BrowserPermissionAbuseView'));
const ClipboardHijackView = lazy(() => import('./components/ClipboardHijackView'));
const ScreenSharingSafetyView = lazy(() => import('./components/ScreenSharingSafetyView'));
const WebcamMicAuditorView = lazy(() => import('./components/WebcamMicAuditorView'));
const ExtensionTrustAnalyzerView = lazy(() => import('./components/ExtensionTrustAnalyzerView'));
const WarrantVerifierView = lazy(() => import('./components/WarrantVerifierView'));
const InvoiceFraudDetectorView = lazy(() => import('./components/InvoiceFraudDetectorView'));
const DigitalIdentityExposureView = lazy(() => import('./components/DigitalIdentityExposureView'));
const ScamPsychologyAnalyzerView = lazy(() => import('./components/ScamPsychologyAnalyzerView'));
const EmotionalManipulationDetectorView = lazy(() => import('./components/EmotionalManipulationDetectorView'));
const FinancialUrgencyDetectorView = lazy(() => import('./components/FinancialUrgencyDetectorView'));
const ConversationPressureMeterView = lazy(() => import('./components/ConversationPressureMeterView'));
const AuthorityImpersonationDetectorView = lazy(() => import('./components/AuthorityImpersonationDetectorView'));
const RewardTemptationAnalyzerView = lazy(() => import('./components/RewardTemptationAnalyzerView'));
const CyberIncidentImpactView = lazy(() => import('./components/CyberIncidentImpactView'));
const DeviceSecurityChecklistView = lazy(() => import('./components/DeviceSecurityChecklistView'));
const PrivacyExposureScannerView = lazy(() => import('./components/PrivacyExposureScannerView'));
const FakeSocialProfileInspectorView = lazy(() => import('./components/FakeSocialProfileInspectorView'));
const SuspiciousUsernameAnalyzerView = lazy(() => import('./components/SuspiciousUsernameAnalyzerView'));
const FakeGiveawayDetectorView = lazy(() => import('./components/FakeGiveawayDetectorView'));
const SubscriptionFraudCheckerView = lazy(() => import('./components/SubscriptionFraudCheckerView'));
const ScamPersuasionBreakdownView = lazy(() => import('./components/ScamPersuasionBreakdownView'));
const MarketplaceFraudEvaluatorView = lazy(() => import('./components/MarketplaceFraudEvaluatorView'));
const DeliveryScamPredictorView = lazy(() => import('./components/DeliveryScamPredictorView'));
const TravelBookingFraudDetectorView = lazy(() => import('./components/TravelBookingFraudDetectorView'));
const RentalScamCheckerView = lazy(() => import('./components/RentalScamCheckerView'));
const CharityFraudEvaluatorView = lazy(() => import('./components/CharityFraudEvaluatorView'));
const CrowdfundingLegitimacyCheckerView = lazy(() => import('./components/CrowdfundingLegitimacyCheckerView'));
const DigitalInheritanceSafetyView = lazy(() => import('./components/DigitalInheritanceSafetyView'));
const FamilyCyberSafetyView = lazy(() => import('./components/FamilyCyberSafetyView'));
const SeniorProtectionModeView = lazy(() => import('./components/SeniorProtectionModeView'));
const StudentScamAwarenessView = lazy(() => import('./components/StudentScamAwarenessView'));
const ChildrenOnlineSafetyView = lazy(() => import('./components/ChildrenOnlineSafetyView'));
const FakeGovernmentNoticeVerifierView = lazy(() => import('./components/FakeGovernmentNoticeVerifierView'));
const LegalNoticeAuthenticityCheckerView = lazy(() => import('./components/LegalNoticeAuthenticityCheckerView'));
const DigitalDocumentConsistencyView = lazy(() => import('./components/DigitalDocumentConsistencyView'));
const PaymentReceiptAuthenticityView = lazy(() => import('./components/PaymentReceiptAuthenticityView'));
const ScreenshotMetadataInspectorView = lazy(() => import('./components/ScreenshotMetadataInspectorView'));
const AccountTakeoverEstimatorView = lazy(() => import('./components/AccountTakeoverEstimatorView'));
const MfaReadinessCheckerView = lazy(() => import('./components/MfaReadinessCheckerView'));
const PersonalCyberHygieneView = lazy(() => import('./components/PersonalCyberHygieneView'));
const ScamResilienceAssessmentView = lazy(() => import('./components/ScamResilienceAssessmentView'));
const CyberPreparednessReportView = lazy(() => import('./components/CyberPreparednessReportView'));
const EvidenceVaultView = lazy(() => import('./components/EvidenceVaultView'));
const CitizenEvidenceUploadPortal = lazy(() => import('./components/evidence/CitizenEvidenceUploadPortal'));
const AlertDispatchView = lazy(() => import('./components/AlertDispatchView'));
const DigitalTrustScoreView = lazy(() => import('./components/DigitalTrustScoreView'));
const OnlineReputationSafetyView = lazy(() => import('./components/OnlineReputationSafetyView'));
const PublicAdvisoryComposer = lazy(() => import('./components/PublicAdvisoryComposer'));
const JurisdictionConfigView = lazy(() => import('./components/jurisdiction/JurisdictionConfigView'));
const MultilingualSpeechSafetyView = lazy(() => import('./components/speech/MultilingualSpeechSafetyView'));
const LiveCallSafetyView = lazy(() => import('./components/livecall/LiveCallSafetyView'));
const IncidentNotificationConsole = lazy(() => import('./components/incidentDashboard/IncidentNotificationConsole'));
const ContributorsPage = lazy(() => import('./components/ContributorsPage'));
const SyndicateTriageView = lazy(() => import('./components/SyndicateTriageView'));
const MuleFreezeDispatchView = lazy(() => import('./components/MuleFreezeDispatchView'));
const MoneyTrailVisualizerView = lazy(() => import('./components/MoneyTrailVisualizerView'));
const DpdpRedactionView = lazy(() => import('./components/DpdpRedactionView'));
const Section63AffidavitCompilerView = lazy(() => import('./components/evidence/Section63AffidavitCompilerView'));
const CliSpoofDetectorView = lazy(() => import('./components/CliSpoofDetectorView'));
const RegionalThreatMeshView = lazy(() => import('./components/RegionalThreatMeshView'));
const TakedownNoticeGeneratorView = lazy(() => import('./components/TakedownNoticeGeneratorView'));
const FieldSeizureCompanionView = lazy(() => import('./components/evidence/FieldSeizureCompanionView'));
const EmergencyKillSwitchView = lazy(() => import('./components/EmergencyKillSwitchView'));
const VoiceDeepfakeDetectorView = lazy(() => import('./components/VoiceDeepfakeDetectorView'));
const AudioForensicsPanel = lazy(() => import('./components/AudioForensicsPanel'));
const RegionalHeatmapPanel = lazy(() => import('./components/RegnationalHeatmapPanel'));
const GuardianPanicWidget = lazy(() => import('./components/GuardianPanicWidget'));
const ShiftHandoverBoard = lazy(() => import('./components/ShiftHandoverBoard'));
const AdvisorySubscriptionView = lazy(() => import('./components/AdvisorySubscriptionView'));
const StageUniformInspectorView = lazy(() => import('./components/StageUniformInspectorView'));
const ScamBaitHoneypotView = lazy(() => import('./components/ScamBaitHoneypotView'));
const RecoveryJourneyView = lazy(() => import('./components/RecoveryJourneyView'));
const CyberbullyingCenterView = lazy(() => import('./components/CyberbullyingCenterView'));
const CaseAuditPage = lazy(() => import('./components/MountedModalPages.jsx').then(module => ({ default: module.CaseAuditPage })));
const TransferCoolOffPage = lazy(() => import('./components/MountedModalPages.jsx').then(module => ({ default: module.TransferCoolOffPage })));
const BankFreezeNoticePage = lazy(() => import('./components/MountedModalPages.jsx').then(module => ({ default: module.BankFreezeNoticePage })));

export default function App() {
  const [portal, setPortal] = useState('citizen');
  const [activeView, setActiveView] = useState(() => {
    if (typeof window !== 'undefined') {
      const params = new URLSearchParams(window.location.search);
      if (params.get('token') || params.get('view') === 'evidence-upload') {
        return 'evidence-upload';
      }
      if (params.get('view')) {
        return params.get('view');
      }
    }
    return 'home';
  });

  function renderContent() {
    if (activeView === 'home') return <HomePage setActiveView={setActiveView} />;
    if (activeView === 'awareness') return <AwarenessPage setActiveView={setActiveView} />;
    if (activeView === 'scam-awareness-quiz') return <ScamAwarenessQuiz setActiveView={setActiveView} />;
    if (activeView === 'motivation') return <MotivationPage setActiveView={setActiveView} />;
    if (activeView === 'about') return <AboutPage setActiveView={setActiveView} />;
    if (activeView === 'contact') return <ContactPage setActiveView={setActiveView} />;
    if (activeView === 'how-it-works') return <HowItWorksPage setActiveView={setActiveView} />;
    if (activeView === 'scam-examples') return <ScamExamplesPage setActiveView={setActiveView} />;
    if (activeView === 'rule-library') return <ThreatLibraryPage setActiveView={setActiveView} />;
    if (activeView === 'meet' || activeView === 'contributors') return <ContributorsPage setActiveView={setActiveView} />;
    if (activeView === 'intelligence') return <ScamIntelligencePage setActiveView={setActiveView} />;
    if (activeView === 'safety-tips') return <SafetyTipsPage setActiveView={setActiveView} />;
    if (activeView === 'toolbox') return <CyberToolboxPage setActiveView={setActiveView} />;
    if (activeView === 'qr-guardian') return <QRGuardianView />;
    if (activeView === 'link-shield') return <LinkShieldView />;
    if (activeView === 'sms-analyzer') return <SMSAnalyzerView />;
    if (activeView === 'phish-detect') return <PhishDetectView />;
    if (activeView === 'upi-fraud-shield') return <UPIFraudShieldView />;
    if (activeView === 'job-scam-radar') return <JobScamRadarView />;
    if (activeView === 'invest-scan') return <InvestScanView />;
    if (activeView === 'loan-trap-alert') return <LoanTrapAlertView />;
    if (activeView === 'courier-guard') return <CourierGuardView />;
    if (activeView === 'id-shield') return <IDShieldView />;
    if (activeView === 'pass-strength-pro') return <PassStrengthProView />;
    if (activeView === 'social-eng-shield') return <SocialEngShieldView />;
    if (activeView === 'otp-guard') return <OTPGuardView />;
    if (activeView === 'web-safe-analyzer') return <WebSafeAnalyzerView />;
    if (activeView === 'cyber-case-builder') return <CyberCaseBuilderView />;
    // Phase 1 views (21 existing JS features)
    if (activeView === 'browser-permission-abuse') return <BrowserPermissionAbuseView />;
    if (activeView === 'clipboard-hijack') return <ClipboardHijackView />;
    if (activeView === 'screen-sharing-safety') return <ScreenSharingSafetyView />;
    if (activeView === 'webcam-mic-auditor') return <WebcamMicAuditorView />;
    if (activeView === 'extension-trust-analyzer') return <ExtensionTrustAnalyzerView />;
    if (activeView === 'fake-document-verifier') return <WarrantVerifierView />;
    if (activeView === 'invoice-fraud-detector') return <InvoiceFraudDetectorView />;
    if (activeView === 'digital-identity-exposure') return <DigitalIdentityExposureView />;
    if (activeView === 'scam-psychology-analyzer') return <ScamPsychologyAnalyzerView />;
    if (activeView === 'emotional-manipulation-detector') return <EmotionalManipulationDetectorView />;
    if (activeView === 'financial-urgency-detector') return <FinancialUrgencyDetectorView />;
    if (activeView === 'conversation-pressure-meter') return <ConversationPressureMeterView />;
    if (activeView === 'authority-impersonation-detector') return <AuthorityImpersonationDetectorView />;
    if (activeView === 'reward-temptation-analyzer') return <RewardTemptationAnalyzerView />;
    if (activeView === 'cyber-incident-impact') return <CyberIncidentImpactView />;
    if (activeView === 'device-security-checklist') return <DeviceSecurityChecklistView />;
    if (activeView === 'privacy-exposure-scanner') return <PrivacyExposureScannerView />;
    if (activeView === 'fake-social-profile-inspector') return <FakeSocialProfileInspectorView />;
    if (activeView === 'suspicious-username-analyzer') return <SuspiciousUsernameAnalyzerView />;
    if (activeView === 'fake-giveaway-detector') return <FakeGiveawayDetectorView />;
    if (activeView === 'subscription-fraud-checker') return <SubscriptionFraudCheckerView />;
    // Phase 2B views (24 new features)
    if (activeView === 'scam-persuasion-breakdown') return <ScamPersuasionBreakdownView />;
    if (activeView === 'marketplace-fraud-evaluator') return <MarketplaceFraudEvaluatorView />;
    if (activeView === 'delivery-scam-predictor') return <DeliveryScamPredictorView />;
    if (activeView === 'travel-booking-fraud-detector') return <TravelBookingFraudDetectorView />;
    if (activeView === 'rental-scam-checker') return <RentalScamCheckerView />;
    if (activeView === 'charity-fraud-evaluator') return <CharityFraudEvaluatorView />;
    if (activeView === 'crowdfunding-legitimacy-checker') return <CrowdfundingLegitimacyCheckerView />;
    if (activeView === 'digital-inheritance-safety') return <DigitalInheritanceSafetyView />;
    if (activeView === 'family-cyber-safety') return <FamilyCyberSafetyView />;
    if (activeView === 'senior-protection-mode') return <SeniorProtectionModeView />;
    if (activeView === 'student-scam-awareness') return <StudentScamAwarenessView />;
    if (activeView === 'children-online-safety') return <ChildrenOnlineSafetyView />;
    if (activeView === 'fake-government-notice-verifier') return <FakeGovernmentNoticeVerifierView />;
    if (activeView === 'legal-notice-authenticity-checker') return <LegalNoticeAuthenticityCheckerView />;
    if (activeView === 'digital-document-consistency') return <DigitalDocumentConsistencyView />;
    if (activeView === 'payment-receipt-authenticity') return <PaymentReceiptAuthenticityView />;
    if (activeView === 'screenshot-metadata-inspector') return <ScreenshotMetadataInspectorView />;
    if (activeView === 'account-takeover-estimator') return <AccountTakeoverEstimatorView />;
    if (activeView === 'mfa-readiness-checker') return <MfaReadinessCheckerView />;
    if (activeView === 'personal-cyber-hygiene') return <PersonalCyberHygieneView />;
    if (activeView === 'scam-resilience-assessment') return <ScamResilienceAssessmentView />;
    if (activeView === 'cyber-preparedness-report') return <CyberPreparednessReportView />;
    if (activeView === 'digital-trust-score') return <DigitalTrustScoreView />;
    if (activeView === 'advisory') return <PublicAdvisoryComposer setActiveView={setActiveView} />;
    if (activeView === 'advisory-subscriptions') return <AdvisorySubscriptionView setActiveView={setActiveView} />;
    if (activeView === 'multilingual-speech') return <MultilingualSpeechSafetyView />;
    if (activeView === 'live-call-safety') return <LiveCallSafetyView />;
    if (activeView === 'incident-notifications') return <IncidentNotificationConsole />;
    if (activeView === 'evidence') return <EvidenceVaultView/>;
    if (activeView === 'mule-freeze') return <MuleFreezeDispatchView />;
    if (activeView === 'money-trail') return <MoneyTrailVisualizerView />;
    if (activeView === 'evidence-upload') return <CitizenEvidenceUploadPortal setActiveView={setActiveView} />;
    if (activeView === 'syndicate-triage') return <SyndicateTriageView />;
    if (activeView === 'alerts') return <AlertDispatchView />;
    if (activeView === 'online-reputation-safety') return <OnlineReputationSafetyView />;
    if (activeView === 'evidence-affidavit-compiler') return <Section63AffidavitCompilerView />;
    if (activeView === 'cli-spoof-detector') return <CliSpoofDetectorView />;
    if (activeView === 'regional-threat-mesh') return <RegionalThreatMeshView />;
    if (activeView === 'takedown-generator') return <TakedownNoticeGeneratorView />;
    if (activeView === 'field-seizure') return <FieldSeizureCompanionView />;
    if (activeView === 'emergency-killswitch') return <EmergencyKillSwitchView />;
    if (activeView === 'voice-deepfake') return <VoiceDeepfakeDetectorView />;
    if (activeView === 'audio-forensics') return <AudioForensicsPanel />;
    if (activeView === 'regional-heatmap') return <RegionalHeatmapPanel />;
    if (activeView === 'guardian-sos') return <GuardianPanicWidget />;
    if (activeView === 'shift-handover') return <ShiftHandoverBoard />;
    if (activeView === 'case-audit') return <CaseAuditPage />;
    if (activeView === 'transfer-cooloff') return <TransferCoolOffPage />;
    if (activeView === 'bank-freeze-notice') return <BankFreezeNoticePage />;
    if (activeView === 'jurisdiction') return <JurisdictionConfigView />;
    if (activeView === 'dpdp-redaction') return <DpdpRedactionView />;
    if (activeView === 'stage-inspector') return <StageUniformInspectorView />;
    if (activeView === 'honeypot-simulator') return <ScamBaitHoneypotView />;
    if (activeView === 'recovery-journey') return <RecoveryJourneyView setActiveView={setActiveView} />;
    if (activeView === 'cyberbullying-center') return <CyberbullyingCenterView setActiveView={setActiveView} />;
    if (activeView === 'officer') return <OfficerCommandCenter />;
    if (activeView === 'portal') {
      return portal === 'citizen' ? <CitizenPortal setActiveView={setActiveView} /> : <OfficerCommandCenter />;
    }
    return <HomePage setActiveView={setActiveView} />;
  }

  return (
    <Shell portal={portal} setPortal={setPortal} activeView={activeView} setActiveView={setActiveView}>
      <RouteErrorBoundary
        key={activeView === 'portal' ? `portal:${portal}` : activeView}
        onHome={() => setActiveView('home')}
        onReload={() => window.location.reload()}
      >
        <Suspense fallback={<RouteLoading />}>
          {renderContent()}
        </Suspense>
      </RouteErrorBoundary>
    </Shell>
  );
}
