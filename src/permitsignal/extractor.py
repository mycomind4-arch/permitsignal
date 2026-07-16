from datetime import datetime, timezone
import re

from .models import CrawledDocument, Opportunity, SignalType, SourceSpec


CATEGORY_PATTERNS: dict[SignalType, tuple[str, ...]] = {
    SignalType.BID: (
        "request for proposal", "request for qualifications", "invitation to bid",
        "notice inviting bids", "bid number", "sealed proposals", "procurement",
    ),
    SignalType.PERMIT: (
        "building permit", "permit application", "permit issued", "encroachment permit",
        "conditional use permit",
    ),
    SignalType.PLANNING: (
        "planning commission", "site plan", "design review", "environmental review",
        "public hearing", "staff report",
    ),
    SignalType.ZONING: (
        "rezoning", "zoning amendment", "variance", "land use", "general plan amendment",
    ),
    SignalType.DEVELOPMENT: (
        "development agreement", "subdivision", "multifamily", "commercial development",
        "residential units", "square feet", "mixed-use",
    ),
    SignalType.LICENSE: ("contractor license", "business license", "license issued"),
    SignalType.PROPERTY_TRANSFER: ("grant deed", "property transfer", "recorded deed"),
    SignalType.BUSINESS_FILING: ("articles of organization", "new business filing"),
}

TRADE_PATTERNS: dict[str, tuple[str, ...]] = {
    "concrete": ("concrete", "foundation", "flatwork"),
    "electrical": ("electrical", "power", "lighting", "switchgear"),
    "environmental": ("environmental", "ceqa", "biological", "wetland"),
    "excavation": ("grading", "excavation", "earthwork", "site work"),
    "fire protection": ("fire sprinkler", "fire alarm", "fire protection"),
    "framing": ("framing", "structural wood", "carpentry"),
    "hvac": ("hvac", "mechanical", "heat pump", "ventilation"),
    "landscaping": ("landscape", "irrigation", "planting"),
    "plumbing": ("plumbing", "sewer", "water service"),
    "roofing": ("roof", "roofing"),
    "surveying": ("survey", "surveying", "right-of-way"),
}

PHASE_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("bidding", ("invitation to bid", "notice inviting bids", "sealed bids", "bid opening")),
    ("approved", ("approved", "approval", "permit issued", "adopted")),
    ("public_review", ("public hearing", "public comment", "environmental review")),
    ("application", ("application", "submitted", "design review", "planning commission")),
    ("pre_planning", ("conceptual", "pre-application", "feasibility study")),
)

LABELS = {
    "applicant": ("applicant",),
    "developer": ("developer", "project sponsor"),
    "architect": ("architect",),
    "contractor": ("general contractor", "contractor", "bid recipient"),
    "project_name": ("project name", "bid title"),
}

MONEY_RE = re.compile(r"(?:estimated (?:cost|value)|project value|engineer(?:'s)? estimate|budget|amount)\s*[:\-]?\s*\$\s*([\d,]+)", re.I)
UNITS_RE = re.compile(r"\b(\d{1,5})\s*[- ]?(?:dwelling |residential |housing )?units?\b", re.I)
SQUARE_FEET_RE = re.compile(r"\b([\d,]+)\s*(?:square feet|sq\.?\s*ft\.?|sf)\b", re.I)
ADDRESS_RE = re.compile(
    r"\b\d{1,6}\s+[A-Za-z0-9.' -]{2,60}\s+(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Way|Highway|Hwy|Court|Ct)\b(?:,?\s+[A-Za-z .'-]+,?\s+CA\s+\d{5})?",
    re.I,
)
DEADLINE_RE = re.compile(r"(?:closes?|due date|deadline|proposals? due|bid opening)\s*[:\-]?\s*([^\n]{4,60})", re.I)
DATE_RE = re.compile(r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},\s+20\d{2}\b", re.I)


def _clean(value: str | None, limit: int = 240) -> str | None:
    if not value:
        return None
    compact = re.sub(r"\s+", " ", value).strip(" :-\t")
    return compact[:limit] or None


def _labeled_value(text: str, labels: tuple[str, ...]) -> str | None:
    alternatives = "|".join(re.escape(label) for label in labels)
    match = re.search(rf"(?:^|\n)\s*(?:{alternatives})\s*[:\-]\s*([^\n]{{2,240}})", text, re.I)
    return _clean(match.group(1)) if match else None


def _classify(text: str) -> tuple[SignalType, list[str]]:
    lowered = text.lower()
    hits = {
        category: [pattern for pattern in patterns if pattern in lowered]
        for category, patterns in CATEGORY_PATTERNS.items()
    }
    category, matched = max(hits.items(), key=lambda item: len(item[1]))
    return (category, matched) if matched else (SignalType.OTHER, [])


def _excerpt(text: str, keywords: list[str], limit: int = 600) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    lowered = compact.lower()
    positions = [lowered.find(keyword) for keyword in keywords if lowered.find(keyword) >= 0]
    start = max(0, (min(positions) if positions else 0) - 140)
    excerpt = compact[start : start + limit]
    return ("…" if start else "") + excerpt + ("…" if start + limit < len(compact) else "")


def _integer_match(pattern: re.Pattern[str], text: str) -> int | None:
    match = pattern.search(text)
    return int(match.group(1).replace(",", "")) if match else None


def extract_opportunity(document: CrawledDocument, source: SourceSpec) -> Opportunity | None:
    text = f"{document.title}\n{document.text}"
    lowered = text.lower()
    requested_hits = [keyword for keyword in source.keywords if keyword in lowered]
    signal_type, category_hits = _classify(text)
    matched = sorted(set(requested_hits + category_hits))
    if not matched:
        return None

    values = {name: _labeled_value(text, labels) for name, labels in LABELS.items()}
    address_match = ADDRESS_RE.search(text)
    address = _clean(address_match.group(0)) if address_match else None
    deadline_match = DEADLINE_RE.search(text)
    date_match = DATE_RE.search(text)
    project_value = _integer_match(MONEY_RE, text)
    units = _integer_match(UNITS_RE, text)
    square_feet = _integer_match(SQUARE_FEET_RE, text)
    phase = next((name for name, terms in PHASE_PATTERNS if any(term in lowered for term in terms)), None)
    trades = sorted(
        trade for trade, terms in TRADE_PATTERNS.items() if any(term in lowered for term in terms)
    )
    title = values["project_name"] or _clean(document.title) or "Public opportunity"
    evidence_excerpt = _excerpt(document.text, matched)
    now = datetime.now(timezone.utc)

    structured_count = sum(
        value is not None
        for value in [address, project_value, units, square_feet, phase, values["applicant"], values["developer"], values["architect"], values["contractor"]]
    )
    confidence = min(0.96, 0.42 + 0.06 * len(matched) + 0.035 * structured_count)
    if signal_type != SignalType.OTHER:
        confidence += 0.08

    summary_parts = [evidence_excerpt]
    if phase:
        summary_parts.insert(0, f"Detected phase: {phase.replace('_', ' ')}.")

    return Opportunity(
        id=Opportunity.identity_for(source.jurisdiction, document.url, title, address),
        source_id=source.id,
        source_name=source.name,
        jurisdiction=source.jurisdiction,
        signal_type=signal_type,
        title=title,
        summary=" ".join(summary_parts),
        project_name=values["project_name"],
        address=address,
        applicant=values["applicant"],
        developer=values["developer"],
        architect=values["architect"],
        contractor=values["contractor"],
        project_value=project_value,
        units=units,
        square_feet=square_feet,
        event_date=date_match.group(0) if date_match else None,
        deadline=_clean(deadline_match.group(1), 80) if deadline_match else None,
        phase=phase,
        relevant_trades=trades,
        evidence_url=document.url,
        evidence_excerpt=evidence_excerpt,
        document_hash=document.content_hash,
        matched_keywords=matched,
        confidence=round(min(confidence, 0.99), 2),
        first_seen_at=now,
        last_seen_at=now,
    )

