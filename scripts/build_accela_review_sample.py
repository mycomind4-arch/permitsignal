"""Produce a small, privacy-conscious sample for human review of Accela matches."""
from __future__ import annotations

import argparse
import asyncio
from datetime import date, timedelta
import json
from pathlib import Path
import re

from permitsignal.accela import record_to_opportunity, search_humboldt_module, source_for_module


def safe_text(value: str | None, limit: int = 420) -> str | None:
    if not value:
        return None
    value = re.sub(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", "[email redacted]", value)
    value = re.sub(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b", "[phone redacted]", value)
    value = re.sub(r"(?i)\b(?:APN|parcel(?:\s+(?:number|no\.?|#))?)\s*[:#-]?\s*[A-Z0-9][A-Z0-9.-]{3,}\b", "[parcel redacted]", value)
    value = re.sub(r"(?i)\b\d{1,6}\s+(?:[A-Za-z0-9.'#-]+\s+){1,4}(?:Street|St\.?|Road|Rd\.?|Avenue|Ave\.?|Boulevard|Blvd\.?|Drive|Dr\.?|Lane|Ln\.?|Court|Ct\.?|Circle|Cir\.?|Way|Highway|Hwy\.?|Place|Pl\.?|Terrace|Ter\.?|Parkway|Pkwy\.?)\b", "[address redacted]", value)
    value = re.sub(r"(?i)\b(?:owner|applicant|contractor)\s*[:\-]\s*[^|,;]+", "[party redacted]", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit]


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--output", default="accela-review-sample.json")
    args = parser.parse_args()
    if not 1 <= args.days <= 31 or not 1 <= args.limit <= 25:
        parser.error("--days must be 1..31 and --limit must be 1..25")

    end = date.today()
    start = end - timedelta(days=args.days)
    sample: list[dict] = []
    coverage: list[dict] = []

    for module in ("Building", "Planning and Administrative Permits"):
        source = source_for_module(module)
        records, summary = await search_humboldt_module(module, start, end, max_pages=10)
        coverage.append({
            "module": module,
            "records_returned": len(records),
            "portal_total": summary.get("portal_total"),
            "pages_fetched": summary.get("pages_fetched"),
            "complete": summary.get("complete", False),
        })
        for record in records:
            opportunity = record_to_opportunity(record, source)
            sample.append({
                "module": module,
                "record_reference": record.record_id,
                "record_type": safe_text(record.record_type, 160),
                "filed_date": record.opened_date,
                "status": safe_text(record.status, 100),
                "project_title": "Withheld in review artifact; inspect public source.",
                "description": None,
                "matched_trades": opportunity.relevant_trades,
                "matched_keywords": opportunity.matched_keywords,
                "evidence_url": record.detail_url,
            })

    sample.sort(key=lambda item: (item["filed_date"] or "", item["module"], item["record_reference"]), reverse=True)
    payload = {
        "report_type": "humboldt_accela_human_review_sample",
        "date_range": {"start": start.isoformat(), "end": end.isoformat()},
        "sample_limit": args.limit,
        "sample_count": min(args.limit, len(sample)),
        "coverage": coverage,
        "records": sample[:args.limit],
        "privacy_note": "Free-text project titles and descriptions are withheld because public record titles can contain individual names. Applicant/owner fields, parcel numbers, and full addresses are excluded. Only structured record metadata, trade matches, record reference, and public evidence URL are included.",
        "review_note": "This is a review sample, not a completeness claim. Check relevance and trade labels against each public evidence page.",
    }
    Path(args.output).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": args.output,
        "sample_count": payload["sample_count"],
        "coverage": coverage,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
