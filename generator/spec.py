"""Customer Satisfaction Survey contract.

The JSON file under data/reference is the source of truth for question
text, score ranges, and the three Qualtrics header rows.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SURVEY_SPEC_PATH = ROOT / "data" / "reference" / "customer_satisfaction_survey.json"
FIXTURE_PATH = ROOT / "data" / "reference" / "transactions_fixture.csv"
INBOX_DIR = ROOT / "data" / "inbox"

UCI_FILENAMES = (
    "online_retail_II.xlsx",
    "online_retail_II.csv",
    "online_retail_ii.xlsx",
    "online_retail_ii.csv",
)


@lru_cache(maxsize=1)
def load_survey_spec() -> dict:
    with SURVEY_SPEC_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def iter_columns(spec: dict | None = None) -> list[dict]:
    """Return export columns in file order."""
    spec = spec or load_survey_spec()
    columns: list[dict] = []
    for item in spec["metadata"]:
        columns.append({**item, "kind": "metadata"})
    for item in spec["questions"]:
        columns.append(
            {
                "field": item["field"],
                "label": item["text"],
                "import_id": item["qid"],
                "kind": "question",
                "question": item,
            }
        )
    for item in spec["embedded"]:
        columns.append({**item, "kind": "embedded"})
    return columns


def header_rows(spec: dict | None = None) -> list[list[str]]:
    """Build the three Qualtrics header rows from the survey contract.

    Row 1 is the field id, row 2 is the label or question text, and row 3
    is compact ImportId JSON. Qualtrics needs all three to re-import.
    """
    import json as json_module

    columns = iter_columns(spec)
    row_fields = [column["field"] for column in columns]
    row_labels = [column["label"] for column in columns]
    row_imports = [
        json_module.dumps({"ImportId": column["import_id"]}, separators=(",", ":"))
        for column in columns
    ]
    return [row_fields, row_labels, row_imports]


def question_by_name(spec: dict | None = None) -> dict[str, dict]:
    spec = spec or load_survey_spec()
    return {item["name"]: item for item in spec["questions"]}


def touchpoint_choices(spec: dict | None = None) -> tuple[str, ...]:
    spec = spec or load_survey_spec()
    for item in spec["questions"]:
        if item["name"] == "Touchpoint":
            return tuple(item["choices"])
    raise KeyError("Touchpoint question is missing from the survey contract")


def resolve_transactions_path(
    explicit: Path | None = None,
    inbox: Path | None = None,
    fixture: Path | None = None,
) -> Path:
    """Pick the transaction file.

    An explicit path wins. Otherwise the first Online Retail II filename
    present in the inbox wins. The invented fixture is the fallback so the
    generator can run before the UCI workbook has been downloaded.
    """
    if explicit is not None:
        return explicit
    inbox = inbox or INBOX_DIR
    fixture = fixture or FIXTURE_PATH
    for name in UCI_FILENAMES:
        candidate = inbox / name
        if candidate.exists():
            return candidate
    return fixture


def source_kind(path: Path) -> str:
    name = path.name.lower()
    if path.resolve() == FIXTURE_PATH.resolve() or name == "transactions_fixture.csv":
        return "synthetic_fixture"
    if name in {item.lower() for item in UCI_FILENAMES}:
        return "uci_online_retail_ii"
    return "external_transactions"


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)
