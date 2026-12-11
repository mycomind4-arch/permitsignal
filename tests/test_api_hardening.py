from permitsignal.api import _safe_csv_value


def test_csv_export_neutralizes_spreadsheet_formulas() -> None:
    assert _safe_csv_value("=1+1") == "'=1+1"
    assert _safe_csv_value("  @SUM(A1:A2)") == "'  @SUM(A1:A2)"
    assert _safe_csv_value("-42") == "'-42"


def test_csv_export_preserves_safe_values() -> None:
    assert _safe_csv_value("Humboldt County") == "Humboldt County"
    assert _safe_csv_value(125000) == 125000
