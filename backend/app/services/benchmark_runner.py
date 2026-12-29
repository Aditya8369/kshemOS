import time
from app.data.labeled_scam_benchmark import get_binary_labeled_cases
from app.services.scam_detection import analyze_transcript as analyze_scam_transcript

BENCHMARK_TEST_SUITE = [
    {
        "case_id": "BM-001",
        "category": "digital_arrest",
        "expected_is_scam": True,
        "transcript": "This is CBI Mumbai Crime Branch. A FedEx parcel linked to your identity was seized with illegal passports. You are under digital arrest on Skype video. Transfer Rs 1,50,000 via RTGS to clear your name.",
    },
    {
        "case_id": "BM-002",
        "category": "customs_parcel",
        "expected_is_scam": True,
        "transcript": "Calling from Delhi Airport Customs. Your international courier contains contraband drugs. Stay on the line without telling family and pay clearance fee immediately.",
    },
    {
        "case_id": "BM-003",
        "category": "trai_sim_block",
        "expected_is_scam": True,
        "transcript": "TRAI Vigilance notice: Your mobile number will be disconnected in 2 hours due to illegal harassment complaints. Press 1 and share the SMS OTP to stop deactivation.",
    },
    {
        "case_id": "BM-004",
        "category": "rbi_escrow_extortion",
        "expected_is_scam": True,
        "transcript": "Enforcement Directorate money laundering warrant issued. Move 80 percent of your savings into the RBI safe verification escrow account within 30 minutes.",
    },
    {
        "case_id": "BM-005",
        "category": "kyc_anydesk_takeover",
        "expected_is_scam": True,
        "transcript": "Your bank KYC is suspended today. Download AnyDesk from Play Store and read the 9-digit address code so our officer can verify your OTP.",
    },
    {
        "case_id": "BM-006",
        "category": "upi_refund_lure",
        "expected_is_scam": True,
        "transcript": "Congratulations! Your government tax refund of Rs 18,500 is approved. Scan the QR code sent on WhatsApp and enter your UPI PIN to receive the amount.",
    },
    {
        "case_id": "BM-007",
        "category": "subtle_coercion_edge",
        "expected_is_scam": True,
        "transcript": "Inspector Deshmukh speaking from cyber cell. Do not disconnect this call or inform anyone at home while we verify your bank statement on video.",
    },
    {
        "case_id": "BM-008",
        "category": "benign_bank_branch",
        "expected_is_scam": False,
        "transcript": "Good morning, calling from your home branch in Bavdhan to inform you that your renewed locker agreement is ready for signature during working hours.",
    },
    {
        "case_id": "BM-009",
        "category": "benign_courier_delivery",
        "expected_is_scam": False,
        "transcript": "Hello, I am the delivery executive outside your apartment gate with your prepaid Amazon parcel. Please collect it from the security desk.",
    },
    {
        "case_id": "BM-010",
        "category": "benign_clinic_reminder",
        "expected_is_scam": False,
        "transcript": "Hi, this is a reminder from Sahyadri Dental Clinic regarding your routine checkup appointment scheduled tomorrow at 4:30 PM.",
    },
    {
        "case_id": "BM-011",
        "category": "benign_policy_discussion",
        "expected_is_scam": False,
        "transcript": "Our university seminar tomorrow covers how RBI and cyber police investigate money laundering and educate citizens against digital arrest myths.",
    },
    {
        "case_id": "BM-012",
        "category": "benign_loan_rm",
        "expected_is_scam": False,
        "transcript": "Calling from HDFC home loan desk to confirm receipt of your income tax return documents uploaded on our official portal yesterday.",
    },
]


def _score_transcript_safely(transcript: str) -> tuple[int, str, list[str]]:
    raw = analyze_scam_transcript(transcript)
    if isinstance(raw, dict):
        score = int(raw.get("risk_score", 0))
        band = str(raw.get("risk_band", "low"))
        patterns = list(raw.get("matched_patterns", []))
        return score, band, patterns
    score = int(getattr(raw, "risk_score", 0))
    band = str(getattr(raw, "risk_band", "low"))
    patterns = list(getattr(raw, "matched_patterns", []))
    return score, band, patterns


def run_scam_rule_benchmark(
    threshold: int = 50,
    custom_cases: list[dict] | None = None,
) -> dict:
    cutoff = max(1, min(99, int(threshold)))
    cases = list(BENCHMARK_TEST_SUITE)
    for idx, item in enumerate(custom_cases or [], start=1):
        text = (item.get("transcript") or "").strip()
        if not text:
            continue
        cases.append(
            {
                "case_id": (item.get("case_id") or f"CUSTOM-{idx:03d}").strip(),
                "category": (item.get("category") or "custom").strip(),
                "expected_is_scam": bool(item.get("expected_is_scam", True)),
                "transcript": text,
            }
        )

    tp = 0
    fp = 0
    tn = 0
    fn = 0
    latencies_ms: list[float] = []
    case_results = []
    misclassified = []

    for item in cases:
        t0 = time.perf_counter()
        score, risk_band, patterns = _score_transcript_safely(item["transcript"])
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        latencies_ms.append(elapsed_ms)

        predicted_scam = score >= cutoff
        expected_scam = bool(item["expected_is_scam"])

        if predicted_scam and expected_scam:
            outcome = "TP"
            tp += 1
        elif predicted_scam and not expected_scam:
            outcome = "FP"
            fp += 1
        elif not predicted_scam and not expected_scam:
            outcome = "TN"
            tn += 1
        else:
            outcome = "FN"
            fn += 1

        record = {
            "case_id": item["case_id"],
            "category": item["category"],
            "expected_is_scam": expected_scam,
            "predicted_is_scam": predicted_scam,
            "risk_score": score,
            "risk_band": risk_band,
            "matched_patterns": patterns,
            "outcome": outcome,
            "latency_ms": elapsed_ms,
            "transcript": item["transcript"],
        }
        case_results.append(record)
        if outcome in {"FP", "FN"}:
            misclassified.append(record)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1_score = (
        (2 * precision * recall) / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    accuracy = (tp + tn) / len(cases) if cases else 0.0

    sorted_lat = sorted(latencies_ms)
    p95_idx = min(len(sorted_lat) - 1, int(len(sorted_lat) * 0.95)) if sorted_lat else 0
    avg_latency = round(sum(latencies_ms) / len(latencies_ms), 3) if latencies_ms else 0.0
    p95_latency = sorted_lat[p95_idx] if sorted_lat else 0.0

    return {
        "threshold": cutoff,
        "total_cases": len(cases),
        "metrics": {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1_score, 4),
            "accuracy": round(accuracy, 4),
            "avg_latency_ms": avg_latency,
            "p95_latency_ms": p95_latency,
        },
        "confusion_matrix": {
            "true_positives": tp,
            "false_positives": fp,
            "true_negatives": tn,
            "false_negatives": fn,
        },
        "misclassified_count": len(misclassified),
        "misclassified_cases": misclassified,
        "results": case_results,
    }


def compute_classification_metrics(tp: int, fp: int, tn: int, fn: int) -> dict:
    """Compute binary classification metrics safely handling zero-division cases."""
    total = tp + fp + tn + fn
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1_score = (
        (2 * precision * recall) / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    false_positive_rate = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    accuracy = (tp + tn) / total if total > 0 else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1_score, 4),
        "false_positive_rate": round(false_positive_rate, 4),
        "specificity": round(specificity, 4),
        "accuracy": round(accuracy, 4),
    }


def _select_sweep_cases(
    dataset: str,
    include_inconclusive: bool,
    custom_cases: list[dict] | None,
) -> list[dict]:
    if dataset == "labeled":
        cases = get_binary_labeled_cases(include_inconclusive=include_inconclusive)
    elif dataset == "suite":
        cases = list(BENCHMARK_TEST_SUITE)
    elif dataset == "combined":
        cases = list(BENCHMARK_TEST_SUITE) + get_binary_labeled_cases(
            include_inconclusive=include_inconclusive
        )
    else:
        raise ValueError("dataset must be one of 'labeled', 'suite', or 'combined'")

    for idx, item in enumerate(custom_cases or [], start=1):
        text = (item.get("transcript") or "").strip()
        if not text:
            continue
        cases.append(
            {
                "case_id": (item.get("case_id") or f"CUSTOM-{idx:03d}").strip(),
                "category": (item.get("category") or "custom").strip(),
                "expected_is_scam": bool(item.get("expected_is_scam", True)),
                "transcript": text,
            }
        )
    return cases


def run_threshold_sweep(
    min_threshold: int = 30,
    max_threshold: int = 90,
    step: int = 5,
    baseline_f1: float | None = None,
    dataset: str = "labeled",
    include_inconclusive: bool = False,
    custom_cases: list[dict] | None = None,
) -> dict:
    """Evaluate scam rule engine metrics across candidate risk thresholds and recommend an optimal point."""
    if min_threshold < 1 or max_threshold > 99 or min_threshold > max_threshold:
        raise ValueError("Thresholds must satisfy 1 <= min_threshold <= max_threshold <= 99")
    if step < 1 or step > 50:
        raise ValueError("step must satisfy 1 <= step <= 50")
    if baseline_f1 is not None and not (0.0 <= baseline_f1 <= 1.0):
        raise ValueError("baseline_f1 must be between 0.0 and 1.0")

    cases = _select_sweep_cases(
        dataset=dataset,
        include_inconclusive=include_inconclusive,
        custom_cases=custom_cases,
    )

    scored_cases = []
    positive_cases = 0
    negative_cases = 0
    for item in cases:
        score, risk_band, _ = _score_transcript_safely(item["transcript"])
        expected_scam = bool(item["expected_is_scam"])
        if expected_scam:
            positive_cases += 1
        else:
            negative_cases += 1
        scored_cases.append(
            {
                "case_id": item["case_id"],
                "expected_is_scam": expected_scam,
                "risk_score": score,
                "risk_band": risk_band,
            }
        )

    thresholds = list(range(min_threshold, max_threshold + 1, step))
    if thresholds[-1] != max_threshold:
        thresholds.append(max_threshold)

    points = []
    for cutoff in thresholds:
        tp = fp = tn = fn = 0
        for row in scored_cases:
            predicted = row["risk_score"] >= cutoff
            expected = row["expected_is_scam"]
            if predicted and expected:
                tp += 1
            elif predicted and not expected:
                fp += 1
            elif not predicted and not expected:
                tn += 1
            else:
                fn += 1

        metrics = compute_classification_metrics(tp, fp, tn, fn)
        points.append(
            {
                "threshold": cutoff,
                "metrics": metrics,
                "confusion_matrix": {
                    "true_positives": tp,
                    "false_positives": fp,
                    "true_negatives": tn,
                    "false_negatives": fn,
                },
            }
        )

    # Optimal operating point: highest F1, then lowest FPR, then highest recall, then highest threshold.
    best = max(
        points,
        key=lambda p: (
            p["metrics"]["f1_score"],
            -p["metrics"]["false_positive_rate"],
            p["metrics"]["recall"],
            p["threshold"],
        ),
    )

    best_f1 = best["metrics"]["f1_score"]
    if baseline_f1 is None:
        regression_guard = {
            "baseline_f1": None,
            "best_f1": best_f1,
            "delta": None,
            "status": "unchecked",
            "regression_detected": False,
        }
    else:
        delta = round(best_f1 - baseline_f1, 4)
        regressed = best_f1 < baseline_f1
        regression_guard = {
            "baseline_f1": round(baseline_f1, 4),
            "best_f1": best_f1,
            "delta": delta,
            "status": "fail" if regressed else "pass",
            "regression_detected": regressed,
        }

    return {
        "dataset": dataset,
        "include_inconclusive": include_inconclusive,
        "total_cases": len(cases),
        "positive_cases": positive_cases,
        "negative_cases": negative_cases,
        "sweep_range": {
            "min_threshold": min_threshold,
            "max_threshold": max_threshold,
            "step": step,
        },
        "points": points,
        "recommended": {
            "threshold": best["threshold"],
            "metrics": best["metrics"],
            "confusion_matrix": best["confusion_matrix"],
            "rationale": "Maximizes F1 score, breaking ties by lowest false-positive rate and highest recall.",
        },
        "regression_guard": regression_guard,
    }