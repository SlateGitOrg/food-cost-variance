"""Write the live-formula workbook.

Inputs (catalog, sales, inventory) are values. Everything derived is a formula, restricted to
SUM, SUMPRODUCT, ABS, MIN, MAX, IF, AND, OR, INDEX, MATCH, ROUND, MEDIAN, AVERAGE and STDEV.P.
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

from food_cost_variance import classify
from food_cost_variance import layout as L
from food_cost_variance.dataset import STORES, WEEKS, Dataset
from food_cost_variance.explode import per_unit_matrix
from food_cost_variance.layout import Layout

ALLOWED_FUNCTIONS = frozenset(
    {
        "SUM",
        "SUMPRODUCT",
        "ABS",
        "MIN",
        "MAX",
        "IF",
        "AND",
        "OR",
        "INDEX",
        "MATCH",
        "ROUND",
        "MEDIAN",
        "AVERAGE",
        "STDEV.P",
    }
)

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="2F5D50")
INPUT_FILL = PatternFill("solid", fgColor="FFF8E1")


def layout_for(dataset: Dataset) -> Layout:
    cat = dataset.catalog
    return Layout(len(cat.ingredients), len(cat.items), len(cat.subrecipes))


def _header(ws: Worksheet, names: list[str]) -> None:
    for c, name in enumerate(names, start=1):
        cell = ws.cell(row=1, column=c, value=name)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"


def _widths(ws: Worksheet, widths: dict[str, float]) -> None:
    for letter, width in widths.items():
        ws.column_dimensions[letter].width = width


def _ingredients(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    ws = wb.create_sheet(L.INGREDIENTS)
    _header(
        ws,
        [
            "ingredient",
            "group",
            "recipe_unit",
            "pack_qty",
            "pack_unit",
            "case_cost",
            "count_unit",
            "trim_yield",
            "density_g_ml",
            "piece_oz",
            "ru_per_purchase",
            "ru_per_count",
        ],
    )
    for i, ing in enumerate(ds.catalog.ingredients):
        r = lay.ing_row(i)
        values = [
            ing.name,
            ing.group,
            ing.recipe_unit,
            ing.pack_qty,
            ing.pack_unit,
            ing.case_cost,
            ing.count_unit,
            ing.trim_yield,
            ing.bridge.density_g_ml,
            ing.bridge.piece_oz,
            ing.ru_per_purchase,
            ing.ru_per_count,
        ]
        for c, v in enumerate(values, start=1):
            ws.cell(row=r, column=c, value=v)
    _widths(ws, {"A": 24, "K": 16, "L": 14})


def _recipes(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    cat = ds.catalog
    ws = wb.create_sheet(L.RECIPES)
    _header(
        ws,
        ["ingredient", "recipe_unit"]
        + [item.name for item in cat.items]
        + [f"batch: {sub.name}" for sub in cat.subrecipes],
    )
    for i, ing in enumerate(cat.ingredients):
        r = lay.ing_row(i)
        ws.cell(row=r, column=1, value=ing.name)
        ws.cell(row=r, column=2, value=ing.recipe_unit)
        for m, item in enumerate(cat.items):
            ws[f"{lay.item_col(m)}{r}"] = item.direct.get(ing.name, 0.0)
        for s, sub in enumerate(cat.subrecipes):
            ws[f"{lay.batch_col(s)}{r}"] = sub.batch.get(ing.name, 0.0)
    ws.cell(row=lay.batch_output_row, column=1, value="batch_output")
    ws.cell(row=lay.batch_unit_row, column=1, value="output_unit")
    ws.cell(row=lay.price_row, column=1, value="menu_price")
    for s, sub in enumerate(cat.subrecipes):
        ws[f"{lay.batch_col(s)}{lay.batch_output_row}"] = sub.output_qty
        ws[f"{lay.batch_col(s)}{lay.batch_unit_row}"] = sub.output_unit
    for m, item in enumerate(cat.items):
        ws[f"{lay.item_col(m)}{lay.price_row}"] = item.price
    _widths(ws, {"A": 24})


def _subuse(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    cat = ds.catalog
    ws = wb.create_sheet(L.SUBUSE)
    _header(ws, ["item"] + [sub.name for sub in cat.subrecipes])
    for m, item in enumerate(cat.items):
        r = lay.item_row(m)
        ws.cell(row=r, column=1, value=item.name)
        for s, sub in enumerate(cat.subrecipes):
            ws[f"{lay.sub_col(s)}{r}"] = item.subs.get(sub.name, 0.0)
    _widths(ws, {"A": 26})


def _perunit(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    cat = ds.catalog
    ws = wb.create_sheet(L.PERUNIT)
    _header(ws, ["ingredient"] + [sub.name for sub in cat.subrecipes] + ["trim_yield"])
    matrix = per_unit_matrix(cat)
    for i, ing in enumerate(cat.ingredients):
        r = lay.ing_row(i)
        ws.cell(row=r, column=1, value=ing.name)
        for s in range(lay.n_sub):
            if matrix[i][s]:
                # Batch EP divided by batch output: ingredient quantity per output unit.
                ws[f"{lay.sub_col(s)}{r}"] = (
                    f"={L.RECIPES}!{lay.batch_col(s)}{r}/"
                    f"{L.RECIPES}!{lay.batch_col(s)}${lay.batch_output_row}"
                )
            else:
                ws[f"{lay.sub_col(s)}{r}"] = 0.0
        ws[f"{lay.trim_col}{r}"] = ing.trim_yield
    _widths(ws, {"A": 24})


def _explode(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    cat = ds.catalog
    ws = wb.create_sheet(L.EXPLODE)
    _header(ws, ["ingredient", "recipe_unit"] + [item.name for item in cat.items])
    first_sub, last_sub = lay.sub_col(0), lay.sub_col(lay.n_sub - 1)
    for i, ing in enumerate(cat.ingredients):
        r = lay.ing_row(i)
        ws.cell(row=r, column=1, value=ing.name)
        ws.cell(row=r, column=2, value=ing.recipe_unit)
        for m in range(lay.n_items):
            c = lay.item_col(m)
            ir = lay.item_row(m)
            ws[f"{c}{r}"] = (
                f"=({L.RECIPES}!{c}{r}+SUMPRODUCT({L.PERUNIT}!${first_sub}{r}:${last_sub}{r},"
                f"{L.SUBUSE}!${first_sub}{ir}:${last_sub}{ir}))/{L.PERUNIT}!${lay.trim_col}{r}"
            )
    _widths(ws, {"A": 24})


def _sales(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    ws = wb.create_sheet(L.SALES)
    _header(ws, ["store", "week"] + [item.name for item in ds.catalog.items])
    for store in STORES:
        for week in WEEKS:
            r = lay.sw_row(store, week)
            ws.cell(row=r, column=1, value=store)
            ws.cell(row=r, column=2, value=week)
            for m, units in enumerate(ds.sales[(store, week)]):
                ws[f"{lay.item_col(m)}{r}"] = units


def _long_header(ws: Worksheet, extra: list[str]) -> None:
    _header(ws, ["store", "week", "ingredient"] + extra)
    _widths(ws, {"C": 24})


def _long_keys(ws: Worksheet, ds: Dataset, lay: Layout) -> None:
    for store in STORES:
        for week in WEEKS:
            for i, ing in enumerate(ds.catalog.ingredients):
                r = lay.long_row(store, week, i)
                ws.cell(row=r, column=1, value=store)
                ws.cell(row=r, column=2, value=week)
                ws.cell(row=r, column=3, value=ing.name)


def _theoretical(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    ws = wb.create_sheet(L.THEORETICAL)
    _long_header(ws, ["theoretical_units"])
    _long_keys(ws, ds, lay)
    for store in STORES:
        for week in WEEKS:
            sr = lay.sw_row(store, week)
            for i in range(lay.n_ing):
                r = lay.long_row(store, week, i)
                er = lay.ing_row(i)
                ws[f"D{r}"] = (
                    f"=SUMPRODUCT({L.SALES}!${lay.first_item_col}{sr}:${lay.last_item_col}{sr},"
                    f"{L.EXPLODE}!${lay.first_item_col}{er}:${lay.last_item_col}{er})"
                )


def _inventory(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    ws = wb.create_sheet(L.INVENTORY)
    _long_header(
        ws,
        ["begin_count", "purchases", "end_count", "waste_units", "case_cost", "unit_cost_derived"],
    )
    _long_keys(ws, ds, lay)
    for store in STORES:
        for week in WEEKS:
            for i, ing in enumerate(ds.catalog.ingredients):
                r = lay.long_row(store, week, i)
                rec = ds.inventory[(store, week, ing.name)]
                for c, v in zip(
                    "DEFGHI",
                    (
                        rec.begin,
                        rec.purchases,
                        rec.end,
                        rec.waste,
                        rec.case_cost,
                        rec.case_cost / ing.ru_per_purchase,
                    ),
                    strict=True,
                ):
                    cell = ws[f"{c}{r}"]
                    cell.value = v
                    if c != "I":  # unit_cost is derived by Python, not an input: no input fill
                        cell.fill = INPUT_FILL


def _actual(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    ws = wb.create_sheet(L.ACTUAL)
    _long_header(ws, ["actual_units"])
    _long_keys(ws, ds, lay)
    names = f"{L.INGREDIENTS}!$A${L.FIRST_ROW}:$A${lay.last_ing_row}"
    per_count = f"{L.INGREDIENTS}!$L${L.FIRST_ROW}:$L${lay.last_ing_row}"
    per_purchase = f"{L.INGREDIENTS}!$K${L.FIRST_ROW}:$K${lay.last_ing_row}"
    for store in STORES:
        for week in WEEKS:
            for i in range(lay.n_ing):
                r = lay.long_row(store, week, i)
                at = f"MATCH($C{r},{names},0)"
                ws[f"D{r}"] = (
                    f"={L.INVENTORY}!D{r}*INDEX({per_count},{at})"
                    f"+{L.INVENTORY}!E{r}*INDEX({per_purchase},{at})"
                    f"-{L.INVENTORY}!F{r}*INDEX({per_count},{at})"
                )


def _variance(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    ws = wb.create_sheet(L.VARIANCE)
    _long_header(ws, ["variance_units", "variance_dollars", "variance_pct"])
    _long_keys(ws, ds, lay)
    for store in STORES:
        for week in WEEKS:
            for i in range(lay.n_ing):
                r = lay.long_row(store, week, i)
                ws[f"D{r}"] = f"={L.ACTUAL}!D{r}-{L.THEORETICAL}!D{r}-{L.INVENTORY}!G{r}"
                ws[f"E{r}"] = f"=D{r}*{L.INVENTORY}!I{r}"
                ws[f"F{r}"] = f"=IF({L.THEORETICAL}!D{r}=0,0,D{r}/{L.THEORETICAL}!D{r})"
                ws[f"F{r}"].number_format = "0.0%"
                ws[f"E{r}"].number_format = "#,##0.00"


def _flag_formula(lay: Layout, i: int, store: str) -> str:
    """Class formula for one store and ingredient, mirroring :mod:`food_cost_variance.classify`."""
    rows = [lay.long_row(store, w, i) for w in WEEKS]
    pct = [f"{L.VARIANCE}!$F{r}" for r in rows]
    units = [f"{L.VARIANCE}!$D{r}" for r in rows]
    t = classify.PCT_THRESHOLD
    pair_tests = []
    for w in range(len(WEEKS) - 1):
        pair_tests.append(
            f"AND(ABS({pct[w]})>{t},ABS({pct[w + 1]})>{t},{pct[w]}*{pct[w + 1]}<0,"
            f"ABS({units[w]}+{units[w + 1]})<{classify.COUNT_ERROR_CANCEL}"
            f"*MAX(ABS({units[w]}),ABS({units[w + 1]})))"
        )
    first = lay.flag_row(i, STORES[0])
    last = lay.flag_row(i, STORES[-1])
    block = f"$C${first}:$C${last}"
    own = f"$C{lay.flag_row(i, store)}"
    others = ",".join(f"$C{lay.flag_row(i, s)}" for s in STORES if s != store)
    positive = "+".join(f"IF($C{lay.flag_row(i, s)}>{t},1,0)" for s in STORES)
    negative = "+".join(f"IF($C{lay.flag_row(i, s)}<-{t},1,0)" for s in STORES)
    min_stores = classify.SYSTEMATIC_MIN_STORES
    systematic = (
        f"AND(OR(AND({positive}>={min_stores},{own}>{t}),AND({negative}>={min_stores},{own}<-{t})),"
        f"_xlfn.STDEV.P({block})<{classify.SYSTEMATIC_MAX_CV}*ABS(AVERAGE({block})))"
    )
    weeks_positive = "+".join(f"IF({p}>0,1,0)" for p in pct)
    execution = (
        f"AND({own}>{t},{own}>{classify.EXECUTION_MEDIAN_MULTIPLE:g}*MEDIAN({others}),"
        f"{weeks_positive}>={classify.EXECUTION_MIN_POSITIVE_WEEKS})"
    )
    labels = [classify.count_error_label(w) for w in range(len(WEEKS) - 1)]
    formula = f'IF({execution},"{classify.STORE_EXECUTION}","")'
    formula = f'IF({systematic},"{classify.SYSTEMATIC}",{formula})'
    for test, label in zip(reversed(pair_tests), reversed(labels), strict=True):
        formula = f'IF({test},"{label}",{formula})'
    return "=" + formula


def _flags(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    ws = wb.create_sheet(L.FLAGS)
    _header(ws, ["ingredient", "store", "four_week_variance_pct", "class"])
    for i, ing in enumerate(ds.catalog.ingredients):
        for store in STORES:
            r = lay.flag_row(i, store)
            ws.cell(row=r, column=1, value=ing.name)
            ws.cell(row=r, column=2, value=store)
            var_cells = ",".join(f"{L.VARIANCE}!$D{lay.long_row(store, w, i)}" for w in WEEKS)
            theo_cells = ",".join(f"{L.THEORETICAL}!$D{lay.long_row(store, w, i)}" for w in WEEKS)
            ws[f"C{r}"] = f"=SUM({var_cells})/SUM({theo_cells})"
            ws[f"C{r}"].number_format = "0.0%"
            ws[f"D{r}"] = _flag_formula(lay, i, store)
    _widths(ws, {"A": 24, "C": 22, "D": 22})


def _summary(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    ws = wb.create_sheet(L.SUMMARY)
    _header(
        ws,
        ["store", "week", "theoretical_food_cost_pct", "actual_food_cost_pct", "actual_minus_theo"],
    )
    price = (
        f"{L.RECIPES}!${lay.first_item_col}${lay.price_row}:${lay.last_item_col}${lay.price_row}"
    )
    for store in STORES:
        for week in WEEKS:
            r = lay.summary_row(store, week)
            sr = lay.sw_row(store, week)
            a, b = lay.long_block(store, week)
            sales = (
                f"SUMPRODUCT({L.SALES}!${lay.first_item_col}{sr}:${lay.last_item_col}{sr},{price})"
            )
            unit_cost = f"{L.INVENTORY}!$I{a}:$I{b}"
            ws.cell(row=r, column=1, value=store)
            ws.cell(row=r, column=2, value=week)
            ws[f"C{r}"] = f"=SUMPRODUCT({L.THEORETICAL}!$D{a}:$D{b},{unit_cost})/{sales}"
            ws[f"D{r}"] = f"=SUMPRODUCT({L.ACTUAL}!$D{a}:$D{b},{unit_cost})/{sales}"
            ws[f"E{r}"] = f"=D{r}-C{r}"
            for c in "CDE":
                ws[f"{c}{r}"].number_format = "0.00%"
    _widths(ws, {"C": 26, "D": 24, "E": 20})


def _checks(wb: Workbook, ds: Dataset, lay: Layout) -> None:
    ws = wb.create_sheet(L.CHECKS)
    _header(ws, ["check", "value", "expected", "status"])
    last = lay.long_last_row

    def span(sheet: str, column: str) -> str:
        return f"{sheet}!${column}${L.FIRST_ROW}:${column}${last}"

    sales_block = (
        f"{L.SALES}!${lay.first_item_col}${L.FIRST_ROW}:"
        f"${lay.last_item_col}${lay.sw_row(STORES[-1], WEEKS[-1])}"
    )
    explode_block = (
        f"{L.EXPLODE}!${lay.first_item_col}${L.FIRST_ROW}:${lay.last_item_col}${lay.last_ing_row}"
    )
    ws["A2"] = "variance dollars + waste dollars = actual dollars - theoretical dollars"
    ws["B2"] = (
        f"=SUM({span(L.VARIANCE, 'E')})"
        f"+SUMPRODUCT({span(L.INVENTORY, 'G')},{span(L.INVENTORY, 'I')})"
    )
    ws["C2"] = (
        f"=SUMPRODUCT({span(L.ACTUAL, 'D')},{span(L.INVENTORY, 'I')})"
        f"-SUMPRODUCT({span(L.THEORETICAL, 'D')},{span(L.INVENTORY, 'I')})"
    )
    ws["D2"] = '=IF(ABS(ROUND(B2-C2,6))<0.01,"PASS","FAIL")'
    ws["A3"] = "smallest ending count is not negative"
    ws["B3"] = f"=MIN({span(L.INVENTORY, 'F')})"
    ws["C3"] = 0
    ws["D3"] = '=IF(B3>=C3,"PASS","FAIL")'
    ws["A4"] = "smallest exploded quantity is not negative"
    ws["B4"] = f"=MIN({explode_block})"
    ws["C4"] = 0
    ws["D4"] = '=IF(B4>=C4,"PASS","FAIL")'
    ws["A5"] = "weekly sales stay inside 300-2,000 units per item"
    ws["B5"] = f"=MIN({sales_block})"
    ws["C5"] = 300
    ws["D5"] = f'=IF(AND(B5>=C5,MAX({sales_block})<=2000),"PASS","FAIL")'
    _widths(ws, {"A": 70, "B": 16, "C": 16, "D": 10})


def build_workbook(dataset: Dataset, path: Path | str) -> Path:
    """Write the workbook for ``dataset`` to ``path`` and return the path."""
    lay = layout_for(dataset)
    wb = Workbook()
    wb.remove(wb.active)
    _ingredients(wb, dataset, lay)
    _recipes(wb, dataset, lay)
    _subuse(wb, dataset, lay)
    _perunit(wb, dataset, lay)
    _explode(wb, dataset, lay)
    _sales(wb, dataset, lay)
    _theoretical(wb, dataset, lay)
    _inventory(wb, dataset, lay)
    _actual(wb, dataset, lay)
    _variance(wb, dataset, lay)
    _flags(wb, dataset, lay)
    _summary(wb, dataset, lay)
    _checks(wb, dataset, lay)
    assert tuple(wb.sheetnames) == L.SHEET_ORDER
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
