"""Read-only discovery probe for Humboldt County's public Accela portal.

The probe performs bounded GET requests and only the WebForms postbacks needed
to navigate into the public Building and Planning search screens. It does not
submit search criteria, collect permit records, or expose hidden token values.
"""
from __future__ import annotations

import asyncio
import json
import re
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
USER_AGENT = "PermitSignal/0.2 (public records discovery; read-only)"


class PortalProbeError(RuntimeError):
    """Raised when the public portal cannot be safely inspected."""


def _same_agency_url(base_url: str, href: str) -> str | None:
    absolute = urljoin(base_url, href)
    parsed = urlparse(absolute)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() != PORTAL_HOST:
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
            r"__doPostBack\('([^']+)','([^']*)'\)", postback_source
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
        postback = re.search(
        postback = re.search(r"__doPostBack\('([^']+)','([^']*)'\)", source)
        )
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
            r"WebForm_DoPostBackWithOptions\(new WebForm_PostBackOptions\('([^']+)'",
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

    parsed_origin = urlparse(page_url)
    headers = {
        "Referer": page_url,
        "Origin": f"{parsed_origin.scheme}://{parsed_origin.netloc}",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    redirect_to: str | None = None
    result: tuple[str, str, int] | None = None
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


async def probe_humboldt_portal() -> dict:
    """Inspect the landing page, then navigate into two public search modules."""
    start = validate_public_url(PORTAL_HOME)
    timeout = httpx.Timeout(20.0, connect=10.0)
    limits = httpx.Limits(max_connections=1, max_keepalive_connections=1)
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html"}
    pages: list[dict] = []
    errors: list[str] = []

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
                        client,
                        landing_url,
                        landing_html,
                        item["target"],
                        item["argument"],
                    )
                    metadata = parse_portal_page(page_url, page_html, status)
                    metadata["navigated_module"] = item["module"]
                    metadata["navigation_link"] = item["link_label"]
                    pages.append(metadata)
                    if metadata["error"]:
                        errors.append(f"{page_url}: {metadata['error']}")
                    if metadata["http_status"] >= 400:
                        errors.append(f"{page_url}: HTTP {metadata['http_status']}")
                except Exception as exc:
                    errors.append(
                        f"{item['module']}: {type(exc).__name__}: {exc}"
                    )
        except Exception as exc:
            errors.append(f"{start}: {type(exc).__name__}: {exc}")

    portal_detected = any(page["portal_detected"] for page in pages)
    search_pages = sum(page["search_page_detected"] for page in pages)
    return {
        "jurisdiction": "Humboldt County, California",
        "probe_mode": "bounded GET plus public module-navigation postbacks; no search criteria submitted",
        "portal_home": PORTAL_HOME,
        "pages_checked": len(pages),
        "portal_detected": portal_detected,
        "search_pages_detected": search_pages,
        "pages": pages,
        "errors": errors,
        "status": "success" if portal_detected and search_pages >= 1 and not errors else "needs_review",
    }


async def _main() -> int:
    try:
        result = await probe_humboldt_portal()
    except Exception as exc:
        result = {
            "jurisdiction": "Humboldt County, California",
            "probe_mode": "bounded GET plus public module-navigation postbacks; no search criteria submitted",
            "status": "failed",
            "errors": [f"{type(exc).__name__}: {exc}"],
        }
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "success" else 1


def main() -> None:
    raise SystemExit(asyncio.run(_main()))


if __name__ == "__main__":
    main()
