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
const BANKING_HOSTS = ["sbi.co.in", "onlinesbi.sbi", "hdfcbank.com", "icicibank.com", "axisbank.com", "paytm.com", "phonepe.com"];

export function isRemoteToolDownload(urlOrFilename = "") {
  if (!urlOrFilename) return false;
  const lower = String(urlOrFilename).toLowerCase();
  return REMOTE_TOOL_KEYWORDS.some((kw) => lower.includes(kw));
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
