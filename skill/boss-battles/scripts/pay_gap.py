"""How far ahead of a fresh graduate are you, after inflation? For the Level 2 battle.

Compares your pay today with the latest fresh-graduate median, with both in the
same year's dollars (Singapore CPI, 2024 = 100). Standard library only.

Usage:
    python pay_gap.py --start-salary 4317 --start-year 2023 --raise-pct 2 2 2
    python pay_gap.py --start-salary 4317 --start-year 2023            # typical raises
    python pay_gap.py --current-salary 4600 --start-salary 4317 --start-year 2023

Numbers come from data/sg_pay_data.json, built by pipeline/collect_facts.py.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "data" / "sg_pay_data.json"

# Used only if the data file is missing or unreadable (values as of 2026-12-03).
FALLBACK = {
    "cpi_all_items_2024_base": {"values": {"2023": 97.666, "2024": 100.0, "2025": 100.903, "2026": 102.785}},
    "ges_overall_median_monthly_sgd": {"values": {"2023": 4317, "2024": 4500, "2025": 4500}},
    "typical_raise_pct": {"values": {"2024": 4.0, "2025": 4.0, "2026": 3.9}},
}


def load_data(path: Path = DATA_FILE) -> dict:
    """Read the bundled data; on any problem, warn on stderr and use FALLBACK."""
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as err:
        print(f"warning: could not read {path.name} ({err}); using built-in figures from 2026-12-03", file=sys.stderr)
        return FALLBACK


def series(data: dict, key: str) -> dict[int, float]:
    return {int(year): float(value) for year, value in data[key]["values"].items()}


def to_dollars_of(amount: float, from_year: int, to_year: int, cpi: dict[int, float]) -> float:
    """Convert an amount from one year's dollars into another's."""
    return amount * cpi[to_year] / cpi[from_year]


def compare(
    start_salary: float,
    start_year: int,
    raises_pct: list[float] | None = None,
    current_salary: float | None = None,
    data: dict | None = None,
) -> dict:
    """Your pay now vs the latest fresh-graduate median, in the latest year's dollars.

    Give either `current_salary`, or `raises_pct` (one % per annual review since you
    started), or neither to assume typical Singapore raises.
    """
    data = data or load_data()
    cpi = series(data, "cpi_all_items_2024_base")
    grads = series(data, "ges_overall_median_monthly_sgd")
    typical = series(data, "typical_raise_pct")
    now = max(cpi)
    if start_year not in cpi:
        raise ValueError(f"no CPI figure for {start_year}; available: {min(cpi)}-{now}")

    reviews = list(range(start_year + 1, now + 1))
    if current_salary is not None:
        pay_now, how = current_salary, "your current salary as given"
    else:
        if raises_pct is None:
            raises_pct = [typical.get(year, 4.0) for year in reviews]
            how = "typical Singapore raises (" + ", ".join(f"{r:g}%" for r in raises_pct) + ")"
        else:
            how = "your raises (" + ", ".join(f"{r:g}%" for r in raises_pct) + ")"
        pay_now = start_salary
        for pct in raises_pct:
            pay_now *= 1 + pct / 100

    grad_year = max(grads)
    grad_now = to_dollars_of(grads[grad_year], grad_year, now, cpi)
    start_in_now = to_dollars_of(start_salary, start_year, now, cpi)
    gap = pay_now - grad_now
    estimate = data["cpi_all_items_2024_base"].get("estimated_year") or {}
    cpi_caveat = (
        f"CPI for {now} is an estimate from {estimate.get('months_used')} months of {now} data."
        if estimate.get("year") == now else ""
    )
    return {
        "in_dollars_of": now,
        "your_pay_now": round(pay_now),
        "your_pay_now_basis": how,
        "your_starting_pay_in_today_dollars": round(start_in_now),
        "your_real_growth_pct": round((pay_now / start_in_now - 1) * 100, 1),
        "latest_fresh_grad_median": {"year": grad_year, "nominal": round(grads[grad_year]), "in_today_dollars": round(grad_now)},
        "gap_monthly_sgd": round(gap),
        "gap_pct": round(gap / grad_now * 100, 1),
        "plain_english": (
            f"In {now} dollars you earn S${pay_now:,.0f} a month and a fresh graduate starts on about S${grad_now:,.0f}: "
            + (f"you're S${gap:,.0f} ({gap / grad_now:.1%}) ahead." if gap >= 0.5 else
               f"you're S${-gap:,.0f} ({-gap / grad_now:.1%}) behind." if gap <= -0.5 else "level.")
        ),
        "caveats": [c for c in (
            cpi_caveat,
            "The fresh-grad figure is a median across all courses; your field may differ a lot.",
            "Typical raises are employers' median budgets; individuals vary widely around them.",
        ) if c],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start-salary", type=float, required=True, help="monthly gross pay when you started, S$")
    parser.add_argument("--start-year", type=int, required=True)
    parser.add_argument("--raise-pct", type=float, nargs="+", help="one % per annual review since you started")
    parser.add_argument("--current-salary", type=float, help="monthly gross pay now, S$ (overrides --raise-pct)")
    args = parser.parse_args(argv)
    result = compare(args.start_salary, args.start_year, args.raise_pct, args.current_salary)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
