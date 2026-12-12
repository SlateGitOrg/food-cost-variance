# food-cost-variance

[![CI](https://github.com/SlateGitOrg/food-cost-variance/actions/workflows/ci.yml/badge.svg)](https://github.com/SlateGitOrg/food-cost-variance/actions/workflows/ci.yml)

![food-cost-variance](assets/hero.png)

food-cost-variance compares what four fast-casual restaurants should have used (point-of-sale sales exploded
through recipe cards, sub-recipes and yields) with what they did use (beginning count plus
deliveries minus ending count), and classifies each unexplained gap as a recipe-card error, a
store execution problem or a miscount. The model lives in a live-formula Excel workbook written with
openpyxl; a pure-Python reference computes every number independently and the workbook is
recalculated with the `formulas` engine and compared against it. All data is synthetic.

## The problem

Culinary and finance teams review actual-versus-theoretical (AvT) food cost every week. The
spreadsheets they inherit usually convert cases to ounces inconsistently, forget that a cooked
protein needs more raw weight than it serves, and report one variance figure per store. A wrong
recipe card, a heavy-handed line cook and a miscounted case of avocados then look the same.

The three causes leave different signatures, and the classifier reads them:

| Cause | Signature | Rule |
| --- | --- | --- |
| Recipe-card error | the same variance in most stores | 4-week variance beyond 5% with one sign in at least 3 of 4 stores, spread across all four stores below 0.35 of the mean; only stores whose own 4-week variance shows that sign beyond 5% are labelled, a dissenting store falls through to the next rule |
| Store execution | one store, every week | 4-week variance beyond 5%, more than twice the median of the other stores, positive in at least 3 of 4 weeks |
| Count error | reverses the following week | consecutive weeks both beyond 5%, opposite signs, the two weeks cancel to under 25% of the larger |

Rules run per store and ingredient in the order count error, systematic, store execution; the first
match wins.

## How it works

```mermaid
flowchart LR
    A["Recipes, sub-recipes<br/>and unit definitions"] -->|"unit graph checks,<br/>trim and cooking yield"| B["As-purchased quantity<br/>per menu item"]
    S["POS sales<br/>by store-week"] --> C["Theoretical usage"]
    B --> C
    I["Counts and deliveries"] --> D["Actual usage"]
    C --> E["Variance per store-week<br/>units, dollars, %"]
    D --> E
    W["Logged waste"] --> E
    E --> F["Classifier:<br/>count error, systematic,<br/>store execution"]
    E --> G["Python reference"]
    X["Recalculated workbook"] -->|"food-cost-variance verify"| G
```

Explosion. For ingredient i and menu item m the as-purchased quantity per item sold is
`(direct EP + sum over sub-recipes of use x batch EP / batch output) / trim yield`. The cooking
yield sits inside the sub-recipe batch (10 lb raw chicken yields 7.2 lb cooked), the trim yield sits
on the ingredient (avocado 0.65, romaine 0.85). A 5 oz cooked portion therefore needs 6.94 oz raw.

Units. Each ingredient declares a purchase pack, a count unit and a recipe unit. Conversion inside
mass, volume or count is a ratio. Crossing dimensions needs a declared density (mass and volume) or
piece weight (count and mass); otherwise `UnitError` is raised when the catalog loads.

Usage. Theoretical usage is the sum over items of units sold times exploded quantity. Actual usage
is beginning count plus purchases minus ending count in recipe units. Unexplained variance is actual
minus theoretical minus logged waste, in units, in dollars at that week's cost and as a percent of
theoretical.

Workbook. `build` writes 13 sheets: `Ingredients`, `Recipes`, `SubUse`, `PerUnit`, `Explode`,
`Sales`, `Theoretical`, `Inventory`, `Actual`, `Variance`, `Flags`, `Summary` and `Checks`. Inputs
are values; everything derived is a formula (about 2,570 formula cells) limited to SUM, SUMPRODUCT,
ABS, MIN, MAX, IF, AND, OR, INDEX, MATCH, ROUND, MEDIAN, AVERAGE and STDEV.P. Every SUMPRODUCT
multiplies two horizontal ranges of equal length, for example `Explode` is one row per ingredient
and column per item, built from `PerUnit` row i and `SubUse` row m.

## Quick start

Python 3.12 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"      # or: uv sync --locked --extra dev

food-cost-variance generate --out data          # seeded synthetic data (committed in data/)
food-cost-variance build --data data --out out/avt.xlsx
food-cost-variance verify --data data --xlsx out/avt.xlsx
food-cost-variance variance --summary
food-cost-variance flags
pytest
```

`verify` recalculates the workbook with `formulas` (about half a minute) and exits 1 if any
`Explode`, `Theoretical`, `Actual`, `Variance` or `Flags` cell differs from the reference
(units within 1e-6, dollars within $0.01). The engine prints a progress bar and, on some Python
versions, emits syntax warnings while importing; both are suppressed inside
`food_cost_variance.recalc.recalculate` and nowhere else.

## Example output

The data is 4 stores by 4 weeks, 24 ingredients (case costs $19 to $160, avocado up 18% from week
3) and 16 menu items selling 300 to 2,000 units per store-week (a draw outside that range is reflected
back inside rather than clipped), with usage noise of 2 to 3% per
ingredient-week. Four causes are planted: the chipotle dressing card lists 2 qt of mayonnaise per
batch while kitchens use 2.5 qt; store S3 over-portions chicken by about 15%; store S2's week-2
ending avocado count is overstated by 2 cases; romaine waste is logged at every store.

`food-cost-variance variance --top 8 --summary`

```text
Largest unexplained variances, weeks 1-4 (top 8)
store  ingredient      variance $  variance %
-----  --------------  ----------  ----------
S3     chicken_breast   +3,402.09      +14.7%
S1     mayonnaise         +724.23      +25.4%
S3     mayonnaise         +675.01      +24.8%
S2     mayonnaise         +606.24      +24.3%
S4     mayonnaise         +574.53      +24.2%
S2     steak_flank        +371.16       +1.2%
S4     steak_flank        -307.32       -1.1%
S1     chicken_breast     +214.70       +0.9%

Food cost % by store, four weeks
store  sales $  theoretical  actual  gap (pts)
-----  -------  -----------  ------  ---------
S1     544,394       25.63%  25.88%      +0.25
S2     477,460       25.62%  25.98%      +0.35
S3     518,494       25.58%  26.39%      +0.81
S4     459,501       25.59%  25.72%      +0.14
```

`food-cost-variance flags`

```text
systematic (same variance in most stores: check the recipe card)
ingredient  where       weeks  variance %  variance $
----------  ----------  -----  ----------  ----------
mayonnaise  all stores  w1-w4      +24.7%   +2,580.01

store execution (one store runs over, week after week)
ingredient      where  weeks  variance %  variance $
--------------  -----  -----  ----------  ----------
chicken_breast  S3     w1-w4      +14.7%   +3,402.09

count error (miscount reverses the following week; weekly swing shown)
ingredient  where  weeks  weekly variance %  weekly variance $
----------  -----  -----  -----------------  -----------------
avocado     S2     w2-w3    -33.6% / +33.2%  -121.73 / +136.09
```

Romaine runs about 7.5% over theoretical in every store before waste is subtracted; because the
waste is logged it is explained and never appears above. The avocado finding shows the two weeks of
the swing, not the four-week total: the miscount reverses itself, so over four weeks it nets to
+0.5% and +29.11, which is how it is told apart from a real overrun and why the total would hide it.

## Design decisions

- **Long sheets in store, week, ingredient order.** `Theoretical`, `Inventory`, `Actual` and
  `Variance` share row numbers, so a formula in one sheet refers to the same row in another and
  `Summary` can sum a contiguous 24-row block per store-week. The cost is that the 4-week windows in
  `Flags` are four cells 24 rows apart, written out explicitly instead of a range.
- **One class column instead of three flag columns.** The classifier hierarchy is a single nested
  `IF` per store and ingredient, which keeps the workbook under about 2,600 formula cells. The
  formula is long (it inlines the pair, systematic and execution tests) but each test mirrors a
  function in `food_cost_variance.classify`, and `verify` fails if the two disagree. Known limitation: one
  nested formula is harder to audit cell by cell than a helper column per class; three helper
  columns would add 288 formula cells and take the workbook past the budget.
- **Two reference paths, one engine.** The Python reference is plain arithmetic and shares no code
  with the formulas, so a formula bug cannot hide behind a matching reference bug. The `formulas`
  engine is slower than Excel (about 30 to 80 seconds for this workbook), so the tests recalculate
  once per session.
- **Yields are divided, never multiplied.** Trim and cooking yields below 1 raise the purchase
  quantity. A fixture pins the direction (5 oz cooked at 72% needs 6.944 oz raw, and 100 bowls use
  1.085 cases of 40 lb), and a cost-conservation test checks that sales times plate cost equals
  theoretical usage times unit cost to the cent for every store-week.
- **Dimension checks at load time.** A recipe line in cups for an ingredient bought by weight fails
  when the catalog loads unless a density is declared, instead of producing a plausible wrong
  number later. The price is a few extra fields (`bridge`) in the catalog.
- **Derived inputs are values.** `PerUnit` batch ratios are formulas, but the per-recipe-unit pack
  and count factors on `Ingredients` and the weekly unit cost on `Inventory` (column I, not shaded
  as an input) are written by Python after unit-graph conversion, because Excel has no unit graph
  and a formula per store-week would break the formula budget. Consequence: editing `case_cost` or
  a pack size in the workbook does not update `unit_cost`, so variance dollars, the `Summary` food
  cost % and the `Checks` identity stay at the old prices; `verify` cannot see this because the
  reference uses the same derived values. Change inputs in the catalog or the generator and
  rebuild instead.
- **Systematic labels are per store.** The 3-of-4 sign test and the coefficient of variation use
  all four stores (a dissenter widens the spread), but only stores that individually show the
  majority sign beyond 5% are labelled; `flags` prints `all stores` or the list of labelled stores.
- **Count-error pairs report the first match.** If three weeks alternate in sign, only the earliest
  pair is named. The same rule is used in the reference and in the formula.

## Testing

```bash
pytest
```

84 tests: unit conversion and bridges, explosion fixtures, catalog load errors, generator
determinism, the committed data and planted-cause properties, classifier rules and precedence, reference identities
(cost conservation, food-cost identity), counterfactuals (no miscount, corrected dressing card, no
over-portioning), stability across six seeds, and the workbook (function whitelist, formula budget,
SUMPRODUCT shapes, row alignment, full recalculation against the reference, no error values, tampered-cell
detection), the `verify` command against the real comparison (only the engine call is replaced by the
session's single recalculation) and a check that the packaged and committed catalogs are identical.
The suite takes about one minute, almost all of it the single recalculation.

## Project layout

```text
src/food_cost_variance/
  units.py      unit graph, density and piece-weight bridges, UnitError
  model.py      catalog dataclasses and YAML loader (unit checks at load)
  catalog.yaml  24 ingredients, 5 sub-recipes, 16 menu items
  explode.py    yield-aware explosion and plate cost
  generate.py   seeded generator with planted causes
  dataset.py    sales and inventory records, CSV round trip
  reference.py  theoretical, actual, variance, summary, findings
  classify.py   the three classification rules
  layout.py     sheet names and cell coordinates
  workbook.py   openpyxl writer for the live-formula workbook
  recalc.py     recalculation with formulas and cell comparison
  report.py     text tables
  cli.py        typer commands: generate, build, verify, variance, flags
data/           committed seed-2026 dataset (catalog.yaml, sales.csv, inventory.csv)
tests/          pytest suite
```

## License

MIT. See `LICENSE`.
