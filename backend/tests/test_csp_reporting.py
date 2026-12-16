import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.routers.csp_reporting import _strip_query


def test_strip_query_removes_sensitive_params():
    assert _strip_query("https://kshemos.example/callback?token=secret&otp=1234") == "https://kshemos.example/callback"
    assert _strip_query("") == ""
