"""SSRF-safe URL validation, DNS resolution checks, redirect chain inspection, and TLS verification."""

from __future__ import annotations

import http.client
import ipaddress
import os
import socket
import ssl
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

_ALLOWED_SCHEMES = {"http", "https"}
_REDIRECT_STATUS_CODES = {301, 302, 303, 307, 308}
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")
_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata",
    "metadata.google.internal",
    "metadata.goog",
    "169.254.169.254",
}
_BLOCKED_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".localdomain",
    ".corp",
    ".home",
    ".lan",
)


class UrlValidationError(ValueError):
    """Raised when a submitted URL is malformed or uses an unsupported protocol."""


class SSRFBlockedError(ValueError):
    """Raised when a target hostname or resolved IP violates SSRF policy."""


@dataclass(frozen=True)
class RedirectHop:
    url: str
    domain: str
    status_code: int
    cross_domain: bool
    protocol_downgrade: bool


@dataclass(frozen=True)
class TlsInfo:
    checked: bool
    valid: bool | None = None
    issuer: str | None = None
    expires_at: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class RedirectInspectionResult:
    probe_status: str  # "completed" | "disabled" | "ssrf_blocked" | "unavailable"
    ssrf_blocked: bool = False
    ssrf_reason: str | None = None
    hops: list[RedirectHop] = field(default_factory=list)
    final_url: str | None = None
    final_domain: str | None = None
    has_cross_domain_redirect: bool = False
    has_protocol_downgrade: bool = False
    exceeded_max_hops: bool = False
    tls: TlsInfo = field(default_factory=lambda: TlsInfo(checked=False))
    error: str | None = None


def validate_url_syntax(raw_url: str) -> tuple[str, str, int]:
    """Validate URL syntax and protocol; return (normalized_url, hostname, port)."""
    if not isinstance(raw_url, str):
        raise UrlValidationError("URL must be a string.")
    cleaned = raw_url.strip()
    if not cleaned:
        raise UrlValidationError("Please enter a URL to analyze.")
    if len(cleaned) > 2048:
        raise UrlValidationError("URL exceeds maximum allowed length of 2048 characters.")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise UrlValidationError("URL contains invalid control characters.")
    if any(ch.isspace() for ch in cleaned):
        raise UrlValidationError("URL must not contain whitespace.")

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if not scheme:
        raise UrlValidationError("URL must include http:// or https:// protocol.")
    if scheme not in _ALLOWED_SCHEMES:
        raise UrlValidationError(
            f"Unsupported URL protocol '{scheme}:'. Only http:// and https:// are supported."
        )

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise UrlValidationError("URL is missing a valid hostname.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise UrlValidationError("URL contains an invalid port number.") from exc

    resolved_port = port or (443 if scheme == "https" else 80)
    if not (1 <= resolved_port <= 65535):
        raise UrlValidationError("URL port must be between 1 and 65535.")

    # Reject non-IP hostnames that have no dot and are not localhost (e.g. "https://invalid")
    try:
        ipaddress.ip_address(hostname)
        is_ip = True
    except ValueError:
        is_ip = False

    if not is_ip and "." not in hostname and hostname != "localhost":
        raise UrlValidationError("URL hostname must be a valid domain name or IP address.")

    return cleaned, hostname, resolved_port


def is_blocked_ip(ip_str: str) -> tuple[bool, str | None]:
    """Return (True, reason) if an IP address belongs to a private/internal/metadata range."""
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return True, "Invalid IP address format."

    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped

    if ip_obj.is_loopback:
        return True, "Loopback addresses are blocked."
    if ip_obj.is_link_local:
        return True, "Link-local and cloud metadata addresses are blocked."
    if ip_obj.is_private:
        return True, "Private network IP ranges are blocked."
    if ip_obj.is_multicast:
        return True, "Multicast addresses are blocked."
    if ip_obj.is_reserved:
        return True, "Reserved IP addresses are blocked."
    if ip_obj.is_unspecified:
        return True, "Unspecified IP addresses are blocked."
    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _CGNAT_NETWORK:
        return True, "Shared carrier-grade NAT IP range is blocked."
    return False, None


def is_blocked_hostname(hostname: str) -> tuple[bool, str | None]:
    """Return (True, reason) if a hostname is localhost or an internal/metadata domain."""
    host = hostname.strip().lower().rstrip(".")
    if not host:
        return True, "Empty hostname is blocked."
    if host in _BLOCKED_HOSTNAMES:
        return True, f"Internal or metadata hostname '{host}' is blocked."
    if any(host.endswith(suffix) for suffix in _BLOCKED_HOST_SUFFIXES):
        return True, f"Internal domain suffix for '{host}' is blocked."

    try:
        ipaddress.ip_address(host)
        return is_blocked_ip(host)
    except ValueError:
        pass

    if "." not in host:
        return True, "Single-label internal hostnames are blocked."
    return False, None


def resolve_and_validate_host(hostname: str, port: int) -> list[str]:
    """Resolve DNS for hostname and ensure every returned IP is public and routable."""
    blocked_host, host_reason = is_blocked_hostname(hostname)
    if blocked_host:
        raise SSRFBlockedError(host_reason or "Hostname blocked by SSRF policy.")

    try:
        ipaddress.ip_address(hostname)
        blocked_ip, ip_reason = is_blocked_ip(hostname)
        if blocked_ip:
            raise SSRFBlockedError(ip_reason or "IP blocked by SSRF policy.")
        return [hostname]
    except ValueError:
        pass

    try:
        addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise OSError(f"DNS resolution failed for {hostname}: {exc}") from exc

    resolved_ips: list[str] = []
    for info in addr_infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        ip_str = str(sockaddr[0]).split("%")[0]
        blocked_ip, ip_reason = is_blocked_ip(ip_str)
        if blocked_ip:
            raise SSRFBlockedError(
                f"DNS for '{hostname}' resolved to blocked IP '{ip_str}': {ip_reason}"
            )
        if ip_str not in resolved_ips:
            resolved_ips.append(ip_str)

    if not resolved_ips:
        raise OSError(f"No usable IP addresses resolved for {hostname}.")
    return resolved_ips


def _connect_pinned(
    ip_addr: str,
    hostname: str,
    port: int,
    scheme: str,
    timeout: float,
) -> tuple[http.client.HTTPConnection, TlsInfo]:
    """Connect directly to a pre-validated IP address to prevent DNS rebinding."""
    tls_info = TlsInfo(checked=(scheme == "https"))
    sock = socket.create_connection((ip_addr, port), timeout=timeout)
    if scheme == "https":
        context = ssl.create_default_context()
        try:
            tls_sock = context.wrap_socket(sock, server_hostname=hostname)
        except ssl.SSLError as exc:
            sock.close()
            raise ssl.SSLError(f"TLS verification failed: {exc}") from exc
        cert = tls_sock.getpeercert() or {}
        issuer_parts = []
        for rdn in cert.get("issuer", ()):
            for key, val in rdn:
                if key in {"organizationName", "commonName"}:
                    issuer_parts.append(val)
        expires_at = cert.get("notAfter")
        tls_info = TlsInfo(
            checked=True,
            valid=True,
            issuer=", ".join(issuer_parts) if issuer_parts else None,
            expires_at=str(expires_at) if expires_at else None,
        )
        conn = http.client.HTTPSConnection(hostname, port=port, timeout=timeout)
        conn.sock = tls_sock
        return conn, tls_info

    conn = http.client.HTTPConnection(hostname, port=port, timeout=timeout)
    conn.sock = sock
    return conn, tls_info


def inspect_redirects_and_tls(
    url: str,
    *,
    max_hops: int = 5,
    timeout: float = 3.0,
    max_bytes: int = 4096,
) -> RedirectInspectionResult:
    """Safely inspect HTTP/HTTPS redirect chains and TLS certificates without executing content."""
    live_probe = os.getenv("URL_CHECK_LIVE_PROBE", "1").strip().lower()
    if live_probe in {"0", "false", "no", "off"}:
        return RedirectInspectionResult(probe_status="disabled")

    current_url = url
    hops: list[RedirectHop] = []
    initial_parsed = urlparse(url)
    initial_domain = (initial_parsed.hostname or "").lower()
    initial_scheme = (initial_parsed.scheme or "").lower()
    latest_tls = TlsInfo(checked=False)
    has_cross_domain = False
    has_downgrade = False

    for hop_index in range(max_hops + 1):
        try:
            validated_url, hostname, port = validate_url_syntax(current_url)
            resolved_ips = resolve_and_validate_host(hostname, port)
        except SSRFBlockedError as exc:
            return RedirectInspectionResult(
                probe_status="ssrf_blocked",
                ssrf_blocked=True,
                ssrf_reason=str(exc),
                hops=hops,
                final_url=current_url,
                final_domain=urlparse(current_url).hostname,
                has_cross_domain_redirect=has_cross_domain,
                has_protocol_downgrade=has_downgrade,
                tls=latest_tls,
                error=str(exc),
            )
        except UrlValidationError as exc:
            return RedirectInspectionResult(
                probe_status="ssrf_blocked",
                ssrf_blocked=True,
                ssrf_reason=str(exc),
                hops=hops,
                final_url=current_url,
                final_domain=urlparse(current_url).hostname,
                has_cross_domain_redirect=has_cross_domain,
                has_protocol_downgrade=has_downgrade,
                tls=latest_tls,
                error=str(exc),
            )
        except OSError as exc:
            return RedirectInspectionResult(
                probe_status="unavailable",
                hops=hops,
                final_url=current_url,
                final_domain=urlparse(current_url).hostname,
                has_cross_domain_redirect=has_cross_domain,
                has_protocol_downgrade=has_downgrade,
                tls=latest_tls,
                error=str(exc),
            )

        parsed = urlparse(validated_url)
        scheme = (parsed.scheme or "").lower()
        target_path = parsed.path or "/"
        if parsed.query:
            target_path = f"{target_path}?{parsed.query}"

        conn: http.client.HTTPConnection | None = None
        try:
            conn, tls_info = _connect_pinned(
                resolved_ips[0], hostname, port, scheme, timeout
            )
            if hop_index == 0 or scheme == "https":
                latest_tls = tls_info

            conn.request(
                "HEAD",
                target_path,
                headers={
                    "Host": parsed.netloc,
                    "User-Agent": "KshemOS-URLChecker/1.0",
                    "Accept": "*/*",
                    "Connection": "close",
                },
            )
            resp = conn.getresponse()
            # Read bounded bytes (normally 0 for HEAD) and close immediately.
            resp.read(max_bytes)
            status_code = int(resp.status)
            location = resp.getheader("Location")
        except ssl.SSLError as exc:
            latest_tls = TlsInfo(checked=True, valid=False, error=str(exc))
            return RedirectInspectionResult(
                probe_status="completed",
                hops=hops,
                final_url=validated_url,
                final_domain=hostname,
                has_cross_domain_redirect=has_cross_domain,
                has_protocol_downgrade=has_downgrade,
                tls=latest_tls,
                error=str(exc),
            )
        except (OSError, http.client.HTTPException, TimeoutError) as exc:
            return RedirectInspectionResult(
                probe_status="unavailable",
                hops=hops,
                final_url=validated_url,
                final_domain=hostname,
                has_cross_domain_redirect=has_cross_domain,
                has_protocol_downgrade=has_downgrade,
                tls=latest_tls,
                error=str(exc),
            )
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

        cross_domain = hostname != initial_domain
        downgrade = initial_scheme == "https" and scheme == "http"
        has_cross_domain = has_cross_domain or cross_domain
        has_downgrade = has_downgrade or downgrade

        hops.append(
            RedirectHop(
                url=validated_url,
                domain=hostname,
                status_code=status_code,
                cross_domain=cross_domain,
                protocol_downgrade=downgrade,
            )
        )

        if status_code in _REDIRECT_STATUS_CODES and location:
            if hop_index >= max_hops:
                return RedirectInspectionResult(
                    probe_status="completed",
                    hops=hops,
                    final_url=validated_url,
                    final_domain=hostname,
                    has_cross_domain_redirect=has_cross_domain,
                    has_protocol_downgrade=has_downgrade,
                    exceeded_max_hops=True,
                    tls=latest_tls,
                )
            current_url = urljoin(validated_url, location.strip())
            continue

        return RedirectInspectionResult(
            probe_status="completed",
            hops=hops,
            final_url=validated_url,
            final_domain=hostname,
            has_cross_domain_redirect=has_cross_domain,
            has_protocol_downgrade=has_downgrade,
            tls=latest_tls,
        )

    return RedirectInspectionResult(
        probe_status="completed",
        hops=hops,
        final_url=current_url,
        final_domain=urlparse(current_url).hostname,
        has_cross_domain_redirect=has_cross_domain,
        has_protocol_downgrade=has_downgrade,
        exceeded_max_hops=True,
        tls=latest_tls,
    )
