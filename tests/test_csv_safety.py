import csv
import io
from pathlib import Path

import pytest

from permitsignal.csv_export import opportunities_to_csv, safe_csv_cell


@pytest.mark.parametrize(
    "value",
    [
        "=HYPERLINK(\"https://example.invalid\",\"open\")",
        "+1+1",
        "-cmd|' /C calc'!A0",
        "@SUM(A1:A2)",
        "  =1+1",
        "\t=1+1",
        "\r=1+1",
        "\n=1+1",
    ],
)
def test_formula_like_strings_are_neutralized(value: str) -> None:
    assert safe_csv_cell(value) == "'" + value


def test_ordinary_text_and_numeric_values_are_preserved() -> None:
    assert safe_csv_cell("Humboldt County permit") == "Humboldt County permit"
    assert safe_csv_cell(-1200) == -1200
    assert safe_csv_cell(125000.50) == 125000.50
    assert safe_csv_cell(None) is None


def test_csv_export_neutralizes_scraped_formula_cells() -> None:
    fields = ["title", "address", "project_value"]
    output = opportunities_to_csv(
        [{
            "title": "=HYPERLINK(\"https://attacker.invalid\",\"Open record\")",
            "address": "\t=cmd|' /C calc'!A0",
            "project_value": -250000,
        }],
        fields,
    )
    row = next(csv.DictReader(io.StringIO(output)))
    assert row["title"].startswith("'=HYPERLINK(")
    assert row["address"].startswith("'\t=cmd")
    assert row["project_value"] == "-250000"

def test_humboldt_live_run_artifact_publishes_aggregate_data_only() -> None:
    workflow = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "humboldt-live-run.yml"
    content = workflow.read_text(encoding="utf-8")

    assert '"opportunity_count": stats["opportunities"]' in content
    assert '"document_count": stats["documents"]' in content
    assert '"privacy_note": "Aggregate counts only.' in content
    assert "opportunities.json" not in content
    assert "runs.json" not in content
    assert "opportunities.csv" not in content
    assert "private-ingestion.log" in content
    assert "path: evidence/pilot-summary.json" in content
