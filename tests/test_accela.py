from permitsignal.accela import (
    _next_page_postback,
    parse_accela_grid,
    record_to_opportunity,
    source_for_module,
)


GRID = """
<table id="ctl00_PlaceHolderMain_dgvPermitList_gdvPermitList">
  <tr><td>Showing 1-2 of 2</td></tr>
  <tr>
    <th></th><th>Date</th><th>Record Number</th><th>Record Type</th>
    <th>Project Name</th><th>Address</th><th>Status</th><th>Description</th>
    <th>Expiration Date</th><th></th>
  </tr>
  <tr>
    <td></td><td>12/04/2026</td>
    <td><a href="CapDetail.aspx?Module=Building&amp;capID1=ABC123">BLD-2026-001</a></td>
    <td>Residential Building</td><td>North Ridge Addition</td>
    <td>100 Example Road, Eureka</td><td>Application Submitted</td>
    <td>Residential addition and electrical upgrade</td><td>12/04/2027</td><td></td>
  </tr>
  <tr>
    <td></td><td>12/05/2026</td>
    <td><a href="CapDetail.aspx?Module=Building&amp;capID1=ABC124">BLD-2026-002</a></td>
    <td>Commercial Building</td><td>Market Street Tenant Improvement</td>
    <td>200 Example Road, Arcata</td><td>Issued</td>
    <td>Interior commercial tenant improvement</td><td>12/05/2027</td><td></td>
  </tr>
  <tr class="ACA_Table_Pages"><td colspan="10">Page 1</td></tr>
</table>
"""


def test_parse_accela_grid_maps_fields_by_header_and_resolves_detail_links():
    records = parse_accela_grid(
        GRID,
        "https://aca-prod.accela.com/HUMBOLDT/Cap/CapHome.aspx?module=Building",
        "Building",
    )
    assert len(records) == 2
    first = records[0]
    assert first.record_id == "BLD-2026-001"
    assert first.record_type == "Residential Building"
    assert first.opened_date == "2026-12-04"
    assert first.expiration_date == "2027-12-04"
    assert first.status == "Application Submitted"
    assert first.project_name == "North Ridge Addition"
    assert first.address == "100 Example Road, Eureka"
    assert first.detail_url == (
        "https://aca-prod.accela.com/HUMBOLDT/Cap/CapDetail.aspx?Module=Building&capID1=ABC123"
    )
    assert len(first.content_hash) == 64


def test_record_to_opportunity_preserves_raw_permit_facts_and_evidence():
    record = parse_accela_grid(
        GRID,
        "https://aca-prod.accela.com/HUMBOLDT/Cap/CapHome.aspx?module=Building",
        "Building",
    )[0]
    source = source_for_module("Building")
    opportunity = record_to_opportunity(record, source)
    assert opportunity.signal_type.value == "permit"
    assert opportunity.external_record_id == "BLD-2026-001"
    assert opportunity.raw_record_status == "Application Submitted"
    assert opportunity.record_type == "Residential Building"
    assert opportunity.source_system == "Accela Citizen Access"
    assert opportunity.filed_date == "2026-12-04"
    assert opportunity.expiration_date == "2027-12-04"
    assert opportunity.evidence_url == record.detail_url
    assert opportunity.evidence_excerpt == record.evidence_excerpt
    assert "electrical" in opportunity.relevant_trades


def test_planning_module_uses_planning_signal_and_distinct_source_id():
    source = source_for_module("Planning and Administrative Permits")
    assert source.id == "humboldt-accela-planning"
    assert source.source_type.value == "planning"
    record = parse_accela_grid(
        GRID,
        "https://aca-prod.accela.com/HUMBOLDT/Cap/CapHome.aspx?module=Planning",
        "Planning and Administrative Permits",
    )[0]
    opportunity = record_to_opportunity(record, source)
    assert opportunity.signal_type.value == "planning"



def test_next_page_parser_extracts_real_webforms_target_and_argument():
    html = """
    <table id="ctl00_PlaceHolderMain_dgvPermitList_gdvPermitList">
      <tr><th>Record Number</th></tr>
      <tr><td>BLD-2026-001</td></tr>
      <tr class="ACA_Table_Pages">
        <td><table class="aca_pagination">
          <tr><td><a href="javascript:__doPostBack('ctl00$PlaceHolderMain$gdvPermitList','Page$2')">Next &gt;</a></td></tr>
        </table></td>
      </tr>
    </table>
    """
    assert _next_page_postback(html) == (
        "ctl00$PlaceHolderMain$gdvPermitList",
        "Page$2",
    )


def test_parser_never_accepts_external_detail_links():
    malicious = GRID.replace(
        "CapDetail.aspx?Module=Building&amp;capID1=ABC123",
        "https://attacker.example/collect",
    )
    record = parse_accela_grid(
        malicious,
        "https://aca-prod.accela.com/HUMBOLDT/Cap/CapHome.aspx?module=Building",
        "Building",
    )[0]
    assert record.detail_url == "https://aca-prod.accela.com/HUMBOLDT/Cap/CapHome.aspx?module=Building"
