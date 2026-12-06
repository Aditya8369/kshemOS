/**
 * Background guard for detecting remote-access tool downloads and screen-sharing on banking tabs.
 */
const REMOTE_TOOL_KEYWORDS = ["anydesk", "teamviewer", "rustdesk", "ultraviewer", "ammyy"];
const BANKING_HOSTS = ["sbi.co.in", "onlinesbi.sbi", "hdfcbank.com", "icicibank.com", "axisbank.com", "paytm.com", "phonepe.com"];

export function isRemoteToolDownload(urlOrFilename = "") {
  const lower = String(urlOrFilename).toLowerCase();
  return REMOTE_TOOL_KEYWORDS.some((kw) => lower.includes(kw));
}

export function isSensitiveBankingTab(url = "") {
  const lower = String(url).toLowerCase();
  return BANKING_HOSTS.some((host) => lower.includes(host));
}
