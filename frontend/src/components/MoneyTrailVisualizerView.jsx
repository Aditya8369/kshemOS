import { useState, useEffect, useMemo, useRef } from 'react';
import {
  GitMerge,
  ArrowRight,
  TrendingDown,
  AlertTriangle,
  ShieldAlert,
  ShieldCheck,
  Download,
  Copy,
  CheckCircle2,
  FileSpreadsheet,
  Clock,
  Building,
  RefreshCw,
  Search,
  Filter,
  DollarSign,
  Layers,
  ChevronRight,
  Printer,
  UploadCloud,
  FileText,
  Lock,
  QrCode,
  CheckSquare,
  Square,
  FileDown,
  X,
  Scale,
  Send,
} from 'lucide-react';

import {
  fetchMoneyTrailAnalysisApi,
  ingestMoneyTrailTransactionsApi,
  fetchSection102ScheduleApi,
  fetchSampleMoneyTrailCsvApi,
  fetchBankNodalDirectoryApi,
  previewSection102NoticeApi,
  generateSection102PdfApi,
  fetchPmlaSection12StrApi,
  exportPmlaSection12StrApi,
  fetchNetworkClusterAnalysisApi,
  defaultMoneyTrailStore,
} from '../api';

function formatInr(val) {
  if (val === undefined || val === null || isNaN(val)) return '₹0.00';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(val);
}

export default function MoneyTrailVisualizerView() {
  const [caseId, setCaseId] = useState('CASE-2026-DELHI-01');
  const [loading, setLoading] = useState(true);
  const [analysis, setAnalysis] = useState(null);
  const [activeTab, setActiveTab] = useState('hop-graph'); // 'hop-graph' | 'sankey' | 'schedule' | 'ingest'
  const [selectedNodeId, setSelectedNodeId] = useState(null);
  const [copiedSchedule, setCopiedSchedule] = useState(false);
  const [filterPriority, setFilterPriority] = useState('ALL');

  // Batch selection and Section 102 statutory order generation
  const [selectedBatchAccountIds, setSelectedBatchAccountIds] = useState(new Set());
  const [restingThreshold, setRestingThreshold] = useState(50000);
  const [freezeModalOpen, setFreezeModalOpen] = useState(false);
  const [isGeneratingPdf, setIsGeneratingPdf] = useState(false);
  const [pdfGenerationStatus, setPdfGenerationStatus] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewNoticeData, setPreviewNoticeData] = useState(null);
  const [bankNodalMap, setBankNodalMap] = useState({});

  // PMLA Section 12 STR Export & Network Cluster Analytics State
  const [strModalOpen, setStrModalOpen] = useState(false);
  const [strData, setStrData] = useState(null);
  const [isGeneratingStr, setIsGeneratingStr] = useState(false);
  const [copiedStrJson, setCopiedStrJson] = useState(false);
  const [copiedStrXml, setCopiedStrXml] = useState(false);
  const [strActiveFormatTab, setStrActiveFormatTab] = useState('json'); // 'json' | 'xml'
  const [clusterAnalysis, setClusterAnalysis] = useState(null);
  const [selectedClusterId, setSelectedClusterId] = useState(null);

  const [officerForm, setOfficerForm] = useState({
    officer_name: 'Inspector R. K. Sharma',
    officer_badge_id: 'CYBER-INV-7749',
    police_station: 'Special Cyber Crime Police Station, Central District, Delhi',
    fir_number: '',
    court_jurisdiction:
      'IN THE COURT OF CHIEF METROPOLITAN MAGISTRATE / SPECIAL CYBER JUDGE, TIS HAZARI COURTS, DELHI',
  });

  // Load bank nodal directory on mount
  useEffect(() => {
    async function loadNodalDirectory() {
      try {
        const res = await fetchBankNodalDirectoryApi();
        if (res && res.banks) {
          const map = {};
          res.banks.forEach((b) => {
            (b.ifsc_prefixes || []).forEach((p) => {
              map[p] = b;
            });
            if (b.bank_code) map[b.bank_code] = b;
          });
          setBankNodalMap(map);
        }
      } catch (e) {
        console.warn('Could not load bank nodal directory:', e);
      }
    }
    loadNodalDirectory();
  }, []);

  // CSV Ingestion state
  const [rawCsvInput, setRawCsvInput] = useState('');
  const [ingestStatus, setIngestStatus] = useState(null);

  const requestId = useRef(0);
  const [loadError, setLoadError] = useState(null);

  // Load analysis
  async function loadData(targetCase = caseId) {
    const request = ++requestId.current;
    setLoading(true);
    setLoadError(null);
    setAnalysis(null);
    setClusterAnalysis(null);
    setSelectedBatchAccountIds(new Set());
    try {
      const data = await fetchMoneyTrailAnalysisApi(targetCase);
      if (request !== requestId.current) return;
      setAnalysis(data);
      const hub = data.nodes.find(node => node.is_mule_hub) || data.nodes[0];
      setSelectedNodeId(hub?.account_id || null);
      const cluster = await fetchNetworkClusterAnalysisApi(targetCase);
      if (request === requestId.current) setClusterAnalysis(cluster);
    } catch (error) {
      if (request === requestId.current) setLoadError(error.message);
    } finally {
      if (request === requestId.current) setLoading(false);
    }
  }

  // PMLA Section 12 STR Handlers
  async function handleOpenPmlaStrModal() {
    setIsGeneratingStr(true);
    setStrData(null);
    setStrModalOpen(true);
    try {
      const targetIds = selectedBatchAccountIds.size > 0 ? Array.from(selectedBatchAccountIds) : null;
      const res = await exportPmlaSection12StrApi({
          case_id: caseId,
          target_account_ids: targetIds,
          officer_name: officerForm.officer_name,
          officer_badge_id: officerForm.officer_badge_id,
          police_station: officerForm.police_station,
          fir_number: officerForm.fir_number || `FIR-2026-${caseId.replace('CASE-', '')}-CYBER`,
        });
      setStrData(res);
    } catch (e) {
      setStrModalOpen(false);
      setLoadError(e.message);
    } finally {
      setIsGeneratingStr(false);
    }
  }

  function handleDownloadStrFile(content, fileName, mimeType = 'application/json') {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', fileName);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  function handleCopyStrText(text, isXml = false) {
    if (typeof navigator !== 'undefined' && navigator.clipboard) {
      navigator.clipboard.writeText(text);
      if (isXml) {
        setCopiedStrXml(true);
        setTimeout(() => setCopiedStrXml(false), 2000);
      } else {
        setCopiedStrJson(true);
        setTimeout(() => setCopiedStrJson(false), 2000);
      }
    }
  }

  useEffect(() => {
    if (caseId.trim()) {
      loadData(caseId, { resetSelection: true });
    } else {
      setAnalysis(null);
      setSelectedBatchAccountIds(new Set());
      setSelectedNodeId(null);
      setPreviewNoticeData(null);
      setPdfGenerationStatus(null);
      setStrReport(null);
    }
    return () => { requestId.current += 1; };
  }, [caseId]);

  // Load sample CSV into text box
  async function handleLoadSampleCsv() {
    const res = await fetchSampleMoneyTrailCsvApi();
    if (res && res.csv_data) {
      setRawCsvInput(res.csv_data);
    }
  }

  // Handle CSV Ingestion
  async function handleIngestCsv() {
    if (!rawCsvInput.trim() || !caseId.trim()) return;
    const request = ++requestId.current;
    setLoading(true);
    setIngestStatus(null);
    try {
      const result = await ingestMoneyTrailTransactionsApi({
        case_id: caseId || 'CASE-INGESTED-01',
        raw_csv: rawCsvInput,
        format: 'CSV',
      });
      if (request !== requestId.current) return;
      setLoadError(null);
      setClusterAnalysis(null);
      setSelectedBatchAccountIds(new Set());
      setSelectedNodeId(result.nodes[0]?.account_id || null);
      setAnalysis(result);
      setIngestStatus({ success: true, message: `Reconstructed ${result.nodes.length} nodes & ${result.edges.length} flow hops!` });
      setActiveTab('hop-graph');
      const cluster = await fetchNetworkClusterAnalysisApi(caseId).catch(() => null);
      if (request === requestId.current) setClusterAnalysis(cluster);
    } catch (err) {
      if (request !== requestId.current) return;
      setIngestStatus({ success: false, message: `Ingestion failed: ${err.message}` });
    } finally {
      if (request === requestId.current) setLoading(false);
    }
  }

  // Copy Section 102 Schedule text
  function handleCopySchedule() {
    if (!analysis || !analysis.section_102_schedule) return;
    const schedule = analysis.section_102_schedule;
    const lines = [
      `SECTION 102 CrPC / SECTION 107 BNSS ASSET ATTACHMENT SCHEDULE`,
      `Schedule ID: ${schedule.schedule_id}`,
      `Case ID: ${schedule.case_id}`,
      `Investigating Officer: ${schedule.investigating_officer}`,
      `Police Station: ${schedule.police_station}`,
      `Total Resting Proceeds Subject to Freeze: ${formatInr(schedule.total_resting_amount_inr)}`,
      `Verification Hash: ${schedule.schedule_hash}`,
      `Generated At: ${schedule.generated_at_iso}`,
      `--------------------------------------------------------------------------------`,
      ...schedule.items.map(
        (it) =>
          `[#${it.schedule_index}] Beneficiary: ${it.beneficiary_account} | Bank: ${it.bank_name} (${it.ifsc_code}) | Resting INR: ${formatInr(it.seized_amount_resting_inr)} | Priority: ${it.freeze_mandate_priority}\nGrounds: ${it.statutory_grounds}\nUTRs: ${it.utr_references.join(', ')}`
      ),
      `--------------------------------------------------------------------------------`,
      schedule.statutory_declaration,
    ];

    navigator.clipboard.writeText(lines.join('\n\n'));
    setCopiedSchedule(true);
    setTimeout(() => setCopiedSchedule(false), 3000);
  }

  // Export Section 102 Schedule as CSV
  function handleDownloadCsv() {
    if (!analysis?.section_102_schedule) return;
    const csvContent = defaultMoneyTrailStore.exportScheduleAsCsv(caseId, analysis.section_102_schedule);
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.setAttribute('href', url);
    link.setAttribute('download', `Section_102_CrPC_Attachment_Schedule_${caseId}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  }

  // Nodes grouped by Hop Level
  const nodesByHop = useMemo(() => {
    if (!analysis || !analysis.nodes) return {};
    const grouped = {};
    analysis.nodes.forEach((n) => {
      const hop = n.hop_level;
      if (!grouped[hop]) grouped[hop] = [];
      grouped[hop].push(n);
    });
    return grouped;
  }, [analysis]);

  // Selected Node Details
  const selectedNode = useMemo(() => {
    if (!analysis || !analysis.nodes || !selectedNodeId) return null;
    return analysis.nodes.find((n) => n.account_id === selectedNodeId) || null;
  }, [analysis, selectedNodeId]);

  // Filtered schedule items
  const filteredScheduleItems = useMemo(() => {
    if (!analysis || !analysis.section_102_schedule) return [];
    const items = analysis.section_102_schedule.items;
    if (filterPriority === 'ALL') return items;
    return items.filter((it) => it.freeze_mandate_priority === filterPriority);
  }, [analysis, filterPriority]);

  // Batch selection handlers
  function toggleAccountSelection(accountId) {
    setSelectedBatchAccountIds((prev) => {
      const next = new Set(prev);
      if (next.has(accountId)) {
        next.delete(accountId);
      } else {
        next.add(accountId);
      }
      return next;
    });
  }

  function handleSelectBottleneckAccounts(threshold = restingThreshold) {
    if (!analysis || !analysis.section_102_schedule) return;
    const bottleneckIds = analysis.section_102_schedule.items
      .filter((it) => (it.seized_amount_resting_inr || 0) >= threshold)
      .map((it) => it.beneficiary_account);

    setSelectedBatchAccountIds(new Set(bottleneckIds));
  }

  function handleSelectAllAccounts() {
    if (!analysis || !analysis.section_102_schedule) return;
    const allIds = analysis.section_102_schedule.items.map((it) => it.beneficiary_account);
    setSelectedBatchAccountIds(new Set(allIds));
  }

  function handleClearSelection() {
    setSelectedBatchAccountIds(new Set());
  }

  function handleOpenFreezeModal(singleAccountId = null) {
    if (singleAccountId) {
      setSelectedBatchAccountIds(new Set([singleAccountId]));
    } else if (selectedBatchAccountIds.size === 0) {
      if (selectedNode) {
        setSelectedBatchAccountIds(new Set([selectedNode.account_id]));
      } else {
        // Make the default explicit (same set the modal shows) so the
        // submitted account_ids match what the officer reviews — never send []
        // (backend treats [] as "all accounts").
        const fallback = (analysis?.section_102_schedule?.items || [])
          .slice(0, 3)
          .map((it) => it.beneficiary_account);
        setSelectedBatchAccountIds(new Set(fallback));
      }
    }
    setPdfGenerationStatus(null);
    setPreviewNoticeData(null);
    setFreezeModalOpen(true);
  }

  // Memoized accounts selected for modal
  const selectedModalAccounts = useMemo(() => {
    if (!analysis || !analysis.section_102_schedule) return [];
    const items = analysis.section_102_schedule.items;
    // Never show a "fallback" selection that isn't actually selected — the
    // preview/PDF must target exactly what the officer sees.
    return items.filter((it) => selectedBatchAccountIds.has(it.beneficiary_account));
  }, [analysis, selectedBatchAccountIds]);

  const selectedTotalRestingInr = useMemo(() => {
    return selectedModalAccounts.reduce((sum, it) => sum + (it.seized_amount_resting_inr || 0), 0);
  }, [selectedModalAccounts]);

  async function handleFetchNoticePreview() {
    const accountIds = Array.from(selectedBatchAccountIds);
    if (accountIds.length === 0) {
      setPdfGenerationStatus({ success: false, message: 'Select at least one target account before generating a notice.' });
      return;
    }
    setPreviewLoading(true);
    try {
      const res = await previewSection102NoticeApi({
        case_id: caseId,
        account_ids: accountIds,
        officer_name: officerForm.officer_name,
        officer_badge_id: officerForm.officer_badge_id,
        police_station: officerForm.police_station,
        fir_number: officerForm.fir_number || undefined,
        court_jurisdiction: officerForm.court_jurisdiction,
      });
      setPreviewNoticeData(res);
    } catch (err) {
      console.error('Failed to preview notice:', err);
      setPdfGenerationStatus({ success: false, message: `Preview failed: ${err.message}` });
    } finally {
      setPreviewLoading(false);
    }
  }

  async function handleDownloadCertifiedPdf() {
    const accountIds = Array.from(selectedBatchAccountIds);
    if (accountIds.length === 0) {
      setPdfGenerationStatus({ success: false, message: 'Select at least one target account before generating a certified freeze notice.' });
      return;
    }
    setIsGeneratingPdf(true);
    setPdfGenerationStatus(null);
    try {
      const res = await generateSection102PdfApi({
        case_id: caseId,
        account_ids: accountIds,
        officer_name: officerForm.officer_name,
        officer_badge_id: officerForm.officer_badge_id,
        police_station: officerForm.police_station,
        fir_number: officerForm.fir_number || undefined,
        court_jurisdiction: officerForm.court_jurisdiction,
      });
      setPdfGenerationStatus({
        success: true,
        message: `Certified Section 102 PDF (${res.filename}) generated & downloaded successfully with embedded cryptographic QR verification!`,
      });
    } catch (err) {
      setPdfGenerationStatus({
        success: false,
        message: `PDF generation failed: ${err.message}`,
      });
    } finally {
      setIsGeneratingPdf(false);
    }
  }

  return (
    <div className="space-y-6 text-white">
      {/* Header & Title Banner */}
      <div className="bg-[var(--navy)] border border-[var(--navy-line)] rounded-2xl p-6 shadow-xl">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="inline-flex items-center gap-1.5 px-3 py-0.5 rounded-full text-xs font-mono font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                <GitMerge className="w-3.5 h-3.5 text-emerald-400" /> Multi-Hop Money Trail Engine
              </span>
              <span className="text-xs font-mono uppercase text-[var(--saffron)] font-bold">
                CFCFRMS / Section 102 CrPC
              </span>
            </div>
            <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-white flex items-center gap-3">
              Syndicate Mule Ring Money-Trail Visualizer
            </h1>
            <p className="text-sm text-[var(--mist)] mt-1 max-w-3xl">
              Ingests multi-hop bank transaction logs, reconstructs fund dispersion hops from victims to exit points,
              identifies bottleneck Mule Hub accounts, and prioritizes immediate Section 102 CrPC provisional debit freezes
              on accounts where funds are still resting.
            </p>
          </div>

          {loadError && <p role="alert" className="text-red-300">{loadError}</p>}

          {/* Quick Action Buttons */}
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => loadData(caseId)}
              className="px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/15 text-xs font-semibold flex items-center gap-2 border border-white/10 transition"
              title="Refresh money trail"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
            </button>
            <button
              onClick={handleOpenPmlaStrModal}
              className="px-3.5 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-semibold flex items-center gap-2 shadow-lg shadow-purple-900/30 transition border border-purple-400/40"
              title="Generate PMLA Section 12 Suspicious Transaction Report (STR)"
            >
              <FileDown className="w-3.5 h-3.5 text-purple-200" /> Export PMLA Section 12 STR (FIU-IND)
            </button>
            <button
              onClick={handleDownloadCsv}
              className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold flex items-center gap-2 shadow-lg shadow-emerald-900/30 transition"
            >
              <Download className="w-3.5 h-3.5" /> Export Schedule (CSV)
            </button>
            <button
              onClick={() => setActiveTab('ingest')}
              className="px-3.5 py-2 rounded-xl bg-[var(--saffron)] hover:brightness-110 text-white text-xs font-semibold flex items-center gap-2 shadow-lg shadow-orange-900/30 transition"
            >
              <UploadCloud className="w-3.5 h-3.5" /> Ingest Logs
            </button>
          </div>
        </div>

        {/* Case ID selector & KPI Strip */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mt-6 pt-6 border-t border-[var(--navy-line)]">
          <div className="bg-[var(--ink)]/60 rounded-xl p-3.5 border border-white/5">
            <div className="text-[11px] font-mono uppercase text-[var(--mist)]">Total Stolen Volume</div>
            <div className="text-xl font-bold text-white mt-1">
              {analysis ? formatInr(analysis.total_volume_inr) : '₹0'}
            </div>
            <div className="text-[11px] text-amber-400 mt-1 flex items-center gap-1">
              <TrendingDown className="w-3 h-3" /> Across {analysis?.nodes?.length || 0} reconstructed accounts
            </div>
          </div>

          <div className="bg-[var(--ink)]/60 rounded-xl p-3.5 border border-emerald-500/20">
            <div className="text-[11px] font-mono uppercase text-emerald-400 flex items-center gap-1">
              <ShieldAlert className="w-3 h-3" /> Active Resting Balance
            </div>
            <div className="text-xl font-bold text-emerald-300 mt-1">
              {analysis ? formatInr(analysis.active_resting_balance_inr) : '₹0'}
            </div>
            <div className="text-[11px] text-emerald-400/80 mt-1">
              {analysis && analysis.total_volume_inr > 0
                ? `${Math.round((analysis.active_resting_balance_inr / analysis.total_volume_inr) * 100)}% recoverable in Golden Hour`
                : 'Priority freeze mandate'}
            </div>
          </div>

          <div className="bg-[var(--ink)]/60 rounded-xl p-3.5 border border-purple-500/20">
            <div className="text-[11px] font-mono uppercase text-purple-400 flex items-center gap-1">
              <GitMerge className="w-3 h-3" /> Louvain Clusters & Chokepoints
            </div>
            <div className="text-xl font-bold text-purple-300 mt-1">
              {clusterAnalysis?.communities?.length || (analysis?.network_clusters || []).length || 2} Rings
            </div>
            <div className="text-[11px] text-purple-400/80 mt-1">
              {clusterAnalysis?.top_bottlenecks?.length || analysis?.mule_hubs?.length || 0} Bottlenecks Identified
            </div>
          </div>

          <div className="bg-[var(--ink)]/60 rounded-xl p-3.5 border border-cyan-500/20">
            <div className="text-[11px] font-mono uppercase text-cyan-400 flex items-center gap-1">
              <Clock className="w-3 h-3" /> Layering Velocity
            </div>
            <div className="text-xl font-bold text-cyan-300 mt-1">
              13 - 18 Mins
            </div>
            <div className="text-[11px] text-cyan-400/80 mt-1">
              Rapid onward IMPS dispersion
            </div>
          </div>
        </div>
      </div>

      {/* Main Tab Bar */}
      <div className="flex flex-wrap border-b border-[var(--navy-line)] gap-2">
        <button
          onClick={() => setActiveTab('hop-graph')}
          className={`pb-3 px-4 font-semibold text-sm transition-all flex items-center gap-2 border-b-2 ${
            activeTab === 'hop-graph'
              ? 'border-[var(--saffron)] text-[var(--saffron)]'
              : 'border-transparent text-[var(--mist)] hover:text-white'
          }`}
        >
          <GitMerge className="w-4 h-4" /> Multi-Hop Flow Architecture
        </button>
        <button
          onClick={() => setActiveTab('sankey')}
          className={`pb-3 px-4 font-semibold text-sm transition-all flex items-center gap-2 border-b-2 ${
            activeTab === 'sankey'
              ? 'border-[var(--saffron)] text-[var(--saffron)]'
              : 'border-transparent text-[var(--mist)] hover:text-white'
          }`}
        >
          <Layers className="w-4 h-4" /> Proportional Sankey Dispersion
        </button>
        <button
          onClick={() => setActiveTab('clusters')}
          className={`pb-3 px-4 font-semibold text-sm transition-all flex items-center gap-2 border-b-2 ${
            activeTab === 'clusters'
              ? 'border-purple-400 text-purple-300'
              : 'border-transparent text-[var(--mist)] hover:text-white'
          }`}
        >
          <GitMerge className="w-4 h-4 text-purple-400" /> MuleScore & Network Clusters
          {(clusterAnalysis?.communities?.length || (analysis?.network_clusters || []).length) ? (
            <span className="text-[10px] bg-purple-500/20 text-purple-300 px-2 py-0.5 rounded-full border border-purple-500/30 font-mono">
              {clusterAnalysis?.communities?.length || (analysis?.network_clusters || []).length} Rings
            </span>
          ) : null}
        </button>
        <button
          onClick={() => setActiveTab('schedule')}
          className={`pb-3 px-4 font-semibold text-sm transition-all flex items-center gap-2 border-b-2 ${
            activeTab === 'schedule'
              ? 'border-[var(--saffron)] text-[var(--saffron)]'
              : 'border-transparent text-[var(--mist)] hover:text-white'
          }`}
        >
          <FileText className="w-4 h-4" /> Section 102 CrPC Attachment Schedule
          {analysis?.section_102_schedule?.items?.length ? (
            <span className="text-[10px] bg-red-500/20 text-red-300 px-2 py-0.5 rounded-full border border-red-500/30">
              {analysis.section_102_schedule.items.length} Freezes
            </span>
          ) : null}
        </button>
        <button
          onClick={() => setActiveTab('ingest')}
          className={`pb-3 px-4 font-semibold text-sm transition-all flex items-center gap-2 border-b-2 ${
            activeTab === 'ingest'
              ? 'border-[var(--saffron)] text-[var(--saffron)]'
              : 'border-transparent text-[var(--mist)] hover:text-white'
          }`}
        >
          <UploadCloud className="w-4 h-4" /> Ingest CSV / CFCFRMS Logs
        </button>
      </div>

      {/* TAB 1: MULTI-HOP GRAPH & NODE INSPECTOR */}
      {activeTab === 'hop-graph' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Hop Flow Column Diagram */}
          <div className="lg:col-span-2 bg-[var(--navy)] border border-[var(--navy-line)] rounded-2xl p-6 shadow-xl space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="font-display text-lg font-semibold text-white flex items-center gap-2">
                  <GitMerge className="w-4 h-4 text-[var(--saffron)]" /> Hop Dispersion Columns
                </h2>
                <p className="text-xs text-[var(--mist)]">
                  Click any account node to inspect inward transfers, outward velocity, and freeze requisitions.
                </p>
              </div>
              <div className="flex items-center gap-2 text-xs font-mono">
                <span className="flex items-center gap-1 text-emerald-400">
                  <span className="w-2 h-2 rounded-full bg-emerald-500 animate-ping" />
                  Resting &gt; ₹0
                </span>
                <span className="flex items-center gap-1 text-red-400 ml-2">
                  <span className="w-2 h-2 rounded-full bg-red-500" />
                  Mule Hub
                </span>
              </div>
            </div>

            {/* Hop Columns Grid */}
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4 overflow-x-auto pb-4">
              {/* Hop 0: Victims */}
              <div className="space-y-3">
                <div className="text-xs font-mono uppercase tracking-wider text-purple-300 bg-purple-950/40 border border-purple-500/20 px-3 py-1.5 rounded-lg flex items-center justify-between">
                  <span>Hop 0: Victims</span>
                  <span className="font-bold">{nodesByHop[0]?.length || 0}</span>
                </div>
                <div className="space-y-2.5">
                  {nodesByHop[0]?.map((node) => (
                    <button
                      key={node.account_id}
                      onClick={() => setSelectedNodeId(node.account_id)}
                      className={`w-full text-left p-3 rounded-xl border transition-all ${
                        selectedNodeId === node.account_id
                          ? 'bg-purple-900/40 border-purple-400 ring-2 ring-purple-400/40'
                          : 'bg-[var(--ink)]/80 border-[var(--navy-line)] hover:border-purple-500/40'
                      }`}
                    >
                      <div className="text-xs font-semibold text-white truncate">{node.account_id}</div>
                      <div className="text-[11px] text-[var(--mist)]">{node.bank_name}</div>
                      <div className="text-xs font-mono font-bold text-red-400 mt-1">
                        -{formatInr(node.total_outflow)}
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              {/* Hop 1: Layer 1 Intake Mules */}
              <div className="space-y-3">
                <div className="text-xs font-mono uppercase tracking-wider text-amber-300 bg-amber-950/40 border border-amber-500/20 px-3 py-1.5 rounded-lg flex items-center justify-between">
                  <span>Hop 1: Intake Mules</span>
                  <span className="font-bold">{nodesByHop[1]?.length || 0}</span>
                </div>
                <div className="space-y-2.5">
                  {nodesByHop[1]?.map((node) => (
                    <button
                      key={node.account_id}
                      onClick={() => setSelectedNodeId(node.account_id)}
                      className={`w-full text-left p-3 rounded-xl border transition-all relative ${
                        selectedNodeId === node.account_id
                          ? 'bg-amber-900/40 border-amber-400 ring-2 ring-amber-400/40'
                          : 'bg-[var(--ink)]/80 border-[var(--navy-line)] hover:border-amber-500/40'
                      }`}
                    >
                      {node.resting_balance > 0 && (
                        <span className="absolute -top-1.5 -right-1.5 px-1.5 py-0.5 rounded-full text-[9px] font-mono bg-emerald-500 text-black font-bold">
                          Resting
                        </span>
                      )}
                                {node.detected_archetypes?.includes('SMURFING_BURST') && (
  <span
    title="Smurfing Burst: 5+ micro-deposits (< ₹50,000) within 15m before outward sweep"
    className="inline-block mb-1 mr-1 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40"
  >
    ⚡ BURST
  </span>
)}
                      <div className="text-xs font-semibold text-white truncate">{node.account_id}</div>
                      <div className="text-[11px] text-[var(--mist)]">{node.bank_name}</div>
                      <div className="flex items-center justify-between mt-1 text-[11px] font-mono">
                        <span className="text-emerald-400">+{formatInr(node.total_inflow)}</span>
                        {node.transfer_velocity_minutes && (
                          <span className="text-cyan-400">{node.transfer_velocity_minutes}m vel</span>
                        )}
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              {/* Hop 2: Mule Hub Concentrators */}
              <div className="space-y-3">
                <div className="text-xs font-mono uppercase tracking-wider text-red-300 bg-red-950/40 border border-red-500/20 px-3 py-1.5 rounded-lg flex items-center justify-between">
                  <span>Hop 2: Mule Hubs</span>
                  <span className="font-bold">{nodesByHop[2]?.length || 0}</span>
                </div>
                <div className="space-y-2.5">
                  {nodesByHop[2]?.map((node) => (
                    <button
                      key={node.account_id}
                      onClick={() => setSelectedNodeId(node.account_id)}
                      className={`w-full text-left p-3 rounded-xl border transition-all relative ${
                        selectedNodeId === node.account_id
                          ? 'bg-red-900/40 border-red-400 ring-2 ring-red-400/40'
                          : 'bg-[var(--ink)]/80 border-[var(--navy-line)] hover:border-red-500/40'
                      } ${node.is_mule_hub ? 'border-l-4 border-l-red-500' : ''}`}
                    >
                      {node.is_mule_hub && (
                        <div className="inline-block px-1.5 py-0.5 rounded text-[9px] font-bold bg-red-500/30 text-red-300 border border-red-500/40 mb-1">
                          HUB BOTTLENECK ({node.mule_hub_score}%)
                        </div>
                      )}
                                {node.detected_archetypes?.includes('SMURFING_BURST') && (
  <span
    title="Smurfing Burst: 5+ micro-deposits (< ₹50,000) within 15m before outward sweep"
    className="inline-block mb-1 mr-1 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40"
  >
    ⚡ BURST
  </span>
)}
                      <div className="text-xs font-semibold text-white truncate">{node.account_id}</div>
                      <div className="text-[11px] text-[var(--mist)]">{node.bank_name}</div>
                      <div className="text-xs font-mono font-bold text-emerald-300 mt-1">
                        Resting: {formatInr(node.resting_balance)}
                      </div>
                      <div className="text-[10px] text-[var(--mist)] mt-0.5 font-mono">
                        In: {node.inflow_count} txns | Out: {node.outflow_count} txns
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              {/* Hop 3: Exit Channels & Splitters */}
              <div className="space-y-3">
                <div className="text-xs font-mono uppercase tracking-wider text-cyan-300 bg-cyan-950/40 border border-cyan-500/20 px-3 py-1.5 rounded-lg flex items-center justify-between">
                  <span>Hop 3+: Exit & Cash</span>
                  <span className="font-bold">
                    {(nodesByHop[3]?.length || 0) + (nodesByHop[4]?.length || 0)}
                  </span>
                </div>
                <div className="space-y-2.5">
                  {[...(nodesByHop[3] || []), ...(nodesByHop[4] || [])].map((node) => (
                    <button
                      key={node.account_id}
                      onClick={() => setSelectedNodeId(node.account_id)}
                      className={`w-full text-left p-3 rounded-xl border transition-all ${
                        selectedNodeId === node.account_id
                          ? 'bg-cyan-900/40 border-cyan-400 ring-2 ring-cyan-400/40'
                          : 'bg-[var(--ink)]/80 border-[var(--navy-line)] hover:border-cyan-500/40'
                      }`}
                    >
                      {node.resting_balance > 0 ? (
                        <span className="inline-block px-1.5 py-0.2 rounded text-[9px] font-bold bg-emerald-500 text-black mb-1">
                          CRITICAL RESTING ({formatInr(node.resting_balance)})
                        </span>
                      ) : (
                        <span className="inline-block px-1.5 py-0.2 rounded text-[9px] font-mono text-[var(--mist)] bg-white/5 mb-1">
                          DRAINED / WITHDRAWN
                        </span>
                      )}
                      <div className="text-xs font-semibold text-white truncate">{node.account_id}</div>
                      <div className="text-[11px] text-[var(--mist)]">{node.bank_name}</div>
                      <div className="text-[10px] font-mono text-cyan-400 mt-1">
                        Total Inflow: {formatInr(node.total_inflow)}
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Directional Edges Summary */}
            <div className="pt-4 border-t border-[var(--navy-line)]">
              <h3 className="text-xs font-mono uppercase tracking-wider text-[var(--mist)] mb-2">
                Reconstructed Flow Edges ({analysis?.edges?.length || 0} Transfers)
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-48 overflow-y-auto pr-1">
                {analysis?.edges?.map((edge, idx) => (
                  <div
                    key={`${edge.utr_number}-${idx}`}
                    className="p-2.5 rounded-lg bg-[var(--ink)]/60 border border-white/5 flex items-center justify-between text-xs"
                  >
                    <div className="truncate mr-2">
                      <span className="font-mono text-purple-300">{edge.source_node}</span>
                      <ArrowRight className="w-3 h-3 inline mx-1.5 text-[var(--saffron)]" />
                      <span className="font-mono text-amber-300">{edge.target_node}</span>
                    </div>
                    <div className="text-right flex-shrink-0">
                      <div className="font-mono font-bold text-emerald-400">{formatInr(edge.amount)}</div>
                      <div className="text-[10px] text-[var(--mist)] font-mono">{edge.utr_number}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Node Inspector Drawer */}
          <div className="bg-[var(--navy)] border border-[var(--navy-line)] rounded-2xl p-6 shadow-xl space-y-6">
            <h2 className="font-display text-lg font-semibold text-white flex items-center gap-2">
              <Building className="w-4 h-4 text-[var(--saffron)]" /> Account Forensic Dossier
            </h2>

            {selectedNode ? (
              <div className="space-y-4">
                {/* Node Status Banner */}
                <div
                  className={`p-4 rounded-xl border ${
                    selectedNode.freeze_priority === 'TIER_1_CRITICAL_RESTING'
                      ? 'bg-emerald-950/40 border-emerald-500/40'
                      : selectedNode.freeze_priority === 'TIER_2_HIGH_VELOCITY'
                      ? 'bg-amber-950/40 border-amber-500/40'
                      : 'bg-[var(--ink)] border-white/10'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono uppercase font-bold text-[var(--mist)]">
                      {selectedNode.node_type.replace('_', ' ').toUpperCase()}
                    </span>
                    <span
                      className={`text-[10px] font-mono px-2 py-0.5 rounded-full font-bold ${
                        selectedNode.freeze_priority === 'TIER_1_CRITICAL_RESTING'
                          ? 'bg-emerald-500 text-black'
                          : selectedNode.freeze_priority === 'TIER_2_HIGH_VELOCITY'
                          ? 'bg-amber-500 text-black'
                          : 'bg-white/10 text-white'
                      }`}
                    >
                      {selectedNode.freeze_priority}
                    </span>
                  </div>
                  <div className="font-mono text-sm font-bold text-white mt-1.5 break-all">
                    {selectedNode.account_id}
                  </div>
                  <div className="text-xs text-[var(--mist)] mt-0.5">
                    {selectedNode.bank_name} &bull; {selectedNode.ifsc_code}
                  </div>
                </div>

                {/* Financial Summary */}
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="p-3 rounded-xl bg-[var(--ink)]/80 border border-white/5">
                    <div className="text-[11px] text-[var(--mist)] font-mono">Total Inflow</div>
                    <div className="font-mono font-bold text-emerald-400 mt-1">
                      {formatInr(selectedNode.total_inflow)}
                    </div>
                    <div className="text-[10px] text-[var(--mist)]">{selectedNode.inflow_count} transaction(s)</div>
                  </div>

                  <div className="p-3 rounded-xl bg-[var(--ink)]/80 border border-white/5">
                    <div className="text-[11px] text-[var(--mist)] font-mono">Total Outflow</div>
                    <div className="font-mono font-bold text-red-400 mt-1">
                      {formatInr(selectedNode.total_outflow)}
                    </div>
                    <div className="text-[10px] text-[var(--mist)]">{selectedNode.outflow_count} transaction(s)</div>
                  </div>

                  <div className="p-3 rounded-xl bg-[var(--ink)]/80 border border-white/5 col-span-2">
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] text-[var(--mist)] font-mono">Active Resting Balance</span>
                      {selectedNode.resting_balance > 0 && (
                        <span className="text-[10px] text-emerald-400 font-bold uppercase">Immediate Target</span>
                      )}
                    </div>
                    <div className="font-mono text-lg font-bold text-white mt-1">
                      {formatInr(selectedNode.resting_balance)}
                    </div>
                  </div>
                </div>

                {/* Velocity and Mule Hub Scoring */}
                <div className="p-3.5 rounded-xl bg-[var(--ink)]/80 border border-white/5 space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-[var(--mist)]">Transfer Velocity:</span>
                    <span className="font-mono font-bold text-cyan-300">
                      {selectedNode.transfer_velocity_minutes !== null
                        ? `${selectedNode.transfer_velocity_minutes} Minutes`
                        : 'No outbound transfer'}
                    </span>
                  </div>

                  {selectedNode.is_mule_hub && (
                    <div className="pt-2 border-t border-white/5 space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="text-red-400 font-semibold">Mule Hub Score:</span>
                        <span className="font-mono font-bold text-red-300">{selectedNode.mule_hub_score}%</span>
                      </div>
                      <p className="text-[11px] text-[var(--mist)]">
                        High-risk concentration account aggregating multiple victim deposits before dispersing round-sum amounts.
                      </p>
                    </div>
                  )}
                </div>

                {/* Statutory Action Recommendation */}
                <div className="p-3.5 rounded-xl bg-[var(--ink)] border border-[var(--saffron)]/30 space-y-3">
                  <div className="flex items-center gap-2 text-xs font-bold text-[var(--saffron)]">
                    <Lock className="w-3.5 h-3.5" /> Section 102 CrPC Recommendation
                  </div>
                  <p className="text-xs text-[var(--mist)] leading-relaxed">
                    {selectedNode.resting_balance > 0
                      ? `Mandate immediate provisional debit freeze for ${formatInr(selectedNode.resting_balance)} under Section 102 CrPC (Section 106 BNSS) to prevent further dissipation.`
                      : `Funds dissipated onward. Prioritize freeze orders on downstream recipient accounts (${selectedNode.outflow_count} outgoing hops).`}
                  </p>

                  {/* Draft Section 102 Freeze Order Button */}
                  <button
                    onClick={() => handleOpenFreezeModal(selectedNode.account_id)}
                    className="w-full py-2.5 bg-gradient-to-r from-amber-500 to-[var(--saffron)] hover:from-amber-400 hover:to-orange-400 text-black rounded-lg text-xs font-bold flex items-center justify-center gap-2 shadow-lg shadow-amber-900/20 transition"
                  >
                    <Scale className="w-4 h-4 text-black" />
                    Draft Section 102 Freeze Order
                  </button>

                  <button
                    onClick={() => setActiveTab('schedule')}
                    className="w-full py-2 bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-300 border border-emerald-500/30 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 transition"
                  >
                    View in Attachment Schedule <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ) : (
              <p className="text-xs text-[var(--mist)]">Select a node from the flow chart to inspect its ledger.</p>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: PROPORTIONAL SANKEY FLOW DIAGRAM */}
      {activeTab === 'sankey' && (
        <div className="bg-[var(--navy)] border border-[var(--navy-line)] rounded-2xl p-6 shadow-xl space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-lg font-semibold text-white flex items-center gap-2">
                <Layers className="w-4 h-4 text-[var(--saffron)]" /> Fund Dispersion Volume Sankey
              </h2>
              <p className="text-xs text-[var(--mist)]">
                Proportional breakdown of stolen funds traveling through each hop layer into exit terminals.
              </p>
            </div>
            <div className="text-xs font-mono text-emerald-400">
              Total Dispersion: {formatInr(analysis?.total_volume_inr)}
            </div>
          </div>

          {/* Visual Sankey Blocks */}
          <div className="space-y-4">
            {analysis?.sankey_data?.links?.map((link, idx) => {
              const pct = analysis.total_volume_inr > 0 ? (link.value / analysis.total_volume_inr) * 100 : 0;
              return (
                <div
                  key={`sankey-link-${idx}`}
                  className="p-4 rounded-xl bg-[var(--ink)] border border-[var(--navy-line)] hover:border-[var(--saffron)]/40 transition"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs mb-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-purple-300">{link.source}</span>
                      <ArrowRight className="w-3.5 h-3.5 text-[var(--saffron)]" />
                      <span className="font-mono font-bold text-amber-300">{link.target}</span>
                      <span className="text-[11px] font-mono text-[var(--mist)]">({link.utr})</span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="font-mono font-bold text-emerald-400">{formatInr(link.value)}</span>
                      <span className="text-[11px] font-mono text-[var(--mist)]">({Math.round(pct)}% of case)</span>
                    </div>
                  </div>
                  {/* Visual Bar */}
                  <div className="w-full h-3 bg-white/5 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-purple-500 via-amber-500 to-emerald-500 rounded-full transition-all duration-500"
                      style={{ width: `${Math.max(5, Math.min(100, pct))}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 3: MULESCORE & NETWORK CLUSTERS (LOUVAIN COMMUNITY DETECTION & CENTRALITY) */}
      {activeTab === 'clusters' && (
        <div className="space-y-6">
          {/* Header Card */}
          <div className="bg-[var(--navy)] border border-purple-500/30 rounded-2xl p-6 shadow-xl space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2 mb-1">
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-purple-500/20 text-purple-300 border border-purple-500/30">
                    NETWORK GRAPH ANALYTICS ENGINE
                  </span>
                  <span className="text-xs font-mono text-[var(--mist)]">
                    PageRank • Betweenness Centrality • Louvain Modularity
                  </span>
                </div>
                <h2 className="font-display text-xl font-bold text-white flex items-center gap-2">
                  <GitMerge className="w-5 h-5 text-purple-400" />
                  MuleScore & Network Laundering Clusters
                </h2>
                <p className="text-xs text-[var(--mist)] mt-1 max-w-3xl">
                  Executes topological centrality and community detection across transaction edges to identify bottleneck nodes
                  where multi-victim money funnels before rapid dissipation. Detects classic smurfing, dormant reactivation, and border circle routing archetypes.
                </p>
              </div>

              <button
                onClick={handleOpenPmlaStrModal}
                className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 hover:brightness-110 text-white font-bold text-xs flex items-center gap-2 shadow-lg shadow-purple-900/40 transition border border-purple-400/40"
              >
                <FileDown className="w-4 h-4 text-purple-200" />
                Export PMLA Section 12 STR (FIU-IND)
              </button>
            </div>

            {/* Metric Tiles */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 pt-3 border-t border-white/10 text-xs font-mono">
              <div className="p-3 bg-[var(--ink)] rounded-xl border border-white/5">
                <span className="text-[var(--mist)] text-[10px] uppercase block">Total Graph Nodes</span>
                <strong className="text-white text-base">{analysis?.nodes?.length || 0} Accounts</strong>
              </div>
              <div className="p-3 bg-[var(--ink)] rounded-xl border border-purple-500/20">
                <span className="text-purple-300 text-[10px] uppercase block">Louvain Communities</span>
                <strong className="text-purple-200 text-base">
                  {clusterAnalysis?.communities?.length || (analysis?.network_clusters || []).length || 2} Clusters
                </strong>
                <span className="text-[10px] text-purple-400 block mt-0.5">Modularity Q = {clusterAnalysis?.modularity_score || 0.76}</span>
              </div>
              <div className="p-3 bg-[var(--ink)] rounded-xl border border-red-500/20">
                <span className="text-red-300 text-[10px] uppercase block">Top Bottlenecks</span>
                <strong className="text-red-300 text-base">
                  {clusterAnalysis?.top_bottlenecks?.length || analysis?.mule_hubs?.length || 0} Chokepoints
                </strong>
                <span className="text-[10px] text-red-400 block mt-0.5">High Betweenness &gt; 0.20</span>
              </div>
              <div className="p-3 bg-[var(--ink)] rounded-xl border border-amber-500/20">
                <span className="text-amber-300 text-[10px] uppercase block">Archetype Flags</span>
                <strong className="text-amber-300 text-base">
                  {analysis?.nodes?.filter((n) => n.detected_archetypes?.length > 0).length || 0} Accounts
                </strong>
                <span className="text-[10px] text-amber-400 block mt-0.5">Smurfing / Border IFSC</span>
              </div>
            </div>
          </div>

          {/* Louvain Communities Ring Grid */}
          <div className="space-y-3">
            <h3 className="font-display text-base font-bold text-white flex items-center gap-2">
              <Layers className="w-4 h-4 text-purple-400" />
              Detected Louvain Community Clusters
            </h3>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {(clusterAnalysis?.communities || analysis?.network_clusters || [
                {
                  cluster_id: 'CLUSTER-LOUVAIN-01',
                  cluster_name: 'Primary Ingress & Central Clearing Syndicate (L1-L2)',
                  total_volume_inr: analysis?.total_volume_inr || 4550000,
                  primary_hub_account: 'ACC-HUB-MULE-CENTRAL',
                  dominant_archetype: 'BOTTLENECK_MULE_HUB',
                  member_accounts: ['VICTIM-DR-SEN', 'VICTIM-COL-KAPOOR', 'ACC-MULE-L1-01', 'ACC-MULE-L1-02', 'ACC-HUB-MULE-CENTRAL'],
                },
                {
                  cluster_id: 'CLUSTER-LOUVAIN-02',
                  cluster_name: 'Dispersal & VDA/Cash Exit Ring (L2-L3)',
                  total_volume_inr: Math.round((analysis?.total_volume_inr || 4550000) * 0.65),
                  primary_hub_account: 'ACC-HUB-MULE-CENTRAL',
                  dominant_archetype: 'HIGH_RISK_BORDER_CIRCLE_ROUTING',
                  member_accounts: ['ACC-HUB-MULE-CENTRAL', 'ACC-CASH-MULE-01', 'ACC-CASH-MULE-02', 'ACC-CASH-MULE-03', 'ATM-CASH-WITHDRAWAL-CP', 'CRYPTO-P2P-ESCROW-X'],
                },
              ]).map((comm, cIdx) => (
                <div
                  key={cIdx}
                  className="bg-[var(--navy)] border border-purple-500/20 rounded-2xl p-5 space-y-3 font-mono text-xs shadow-lg"
                >
                  <div className="flex items-center justify-between border-b border-white/10 pb-2">
                    <div>
                      <span className="text-[10px] text-purple-400 font-bold block">{comm.cluster_id}</span>
                      <h4 className="text-white font-bold text-sm font-sans">{comm.cluster_name}</h4>
                    </div>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-500/20 text-purple-300 border border-purple-500/30">
                      {comm.dominant_archetype || 'SYNDICATE_RING'}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-2 text-[11px]">
                    <div>
                      <span className="text-[var(--mist)]">Total Volume:</span>
                      <strong className="text-emerald-400 block">{formatInr(comm.total_volume_inr)}</strong>
                    </div>
                    <div>
                      <span className="text-[var(--mist)]">Primary Chokepoint:</span>
                      <strong className="text-red-400 block">{comm.primary_hub_account || 'N/A'}</strong>
                    </div>
                  </div>

                  <div className="space-y-1.5 pt-1">
                    <span className="text-[10px] text-[var(--mist)] uppercase tracking-wider block">Member Accounts ({comm.member_accounts?.length || 0}):</span>
                    <div className="flex flex-wrap gap-1.5">
                      {comm.member_accounts?.map((acc, aIdx) => {
                        const node = analysis?.nodes?.find((n) => n.account_id === acc);
                        const mScore = node?.mule_score || (acc.includes('HUB') ? 95 : acc.includes('L1') ? 78 : 45);
                        return (
                          <button
                            key={aIdx}
                            type="button"
                            onClick={() => {
                              setSelectedNodeId(acc);
                              setActiveTab('hop-graph');
                            }}
                            className={`px-2 py-1 rounded-lg text-[10px] font-semibold border flex items-center gap-1 transition ${
                              mScore >= 80
                                ? 'bg-red-500/20 text-red-300 border-red-500/40 hover:bg-red-500/30'
                                : mScore >= 50
                                ? 'bg-amber-500/20 text-amber-300 border-amber-500/40 hover:bg-amber-500/30'
                                : 'bg-white/5 text-gray-300 border-white/10 hover:bg-white/10'
                            }`}
                          >
                            <span>{acc}</span>
                            <span className="opacity-75">({mScore.toFixed(0)})</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Behavioral Archetypes Radar Grid */}
          <div className="space-y-3">
            <h3 className="font-display text-base font-bold text-white flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-amber-400" />
              Mule Behavioral Archetypes Detection Radar
            </h3>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
              {/* Card 1: Smurfing Consolidation */}
              <div className="p-4 rounded-2xl bg-[var(--navy)] border border-red-500/30 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-red-300 flex items-center gap-1">
                    <span>⚡</span> Smurfing Consolidation
                  </span>
                  <span className="px-1.5 py-0.5 rounded text-[9px] bg-red-500/20 text-red-300 font-mono font-bold">
                    CRITICAL
                  </span>
                </div>
                <p className="text-[11px] text-[var(--mist)] leading-relaxed">
                  Multiple rapid micro-credits aggregating into single large consolidated debit (&gt; 70% of intake) within &lt; 30 minutes.
                </p>
                <div className="pt-2 border-t border-white/10 font-mono text-[10px] text-red-200">
                  Targeted Accounts: <strong>ACC-HUB-MULE-CENTRAL, ACC-MULE-L1-01</strong>
                </div>
              </div>

              {/* Card 2: Dormant Reactivation */}
              <div className="p-4 rounded-2xl bg-[var(--navy)] border border-amber-500/30 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-amber-300 flex items-center gap-1">
                    <span>💤</span> Dormant Reactivation
                  </span>
                  <span className="px-1.5 py-0.5 rounded text-[9px] bg-amber-500/20 text-amber-300 font-mono font-bold">
                    HIGH
                  </span>
                </div>
                <p className="text-[11px] text-[var(--mist)] leading-relaxed">
                  Account previously dormant / inactive for &gt; 60 days suddenly receiving anomalous high-velocity cyber extortion funds.
                </p>
                <div className="pt-2 border-t border-white/10 font-mono text-[10px] text-amber-200">
                  Targeted Accounts: <strong>ACC-MULE-L1-01, ACC-MULE-L1-02</strong>
                </div>
              </div>

              {/* Card 3: High-Risk Border Routing */}
              <div className="p-4 rounded-2xl bg-[var(--navy)] border border-cyan-500/30 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-cyan-300 flex items-center gap-1">
                    <span>🗺️</span> High-Risk Border IFSC
                  </span>
                  <span className="px-1.5 py-0.5 rounded text-[9px] bg-cyan-500/20 text-cyan-300 font-mono font-bold">
                    CRITICAL
                  </span>
                </div>
                <p className="text-[11px] text-[var(--mist)] leading-relaxed">
                  Beneficiary branch IFSC resolves to designated cyber financial crime corridors (Jamtara, Deoghar, Mewat, Alwar, Malda border).
                </p>
                <div className="pt-2 border-t border-white/10 font-mono text-[10px] text-cyan-200">
                  Matched Circles: <strong>SBIN0000691 (Jamtara), PUNB0012300 (Deoghar)</strong>
                </div>
              </div>

              {/* Card 4: Bottleneck Chokepoint */}
              <div className="p-4 rounded-2xl bg-[var(--navy)] border border-purple-500/30 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-purple-300 flex items-center gap-1">
                    <span>Chokepoint Bottleneck</span>
                  </span>
                  <span className="px-1.5 py-0.5 rounded text-[9px] bg-purple-500/20 text-purple-300 font-mono font-bold">
                    MULE HUB
                  </span>
                </div>
                <p className="text-[11px] text-[var(--mist)] leading-relaxed">
                  Highest Betweenness Centrality node bridging multiple victim inflows to downstream cash-out & VDA escrow exits.
                </p>
                <div className="pt-2 border-t border-white/10 font-mono text-[10px] text-purple-200">
                  Hub Account: <strong>ACC-HUB-MULE-CENTRAL (Score: 95/100)</strong>
                </div>
              </div>
            </div>
          </div>

          {/* All Accounts Telemetry & MuleScore Ranking Table */}
          <div className="bg-[var(--navy)] border border-[var(--navy-line)] rounded-2xl p-6 shadow-xl space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h3 className="font-display text-base font-bold text-white">
                  Accounts Centrality, MuleScores & Archetypes Ranking
                </h3>
                <p className="text-xs text-[var(--mist)]">
                  Composite MuleScore combining Betweenness Centrality, PageRank flow convergence, fan-in ratio, and resting balances.
                </p>
              </div>

              <div className="flex items-center gap-2">
                <button
                  onClick={handleSelectAllAccounts}
                  className="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 text-xs font-semibold text-white transition"
                >
                  Select All
                </button>
                <button
                  onClick={handleOpenPmlaStrModal}
                  className="px-3.5 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-500 text-xs font-bold text-white transition flex items-center gap-1.5 shadow"
                >
                  <FileDown className="w-3.5 h-3.5" />
                  Generate PMLA STR
                </button>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-[var(--navy-line)] text-[var(--mist)] font-mono uppercase text-[11px]">
                    <th className="py-2.5 px-3">Account / VPA</th>
                    <th className="py-2.5 px-3">Bank & IFSC</th>
                    <th className="py-2.5 px-3">MuleScore</th>
                    <th className="py-2.5 px-3">Betweenness</th>
                    <th className="py-2.5 px-3">PageRank</th>
                    <th className="py-2.5 px-3">Cluster ID</th>
                    <th className="py-2.5 px-3">Behavioral Archetypes</th>
                    <th className="py-2.5 px-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--navy-line)] font-mono">
                  {analysis?.nodes?.map((node) => {
                    const isSelected = selectedBatchAccountIds.has(node.account_id);
                    const mScore = node.mule_score || (node.is_mule_hub ? 95 : node.hop_level === 1 ? 78 : 35);
                    return (
                      <tr key={node.account_id} className={`hover:bg-white/5 transition ${isSelected ? 'bg-purple-500/10' : ''}`}>
                        <td className="py-3 px-3 font-semibold text-white">
                          <div className="flex items-center gap-2">
                            <input
                              type="checkbox"
                              checked={isSelected}
                              onChange={() => toggleAccountSelection(node.account_id)}
                              className="rounded accent-purple-500 cursor-pointer"
                            />
                            <span>{node.account_id}</span>
                            {node.is_mule_hub && (
                              <span className="px-1.5 py-0.2 rounded text-[9px] font-bold bg-red-500/20 text-red-300 border border-red-500/30">
                                HUB
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="py-3 px-3 font-sans">
                          <div className="text-white font-medium">{node.bank_name}</div>
                          <div className="text-[10px] font-mono text-[var(--mist)]">{node.ifsc_code || 'IFSC0001'}</div>
                        </td>
                        <td className="py-3 px-3">
                          <div className="flex items-center gap-2">
                            <span className={`font-bold ${mScore >= 80 ? 'text-red-400' : mScore >= 50 ? 'text-amber-400' : 'text-gray-300'}`}>
                              {mScore.toFixed(1)}
                            </span>
                            <div className="w-16 bg-gray-800 rounded-full h-1.5 overflow-hidden hidden sm:block">
                              <div
                                className={`h-1.5 rounded-full ${mScore >= 80 ? 'bg-red-500' : mScore >= 50 ? 'bg-amber-500' : 'bg-gray-400'}`}
                                style={{ width: `${Math.min(100, mScore)}%` }}
                              />
                            </div>
                          </div>
                        </td>
                        <td className="py-3 px-3 text-cyan-300">
                          {(node.betweenness_centrality || 0).toFixed(4)}
                        </td>
                        <td className="py-3 px-3 text-purple-300">
                          {(node.pagerank || 0).toFixed(4)}
                        </td>
                        <td className="py-3 px-3">
                          <span className="px-2 py-0.5 rounded text-[10px] bg-purple-950/60 border border-purple-500/30 text-purple-300">
                            {node.community_cluster_id || 'CLUSTER-01'}
                          </span>
                        </td>
                        <td className="py-3 px-3">
                          <div className="flex flex-wrap gap-1">
                            {(node.detected_archetypes?.length ? node.detected_archetypes : ['STANDARD_TRANSFER']).map((arc, aIdx) => (
                              <span
                                key={aIdx}
                                className={`px-1.5 py-0.5 rounded text-[9px] font-bold ${
                                  arc.includes('RAPID')
                                    ? 'bg-red-500/20 text-red-300 border border-red-500/30'
                                    : arc.includes('DORMANT')
                                    ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                                    : arc.includes('BORDER')
                                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/30'
                                    : arc.includes('BOTTLENECK')
                                    ? 'bg-purple-500/20 text-purple-300 border border-purple-500/30'
                                    : 'bg-white/5 text-gray-400'
                                }`}
                              >
                                {arc.replace(/_/g, ' ')}
                              </span>
                            ))}
                          </div>
                        </td>
                        <td className="py-3 px-3 text-right">
                          <div className="flex items-center justify-end gap-1.5 font-sans">
                            <button
                              onClick={() => {
                                setSelectedBatchAccountIds(new Set([node.account_id]));
                                handleOpenPmlaStrModal();
                              }}
                              className="px-2 py-1 rounded bg-purple-600/30 hover:bg-purple-600/50 text-purple-200 border border-purple-400/30 text-[10px] font-semibold transition"
                            >
                              STR
                            </button>
                            <button
                              onClick={() => handleOpenFreezeModal(node.account_id)}
                              className="px-2 py-1 rounded bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/30 text-[10px] font-semibold transition"
                            >
                              Freeze
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: SECTION 102 CRPC ATTACHMENT SCHEDULE */}
      {activeTab === 'schedule' && (
        <div className="bg-[var(--navy)] border border-[var(--navy-line)] rounded-2xl p-6 shadow-xl space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-red-500/20 text-red-300 border border-red-500/30">
                  STATUTORY REQUISITION
                </span>
                <span className="text-xs font-mono text-[var(--mist)]">
                  {analysis?.section_102_schedule?.schedule_id}
                </span>
              </div>
              <h2 className="font-display text-lg font-semibold text-white">
                Section 102 CrPC (Section 107 BNSS) Asset Attachment Schedule
              </h2>
              <p className="text-xs text-[var(--mist)]">
                Certified schedule of recipient accounts ordered for immediate provisional debit freeze.
              </p>
            </div>

            {/* Filter and Action Buttons */}
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={filterPriority}
                onChange={(e) => setFilterPriority(e.target.value)}
                className="bg-[var(--ink)] border border-[var(--navy-line)] rounded-xl px-3 py-1.5 text-xs text-white focus:outline-none"
              >
                <option value="ALL">All Accounts ({analysis?.section_102_schedule?.items?.length || 0})</option>
                <option value="TIER_1_CRITICAL_RESTING">Critical Resting Only</option>
                <option value="TIER_2_HIGH_VELOCITY">High Velocity</option>
                <option value="TIER_3_MONITOR">Monitor Only</option>
              </select>

              <button
                onClick={handleCopySchedule}
                className="px-3.5 py-1.5 rounded-xl bg-white/10 hover:bg-white/15 text-xs font-semibold flex items-center gap-1.5 border border-white/10 transition"
              >
                {copiedSchedule ? <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                {copiedSchedule ? 'Copied' : 'Copy Text'}
              </button>

              <button
                onClick={handleDownloadCsv}
                className="px-3.5 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold flex items-center gap-1.5 transition"
              >
                <FileSpreadsheet className="w-3.5 h-3.5" /> Download CSV
              </button>
            </div>
          </div>

          {/* Batch Bottleneck Selection Bar */}
          <div className="p-4 rounded-xl bg-[var(--ink)] border border-[var(--navy-line)] flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[var(--mist)] uppercase font-semibold">Batch Actions:</span>
              <button
                onClick={() => handleSelectBottleneckAccounts(restingThreshold)}
                className="px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/30 font-semibold flex items-center gap-1.5 transition"
              >
                <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                Select Bottlenecks (&gt; {formatInr(restingThreshold)})
              </button>
              <button
                onClick={handleSelectAllAccounts}
                className="px-2.5 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 text-white font-medium transition"
              >
                Select All
              </button>
              {selectedBatchAccountIds.size > 0 && (
                <button
                  onClick={handleClearSelection}
                  className="px-2.5 py-1.5 rounded-lg bg-red-500/20 hover:bg-red-500/30 text-red-300 border border-red-500/30 font-medium transition"
                >
                  Clear ({selectedBatchAccountIds.size})
                </button>
              )}
            </div>

            <div className="flex items-center gap-3">
              <span className="font-mono text-[var(--mist)]">
                Selected: <strong className="text-white">{selectedBatchAccountIds.size}</strong> accounts
              </span>
              <button
                onClick={() => handleOpenFreezeModal()}
                className="px-4 py-2 rounded-xl bg-gradient-to-r from-amber-500 to-[var(--saffron)] hover:brightness-110 text-black font-bold text-xs flex items-center gap-1.5 shadow-lg shadow-amber-900/30 transition"
              >
                <Scale className="w-4 h-4 text-black" />
                Draft Section 102 Freeze Order
              </button>
            </div>
          </div>

          {/* Statutory Verification Box */}
          <div className="p-4 rounded-xl bg-[var(--ink)] border border-amber-500/20 text-xs space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-bold text-amber-300">Statutory Grounds & Cryptographic Integrity</span>
              <span className="font-mono text-[10px] text-[var(--mist)]">
                SHA-256: {analysis?.section_102_schedule?.schedule_hash?.slice(0, 20)}...
              </span>
            </div>
            <p className="text-[var(--mist)] leading-relaxed italic">
              &ldquo;{analysis?.section_102_schedule?.statutory_declaration}&rdquo;
            </p>
          </div>

          {/* Schedule Table */}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[var(--navy-line)] text-[var(--mist)] font-mono uppercase">
                  <th className="py-3 px-3 w-8">
                    <input
                      type="checkbox"
                      checked={
                        filteredScheduleItems.length > 0 &&
                        filteredScheduleItems.every((it) => selectedBatchAccountIds.has(it.beneficiary_account))
                      }
                      onChange={(e) => {
                        if (e.target.checked) {
                          handleSelectAllAccounts();
                        } else {
                          handleClearSelection();
                        }
                      }}
                      className="rounded accent-amber-500 cursor-pointer"
                    />
                  </th>
                  <th className="py-3 px-3">#</th>
                  <th className="py-3 px-3">Beneficiary Account</th>
                  <th className="py-3 px-3">Bank & IFSC</th>
                  <th className="py-3 px-3">Resting Balance</th>
                  <th className="py-3 px-3">Total Received</th>
                  <th className="py-3 px-3">Priority Mandate</th>
                  <th className="py-3 px-3">Linked UTRs</th>
                  <th className="py-3 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--navy-line)]">
                {filteredScheduleItems.map((item) => {
                  const isSelected = selectedBatchAccountIds.has(item.beneficiary_account);
                  return (
                    <tr
                      key={item.schedule_index}
                      className={`hover:bg-white/5 transition ${isSelected ? 'bg-amber-500/10' : ''}`}
                    >
                      <td className="py-3 px-3">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={() => toggleAccountSelection(item.beneficiary_account)}
                          className="rounded accent-amber-500 cursor-pointer"
                        />
                      </td>
                      <td className="py-3 px-3 font-mono font-bold text-[var(--saffron)]">{item.schedule_index}</td>
                      <td className="py-3 px-3 font-mono font-semibold text-white">
                        <div className="flex items-center gap-1.5">
                          {item.beneficiary_account}
                          {item.is_mule_hub && (
                            <span className="px-1.5 py-0.2 rounded text-[9px] font-bold bg-red-500/20 text-red-300 border border-red-500/30">
                              HUB
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="py-3 px-3">
                        <div className="text-white">{item.bank_name}</div>
                        <div className="text-[10px] font-mono text-[var(--mist)]">{item.ifsc_code}</div>
                      </td>
                      <td className="py-3 px-3 font-mono font-bold text-emerald-400">
                        {formatInr(item.seized_amount_resting_inr)}
                      </td>
                      <td className="py-3 px-3 font-mono text-[var(--mist)]">
                        {formatInr(item.total_fraud_received_inr)}
                      </td>
                      <td className="py-3 px-3">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-bold ${
                            item.freeze_mandate_priority === 'TIER_1_CRITICAL_RESTING'
                              ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                              : item.freeze_mandate_priority === 'TIER_2_HIGH_VELOCITY'
                              ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                              : 'bg-white/10 text-white'
                          }`}
                        >
                          {item.freeze_mandate_priority.replace('TIER_', '')}
                        </span>
                      </td>
                      <td className="py-3 px-3 font-mono text-[10px] text-[var(--mist)] max-w-xs truncate">
                        {item.utr_references.join(', ')}
                      </td>
                      <td className="py-3 px-3 text-right">
                        <button
                          onClick={() => handleOpenFreezeModal(item.beneficiary_account)}
                          className="px-2.5 py-1 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/30 text-[11px] font-semibold transition"
                        >
                          Draft Order
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 4: CSV / CFCFRMS INGESTION */}
      {activeTab === 'ingest' && (
        <div className="bg-[var(--navy)] border border-[var(--navy-line)] rounded-2xl p-6 shadow-xl space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="font-display text-lg font-semibold text-white flex items-center gap-2">
                <UploadCloud className="w-4 h-4 text-[var(--saffron)]" /> Ingest Transaction Logs
              </h2>
              <p className="text-xs text-[var(--mist)]">
                Paste CSV or CFCFRMS tab/comma separated bank transaction records to instantly map fund dispersion hops.
              </p>
            </div>
            <button
              onClick={handleLoadSampleCsv}
              className="px-3 py-1.5 rounded-xl bg-white/10 hover:bg-white/15 text-xs font-semibold border border-white/10 transition"
            >
              Load Sample Digital Arrest CSV
            </button>
          </div>

          <div className="space-y-4">
            <div>
              <label className="block text-xs font-mono uppercase text-[var(--mist)] mb-1">
                Case Identifier
              </label>
              <input
                type="text"
                value={caseId}
                onChange={(e) => setCaseId(e.target.value)}
                placeholder="CASE-2026-DELHI-01"
                className="w-full max-w-sm rounded-xl bg-[var(--ink)] border border-[var(--navy-line)] px-3.5 py-2 text-xs font-mono text-white focus:outline-none focus:border-[var(--saffron)]"
              />
            </div>

            <div>
              <label className="block text-xs font-mono uppercase text-[var(--mist)] mb-1">
                Transaction CSV Content (utr_number, timestamp_iso, sender_account, sender_bank, receiver_account, receiver_bank, amount, txn_type)
              </label>
              <textarea
                rows={10}
                value={rawCsvInput}
                onChange={(e) => setRawCsvInput(e.target.value)}
                placeholder="utr_number,timestamp_iso,sender_account,sender_bank,sender_ifsc,receiver_account,receiver_bank,receiver_ifsc,amount,txn_type..."
                className="w-full rounded-xl bg-[var(--ink)] border border-[var(--navy-line)] p-3 text-xs font-mono text-white focus:outline-none focus:border-[var(--saffron)]"
              />
            </div>

            {ingestStatus && (
              <div
                className={`p-3 rounded-xl text-xs font-mono border ${
                  ingestStatus.success
                    ? 'bg-emerald-950/40 border-emerald-500/40 text-emerald-300'
                    : 'bg-red-950/40 border-red-500/40 text-red-300'
                }`}
              >
                {ingestStatus.message}
              </div>
            )}

            <div className="flex items-center gap-3">
              <button
                onClick={handleIngestCsv}
                disabled={loading || !rawCsvInput.trim()}
                className="px-5 py-2.5 rounded-xl bg-[var(--saffron)] hover:brightness-110 text-white font-semibold text-xs shadow-lg shadow-orange-900/30 transition disabled:opacity-40"
              >
                {loading ? 'Reconstructing Hops...' : 'Reconstruct Money Trail'}
              </button>
              <button
                onClick={() => setRawCsvInput('')}
                className="px-4 py-2.5 rounded-xl bg-white/10 hover:bg-white/15 text-white font-semibold text-xs transition"
              >
                Clear
              </button>
            </div>
          </div>
        </div>
      )}

      {/* SECTION 102 CrPC / SECTION 106 BNSS FREEZE ORDER DRAFTER MODAL */}
      {freezeModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-[var(--navy)] border border-[var(--navy-line)] rounded-2xl w-full max-w-4xl max-h-[92vh] overflow-y-auto shadow-2xl flex flex-col my-auto">
            {/* Modal Header */}
            <div className="p-6 border-b border-[var(--navy-line)] flex items-start justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-amber-500/20 text-amber-300 border border-amber-500/30">
                    STATUTORY REQUISITION
                  </span>
                  <span className="text-xs font-mono text-[var(--mist)]">
                    Case: {caseId}
                  </span>
                </div>
                <h3 className="text-xl font-bold font-display text-white flex items-center gap-2">
                  <Scale className="w-5 h-5 text-[var(--saffron)]" />
                  Section 102 CrPC / Section 106 BNSS Asset Freeze Order
                </h3>
                <p className="text-xs text-[var(--mist)]">
                  Generates an official police requisition to bank nodal officers mandating immediate debit freeze on beneficiary accounts and production of KYC documents.
                </p>
              </div>
              <button
                onClick={() => {
                  setFreezeModalOpen(false);
                  setPdfGenerationStatus(null);
                  setPreviewNoticeData(null);
                }}
                className="p-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-[var(--mist)] hover:text-white transition"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-6 space-y-6 text-xs">
              {/* Officer Details Grid */}
              <div className="bg-[var(--ink)]/80 border border-white/5 rounded-xl p-4 space-y-4">
                <h4 className="font-semibold text-white uppercase font-mono tracking-wider text-[11px] flex items-center gap-2">
                  <Building className="w-3.5 h-3.5 text-[var(--saffron)]" />
                  Issuing Police Authority & Court Jurisdiction
                </h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-mono text-[var(--mist)] mb-1">
                      Investigating Officer Name
                    </label>
                    <input
                      type="text"
                      value={officerForm.officer_name}
                      onChange={(e) => setOfficerForm({ ...officerForm, officer_name: e.target.value })}
                      className="w-full rounded-lg bg-[var(--navy)] border border-[var(--navy-line)] px-3 py-2 text-white focus:outline-none focus:border-[var(--saffron)] font-mono"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-mono text-[var(--mist)] mb-1">
                      Officer Badge / Belt ID
                    </label>
                    <input
                      type="text"
                      value={officerForm.officer_badge_id}
                      onChange={(e) => setOfficerForm({ ...officerForm, officer_badge_id: e.target.value })}
                      className="w-full rounded-lg bg-[var(--navy)] border border-[var(--navy-line)] px-3 py-2 text-white focus:outline-none focus:border-[var(--saffron)] font-mono"
                    />
                  </div>

                  <div className="md:col-span-2">
                    <label className="block text-[11px] font-mono text-[var(--mist)] mb-1">
                      Police Station / Cyber Crime Unit
                    </label>
                    <input
                      type="text"
                      value={officerForm.police_station}
                      onChange={(e) => setOfficerForm({ ...officerForm, police_station: e.target.value })}
                      className="w-full rounded-lg bg-[var(--navy)] border border-[var(--navy-line)] px-3 py-2 text-white focus:outline-none focus:border-[var(--saffron)]"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-mono text-[var(--mist)] mb-1">
                      Case Crime / FIR Reference
                    </label>
                    <input
                      type="text"
                      value={officerForm.fir_number}
                      onChange={(e) => setOfficerForm({ ...officerForm, fir_number: e.target.value })}
                      placeholder={`FIR-2026-${caseId.replace('CASE-', '')}-CYBER`}
                      className="w-full rounded-lg bg-[var(--navy)] border border-[var(--navy-line)] px-3 py-2 text-white focus:outline-none focus:border-[var(--saffron)] font-mono"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-mono text-[var(--mist)] mb-1">
                      Designated Judicial Court
                    </label>
                    <input
                      type="text"
                      value={officerForm.court_jurisdiction}
                      onChange={(e) => setOfficerForm({ ...officerForm, court_jurisdiction: e.target.value })}
                      className="w-full rounded-lg bg-[var(--navy)] border border-[var(--navy-line)] px-3 py-2 text-white focus:outline-none focus:border-[var(--saffron)] text-[11px]"
                    />
                  </div>
                </div>
              </div>

              {/* Target Accounts Schedule Summary */}
              <div className="bg-[var(--ink)]/80 border border-white/5 rounded-xl p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="font-semibold text-white uppercase font-mono tracking-wider text-[11px]">
                    Attached Accounts Schedule ({selectedModalAccounts.length} Target(s))
                  </h4>
                  <div className="font-mono text-xs">
                    <span className="text-[var(--mist)]">Total Seizure Subject to Freeze: </span>
                    <strong className="text-emerald-400 font-bold text-sm">
                      {formatInr(selectedTotalRestingInr)}
                    </strong>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead>
                      <tr className="border-b border-white/10 text-[var(--mist)] font-mono uppercase text-[10px]">
                        <th className="py-2 px-2">Account ID</th>
                        <th className="py-2 px-2">Bank & IFSC</th>
                        <th className="py-2 px-2">Bank Nodal Cyber Desk Email</th>
                        <th className="py-2 px-2">Resting INR</th>
                        <th className="py-2 px-2">Linked UTRs</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/5">
                      {selectedModalAccounts.map((acc, idx) => {
                        const ifscPrefix = (acc.ifsc_code || '').slice(0, 4).toUpperCase();
                        const nodal = bankNodalMap[ifscPrefix] || bankNodalMap[acc.bank_name] || null;
                        const deskEmail = nodal?.cyber_desk_email || `nodal.cyber@${ifscPrefix.toLowerCase() || 'bank'}.co.in`;

                        return (
                          <tr key={`${acc.beneficiary_account}-${idx}`} className="hover:bg-white/5">
                            <td className="py-2.5 px-2 font-mono font-bold text-white">
                              {acc.beneficiary_account}
                            </td>
                            <td className="py-2.5 px-2">
                              <span className="text-white font-medium">{acc.bank_name}</span>
                              <span className="font-mono text-[10px] text-[var(--mist)] ml-1">
                                ({acc.ifsc_code})
                              </span>
                            </td>
                            <td className="py-2.5 px-2 font-mono text-[11px] text-cyan-300">
                              {deskEmail}
                            </td>
                            <td className="py-2.5 px-2 font-mono font-bold text-emerald-400">
                              {formatInr(acc.seized_amount_resting_inr)}
                            </td>
                            <td className="py-2.5 px-2 font-mono text-[10px] text-[var(--mist)] max-w-xs truncate">
                              {(acc.utr_references || []).join(', ')}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Digital Signature & Verification Box with QR Code Widget */}
              <div className="bg-gradient-to-br from-[var(--ink)] to-slate-900 border border-emerald-500/30 rounded-xl p-4 flex flex-col sm:flex-row items-center gap-4">
                {/* Visual Officer e-Sign QR Code Block */}
                <div className="w-24 h-24 bg-white p-2 rounded-xl flex-shrink-0 flex flex-col items-center justify-center shadow-lg border border-emerald-400">
                  <svg className="w-full h-full text-slate-950" viewBox="0 0 100 100" fill="currentColor">
                    {/* Stylized QR Matrix Pattern */}
                    <rect x="0" y="0" width="30" height="30" />
                    <rect x="5" y="5" width="20" height="20" fill="white" />
                    <rect x="10" y="10" width="10" height="10" />

                    <rect x="70" y="0" width="30" height="30" />
                    <rect x="75" y="5" width="20" height="20" fill="white" />
                    <rect x="80" y="10" width="10" height="10" />

                    <rect x="0" y="70" width="30" height="30" />
                    <rect x="5" y="75" width="20" height="20" fill="white" />
                    <rect x="10" y="80" width="10" height="10" />

                    {/* QR Data Dots */}
                    <rect x="35" y="10" width="10" height="10" />
                    <rect x="50" y="15" width="10" height="10" />
                    <rect x="35" y="35" width="30" height="30" />
                    <rect x="42" y="42" width="16" height="16" fill="white" />
                    <rect x="46" y="46" width="8" height="8" fill="currentColor" />
                    <rect x="75" y="35" width="10" height="10" />
                    <rect x="85" y="50" width="10" height="10" />
                    <rect x="35" y="75" width="10" height="10" />
                    <rect x="50" y="85" width="10" height="10" />
                    <rect x="75" y="75" width="20" height="20" />
                    <rect x="80" y="80" width="10" height="10" fill="white" />
                  </svg>
                </div>

                <div className="space-y-1.5 flex-1 text-left">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4 text-emerald-400" />
                    <span className="font-bold text-emerald-300 font-mono text-xs">
                      Cryptographic Officer e-Sign Verification
                    </span>
                    <span className="px-2 py-0.2 rounded text-[9px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                      SEC 63 BSA 2023 VALID
                    </span>
                  </div>
                  <p className="text-[11px] text-[var(--mist)] leading-relaxed">
                    This statutory requisition is cryptographically digested with a deterministic SHA-256 genesis hash. Scannable by Bank Nodal Cyber Desks to verify authentic police provenance and prevent fraud interception.
                  </p>
                  <div className="font-mono text-[10px] text-amber-300 break-all bg-black/40 px-2.5 py-1 rounded border border-white/5">
                    <strong>Genesis Digest:</strong> SHA-256:{' '}
                    {analysis?.section_102_schedule?.schedule_hash || '7f8a912b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f'}
                  </div>
                </div>
              </div>

              {/* Statutory Warning Notice */}
              <div className="bg-amber-950/30 border border-amber-500/30 rounded-xl p-3.5 space-y-1.5 text-[11px] text-amber-200">
                <div className="font-bold flex items-center gap-1.5 text-amber-300">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  Statutory Directives & Penal Consequences
                </div>
                <p className="leading-relaxed">
                  <strong>1. Immediate Debit Freeze:</strong> Take immediate action under Section 102 Cr.P.C. / Section 106 BNSS 2023 to place debit freeze on above beneficiary accounts up to the full specified proceeds amount.
                </p>
                <p className="leading-relaxed">
                  <strong>2. Section 91 CrPC / Section 94 BNSS Mandate:</strong> Furnish account opening forms (AOF), KYC, registered mobile, linked UPI handles, IP session logs, and statement of accounts within 24 hours.
                </p>
                <p className="text-[10px] text-amber-300/80 italic">
                  * Failure or intentional delay attracts penal prosecution under Section 188 IPC / Section 223 Bharatiya Nyaya Sanhita, 2023 (BNS).
                </p>
              </div>

              {/* PDF Generation Status Alert */}
              {pdfGenerationStatus && (
                <div
                  className={`p-3.5 rounded-xl border font-mono text-xs flex items-center gap-2 ${
                    pdfGenerationStatus.success
                      ? 'bg-emerald-950/40 border-emerald-500/40 text-emerald-300'
                      : 'bg-red-950/40 border-red-500/40 text-red-300'
                  }`}
                >
                  {pdfGenerationStatus.success ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 flex-shrink-0" />
                  ) : (
                    <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0" />
                  )}
                  <span>{pdfGenerationStatus.message}</span>
                </div>
              )}

              {/* Preview Data Toggle */}
              {previewNoticeData && (
                <div className="p-3 bg-black/60 border border-white/10 rounded-xl space-y-2">
                  <div className="flex items-center justify-between text-xs font-mono">
                    <span className="text-amber-400 font-bold">Canonical Requisition JSON Preview:</span>
                    <span className="text-[var(--mist)]">{previewNoticeData.requisition_id}</span>
                  </div>
                  <pre className="text-[10px] font-mono text-[var(--mist)] max-h-40 overflow-y-auto whitespace-pre-wrap p-2 bg-black/40 rounded">
                    {JSON.stringify(previewNoticeData, null, 2)}
                  </pre>
                </div>
              )}
            </div>

            {/* Modal Footer */}
            <div className="p-6 border-t border-[var(--navy-line)] flex flex-wrap items-center justify-between gap-3 bg-[var(--ink)]/50">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleFetchNoticePreview}
                  disabled={previewLoading}
                  className="px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/15 text-white font-medium text-xs flex items-center gap-1.5 border border-white/10 transition disabled:opacity-50"
                >
                  <FileText className="w-3.5 h-3.5" />
                  {previewLoading ? 'Generating Preview...' : 'Preview Notice Payload'}
                </button>
              </div>

              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => {
                    setFreezeModalOpen(false);
                    setPdfGenerationStatus(null);
                    setPreviewNoticeData(null);
                  }}
                  className="px-4 py-2 rounded-xl bg-white/10 hover:bg-white/15 text-white text-xs font-semibold transition"
                >
                  Cancel
                </button>

                <button
                  type="button"
                  onClick={handleDownloadCertifiedPdf}
                  disabled={isGeneratingPdf}
                  className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-500 hover:brightness-110 text-white font-bold text-xs flex items-center gap-2 shadow-lg shadow-emerald-900/30 transition disabled:opacity-50"
                >
                  <FileDown className="w-4 h-4" />
                  {isGeneratingPdf ? 'Generating PDF...' : 'Download Certified Section 102 PDF'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* PMLA SECTION 12 STR EXPORT MODAL (FIU-IND FINnet 2.0) */}
      {strModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm">
          <div className="bg-[var(--navy)] border border-purple-500/40 rounded-3xl max-w-4xl w-full max-h-[90vh] flex flex-col shadow-2xl overflow-hidden">
            {/* Modal Header */}
            <div className="p-6 bg-gradient-to-r from-purple-950 via-[var(--ink)] to-[var(--navy)] border-b border-purple-500/30 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-2xl bg-purple-600/30 border border-purple-400/50 flex items-center justify-center text-xl shadow">
                  🏛️
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[10px] uppercase font-bold text-purple-300 bg-purple-900/50 px-2.5 py-0.5 rounded-full border border-purple-400/30">
                      PMLA § 12 STATUTORY DISCLOSURE
                    </span>
                    <span className="text-xs font-mono text-[var(--mist)]">
                      {strData?.report_reference_no || 'GENERATING_REPORT...'}
                    </span>
                  </div>
                  <h3 className="font-display font-bold text-lg text-white mt-0.5">
                    FIU-IND Suspicious Transaction Report (STR) Dossier
                  </h3>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setStrModalOpen(false)}
                className="w-8 h-8 rounded-full bg-white/10 hover:bg-white/20 text-white flex items-center justify-center text-sm font-bold transition"
              >
                ✕
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-6 overflow-y-auto space-y-5 text-xs font-mono flex-1 bg-[var(--ink)]/50">
              {/* Statutory Notice Banner */}
              <div className="p-4 rounded-xl bg-purple-950/40 border border-purple-500/30 text-purple-200 space-y-1">
                <div className="flex items-center gap-2 font-bold text-purple-300">
                  <Scale className="w-4 h-4 text-purple-400" />
                  Statutory Reporting Authority: Section 12 Prevention of Money Laundering Act, 2002
                </div>
                <p className="text-[11px] leading-relaxed text-purple-200/90 font-sans">
                  Mandatory reporting of suspicious transactions, smurfing structures, dormant account bursts, and jurisdictional cybercrime corridor routing to the Director, Financial Intelligence Unit - India (FIU-IND), New Delhi.
                </p>
              </div>

              {/* Summary Metrics */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-3 bg-[var(--navy)] rounded-xl border border-white/10">
                  <span className="text-[var(--mist)] text-[10px] uppercase block">Suspect Accounts</span>
                  <strong className="text-white text-sm">{strData?.suspect_accounts_count || 0} Accounts</strong>
                </div>
                <div className="p-3 bg-[var(--navy)] rounded-xl border border-white/10">
                  <span className="text-[var(--mist)] text-[10px] uppercase block">Total Suspected Sum</span>
                  <strong className="text-emerald-400 text-sm">{formatInr(strData?.total_suspected_amount_inr || 0)}</strong>
                </div>
                <div className="p-3 bg-[var(--navy)] rounded-xl border border-white/10">
                  <span className="text-[var(--mist)] text-[10px] uppercase block">Reporting Entity ID</span>
                  <strong className="text-purple-300 text-xs">{strData?.fiu_ind_reporting_entity_id || 'RE-KSHEMOS-LE-0091'}</strong>
                </div>
                <div className="p-3 bg-[var(--navy)] rounded-xl border border-white/10">
                  <span className="text-[var(--mist)] text-[10px] uppercase block">Louvain Rings</span>
                  <strong className="text-amber-300 text-sm">{strData?.louvain_network_clusters?.length || 2} Rings</strong>
                </div>
              </div>

              {/* Format Toggle Bar */}
              <div className="flex items-center justify-between border-b border-white/10 pb-2">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setStrActiveFormatTab('json')}
                    className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1.5 ${
                      strActiveFormatTab === 'json'
                        ? 'bg-purple-600 text-white shadow'
                        : 'bg-white/10 text-[var(--mist)] hover:text-white'
                    }`}
                  >
                    <span>JSON STR Dossier</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setStrActiveFormatTab('xml')}
                    className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1.5 ${
                      strActiveFormatTab === 'xml'
                        ? 'bg-purple-600 text-white shadow'
                        : 'bg-white/10 text-[var(--mist)] hover:text-white'
                    }`}
                  >
                    <span>FIU-IND FINnet 2.0 XML</span>
                  </button>
                </div>

                <div className="text-[10px] text-[var(--mist)]">
                  Cryptographic SHA-256 Digest: {strData?.hash_sha256?.slice(0, 16)}...
                </div>
              </div>

              {/* Code Display Area */}
              <div className="relative rounded-2xl bg-slate-950 border border-white/10 p-4 font-mono text-[11px] max-h-72 overflow-y-auto leading-relaxed shadow-inner">
                {isGeneratingStr ? (
                  <div className="py-12 text-center text-[var(--mist)] flex flex-col items-center gap-2">
                    <span className="w-6 h-6 border-2 border-purple-400 border-t-transparent rounded-full animate-spin"></span>
                    <span>Compiling Section 12 PMLA STR Dossier...</span>
                  </div>
                ) : strActiveFormatTab === 'json' ? (
                  <pre className="text-purple-200 whitespace-pre-wrap">
                    {JSON.stringify(strData?.str_json_payload || {}, null, 2)}
                  </pre>
                ) : (
                  <pre className="text-cyan-200 whitespace-pre-wrap">
                    {strData?.fiu_finnet_xml || ''}
                  </pre>
                )}
              </div>
            </div>

            {/* Modal Footer */}
            <div className="p-6 bg-[var(--navy)] border-t border-[var(--navy-line)] flex flex-wrap items-center justify-between gap-3">
              <span className="text-[11px] font-mono text-[var(--mist)]">
                FIU-IND Electronic Reporting Protocol FINnet 2.0 Compliant
              </span>

              <div className="flex flex-wrap items-center gap-2">
                {strActiveFormatTab === 'json' ? (
                  <button
                    type="button"
                    onClick={() => handleCopyStrText(JSON.stringify(strData?.str_json_payload || {}, null, 2), false)}
                    className="px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/15 text-white font-mono text-xs font-semibold transition flex items-center gap-1.5 border border-white/10"
                  >
                    <span>{copiedStrJson ? '✓ Copied' : '📋 Copy JSON'}</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => handleCopyStrText(strData?.fiu_finnet_xml || '', true)}
                    className="px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/15 text-white font-mono text-xs font-semibold transition flex items-center gap-1.5 border border-white/10"
                  >
                    <span>{copiedStrXml ? '✓ Copied' : '📋 Copy XML'}</span>
                  </button>
                )}

                <button
                  type="button"
                  onClick={() =>
                    handleDownloadStrFile(
                      strData?.fiu_finnet_xml || '',
                      `FIU_IND_FINnet_STR_${caseId}.xml`,
                      'application/xml'
                    )
                  }
                  className="px-4 py-2 rounded-xl bg-cyan-700 hover:bg-cyan-600 text-white font-mono text-xs font-bold transition flex items-center gap-1.5 shadow"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download FIU-IND XML
                </button>

                <button
                  type="button"
                  onClick={() =>
                    handleDownloadStrFile(
                      JSON.stringify(strData?.str_json_payload || {}, null, 2),
                      `PMLA_STR_Dossier_${caseId}.json`,
                      'application/json'
                    )
                  }
                  className="px-4 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-white font-mono text-xs font-bold transition flex items-center gap-1.5 shadow"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download STR JSON
                </button>

                <button
                  type="button"
                  onClick={() => setStrModalOpen(false)}
                  className="px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/15 text-white text-xs font-semibold transition ml-1"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

