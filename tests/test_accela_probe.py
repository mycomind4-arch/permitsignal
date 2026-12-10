from permitsignal.accela_probe import parse_portal_page, _same_agency_url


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
