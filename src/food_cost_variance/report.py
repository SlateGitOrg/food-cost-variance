"""Plain-text tables for the command line."""

from __future__ import annotations

from food_cost_variance.classify import COUNT_ERROR, STORE_EXECUTION, SYSTEMATIC
from food_cost_variance.dataset import STORES, WEEKS
from food_cost_variance.reference import Finding, Reference, findings, ranked_variances

_KIND_TITLE = {
    COUNT_ERROR: "count error (miscount reverses the following week; weekly swing shown)",
    SYSTEMATIC: "systematic (same variance in most stores: check the recipe card)",
    STORE_EXECUTION: "store execution (one store runs over, week after week)",
}


def _table(header: list[str], rows: list[list[str]], align: str) -> str:
    widths = [
        max(len(h), *(len(r[c]) for r in rows)) if rows else len(h) for c, h in enumerate(header)
    ]
    lines = []
    for row in [header, *rows]:
        cells = [
            cell.ljust(w) if a == "l" else cell.rjust(w)
            for cell, w, a in zip(row, widths, align, strict=True)
        ]
        lines.append("  ".join(cells).rstrip())
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)


def variance_table(ref: Reference, top: int = 12) -> str:
    """Largest 4-week variances by store and ingredient, in dollars."""
    rows = [
        [store, ingredient, f"{dollars:+,.2f}", f"{pct:+.1%}"]
        for store, ingredient, dollars, pct in ranked_variances(ref)[:top]
    ]
    title = f"Largest unexplained variances, weeks {WEEKS[0]}-{WEEKS[-1]} (top {top})"
    return title + "\n" + _table(["store", "ingredient", "variance $", "variance %"], rows, "llrr")


def summary_table(ref: Reference) -> str:
    """Theoretical and actual food cost % by store, with the four-week total."""
    rows = []
    for store in STORES:
        weeks = [r for r in ref.summary if r.store == store]
        sales = sum(r.sales_dollars for r in weeks)
        theo = sum(r.theoretical_dollars for r in weeks)
        actual = sum(r.actual_dollars for r in weeks)
        rows.append(
            [
                store,
                f"{sales:,.0f}",
                f"{theo / sales:.2%}",
                f"{actual / sales:.2%}",
                f"{(actual - theo) / sales * 100:+.2f}",
            ]
        )
    return "Food cost % by store, four weeks\n" + _table(
        ["store", "sales $", "theoretical", "actual", "gap (pts)"], rows, "lrrrr"
    )


def _pct(f: Finding) -> str:
    if f.pair_pct is not None:
        return " / ".join(f"{p:+.1%}" for p in f.pair_pct)
    return f"{f.pct:+.1%}"


def _dollars(f: Finding) -> str:
    if f.pair_dollars is not None:
        return " / ".join(f"{d:+,.2f}" for d in f.pair_dollars)
    return f"{f.dollars:+,.2f}"


def flags_report(ref: Reference) -> str:
    """Classified findings grouped by cause."""
    found = findings(ref)
    if not found:
        return "No findings."
    blocks = []
    for kind in (SYSTEMATIC, STORE_EXECUTION, COUNT_ERROR):
        rows = [
            [f.ingredient, f.store or "all stores", f.weeks, _pct(f), _dollars(f)]
            for f in found
            if f.kind == kind
        ]
        if rows:
            swing = kind == COUNT_ERROR
            header = ["ingredient", "where", "weeks"]
            header += (
                ["weekly variance %", "weekly variance $"]
                if swing
                else ["variance %", "variance $"]
            )
            table = _table(header, rows, "lllrr")
            blocks.append(f"{_KIND_TITLE[kind]}\n{table}")
    return "\n\n".join(blocks)
