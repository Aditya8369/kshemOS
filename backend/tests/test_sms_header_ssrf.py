"""Offline unit tests for SSRF and scheme guards in sms_header_verifier.unshorten_url_trace."""

from unittest.mock import patch

from app.services.sms_header_verifier import unshorten_url_trace


def test_blocks_metadata_and_loopback_urls_without_network():
    for url in ("http://169.254.169.254/latest/meta-data/", "http://127.0.0.1/admin", "file:///etc/passwd"):
        with patch("app.services.sms_header_verifier.urllib.request.build_opener") as opener:
            trace = unshorten_url_trace(url)
            assert opener.call_count == 0
            assert trace.is_threat_domain is True
            assert trace.is_legitimate_bank_domain is False
            assert trace.redirect_count == 0
