"""Sheet names and cell coordinates shared by the workbook writer and the verifier.

Rows are 1-based Excel rows (row 1 is the header). The long sheets (Theoretical, Inventory,
Actual, Variance) hold one row per store, week and ingredient in that nesting order, so row r of
every long sheet describes the same record. Matrix sheets are laid out so that each SUMPRODUCT
multiplies two horizontal ranges of equal length.
"""

from __future__ import annotations

from openpyxl.utils import get_column_letter

from food_cost_variance.dataset import STORES, WEEKS

INGREDIENTS = "Ingredients"
RECIPES = "Recipes"
SUBUSE = "SubUse"
PERUNIT = "PerUnit"
EXPLODE = "Explode"
SALES = "Sales"
THEORETICAL = "Theoretical"
INVENTORY = "Inventory"
ACTUAL = "Actual"
VARIANCE = "Variance"
FLAGS = "Flags"
SUMMARY = "Summary"
CHECKS = "Checks"

SHEET_ORDER = (
    INGREDIENTS,
    RECIPES,
    SUBUSE,
    PERUNIT,
    EXPLODE,
    SALES,
    THEORETICAL,
    INVENTORY,
    ACTUAL,
    VARIANCE,
    FLAGS,
    SUMMARY,
    CHECKS,
)

FIRST_ROW = 2
RECIPES_FIRST_ITEM_COL = 3  # C
RECIPES_BATCH_ROW_OFFSET = 2  # batch output row = last ingredient row + 2


def col(n: int) -> str:
    return get_column_letter(n)


class Layout:
    """Coordinates for a catalog with ``n_ing`` ingredients, ``n_items`` items, ``n_sub`` subs."""

    def __init__(self, n_ing: int, n_items: int, n_sub: int) -> None:
        self.n_ing = n_ing
        self.n_items = n_items
        self.n_sub = n_sub
        self.n_stores = len(STORES)
        self.n_weeks = len(WEEKS)

    # Matrix sheets -----------------------------------------------------------------------
    def ing_row(self, i: int) -> int:
        return FIRST_ROW + i

    @property
    def last_ing_row(self) -> int:
        return self.ing_row(self.n_ing - 1)

    def item_col(self, m: int) -> str:
        return col(RECIPES_FIRST_ITEM_COL + m)

    @property
    def first_item_col(self) -> str:
        return self.item_col(0)

    @property
    def last_item_col(self) -> str:
        return self.item_col(self.n_items - 1)

    def batch_col(self, s: int) -> str:
        return col(RECIPES_FIRST_ITEM_COL + self.n_items + s)

    @property
    def batch_output_row(self) -> int:
        return self.last_ing_row + RECIPES_BATCH_ROW_OFFSET

    @property
    def batch_unit_row(self) -> int:
        return self.batch_output_row + 1

    @property
    def price_row(self) -> int:
        return self.batch_output_row + 2

    def item_row(self, m: int) -> int:
        """Row of menu item m on SubUse."""
        return FIRST_ROW + m

    def sub_col(self, s: int) -> str:
        """Column of sub-recipe s on SubUse and PerUnit (B..)."""
        return col(2 + s)

    @property
    def trim_col(self) -> str:
        return col(2 + self.n_sub)

    # Store-week sheets -------------------------------------------------------------------
    def sw_row(self, store: str, week: int) -> int:
        return FIRST_ROW + STORES.index(store) * self.n_weeks + WEEKS.index(week)

    # Long sheets -------------------------------------------------------------------------
    def long_row(self, store: str, week: int, i: int) -> int:
        return FIRST_ROW + (self.sw_row(store, week) - FIRST_ROW) * self.n_ing + i

    @property
    def long_last_row(self) -> int:
        return FIRST_ROW + self.n_stores * self.n_weeks * self.n_ing - 1

    def long_block(self, store: str, week: int) -> tuple[int, int]:
        first = self.long_row(store, week, 0)
        return first, first + self.n_ing - 1

    # Flags and summary -------------------------------------------------------------------
    def flag_row(self, i: int, store: str) -> int:
        return FIRST_ROW + i * self.n_stores + STORES.index(store)

    def summary_row(self, store: str, week: int) -> int:
        return self.sw_row(store, week)
