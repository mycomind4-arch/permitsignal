from datetime import datetime, timezone
from enum import StrEnum
from hashlib import sha256
import re

from pydantic import BaseModel, Field, HttpUrl, field_validator


class SourceType(StrEnum):
    PERMITS = "permits"
    BIDS = "bids"
    PLANNING = "planning"
    ZONING = "zoning"
    LICENSES = "licenses"
    FILINGS = "filings"
    TRANSFERS = "transfers"
    PURCHASING = "purchasing"
    MIXED = "mixed"


class SignalType(StrEnum):
    PERMIT = "permit"
    BID = "bid"
    PLANNING = "planning"
    ZONING = "zoning"
    DEVELOPMENT = "development"
    LICENSE = "license"
    PROPERTY_TRANSFER = "property_transfer"
    BUSINESS_FILING = "business_filing"
    OTHER = "other"


class OpportunityState(StrEnum):
    NEW = "new"
    UPDATED = "updated"
    UNCHANGED = "unchanged"


class SourceSpec(BaseModel):
    id: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9-]+$")
    name: str = Field(min_length=2, max_length=160)
    jurisdiction: str = Field(min_length=2, max_length=160)
    source_type: SourceType = SourceType.MIXED
    urls: list[HttpUrl] = Field(min_length=1, max_length=20)
    keywords: list[str] = Field(default_factory=list, max_length=80)
    active: bool = True
    max_pages: int = Field(default=10, ge=1, le=100)

    @field_validator("keywords")
    @classmethod
    def normalize_keywords(cls, values: list[str]) -> list[str]:
        return sorted({value.strip().lower() for value in values if value.strip()})


class IngestRequest(BaseModel):
    source: SourceSpec
    max_pages: int | None = Field(default=None, ge=1, le=100)
    force: bool = False


class CrawledDocument(BaseModel):
    url: str
    title: str
    text: str
    content_type: str
    discovered_links: list[str] = Field(default_factory=list)
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def content_hash(self) -> str:
        normalized = re.sub(r"\s+", " ", self.text).strip()
        title = re.sub(r"\s+", " ", self.title).strip()
        material = f"{title}\n{normalized}"
        return sha256(material.encode("utf-8")).hexdigest()


class Opportunity(BaseModel):
    id: str
    source_id: str
    source_name: str
    jurisdiction: str
    signal_type: SignalType
    title: str
    summary: str
    project_name: str | None = None
    address: str | None = None
    applicant: str | None = None
    developer: str | None = None
    architect: str | None = None
    contractor: str | None = None
    # Source-record facts kept separate from inferred opportunity phase/matching.
    external_record_id: str | None = None
    raw_record_status: str | None = None
    record_type: str | None = None
    source_system: str | None = None
    filed_date: str | None = None
    expiration_date: str | None = None
    parcel_number: str | None = None
    project_value: int | None = Field(default=None, ge=0)
    units: int | None = Field(default=None, ge=0)
    square_feet: int | None = Field(default=None, ge=0)
    event_date: str | None = None
    deadline: str | None = None
    phase: str | None = None
    relevant_trades: list[str] = Field(default_factory=list)
    evidence_url: str
    evidence_excerpt: str
    document_hash: str
    matched_keywords: list[str]
    confidence: float = Field(ge=0, le=1)
    state: OpportunityState = OpportunityState.NEW
    first_seen_at: datetime
    last_seen_at: datetime

    @classmethod
    def identity_for(
        cls, jurisdiction: str, evidence_url: str, title: str, address: str | None
    ) -> str:
        material = "|".join(
            [jurisdiction.lower(), evidence_url.lower(), title.lower(), (address or "").lower()]
        )
        return sha256(material.encode("utf-8")).hexdigest()[:24]


class IngestResponse(BaseModel):
    run_id: str
    source: SourceSpec
    documents_processed: int
    documents_unchanged: int
    opportunities_found: int
    opportunities: list[Opportunity]
    errors: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    environment: str
    engines: dict[str, bool]

