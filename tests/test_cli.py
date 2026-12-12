from __future__ import annotations

import re

import pytest
from typer.testing import CliRunner

from food_cost_variance import recalc
from food_cost_variance.cli import app
from food_cost_variance.dataset import write_dataset
from food_cost_variance.layout import FIRST_ROW

runner = CliRunner()
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _out(result) -> str:
    return re.sub(r"\s+", " ", ANSI.sub("", result.output)).strip()


@pytest.fixture(scope="module")
def data_dir(dataset, tmp_path_factory):
    path = tmp_path_factory.mktemp("data")
    write_dataset(path, dataset)
    return path


def test_generate_writes_the_three_files(tmp_path):
    result = runner.invoke(app, ["generate", "--out", str(tmp_path / "d"), "--seed", "5"])
    assert result.exit_code == 0, result.output
    assert sorted(p.name for p in (tmp_path / "d").iterdir()) == [
        "catalog.yaml",
        "inventory.csv",
        "sales.csv",
    ]
    assert "seed 5" in _out(result)


def test_generate_is_deterministic(tmp_path):
    for name in ("a", "b"):
        assert runner.invoke(app, ["generate", "--out", str(tmp_path / name)]).exit_code == 0
    for file in ("sales.csv", "inventory.csv"):
        assert (tmp_path / "a" / file).read_bytes() == (tmp_path / "b" / file).read_bytes()


def test_variance_lists_the_largest_variance_first(data_dir):
    result = runner.invoke(app, ["variance", "--data", str(data_dir), "--top", "5", "--summary"])
    assert result.exit_code == 0, result.output
    text = _out(result)
    assert "top 5" in text
    assert re.search(r"S3 chicken_breast \+3,\d{3}\.\d\d \+14\.\d%", text)
    assert "Food cost % by store" in text
    assert "romaine" not in text


def test_flags_names_the_three_findings(data_dir):
    result = runner.invoke(app, ["flags", "--data", str(data_dir)])
    assert result.exit_code == 0, result.output
    text = _out(result)
    assert re.search(r"mayonnaise all stores w1-w4 \+2\d\.\d%", text)
    assert re.search(r"chicken_breast S3 w1-w4 \+1\d\.\d%", text)
    assert re.search(r"avocado S2 w2-w3 -\d+\.\d% / \+\d+\.\d% -\d+\.\d\d / \+\d+\.\d\d", text)
    assert "romaine" not in text


def test_build_writes_the_workbook(data_dir, tmp_path):
    out = tmp_path / "x" / "avt.xlsx"
    result = runner.invoke(app, ["build", "--data", str(data_dir), "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert out.stat().st_size > 50_000


def test_verify_missing_workbook_exits_2(data_dir, tmp_path):
    missing = runner.invoke(
        app, ["verify", "--data", str(data_dir), "--xlsx", str(tmp_path / "no.xlsx")]
    )
    assert missing.exit_code == 2
    assert "run `food-cost-variance build` first" in _out(missing)


def test_verify_command_runs_the_real_comparison(
    data_dir, workbook_path, recalculated, monkeypatch
):
    """The CLI goes through the real recalc.verify; only the slow engine call is replaced by the
    session's single recalculation of the same workbook."""
    monkeypatch.setattr(recalc, "recalculate", lambda path: recalculated)
    ok = runner.invoke(app, ["verify", "--data", str(data_dir), "--xlsx", str(workbook_path)])
    assert ok.exit_code == 0, ok.output
    assert "OK" in _out(ok)

    tampered = dict(recalculated)
    key = ("VARIANCE", f"E{FIRST_ROW}")
    tampered[key] = tampered[key] + 5.0
    monkeypatch.setattr(recalc, "recalculate", lambda path: tampered)
    bad = runner.invoke(app, ["verify", "--data", str(data_dir), "--xlsx", str(workbook_path)])
    assert bad.exit_code == 1
    assert "FAIL: 1 cells differ" in _out(bad)
    assert f"{key[0]}!{key[1]}" in _out(bad)


def test_missing_dataset_is_a_clean_error(tmp_path):
    result = runner.invoke(app, ["flags", "--data", str(tmp_path / "nope")])
    assert result.exit_code == 2
    assert "cannot load dataset" in _out(result)
