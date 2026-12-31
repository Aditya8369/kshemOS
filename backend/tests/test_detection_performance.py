from app.services.detection_performance import DetectionPerformanceMonitor


def test_records_latency_and_throughput():
    monitor = DetectionPerformanceMonitor(window_seconds=10)

    metrics = monitor.record("scam_detection", 100, timestamp=100)
    monitor.record("scam_detection", 200, timestamp=101)

    assert metrics["observations"] == 1

    current = monitor.get_metrics("scam_detection", timestamp=101)[0]
    assert current["observations"] == 2
    assert current["average_latency_ms"] == 150
    assert current["failure_rate"] == 0


def test_detects_high_latency():
    monitor = DetectionPerformanceMonitor(latency_threshold_ms=500)

    monitor.record("voice_detection", 800, timestamp=100)

    alerts = monitor.list_alerts()
    assert len(alerts) == 1
    assert alerts[0]["type"] == "high_latency"


def test_deduplicates_repeated_alerts():
    monitor = DetectionPerformanceMonitor(latency_threshold_ms=100)

    monitor.record("scam_detection", 200, timestamp=100)
    monitor.record("scam_detection", 300, timestamp=101)

    alerts = monitor.list_alerts()
    assert len(alerts) == 1
    assert alerts[0]["occurrences"] == 2


def test_detects_repeated_failures():
    monitor = DetectionPerformanceMonitor(failure_rate_threshold=0.5)

    monitor.record("threat_pipeline", 100, success=False, timestamp=100)
    monitor.record("threat_pipeline", 100, success=False, timestamp=101)

    alerts = monitor.list_alerts()
    assert any(a["type"] == "high_failure_rate" for a in alerts)


def test_acknowledges_alert():
    monitor = DetectionPerformanceMonitor(latency_threshold_ms=100)

    monitor.record("scam_detection", 500, timestamp=100)
    alert = monitor.list_alerts()[0]

    result = monitor.acknowledge_alert(alert["id"])

    assert result["status"] == "acknowledged"
    assert monitor.list_alerts(status="open") == []


def test_rejects_invalid_duration():
    monitor = DetectionPerformanceMonitor()

    try:
        monitor.record("scam_detection", -1)
        assert False, "Expected ValueError"
    except ValueError:
        pass


def test_does_not_store_request_payload():
    monitor = DetectionPerformanceMonitor()

    monitor.record("scam_detection", 50)

    metrics = monitor.get_metrics()[0]
    assert "payload" not in metrics
    assert "transcript" not in metrics
from app.services.detection_performance import DetectionPerformanceMonitor


def test_detects_adaptive_latency_spike_with_evidence():
    monitor = DetectionPerformanceMonitor(min_baseline_observations=5)

    for timestamp in range(5):
        monitor.record("module_a", 100, timestamp=timestamp)

    monitor.record("module_a", 300, timestamp=6)

    alert = next(
        a for a in monitor.list_alerts()
        if a["type"] == "baseline_latency_spike"
    )
    assert alert["evidence"]["observed_latency_ms"] == 300
    assert alert["evidence"]["baseline_average_ms"] == 100
    assert alert["evidence"]["historical_samples"] == 5


def test_detects_adaptive_latency_drop():
    monitor = DetectionPerformanceMonitor(min_baseline_observations=5)

    for timestamp in range(5):
        monitor.record("module_b", 400, timestamp=timestamp)

    monitor.record("module_b", 50, timestamp=6)

    assert any(
        a["type"] == "baseline_latency_drop"
        for a in monitor.list_alerts()
    )


def test_does_not_detect_anomaly_without_enough_history():
    monitor = DetectionPerformanceMonitor(min_baseline_observations=5)

    monitor.record("module_c", 100, timestamp=1)
    monitor.record("module_c", 500, timestamp=2)

    assert not any(
        a["type"].startswith("baseline_latency")
        for a in monitor.list_alerts()
    )


def test_sensitivity_is_configurable():
    monitor = DetectionPerformanceMonitor()
    monitor.configure(sensitivity=4.0)

    assert monitor.sensitivity == 4.0
