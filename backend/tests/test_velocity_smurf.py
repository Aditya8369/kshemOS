"""Tests for UPI & IFSC velocity anomaly & mule-split pattern detector."""

from app.services.velocity_smurf_detector import analyze_velocity_splits


def test_rapid_multi_ifsc_fanout_detected_and_ranked():
    transfers = [
        {"timestamp": "2026-12-09T10:00:00Z", "dest_account": "mule-1@okaxis", "dest_ifsc": "UTIB0000101", "amount_inr": 25000},
        {"timestamp": "2026-12-09T10:01:30Z", "dest_account": "mule-2@okicici", "dest_ifsc": "ICIC0000202", "amount_inr": 60000},
        {"timestamp": "2026-12-09T10:03:00Z", "dest_account": "mule-3@sbi", "dest_ifsc": "SBIN0000303", "amount_inr": 15000},
    ]
    res = analyze_velocity_splits(source_account="victim@ybl", transfers=transfers)
    assert res["smurfing_detected"] is True
    assert res["risk_score"] == 100
    assert res["unique_ifsc_count"] == 3
    assert res["freeze_priority_queue"][0]["dest_account"] == "mule-2@okicici"


def test_single_transfer_not_flagged_as_smurfing():
    res = analyze_velocity_splits(
        source_account="victim@ybl",
        transfers=[
            {"timestamp": "2026-12-09T10:00:00Z", "dest_account": "shop@okaxis", "dest_ifsc": "UTIB0000101", "amount_inr": 1200}
        ],
    )
    assert res["smurfing_detected"] is False
    assert res["risk_score"] == 0


def test_micro_deposit_smurfing_burst_detected():
    from app.services.velocity_smurf_detector import detect_micro_deposit_smurfing

    inflows = [
        {"timestamp_iso": "2026-12-09T10:00:00Z", "amount": 10000},
        {"timestamp_iso": "2026-12-09T10:03:00Z", "amount": 12000},
        {"timestamp_iso": "2026-12-09T10:06:00Z", "amount": 8000},
        {"timestamp_iso": "2026-12-09T10:09:00Z", "amount": 15000},
        {"timestamp_iso": "2026-12-09T10:12:00Z", "amount": 5000},
    ]
    outflows = [
        {"timestamp_iso": "2026-12-09T10:14:00Z", "amount": 45000},
    ]
    res = detect_micro_deposit_smurfing(
        account_id="ACC-MULE-TEST",
        inflows=inflows,
        outflows=outflows,
    )
    assert res["smurfing_burst_detected"] is True
    assert res["inflow_count_15m"] == 5
    assert res["sweep_ratio"] == 0.9


def test_micro_deposit_smurfing_not_triggered_under_threshold():
    from app.services.velocity_smurf_detector import detect_micro_deposit_smurfing

    inflows = [
        {"timestamp_iso": "2026-12-09T10:00:00Z", "amount": 10000},
        {"timestamp_iso": "2026-12-09T10:05:00Z", "amount": 10000},
        {"timestamp_iso": "2026-12-09T10:10:00Z", "amount": 10000},
    ]
    outflows = [
        {"timestamp_iso": "2026-12-09T10:12:00Z", "amount": 25000},
    ]
    res = detect_micro_deposit_smurfing(
        account_id="ACC-NORMAL-TEST",
        inflows=inflows,
        outflows=outflows,
    )
    assert res["smurfing_burst_detected"] is False
    assert res["inflow_count_15m"] == 3
