"""Read-only discovery probe for Humboldt County's public Accela portal.

The probe performs bounded GET requests and only the WebForms postbacks needed
to navigate into the public Building and Planning search screens. It does not
submit search criteria, collect permit records, or expose hidden token values.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import date, timedelta
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .security import validate_public_url

PORTAL_HOME = "https://aca-prod.accela.com/HUMBOLDT/Default.aspx"
PORTAL_HOST = "aca-prod.accela.com"
AGENCY_PREFIX = "/HUMBOLDT/"
MAX_PAGES = 5  # Keep the discovery run deliberately small and sequential.
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
REDIRECT_LIMIT = 5
USER_AGENT = "PermitSignal/0.3 (public records research; no account access)"
MIN_REQUEST_INTERVAL_SECONDS = 1.5
_LAST_REQUEST_AT = 0.0


async def _polite_wait() -> None:
    """Keep sequential requests to the public ACA host at a conservative pace."""
    global _LAST_REQUEST_AT
    elapsed = time.monotonic() - _LAST_REQUEST_AT
    if elapsed < MIN_REQUEST_INTERVAL_SECONDS:
        await asyncio.sleep(MIN_REQUEST_INTERVAL_SECONDS - elapsed)
    _LAST_REQUEST_AT = time.monotonic()


class PortalProbeError(RuntimeError):
    """Raised when the public portal cannot be safely inspected."""


def _same_agency_url(base_url: str, href: str) -> str | None:
    absolute = urljoin(base_url, href)
    parsed = urlparse(absolute)
    try:
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme != "https"
        or (parsed.hostname or "").lower() != PORTAL_HOST
        or parsed.username
        or parsed.password
        or port not in {None, 443}
        or "\\" in parsed.path
        or re.search(r"%2e|%2f|%5c", parsed.path, re.I)
        or any(part in {".", ".."} for part in parsed.path.split("/"))
    ):
        return None
    if not parsed.path.upper().startswith(AGENCY_PREFIX):
        return None
    # URL syntax and agency scope are checked here. DNS/public-address
    # validation is deliberately deferred to the actual request so parsing
    # saved HTML fixtures never depends on live DNS.
    return absolute


def _control_metadata(form) -> list[dict[str, str]]:
    controls: list[dict[str, str]] = []
    for element in form.find_all(["input", "select", "textarea", "button"]):
        name = (element.get("name") or "").strip()
        control_id = (element.get("id") or "").strip()
        if not name and not control_id:
            continue
        item = {
            "tag": element.name,
            "name": name,
            "id": control_id,
        }
        if element.name == "input":
            item["type"] = (element.get("type") or "text").lower()
        elif element.name == "button":
            item["type"] = (element.get("type") or "submit").lower()
        controls.append(item)
    return controls


def module_search_postbacks(soup: BeautifulSoup) -> list[dict[str, str]]:
    """Resolve module labels to their public Search links and WebForms targets."""
    results: list[dict[str, str]] = []
    module_pattern = re.compile(
        r"TabDataList_TabsDataList_ctl(\d+)_lblModuleName$", re.I
    )
    for module_label in soup.find_all("span", id=module_pattern):
        match = module_pattern.search(module_label.get("id", ""))
        if not match:
            continue
        index = match.group(1)
        module_name = re.sub(r"\s+", " ", module_label.get_text(" ", strip=True))
        container_id = (
            f"ctl00_PlaceHolderMain_TabDataList_TabsDataList_ctl{index}_LinksDataList"
        )
        container = soup.find(id=container_id)
        if not container:
            continue
        for link in container.find_all("a", href=True):
            link_label = re.sub(r"\s+", " ", link.get_text(" ", strip=True))
            if not any(term in link_label.lower() for term in (
                "search applications", "search cases", "search records",
            )):
                continue
            postback = re.search(
                r"__doPostBack\('([^']+)','([^']*)'\)", link.get("href", "")
            )
            if postback:
                results.append({
                    "module": module_name,
                    "link_label": link_label,
                    "target": postback.group(1),
                    "argument": postback.group(2),
                })
    return results


def parse_portal_page(url: str, html: str, status_code: int = 200) -> dict:
    """Extract safe structural metadata; never return input values or page text."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    page_text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    lowered = page_text.lower()

    error_node = soup.find(id=re.compile(r"systemErrorMessage_lblMessage$", re.I))
    error_text = error_node.get_text(" ", strip=True) if error_node else ""
    if not error_text and "an error has occurred" in lowered:
        error_text = "Portal page contains an Accela error marker"

    forms = []
    for form in soup.find_all("form"):
        action = _same_agency_url(url, form.get("action") or url)
        forms.append({
            "action": action,
            "method": (form.get("method") or "get").lower(),
            "controls": _control_metadata(form),
        })

    tab_elements = []
    for element in soup.find_all(id=re.compile(r"TabDataList", re.I)):
        label = re.sub(r"\s+", " ", element.get_text(" ", strip=True))
        if label:
            tab_elements.append({
                "tag": element.name,
                "id": (element.get("id") or "")[:160],
                "label": label[:180],
                "class": " ".join(element.get("class") or [])[:160],
            })

    candidates: dict[str, dict[str, str]] = {}
    navigation_candidates: list[dict[str, str | None]] = []
    for element in soup.find_all(["a", "button", "input"]):
        label = re.sub(
            r"\s+", " ",
            element.get_text(" ", strip=True) or element.get("value") or element.get("title") or "",
        )
        lowered_label = label.lower()
        if not any(term in lowered_label for term in (
            "building", "planning", "search records", "search applications",
        )):
            continue

        href = (element.get("href") or "").strip()
        onclick = (element.get("onclick") or "").strip()
        postback_source = href if href.lower().startswith("javascript:") else onclick
        postback = re.search(r"__doPostBack\('([^']+)','([^']*)'\)", postback_source)
        safe_url = _same_agency_url(url, href) if href else None
        parent_chain = []
        parent = element.parent
        for _ in range(3):
            if not getattr(parent, "name", None):
                break
            parent_chain.append({
                "tag": parent.name,
                "id": (parent.get("id") or "")[:100],
                "class": " ".join(parent.get("class") or [])[:160],
                "onclick": (parent.get("onclick") or "")[:240],
                "data": {
                    key: str(value)[:160]
                    for key, value in parent.attrs.items()
                    if key.startswith("data-")
                },
            })
            parent = parent.parent
        navigation_candidates.append({
            "label": label[:120],
            "control": element.name,
            "id": (element.get("id") or "")[:100],
            "class": " ".join(element.get("class") or [])[:160],
            "href_attribute": href[:300] or None,
            "onclick_attribute": onclick[:300] or None,
            "navigation_type": (
                "same_agency_url" if safe_url else
                "webforms_postback" if postback else
                "other"
            ),
            "url": safe_url,
            "postback_target": postback.group(1) if postback else None,
            "postback_argument": postback.group(2) if postback else None,
            "parent_chain": parent_chain,
        })
        if safe_url:
            candidates[safe_url] = {"label": label[:120], "url": safe_url}

    search_actions = []
    for element in soup.find_all(["a", "button", "input"]):
        label = re.sub(
            r"\s+", " ",
            element.get_text(" ", strip=True) or element.get("value") or element.get("title") or "",
        )
        href = (element.get("href") or "").strip()
        onclick = (element.get("onclick") or "").strip()
        element_type = (element.get("type") or "").lower()
        if "search" not in label.lower() and element_type not in {"submit", "image"}:
            continue
        source = href if href.lower().startswith("javascript:") else onclick
        postback = re.search(r"__doPostBack\('([^']+)','([^']*)'\)", source)
        webform = re.search(
            r"""WebForm_DoPostBackWithOptions\(new WebForm_PostBackOptions\(["']([^"']+)["']""",
            source,
        )
        search_actions.append({
            "label": label[:100],
            "control": element.name,
            "id": (element.get("id") or "")[:120],
            "name": (element.get("name") or "")[:160],
            "type": element_type or None,
            "href": href[:400] or None,
            "onclick": onclick[:400] or None,
            "postback_target": (
                postback.group(1) if postback else webform.group(1) if webform else None
            ),
            "postback_argument": postback.group(2) if postback else None,
        })

    is_portal = (
        "accela" in title.lower()
        or "citizen portal" in lowered
        or "citizen access" in lowered
    )
    is_search_page = (
        "search for records" in lowered
        or "search for projects" in lowered
        or any(
            "txtgsstartdate" in control["name"].lower()
            or "txtrecordnumber" in control["name"].lower()
            for form in forms for control in form["controls"]
        )
    )

    return {
        "url": url,
        "http_status": status_code,
        "title": title[:200],
        "portal_detected": is_portal,
        "search_page_detected": is_search_page,
        "error": error_text[:300] or None,
        "forms": forms,
        "candidate_search_links": sorted(candidates.values(), key=lambda item: item["label"]),
        "navigation_candidates": navigation_candidates,
        "tab_elements": tab_elements,
        "module_search_postbacks": module_search_postbacks(soup),
        "search_actions": search_actions,
    }


async def _read_bounded(client: httpx.AsyncClient, url: str) -> tuple[str, str, int]:
    current = validate_public_url(url)
    for _ in range(REDIRECT_LIMIT + 1):
        await _polite_wait()
        async with client.stream("GET", current, follow_redirects=False) as response:
            if response.is_redirect:
                location = response.headers.get("location")
                if not location:
                    raise PortalProbeError("Portal redirect did not include a location")
                next_url = _same_agency_url(current, location)
                if not next_url:
                    raise PortalProbeError("Portal redirected outside the Humboldt ACA host/path")
                current = next_url
                continue
            response.raise_for_status()
            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > MAX_RESPONSE_BYTES:
                    raise PortalProbeError(
                        f"Portal page exceeded the {MAX_RESPONSE_BYTES}-byte probe limit"
                    )
                chunks.append(chunk)
            encoding = response.encoding or "utf-8"
            body = b"".join(chunks).decode(encoding, errors="replace")
            return str(response.url), body, response.status_code
    raise PortalProbeError("Portal exceeded the redirect limit")


async def _submit_navigation_postback(
    client: httpx.AsyncClient,
    page_url: str,
    html: str,
    target: str,
    argument: str,
    extra_fields: dict[str, str] | None = None,
) -> tuple[str, str, int]:
    """Navigate to a public module search page without submitting search criteria."""
    soup = BeautifulSoup(html, "html.parser")
    form = soup.find("form")
    if form is None:
        raise PortalProbeError("Portal page did not contain a WebForms form")
    action = _same_agency_url(page_url, form.get("action") or page_url)
    if not action:
        raise PortalProbeError("WebForms form action is outside the Humboldt ACA path")
    action = validate_public_url(action)

    payload: dict[str, str] = {}
    for field in form.find_all("input", {"type": "hidden"}):
        name = (field.get("name") or "").strip()
        if name:
            payload[name] = field.get("value", "")
    payload["__EVENTTARGET"] = target
    payload["__EVENTARGUMENT"] = argument
    if extra_fields:
        payload.update(extra_fields)

    parsed_origin = urlparse(page_url)
    headers = {
        "Referer": page_url,
        "Origin": f"{parsed_origin.scheme}://{parsed_origin.netloc}",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    redirect_to: str | None = None
    result: tuple[str, str, int] | None = None
    await _polite_wait()
    async with client.stream(
        "POST", action, data=payload, headers=headers, follow_redirects=False
    ) as response:
        if response.is_redirect:
            if response.status_code in {307, 308}:
                raise PortalProbeError("Portal returned a method-preserving redirect")
            location = response.headers.get("location")
            redirect_to = _same_agency_url(action, location or "")
            if not redirect_to:
                raise PortalProbeError("WebForms navigation redirected outside Humboldt ACA")
        else:
            response.raise_for_status()
            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > MAX_RESPONSE_BYTES:
                    raise PortalProbeError(
                        f"Portal page exceeded the {MAX_RESPONSE_BYTES}-byte probe limit"
                    )
                chunks.append(chunk)
            encoding = response.encoding or "utf-8"
            body = b"".join(chunks).decode(encoding, errors="replace")
            result = (str(response.url), body, response.status_code)

    if redirect_to:
        return await _read_bounded(client, validate_public_url(redirect_to))
    if result is None:
        raise PortalProbeError("WebForms navigation returned no response body")
    return result


def _date_search_fields(html: str, start: date, end: date) -> dict[str, str]:
    """Find the real date field names in the current module form."""
    soup = BeautifulSoup(html, "html.parser")
    start_field = soup.find("input", attrs={"name": re.compile(r"txtGSStartDate$")})
    end_field = soup.find("input", attrs={"name": re.compile(r"txtGSEndDate$")})
    if not start_field or not start_field.get("name"):
        raise PortalProbeError("Search form has no opening-date start field")
    if not end_field or not end_field.get("name"):
        raise PortalProbeError("Search form has no opening-date end field")
    return {
        start_field["name"]: start.strftime("%m/%d/%Y"),
        end_field["name"]: end.strftime("%m/%d/%Y"),
    }


def _summarize_result_grid(html: str) -> dict:
    """Return counts and column mapping only; never return individual record data."""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id=re.compile(r"gdvPermitList|dgvPermitList", re.I))
    if table is None:
        no_results = "your search returned no results" in soup.get_text(" ", strip=True).lower()
        return {
            "grid_found": False,
            "no_results_notice": no_results,
            "first_page_rows": 0,
            "portal_total": 0 if no_results else None,
            "portal_total_capped": False,
            "header_columns": [],
            "mapped_columns": {},
            "next_page_available": False,
        }

    header = next((row for row in table.find_all("tr") if row.find("th")), None)
    if header is None:
        return {
            "grid_found": True,
            "no_results_notice": False,
            "first_page_rows": 0,
            "portal_total": None,
            "portal_total_capped": False,
            "header_columns": [],
            "mapped_columns": {},
            "next_page_available": False,
            "parse_warning": "Result grid did not contain a header row",
        }

    headers = [
        re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).strip()
        for cell in header.find_all(["th", "td"])
    ]
    needles = {
        "record number": "permit_number",
        "permit number": "permit_number",
        "record id": "permit_number",
        "application number": "permit_number",
        "expiration date": "expiration_date",
        "file date": "file_date",
        "opened": "file_date",
        "date": "file_date",
        "record type": "record_type",
        "permit type": "record_type",
        "type": "record_type",
        "status": "status",
        "description": "description",
        "project name": "project_name",
        "address": "address",
        "location": "address",
        "parcel number": "parcel_number",
        "apn": "parcel_number",
        "job value": "job_value",
        "valuation": "job_value",
        "owner": "owner_name",
        "applicant": "applicant",
        "contractor": "contractor",
    }
    mapped: dict[str, str] = {}
    permit_index: int | None = None
    for index, label in enumerate(headers):
        lowered = label.lower()
        for needle, target in needles.items():
            if needle in lowered:
                mapped[label] = target
                if target == "permit_number" and permit_index is None:
                    permit_index = index
                break

    rows = header.find_next_siblings("tr")
    record_rows = []
    for row in rows:
        classes = row.get("class") or []
        if "ACA_Table_Pages" in classes or row.find("table", class_="aca_pagination"):
            continue
        cells = row.find_all("td")
        if permit_index is None or permit_index >= len(cells):
            continue
        if cells[permit_index].get_text(" ", strip=True):
            record_rows.append(row)

    toolbar_text = table.find("tr").get_text(" ", strip=True) if table.find("tr") else ""
    total_match = re.search(r"of\s+([\d,]+)(\+?)", toolbar_text, re.I)
    portal_total = int(total_match.group(1).replace(",", "")) if total_match else None
    total_capped = bool(total_match and total_match.group(2))
    pager = table.find("table", class_="aca_pagination")
    next_page_available = bool(
        pager and any(
            "next" in link.get_text(" ", strip=True).lower()
            for link in pager.find_all("a", href=True)
        )
    )
    return {
        "grid_found": True,
        "no_results_notice": False,
        "grid_id": table.get("id"),
        "first_page_rows": len(record_rows),
        "portal_total": portal_total,
        "portal_total_capped": total_capped,
        "header_columns": headers,
        "mapped_columns": mapped,
        "record_identifier_column_present": permit_index is not None,
        "next_page_available": next_page_available,
        "page_limit": 1,
    }


async def probe_humboldt_portal() -> dict:
    """Inspect two public modules and sample one bounded date window per module."""
    start = validate_public_url(PORTAL_HOME)
    timeout = httpx.Timeout(20.0, connect=10.0)
    limits = httpx.Limits(max_connections=1, max_keepalive_connections=1)
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html"}
    pages: list[dict] = []
    errors: list[str] = []
    end_date = date.today()
    start_date = end_date - timedelta(days=7)

    async with httpx.AsyncClient(timeout=timeout, limits=limits, headers=headers) as client:
        try:
            landing_url, landing_html, landing_status = await _read_bounded(client, start)
            landing = parse_portal_page(landing_url, landing_html, landing_status)
            pages.append(landing)
            if landing["error"]:
                errors.append(f"{landing_url}: {landing['error']}")

            targets = module_search_postbacks(BeautifulSoup(landing_html, "html.parser"))
            wanted_modules = {"building", "planning and administrative permits"}
            selected = [
                item for item in targets if item["module"].strip().lower() in wanted_modules
            ]
            for item in selected[:2]:
                try:
                    page_url, page_html, status = await _submit_navigation_postback(
                        client, landing_url, landing_html, item["target"], item["argument"]
                    )
                    metadata = parse_portal_page(page_url, page_html, status)
                    metadata["navigated_module"] = item["module"]
                    metadata["navigation_link"] = item["link_label"]
                    pages.append(metadata)
                    if metadata["error"]:
                        errors.append(f"{page_url}: {metadata['error']}")
                        continue

                    search_action = next(
                        (
                            action for action in metadata["search_actions"]
                            if action["id"] == "ctl00_PlaceHolderMain_btnNewSearch"
                            and action["postback_target"]
                        ),
                        None,
                    )
                    if not search_action:
                        errors.append(f"{item['module']}: public Search action target not found")
                        continue

                    date_fields = _date_search_fields(page_html, start_date, end_date)
                    result_url, result_html, result_status = await _submit_navigation_postback(
                        client,
                        page_url,
                        page_html,
                        search_action["postback_target"],
                        search_action.get("postback_argument") or "",
                        extra_fields=date_fields,
                    )
                    summary = _summarize_result_grid(result_html)
                    result_metadata = {
                        "url": result_url,
                        "http_status": result_status,
                        "navigated_module": item["module"],
                        "sample_search": {
                            "start_date": start_date.isoformat(),
                            "end_date": end_date.isoformat(),
                            "criteria": "opening date range only",
                            "page_limit": 1,
                            **summary,
                        },
                    }
                    pages.append(result_metadata)
                    if result_status >= 400:
                        errors.append(f"{result_url}: HTTP {result_status}")
                    if summary.get("parse_warning"):
                        errors.append(f"{item['module']}: {summary['parse_warning']}")
                    if summary.get("grid_found") and not summary.get(
                        "record_identifier_column_present", False
                    ):
                        errors.append(f"{item['module']}: result grid has no mapped record identifier")
                except Exception as exc:
                    errors.append(f"{item['module']}: {type(exc).__name__}: {exc}")
        except Exception as exc:
            errors.append(f"{start}: {type(exc).__name__}: {exc}")

    portal_detected = any(page.get("portal_detected") for page in pages)
    search_pages = sum(page.get("search_page_detected", False) for page in pages)
    sampled_modules = sum("sample_search" in page for page in pages)
    return {
        "jurisdiction": "Humboldt County, California",
        "probe_mode": "bounded GET, public module navigation, and one first-page date-range sample per module",
        "portal_home": PORTAL_HOME,
        "sample_date_range": {
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
        },
        "pages_checked": len(pages),
        "portal_detected": portal_detected,
        "search_pages_detected": search_pages,
        "modules_sampled": sampled_modules,
        "pages": pages,
        "errors": errors,
        "status": "success" if portal_detected and sampled_modules == 2 and not errors else "needs_review",
    }


async def _main() -> int:
    try:
        result = await probe_humboldt_portal()
    except Exception as exc:
        result = {
            "jurisdiction": "Humboldt County, California",
            "probe_mode": "bounded GET, public module navigation, and one first-page date-range sample per module",
            "status": "failed",
            "errors": [f"{type(exc).__name__}: {exc}"],
        }
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "success" else 1


def main() -> None:
    raise SystemExit(asyncio.run(_main()))


if __name__ == "__main__":
    main()
