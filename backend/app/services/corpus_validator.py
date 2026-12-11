from app.data.labeled_scam_benchmark import BENCHMARK_CASES

VALID_CATEGORIES = {
    "digital_arrest",
    "customs_extortion",
    "bank_kyc",
    "utility_extortion",
    "multilingual_scam",
    "benign",
    "inconclusive",
}

VALID_RISK_CLASSIFICATIONS = {
    "critical",
    "high",
    "low",
    "inconclusive",
}

REQUIRED_FIELDS = ("id", "category", "ground_truth_band", "transcript")


def validate_corpus(corpus=None):
    """Validate corpus records without modifying the supplied data."""
    records = list(BENCHMARK_CASES if corpus is None else corpus)

    errors = []
    seen_transcripts = {}
    invalid_records = set()
    duplicate_count = 0

    def add_error(index, record, field, message):
        invalid_records.add(index)
        errors.append({
            "index": index,
            "record_id": record.get("id") if isinstance(record, dict) else None,
            "field": field,
            "message": message,
        })

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            add_error(index, record, "record", "Each corpus entry must be a dictionary.")
            continue

        for field in REQUIRED_FIELDS:
            value = record.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                add_error(index, record, field, f"Required field '{field}' is missing or empty.")

        category = record.get("category")
        if category and category not in VALID_CATEGORIES:
            add_error(
                index, record, "category",
                f"Invalid category '{category}'. Allowed categories: {', '.join(sorted(VALID_CATEGORIES))}."
            )

        risk = record.get("ground_truth_band")
        if risk and risk not in VALID_RISK_CLASSIFICATIONS:
            add_error(
                index, record, "ground_truth_band",
                f"Invalid risk classification '{risk}'. Allowed values: {', '.join(sorted(VALID_RISK_CLASSIFICATIONS))}."
            )

        transcript = record.get("transcript")
        if isinstance(transcript, str) and transcript:
            if transcript in seen_transcripts:
                duplicate_count += 1
                first_index = seen_transcripts[transcript]
                add_error(
                    index, record, "transcript",
                    f"Exact duplicate transcript; first occurrence is at index {first_index}."
                )
            else:
                seen_transcripts[transcript] = index

    return {
        "valid": not errors,
        "total_entries": len(records),
        "valid_entries": len(records) - len(invalid_records),
        "invalid_entries": len(invalid_records),
        "duplicate_count": duplicate_count,
        "error_count": len(errors),
        "errors": errors,
    }
