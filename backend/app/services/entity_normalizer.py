import re
from urllib.parse import urlparse

PHONE_PATTERN = re.compile(r"(?:\+?91[\s\-]?)?0?[6-9]\d{4}[\s\-]?\d{5}|\+\d{1,3}[\s\-]?\d{6,12}")
VPA_PATTERN = re.compile(r"\b([a-zA-Z0-9._-]{2,256}@[a-zA-Z][a-zA-Z0-9.-]{1,64})\b")
DOMAIN_PATTERN = re.compile(
    r"(?:https?://)?([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.(?:com|in|co\.in|org|net|io|app|live|info|click|icu|xyz|top|online|shop|site|tk|ml|gov\.in|nic\.in|gov))",
    re.I,
)
ACCOUNT_PATTERN = re.compile(r"\b(\d{9,18})\b")

FREEMAIL_HANDLES = {"gmail.com", "yahoo.com", "yahoo.in", "outlook.com", "hotmail.com", "proton.me"}


def canonicalize_phone(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 10 and digits[0] in "6789":
        return f"+91{digits}"
    if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        return f"+91{digits[1:]}"
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return f"+{digits}"
    if 8 <= len(digits) <= 15:
        return f"+{digits}"
    return None


def canonicalize_vpa(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip().lower()
    if "@" not in cleaned:
        return None
    user, handle = cleaned.split("@", 1)
    if handle in FREEMAIL_HANDLES:
        return None
    if not user or not handle:
        return None
    return f"{user}@{handle}"


def canonicalize_domain(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip().lower()
    if not text:
        return None
    if "://" in text:
        host = (urlparse(text).hostname or "").lower()
    else:
        host = text.split("/")[0].split(":")[0].lower()
    host = host.rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    if host in FREEMAIL_HANDLES or "." not in host:
        return None
    return host


def canonicalize_account(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    digits = re.sub(r"\D", "", raw)
    if 9 <= len(digits) <= 18:
        if len(digits) == 10 and digits[0] in "6789":
            return None
        if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
            return None
        return digits
    return None


def extract_canonical_entities(case: dict) -> dict[str, list[str]]:
    phones: set[str] = set()
    vpas: set[str] = set()
    domains: set[str] = set()
    accounts: set[str] = set()

    for p in case.get("phones") or []:
        cp = canonicalize_phone(p)
        if cp:
            phones.add(cp)
    for v in case.get("vpas") or []:
        cv = canonicalize_vpa(v)
        if cv:
            vpas.add(cv)
    for d in case.get("domains") or []:
        cd = canonicalize_domain(d)
        if cd:
            domains.add(cd)
    for a in case.get("accounts") or []:
        ca = canonicalize_account(a)
        if ca:
            accounts.add(ca)

    free_text = (case.get("notes") or "").strip()
    if free_text:
        for match in PHONE_PATTERN.findall(free_text):
            cp = canonicalize_phone(match if isinstance(match, str) else match[0])
            if cp:
                phones.add(cp)
        for match in VPA_PATTERN.findall(free_text):
            cv = canonicalize_vpa(match)
            if cv:
                vpas.add(cv)
        for match in DOMAIN_PATTERN.findall(free_text):
            cd = canonicalize_domain(match)
            if cd:
                domains.add(cd)
        for match in ACCOUNT_PATTERN.findall(free_text):
            ca = canonicalize_account(match)
            if ca:
                accounts.add(ca)

    return {
        "phones": sorted(phones),
        "vpas": sorted(vpas),
        "domains": sorted(domains),
        "accounts": sorted(accounts),
    }


DEFAULT_CASE_LINK_WEIGHTS: dict[str, float] = {
    "phones": 0.45,
    "vpas": 0.50,
    "accounts": 0.60,
    "domains": 0.35,
}


def correlate_incident_cases(
    cases: list[dict],
    min_confidence: float = 0.0,
    weights: dict[str, float] | None = None,
) -> dict:
    if not cases:
        raise ValueError("Provide at least one incident case to correlate.")

    threshold = max(0.0, min(1.0, float(min_confidence)))
    active_weights = {**DEFAULT_CASE_LINK_WEIGHTS, **(weights or {})}

    normalized_cases = []
    entity_to_cases: dict[str, list[str]] = {}

    for idx, raw_case in enumerate(cases, start=1):
        case_id = (raw_case.get("case_id") or f"CASE-{idx:03d}").strip().upper()
        entities = extract_canonical_entities(raw_case)
        normalized_cases.append(
            {
                "case_id": case_id,
                "district": (raw_case.get("district") or "Unknown").strip(),
                "amount_inr": round(max(0.0, float(raw_case.get("amount_inr", 0) or 0)), 2),
                "typology": (raw_case.get("typology") or "general_fraud").strip(),
                "entities": entities,
            }
        )

        for kind, vals in entities.items():
            for val in vals:
                key = f"{kind}:{val}"
                entity_to_cases.setdefault(key, []).append(case_id)

    parent = {c["case_id"]: c["case_id"] for c in normalized_cases}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    shared_entities = []
    pair_signals: dict[tuple[str, str], list[dict]] = {}
    for entity_key, linked_ids in entity_to_cases.items():
        unique_ids = sorted(set(linked_ids))
        if len(unique_ids) > 1:
            kind, value = entity_key.split(":", 1)
            weight = round(max(0.0, min(1.0, float(active_weights.get(kind, 0.2)))), 4)
            shared_entities.append(
                {
                    "type": kind,
                    "canonical_value": value,
                    "case_ids": unique_ids,
                    "overlap_count": len(unique_ids),
                    "weight": weight,
                }
            )
            for p_i in range(len(unique_ids)):
                for p_j in range(p_i + 1, len(unique_ids)):
                    pair = (unique_ids[p_i], unique_ids[p_j])
                    pair_signals.setdefault(pair, []).append(
                        {"type": kind, "canonical_value": value, "weight": weight}
                    )

    case_links = []
    for (src, dst), signals in sorted(pair_signals.items()):
        miss_prob = 1.0
        for sig in signals:
            miss_prob *= 1.0 - sig["weight"]
        confidence = round(max(0.0, min(1.0, 1.0 - miss_prob)), 4)
        if confidence >= 0.80:
            match_tier = "confirmed_identity"
        elif confidence >= 0.55:
            match_tier = "high_confidence"
        elif confidence >= 0.35:
            match_tier = "possible_match"
        else:
            match_tier = "low_confidence"
        if confidence >= threshold:
            union(src, dst)
            case_links.append(
                {
                    "source_case_id": src,
                    "target_case_id": dst,
                    "confidence": confidence,
                    "match_tier": match_tier,
                    "signals": signals,
                }
            )

    clusters_map: dict[str, list[dict]] = {}
    for case in normalized_cases:
        root = find(case["case_id"])
        clusters_map.setdefault(root, []).append(case)

    threads = []
    for t_idx, members in enumerate(
        sorted(clusters_map.values(), key=lambda m: len(m), reverse=True), start=1
    ):
        member_ids = sorted(m["case_id"] for m in members)
        thread_shared = [
            e for e in shared_entities if set(e["case_ids"]).issubset(set(member_ids))
        ]
        threads.append(
            {
                "thread_id": f"THREAD-{t_idx:02d}",
                "case_count": len(members),
                "is_linked_ring": len(members) > 1,
                "case_ids": member_ids,
                "districts": sorted({m["district"] for m in members}),
                "total_disputed_inr": round(sum(m["amount_inr"] for m in members), 2),
                "shared_entities": thread_shared,
                "cases": members,
            }
        )

    shared_entities.sort(key=lambda e: e["overlap_count"], reverse=True)
    case_links.sort(key=lambda l: l["confidence"], reverse=True)
    return {
        "total_cases": len(normalized_cases),
        "linked_thread_count": sum(1 for t in threads if t["is_linked_ring"]),
        "total_thread_count": len(threads),
        "shared_entity_count": len(shared_entities),
        "shared_entities": shared_entities,
        "case_links": case_links,
        "min_confidence": threshold,
        "threads": threads,
    }