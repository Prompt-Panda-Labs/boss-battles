"""Step 1 of the pipeline: collect the Singapore numbers the coach relies on.

Fetches Singapore's Consumer Price Index from SingStat's free Table Builder API
(annual table M213801 and monthly table M213751, both 2024 = 100), estimates the
current year from the months published so far, merges in the hand-checked figures
from config/curated_facts.json, and writes one JSON file into the skill:

    skill/boss-battles/scripts/data/sg_pay_data.json

Standard library only. Run from the repo root:  py pipeline/collect_facts.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import urllib.request
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CURATED = REPO / "pipeline" / "config" / "curated_facts.json"
OUT = REPO / "skill" / "boss-battles" / "scripts" / "data" / "sg_pay_data.json"

API = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{table}"
ANNUAL_TABLE = "M213801"
MONTHLY_TABLE = "M213751"
USER_AGENT = "boss-battles-pipeline/0.1"
FIRST_YEAR = 2015
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def fetch_all_items(table: str) -> dict[str, float]:
    """Return {period: index} for the 'All Items' row of a SingStat table."""
    # SingStat returns 403 unless the request carries an Accept header.
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    request = urllib.request.Request(API.format(table=table), headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8-sig"))
    for row in payload["Data"]["row"]:
        if row.get("rowText") == "All Items":
            return {col["key"]: float(col["value"]) for col in row["columns"] if col.get("value") not in (None, "", "na")}
    raise LookupError(f"no 'All Items' row in SingStat table {table}")


def estimate_current_year(annual: dict[str, float], monthly: dict[str, float]) -> dict | None:
    """Estimate this year's annual index from the months published so far.

    Same months this year vs last year, applied to last year's annual index.
    Returns None when the year after the last annual figure has no monthly data yet.
    """
    last_full = max(int(y) for y in annual)
    year = last_full + 1
    this = [monthly[f"{year} {m}"] for m in MONTHS if f"{year} {m}" in monthly]
    if not this:
        return None
    prior = [monthly[f"{last_full} {m}"] for m in MONTHS[: len(this)]]
    ratio = (sum(this) / len(this)) / (sum(prior) / len(prior))
    return {
        "year": year,
        "index": round(annual[str(last_full)] * ratio, 3),
        "months_used": len(this),
        "method": f"average of {MONTHS[0]}-{MONTHS[len(this) - 1]} {year} vs same months {last_full}, applied to the {last_full} annual index",
    }


def write_atomically(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)


def main() -> int:
    curated = json.loads(CURATED.read_text(encoding="utf-8-sig"))
    annual = fetch_all_items(ANNUAL_TABLE)
    monthly = fetch_all_items(MONTHLY_TABLE)
    cpi = {y: v for y, v in annual.items() if int(y) >= FIRST_YEAR}
    estimate = estimate_current_year(annual, monthly)
    if estimate:
        cpi[str(estimate["year"])] = estimate["index"]
        print(f"CPI {estimate['year']} estimated from {estimate['months_used']} months: {estimate['index']}")
    else:
        print("No monthly CPI for the current year yet; using published annual figures only.")
    data = {
        "_generated": f"{date.today().isoformat()} by pipeline/collect_facts.py",
        "cpi_all_items_2024_base": {
            "values": cpi,
            "estimated_year": estimate,
            "source": f"SingStat Table Builder {ANNUAL_TABLE} (annual) and {MONTHLY_TABLE} (monthly)",
            "url": API.format(table=ANNUAL_TABLE),
        },
        "ges_overall_median_monthly_sgd": curated["ges_overall_median_monthly_sgd"],
        "typical_raise_pct": curated["typical_raise_pct"],
    }
    write_atomically(OUT, data)
    print(f"Wrote {OUT.relative_to(REPO)} with CPI {min(cpi)}-{max(cpi)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
