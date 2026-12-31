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


def run_regression_benchmark(
    threshold: int = 50,
    baseline_fp_rate: float = 0.02,
    custom_cases: list[dict] | None = None,
) -> dict:
    """
    Execute corpus_validator / benchmark datasets against active rules, compute
    per-category precision/recall, and flag any >2% false-positive regression diff.
    """
    base = run_scam_rule_benchmark(threshold=threshold, custom_cases=custom_cases)
    results = base["results"]
    cm = base["confusion_matrix"]
    fp = cm["false_positives"]
    tn = cm["true_negatives"]
    current_fp_rate = round(fp / max(1, fp + tn), 4)
    fp_delta = round(current_fp_rate - baseline_fp_rate, 4)
    fp_regression_flagged = fp_delta > 0.02

    by_cat: dict[str, dict] = {}
    for r in results:
        cat = r["category"]
        entry = by_cat.setdefault(cat, {"tp": 0, "fp": 0, "tn": 0, "fn": 0})
        exp = bool(r["expected_is_scam"])
        pred = bool(r["predicted_is_scam"])
        if exp and pred:
            entry["tp"] += 1
        elif not exp and pred:
            entry["fp"] += 1
        elif not exp and not pred:
            entry["tn"] += 1
        else:
            entry["fn"] += 1

    per_category = []
    for cat, c in by_cat.items():
        prec = c["tp"] / (c["tp"] + c["fp"]) if (c["tp"] + c["fp"]) > 0 else 1.0
        rec = c["tp"] / (c["tp"] + c["fn"]) if (c["tp"] + c["fn"]) > 0 else 1.0
        per_category.append({
            "category": cat,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "false_positives": c["fp"],
        })

    return {
        **base,
        "per_category_metrics": per_category,
        "regression_diff": {
            "baseline_fp_rate": baseline_fp_rate,
            "current_fp_rate": current_fp_rate,
            "fp_delta": fp_delta,
            "fp_regression_flagged": fp_regression_flagged,
        },
    }


def compute_classification_metrics(tp: int, fp: int, tn: int, fn: int) -> dict:
    """Return stable binary classification metrics with zero-division safety."""
    precision = tp / (tp + fp) if tp + fp else (1.0 if tp + fn > 0 and fp == 0 else 0.0)
    recall = tp / (tp + fn) if tp + fn else 0.0
    false_positive_rate = fp / (fp + tn) if fp + tn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    accuracy = (tp + tn) / (tp + fp + tn + fn) if tp + fp + tn + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "false_positive_rate": round(false_positive_rate, 4),
        "specificity": round(specificity, 4),
        "accuracy": round(accuracy, 4),
    }


def run_threshold_sweep(
    min_threshold: int = 30,
    max_threshold: int = 90,
    step: int = 5,
    baseline_f1: float | None = None,
    dataset: str = "labeled",
    include_inconclusive: bool = False,
    custom_cases: list[dict] | None = None,
    fail_on_regression: bool = False,
) -> dict:
    """Evaluate the labeled scam corpus over a bounded range of risk thresholds."""
    if min_threshold < 1 or max_threshold > 99 or min_threshold > max_threshold:
        raise ValueError("threshold range must satisfy 1 <= min_threshold <= max_threshold <= 99")
    if step < 1:
        raise ValueError("step must be greater than zero")
    if baseline_f1 is not None and not 0.0 <= baseline_f1 <= 1.0:
        raise ValueError("baseline_f1 must be between 0 and 1")
    if dataset not in {"labeled", "combined"}:
        raise ValueError("dataset must be 'labeled' or 'combined'")

    cases = get_binary_labeled_cases(include_inconclusive=include_inconclusive)
    if dataset == "combined":
        cases = list(cases) + [
            {
                "case_id": item["case_id"],
                "category": item["category"],
                "expected_is_scam": item["expected_is_scam"],
                "transcript": item["transcript"],
            }
            for item in BENCHMARK_TEST_SUITE
        ]
    for idx, item in enumerate(custom_cases or [], start=1):
        transcript = str(item.get("transcript") or "").strip()
        if transcript:
            cases.append({
                "case_id": str(item.get("case_id") or f"CUSTOM-{idx:03d}").strip(),
                "category": str(item.get("category") or "custom").strip(),
                "expected_is_scam": bool(item.get("expected_is_scam", True)),
                "transcript": transcript,
            })

    scored = []
    for item in cases:
        score, band, patterns = _score_transcript_safely(item["transcript"])
        scored.append((item, score, band, patterns))

    points = []
    for threshold in range(min_threshold, max_threshold + 1, step):
        tp = fp = tn = fn = 0
        for item, score, _, _ in scored:
            expected = bool(item["expected_is_scam"])
            predicted = score >= threshold
            if expected and predicted:
                tp += 1
            elif expected:
                fn += 1
            elif predicted:
                fp += 1
            else:
                tn += 1
        points.append({
            "threshold": threshold,
            "metrics": compute_classification_metrics(tp, fp, tn, fn),
            "confusion_matrix": {
                "true_positives": tp, "false_positives": fp,
                "true_negatives": tn, "false_negatives": fn,
            },
        })

    recommended = max(
        points,
        key=lambda point: (
            point["metrics"]["f1_score"],
            point["metrics"]["specificity"],
            point["metrics"]["precision"],
        ),
    )
    regression_detected = baseline_f1 is not None and recommended["metrics"]["f1_score"] < baseline_f1
    return {
        "dataset": dataset,
        "total_cases": len(cases),
        "points": points,
        "recommended": recommended,
        "regression_guard": {
            "baseline_f1": baseline_f1,
            "current_f1": recommended["metrics"]["f1_score"],
            "regression_detected": regression_detected,
            "status": "fail" if regression_detected and fail_on_regression else "pass",
        },
    }
