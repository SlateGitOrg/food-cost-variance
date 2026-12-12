from __future__ import annotations

import pytest

from food_cost_variance import recalc
from food_cost_variance.dataset import Dataset
from food_cost_variance.generate import generate
from food_cost_variance.reference import Reference, compute
from food_cost_variance.workbook import build_workbook, layout_for


@pytest.fixture(scope="session")
def dataset() -> Dataset:
    return generate()


@pytest.fixture(scope="session")
def reference(dataset: Dataset) -> Reference:
    return compute(dataset)


@pytest.fixture(scope="session")
def workbook_path(dataset: Dataset, tmp_path_factory: pytest.TempPathFactory):
    return build_workbook(dataset, tmp_path_factory.mktemp("wb") / "avt.xlsx")


@pytest.fixture(scope="session")
def recalculated(workbook_path):
    """The workbook recalculated once per test session (the slow step)."""
    return recalc.recalculate(workbook_path)


@pytest.fixture(scope="session")
def lay(dataset: Dataset):
    return layout_for(dataset)
