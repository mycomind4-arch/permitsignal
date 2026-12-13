from datetime import date

from permitsignal.accela_probe import (
    _date_search_fields,
    _same_agency_url,
    _summarize_result_grid,
    parse_portal_page,
)


HOME = """
<html><head><title>Accela Citizen Access</title></head><body>
<h1>Welcome to the Citizen Portal</h1>
<span id="ctl00_PlaceHolderMain_TabDataList_TabsDataList_ctl02_lblModuleName">Planning and Administrative Permits</span>
<span id="ctl00_PlaceHolderMain_TabDataList_TabsDataList_ctl02_LinksDataList">
  <a href="javascript:__doPostBack('planningSearchTarget','')">Search Cases</a>
</span>
<span id="ctl00_PlaceHolderMain_TabDataList_TabsDataList_ctl03_lblModuleName">Building</span>
<span id="ctl00_PlaceHolderMain_TabDataList_TabsDataList_ctl03_LinksDataList">
  <a href="javascript:__doPostBack('buildingSearchTarget','')">Search Applications</a>
</span>
<a href="/HUMBOLDT/Cap/CapHome.aspx?TabName=Home&amp;module=Building">
  Building Search Applications
</a>
<a href="/HUMBOLDT/Cap/CapHome.aspx?TabName=Home&amp;module=Planning">
  Planning and Administrative Permits
</a>
<a href="https://example.com/evil">Building search</a>
<a href="javascript:__doPostBack('ctl00$HeaderNavigation$lnkBuilding','')">
  Building Search Applications
</a>
</body></html>
"""


SEARCH = """
<html><head><title>Search for Records</title></head><body>
<h1>Search for Records</h1>
<form method="post" action="CapHome.aspx?module=Building">
  <input type="hidden" name="__VIEWSTATE" value="DO-NOT-EXPOSE-THIS">
  <input type="hidden" name="__EVENTVALIDATION" value="SECRET-TOKEN">
  <input type="text" name="ctl00$PlaceHolderMain$txtRecordNumber" id="recordNumber">
  <input type="text" name="ctl00$PlaceHolderMain$generalSearchForm$txtGSStartDate" id="startDate">
  <input type="text" name="ctl00$PlaceHolderMain$generalSearchForm$txtGSEndDate" id="endDate">
  <select name="ctl00$PlaceHolderMain$ddlRecordType" id="recordType">
    <option>Building</option>
  </select>
  <a id="ctl00_PlaceHolderMain_btnNewSearch" href='javascript:WebForm_DoPostBackWithOptions(new WebForm_PostBackOptions("ctl00$PlaceHolderMain$btnNewSearch", "", true, "", "", false, true))'>Search</a>
  <button name="ctl00$PlaceHolderMain$btnSearch" type="submit">Search</button>
</form>
</body></html>
"""


def test_portal_page_discovers_only_same_agency_search_links():
    parsed = parse_portal_page("https://aca-prod.accela.com/HUMBOLDT/Default.aspx", HOME)
    assert parsed["portal_detected"] is True
    assert len(parsed["candidate_search_links"]) == 2
    assert all("/HUMBOLDT/" in item["url"] for item in parsed["candidate_search_links"])


def test_search_page_reports_control_names_but_never_values():
    parsed = parse_portal_page(
        "https://aca-prod.accela.com/HUMBOLDT/Cap/CapHome.aspx?module=Building",
        SEARCH,
    )
    assert parsed["search_page_detected"] is True
    controls = parsed["forms"][0]["controls"]
    names = {item["name"] for item in controls}
    assert "__VIEWSTATE" in names
    assert "ctl00$PlaceHolderMain$txtRecordNumber" in names
    rendered = str(parsed)
    assert "DO-NOT-EXPOSE-THIS" not in rendered
    assert "SECRET-TOKEN" not in rendered


def test_accela_error_page_is_flagged_even_when_http_200():
    html = """
    <html><body>
      <span id="ctl00_PlaceHolderMain_systemErrorMessage_lblMessage">
        Invalid Module param value
      </span>
    </body></html>
    """
    parsed = parse_portal_page("https://aca-prod.accela.com/HUMBOLDT/Default.aspx", html, 200)
    assert parsed["http_status"] == 200
    assert parsed["error"] == "Invalid Module param value"


def test_redirect_and_links_must_remain_inside_humboldt_agency_path():
    assert _same_agency_url(
        "https://aca-prod.accela.com/HUMBOLDT/Default.aspx",
        "/HUMBOLDT/Cap/CapHome.aspx?module=Building",
    ) == "https://aca-prod.accela.com/HUMBOLDT/Cap/CapHome.aspx?module=Building"
    assert _same_agency_url(
        "https://aca-prod.accela.com/HUMBOLDT/Default.aspx",
        "https://example.com/HUMBOLDT/Cap/CapHome.aspx",
    ) is None
    assert _same_agency_url(
        "https://aca-prod.accela.com/HUMBOLDT/Default.aspx",
        "/OTHER/Cap/CapHome.aspx",
    ) is None



def test_portal_reports_webforms_navigation_without_submitting_it():
    parsed = parse_portal_page("https://aca-prod.accela.com/HUMBOLDT/Default.aspx", HOME)
    postbacks = [
        item for item in parsed["navigation_candidates"]
        if item["navigation_type"] == "webforms_postback"
    ]
    assert any(
        item["postback_target"] == "ctl00$HeaderNavigation$lnkBuilding"
        and item["postback_argument"] == ""
        for item in postbacks
    )
    assert parsed["search_page_detected"] is False



def test_portal_reports_tab_labels_for_webforms_module_mapping():
    parsed = parse_portal_page("https://aca-prod.accela.com/HUMBOLDT/Default.aspx", HOME)
    labels = {item["label"] for item in parsed["tab_elements"]}
    assert "Building" in labels
    assert "Planning and Administrative Permits" in labels



def test_public_search_postbacks_are_mapped_to_the_correct_modules():
    parsed = parse_portal_page("https://aca-prod.accela.com/HUMBOLDT/Default.aspx", HOME)
    targets = {item["module"]: item["target"] for item in parsed["module_search_postbacks"]}
    assert targets == {
        "Planning and Administrative Permits": "planningSearchTarget",
        "Building": "buildingSearchTarget",
    }



def test_search_action_exposes_only_the_postback_target():
    parsed = parse_portal_page(
        "https://aca-prod.accela.com/HUMBOLDT/Cap/CapHome.aspx?module=Building",
        SEARCH,
    )
    actions = [item for item in parsed["search_actions"] if item["label"] == "Search"]
    assert any(item["postback_target"] == "ctl00$PlaceHolderMain$btnNewSearch" for item in actions)



def test_date_search_fields_use_live_form_names_and_format_dates():
    fields = _date_search_fields(
        SEARCH,
        date(2026, 12, 3),
        date(2026, 12, 10),
    )
    assert fields == {
        "ctl00$PlaceHolderMain$generalSearchForm$txtGSStartDate": "12/03/2026",
        "ctl00$PlaceHolderMain$generalSearchForm$txtGSEndDate": "12/10/2026",
    }


def test_result_grid_summary_counts_rows_without_exposing_record_values():
    html = """
    <table id="ctl00_PlaceHolderMain_dgvPermitList_gdvPermitList">
      <tr><td>Showing 1-2 of 2 | Download results</td></tr>
      <tr><th>Record Number</th><th>Date Opened</th><th>Expiration Date</th><th>Record Type</th><th>Status</th><th>Address</th></tr>
      <tr><td>BLD-SECRET-001</td><td>12/04/2026</td><td>12/04/2027</td><td>Residential</td><td>Issued</td><td>100 Secret St</td></tr>
      <tr><td>BLD-SECRET-002</td><td>12/05/2026</td><td>12/05/2027</td><td>Commercial</td><td>Applied</td><td>200 Secret St</td></tr>
      <tr class="ACA_Table_Pages">
        <td colspan="5"><table class="aca_pagination">
          <tr><td><a href="javascript:__doPostBack('next','')">Next &gt;</a></td></tr>
        </table></td>
      </tr>
    </table>
    """
    summary = _summarize_result_grid(html)
    assert summary["first_page_rows"] == 2
    assert summary["portal_total"] == 2
    assert summary["next_page_available"] is True
    assert summary["mapped_columns"] == {
        "Record Number": "permit_number",
        "Date Opened": "file_date",
        "Expiration Date": "expiration_date",
        "Record Type": "record_type",
        "Status": "status",
        "Address": "address",
    }
    assert "BLD-SECRET-001" not in str(summary)
    assert "Secret St" not in str(summary)


def test_result_grid_reports_empty_search_without_inventing_records():
    summary = _summarize_result_grid(
        "<html><body>Your search returned no results. Please modify your search criteria.</body></html>"
    )
    assert summary["grid_found"] is False
    assert summary["no_results_notice"] is True
    assert summary["portal_total"] == 0


def test_same_agency_url_rejects_credentials_ports_and_path_traversal():
    from permitsignal.accela_probe import _same_agency_url

    base = "https://aca-prod.accela.com/HUMBOLDT/Default.aspx"
    assert _same_agency_url(base, "https://user@aca-prod.accela.com/HUMBOLDT/Cap/CapHome.aspx") is None
    assert _same_agency_url(base, "https://aca-prod.accela.com:8443/HUMBOLDT/Cap/CapHome.aspx") is None
    assert _same_agency_url(base, "https://aca-prod.accela.com/HUMBOLDT/../admin") is None
    assert _same_agency_url(base, "https://evil.example/HUMBOLDT/Cap/CapHome.aspx") is None


def test_review_sample_redacts_contact_addresses_and_parcel_identifiers():
    import importlib.util
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "scripts" / "build_accela_review_sample.py"
    spec = importlib.util.spec_from_file_location("accela_review_sample", script)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)

    value = "APN: 123-456-789; 100 Example Road; owner: Jane Doe; call 707-555-0101 or jane@example.com"
    cleaned = module.safe_text(value)
    assert "123-456-789" not in cleaned
    assert "100 Example Road" not in cleaned
    assert "Jane Doe" not in cleaned
    assert "707-555-0101" not in cleaned
    assert "jane@example.com" not in cleaned


def test_review_artifact_withholds_free_text_titles_and_descriptions():
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "scripts" / "build_accela_review_sample.py"
    source = script.read_text(encoding="utf-8")
    assert '"project_title": "Withheld in review artifact; inspect public source."' in source
    assert '"description": None' in source
    assert '"privacy_note": "Free-text project titles and descriptions are withheld' in source
