"""Annual leave under Singapore's Employment Act, for the Level 1 battle.

Standard library only, so it runs in any skill sandbox. Rules follow MOM's
"Annual leave entitlement" page (read 2026-12-03):
  - You can apply for annual leave after 3 months of service.
  - Statutory days by year of service: 7 in year 1, +1 a year, capped at 14 from year 8.
  - In the first year, leave is pro-rated by completed months:
    completed_months / 12 x 7. A fraction under one half rounds down; one half or more rounds up.
These are legal minimums. Many contracts give more.

Usage:
    python leave_days.py --start 2026-08-01 --on 2026-12-03
    python leave_days.py --months 4
"""

from __future__ import annotations

import argparse
import json
from datetime import date

MIN_MONTHS_TO_APPLY = 3
MAX_DAYS = 14
FIRST_YEAR_DAYS = 7


def completed_months(start: date, on: date) -> int:
    """Whole months of service completed between start and on (inclusive of start)."""
    if on < start:
        raise ValueError("'on' date is before the start date")
    months = (on.year - start.year) * 12 + (on.month - start.month)
    if on.day < start.day:
        months -= 1
    return months


def statutory_days(year_of_service: int) -> int:
    """Full-year statutory entitlement for the given year of service (1-based)."""
    if year_of_service < 1:
        raise ValueError("year of service starts at 1")
    return min(FIRST_YEAR_DAYS + year_of_service - 1, MAX_DAYS)


def round_half_up(x: float) -> int:
    """MOM rounding: under one half rounds down, one half or more rounds up."""
    whole = int(x)
    return whole + 1 if x - whole >= 0.5 else whole


def leave_position(months: int) -> dict:
    """Where a new hire stands after `months` completed months of service."""
    if months < 0:
        raise ValueError("months cannot be negative")
    year_of_service = months // 12 + 1
    can_apply = months >= MIN_MONTHS_TO_APPLY
    if months < 12:
        earned = round_half_up(months / 12 * FIRST_YEAR_DAYS) if can_apply else 0
        basis = f"{months}/12 x {FIRST_YEAR_DAYS} days, rounded (first year is pro-rated)"
    else:
        earned = statutory_days(year_of_service)
        basis = f"full statutory entitlement for year {year_of_service} of service"
    return {
        "completed_months": months,
        "year_of_service": year_of_service,
        "can_apply": can_apply,
        "statutory_days_this_year": statutory_days(year_of_service),
        "days_earned_so_far": earned,
        "basis": basis,
        "notes": [
            "These are legal minimums under the Employment Act; your contract may give more.",
            "The law sets how many days you get. Which dates you take is agreed with your employer,"
            " so 'not that week' can be a fair answer; 'no leave at all' after 3 months is not.",
        ],
        "source": "https://www.mom.gov.sg/employment-practices/leave/annual-leave/eligibility-and-entitlement",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--months", type=int, help="completed months of service")
    group.add_argument("--start", type=date.fromisoformat, help="first day of work, YYYY-MM-DD")
    parser.add_argument("--on", type=date.fromisoformat, default=date.today(), help="date to check, YYYY-MM-DD")
    args = parser.parse_args(argv)
    months = args.months if args.months is not None else completed_months(args.start, args.on)
    print(json.dumps(leave_position(months), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
