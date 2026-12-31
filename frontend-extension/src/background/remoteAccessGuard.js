/**
 * Background guard for detecting remote-access tool downloads and screen-sharing on banking tabs.
 */
const REMOTE_TOOL_KEYWORDS = [
  "anydesk",
  "teamviewer",
  "rustdesk",
  "ultraviewer",
  "ammyy",
  "quicksupport",
  "supremo",
  "splashtop",
  "remotedesktop.google.com"
];

const INSTALLER_EXTENSIONS = [
  ".exe",
  ".msi",
  ".msix",
  ".apk",
  ".dmg",
  ".pkg",
  ".appimage",
  ".deb",
  ".rpm",
  ".bat",
  ".cmd",
  ".ps1",
  ".zip",
];

const BANKING_HOSTS = [
  "sbi.co.in",
  "onlinesbi.sbi",
  "hdfcbank.com",
  "icicibank.com",
  "axisbank.com",
  "kotak.com",
  "pnbindia.in",
  "bankofbaroda.in",
  "canarabank.com",
  "paytm.com",
  "phonepe.com",
  "bhimupi.org.in",
  "npci.org.in",
  "incometax.gov.in",
];

function safeDecode(value) {
  let decoded = String(value);
  for (let i = 0; i < 2; i += 1) {
    try {
      const next = decodeURIComponent(decoded);
      if (next === decoded) break;
      decoded = next;
    } catch {
      break;
    }
  }
  return decoded;
}

function normalizeCandidate(raw) {
  const decoded = safeDecode(raw).toLowerCase();
  const collapsed = decoded.replace(/[\s._-]+/g, "");
  return { decoded, collapsed };
}

function extractExtension(decoded) {
  const stripped = decoded.split(/[?#]/)[0].trim();
  const lastSegment = stripped.split(/[/\\]/).pop() || "";
  const dotIdx = lastSegment.lastIndexOf(".");
  if (dotIdx === -1 || dotIdx === lastSegment.length - 1) return null;
  const ext = lastSegment.slice(dotIdx);
  return /^\.[a-z0-9]{2,8}$/.test(ext) ? ext : null;
}

function matchRemoteTool(decoded, collapsed) {
  for (const kw of REMOTE_TOOL_KEYWORDS) {
    const compactKw = kw.replace(/[\s._-]+/g, "");
    if (decoded.includes(kw) || collapsed.includes(compactKw)) {
      return kw;
    }
  }
  return null;
}

export function inspectDownloadRisk(urlOrFilename = "", options = {}) {
  if (!urlOrFilename || typeof urlOrFilename !== "string") {
    return {
      suspicious: false,
      tool: null,
      extension: null,
      isInstaller: false,
      severity: "none",
      reasons: [],
    };
  }

  const { decoded, collapsed } = normalizeCandidate(urlOrFilename);
  const tool = matchRemoteTool(decoded, collapsed);
  const extension = extractExtension(decoded);
  const isInstaller = Boolean(extension && INSTALLER_EXTENSIONS.includes(extension));
  const reasons = [];

  if (tool) {
    reasons.push(`remote_tool_keyword:${tool}`);
  }
  if (isInstaller) {
    reasons.push(`installer_extension:${extension}`);
  }
  if (decoded !== urlOrFilename.toLowerCase()) {
    reasons.push("url_encoded_filename");
  }

  const isWebRemoteSession = tool === "remotedesktop.google.com";
  const strictInstaller = Boolean(options.requireInstaller);
  const suspicious = strictInstaller
    ? Boolean(tool && (isInstaller || isWebRemoteSession))
    : Boolean(tool);

  let severity = "none";
  if (suspicious) {
    severity = isInstaller || isWebRemoteSession ? "high" : "medium";
  }

  return {
    suspicious,
    tool,
    extension,
    isInstaller,
    severity,
    reasons,
  };
}

export function correlateDownloadWithActiveTabs(downloadInfo, tabUrls = []) {
  const base =
    typeof downloadInfo === "string"
      ? inspectDownloadRisk(downloadInfo)
      : downloadInfo && typeof downloadInfo === "object"
        ? downloadInfo
        : inspectDownloadRisk("");

  const activeBankingTabs = Array.isArray(tabUrls)
    ? tabUrls.filter((url) => isSensitiveBankingTab(url))
    : [];

  const hasActiveBankingTab = activeBankingTabs.length > 0;
  let severity = base.severity || "none";
  const reasons = Array.isArray(base.reasons) ? [...base.reasons] : [];

  if (base.suspicious && hasActiveBankingTab) {
    severity = base.isInstaller || base.tool === "remotedesktop.google.com" ? "critical" : "high";
    reasons.push("active_banking_tab_correlation");
  }

  return {
    ...base,
    severity,
    hasActiveBankingTab,
    matchedBankingTabs: activeBankingTabs,
    reasons,
  };
}

export function isRemoteToolDownload(urlOrFilename = "") {
  if (!urlOrFilename) return false;
  return inspectDownloadRisk(String(urlOrFilename)).suspicious;
}

export function isSensitiveBankingTab(url = "") {
  if (!url) return false;
  try {
    const parsed = new URL(String(url));
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return false;
    const host = parsed.hostname.toLowerCase();
    return BANKING_HOSTS.some((bankHost) => host === bankHost || host.endsWith(`.${bankHost}`));
  } catch {
    return false;
  }
}
