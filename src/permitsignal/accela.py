"""Humboldt County Accela public-record search and normalization."""
from __future__ import annotations

from datetime import date, datetime, timezone
from hashlib import sha256
import re
from typing import Literal
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel

from .accela_probe import (
    PORTAL_HOME, USER_AGENT, _date_search_fields, _read_bounded,
    _submit_navigation_postback, _summarize_result_grid,
    module_search_postbacks, parse_portal_page,
)
from .extractor import TRADE_PATTERNS
from .models import Opportunity, SignalType, SourceSpec, SourceType

AccelaModule = Literal["Building", "Planning and Administrative Permits"]


class AccelaParseError(ValueError):
    """The public portal response did not match the expected Accela structure."""


class AccelaRecord(BaseModel):
    module: AccelaModule
    record_id: str
    record_type: str | None = None
    opened_date: str | None = None
    expiration_date: str | None = None
    status: str | None = None
    project_name: str | None = None
    description: str | None = None
    address: str | None = None
    parcel_number: str | None = None
    detail_url: str
    source_url: str
    evidence_excerpt: str
    content_hash: str


def _date_value(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    for pattern in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, pattern).date().isoformat()
        except ValueError:
            pass
    return value or None


def _column_map(headers: list[str]) -> dict[int, str]:
    patterns = (
        ("record number", "record_id"), ("permit number", "record_id"),
        ("record id", "record_id"), ("application number", "record_id"),
        ("expiration date", "expiration_date"), ("file date", "opened_date"),
        ("opened", "opened_date"), ("date", "opened_date"),
        ("record type", "record_type"), ("permit type", "record_type"),
        ("type", "record_type"), ("status", "status"),
        ("description", "description"), ("project name", "project_name"),
        ("address", "address"), ("location", "address"),
        ("parcel number", "parcel_number"), ("apn", "parcel_number"),
    )
    result: dict[int, str] = {}
    for index, label in enumerate(headers):
        lowered = re.sub(r"\s+", " ", label).strip().lower()
        for needle, field in patterns:
            if needle in lowered:
                result.setdefault(index, field)
                break
    return result


def parse_accela_grid(html: str, page_url: str, module: AccelaModule) -> list[AccelaRecord]:
    """Parse result rows by header label, preserving source evidence and detail links."""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id=re.compile(r"gdvPermitList|dgvPermitList", re.I))
    if table is None:
        if "your search returned no results" in soup.get_text(" ", strip=True).lower():
            return []
        raise AccelaParseError("Accela result grid was not found")

    header = next((row for row in table.find_all("tr") if row.find("th")), None)
    if header is None:
        raise AccelaParseError("Accela result grid has no header row")
    headers = [
        re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).strip()
        for cell in header.find_all(["th", "td"])
    ]
    columns = _column_map(headers)
    record_index = next((i for i, field in columns.items() if field == "record_id"), None)
    if record_index is None:
        raise AccelaParseError("Accela result grid has no recognized record-number column")

    records: list[AccelaRecord] = []
    for row in header.find_next_siblings("tr"):
        if "ACA_Table_Pages" in (row.get("class") or []) or row.find("table", class_="aca_pagination"):
            continue
        cells = row.find_all("td", recursive=False)
        if record_index >= len(cells):
            continue
        raw: dict[str, str] = {}
        for index, cell in enumerate(cells):
            field = columns.get(index)
            if field:
                raw[field] = re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).strip()
        record_id = raw.get("record_id", "").strip()
        if not record_id:
            continue

        link = cells[record_index].find("a", href=True)
        detail_url = urljoin(page_url, link["href"]) if link else page_url
        opened = _date_value(raw.get("opened_date"))
        expiration = _date_value(raw.get("expiration_date"))
        parts = [
            record_id, raw.get("record_type"), raw.get("project_name"),
            raw.get("description"), raw.get("address"), raw.get("status"),
            opened, expiration, raw.get("parcel_number"),
        ]
        excerpt = " | ".join(value for value in parts if value)[:900]
        digest = sha256("|".join(value or "" for value in parts).encode()).hexdigest()
        records.append(AccelaRecord(
            module=module,
            record_id=record_id,
            record_type=raw.get("record_type") or None,
            opened_date=opened,
            expiration_date=expiration,
            status=raw.get("status") or None,
            project_name=raw.get("project_name") or None,
            description=raw.get("description") or None,
            address=raw.get("address") or None,
            parcel_number=raw.get("parcel_number") or None,
            detail_url=detail_url,
            source_url=page_url,
            evidence_excerpt=excerpt,
            content_hash=digest,
        ))
    return records


def source_for_module(module: AccelaModule) -> SourceSpec:
    building = module == "Building"
    return SourceSpec(
        id="humboldt-accela-building" if building else "humboldt-accela-planning",
        name=("Humboldt County Accela — Building" if building
              else "Humboldt County Accela — Planning and Administrative Permits"),
        jurisdiction="Humboldt County, California",
        source_type=SourceType.PERMITS if building else SourceType.PLANNING,
        urls=[(
            "https://aca-prod.accela.com/HUMBOLDT/Cap/CapHome.aspx?module=Building&TabName=Building"
            if building else
            "https://aca-prod.accela.com/HUMBOLDT/Cap/CapHome.aspx?module=Planning&TabName=Planning"
        )],
        keywords=(
            ["building permit", "permit application", "residential", "commercial", "project"]
            if building else
            ["planning", "public hearing", "site plan", "subdivision", "development", "project"]
        ),
        active=True,
        max_pages=10,
    )


def record_to_opportunity(record: AccelaRecord, source: SourceSpec) -> Opportunity:
    signal_type = SignalType.PERMIT if record.module == "Building" else SignalType.PLANNING
    searchable = " ".join(
        value for value in (
            record.record_type, record.project_name, record.description,
            record.address, record.status,
        ) if value
    ).lower()
    matched = sorted(keyword for keyword in source.keywords if keyword in searchable)
    trades = sorted(
        trade for trade, terms in TRADE_PATTERNS.items()
        if any(term in searchable for term in terms)
    )
    title = record.project_name or record.description or f"{record.record_type or 'Public record'} {record.record_id}"
    summary = [f"Public Accela {record.module} record {record.record_id}."]
    if record.record_type:
        summary.append(f"Type: {record.record_type}.")
    if record.status:
        summary.append(f"Source status: {record.status}.")
    if record.opened_date:
        summary.append(f"Opened: {record.opened_date}.")
    if record.description:
        summary.append(record.description)
    if record.address:
        summary.append(f"Location: {record.address}.")
    now = datetime.now(timezone.utc)
    confidence = 0.86 if record.detail_url and record.record_type and record.status else 0.78
    return Opportunity(
        id=Opportunity.identity_for(source.jurisdiction, record.detail_url, title, record.address),
        source_id=source.id,
        source_name=source.name,
        jurisdiction=source.jurisdiction,
        signal_type=signal_type,
        title=title,
        summary=" ".join(summary),
        project_name=record.project_name,
        address=record.address,
        event_date=record.opened_date,
        relevant_trades=trades,
        evidence_url=record.detail_url,
        evidence_excerpt=record.evidence_excerpt,
        document_hash=record.content_hash,
        matched_keywords=matched,
        confidence=confidence,
        first_seen_at=now,
        last_seen_at=now,
        external_record_id=record.record_id,
        raw_record_status=record.status,
        record_type=record.record_type,
        source_system="Accela Citizen Access",
        filed_date=record.opened_date,
        expiration_date=record.expiration_date,
        parcel_number=record.parcel_number,
    )


def _next_page_postback(html: str) -> tuple[str, str] | None:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id=re.compile(r"gdvPermitList|dgvPermitList", re.I))
    pager = table.find("table", class_="aca_pagination") if table else None
    if not pager:
        return None
    for link in pager.find_all("a", href=True):
        label = link.get_text(" ", strip=True).lower()
        if "next" not in label and ">" not in label:
            continue
        match = re.search(
            r"__doPostBack\\('([^']+)','([^']*)'\\)", link.get("href", "")
        )
        if match:
            return match.group(1), match.group(2)
    return None


async def search_humboldt_module(
    module: AccelaModule,
    start_date: date,
    end_date: date,
    max_pages: int = 10,
) -> tuple[list[AccelaRecord], dict]:
    """Search one public module and follow real WebForms pagination up to max_pages."""
    if start_date > end_date:
        raise ValueError("start_date must be on or before end_date")
    if not 1 <= max_pages <= 100:
        raise ValueError("max_pages must be between 1 and 100")

    timeout = httpx.Timeout(20.0, connect=10.0)
    limits = httpx.Limits(max_connections=1, max_keepalive_connections=1)
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html"}
    async with httpx.AsyncClient(timeout=timeout, limits=limits, headers=headers) as client:
        landing_url, landing_html, _ = await _read_bounded(client, PORTAL_HOME)
        targets = module_search_postbacks(BeautifulSoup(landing_html, "html.parser"))
        target = next((item for item in targets if item["module"] == module), None)
        if not target:
            raise AccelaParseError(f"Public module navigation not found: {module}")
        search_url, search_html, status = await _submit_navigation_postback(
            client, landing_url, landing_html, target["target"], target["argument"]
        )
        page = parse_portal_page(search_url, search_html, status)
        if page["error"]:
            raise AccelaParseError(page["error"])
        action = next((
            item for item in page["search_actions"]
            if item["id"] == "ctl00_PlaceHolderMain_btnNewSearch" and item["postback_target"]
        ), None)
        if not action:
            raise AccelaParseError(f"Search action not found for module: {module}")
        fields = _date_search_fields(search_html, start_date, end_date)
        result_url, result_html, result_status = await _submit_navigation_postback(
            client, search_url, search_html, action["postback_target"],
            action.get("postback_argument") or "", extra_fields=fields,
        )
        if result_status >= 400:
            raise AccelaParseError(f"Accela returned HTTP {result_status}")

        records: list[AccelaRecord] = []
        seen_ids: set[str] = set()
        first_summary: dict | None = None
        pages_fetched = 0
        for page_number in range(max_pages):
            page_summary = _summarize_result_grid(result_html)
            if first_summary is None:
                first_summary = page_summary
            page_records = parse_accela_grid(result_html, result_url, module)
            for record in page_records:
                if record.record_id not in seen_ids:
                    seen_ids.add(record.record_id)
                    records.append(record)
            pages_fetched += 1

            portal_total = first_summary.get("portal_total")
            capped = first_summary.get("portal_total_capped", False)
            if portal_total is not None and not capped and len(records) >= portal_total:
                break
            if not page_summary.get("next_page_available"):
                break
            next_target = _next_page_postback(result_html)
            if not next_target:
                break
            result_url, result_html, result_status = await _submit_navigation_postback(
                client, result_url, result_html, next_target[0], next_target[1]
            )
            if result_status >= 400:
                raise AccelaParseError(f"Accela pagination returned HTTP {result_status}")

        summary = first_summary or {}
        portal_total = summary.get("portal_total")
        summary.update({
            "module": module,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "page_limit": max_pages,
            "pages_fetched": pages_fetched,
            "records_parsed": len(records),
            "complete": (
                portal_total is not None
                and not summary.get("portal_total_capped", False)
                and len(records) == portal_total
            ),
        })
        return records, summary
