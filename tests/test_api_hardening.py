from permitsignal.csv_export import safe_csv_cell


def test_csv_export_neutralizes_spreadsheet_formulas() -> None:
    assert safe_csv_cell("=1+1") == "'=1+1"
    assert safe_csv_cell("  @SUM(A1:A2)") == "'  @SUM(A1:A2)"
    assert safe_csv_cell("-42") == "'-42"


def test_csv_export_preserves_safe_values() -> None:
    assert safe_csv_cell("Humboldt County") == "Humboldt County"
    assert safe_csv_cell(125000) == 125000
