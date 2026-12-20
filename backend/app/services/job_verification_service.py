"""Company, recruiter, offer-letter, and recruitment website verification service."""

from __future__ import annotations

import html
import io
import os
import re
import zipfile
from typing import Any
from urllib.parse import urlparse

from app.services.typosquat_engine import levenshtein_distance, normalize_homoglyphs
from app.services.url_phishing_engine import analyze_url
from app.services.url_ssrf_redirect import (
    SSRFBlockedError,
    UrlValidationError,
    resolve_and_validate_host,
    validate_url_syntax,
)
from app.services.warrant_forensics import _extract_pdf_text_streams

MAX_OFFER_FILE_BYTES = 2 * 1024 * 1024  # 2 MB
ALLOWED_OFFER_EXTENSIONS = {".pdf", ".txt", ".docx"}

FREE_EMAIL_PROVIDERS: frozenset[str] = frozenset(
    {
        "gmail.com",
        "yahoo.com",
        "yahoo.in",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "rediffmail.com",
        "proton.me",
        "protonmail.com",
        "icloud.com",
        "yandex.com",
        "zohomail.in",
    }
)

KNOWN_EMPLOYER_DOMAINS: dict[str, tuple[str, ...]] = {
    "tcs": ("tcs.com",),
    "tata consultancy": ("tcs.com",),
    "infosys": ("infosys.com",),
    "wipro": ("wipro.com",),
    "hcl": ("hcltech.com", "hcl.com"),
    "accenture": ("accenture.com",),
    "cognizant": ("cognizant.com",),
    "capgemini": ("capgemini.com",),
    "amazon": ("amazon.jobs", "amazon.in", "amazon.com"),
    "google": ("google.com", "careers.google.com"),
    "microsoft": ("microsoft.com", "careers.microsoft.com"),
    "flipkart": ("flipkart.com", "flipkartcareers.com"),
    "relianceretail": ("ril.com",),
    "sbi": ("sbi.co.in",),
    "hdfc": ("hdfcbank.com",),
    "icici": ("icicibank.com",),
}

KNOWN_JOB_PORTAL_DOMAINS: dict[str, tuple[str, ...]] = {
    "naukri": ("naukri.com",),
    "linkedin": ("linkedin.com",),
    "indeed": ("indeed.com", "in.indeed.com"),
    "internshala": ("internshala.com",),
    "apna": ("apna.co",),
    "foundit": ("foundit.in",),
    "ncs": ("ncs.gov.in",),
    "workday": ("myworkdayjobs.com",),
    "greenhouse": ("greenhouse.io",),
    "lever": ("lever.co",),
}

OFFER_FEE_PATTERNS: tuple[tuple[str, str], ...] = (
    ("registration fee", "Requests a registration fee"),
    ("security deposit", "Requests a refundable/security deposit"),
    ("training fee", "Requests a training or onboarding fee"),
    ("processing fee", "Requests an offer/document processing fee"),
    ("laptop deposit", "Requests a laptop or equipment deposit"),
    ("kit fee", "Requests an onboarding kit fee"),
    ("visa fee", "Requests an upfront visa/work-permit fee"),
    ("pay before", "Demands payment before joining"),
    ("advance payment", "Demands an advance payment"),
)

UNREALISTIC_OFFER_PATTERNS: tuple[str, ...] = (
    "no interview",
    "direct joining without interview",
    "guaranteed income",
    "100% job guarantee",
    "earn rs.",
    "per day",
    "weekly payout",
)

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})$")
TEXT_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
TEXT_URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.I)
TEXT_SALARY_RE = re.compile(r"(?:₹|rs\.?|inr)\s*[\d,]+(?:\s*(?:/|-|per)\s*(?:day|week|month|annum|year|lpa))?", re.I)

JOB_RISK_DISCLAIMER = (
    "Risk scores and verification findings are indicators based on available signals, not guarantees. "
    "An unverified company or recruiter is not proof of fraud, and a Low Risk score does not guarantee legitimacy. "
    "Always verify offers through the employer's official careers portal."
)


class OfferDocumentValidationError(ValueError):
    """Raised when an uploaded offer-letter document fails format, size, or safety checks."""


def _registered_domain(host: str) -> str:
    parts = [p for p in host.lower().strip(".").split(".") if p]
    if len(parts) <= 2:
        return ".".join(parts)
    if len(parts[-1]) == 2 and parts[-2] in {"co", "org", "gov", "nic", "in", "ac", "edu"} and len(parts) >= 3:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _matches_domain_list(host: str, domains: tuple[str, ...]) -> bool:
    return any(host == d or host.endswith(f".{d}") for d in domains)


def extract_offer_document_text(filename: str, raw_bytes: bytes) -> str:
    """Safely extract plain text from .pdf, .txt, or .docx offer letters without executing content."""
    if not filename:
        raise OfferDocumentValidationError("Uploaded file must have a valid filename.")
    ext = os.path.splitext(filename.lower())[1]
    if ext not in ALLOWED_OFFER_EXTENSIONS:
        raise OfferDocumentValidationError(
            "Unsupported document format. Please upload a .pdf, .docx, or .txt file."
        )
    if not raw_bytes:
        raise OfferDocumentValidationError("Uploaded offer letter file is empty.")
    if len(raw_bytes) > MAX_OFFER_FILE_BYTES:
        raise OfferDocumentValidationError(
            "Uploaded offer letter exceeds the 2 MB maximum file size."
        )

    if ext == ".pdf":
        if not raw_bytes.startswith(b"%PDF-"):
            raise OfferDocumentValidationError("Invalid PDF file header.")
        text = _extract_pdf_text_streams(raw_bytes)
        if not text.strip():
            raise OfferDocumentValidationError(
                "Could not extract readable text from this PDF. Please paste the offer text or upload a text-based PDF."
            )
        return text[:30000]

    if ext == ".docx":
        if not raw_bytes.startswith(b"PK\x03\x04"):
            raise OfferDocumentValidationError("Invalid DOCX archive header.")
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise OfferDocumentValidationError("Invalid DOCX: missing word/document.xml.")
                info = zf.getinfo("word/document.xml")
                if info.file_size > MAX_OFFER_FILE_BYTES * 2:
                    raise OfferDocumentValidationError("DOCX document content exceeds safe size limit.")
                xml_bytes = zf.read("word/document.xml")
        except zipfile.BadZipFile as exc:
            raise OfferDocumentValidationError("Corrupted DOCX archive.") from exc

        xml_text = xml_bytes.decode("utf-8", errors="ignore")
        stripped = re.sub(r"<[^>]+>", " ", xml_text)
        cleaned = re.sub(r"\s+", " ", html.unescape(stripped)).strip()
        if not cleaned:
            raise OfferDocumentValidationError("DOCX document contains no readable text.")
        return cleaned[:30000]

    # .txt
    if b"\x00" in raw_bytes:
        raise OfferDocumentValidationError("Text file contains invalid binary null bytes.")
    try:
        decoded = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1", errors="ignore")
    cleaned = decoded.strip()
    if not cleaned:
        raise OfferDocumentValidationError("Uploaded text file is empty.")
    return cleaned[:30000]


def verify_company_identity(
    company_name: str,
    company_website: str | None = None,
) -> dict[str, Any]:
    """Analyze claimed company name and optional official website for impersonation and consistency."""
    name = (company_name or "").strip()
    website = (company_website or "").strip()
    findings: list[dict[str, Any]] = []
    status = "unverified"
    website_host: str | None = None
    dns_reachable: bool | None = None

    if not name:
        findings.append(
            {
                "id": "missing_company_name",
                "severity": "low",
                "weight": 8,
                "title": "Company Name Not Provided",
                "description": "No company name was provided for identity cross-checking.",
            }
        )
        return {
            "company_name": "",
            "company_website": website or None,
            "website_host": None,
            "verification_status": "unverified",
            "dns_reachable": None,
            "findings": findings,
        }

    lowered_name = re.sub(r"[^a-z0-9\s]", "", name.lower())
    matched_known_brand: str | None = None
    expected_domains: tuple[str, ...] = ()
    for brand, doms in KNOWN_EMPLOYER_DOMAINS.items():
        if brand in lowered_name:
            matched_known_brand = brand
            expected_domains = doms
            break

    if website:
        try:
            _, host, port = validate_url_syntax(website)
            website_host = host
            reg_domain = _registered_domain(host)

            if matched_known_brand and not _matches_domain_list(host, expected_domains):
                findings.append(
                    {
                        "id": "company_website_impersonation",
                        "severity": "high",
                        "weight": 35,
                        "title": "Claimed Company Website Mismatch",
                        "description": (
                            f"Company name references '{matched_known_brand}', but '{host}' does not match "
                            f"official domain(s): {', '.join(expected_domains)}."
                        ),
                    }
                )
                status = "suspicious_mismatch"
            elif matched_known_brand and _matches_domain_list(host, expected_domains):
                status = "known_official_domain"
            else:
                # Check if company name tokens appear in domain
                tokens = [t for t in lowered_name.split() if len(t) >= 3 and t not in {"pvt", "ltd", "inc", "corp", "llc", "india"}]
                if tokens and not any(t in reg_domain for t in tokens):
                    findings.append(
                        {
                            "id": "company_name_domain_inconsistency",
                            "severity": "medium",
                            "weight": 18,
                            "title": "Company Name & Website Domain Inconsistency",
                            "description": f"The claimed company name '{name}' does not clearly align with domain '{reg_domain}'.",
                        }
                    )

            live_probe = os.getenv("JOB_VERIFY_LIVE_PROBE", "1").strip().lower()
            if live_probe not in {"0", "false", "no", "off"}:
                try:
                    resolve_and_validate_host(host, port)
                    dns_reachable = True
                    if status == "unverified":
                        status = "domain_resolvable_unverified"
                except SSRFBlockedError as exc:
                    dns_reachable = False
                    status = "ssrf_blocked"
                    findings.append(
                        {
                            "id": "company_website_ssrf_blocked",
                            "severity": "high",
                            "weight": 40,
                            "title": "Internal / Private Company Website Blocked",
                            "description": str(exc),
                        }
                    )
                except OSError:
                    dns_reachable = False
                    findings.append(
                        {
                            "id": "company_website_unreachable",
                            "severity": "medium",
                            "weight": 20,
                            "title": "Company Website DNS Unreachable",
                            "description": f"Could not resolve public DNS records for '{host}'.",
                        }
                    )
        except UrlValidationError as exc:
            findings.append(
                {
                    "id": "invalid_company_website",
                    "severity": "medium",
                    "weight": 15,
                    "title": "Invalid Company Website URL",
                    "description": str(exc),
                }
            )
    else:
        findings.append(
            {
                "id": "no_company_website",
                "severity": "low",
                "weight": 10,
                "title": "No Official Company Website Provided",
                "description": "Without an official company website, company identity cannot be cross-checked.",
            }
        )

    return {
        "company_name": name,
        "company_website": website or None,
        "website_host": website_host,
        "verification_status": status,
        "dns_reachable": dns_reachable,
        "findings": findings,
    }


def analyze_recruiter_authenticity(
    *,
    recruiter_name: str | None = None,
    recruiter_email: str | None = None,
    communication_channel: str | None = None,
    company_name: str | None = None,
    company_website: str | None = None,
) -> dict[str, Any]:
    """Analyze recruiter email domain, free-mail usage, lookalike domains, and channel patterns."""
    email = (recruiter_email or "").strip().lower()
    channel = (communication_channel or "").strip().lower()
    findings: list[dict[str, Any]] = []
    email_domain: str | None = None
    is_free_email = False

    company_host: str | None = None
    if company_website:
        try:
            _, host, _ = validate_url_syntax(company_website)
            company_host = _registered_domain(host)
        except UrlValidationError:
            company_host = None

    if email:
        match = EMAIL_RE.match(email)
        if not match:
            findings.append(
                {
                    "id": "invalid_recruiter_email",
                    "severity": "medium",
                    "weight": 15,
                    "title": "Malformed Recruiter Email",
                    "description": "The recruiter email address format appears invalid.",
                }
            )
        else:
            email_domain = match.group(1)
            reg_email_domain = _registered_domain(email_domain)
            if reg_email_domain in FREE_EMAIL_PROVIDERS or email_domain in FREE_EMAIL_PROVIDERS:
                is_free_email = True
                findings.append(
                    {
                        "id": "free_recruiter_email",
                        "severity": "high",
                        "weight": 28,
                        "title": "Recruiter Uses Free Personal Email Provider",
                        "description": (
                            f"Recruiter email '{email}' uses free webmail ({email_domain}) instead of a corporate domain."
                        ),
                    }
                )
            elif company_host and reg_email_domain != company_host:
                dehomoglyphed = normalize_homoglyphs(reg_email_domain.split(".")[0])
                comp_base = company_host.split(".")[0]
                dist = levenshtein_distance(dehomoglyphed, comp_base)
                if 0 < dist <= 2 or (comp_base in dehomoglyphed and reg_email_domain != company_host):
                    findings.append(
                        {
                            "id": "lookalike_recruiter_email_domain",
                            "severity": "high",
                            "weight": 35,
                            "title": "Lookalike Recruiter Email Domain",
                            "description": (
                                f"Email domain '{reg_email_domain}' imitates company domain '{company_host}'."
                            ),
                        }
                    )
                else:
                    findings.append(
                        {
                            "id": "recruiter_domain_mismatch",
                            "severity": "medium",
                            "weight": 22,
                            "title": "Recruiter Email Domain Mismatch",
                            "description": (
                                f"Recruiter email domain '{reg_email_domain}' does not match company website '{company_host}'."
                            ),
                        }
                    )
            elif company_name:
                lowered_comp = re.sub(r"[^a-z0-9]", "", company_name.lower())
                for brand, doms in KNOWN_EMPLOYER_DOMAINS.items():
                    if brand in lowered_comp and not _matches_domain_list(email_domain, doms):
                        findings.append(
                            {
                                "id": "known_brand_email_mismatch",
                                "severity": "high",
                                "weight": 32,
                                "title": "Recruiter Domain Does Not Match Claimed Employer",
                                "description": (
                                    f"Claimed employer '{company_name}' does not match email domain '{email_domain}'."
                                ),
                            }
                        )
                        break
    else:
        findings.append(
            {
                "id": "missing_recruiter_email",
                "severity": "low",
                "weight": 8,
                "title": "No Recruiter Email Provided",
                "description": "No corporate recruiter email was provided for domain verification.",
            }
        )

    if channel in {"whatsapp", "telegram"}:
        findings.append(
            {
                "id": "messaging_only_recruitment",
                "severity": "medium",
                "weight": 18,
                "title": "Messaging-App Recruitment Channel",
                "description": (
                    f"Initial hiring communication via {channel.title()} without official email/ATS tracking is a common scam pattern."
                ),
            }
        )

    return {
        "recruiter_name": (recruiter_name or "").strip() or None,
        "recruiter_email": email or None,
        "email_domain": email_domain,
        "is_free_email": is_free_email,
        "communication_channel": channel or None,
        "findings": findings,
    }


def analyze_offer_letter_text(
    text: str,
    *,
    company_name: str | None = None,
    company_website: str | None = None,
) -> dict[str, Any]:
    """Extract key fields and detect suspicious clauses in offer-letter text."""
    lowered = text.lower()
    findings: list[dict[str, Any]] = []

    for term, desc in OFFER_FEE_PATTERNS:
        if term in lowered:
            findings.append(
                {
                    "id": f"offer_fee_{term.replace(' ', '_')}",
                    "severity": "high",
                    "weight": 32,
                    "title": "Upfront Payment Clause in Offer Letter",
                    "description": f"{desc} ('{term}'). Legitimate employers do not charge fees for job offers.",
                }
            )

    unrealistic_hits = [p for p in UNREALISTIC_OFFER_PATTERNS if p in lowered]
    if unrealistic_hits:
        findings.append(
            {
                "id": "offer_unrealistic_promises",
                "severity": "medium",
                "weight": 18,
                "title": "Unrealistic Hiring Promises",
                "description": f"Offer document contains suspicious promises: {', '.join(unrealistic_hits[:3])}.",
            }
        )

    extracted_emails = sorted(set(TEXT_EMAIL_RE.findall(text)))[:5]
    extracted_urls = sorted(set(TEXT_URL_RE.findall(text)))[:5]
    salary_matches = TEXT_SALARY_RE.findall(text)[:3]

    for em in extracted_emails:
        dom = em.split("@", 1)[1].lower()
        if _registered_domain(dom) in FREE_EMAIL_PROVIDERS:
            findings.append(
                {
                    "id": "offer_free_email_contact",
                    "severity": "medium",
                    "weight": 16,
                    "title": "Free Email Listed in Offer Letter",
                    "description": f"Offer letter lists free email contact '{em}'.",
                }
            )
            break

    if company_website:
        try:
            _, host, _ = validate_url_syntax(company_website)
            comp_reg = _registered_domain(host)
            for u in extracted_urls:
                u_host = (urlparse(u).hostname or "").lower()
                if u_host and _registered_domain(u_host) != comp_reg:
                    findings.append(
                        {
                            "id": "offer_url_mismatch",
                            "severity": "medium",
                            "weight": 15,
                            "title": "Offer Letter URL Mismatch",
                            "description": f"Offer document links to '{u_host}' rather than '{comp_reg}'.",
                        }
                    )
                    break
        except UrlValidationError:
            pass

    if company_name and company_name.strip():
        comp_tokens = [t for t in company_name.lower().split() if len(t) >= 3]
        if comp_tokens and not any(t in lowered for t in comp_tokens):
            findings.append(
                {
                    "id": "offer_company_name_missing",
                    "severity": "medium",
                    "weight": 16,
                    "title": "Company Name Inconsistency in Offer Letter",
                    "description": f"Claimed company '{company_name}' does not appear in the offer letter text.",
                }
            )

    return {
        "extracted_emails": extracted_emails,
        "extracted_urls": extracted_urls,
        "salary_mentions": salary_matches,
        "findings": findings,
    }


def analyze_recruitment_website(job_url: str | None) -> dict[str, Any]:
    """Evaluate a job application URL using KshemOS URL phishing engine and portal impersonation checks."""
    cleaned = (job_url or "").strip()
    if not cleaned:
        return {"provided": False, "url": None, "risk_score": 0, "risk_level": "Not Checked", "findings": []}

    live_probe = os.getenv("JOB_VERIFY_LIVE_PROBE", "1").strip().lower() not in {"0", "false", "no", "off"}
    try:
        url_res = analyze_url(cleaned, enable_live_probe=live_probe)
    except UrlValidationError as exc:
        return {
            "provided": True,
            "url": cleaned,
            "risk_score": 25,
            "risk_level": "Invalid URL",
            "findings": [
                {
                    "id": "invalid_job_url",
                    "severity": "medium",
                    "weight": 20,
                    "title": "Invalid Recruitment URL",
                    "description": str(exc),
                }
            ],
        }

    findings: list[dict[str, Any]] = [
        {
            "id": ind["id"],
            "severity": ind["severity"],
            "weight": ind["weight"],
            "title": ind["title"],
            "description": ind["description"],
        }
        for ind in url_res.get("indicators", [])
        if ind.get("impact") == "negative"
    ]

    host = url_res.get("domain", "")
    for portal_name, official_domains in KNOWN_JOB_PORTAL_DOMAINS.items():
        if portal_name in host and not _matches_domain_list(host, official_domains):
            findings.append(
                {
                    "id": "job_portal_impersonation",
                    "severity": "high",
                    "weight": 35,
                    "title": "Recruitment Portal Impersonation",
                    "description": (
                        f"Domain '{host}' contains '{portal_name}' but does not match official portal domain(s): "
                        f"{', '.join(official_domains)}."
                    ),
                }
            )
            break

    return {
        "provided": True,
        "url": url_res.get("normalized_url"),
        "domain": host,
        "risk_score": url_res.get("risk_score", 0),
        "risk_level": url_res.get("risk_level", "Low Risk"),
        "findings": findings,
    }


def evaluate_job_opportunity(
    *,
    company_name: str = "",
    company_website: str | None = None,
    recruiter_name: str | None = None,
    recruiter_email: str | None = None,
    communication_channel: str | None = None,
    salary: str = "",
    message: str = "",
    job_url: str | None = None,
    offer_filename: str | None = None,
    offer_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Run full multi-signal verification and generate an explainable verification report."""
    company_result = verify_company_identity(company_name, company_website)
    recruiter_result = analyze_recruiter_authenticity(
        recruiter_name=recruiter_name,
        recruiter_email=recruiter_email,
        communication_channel=communication_channel,
        company_name=company_name,
        company_website=company_website,
    )
    website_result = analyze_recruitment_website(job_url)

    offer_result: dict[str, Any] = {"uploaded": False, "filename": None, "findings": []}
    if offer_filename and offer_bytes is not None:
        extracted_text = extract_offer_document_text(offer_filename, offer_bytes)
        parsed_offer = analyze_offer_letter_text(
            extracted_text,
            company_name=company_name,
            company_website=company_website,
        )
        offer_result = {
            "uploaded": True,
            "filename": os.path.basename(offer_filename),
            **parsed_offer,
        }

    # Message & salary heuristics
    msg_findings: list[dict[str, Any]] = []
    combined_msg = f"{salary} {message}".lower()
    for term, desc in OFFER_FEE_PATTERNS:
        if term in combined_msg:
            msg_findings.append(
                {
                    "id": f"msg_fee_{term.replace(' ', '_')}",
                    "severity": "high",
                    "weight": 30,
                    "title": "Upfront Fee Demand in Job Message",
                    "description": f"{desc} in recruitment message.",
                }
            )
    if re.search(r"(?:₹|rs\.?|inr)\s*\d{4,}\s*/\s*(?:day|week)", combined_msg):
        msg_findings.append(
            {
                "id": "msg_unrealistic_salary",
                "severity": "medium",
                "weight": 18,
                "title": "Unusually High Daily/Weekly Payout Claim",
                "description": "Salary claim advertises unusually high daily or weekly payouts.",
            }
        )
    if any(u in combined_msg for u in ("urgent", "pay today", "limited seats", "immediate joining")):
        msg_findings.append(
            {
                "id": "msg_urgency",
                "severity": "medium",
                "weight": 15,
                "title": "Urgency / Pressure Language",
                "description": "Message pressures the candidate to act immediately without verification.",
            }
        )

    all_indicators: list[dict[str, Any]] = []
    for group_name, group_findings in (
        ("company", company_result["findings"]),
        ("recruiter", recruiter_result["findings"]),
        ("offer_letter", offer_result["findings"]),
        ("website", website_result["findings"]),
        ("message", msg_findings),
    ):
        for item in group_findings:
            all_indicators.append({**item, "source_section": group_name})

    raw_score = sum(int(i.get("weight", 0)) for i in all_indicators)
    risk_score = min(100, max(0, raw_score))
    if risk_score >= 65:
        risk_level = "High Risk"
    elif risk_score >= 30:
        risk_level = "Medium Risk"
    else:
        risk_level = "Low Risk"

    if not all_indicators:
        explanation = (
            "No major recruitment scam indicators were detected from the provided inputs. "
            "Still confirm the role directly on the company's official careers page."
        )
    else:
        top_titles = ", ".join(i["title"] for i in all_indicators[:3])
        explanation = (
            f"Assessed as {risk_level} ({risk_score}/100) based on {len(all_indicators)} indicator(s), "
            f"including: {top_titles}."
        )

    recommended_next_steps = [
        "Verify the job opening directly on the employer's official careers webpage (never via links in unsolicited messages).",
        "Never pay registration, training, laptop, or document-verification fees for an employment offer.",
        "Confirm the recruiter's identity via official corporate email or LinkedIn before sharing personal documents (Aadhaar/PAN).",
        "If you already paid money or shared banking credentials, report immediately to 1930 or https://cybercrime.gov.in/.",
    ]

    return {
        "risk_score": risk_score,
        "risk_level": risk_level,
        "explanation": explanation,
        "disclaimer": JOB_RISK_DISCLAIMER,
        "indicators": all_indicators,
        "company_verification": company_result,
        "recruiter_analysis": recruiter_result,
        "offer_letter_analysis": offer_result,
        "website_analysis": website_result,
        "message_analysis": {"findings": msg_findings},
        "recommended_next_steps": recommended_next_steps,
    }
