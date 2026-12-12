from __future__ import annotations

import re

import openpyxl
import pytest
from openpyxl.utils import range_boundaries

from food_cost_variance import layout as L
from food_cost_variance import recalc
from food_cost_variance.workbook import ALLOWED_FUNCTIONS

FUNCTION_CALL = re.compile(r"([A-Za-z_][A-Za-z0-9_.]*)\(")
SUMPRODUCT_ARGS = re.compile(r"SUMPRODUCT\(([^,()]+),([^,()]+)\)")


@pytest.fixture(scope="module")
def formulas_by_sheet(workbook_path):
    wb = openpyxl.load_workbook(workbook_path)
    return {
        ws.title: {
            c.coordinate: c.value
            for row in ws.iter_rows()
            for c in row
            if isinstance(c.value, str) and c.value.startswith("=")
        }
        for ws in wb
    }


def test_sheets_exist_in_the_documented_order(workbook_path):
    assert tuple(openpyxl.load_workbook(workbook_path).sheetnames) == L.SHEET_ORDER


def test_only_whitelisted_functions_are_used(formulas_by_sheet):
    used = set()
    for formulas in formulas_by_sheet.values():
        for formula in formulas.values():
            for name in FUNCTION_CALL.findall(formula):
                used.add(name.removeprefix("_xlfn."))
    assert used <= ALLOWED_FUNCTIONS, used - ALLOWED_FUNCTIONS
    assert {"SUMPRODUCT", "INDEX", "MATCH", "MEDIAN", "AVERAGE", "STDEV.P", "ROUND"} <= used


def test_formula_cell_budget(formulas_by_sheet):
    total = sum(len(f) for f in formulas_by_sheet.values())
    assert 2000 < total < 2600
    assert len(formulas_by_sheet[L.EXPLODE]) == 24 * 16
    assert len(formulas_by_sheet[L.THEORETICAL]) == 16 * 24
    assert len(formulas_by_sheet[L.VARIANCE]) == 3 * 16 * 24
    assert len(formulas_by_sheet[L.FLAGS]) == 2 * 24 * 4


def test_input_sheets_hold_values_only(formulas_by_sheet):
    for sheet in (L.INGREDIENTS, L.SUBUSE, L.SALES, L.INVENTORY):
        assert not formulas_by_sheet[sheet], sheet


def test_every_sumproduct_multiplies_two_ranges_of_equal_length(formulas_by_sheet):
    checked = 0
    for formulas in formulas_by_sheet.values():
        for formula in formulas.values():
            for first, second in SUMPRODUCT_ARGS.findall(formula):
                dims = []
                for ref in (first, second):
                    min_col, min_row, max_col, max_row = range_boundaries(
                        ref.split("!")[-1].replace("$", "")
                    )
                    dims.append((max_col - min_col + 1, max_row - min_row + 1))
                assert dims[0] == dims[1], (first, second)
                assert min(dims[0]) == 1, "SUMPRODUCT arguments are single rows or columns"
                checked += 1
    assert checked >= 24 * 16 + 16 * 24


def test_long_sheets_are_row_aligned(workbook_path, dataset):
    wb = openpyxl.load_workbook(workbook_path)
    for r in (2, 3, 26, 200, 385):
        keys = {
            tuple(wb[s].cell(row=r, column=c).value for c in (1, 2, 3))
            for s in (L.THEORETICAL, L.INVENTORY, L.ACTUAL, L.VARIANCE)
        }
        assert len(keys) == 1, r
    assert wb[L.THEORETICAL].max_row == 385


def test_explode_cell_uses_batch_over_output_and_trim_yield(workbook_path):
    ws = openpyxl.load_workbook(workbook_path)[L.EXPLODE]
    formula = ws["C2"].value
    assert formula.startswith(
        "=(Recipes!C2+SUMPRODUCT(PerUnit!$B2:$F2,SubUse!$B2:$F2))/PerUnit!$G2"
    )


def test_recalculated_workbook_equals_the_reference(recalculated, reference, lay):
    expected = recalc.expected_cells(reference, lay)
    assert len(expected) == 24 * 16 + 16 * 24 * 5 + 24 * 4 * 2
    assert recalc.compare(recalculated, expected) == []


def test_no_excel_error_values_after_recalculation(recalculated):
    bad = {k: v for k, v in recalculated.items() if isinstance(v, str) and v.startswith("#")}
    assert not bad
    assert len(recalculated) > 10_000
    assert all(not type(v).__name__.startswith("XlError") for v in recalculated.values())


def test_recalculated_summary_matches_reference(recalculated, reference, lay):
    for row in reference.summary:
        r = lay.summary_row(row.store, row.week)
        assert recalculated[("SUMMARY", f"C{r}")] == pytest.approx(row.theoretical_pct, abs=1e-9)
        assert recalculated[("SUMMARY", f"D{r}")] == pytest.approx(row.actual_pct, abs=1e-9)


def test_workbook_checks_all_pass(recalculated):
    assert [recalculated[("CHECKS", f"D{r}")] for r in range(2, 6)] == ["PASS"] * 4


def test_workbook_flags_name_the_three_planted_findings(recalculated, lay, dataset):
    names = [ing.name for ing in dataset.catalog.ingredients]
    found = {}
    for i, name in enumerate(names):
        for store in ("S1", "S2", "S3", "S4"):
            label = recalculated[("FLAGS", f"D{lay.flag_row(i, store)}")]
            if label:
                found[(name, store)] = label
    assert found[("avocado", "S2")] == "count_error:w2-w3"
    assert found[("chicken_breast", "S3")] == "store_execution"
    assert {k for k in found if k[0] == "mayonnaise"} == {
        ("mayonnaise", s) for s in ("S1", "S2", "S3", "S4")
    }
    assert len(found) == 6


def test_compare_reports_a_tampered_cell(recalculated, reference, lay):
    expected = recalc.expected_cells(reference, lay)
    tampered = dict(recalculated)
    theo_cell = ("THEORETICAL", "D2")
    tampered[theo_cell] = recalculated[theo_cell] + 1e-3
    flag_cell = ("FLAGS", f"D{lay.flag_row(0, 'S1')}")
    tampered[flag_cell] = "systematic"
    diffs = recalc.compare(tampered, expected)
    assert {(d.sheet, d.cell) for d in diffs} == {theo_cell, flag_cell}


def test_compare_allows_a_one_cent_dollar_difference(recalculated, reference, lay):
    expected = recalc.expected_cells(reference, lay)
    nudged = dict(recalculated)
    dollars = ("VARIANCE", "E2")
    nudged[dollars] = recalculated[dollars] + 0.009
    assert recalc.compare(nudged, expected) == []
    nudged[dollars] = recalculated[dollars] + 0.02
    assert [(d.sheet, d.cell) for d in recalc.compare(nudged, expected)] == [dollars]


def test_only_true_inputs_carry_the_input_fill(workbook_path):
    ws = openpyxl.load_workbook(workbook_path)[L.INVENTORY]
    assert ws["H2"].fill.fgColor.rgb.endswith("FFF8E1")  # case_cost is an input
    assert not ws["I2"].fill.fgColor.rgb.endswith("FFF8E1")  # unit_cost is derived by Python
