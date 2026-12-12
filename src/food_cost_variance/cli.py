"""Command line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from food_cost_variance import recalc, report
from food_cost_variance.dataset import load_dataset, write_dataset
from food_cost_variance.generate import DEFAULT_SEED, generate
from food_cost_variance.reference import compute
from food_cost_variance.units import UnitError
from food_cost_variance.workbook import build_workbook

app = typer.Typer(
    help="Actual-versus-theoretical food cost in a live-formula workbook.",
    no_args_is_help=True,
    add_completion=False,
)

DataOption = Annotated[Path, typer.Option("--data", help="Dataset directory.")]


def _load(data: Path):
    try:
        return load_dataset(data)
    except (FileNotFoundError, UnitError, ValueError) as exc:
        typer.echo(f"error: cannot load dataset from {data}: {exc}", err=True)
        raise typer.Exit(2) from exc


@app.command("generate")
def generate_data(
    out: Annotated[Path, typer.Option("--out", help="Directory to write.")] = Path("data"),
    seed: Annotated[int, typer.Option(help="Random seed.")] = DEFAULT_SEED,
) -> None:
    """Write the catalog, sales.csv and inventory.csv for a seeded synthetic dataset."""
    write_dataset(out, generate(seed))
    typer.echo(f"wrote catalog.yaml, sales.csv and inventory.csv to {out} (seed {seed})")


@app.command()
def build(
    data: DataOption = Path("data"),
    out: Annotated[Path, typer.Option("--out", help="Workbook to write.")] = Path("out/avt.xlsx"),
) -> None:
    """Write the live-formula workbook."""
    path = build_workbook(_load(data), out)
    typer.echo(f"wrote {path}")


@app.command()
def verify(
    data: DataOption = Path("data"),
    xlsx: Annotated[Path, typer.Option("--xlsx", help="Workbook to check.")] = Path("out/avt.xlsx"),
    show: Annotated[int, typer.Option(help="Differences to print.")] = 10,
) -> None:
    """Recalculate the workbook and compare it with the Python reference."""
    if not xlsx.exists():
        typer.echo(f"error: {xlsx} does not exist; run `food-cost-variance build` first", err=True)
        raise typer.Exit(2)
    diffs = recalc.verify(_load(data), xlsx)
    if diffs:
        typer.echo(f"FAIL: {len(diffs)} cells differ from the reference")
        for d in diffs[:show]:
            typer.echo(f"  {d.sheet}!{d.cell}: expected {d.expected!r}, got {d.got!r}")
        raise typer.Exit(1)
    typer.echo(
        "OK: every Explode, Theoretical, Actual, Variance and Flags cell matches the reference"
    )


@app.command()
def variance(
    data: DataOption = Path("data"),
    top: Annotated[int, typer.Option(help="Rows to print.")] = 12,
    summary: Annotated[bool, typer.Option(help="Also print food cost % by store.")] = False,
) -> None:
    """Print the ranked dollar variances by store and ingredient."""
    ref = compute(_load(data))
    typer.echo(report.variance_table(ref, top))
    if summary:
        typer.echo("")
        typer.echo(report.summary_table(ref))


@app.command()
def flags(data: DataOption = Path("data")) -> None:
    """Print the classified findings."""
    typer.echo(report.flags_report(compute(_load(data))))


if __name__ == "__main__":
    app()
