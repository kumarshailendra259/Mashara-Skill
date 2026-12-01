"""Financial Year rules and export safety for transactions (pure functions, no database)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asyncio

import txn_mapping
from txn_mapping import EXPORT_COLUMNS, resolve_fy, safe_cell  # noqa: E402

VALID = {"2024-25", "2025-26", "2026-27"}


@pytest.mark.parametrize("date_fy,asked,can,expected", [
    ("2026-27", None, False, ("2026-27", "date")), ("2026-27", "", False, ("2026-27", "date")),
    ("2026-27", "2026-27", False, ("2026-27", "date")), ("2026-27", "2025-26", True, ("2025-26", "manual")),
    ("2026-27", " 2025-26 ", True, ("2025-26", "manual")), (None, "2025-26", True, ("2025-26", "manual")),
])
def test_financial_year_is_taken_from_the_date_unless_an_authorised_person_chooses(date_fy, asked, can, expected):
    assert resolve_fy(date_fy, asked, can, VALID) == expected


def test_other_roles_cannot_choose_a_different_year():
    with pytest.raises(PermissionError):
        resolve_fy("2026-27", "2025-26", False, VALID)


@pytest.mark.parametrize("date_fy,asked", [("2026-27", "2099-00"), ("2026-27", "FY 2025-26"), ("2026-27", "all"), (None, None),
                                          (None, ""), ("1999-00", None)])
def test_blank_or_unknown_year_is_refused(date_fy, asked):
    with pytest.raises(ValueError):
        resolve_fy(date_fy, asked, True, VALID)


@pytest.mark.parametrize("raw,out", [("=HYPERLINK(1)", "'=HYPERLINK(1)"), ("+91", "'+91"), ("-5", "'-5"), ("@x", "'@x"),
                                     ("Rent", "Rent"), (None, ""), (-5.0, -5.0), (0, 0)])
def test_export_cells_cannot_run_as_formulas(raw, out):
    assert safe_cell(raw) == out


def test_export_has_financial_year_and_work_order_as_separate_columns():
    assert len(EXPORT_COLUMNS) == 31 and len(set(EXPORT_COLUMNS)) == 31
    for col in ("Financial Year", "Work Order Number", "Work Order Name", "Work Order Financial Year"):
        assert col in EXPORT_COLUMNS


def _stamp(doc):
    """stamp() as the payroll / advance / milestone flows call it, with a stand-in for the center's Work Order lookup."""
    async def derive(center_id, _):
        return ("wo-" + center_id, "WO/" + center_id)
    fy = lambda d: (f"{int(d[:4]) - (int(d[5:7]) < 4)}-{str(int(d[:4]) - (int(d[5:7]) < 4) + 1)[2:]}" if len(d) >= 7 else None)  # noqa: E731
    api = txn_mapping.build({"db": None, "require_role": lambda *r: (lambda: None), "fy_for_date": fy, "derive_wo": derive, "fy_values": lambda: []})
    return asyncio.run(api["stamp"](doc))


def test_system_made_row_gets_year_from_date_and_the_centers_work_order():
    d = _stamp({"date": "2026-03-31", "center_id": "c1", "amount": 500, "status": "approved"})
    assert (d["financial_year"], d["fy_source"], d["work_order_id"], d["work_order_no"]) == ("2025-26", "date", "wo-c1", "WO/c1")
    assert (d["amount"], d["status"]) == (500, "approved")


def test_system_made_row_keeps_what_its_source_record_gave():
    d = _stamp({"date": "2026-05-01", "center_id": "c1", "financial_year": "2025-26", "work_order_id": "src-wo", "work_order_no": "SRC"})
    assert (d["financial_year"], d["work_order_id"], d["work_order_no"]) == ("2025-26", "src-wo", "SRC") and "fy_source" not in d


def test_system_made_row_without_a_center_is_saved_with_the_work_order_left_empty():
    d = _stamp({"date": "2026-05-01", "center_id": None})
    assert d["financial_year"] == "2026-27" and not d.get("work_order_id")
