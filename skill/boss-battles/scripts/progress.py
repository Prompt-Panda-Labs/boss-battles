"""Save each Boss Battles round to a markdown progress file, and draw a dashboard from it.

Standard library only. The progress file is plain markdown, so it stays readable
(and hand-editable) without this script.

Usage:
    python progress.py add --file progress.md --level 2 --boss "Budget-blocked" --whispers off \
        --checks 2 1 2 1 0 2 --outcome partial --best-line "..." --try-next "..."
    python progress.py dashboard --file progress.md --out dashboard.html
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

CHECKS = ("Clear ask", "Evidence", "Their side", "Pushback", "Next step", "Tone")
MAX_PER_CHECK = 2
HEADER = (
    "# Boss Battles progress\n\n"
    "Each check is scored 0 (missed), 1 (partly) or 2 (nailed it). Score = total out of 12, as a percentage.\n\n"
    "| # | Date | Level | Boss type | Whispers | Score | " + " | ".join(CHECKS) + " | Outcome |\n"
    "|" + "---|" * (7 + len(CHECKS)) + "\n"
)
NOTES_MARKER = "\n## Round notes\n"


def score(checks: list[int]) -> int:
    if len(checks) != len(CHECKS) or any(c not in (0, 1, 2) for c in checks):
        raise ValueError(f"need {len(CHECKS)} checks, each 0, 1 or 2")
    return round(sum(checks) / (MAX_PER_CHECK * len(CHECKS)) * 100)


def _read_text(path: Path) -> str:
    """File text with any BOM dropped and Windows line endings normalised; '' if missing."""
    try:
        return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    except FileNotFoundError:
        return ""


def read_rounds(path: Path) -> list[dict]:
    """Every round in the progress file. Never raises: bad rows are skipped with a warning."""
    try:
        text = _read_text(Path(path))
    except (OSError, UnicodeDecodeError) as err:
        print(f"warning: could not read {path} ({err}); showing no rounds", file=sys.stderr)
        return []
    table, _, notes = text.partition(NOTES_MARKER)
    rounds = []
    for line in table.splitlines():
        if not (line.startswith("| ") and line[2:3].isdigit()):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        try:
            if len(cells) != 7 + len(CHECKS):
                raise ValueError(f"expected {7 + len(CHECKS)} columns, found {len(cells)}")
            checks = [int(c) for c in cells[6:6 + len(CHECKS)]]
            rounds.append({
                "round": int(cells[0]), "date": cells[1], "level": int(cells[2]), "boss": cells[3],
                "whispers": cells[4] == "on", "score": int(cells[5]),
                "checks": dict(zip(CHECKS, checks)), "outcome": cells[-1], "best_line": "", "try_next": "",
            })
        except ValueError as err:
            print(f"warning: skipped row {line!r} ({err})", file=sys.stderr)
    by_number = {r["round"]: r for r in rounds}
    for block in notes.split("\n### Round ")[1:]:
        head, *body = block.splitlines()
        if head.strip().isdigit() and int(head) in by_number:
            for item in body:
                if item.startswith("- Best line: "):
                    by_number[int(head)]["best_line"] = item[len("- Best line: "):]
                elif item.startswith("- Try next: "):
                    by_number[int(head)]["try_next"] = item[len("- Try next: "):]
    return rounds


def _write_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    os.replace(tmp, path)


def add_round(path: Path, level: int, boss: str, whispers: bool, checks: list[int], outcome: str,
              best_line: str, try_next: str, day: str | None = None) -> dict:
    """Append one round to the progress file (creating it if needed)."""
    path = Path(path)
    text = _read_text(path) or HEADER + NOTES_MARKER
    table, _, notes = text.partition(NOTES_MARKER)
    number = sum(1 for line in table.splitlines() if line.startswith("| ") and line[2:3].isdigit()) + 1
    total = score(checks)
    clean = lambda s: str(s).replace("|", "/").replace("\n", " ").strip()  # noqa: E731
    row = (f"| {number} | {day or date.today().isoformat()} | {level} | {clean(boss)} | "
           f"{'on' if whispers else 'off'} | {total} | " + " | ".join(str(c) for c in checks) + f" | {clean(outcome)} |\n")
    note = f"\n### Round {number}\n- Best line: {clean(best_line)}\n- Try next: {clean(try_next)}\n"
    _write_atomically(path, table.rstrip("\n") + "\n" + row + NOTES_MARKER + notes.rstrip("\n") + note)
    return {"round": number, "score": total}


TEMPLATE = Path(__file__).resolve().parent / "dashboard_template.html"


def write_dashboard(progress_file: Path, out: Path) -> int:
    """Render the dashboard page from the progress file. Returns the number of rounds drawn."""
    rounds = read_rounds(progress_file)
    # Escape '<' so nothing typed into a best line can close the data <script> block.
    data = json.dumps(rounds, ensure_ascii=False).replace("<", "\\u003c")
    html = TEMPLATE.read_text(encoding="utf-8-sig").replace("/*ROUNDS_JSON*/", data)
    _write_atomically(Path(out), html)
    return len(rounds)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="save a round")
    add.add_argument("--file", type=Path, default=Path("progress.md"))
    add.add_argument("--level", type=int, choices=(1, 2, 3), required=True)
    add.add_argument("--boss", required=True)
    add.add_argument("--whispers", choices=("on", "off"), default="off")
    add.add_argument("--checks", type=int, nargs=len(CHECKS), required=True, help=" ".join(CHECKS))
    add.add_argument("--outcome", required=True, help="yes / partial / not yet / no")
    add.add_argument("--best-line", required=True)
    add.add_argument("--try-next", required=True)
    dash = sub.add_parser("dashboard", help="draw dashboard.html from the progress file")
    dash.add_argument("--file", type=Path, default=Path("progress.md"))
    dash.add_argument("--out", type=Path, default=Path("dashboard.html"))
    args = parser.parse_args(argv)
    if args.command == "dashboard":
        count = write_dashboard(args.file, args.out)
        print(json.dumps({"rounds": count, "dashboard": str(args.out.resolve())}))
    elif args.command == "add":
        result = add_round(args.file, args.level, args.boss, args.whispers == "on", args.checks,
                           args.outcome, args.best_line, args.try_next)
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
