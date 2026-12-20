"""External threat-intelligence integrations (Google Safe Browsing, VirusTotal)."""

from __future__ import annotations

import base64
import json
import os
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass, field


def _timeout_seconds() -> float:
    raw = os.getenv("URL_CHECK_EXTERNAL_TIMEOUT_SECONDS", "4.0").strip()
    try:
        value = float(raw)
        return max(0.5, min(value, 15.0))
    except ValueError:
        return 4.0


@dataclass(frozen=True)
class ProviderReputationResult:
    provider: str
    display_name: str
    configured: bool
    queried: bool
    status: str  # "clean" | "malicious" | "suspicious" | "not_configured" | "quota_exceeded" | "timeout" | "error"
    threat_types: list[str] = field(default_factory=list)
    malicious_count: int = 0
    suspicious_count: int = 0
    summary: str = ""


def query_google_safe_browsing(url: str) -> ProviderReputationResult:
    """Query Google Safe Browsing API v4 threatMatches:find if configured."""
    api_key = os.getenv("GOOGLE_SAFE_BROWSING_API_KEY", "").strip()
    if not api_key:
        return ProviderReputationResult(
            provider="google_safe_browsing",
            display_name="Google Safe Browsing",
            configured=False,
            queried=False,
            status="not_configured",
            summary="Google Safe Browsing API key is not configured.",
        )

    endpoint = f"https://safebrowsing.googleapis.com/v4/threatMatches:find?key={api_key}"
    payload = json.dumps(
        {
            "client": {"clientId": "kshemos", "clientVersion": "1.0.0"},
            "threatInfo": {
                "threatTypes": [
                    "MALWARE",
                    "SOCIAL_ENGINEERING",
                    "UNWANTED_SOFTWARE",
                    "POTENTIALLY_HARMFUL_APPLICATION",
                ],
                "platformTypes": ["ANY_PLATFORM"],
                "threatEntryTypes": ["URL"],
                "threatEntries": [{"url": url}],
            },
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=_timeout_seconds()) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            return ProviderReputationResult(
                provider="google_safe_browsing",
                display_name="Google Safe Browsing",
                configured=True,
                queried=False,
                status="quota_exceeded",
                summary="Google Safe Browsing API quota exceeded.",
            )
        return ProviderReputationResult(
            provider="google_safe_browsing",
            display_name="Google Safe Browsing",
            configured=True,
            queried=False,
            status="error",
            summary=f"Google Safe Browsing returned HTTP {exc.code}.",
        )
    except (TimeoutError, socket.timeout) as exc:
        return ProviderReputationResult(
            provider="google_safe_browsing",
            display_name="Google Safe Browsing",
            configured=True,
            queried=False,
            status="timeout",
            summary=f"Google Safe Browsing request timed out: {exc}",
        )
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            return ProviderReputationResult(
                provider="google_safe_browsing",
                display_name="Google Safe Browsing",
                configured=True,
                queried=False,
                status="timeout",
                summary="Google Safe Browsing request timed out.",
            )
        return ProviderReputationResult(
            provider="google_safe_browsing",
            display_name="Google Safe Browsing",
            configured=True,
            queried=False,
            status="error",
            summary="Google Safe Browsing service unreachable.",
        )
    except (ValueError, json.JSONDecodeError):
        return ProviderReputationResult(
            provider="google_safe_browsing",
            display_name="Google Safe Browsing",
            configured=True,
            queried=False,
            status="error",
            summary="Google Safe Browsing returned an invalid response.",
        )

    matches = data.get("matches") or []
    if matches:
        threat_types = sorted(
            {str(m.get("threatType")) for m in matches if m.get("threatType")}
        )
        return ProviderReputationResult(
            provider="google_safe_browsing",
            display_name="Google Safe Browsing",
            configured=True,
            queried=True,
            status="malicious",
            threat_types=threat_types,
            malicious_count=len(matches),
            summary=f"Flagged by Google Safe Browsing ({', '.join(threat_types) or 'threat match'}).",
        )

    return ProviderReputationResult(
        provider="google_safe_browsing",
        display_name="Google Safe Browsing",
        configured=True,
        queried=True,
        status="clean",
        summary="No active threat matches reported by Google Safe Browsing.",
    )


def query_virustotal(url: str) -> ProviderReputationResult:
    """Query VirusTotal API v3 URL report if configured."""
    api_key = os.getenv("VIRUSTOTAL_API_KEY", "").strip()
    if not api_key:
        return ProviderReputationResult(
            provider="virustotal",
            display_name="VirusTotal",
            configured=False,
            queried=False,
            status="not_configured",
            summary="VirusTotal API key is not configured.",
        )

    url_id = base64.urlsafe_b64encode(url.encode("utf-8")).decode("ascii").rstrip("=")
    endpoint = f"https://www.virustotal.com/api/v3/urls/{url_id}"
    req = urllib.request.Request(
        endpoint,
        method="GET",
        headers={"x-apikey": api_key, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=_timeout_seconds()) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return ProviderReputationResult(
                provider="virustotal",
                display_name="VirusTotal",
                configured=True,
                queried=True,
                status="clean",
                summary="URL has no prior threat report in VirusTotal.",
            )
        if exc.code == 429:
            return ProviderReputationResult(
                provider="virustotal",
                display_name="VirusTotal",
                configured=True,
                queried=False,
                status="quota_exceeded",
                summary="VirusTotal API quota exceeded.",
            )
        return ProviderReputationResult(
            provider="virustotal",
            display_name="VirusTotal",
            configured=True,
            queried=False,
            status="error",
            summary=f"VirusTotal returned HTTP {exc.code}.",
        )
    except (TimeoutError, socket.timeout):
        return ProviderReputationResult(
            provider="virustotal",
            display_name="VirusTotal",
            configured=True,
            queried=False,
            status="timeout",
            summary="VirusTotal request timed out.",
        )
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            return ProviderReputationResult(
                provider="virustotal",
                display_name="VirusTotal",
                configured=True,
                queried=False,
                status="timeout",
                summary="VirusTotal request timed out.",
            )
        return ProviderReputationResult(
            provider="virustotal",
            display_name="VirusTotal",
            configured=True,
            queried=False,
            status="error",
            summary="VirusTotal service unreachable.",
        )
    except (ValueError, json.JSONDecodeError):
        return ProviderReputationResult(
            provider="virustotal",
            display_name="VirusTotal",
            configured=True,
            queried=False,
            status="error",
            summary="VirusTotal returned an invalid response.",
        )

    stats = (
        data.get("data", {})
        .get("attributes", {})
        .get("last_analysis_stats", {})
    )
    malicious = int(stats.get("malicious", 0) or 0)
    suspicious = int(stats.get("suspicious", 0) or 0)

    if malicious > 0:
        return ProviderReputationResult(
            provider="virustotal",
            display_name="VirusTotal",
            configured=True,
            queried=True,
            status="malicious",
            malicious_count=malicious,
            suspicious_count=suspicious,
            summary=f"Flagged by {malicious} security vendor(s) on VirusTotal.",
        )
    if suspicious > 0:
        return ProviderReputationResult(
            provider="virustotal",
            display_name="VirusTotal",
            configured=True,
            queried=True,
            status="suspicious",
            malicious_count=malicious,
            suspicious_count=suspicious,
            summary=f"Marked suspicious by {suspicious} security vendor(s) on VirusTotal.",
        )

    return ProviderReputationResult(
        provider="virustotal",
        display_name="VirusTotal",
        configured=True,
        queried=True,
        status="clean",
        summary="No security vendors flagged this URL on VirusTotal.",
    )


def gather_reputation_intelligence(url: str) -> dict[str, ProviderReputationResult]:
    """Query all supported external threat-intelligence providers."""
    return {
        "google_safe_browsing": query_google_safe_browsing(url),
        "virustotal": query_virustotal(url),
    }
