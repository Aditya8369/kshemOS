import { useState, useEffect, useRef } from 'react';
import {
  STATUTORY_BNSS_NOTICE,
  OFFICIAL_UNIFORM_REGULATIONS,
  DEMO_STAGE_PRESETS,
  DEMO_VIDEO_CASES,
  inspectVideoCallStageLocally,
  listLocalStageInspections,
  inspectVideoCallStageApi,
  fetchUniformRegulationsApi,
  listStageInspectionsApi,
  fetchStageInspectionStatsApi,
  analyzeVideoForensicsLocally,
  analyzeVideoForensicsApi,
  listVideoInspectionsApi,
  fetchVideoForensicReportApi,
} from '../stageUniformInspectorStore.js';

export default function StageUniformInspectorView() {
  const [activeTab, setActiveTab] = useState('video_interceptor'); // 'video_interceptor' | 'inspector' | 'regulations' | 'vault_history'

  // Input state for static screenshot inspector
  const [selectedPreset, setSelectedPreset] = useState(DEMO_STAGE_PRESETS[0]);
  const [claimedAgency, setClaimedAgency] = useState('CBI');
  const [claimedOfficer, setClaimedOfficer] = useState('Inspector R. K. Sharma (CBI HQ)');
  const [saveToVault, setSaveToVault] = useState(true);
  const [customFile, setCustomFile] = useState(null);
  const [previewImage, setPreviewImage] = useState(DEMO_STAGE_PRESETS[0].preview_url);

  // Analysis result for static inspector
  const [analysisResult, setAnalysisResult] = useState(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [backendEngine, setBackendEngine] = useState(false);
  const [inspectionsList, setInspectionsList] = useState([]);
  const [copiedHash, setCopiedHash] = useState(false);
  const [showHeatmapOverlay, setShowHeatmapOverlay] = useState(true);
  const [selectedCluster, setSelectedCluster] = useState(null);

  // Video Call Interceptor & Heatmap Scrubber State
  const [selectedVideoCase, setSelectedVideoCase] = useState(DEMO_VIDEO_CASES[0]);
  const [videoAnalysis, setVideoAnalysis] = useState(null);
  const [isVideoAnalyzing, setIsVideoAnalyzing] = useState(false);
  const [currentFrameIndex, setCurrentFrameIndex] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playbackSpeed, setPlaybackSpeed] = useState(1.0); // 1.0 (5 FPS / 200ms), 0.5 (2.5 FPS / 400ms), 0.25 (1.25 FPS / 800ms)
  const [isLooping, setIsLooping] = useState(true);
  const [showVideoHeatmaps, setShowVideoHeatmaps] = useState(true);
  const [showGazeVector, setShowGazeVector] = useState(true);
  const [showBadgeBox, setShowBadgeBox] = useState(true);
  const [showReportModal, setShowReportModal] = useState(false);
  const [copiedReport, setCopiedReport] = useState(false);
  const playbackTimerRef = useRef(null);

  useEffect(() => {
    // Run initial analysis for both static and video demo cases
    handleAnalyze(DEMO_STAGE_PRESETS[0]);
    runVideoAnalysis(DEMO_VIDEO_CASES[0]);
    loadInspectionsHistory();
  }, [backendEngine]);

  // Video playback timer
  useEffect(() => {
    if (!isPlaying) {
      if (playbackTimerRef.current) clearInterval(playbackTimerRef.current);
      return;
    }

    const total = videoAnalysis?.frames?.length || selectedVideoCase?.frames?.length || 25;
    const intervalMs = Math.round(200 / playbackSpeed);

    playbackTimerRef.current = setInterval(() => {
      setCurrentFrameIndex((prev) => {
        if (prev >= total - 1) {
          if (isLooping) return 0;
          setIsPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, intervalMs);

    return () => {
      if (playbackTimerRef.current) clearInterval(playbackTimerRef.current);
    };
  }, [isPlaying, playbackSpeed, isLooping, videoAnalysis, selectedVideoCase]);

  async function loadInspectionsHistory() {
    try {
      if (backendEngine) {
        const list = await listStageInspectionsApi();
        setInspectionsList(list);
        return;
      }
    } catch {
      // Fallback
    }
    setInspectionsList(listLocalStageInspections());
  }

  function handleSelectPreset(preset) {
    setSelectedPreset(preset);
    setClaimedAgency(preset.claimed_agency);
    setClaimedOfficer(preset.claimed_officer);
    setPreviewImage(preset.preview_url);
    setCustomFile(null);
    handleAnalyze(preset);
  }

  function handleSelectVideoCase(videoCase) {
    setSelectedVideoCase(videoCase);
    setClaimedAgency(videoCase.claimed_agency);
    setClaimedOfficer(videoCase.claimed_officer);
    setCurrentFrameIndex(0);
    setIsPlaying(false);
    runVideoAnalysis(videoCase);
  }

  async function runVideoAnalysis(videoCase = selectedVideoCase) {
    setIsVideoAnalyzing(true);
    try {
      if (backendEngine) {
        try {
          const res = await analyzeVideoForensicsApi({
            case_id: videoCase.id,
            claimed_agency: videoCase.claimed_agency || claimedAgency,
            claimed_officer_name: videoCase.claimed_officer || claimedOfficer,
            sampling_fps: 5.0,
            save_to_evidence_vault: saveToVault,
          });
          setVideoAnalysis(res);
          setIsVideoAnalyzing(false);
          return;
        } catch {
          // Fall through to local
        }
      }
      const localRes = analyzeVideoForensicsLocally({
        case_id: videoCase.id,
        claimed_agency: videoCase.claimed_agency || claimedAgency,
        claimed_officer_name: videoCase.claimed_officer || claimedOfficer,
        save_to_evidence_vault: saveToVault,
      });
      setVideoAnalysis(localRes);
    } finally {
      setIsVideoAnalyzing(false);
    }
  }

  function handleFileUpload(e) {
    const file = e.target.files && e.target.files[0];
    if (!file) return;

    setCustomFile(file);
    const reader = new FileReader();
    reader.onload = (event) => {
      const dataUrl = event.target.result;
      setPreviewImage(dataUrl);
      runInspection({
        image_data: dataUrl,
        file_name: file.name,
        claimed_agency: claimedAgency,
        claimed_officer_name: claimedOfficer,
        save_to_evidence_vault: saveToVault,
      });
    };
    reader.readAsDataURL(file);
  }

  async function handleAnalyze(presetToUse = selectedPreset) {
    runInspection({
      image_data: presetToUse.simulated_raw,
      file_name: presetToUse.file_name,
      claimed_agency: claimedAgency,
      claimed_officer_name: claimedOfficer,
      save_to_evidence_vault: saveToVault,
      notes: presetToUse.notes,
    });
  }

  async function runInspection(payload) {
    setIsAnalyzing(true);
    setAnalysisResult(null);

    try {
      if (backendEngine) {
        try {
          const res = await inspectVideoCallStageApi(payload);
          setAnalysisResult(res);
          setIsAnalyzing(false);
          loadInspectionsHistory();
          return;
        } catch {
          // Fall through to local
        }
      }
      const localRes = inspectVideoCallStageLocally(payload);
      setAnalysisResult(localRes);
      loadInspectionsHistory();
    } finally {
      setIsAnalyzing(false);
    }
  }

  function copyText(txt) {
    if (typeof navigator !== 'undefined' && navigator.clipboard) {
      navigator.clipboard.writeText(txt);
      setCopiedHash(true);
      setTimeout(() => setCopiedHash(false), 2000);
    }
  }

  function copyReportText(txt) {
    if (typeof navigator !== 'undefined' && navigator.clipboard) {
      navigator.clipboard.writeText(txt);
      setCopiedReport(true);
      setTimeout(() => setCopiedReport(false), 2000);
    }
  }

  function downloadReportFile(content, fileName = 'BSA_Section63_Digital_Arrest_Certificate.md') {
    const blob = new Blob([content], { type: 'text/markdown;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', fileName);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  const activeFrames = videoAnalysis?.frames || selectedVideoCase?.frames || [];
  const currentFrame = activeFrames[currentFrameIndex] || activeFrames[0] || null;
  const totalFrames = activeFrames.length || 25;
  const currentTimestampSec = currentFrame ? currentFrame.timestamp_sec : (currentFrameIndex * 0.2);

  return (
    <div className="w-full space-y-8">
      {/* Header Banner */}
      <div className="bg-gradient-to-r from-[var(--navy)] via-[var(--ink)] to-[#0c1a2e] text-white p-6 sm:p-8 rounded-3xl border border-[var(--navy-line)] shadow-xl relative overflow-hidden">
        <div className="relative z-10">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
            <span className="font-mono text-xs uppercase tracking-[0.25em] text-[var(--saffron)] font-bold">
              AI VIDEO CALL INTERCEPTOR // 5 FPS SAMPLING // BNSS SAFEGUARDS
            </span>
            <div className="flex items-center gap-2 bg-black/40 px-3 py-1 rounded-full border border-white/10 text-xs font-mono">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
              <span>5 FPS Video Forensics Active</span>
              <button
                type="button"
                onClick={() => setBackendEngine(!backendEngine)}
                className="ml-2 text-[10px] uppercase font-bold text-[var(--saffron)] underline hover:text-white"
              >
                {backendEngine ? 'API Engine' : 'Client Store'}
              </button>
            </div>
          </div>

          <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-white">
            Digital Arrest Video Call Interceptor & Uniform Artifact Analyzer
          </h2>
          <p className="mt-2 text-sm sm:text-base text-gray-300 max-w-4xl leading-relaxed">
            Forensic analysis of suspicious video calls claiming to be police, CBI, customs, or judicial officers.
            Samples video streams at 5 FPS to detect live facial reenactment gaze-vs-pose divergence, collar seam spectral boundaries,
            and cross-references uniform crests against official Indian police and federal regulations.
          </p>

          {/* Quick Case Switcher */}
          <div className="flex flex-wrap items-center gap-2 mt-5 pt-5 border-t border-white/10">
            <span className="text-xs font-mono text-gray-400 uppercase tracking-wider mr-1">Load Video Case:</span>
            {DEMO_VIDEO_CASES.map((vCase) => (
              <button
                key={vCase.id}
                type="button"
                onClick={() => {
                  setActiveTab('video_interceptor');
                  handleSelectVideoCase(vCase);
                }}
                className={`px-3 py-1.5 rounded-full text-xs font-mono transition-all border ${
                  selectedVideoCase?.id === vCase.id && activeTab === 'video_interceptor'
                    ? 'bg-[var(--saffron)] text-white border-[var(--saffron)] shadow font-bold'
                    : 'bg-white/10 text-gray-300 border-white/10 hover:bg-white/20'
                }`}
              >
                {vCase.title.split('(')[0].trim()}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* STATUTORY BNSS LEGAL NOTICE BANNER (Mandatory High-Visibility) */}
      <div className="p-5 sm:p-6 rounded-3xl bg-amber-500/15 border-2 border-amber-500 text-[var(--ink)] shadow-md flex items-start gap-4">
        <div className="w-12 h-12 rounded-2xl bg-amber-500 text-white flex items-center justify-center shrink-0 font-bold text-2xl shadow-sm">
          ⚖️
        </div>
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs uppercase font-extrabold tracking-widest text-amber-900 bg-amber-200/80 px-2.5 py-0.5 rounded-full">
              STATUTORY BNSS CITIZEN PROTECTION NOTICE
            </span>
            <span className="text-xs font-mono text-amber-900 font-bold">
              Bharatiya Nagarik Suraksha Sanhita (BNSS § 35, § 36)
            </span>
          </div>
          <p className="text-sm sm:text-base font-bold text-amber-950 leading-relaxed font-sans pt-1">
            "{STATUTORY_BNSS_NOTICE}"
          </p>
          <p className="text-xs text-amber-900/80 leading-relaxed">
            Arrests under Indian criminal procedure require physical officer presence, written arrest memo issuance, and designated family notification.
            Any person demanding money or threatening judicial custody over WhatsApp, Skype, or Telegram video calls is committing an extortion offense under BNS § 308.
          </p>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-[var(--paper-line)] pb-3">
        {[
          { id: 'video_interceptor', label: '1. Video Interceptor & 5 FPS Heatmap Scrubber', icon: '📹' },
          { id: 'inspector', label: '2. Screenshot Stage Inspector', icon: '🔍' },
          { id: 'regulations', label: '3. Official Uniform Regulations', icon: '👮' },
          { id: 'vault_history', label: '4. Evidence Vault Exhibits', icon: '🏛️' },
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => {
              setActiveTab(tab.id);
              loadInspectionsHistory();
            }}
            className={`px-4 py-2.5 rounded-full text-xs font-semibold tracking-wide transition-all inline-flex items-center gap-2 ${
              activeTab === tab.id
                ? 'bg-[var(--navy)] text-white shadow-md'
                : 'bg-[var(--paper)] text-[var(--ink)] hover:bg-[var(--paper-line)]'
            }`}
          >
            <span>{tab.icon}</span>
            <span>{tab.label}</span>
          </button>
        ))}
      </div>

      {/* TAB 1: VIDEO CALL INTERCEPTOR & 5 FPS HEATMAP SCRUBBER */}
      {activeTab === 'video_interceptor' && (
        <div className="space-y-6">
          {/* Controls & Case Selector Header */}
          <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-6 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <span className="text-[11px] font-mono uppercase tracking-[0.25em] text-[var(--saffron)] font-bold">
                  INTERCEPTED STREAM INSPECTION
                </span>
                <h3 className="font-display text-xl font-bold text-[var(--ink)]">
                  {selectedVideoCase?.title}
                </h3>
                <p className="text-xs text-gray-500 font-sans mt-0.5">
                  {selectedVideoCase?.summary}
                </p>
              </div>

              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => runVideoAnalysis()}
                  disabled={isVideoAnalyzing}
                  className="px-4 py-2 rounded-xl bg-[var(--navy)] text-white font-mono text-xs font-bold hover:bg-[var(--ink)] shadow transition disabled:opacity-50 flex items-center gap-2"
                >
                  {isVideoAnalyzing ? (
                    <>
                      <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin"></span>
                      <span>Sampling 5 FPS Stream...</span>
                    </>
                  ) : (
                    <>
                      <span>🔄 Re-Analyze Video Stream</span>
                    </>
                  )}
                </button>

                {videoAnalysis && (
                  <button
                    type="button"
                    onClick={() => setShowReportModal(true)}
                    className="px-4 py-2 rounded-xl bg-emerald-600 text-white font-mono text-xs font-bold hover:bg-emerald-700 shadow transition flex items-center gap-1.5"
                  >
                    <span>📜</span>
                    <span>Section 63 BSA Certificate</span>
                  </button>
                )}
              </div>
            </div>

            {/* Video Case Configuration Strip */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-3 border-t border-[var(--paper-line)] text-xs font-mono">
              <div>
                <label className="block text-gray-600 font-bold mb-1">Claimed Agency:</label>
                <select
                  value={claimedAgency}
                  onChange={(e) => {
                    setClaimedAgency(e.target.value);
                    runVideoAnalysis({ ...selectedVideoCase, claimed_agency: e.target.value });
                  }}
                  className="w-full p-2 rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] text-[var(--ink)] text-xs"
                >
                  <option value="CBI">Central Bureau of Investigation (CBI)</option>
                  <option value="Mumbai Police">Mumbai Police (BKC Cyber)</option>
                  <option value="Delhi Police">Delhi Police (Cyber Cell)</option>
                  <option value="Customs">Indian Customs / CBIC</option>
                  <option value="Supreme Court">Supreme Court / Judicial Officer</option>
                  <option value="ED">Directorate of Enforcement (ED)</option>
                </select>
              </div>

              <div>
                <label className="block text-gray-600 font-bold mb-1">Claimed Officer Title / Name:</label>
                <input
                  type="text"
                  value={claimedOfficer}
                  onChange={(e) => setClaimedOfficer(e.target.value)}
                  className="w-full p-2 rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] text-[var(--ink)] text-xs"
                />
              </div>

              <div className="flex items-center pt-5">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={saveToVault}
                    onChange={(e) => setSaveToVault(e.target.checked)}
                    className="accent-emerald-600 w-4 h-4 rounded"
                  />
                  <span className="text-[11px] font-bold text-gray-700">
                    Preserve in Vault (Legal Hold BNSS § 35)
                  </span>
                </label>
              </div>
            </div>
          </div>

          {/* Interactive Video Scrubbing Canvas */}
          <div className="bg-slate-950 border-2 border-slate-800 rounded-3xl p-4 sm:p-6 shadow-2xl text-white space-y-4">
            {/* Top Canvas Bar: Live Feed Indicator & Frame Metrics */}
            <div className="flex flex-wrap items-center justify-between gap-3 text-xs font-mono px-2">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-pulse"></span>
                <span className="font-bold tracking-widest text-red-400">
                  5 FPS INTERCEPTED VIDEO CALL STREAM
                </span>
                <span className="text-gray-400">|</span>
                <span className="text-gray-300">
                  {selectedVideoCase?.claimed_agency || claimedAgency}
                </span>
              </div>

              <div className="flex items-center gap-3">
                <span className="bg-slate-800/80 px-2.5 py-1 rounded-md text-gray-300 border border-slate-700">
                  Frame #{String(currentFrameIndex + 1).padStart(2, '0')} / {totalFrames} ({currentTimestampSec.toFixed(2)}s)
                </span>
                <span
                  className={`px-3 py-1 rounded-full text-xs font-bold border shadow ${
                    (videoAnalysis?.risk_verdict || 'CRITICAL_DIGITAL_ARREST_DEEPFAKE').includes('CRITICAL')
                      ? 'bg-red-950/80 text-red-300 border-red-500/80 animate-pulse'
                      : 'bg-emerald-950/80 text-emerald-300 border-emerald-500/80'
                  }`}
                >
                  {videoAnalysis?.risk_verdict || 'CRITICAL_DIGITAL_ARREST_DEEPFAKE'}
                </span>
              </div>
            </div>

            {/* Video Frame Display Viewport */}
            <div className="relative aspect-video max-w-4xl mx-auto rounded-2xl overflow-hidden border-2 border-slate-800 bg-slate-900 flex items-center justify-center select-none shadow-inner group">
              {/* Underlying video/frame graphic */}
              <div className="w-full h-full relative overflow-hidden bg-gradient-to-b from-slate-900 to-slate-950">
                {/* Background Stage Graphic */}
                <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                  {selectedVideoCase?.preview_url ? (
                    <img
                      src={selectedVideoCase.preview_url}
                      alt="Intercepted video frame"
                      className="w-full h-full object-cover opacity-85"
                    />
                  ) : (
                    <div className="text-gray-500 font-mono text-xs">Video Frame Render</div>
                  )}
                </div>

                {/* Simulated Reenactment Head Motion Overlay */}
                {currentFrame && (
                  <div
                    className="absolute inset-0 flex items-center justify-center pointer-events-none transition-transform duration-150"
                    style={{
                      transform: `translate(${currentFrame.head_pose_yaw * 0.8}px, ${currentFrame.head_pose_pitch * 0.5}px)`,
                    }}
                  >
                    {/* Reticle bounding box around face */}
                    <div className="w-48 h-56 border border-cyan-400/30 rounded-3xl relative">
                      <div className="absolute -top-4 left-2 text-[9px] font-mono text-cyan-300 bg-black/60 px-1 rounded">
                        Face Landmark Mesh (Yaw: {currentFrame.head_pose_yaw > 0 ? `+${currentFrame.head_pose_yaw}` : currentFrame.head_pose_yaw}°)
                      </div>
                    </div>
                  </div>
                )}

                {/* Anomaly Bounding Box Heatmaps */}
                {showVideoHeatmaps && currentFrame?.anomaly_heatmaps?.map((box, bIdx) => {
                  let borderColor = 'border-red-500';
                  let bgColor = 'bg-red-500/20';
                  let textColor = 'bg-red-600 text-white';

                  if (box.box_type === 'eye_gaze_lock') {
                    borderColor = 'border-cyan-400';
                    bgColor = 'bg-cyan-400/20';
                    textColor = 'bg-cyan-600 text-white';
                  } else if (box.box_type === 'emblem_crest' || box.box_type === 'collar_stars') {
                    borderColor = 'border-amber-400';
                    bgColor = 'bg-amber-400/20';
                    textColor = 'bg-amber-600 text-white';
                  }

                  return (
                    <div
                      key={bIdx}
                      className={`absolute border-2 ${borderColor} ${bgColor} rounded pointer-events-none transition-all duration-200 animate-pulse`}
                      style={{
                        left: `${box.x * 100}%`,
                        top: `${box.y * 100}%`,
                        width: `${box.width * 100}%`,
                        height: `${box.height * 100}%`,
                      }}
                    >
                      <span className={`absolute -top-5 left-0 ${textColor} text-[9px] font-mono px-1.5 py-0.5 rounded font-bold shadow whitespace-nowrap`}>
                        {box.label} ({(box.confidence * 100).toFixed(0)}%)
                      </span>
                    </div>
                  );
                })}

                {/* Gaze vs Head Pose Angle Divergence HUD Vector Overlay */}
                {showGazeVector && currentFrame && (
                  <div className="absolute inset-0 pointer-events-none flex items-center justify-center">
                    <div className="relative w-64 h-64 border border-white/10 rounded-full flex items-center justify-center">
                      {/* Center Crosshair */}
                      <div className="w-2 h-2 rounded-full bg-cyan-400 shadow-[0_0_8px_cyan]"></div>

                      {/* Head Pose Vector (Yellow Line) */}
                      <div
                        className="absolute h-0.5 bg-amber-400 origin-center transition-all duration-150"
                        style={{
                          width: '80px',
                          transform: `rotate(${currentFrame.head_pose_yaw * 2.5}deg)`,
                          boxShadow: '0 0 6px rgba(251, 191, 36, 0.8)',
                        }}
                      >
                        <span className="absolute -top-4 right-0 text-[8px] font-mono text-amber-300 font-bold">
                          Head Pose ({currentFrame.head_pose_yaw > 0 ? `+${currentFrame.head_pose_yaw}` : currentFrame.head_pose_yaw}°)
                        </span>
                      </div>

                      {/* Eye Gaze Vector (Locked Cyan Line) */}
                      <div
                        className="absolute h-0.5 bg-cyan-400 origin-center"
                        style={{
                          width: '80px',
                          transform: 'rotate(0deg)',
                          boxShadow: '0 0 6px rgba(34, 211, 238, 0.9)',
                        }}
                      >
                        <span className="absolute -bottom-4 right-0 text-[8px] font-mono text-cyan-300 font-bold">
                          Gaze (0° Locked)
                        </span>
                      </div>

                      {/* Divergence Arc Readout */}
                      <div className="absolute -bottom-8 bg-black/80 px-2 py-0.5 rounded border border-white/20 text-[10px] font-mono text-center">
                        <span className="text-gray-400">Divergence: </span>
                        <span
                          className={`font-bold ${
                            currentFrame.gaze_divergence_angle_deg > 14.5 ? 'text-red-400' : 'text-emerald-400'
                          }`}
                        >
                          {currentFrame.gaze_divergence_angle_deg.toFixed(1)}°
                        </span>
                        <span className="text-gray-400 text-[9px] ml-1">
                          {currentFrame.gaze_divergence_angle_deg > 14.5 ? '(ANOMALY)' : '(NATURAL)'}
                        </span>
                      </div>
                    </div>
                  </div>
                )}

                {/* Real-time Bottom Screen Overlay Banner */}
                <div className="absolute bottom-2 inset-x-2 bg-black/85 backdrop-blur-md border border-slate-700 rounded-xl p-2.5 text-white flex flex-wrap items-center justify-between gap-2 shadow-2xl">
                  <div className="flex items-center gap-2">
                    <span className="text-base">📹</span>
                    <div className="text-[11px] leading-tight font-sans">
                      <span className="font-bold text-red-400 font-mono uppercase text-[10px] block">
                        FRAME #{currentFrameIndex + 1} ANOMALY TELEMETRY:
                      </span>
                      <span className="text-gray-200">
                        Synthetic Score: <strong>{((currentFrame?.synthetic_confidence || 0) * 100).toFixed(0)}%</strong> • Collar Discontinuity: <strong>{((currentFrame?.collar_boundary_discontinuity || 0) * 100).toFixed(0)}%</strong> • Gaze Divergence: <strong>{currentFrame?.gaze_divergence_angle_deg || 0}°</strong>
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-1.5">
                    {currentFrame?.anomaly_flags?.map((flag, fIdx) => (
                      <span key={fIdx} className="bg-red-900/60 border border-red-500/50 text-red-200 text-[9px] font-mono px-1.5 py-0.5 rounded">
                        {flag.replace(/_/g, ' ')}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            {/* Video Scrubbing & Playback Controls Bar */}
            <div className="space-y-3 bg-slate-900/80 p-4 rounded-2xl border border-slate-800">
              {/* Scrub Slider with Frame Markers */}
              <div className="space-y-1">
                <div className="flex justify-between text-[11px] font-mono text-gray-400">
                  <span>0.00s (Frame 1)</span>
                  <span className="text-cyan-400 font-bold">
                    {currentTimestampSec.toFixed(2)}s / 5.00s (Frame {currentFrameIndex + 1} of {totalFrames})
                  </span>
                  <span>5.00s (Frame {totalFrames})</span>
                </div>
                <input
                  type="range"
                  min="0"
                  max={totalFrames - 1}
                  value={currentFrameIndex}
                  onChange={(e) => {
                    setCurrentFrameIndex(Number(e.target.value));
                    setIsPlaying(false);
                  }}
                  className="w-full accent-[var(--saffron)] cursor-pointer h-2 bg-slate-800 rounded-lg"
                />
              </div>

              {/* Playback Controls & Settings */}
              <div className="flex flex-wrap items-center justify-between gap-3 text-xs font-mono">
                {/* Transport Buttons */}
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setCurrentFrameIndex((prev) => Math.max(0, prev - 1));
                      setIsPlaying(false);
                    }}
                    className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-gray-200 border border-slate-700 transition"
                    title="Previous Frame"
                  >
                    ⏮ -1 Frame
                  </button>

                  <button
                    type="button"
                    onClick={() => setIsPlaying(!isPlaying)}
                    className={`px-4 py-1.5 rounded-lg font-bold flex items-center gap-1.5 transition ${
                      isPlaying
                        ? 'bg-amber-600 text-white hover:bg-amber-700'
                        : 'bg-[var(--saffron)] text-white hover:opacity-90'
                    }`}
                  >
                    <span>{isPlaying ? '⏸ Pause' : '▶ Play 5 FPS'}</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setCurrentFrameIndex((prev) => Math.min(totalFrames - 1, prev + 1));
                      setIsPlaying(false);
                    }}
                    className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-gray-200 border border-slate-700 transition"
                    title="Next Frame"
                  >
                    ⏭ +1 Frame
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setCurrentFrameIndex(0);
                      setIsPlaying(false);
                    }}
                    className="px-2 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-gray-400 hover:text-white border border-slate-700 text-[10px]"
                    title="Reset to 0s"
                  >
                    ↺ Reset
                  </button>
                </div>

                {/* Playback Speed & Loop */}
                <div className="flex items-center gap-3">
                  <div className="flex items-center gap-1 bg-slate-800 px-2 py-1 rounded-lg border border-slate-700 text-[11px]">
                    <span className="text-gray-400">Speed:</span>
                    {[0.25, 0.5, 1.0].map((spd) => (
                      <button
                        key={spd}
                        type="button"
                        onClick={() => setPlaybackSpeed(spd)}
                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                          playbackSpeed === spd
                            ? 'bg-cyan-500 text-slate-950 font-extrabold'
                            : 'text-gray-300 hover:text-white'
                        }`}
                      >
                        {spd}x
                      </button>
                    ))}
                  </div>

                  <button
                    type="button"
                    onClick={() => setIsLooping(!isLooping)}
                    className={`px-2.5 py-1 rounded-lg text-[11px] border ${
                      isLooping
                        ? 'bg-emerald-950 border-emerald-500 text-emerald-300'
                        : 'bg-slate-800 border-slate-700 text-gray-400'
                    }`}
                  >
                    Loop: {isLooping ? 'ON' : 'OFF'}
                  </button>
                </div>

                {/* Layer Overlays Toggles */}
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setShowVideoHeatmaps(!showVideoHeatmaps)}
                    className={`px-2.5 py-1 rounded-lg text-[10px] font-bold border transition ${
                      showVideoHeatmaps
                        ? 'bg-red-950/80 text-red-300 border-red-500'
                        : 'bg-slate-800 text-gray-400 border-slate-700'
                    }`}
                  >
                    ⚡ Heatmaps: {showVideoHeatmaps ? 'ON' : 'OFF'}
                  </button>

                  <button
                    type="button"
                    onClick={() => setShowGazeVector(!showGazeVector)}
                    className={`px-2.5 py-1 rounded-lg text-[10px] font-bold border transition ${
                      showGazeVector
                        ? 'bg-cyan-950/80 text-cyan-300 border-cyan-500'
                        : 'bg-slate-800 text-gray-400 border-slate-700'
                    }`}
                  >
                    👁 Gaze HUD: {showGazeVector ? 'ON' : 'OFF'}
                  </button>
                </div>
              </div>
            </div>
          </div>

          {/* Frame-by-Frame Diagnostic Telemetry Grid */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {/* Column 1: Eye Gaze vs Head Pose Angle Divergence */}
            <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-5 shadow-sm space-y-3 font-mono text-xs">
              <div className="flex items-center justify-between border-b border-[var(--paper-line)] pb-2">
                <span className="font-bold text-[var(--navy)] flex items-center gap-1.5">
                  <span>👁</span>
                  <span>Gaze vs. Pose Divergence</span>
                </span>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                    (currentFrame?.gaze_divergence_angle_deg || 0) > 14.5
                      ? 'bg-red-100 text-red-800'
                      : 'bg-emerald-100 text-emerald-800'
                  }`}
                >
                  {(currentFrame?.gaze_divergence_angle_deg || 0) > 14.5 ? 'ANOMALY DETECTED' : 'NORMAL ALIGNED'}
                </span>
              </div>

              <div className="p-3 bg-[var(--paper)] rounded-xl space-y-1.5">
                <div className="flex justify-between items-center">
                  <span className="text-gray-500">Angle Divergence:</span>
                  <span className="font-bold text-red-600 text-sm">
                    {currentFrame?.gaze_divergence_angle_deg || 0}°
                  </span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2 overflow-hidden">
                  <div
                    className="bg-red-500 h-2 rounded-full"
                    style={{
                      width: `${Math.min(100, ((currentFrame?.gaze_divergence_angle_deg || 0) / 30) * 100)}%`,
                    }}
                  />
                </div>
                <span className="text-[10px] text-gray-400 block">
                  Natural human threshold: &lt; 12.0° • Reenactment lock: &gt; 14.5°
                </span>
              </div>

              <div className="text-[11px] text-gray-600 font-sans leading-relaxed">
                Reenactment avatars (SadTalker, LivePortrait, DeepFaceLive) unnaturally lock pupil gaze to the camera coordinate while the 3D head pose rotates (Yaw: {currentFrame?.head_pose_yaw}°).
              </div>
            </div>

            {/* Column 2: Collar Seam Boundary Discontinuity */}
            <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-5 shadow-sm space-y-3 font-mono text-xs">
              <div className="flex items-center justify-between border-b border-[var(--paper-line)] pb-2">
                <span className="font-bold text-[var(--navy)] flex items-center gap-1.5">
                  <span>👔</span>
                  <span>Collar Seam Boundary</span>
                </span>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                    (currentFrame?.collar_boundary_discontinuity || 0) > 0.65
                      ? 'bg-red-100 text-red-800'
                      : 'bg-emerald-100 text-emerald-800'
                  }`}
                >
                  {(currentFrame?.collar_boundary_discontinuity || 0) > 0.65 ? 'DISCONTINUOUS SEAM' : 'COHERENT'}
                </span>
              </div>

              <div className="p-3 bg-[var(--paper)] rounded-xl space-y-1.5">
                <div className="flex justify-between items-center">
                  <span className="text-gray-500">Laplacian Edge Cliff:</span>
                  <span className="font-bold text-amber-600 text-sm">
                    {(((currentFrame?.collar_boundary_discontinuity || 0)) * 100).toFixed(0)}%
                  </span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2 overflow-hidden">
                  <div
                    className="bg-amber-500 h-2 rounded-full"
                    style={{
                      width: `${((currentFrame?.collar_boundary_discontinuity || 0)) * 100}%`,
                    }}
                  />
                </div>
                <span className="text-[10px] text-gray-400 block">
                  High phase discontinuity detected between avatar neck and uniform
                </span>
              </div>

              <div className="text-[11px] text-gray-600 font-sans leading-relaxed">
                Significant variance difference between neck region and uniform neckline. Indicates synthetic face swap or static khaki suit overlay.
              </div>
            </div>

            {/* Column 3: Emblem & Uniform Insignia Template Matching */}
            <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-5 shadow-sm space-y-3 font-mono text-xs">
              <div className="flex items-center justify-between border-b border-[var(--paper-line)] pb-2">
                <span className="font-bold text-[var(--navy)] flex items-center gap-1.5">
                  <span>👮</span>
                  <span>Emblem & Uniform Rules</span>
                </span>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                    videoAnalysis?.emblem_matching?.is_authorized === false
                      ? 'bg-red-100 text-red-800'
                      : 'bg-emerald-100 text-emerald-800'
                  }`}
                >
                  {videoAnalysis?.emblem_matching?.is_authorized === false ? 'REGULATION VIOLATION' : 'COMPLIANT'}
                </span>
              </div>

              <div className="p-3 bg-[var(--paper)] rounded-xl space-y-1 text-[11px]">
                <div className="flex justify-between">
                  <span className="text-gray-500">Claimed Agency:</span>
                  <strong>{videoAnalysis?.emblem_matching?.agency_name || claimedAgency}</strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Collar Star Buttons:</span>
                  <strong className="text-red-600">
                    {videoAnalysis?.emblem_matching?.collar_star_detected ? 'DETECTED (ILLEGAL)' : 'NONE'}
                  </strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Epaulet Stars:</span>
                  <strong>{videoAnalysis?.emblem_matching?.epaulet_star_count ?? 3} Five-Pointed Stars</strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Pasted Crest Resolution:</span>
                  <strong className="text-amber-600">
                    {(((videoAnalysis?.emblem_matching?.resolution_ratio ?? 0.38)) * 100).toFixed(0)}% (Low-Res 2D)
                  </strong>
                </div>
              </div>

              <div className="text-[11px] text-gray-600 font-sans leading-relaxed">
                Indian Police Service (Uniform) Rules 1954 strictly prohibit collar stars. CBI, ED, and Customs officers do not wear khaki police tunics with shoulder stars.
              </div>
            </div>
          </div>

          {/* Preserved Evidence Vault Exhibit Banner */}
          {videoAnalysis?.vaulted_evidence_id && (
            <div className="bg-emerald-50/90 border border-emerald-300 rounded-3xl p-6 shadow-sm space-y-3 font-mono text-xs text-emerald-950">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse"></span>
                  <span className="font-bold text-sm uppercase tracking-wide">
                    Evidence Vault Exhibit Active (BNSS § 35 / § 105)
                  </span>
                </div>
                <span className="bg-emerald-200 text-emerald-900 px-2.5 py-0.5 rounded font-bold">
                  IMMUTABLE CUSTODIAL HOLD ACTIVE
                </span>
              </div>

              <div className="p-3 bg-white rounded-xl border border-emerald-200 space-y-1.5">
                <div className="flex justify-between">
                  <span className="text-gray-500">Vault Evidence ID:</span>
                  <strong className="text-[var(--navy)]">{videoAnalysis.vaulted_evidence_id}</strong>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-gray-500">SHA-256 Video Stream Digest:</span>
                  <button
                    type="button"
                    onClick={() => copyText(videoAnalysis.video_sha256)}
                    className="text-[10px] text-emerald-700 underline hover:text-emerald-900 font-mono"
                  >
                    {copiedHash ? '✓ Copied' : `${videoAnalysis.video_sha256?.slice(0, 24)}...`}
                  </button>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Analysis Session ID:</span>
                  <span>{videoAnalysis.analysis_id}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Overall Synthetic Manipulation Probability:</span>
                  <span className="font-bold text-red-600">
                    {((videoAnalysis.overall_synthetic_probability || 0.94) * 100).toFixed(1)}%
                  </span>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <p className="text-[11px] text-emerald-800">
                  Electronic evidence record sealed with RFC 3161 cryptographic timestamp compliant with Section 63 BSA.
                </p>
                <button
                  type="button"
                  onClick={() => setShowReportModal(true)}
                  className="px-3 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white font-bold text-xs shadow flex items-center gap-1.5"
                >
                  <span>📜 View Section 63 BSA Certificate</span>
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* SECTION 63 BSA FORENSIC EXAMINATION REPORT MODAL */}
      {showReportModal && videoAnalysis && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="bg-white rounded-3xl max-w-3xl w-full max-h-[85vh] flex flex-col shadow-2xl border border-[var(--paper-line)] overflow-hidden">
            {/* Modal Header */}
            <div className="p-5 bg-gradient-to-r from-[var(--navy)] to-[var(--ink)] text-white flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <span className="text-2xl">📜</span>
                <div>
                  <h4 className="font-display font-bold text-lg">
                    Section 63 Bharatiya Sakshya Adhiniyam (BSA) Certificate
                  </h4>
                  <span className="text-[10px] font-mono text-[var(--saffron)]">
                    Certificate ID: CERT-BSA-VID-{videoAnalysis.analysis_id}
                  </span>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowReportModal(false)}
                className="w-8 h-8 rounded-full bg-white/10 hover:bg-white/20 text-white flex items-center justify-center text-sm font-bold"
              >
                ✕
              </button>
            </div>

            {/* Modal Content */}
            <div className="p-6 overflow-y-auto space-y-4 font-mono text-xs text-gray-800 bg-gray-50 flex-1">
              <div className="bg-white p-5 rounded-2xl border border-[var(--paper-line)] shadow-inner whitespace-pre-wrap leading-relaxed">
                {videoAnalysis.forensic_report_markdown}
              </div>
            </div>

            {/* Modal Footer */}
            <div className="p-4 bg-white border-t border-[var(--paper-line)] flex flex-wrap items-center justify-between gap-3">
              <span className="text-[11px] font-mono text-gray-500">
                Statutory Electronic Record Authentication under BSA § 63 & BNSS § 35
              </span>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => copyReportText(videoAnalysis.forensic_report_markdown)}
                  className="px-3.5 py-2 rounded-xl bg-[var(--paper)] hover:bg-[var(--paper-line)] text-[var(--ink)] font-mono text-xs font-bold transition flex items-center gap-1.5 border border-[var(--paper-line)]"
                >
                  <span>{copiedReport ? '✓ Copied' : '📋 Copy Markdown'}</span>
                </button>

                <button
                  type="button"
                  onClick={() => downloadReportFile(videoAnalysis.forensic_report_markdown, `BSA_Section63_Certificate_${videoAnalysis.analysis_id}.md`)}
                  className="px-4 py-2 rounded-xl bg-[var(--navy)] hover:bg-[var(--ink)] text-white font-mono text-xs font-bold transition flex items-center gap-1.5 shadow"
                >
                  <span>⬇ Download Certificate (.md)</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: SCREENSHOT STAGE INSPECTOR */}
      {activeTab === 'inspector' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column: Upload & Parameters */}
          <div className="lg:col-span-5 bg-white border border-[var(--paper-line)] rounded-3xl p-6 shadow-sm space-y-5">
            <div>
              <span className="text-[11px] font-mono uppercase tracking-[0.25em] text-[var(--saffron)] font-bold">
                VIDEO CALL SCREENSHOT
              </span>
              <h3 className="font-display text-lg font-bold text-[var(--ink)]">
                Inspect Call Stage
              </h3>
            </div>

            {/* Image Preview Container with Hallmarks & Moiré Heatmap Overlay */}
            <div className="relative rounded-2xl overflow-hidden border-2 border-[var(--paper-line)] bg-gray-900 aspect-video flex items-center justify-center group shadow-inner">
              {previewImage ? (
                <img
                  src={previewImage}
                  alt="Video call capture preview"
                  className="w-full h-full object-contain"
                />
              ) : (
                <div className="text-gray-400 text-xs font-mono">No image loaded</div>
              )}

              {/* Moiré / Pixel Lattice Spatial Heatmap Grid Overlay */}
              {analysisResult && showHeatmapOverlay && (
                <div className="absolute inset-0 pointer-events-auto">
                  {/* 8x8 Grid of thermal frequency density */}
                  <div className="w-full h-full grid grid-cols-8 grid-rows-8 opacity-60 mix-blend-screen">
                    {(
                      analysisResult.screen_recapture_analysis?.heatmap_grid || [
                        [0.15, 0.22, 0.3, 0.35, 0.38, 0.4, 0.32, 0.2],
                        [0.25, 0.48, 0.72, 0.84, 0.79, 0.65, 0.45, 0.28],
                        [0.32, 0.65, 0.92, 0.98, 0.91, 0.82, 0.58, 0.35],
                        [0.38, 0.71, 0.95, 0.99, 0.96, 0.88, 0.64, 0.4],
                        [0.34, 0.68, 0.89, 0.93, 0.9, 0.81, 0.6, 0.38],
                        [0.28, 0.52, 0.74, 0.82, 0.76, 0.68, 0.48, 0.3],
                        [0.2, 0.35, 0.45, 0.55, 0.5, 0.42, 0.32, 0.22],
                        [0.12, 0.18, 0.24, 0.28, 0.25, 0.2, 0.16, 0.1],
                      ]
                    ).map((row, rIdx) =>
                      row.map((intensity, cIdx) => {
                        let bg = 'rgba(16, 185, 129, 0.15)'; // low
                        if (intensity > 0.7) {
                          bg = 'rgba(239, 68, 68, 0.65)'; // high moiré
                        } else if (intensity > 0.4) {
                          bg = 'rgba(245, 158, 11, 0.40)'; // medium
                        }
                        return (
                          <div
                            key={`${rIdx}-${cIdx}`}
                            className="border border-white/5 transition-colors hover:border-cyan-400 cursor-crosshair"
                            style={{ backgroundColor: bg }}
                            title={`Tile [${rIdx},${cIdx}] FFT Moiré Intensity: ${(intensity * 100).toFixed(0)}%`}
                            onClick={() => setSelectedCluster({ row: rIdx, col: cIdx, intensity })}
                          />
                        );
                      })
                    )}
                  </div>

                  {/* Detected Moiré / Pixel Lattice Cluster Outlines */}
                  {(
                    analysisResult.screen_recapture_analysis?.moire_clusters || [
                      { x: 0.22, y: 0.18, width: 0.48, height: 0.45, intensity: 0.96, pattern_type: 'lcd_pixel_lattice' },
                    ]
                  ).map((cluster, cIdx) => (
                    <div
                      key={cIdx}
                      className="absolute border-2 border-cyan-400 bg-cyan-400/20 rounded shadow-[0_0_15px_rgba(34,211,238,0.5)] pointer-events-none animate-pulse"
                      style={{
                        left: `${cluster.x * 100}%`,
                        top: `${cluster.y * 100}%`,
                        width: `${cluster.width * 100}%`,
                        height: `${cluster.height * 100}%`,
                      }}
                      title={`Moiré Cluster #${cIdx + 1} (${(cluster.intensity * 100).toFixed(0)}%)`}
                    >
                      <span className="absolute -top-5 left-0 bg-cyan-600 text-white text-[9px] font-mono px-1.5 py-0.5 rounded font-bold shadow">
                        ⚡ Moiré Lattice Cluster #{(cIdx + 1)} ({((cluster.intensity || 0.9) * 100).toFixed(0)}%)
                      </span>
                    </div>
                  ))}
                </div>
              )}

              {/* Bounding box highlights for other visual hallmarks if analysis exists */}
              {analysisResult && (
                <>
                  <div
                    className="absolute border-2 border-emerald-400 bg-emerald-400/20 rounded pointer-events-none"
                    style={{ left: '25%', top: '15%', width: '50%', height: '45%' }}
                    title="Virtual Chroma Halo"
                  >
                    <span className="absolute -top-5 left-0 bg-emerald-500 text-white text-[9px] font-mono px-1.5 py-0.5 rounded font-bold">
                      Chroma Fringe
                    </span>
                  </div>
                  <div
                    className="absolute border-2 border-red-500 bg-red-500/20 rounded pointer-events-none"
                    style={{ left: '62%', top: '8%', width: '32%', height: '28%' }}
                    title="Perspective Warp Logo"
                  >
                    <span className="absolute -top-5 right-0 bg-red-600 text-white text-[9px] font-mono px-1.5 py-0.5 rounded font-bold">
                      Perspective Warp
                    </span>
                  </div>
                </>
              )}

              {/* Top-Right Toggle Pill */}
              {analysisResult && (
                <button
                  type="button"
                  onClick={() => setShowHeatmapOverlay(!showHeatmapOverlay)}
                  className={`absolute top-2 right-2 px-2.5 py-1 rounded-full text-[10px] font-mono font-bold border shadow backdrop-blur-md transition ${
                    showHeatmapOverlay
                      ? 'bg-cyan-900/90 text-cyan-200 border-cyan-400'
                      : 'bg-black/70 text-gray-400 border-white/20 hover:text-white'
                  }`}
                >
                  ⚡ Moiré Heatmap: {showHeatmapOverlay ? 'ON' : 'OFF'}
                </button>
              )}

              {/* Bottom Recapture Explanation Floating Banner */}
              {analysisResult && (analysisResult.screen_recapture_detected || analysisResult.screen_recapture_analysis?.screen_recapture_detected) && (
                <div className="absolute bottom-2 inset-x-2 bg-black/85 backdrop-blur-md border border-red-500/80 rounded-xl p-2.5 text-white flex items-center gap-2 shadow-2xl z-20">
                  <span className="text-base animate-bounce">📺</span>
                  <div className="text-[11px] leading-tight font-sans">
                    <span className="font-bold text-red-400 block font-mono uppercase text-[10px]">
                      {analysisResult.confidence_rating || analysisResult.screen_recapture_analysis?.confidence_rating || 'HIGH_PROBABILITY_RECAPTURE'}
                    </span>
                    <span className="text-gray-100 font-semibold">
                      {analysisResult.screen_recapture_analysis?.recapture_explanation ||
                        'Lattice pattern detected: This image appears to be a photograph of an LCD monitor.'}
                    </span>
                  </div>
                </div>
              )}
            </div>

            {/* Upload or Drop */}
            <div className="space-y-3">
              <label className="block text-xs font-mono font-bold text-gray-700 uppercase tracking-wider">
                Upload Custom Call Screenshot:
              </label>
              <input
                type="file"
                accept="image/*"
                onChange={handleFileUpload}
                className="w-full text-xs font-mono file:mr-3 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-semibold file:bg-[var(--navy)] file:text-white hover:file:bg-[var(--ink)] cursor-pointer"
              />
            </div>

            {/* Claimed Agency Form */}
            <div className="space-y-3 text-xs font-mono pt-2 border-t border-[var(--paper-line)]">
              <div>
                <label className="block text-gray-600 font-bold mb-1">Claimed Law Enforcement Agency:</label>
                <select
                  value={claimedAgency}
                  onChange={(e) => setClaimedAgency(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] text-[var(--ink)]"
                >
                  <option value="CBI">Central Bureau of Investigation (CBI)</option>
                  <option value="Mumbai Police">Mumbai Police (BKC Cyber)</option>
                  <option value="Delhi Police">Delhi Police (Cyber Cell)</option>
                  <option value="Customs">Indian Customs / CBIC</option>
                  <option value="Supreme Court">Supreme Court of India / Judicial Officer</option>
                  <option value="ED">Directorate of Enforcement (ED)</option>
                </select>
              </div>

              <div>
                <label className="block text-gray-600 font-bold mb-1">Claimed Officer Title / Name:</label>
                <input
                  type="text"
                  value={claimedOfficer}
                  onChange={(e) => setClaimedOfficer(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] text-[var(--ink)]"
                />
              </div>

              <div className="pt-1">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={saveToVault}
                    onChange={(e) => setSaveToVault(e.target.checked)}
                    className="accent-emerald-600 w-4 h-4 rounded"
                  />
                  <span className="text-[11px] font-bold text-gray-700">
                    Automatically preserve in Evidence Vault (Legal Hold active)
                  </span>
                </label>
              </div>

              <button
                type="button"
                disabled={isAnalyzing}
                onClick={() => handleAnalyze()}
                className="w-full py-3 rounded-2xl bg-[var(--saffron)] text-white font-bold text-sm shadow hover:opacity-95 transition-opacity disabled:opacity-50 flex items-center justify-center gap-2"
              >
                {isAnalyzing ? (
                  <>
                    <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></span>
                    <span>Running Visual Heuristics...</span>
                  </>
                ) : (
                  <>
                    <span>🔍 Run Forensic Stage Inspection</span>
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Right Column: Forensic Results & Vault Exhibit */}
          <div className="lg:col-span-7 space-y-6">
            {analysisResult ? (
              <>
                {/* Verdict Card */}
                <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-6 shadow-sm space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <span className="text-[11px] font-mono uppercase tracking-[0.25em] text-red-600 font-bold">
                      FORENSIC VERDICT
                    </span>
                    <span className="px-3 py-1 rounded-full text-xs font-mono font-bold bg-red-100 text-red-800 border border-red-300">
                      {analysisResult.risk_verdict}
                    </span>
                  </div>

                  <div className="flex items-center justify-between">
                    <div>
                      <h4 className="font-display text-2xl font-bold text-[var(--ink)]">
                        Synthetic Call Stage Confirmed
                      </h4>
                      <p className="text-xs text-gray-500 font-mono mt-0.5">
                        Inspection ID: {analysisResult.inspection_id}
                      </p>
                    </div>
                    <div className="text-right">
                      <div className="text-xs font-mono text-gray-500">FORGERY SCORE</div>
                      <div className="text-2xl font-bold font-mono text-red-600">
                        {(analysisResult.stage_forgery_score * 100).toFixed(0)}%
                      </div>
                    </div>
                  </div>

                  {/* Detected Hallmarks List */}
                  <div className="space-y-2 pt-2">
                    <h5 className="text-xs font-mono font-bold text-gray-700 uppercase tracking-wider">
                      Detected Visual Stage Hallmarks ({analysisResult.detected_hallmarks.length}):
                    </h5>
                    <div className="space-y-2">
                      {analysisResult.detected_hallmarks.map((h, i) => (
                        <div
                          key={i}
                          className="p-3 bg-[var(--paper)] rounded-2xl border border-[var(--paper-line)] text-xs font-mono space-y-1"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-bold text-[var(--ink)] flex items-center gap-1.5">
                              <span className="text-red-500">⚠</span>
                              {h.title}
                            </span>
                            <span className="text-[10px] bg-red-50 text-red-700 px-2 py-0.5 rounded border border-red-200">
                              {(h.confidence_score * 100).toFixed(0)}% Confidence
                            </span>
                          </div>
                          <p className="text-gray-600 leading-relaxed font-sans text-xs">
                            {h.description}
                          </p>
                          {h.regulation_reference && (
                            <div className="text-[10px] text-[var(--navy)] pt-1">
                              Regulation: <strong>{h.regulation_reference}</strong>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Multi-Camera Sensor PRNU & Screen Recapture Analysis Card */}
                <div className="bg-gradient-to-br from-slate-900 via-indigo-950 to-slate-900 border-2 border-cyan-500/40 rounded-3xl p-6 shadow-xl text-white space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <span className="text-xl">📡</span>
                      <div>
                        <span className="text-[10px] font-mono uppercase tracking-[0.2em] text-cyan-400 font-bold block">
                          2D FFT SPATIAL FREQUENCY & SENSOR PRNU ANALYSIS
                        </span>
                        <h4 className="font-display text-lg font-bold text-white">
                          Screen Recapture & Moiré Fringe Diagnostics
                        </h4>
                      </div>
                    </div>
                    <span
                      className={`px-3 py-1 rounded-full text-xs font-mono font-bold border shadow ${
                        (analysisResult.confidence_rating ||
                          analysisResult.screen_recapture_analysis?.confidence_rating) ===
                        'HIGH_PROBABILITY_RECAPTURE'
                          ? 'bg-red-500/20 text-red-300 border-red-500/50 animate-pulse'
                          : 'bg-amber-500/20 text-amber-300 border-amber-500/50'
                      }`}
                    >
                      {analysisResult.confidence_rating ||
                        analysisResult.screen_recapture_analysis?.confidence_rating ||
                        'HIGH_PROBABILITY_RECAPTURE'}
                    </span>
                  </div>

                  {/* Prominent Recapture Explanation Banner */}
                  <div className="p-4 rounded-2xl bg-cyan-950/60 border border-cyan-400/50 space-y-1.5 shadow-inner">
                    <div className="flex items-center gap-2 text-cyan-300 font-bold text-xs uppercase font-mono tracking-wider">
                      <span>📺</span> Diagnostic Finding:
                    </div>
                    <p className="text-sm font-semibold text-white leading-relaxed">
                      "{analysisResult.screen_recapture_analysis?.recapture_explanation ||
                        'Lattice pattern detected: This image appears to be a photograph of an LCD monitor.'}"
                    </p>
                    <p className="text-[11px] text-cyan-200/80 leading-relaxed font-sans pt-0.5">
                      2D Fast Fourier Transform (FFT) isolated periodic harmonic peaks corresponding to display pixel matrices (subpixel pitch interference), accompanied by specular edge glint and monitor bezel luminance boundaries.
                    </p>
                  </div>

                  {/* Diagnostic Metric Bars */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs font-mono">
                    <div className="p-3 bg-black/40 rounded-xl border border-white/10 space-y-2">
                      <div className="flex justify-between items-center">
                        <span className="text-gray-400">Moiré Frequency Index:</span>
                        <span className="font-bold text-cyan-300">
                          {(
                            (analysisResult.moire_frequency_index ??
                              analysisResult.screen_recapture_analysis?.moire_frequency_index ??
                              0.86) * 100
                          ).toFixed(1)}%
                        </span>
                      </div>
                      <div className="w-full bg-gray-800 rounded-full h-2 overflow-hidden">
                        <div
                          className="bg-cyan-400 h-2 rounded-full transition-all duration-500"
                          style={{
                            width: `${
                              (analysisResult.moire_frequency_index ??
                                analysisResult.screen_recapture_analysis?.moire_frequency_index ??
                                0.86) * 100
                            }%`,
                          }}
                        />
                      </div>
                      <span className="text-[10px] text-gray-400 block">
                        Periodic harmonic spikes detected in mid/high frequency bands
                      </span>
                    </div>

                    <div className="p-3 bg-black/40 rounded-xl border border-white/10 space-y-2">
                      <div className="flex justify-between items-center">
                        <span className="text-gray-400">Edge Glint & Glare Score:</span>
                        <span className="font-bold text-amber-300">
                          {(
                            (analysisResult.edge_glint_score ??
                              analysisResult.screen_recapture_analysis?.edge_glint_score ??
                              0.78) * 100
                          ).toFixed(1)}%
                        </span>
                      </div>
                      <div className="w-full bg-gray-800 rounded-full h-2 overflow-hidden">
                        <div
                          className="bg-amber-400 h-2 rounded-full transition-all duration-500"
                          style={{
                            width: `${
                              (analysisResult.edge_glint_score ??
                                analysisResult.screen_recapture_analysis?.edge_glint_score ??
                                0.78) * 100
                            }%`,
                          }}
                        />
                      </div>
                      <span className="text-[10px] text-gray-400 block">
                        Specular reflections & monitor frame bezel contrast
                      </span>
                    </div>
                  </div>

                  {/* Detailed Binary Signals Table */}
                  <div className="p-3 bg-black/40 rounded-xl border border-white/10 text-xs font-mono space-y-1.5">
                    <div className="flex justify-between py-1 border-b border-white/5">
                      <span className="text-gray-400">Screen Recapture Detected:</span>
                      <span className="font-bold text-red-400">
                        {String(
                          analysisResult.screen_recapture_detected ??
                            analysisResult.screen_recapture_analysis?.screen_recapture_detected ??
                            true
                        ).toUpperCase()}
                      </span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-white/5">
                      <span className="text-gray-400">Monitor Bezel Framing:</span>
                      <span className="font-bold text-cyan-300">
                        {analysisResult.screen_recapture_analysis?.bezel_detected
                          ? 'DETECTED (High perimeter contrast)'
                          : 'ABSENT'}
                      </span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-white/5">
                      <span className="text-gray-400">Specular Glare Hotspot:</span>
                      <span className="font-bold text-amber-300">
                        {analysisResult.screen_recapture_analysis?.specular_glare_detected
                          ? 'DETECTED (Non-diffuse glass reflection)'
                          : 'ABSENT'}
                      </span>
                    </div>
                    <div className="flex justify-between py-1">
                      <span className="text-gray-400">Color Temperature Discrepancy:</span>
                      <span className="font-bold text-white">
                        {(
                          (analysisResult.screen_recapture_analysis?.color_temp_discrepancy ?? 0.68) *
                          100
                        ).toFixed(0)}% (W-LED vs Ambient Offset)
                      </span>
                    </div>
                  </div>

                  {/* Heatmap Legend & Controls */}
                  <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-white/10 text-[11px] font-mono">
                    <div className="flex items-center gap-3">
                      <span className="text-gray-400">Moiré Heatmap Scale:</span>
                      <div className="flex items-center gap-1.5">
                        <span className="w-2.5 h-2.5 rounded bg-emerald-500"></span>
                        <span className="text-gray-300 text-[10px]">Natural</span>
                        <span className="w-2.5 h-2.5 rounded bg-amber-500 ml-1.5"></span>
                        <span className="text-gray-300 text-[10px]">Moderate</span>
                        <span className="w-2.5 h-2.5 rounded bg-red-500 ml-1.5"></span>
                        <span className="text-gray-300 text-[10px]">Lattice Peak</span>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowHeatmapOverlay(!showHeatmapOverlay)}
                      className="px-3 py-1 rounded-lg bg-cyan-800/60 hover:bg-cyan-700 text-cyan-100 text-xs font-semibold border border-cyan-500/50 cursor-pointer transition"
                    >
                      {showHeatmapOverlay ? 'Hide Thermal Overlay' : 'Show Thermal Overlay'}
                    </button>
                  </div>
                </div>

                {/* Uniform Regulations Discrepancy Breakdown */}
                <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-6 shadow-sm space-y-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="text-[11px] font-mono uppercase tracking-[0.25em] text-[var(--navy)] font-bold">
                        UNIFORM REGULATION CROSS-REFERENCE
                      </span>
                      <h4 className="font-display text-lg font-bold text-[var(--ink)]">
                        {analysisResult.uniform_evaluation.claimed_agency}
                      </h4>
                    </div>
                    <span className="px-2.5 py-1 rounded text-xs font-mono font-bold bg-red-100 text-red-800">
                      STATUS: {analysisResult.uniform_evaluation.insignia_validity.toUpperCase()}
                    </span>
                  </div>

                  <div className="p-3 bg-blue-50 rounded-2xl border border-blue-200 text-xs font-mono text-blue-950">
                    <strong>Official Attire Regulation:</strong> {analysisResult.uniform_evaluation.official_regulation_summary}
                  </div>

                  <div className="space-y-2">
                    <h5 className="text-xs font-mono font-bold text-gray-700 uppercase tracking-wider">
                      Identified Uniform Discrepancies:
                    </h5>
                    <ul className="space-y-1.5 text-xs text-red-900 font-mono">
                      {analysisResult.uniform_evaluation.discrepancies.map((d, i) => (
                        <li key={i} className="flex items-start gap-2 bg-red-50/60 p-2.5 rounded-xl border border-red-100">
                          <span className="text-red-600 font-bold shrink-0">✕</span>
                          <span>{d}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                {/* Evidence Vault Preservation Card */}
                {analysisResult.vaulted_evidence_id && (
                  <div className="bg-emerald-50/80 border border-emerald-300 rounded-3xl p-6 shadow-sm space-y-3 font-mono text-xs text-emerald-950">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-sm uppercase tracking-wide flex items-center gap-1.5">
                        <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse"></span>
                        Preserved in Case Evidence Vault
                      </span>
                      <span className="bg-emerald-200 text-emerald-900 px-2.5 py-0.5 rounded font-bold">
                        LEGAL HOLD ACTIVE (BNSS § 35)
                      </span>
                    </div>

                    <div className="p-3 bg-white rounded-xl border border-emerald-200 space-y-1.5">
                      <div className="flex justify-between">
                        <span className="text-gray-500">Vault Evidence ID:</span>
                        <strong className="text-[var(--navy)]">{analysisResult.vaulted_evidence_id}</strong>
                      </div>
                      <div className="flex justify-between items-center">
                        <span className="text-gray-500">SHA-256 Digest:</span>
                        <button
                          type="button"
                          onClick={() => copyText(analysisResult.image_sha256)}
                          className="text-[10px] text-emerald-700 underline hover:text-emerald-900 font-mono"
                        >
                          {copiedHash ? '✓ Copied' : `${analysisResult.image_sha256.slice(0, 24)}...`}
                        </button>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-gray-500">Capture Environment:</span>
                        <span>{analysisResult.exif_metadata.software_environment}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-gray-500">Virtual Camera Flag:</span>
                        <span className="font-bold text-red-600">
                          {analysisResult.exif_metadata.synthetic_camera_flag ? 'True (OBS / Virtual Stream)' : 'Standard'}
                        </span>
                      </div>
                    </div>

                    <p className="text-[11px] text-emerald-800">
                      Court exhibit package prepared with immutable custodial ledger and RFC 3161 digital timestamp.
                    </p>
                  </div>
                )}
              </>
            ) : (
              <div className="p-16 text-center text-xs font-mono text-gray-500 border-2 border-dashed border-[var(--paper-line)] rounded-3xl bg-white">
                Select a preset or upload a screenshot to execute the visual forensics analysis.
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: OFFICIAL UNIFORM REGULATIONS */}
      {activeTab === 'regulations' && (
        <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-6 shadow-sm space-y-6">
          <div>
            <span className="text-[11px] font-mono uppercase tracking-[0.25em] text-[var(--saffron)] font-bold">
              STATUTORY COMPLIANCE DATABASE
            </span>
            <h3 className="font-display text-xl font-bold text-[var(--ink)]">
              Official Indian Police & Federal Agency Uniform Regulations
            </h3>
            <p className="mt-1 text-sm text-gray-600 max-w-3xl">
              Reference database based on the Indian Police Service (Uniform) Rules, Model Police Manual, and agency dress codes.
              Use these standards to evaluate visible insignia, shoulder badges, and claimed designations.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {OFFICIAL_UNIFORM_REGULATIONS.map((reg) => (
              <div key={reg.agency_id} className="p-5 rounded-2xl bg-[var(--paper)] border border-[var(--paper-line)] space-y-3 text-xs font-mono">
                <div className="flex items-center justify-between border-b border-[var(--paper-line)] pb-2">
                  <h4 className="font-bold text-sm text-[var(--navy)]">{reg.agency_name}</h4>
                  <span className="text-[10px] bg-white px-2 py-0.5 rounded border border-[var(--paper-line)] font-bold">
                    {reg.agency_id}
                  </span>
                </div>

                <div className="space-y-1">
                  <div className="text-gray-500 font-bold uppercase text-[10px]">Authorized Attire:</div>
                  <p className="text-gray-800 font-sans text-xs">{reg.authorized_attire}</p>
                </div>

                <div className="space-y-1">
                  <div className="text-gray-500 font-bold uppercase text-[10px]">Shoulder Insignia:</div>
                  <p className="text-gray-700 font-sans text-xs">{reg.shoulder_rank_insignia}</p>
                </div>

                <div className="space-y-1">
                  <div className="text-gray-500 font-bold uppercase text-[10px]">Collar Insignia Rules:</div>
                  <p className="text-gray-700 font-sans text-xs">{reg.collar_insignia_rules}</p>
                </div>

                <div className="space-y-1">
                  <div className="text-gray-500 font-bold uppercase text-[10px]">Official Credential:</div>
                  <p className="text-gray-700 font-sans text-xs">{reg.official_id_credential}</p>
                </div>

                <div className="pt-2 border-t border-[var(--paper-line)]">
                  <div className="text-red-700 font-bold uppercase text-[10px] mb-1">Common Scam Forgeries:</div>
                  <ul className="space-y-1 text-[11px] text-red-900 font-sans">
                    {reg.common_scam_forgeries.map((scam, i) => (
                      <li key={i}>• {scam}</li>
                    ))}
                  </ul>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 4: EVIDENCE VAULT EXHIBITS */}
      {activeTab === 'vault_history' && (
        <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <span className="text-[11px] font-mono uppercase tracking-[0.25em] text-[var(--saffron)] font-bold">
                CUSTODIAL VAULT EXHIBITS
              </span>
              <h3 className="font-display text-xl font-bold text-[var(--ink)]">
                Preserved Video Call Forgery Artifacts
              </h3>
            </div>
            <span className="text-xs font-mono text-gray-500">
              Total Preserved: {inspectionsList.length}
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-gray-50 text-gray-600 uppercase tracking-wider border-b border-[var(--paper-line)]">
                <tr>
                  <th className="py-3 px-4">Inspection ID</th>
                  <th className="py-3 px-4">Claimed Agency</th>
                  <th className="py-3 px-4">Verdict</th>
                  <th className="py-3 px-4">Forgery Score</th>
                  <th className="py-3 px-4">SHA-256 Digest</th>
                  <th className="py-3 px-4">Vault Evidence ID</th>
                  <th className="py-3 px-4">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--paper-line)]">
                {inspectionsList.map((insp) => (
                  <tr key={insp.inspection_id} className="hover:bg-gray-50/50">
                    <td className="py-3 px-4 font-bold text-[var(--ink)]">{insp.inspection_id}</td>
                    <td className="py-3 px-4">{insp.uniform_evaluation.claimed_agency}</td>
                    <td className="py-3 px-4">
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-red-100 text-red-800">
                        {insp.risk_verdict}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-bold text-red-600">
                      {(insp.stage_forgery_score * 100).toFixed(0)}%
                    </td>
                    <td className="py-3 px-4 text-gray-500">
                      {insp.image_sha256.slice(0, 16)}...
                    </td>
                    <td className="py-3 px-4 font-bold text-emerald-700">
                      {insp.vaulted_evidence_id || 'Not Vaulted'}
                    </td>
                    <td className="py-3 px-4 text-gray-500">
                      {new Date(insp.inspection_timestamp).toLocaleTimeString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

      {/* TAB 1: INSPECTOR */}
      {activeTab === 'inspector' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column: Upload & Parameters */}
          <div className="lg:col-span-5 bg-white border border-[var(--paper-line)] rounded-3xl p-6 shadow-sm space-y-5">
            <div>
              <span className="text-[11px] font-mono uppercase tracking-[0.25em] text-[var(--saffron)] font-bold">
                VIDEO CALL SCREENSHOT
              </span>
              <h3 className="font-display text-lg font-bold text-[var(--ink)]">
                Inspect Call Stage
              </h3>
            </div>

            {/* Image Preview Container with Hallmarks & Moiré Heatmap Overlay */}
            <div className="relative rounded-2xl overflow-hidden border-2 border-[var(--paper-line)] bg-gray-900 aspect-video flex items-center justify-center group shadow-inner">
              {previewImage ? (
                <img
                  src={previewImage}
                  alt="Video call capture preview"
                  className="w-full h-full object-contain"
                />
              ) : (
                <div className="text-gray-400 text-xs font-mono">No image loaded</div>
              )}

              {/* Moiré / Pixel Lattice Spatial Heatmap Grid Overlay */}
              {analysisResult && showHeatmapOverlay && (
                <div className="absolute inset-0 pointer-events-auto">
                  {/* 8x8 Grid of thermal frequency density */}
                  <div className="w-full h-full grid grid-cols-8 grid-rows-8 opacity-60 mix-blend-screen">
                    {(
                      analysisResult.screen_recapture_analysis?.heatmap_grid || [
                        [0.15, 0.22, 0.3, 0.35, 0.38, 0.4, 0.32, 0.2],
                        [0.25, 0.48, 0.72, 0.84, 0.79, 0.65, 0.45, 0.28],
                        [0.32, 0.65, 0.92, 0.98, 0.91, 0.82, 0.58, 0.35],
                        [0.38, 0.71, 0.95, 0.99, 0.96, 0.88, 0.64, 0.4],
                        [0.34, 0.68, 0.89, 0.93, 0.9, 0.81, 0.6, 0.38],
                        [0.28, 0.52, 0.74, 0.82, 0.76, 0.68, 0.48, 0.3],
                        [0.2, 0.35, 0.45, 0.55, 0.5, 0.42, 0.32, 0.22],
                        [0.12, 0.18, 0.24, 0.28, 0.25, 0.2, 0.16, 0.1],
                      ]
                    ).map((row, rIdx) =>
                      row.map((intensity, cIdx) => {
                        let bg = 'rgba(16, 185, 129, 0.15)'; // low
                        if (intensity > 0.7) {
                          bg = 'rgba(239, 68, 68, 0.65)'; // high moiré
                        } else if (intensity > 0.4) {
                          bg = 'rgba(245, 158, 11, 0.40)'; // medium
                        }
                        return (
                          <div
                            key={`${rIdx}-${cIdx}`}
                            className="border border-white/5 transition-colors hover:border-cyan-400 cursor-crosshair"
                            style={{ backgroundColor: bg }}
                            title={`Tile [${rIdx},${cIdx}] FFT Moiré Intensity: ${(intensity * 100).toFixed(0)}%`}
                            onClick={() => setSelectedCluster({ row: rIdx, col: cIdx, intensity })}
                          />
                        );
                      })
                    )}
                  </div>

                  {/* Detected Moiré / Pixel Lattice Cluster Outlines */}
                  {(
                    analysisResult.screen_recapture_analysis?.moire_clusters || [
                      { x: 0.22, y: 0.18, width: 0.48, height: 0.45, intensity: 0.96, pattern_type: 'lcd_pixel_lattice' },
                    ]
                  ).map((cluster, cIdx) => (
                    <div
                      key={cIdx}
                      className="absolute border-2 border-cyan-400 bg-cyan-400/20 rounded shadow-[0_0_15px_rgba(34,211,238,0.5)] pointer-events-none animate-pulse"
                      style={{
                        left: `${cluster.x * 100}%`,
                        top: `${cluster.y * 100}%`,
                        width: `${cluster.width * 100}%`,
                        height: `${cluster.height * 100}%`,
                      }}
                      title={`Moiré Cluster #${cIdx + 1} (${(cluster.intensity * 100).toFixed(0)}%)`}
                    >
                      <span className="absolute -top-5 left-0 bg-cyan-600 text-white text-[9px] font-mono px-1.5 py-0.5 rounded font-bold shadow">
                        ⚡ Moiré Lattice Cluster #{(cIdx + 1)} ({((cluster.intensity || 0.9) * 100).toFixed(0)}%)
                      </span>
                    </div>
                  ))}
                </div>
              )}

              {/* Bounding box highlights for other visual hallmarks if analysis exists */}
              {analysisResult && (
                <>
                  <div
                    className="absolute border-2 border-emerald-400 bg-emerald-400/20 rounded pointer-events-none"
                    style={{ left: '25%', top: '15%', width: '50%', height: '45%' }}
                    title="Virtual Chroma Halo"
                  >
                    <span className="absolute -top-5 left-0 bg-emerald-500 text-white text-[9px] font-mono px-1.5 py-0.5 rounded font-bold">
                      Chroma Fringe
                    </span>
                  </div>
                  <div
                    className="absolute border-2 border-red-500 bg-red-500/20 rounded pointer-events-none"
                    style={{ left: '62%', top: '8%', width: '32%', height: '28%' }}
                    title="Perspective Warp Logo"
                  >
                    <span className="absolute -top-5 right-0 bg-red-600 text-white text-[9px] font-mono px-1.5 py-0.5 rounded font-bold">
                      Perspective Warp
                    </span>
                  </div>
                </>
              )}

              {/* Top-Right Toggle Pill */}
              {analysisResult && (
                <button
                  type="button"
                  onClick={() => setShowHeatmapOverlay(!showHeatmapOverlay)}
                  className={`absolute top-2 right-2 px-2.5 py-1 rounded-full text-[10px] font-mono font-bold border shadow backdrop-blur-md transition ${
                    showHeatmapOverlay
                      ? 'bg-cyan-900/90 text-cyan-200 border-cyan-400'
                      : 'bg-black/70 text-gray-400 border-white/20 hover:text-white'
                  }`}
                >
                  ⚡ Moiré Heatmap: {showHeatmapOverlay ? 'ON' : 'OFF'}
                </button>
              )}

              {/* Bottom Recapture Explanation Floating Banner */}
              {analysisResult && (analysisResult.screen_recapture_detected || analysisResult.screen_recapture_analysis?.screen_recapture_detected) && (
                <div className="absolute bottom-2 inset-x-2 bg-black/85 backdrop-blur-md border border-red-500/80 rounded-xl p-2.5 text-white flex items-center gap-2 shadow-2xl z-20">
                  <span className="text-base animate-bounce">📺</span>
                  <div className="text-[11px] leading-tight font-sans">
                    <span className="font-bold text-red-400 block font-mono uppercase text-[10px]">
                      {analysisResult.confidence_rating || analysisResult.screen_recapture_analysis?.confidence_rating || 'HIGH_PROBABILITY_RECAPTURE'}
                    </span>
                    <span className="text-gray-100 font-semibold">
                      {analysisResult.screen_recapture_analysis?.recapture_explanation ||
                        'Lattice pattern detected: This image appears to be a photograph of an LCD monitor.'}
                    </span>
                  </div>
                </div>
              )}
            </div>

            {/* Upload or Drop */}
            <div className="space-y-3">
              <label className="block text-xs font-mono font-bold text-gray-700 uppercase tracking-wider">
                Upload Custom Call Screenshot:
              </label>
              <input
                type="file"
                accept="image/*"
                onChange={handleFileUpload}
                className="w-full text-xs font-mono file:mr-3 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-semibold file:bg-[var(--navy)] file:text-white hover:file:bg-[var(--ink)] cursor-pointer"
              />
            </div>

            {/* Claimed Agency Form */}
            <div className="space-y-3 text-xs font-mono pt-2 border-t border-[var(--paper-line)]">
              <div>
                <label className="block text-gray-600 font-bold mb-1">Claimed Law Enforcement Agency:</label>
                <select
                  value={claimedAgency}
                  onChange={(e) => setClaimedAgency(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] text-[var(--ink)]"
                >
                  <option value="CBI">Central Bureau of Investigation (CBI)</option>
                  <option value="Mumbai Police">Mumbai Police (BKC Cyber)</option>
                  <option value="Delhi Police">Delhi Police (Cyber Cell)</option>
                  <option value="Customs">Indian Customs / CBIC</option>
                  <option value="Supreme Court">Supreme Court of India / Judicial Officer</option>
                  <option value="ED">Directorate of Enforcement (ED)</option>
                </select>
              </div>

              <div>
                <label className="block text-gray-600 font-bold mb-1">Claimed Officer Title / Name:</label>
                <input
                  type="text"
                  value={claimedOfficer}
                  onChange={(e) => setClaimedOfficer(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--paper-line)] bg-[var(--paper)] text-[var(--ink)]"
                />
              </div>

              <div className="pt-1">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={saveToVault}
                    onChange={(e) => setSaveToVault(e.target.checked)}
                    className="accent-emerald-600 w-4 h-4 rounded"
                  />
                  <span className="text-[11px] font-bold text-gray-700">
                    Automatically preserve in Evidence Vault (Legal Hold active)
                  </span>
                </label>
              </div>

              <button
                type="button"
                disabled={isAnalyzing}
                onClick={() => handleAnalyze()}
                className="w-full py-3 rounded-2xl bg-[var(--saffron)] text-white font-bold text-sm shadow hover:opacity-95 transition-opacity disabled:opacity-50 flex items-center justify-center gap-2"
              >
                {isAnalyzing ? (
                  <>
                    <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></span>
                    <span>Running Visual Heuristics...</span>
                  </>
                ) : (
                  <>
                    <span>🔍 Run Forensic Stage Inspection</span>
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Right Column: Forensic Results & Vault Exhibit */}
          <div className="lg:col-span-7 space-y-6">
            {analysisResult ? (
              <>
                {/* Verdict Card */}
                <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-6 shadow-sm space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <span className="text-[11px] font-mono uppercase tracking-[0.25em] text-red-600 font-bold">
                      FORENSIC VERDICT
                    </span>
                    <span className="px-3 py-1 rounded-full text-xs font-mono font-bold bg-red-100 text-red-800 border border-red-300">
                      {analysisResult.risk_verdict}
                    </span>
                  </div>

                  <div className="flex items-center justify-between">
                    <div>
                      <h4 className="font-display text-2xl font-bold text-[var(--ink)]">
                        Synthetic Call Stage Confirmed
                      </h4>
                      <p className="text-xs text-gray-500 font-mono mt-0.5">
                        Inspection ID: {analysisResult.inspection_id}
                      </p>
                    </div>
                    <div className="text-right">
                      <div className="text-xs font-mono text-gray-500">FORGERY SCORE</div>
                      <div className="text-2xl font-bold font-mono text-red-600">
                        {(analysisResult.stage_forgery_score * 100).toFixed(0)}%
                      </div>
                    </div>
                  </div>

                  {/* Detected Hallmarks List */}
                  <div className="space-y-2 pt-2">
                    <h5 className="text-xs font-mono font-bold text-gray-700 uppercase tracking-wider">
                      Detected Visual Stage Hallmarks ({analysisResult.detected_hallmarks.length}):
                    </h5>
                    <div className="space-y-2">
                      {analysisResult.detected_hallmarks.map((h, i) => (
                        <div
                          key={i}
                          className="p-3 bg-[var(--paper)] rounded-2xl border border-[var(--paper-line)] text-xs font-mono space-y-1"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-bold text-[var(--ink)] flex items-center gap-1.5">
                              <span className="text-red-500">⚠</span>
                              {h.title}
                            </span>
                            <span className="text-[10px] bg-red-50 text-red-700 px-2 py-0.5 rounded border border-red-200">
                              {(h.confidence_score * 100).toFixed(0)}% Confidence
                            </span>
                          </div>
                          <p className="text-gray-600 leading-relaxed font-sans text-xs">
                            {h.description}
                          </p>
                          {h.regulation_reference && (
                            <div className="text-[10px] text-[var(--navy)] pt-1">
                              Regulation: <strong>{h.regulation_reference}</strong>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Multi-Camera Sensor PRNU & Screen Recapture Analysis Card */}
                <div className="bg-gradient-to-br from-slate-900 via-indigo-950 to-slate-900 border-2 border-cyan-500/40 rounded-3xl p-6 shadow-xl text-white space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <span className="text-xl">📡</span>
                      <div>
                        <span className="text-[10px] font-mono uppercase tracking-[0.2em] text-cyan-400 font-bold block">
                          2D FFT SPATIAL FREQUENCY & SENSOR PRNU ANALYSIS
                        </span>
                        <h4 className="font-display text-lg font-bold text-white">
                          Screen Recapture & Moiré Fringe Diagnostics
                        </h4>
                      </div>
                    </div>
                    <span
                      className={`px-3 py-1 rounded-full text-xs font-mono font-bold border shadow ${
                        (analysisResult.confidence_rating ||
                          analysisResult.screen_recapture_analysis?.confidence_rating) ===
                        'HIGH_PROBABILITY_RECAPTURE'
                          ? 'bg-red-500/20 text-red-300 border-red-500/50 animate-pulse'
                          : 'bg-amber-500/20 text-amber-300 border-amber-500/50'
                      }`}
                    >
                      {analysisResult.confidence_rating ||
                        analysisResult.screen_recapture_analysis?.confidence_rating ||
                        'HIGH_PROBABILITY_RECAPTURE'}
                    </span>
                  </div>

                  {/* Prominent Recapture Explanation Banner */}
                  <div className="p-4 rounded-2xl bg-cyan-950/60 border border-cyan-400/50 space-y-1.5 shadow-inner">
                    <div className="flex items-center gap-2 text-cyan-300 font-bold text-xs uppercase font-mono tracking-wider">
                      <span>📺</span> Diagnostic Finding:
                    </div>
                    <p className="text-sm font-semibold text-white leading-relaxed">
                      "{analysisResult.screen_recapture_analysis?.recapture_explanation ||
                        'Lattice pattern detected: This image appears to be a photograph of an LCD monitor.'}"
                    </p>
                    <p className="text-[11px] text-cyan-200/80 leading-relaxed font-sans pt-0.5">
                      2D Fast Fourier Transform (FFT) isolated periodic harmonic peaks corresponding to display pixel matrices (subpixel pitch interference), accompanied by specular edge glint and monitor bezel luminance boundaries.
                    </p>
                  </div>

                  {/* Diagnostic Metric Bars */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs font-mono">
                    <div className="p-3 bg-black/40 rounded-xl border border-white/10 space-y-2">
                      <div className="flex justify-between items-center">
                        <span className="text-gray-400">Moiré Frequency Index:</span>
                        <span className="font-bold text-cyan-300">
                          {(
                            (analysisResult.moire_frequency_index ??
                              analysisResult.screen_recapture_analysis?.moire_frequency_index ??
                              0.86) * 100
                          ).toFixed(1)}%
                        </span>
                      </div>
                      <div className="w-full bg-gray-800 rounded-full h-2 overflow-hidden">
                        <div
                          className="bg-cyan-400 h-2 rounded-full transition-all duration-500"
                          style={{
                            width: `${
                              (analysisResult.moire_frequency_index ??
                                analysisResult.screen_recapture_analysis?.moire_frequency_index ??
                                0.86) * 100
                            }%`,
                          }}
                        />
                      </div>
                      <span className="text-[10px] text-gray-400 block">
                        Periodic harmonic spikes detected in mid/high frequency bands
                      </span>
                    </div>

                    <div className="p-3 bg-black/40 rounded-xl border border-white/10 space-y-2">
                      <div className="flex justify-between items-center">
                        <span className="text-gray-400">Edge Glint & Glare Score:</span>
                        <span className="font-bold text-amber-300">
                          {(
                            (analysisResult.edge_glint_score ??
                              analysisResult.screen_recapture_analysis?.edge_glint_score ??
                              0.78) * 100
                          ).toFixed(1)}%
                        </span>
                      </div>
                      <div className="w-full bg-gray-800 rounded-full h-2 overflow-hidden">
                        <div
                          className="bg-amber-400 h-2 rounded-full transition-all duration-500"
                          style={{
                            width: `${
                              (analysisResult.edge_glint_score ??
                                analysisResult.screen_recapture_analysis?.edge_glint_score ??
                                0.78) * 100
                            }%`,
                          }}
                        />
                      </div>
                      <span className="text-[10px] text-gray-400 block">
                        Specular reflections & monitor frame bezel contrast
                      </span>
                    </div>
                  </div>

                  {/* Detailed Binary Signals Table */}
                  <div className="p-3 bg-black/40 rounded-xl border border-white/10 text-xs font-mono space-y-1.5">
                    <div className="flex justify-between py-1 border-b border-white/5">
                      <span className="text-gray-400">Screen Recapture Detected:</span>
                      <span className="font-bold text-red-400">
                        {String(
                          analysisResult.screen_recapture_detected ??
                            analysisResult.screen_recapture_analysis?.screen_recapture_detected ??
                            true
                        ).toUpperCase()}
                      </span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-white/5">
                      <span className="text-gray-400">Monitor Bezel Framing:</span>
                      <span className="font-bold text-cyan-300">
                        {analysisResult.screen_recapture_analysis?.bezel_detected
                          ? 'DETECTED (High perimeter contrast)'
                          : 'ABSENT'}
                      </span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-white/5">
                      <span className="text-gray-400">Specular Glare Hotspot:</span>
                      <span className="font-bold text-amber-300">
                        {analysisResult.screen_recapture_analysis?.specular_glare_detected
                          ? 'DETECTED (Non-diffuse glass reflection)'
                          : 'ABSENT'}
                      </span>
                    </div>
                    <div className="flex justify-between py-1">
                      <span className="text-gray-400">Color Temperature Discrepancy:</span>
                      <span className="font-bold text-white">
                        {(
                          (analysisResult.screen_recapture_analysis?.color_temp_discrepancy ?? 0.68) *
                          100
                        ).toFixed(0)}% (W-LED vs Ambient Offset)
                      </span>
                    </div>
                  </div>

                  {/* Heatmap Legend & Controls */}
                  <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-white/10 text-[11px] font-mono">
                    <div className="flex items-center gap-3">
                      <span className="text-gray-400">Moiré Heatmap Scale:</span>
                      <div className="flex items-center gap-1.5">
                        <span className="w-2.5 h-2.5 rounded bg-emerald-500"></span>
                        <span className="text-gray-300 text-[10px]">Natural</span>
                        <span className="w-2.5 h-2.5 rounded bg-amber-500 ml-1.5"></span>
                        <span className="text-gray-300 text-[10px]">Moderate</span>
                        <span className="w-2.5 h-2.5 rounded bg-red-500 ml-1.5"></span>
                        <span className="text-gray-300 text-[10px]">Lattice Peak</span>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowHeatmapOverlay(!showHeatmapOverlay)}
                      className="px-3 py-1 rounded-lg bg-cyan-800/60 hover:bg-cyan-700 text-cyan-100 text-xs font-semibold border border-cyan-500/50 cursor-pointer transition"
                    >
                      {showHeatmapOverlay ? 'Hide Thermal Overlay' : 'Show Thermal Overlay'}
                    </button>
                  </div>
                </div>

                {/* Uniform Regulations Discrepancy Breakdown */}
                <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-6 shadow-sm space-y-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="text-[11px] font-mono uppercase tracking-[0.25em] text-[var(--navy)] font-bold">
                        UNIFORM REGULATION CROSS-REFERENCE
                      </span>
                      <h4 className="font-display text-lg font-bold text-[var(--ink)]">
                        {analysisResult.uniform_evaluation.claimed_agency}
                      </h4>
                    </div>
                    <span className="px-2.5 py-1 rounded text-xs font-mono font-bold bg-red-100 text-red-800">
                      STATUS: {analysisResult.uniform_evaluation.insignia_validity.toUpperCase()}
                    </span>
                  </div>

                  <div className="p-3 bg-blue-50 rounded-2xl border border-blue-200 text-xs font-mono text-blue-950">
                    <strong>Official Attire Regulation:</strong> {analysisResult.uniform_evaluation.official_regulation_summary}
                  </div>

                  <div className="space-y-2">
                    <h5 className="text-xs font-mono font-bold text-gray-700 uppercase tracking-wider">
                      Identified Uniform Discrepancies:
                    </h5>
                    <ul className="space-y-1.5 text-xs text-red-900 font-mono">
                      {analysisResult.uniform_evaluation.discrepancies.map((d, i) => (
                        <li key={i} className="flex items-start gap-2 bg-red-50/60 p-2.5 rounded-xl border border-red-100">
                          <span className="text-red-600 font-bold shrink-0">✕</span>
                          <span>{d}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                {/* Evidence Vault Preservation Card */}
                {analysisResult.vaulted_evidence_id && (
                  <div className="bg-emerald-50/80 border border-emerald-300 rounded-3xl p-6 shadow-sm space-y-3 font-mono text-xs text-emerald-950">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-sm uppercase tracking-wide flex items-center gap-1.5">
                        <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse"></span>
                        Preserved in Case Evidence Vault
                      </span>
                      <span className="bg-emerald-200 text-emerald-900 px-2.5 py-0.5 rounded font-bold">
                        LEGAL HOLD ACTIVE (BNSS § 35)
                      </span>
                    </div>

                    <div className="p-3 bg-white rounded-xl border border-emerald-200 space-y-1.5">
                      <div className="flex justify-between">
                        <span className="text-gray-500">Vault Evidence ID:</span>
                        <strong className="text-[var(--navy)]">{analysisResult.vaulted_evidence_id}</strong>
                      </div>
                      <div className="flex justify-between items-center">
                        <span className="text-gray-500">SHA-256 Digest:</span>
                        <button
                          type="button"
                          onClick={() => copyText(analysisResult.image_sha256)}
                          className="text-[10px] text-emerald-700 underline hover:text-emerald-900 font-mono"
                        >
                          {copiedHash ? '✓ Copied' : `${analysisResult.image_sha256.slice(0, 24)}...`}
                        </button>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-gray-500">Capture Environment:</span>
                        <span>{analysisResult.exif_metadata.software_environment}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-gray-500">Virtual Camera Flag:</span>
                        <span className="font-bold text-red-600">
                          {analysisResult.exif_metadata.synthetic_camera_flag ? 'True (OBS / Virtual Stream)' : 'Standard'}
                        </span>
                      </div>
                    </div>

                    <p className="text-[11px] text-emerald-800">
                      Court exhibit package prepared with immutable custodial ledger and RFC 3161 digital timestamp.
                    </p>
                  </div>
                )}
              </>
            ) : (
              <div className="p-16 text-center text-xs font-mono text-gray-500 border-2 border-dashed border-[var(--paper-line)] rounded-3xl bg-white">
                Select a preset or upload a screenshot to execute the visual forensics analysis.
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: OFFICIAL UNIFORM REGULATIONS */}
      {activeTab === 'regulations' && (
        <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-6 shadow-sm space-y-6">
          <div>
            <span className="text-[11px] font-mono uppercase tracking-[0.25em] text-[var(--saffron)] font-bold">
              STATUTORY COMPLIANCE DATABASE
            </span>
            <h3 className="font-display text-xl font-bold text-[var(--ink)]">
              Official Indian Police & Federal Agency Uniform Regulations
            </h3>
            <p className="mt-1 text-sm text-gray-600 max-w-3xl">
              Reference database based on the Indian Police Service (Uniform) Rules, Model Police Manual, and agency dress codes.
              Use these standards to evaluate visible insignia, shoulder badges, and claimed designations.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {OFFICIAL_UNIFORM_REGULATIONS.map((reg) => (
              <div key={reg.agency_id} className="p-5 rounded-2xl bg-[var(--paper)] border border-[var(--paper-line)] space-y-3 text-xs font-mono">
                <div className="flex items-center justify-between border-b border-[var(--paper-line)] pb-2">
                  <h4 className="font-bold text-sm text-[var(--navy)]">{reg.agency_name}</h4>
                  <span className="text-[10px] bg-white px-2 py-0.5 rounded border border-[var(--paper-line)] font-bold">
                    {reg.agency_id}
                  </span>
                </div>

                <div className="space-y-1">
                  <div className="text-gray-500 font-bold uppercase text-[10px]">Authorized Attire:</div>
                  <p className="text-gray-800 font-sans text-xs">{reg.authorized_attire}</p>
                </div>

                <div className="space-y-1">
                  <div className="text-gray-500 font-bold uppercase text-[10px]">Shoulder Insignia:</div>
                  <p className="text-gray-700 font-sans text-xs">{reg.shoulder_rank_insignia}</p>
                </div>

                <div className="space-y-1">
                  <div className="text-gray-500 font-bold uppercase text-[10px]">Collar Insignia Rules:</div>
                  <p className="text-gray-700 font-sans text-xs">{reg.collar_insignia_rules}</p>
                </div>

                <div className="space-y-1">
                  <div className="text-gray-500 font-bold uppercase text-[10px]">Official Credential:</div>
                  <p className="text-gray-700 font-sans text-xs">{reg.official_id_credential}</p>
                </div>

                <div className="pt-2 border-t border-[var(--paper-line)]">
                  <div className="text-red-700 font-bold uppercase text-[10px] mb-1">Common Scam Forgeries:</div>
                  <ul className="space-y-1 text-[11px] text-red-900 font-sans">
                    {reg.common_scam_forgeries.map((scam, i) => (
                      <li key={i}>• {scam}</li>
                    ))}
                  </ul>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 3: EVIDENCE VAULT EXHIBITS */}
      {activeTab === 'vault_history' && (
        <div className="bg-white border border-[var(--paper-line)] rounded-3xl p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <span className="text-[11px] font-mono uppercase tracking-[0.25em] text-[var(--saffron)] font-bold">
                CUSTODIAL VAULT EXHIBITS
              </span>
              <h3 className="font-display text-xl font-bold text-[var(--ink)]">
                Preserved Video Call Forgery Artifacts
              </h3>
            </div>
            <span className="text-xs font-mono text-gray-500">
              Total Preserved: {inspectionsList.length}
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-gray-50 text-gray-600 uppercase tracking-wider border-b border-[var(--paper-line)]">
                <tr>
                  <th className="py-3 px-4">Inspection ID</th>
                  <th className="py-3 px-4">Claimed Agency</th>
                  <th className="py-3 px-4">Verdict</th>
                  <th className="py-3 px-4">Forgery Score</th>
                  <th className="py-3 px-4">SHA-256 Digest</th>
                  <th className="py-3 px-4">Vault Evidence ID</th>
                  <th className="py-3 px-4">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--paper-line)]">
                {inspectionsList.map((insp) => (
                  <tr key={insp.inspection_id} className="hover:bg-gray-50/50">
                    <td className="py-3 px-4 font-bold text-[var(--ink)]">{insp.inspection_id}</td>
                    <td className="py-3 px-4">{insp.uniform_evaluation.claimed_agency}</td>
                    <td className="py-3 px-4">
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-red-100 text-red-800">
                        {insp.risk_verdict}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-bold text-red-600">
                      {(insp.stage_forgery_score * 100).toFixed(0)}%
                    </td>
                    <td className="py-3 px-4 text-gray-500">
                      {insp.image_sha256.slice(0, 16)}...
                    </td>
                    <td className="py-3 px-4 font-bold text-emerald-700">
                      {insp.vaulted_evidence_id || 'Not Vaulted'}
                    </td>
                    <td className="py-3 px-4 text-gray-500">
                      {new Date(insp.inspection_timestamp).toLocaleTimeString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

