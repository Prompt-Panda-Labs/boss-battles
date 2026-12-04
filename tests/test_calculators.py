"""Tests for the two calculators the coach leans on."""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skill" / "boss-battles" / "scripts"))

import leave_days  # noqa: E402
import pay_gap  # noqa: E402


# --- leave_days: MOM's rules -------------------------------------------------

@pytest.mark.parametrize(
    "start, on, expected",
    [
        (date(2026, 8, 1), date(2026, 12, 3), 4),
        (date(2026, 8, 15), date(2026, 12, 3), 3),   # day not yet reached
        (date(2026, 12, 3), date(2026, 12, 3), 0),
        (date(2025, 1, 31), date(2025, 2, 28), 0),   # short month: not a full month yet
    ],
)
def test_completed_months(start, on, expected):
    assert leave_days.completed_months(start, on) == expected


def test_cannot_apply_before_three_months():
    pos = leave_days.leave_position(2)
    assert pos["can_apply"] is False
    assert pos["days_earned_so_far"] == 0


@pytest.mark.parametrize(
    "months, days",
    [(3, 2), (4, 2), (5, 3), (6, 4), (9, 5), (11, 6)],  # 3/12x7=1.75->2, 6/12x7=3.5->4 (half rounds up), 9/12x7=5.25->5
)
def test_first_year_pro_rating(months, days):
    assert leave_days.leave_position(months)["days_earned_so_far"] == days


@pytest.mark.parametrize("year, days", [(1, 7), (2, 8), (7, 13), (8, 14), (20, 14)])
def test_statutory_days_by_year(year, days):
    assert leave_days.statutory_days(year) == days


def test_after_first_year_uses_full_entitlement():
    pos = leave_days.leave_position(14)
    assert pos["year_of_service"] == 2
    assert pos["days_earned_so_far"] == 8


# --- pay_gap: same-year dollars ---------------------------------------------

DATA = pay_gap.FALLBACK  # fixed figures, so the test doesn't move when the data file is refreshed


def test_two_percent_raises_land_level_with_fresh_grad():
    r = pay_gap.compare(4317, 2023, [2, 2, 2], data=DATA)
    assert r["in_dollars_of"] == 2026
    assert r["your_pay_now"] == 4581
    assert r["latest_fresh_grad_median"]["in_today_dollars"] == 4584
    assert abs(r["gap_pct"]) < 0.5


def test_typical_raises_put_you_about_six_percent_ahead():
    r = pay_gap.compare(4317, 2023, data=DATA)
    assert r["your_pay_now"] == 4851
    assert 5.5 < r["gap_pct"] < 6.0
    assert 260 <= r["gap_monthly_sgd"] <= 270


def test_current_salary_overrides_raises():
    r = pay_gap.compare(4317, 2023, raises_pct=[10, 10, 10], current_salary=4584, data=DATA)
    assert r["your_pay_now"] == 4584
    assert r["gap_monthly_sgd"] == 0


def test_flags_cpi_as_estimated_only_when_the_data_says_so():
    published = {**DATA, "cpi_all_items_2024_base": {"values": DATA["cpi_all_items_2024_base"]["values"], "estimated_year": None}}
    estimated = {**DATA, "cpi_all_items_2024_base": {"values": DATA["cpi_all_items_2024_base"]["values"],
                                                     "estimated_year": {"year": 2026, "months_used": 10}}}
    assert not any("estimate" in c for c in pay_gap.compare(4317, 2023, data=published)["caveats"])
    assert any("Jan-Oct" in c or "10 months" in c for c in pay_gap.compare(4317, 2023, data=estimated)["caveats"])


def test_unknown_start_year_is_a_clear_error():
    with pytest.raises(ValueError, match="no CPI figure"):
        pay_gap.compare(4000, 1990, data=DATA)


def test_missing_data_file_falls_back_with_warning(tmp_path, capsys):
    data = pay_gap.load_data(tmp_path / "missing.json")
    assert data is pay_gap.FALLBACK
    assert "warning" in capsys.readouterr().err
