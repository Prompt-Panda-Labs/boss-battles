"""Step 2 of the pipeline: turn research story cards into one markdown file per story.

The research notes hold story cards written by research agents: paraphrased in their own words, with a link,
a date and at most one short quote (no usernames, no copied posts). This script splits them into
pipeline/stories/<id>.md with frontmatter the wiki compiler can rely on.

Usage (from the repo root):
    py pipeline/import_research_cards.py NOTES.md [NOTES.md ...] --out pipeline/stories
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

HEADING = re.compile(r"^### (?P<title>.+?) \((?P<meta>Level [123][^)]*)\)\s*$")
FIELD = re.compile(r"^- (?P<name>[^:]+?)(?: \([^)]*\))?: (?P<value>.*)$")
SOURCE = re.compile(r"\[(?P<key>[^\]]+)\]\s*(?P<url>https?://[^\s,]+)?,?\s*(?P<date>\d{4}(?:-\d{2}){0,2})?,?\s*(?P<read>.*)$")
KEYED_LINK = re.compile(r"\[(?P<key>[a-z0-9-]+)\]\s+(?P<url>https?://[^\s,]+)")
CANON = {  # field names differ slightly between research rounds
    "What the boss said": "What the boss said",
    "What happened next / outcome": "What happened",
    "What happened next": "What happened",
    "What happened": "What happened",
}


def _outlet(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def _clean_quote(raw: str) -> str:
    raw = raw.strip()
    if not raw or raw.lower().startswith(("none", "n/a", "quote unverified")):
        return ""
    return raw


def parse_cards(text: str, origin: str) -> list[dict]:
    """Every story card in a research notes file."""
    cards: list[dict] = []
    current: dict | None = None
    for line in text.replace("\r\n", "\n").splitlines():
        heading = HEADING.match(line)
        if heading or line.startswith("## ") or line.startswith("### "):
            if current:
                cards.append(current)
            current = None
            if heading:
                # "Level 2, Singapore, outcome: yes; SPONSORED": comma-separated parts, each "value; note; note"
                meta, flags = [], []
                for part in heading["meta"].split(","):
                    value, *notes = [p.strip() for p in part.split(";")]
                    meta.append(value)
                    flags += [n.lower() for n in notes if n]
                outcome = next((m.split(":", 1)[1].strip() for m in meta if m.startswith("outcome:")), "")
                levels = meta[0].split()[1]  # "2", or "1/2" for a card that spans two levels
                current = {"title": heading["title"].strip(), "level": int(levels[0]), "levels": levels,
                           "country": meta[1] if len(meta) > 1 and not meta[1].startswith("outcome") else "",
                           "outcome": outcome, "flags": flags, "fields": {}, "origin": origin}
            continue
        field = FIELD.match(line)
        if current is not None and field:
            name = CANON.get(field["name"].strip(), field["name"].strip())
            current["fields"][name] = field["value"].strip()
    if current:
        cards.append(current)
    for card in cards:
        source = SOURCE.search(card["fields"].get("Source", "")) if card["fields"].get("Source") else None
        card["id"] = source["key"] if source else re.sub(r"[^a-z0-9]+", "-", card["title"].lower()).strip("-")[:60]
        card["url"] = (source["url"] or "").rstrip(",") if source else ""
        card["date"] = (source["date"] or "") if source else ""
        card["read"] = (source["read"] or "").strip() if source else ""
        card["outlet"] = _outlet(card["url"]) if card["url"] else ""
        card["quote"] = _clean_quote(card["fields"].get("Quote", ""))
        card["sponsored"] = any("sponsored" in text.lower() for text in [*card["fields"].values(), *card["flags"]])
    # Commenter stories cite their parent's source key without repeating the link; the link may sit on
    # the parent card or in a paragraph introducing a run of cards.
    links = {m["key"]: (m["url"].rstrip(".,;)"), _outlet(m["url"]))
             for m in KEYED_LINK.finditer(text)}
    links.update({c["id"]: (c["url"], c["outlet"]) for c in cards if c["url"]})
    for card in cards:
        if not card["url"] and card["id"] in links:
            card["url"], card["outlet"] = links[card["id"]]
    return cards


def apply_fixes(cards: list[dict], fixes: list[dict]) -> list[dict]:
    """Apply checked corrections (find/replace by card id) to quotes and fields; return fixes that matched nothing."""
    by_id = {c["id"]: c for c in cards}
    unmatched = []
    for fix in fixes:
        card = by_id.get(fix["id"])
        hit = False
        if card:
            if fix["find"] in card.get("quote", ""):
                card["quote"] = card["quote"].replace(fix["find"], fix["replace"])
                hit = True
            for name, value in card["fields"].items():
                if fix["find"] in value:
                    card["fields"][name] = value.replace(fix["find"], fix["replace"])
                    hit = True
        if not hit:
            unmatched.append(fix)
    return unmatched


def _weakness(card: dict) -> tuple:
    """Sort key: the weakest card (dropped first) sorts first."""
    snippet = "snippet" in card.get("read", "")
    unknown = card.get("fields", {}).get("What happened", "").lower().startswith(("not reported", "not stated"))
    return (not snippet, not unknown, card.get("date", ""))


def select_cards(cards: list[dict], max_share: float = 0.25) -> tuple[list[dict], list[tuple[dict, str]]]:
    """Keep cards so that no outlet supplies more than max_share of them; drop the weakest first.

    Cards with no link at all are dropped, because the wiki only cites stories a reader can check.
    """
    dropped = [(c, "no link to the source") for c in cards if not c.get("url")]
    kept = [c for c in cards if c.get("url")]
    while kept:
        counts: dict[str, int] = {}
        for c in kept:
            counts[c["outlet"]] = counts.get(c["outlet"], 0) + 1
        outlet, count = max(counts.items(), key=lambda kv: kv[1])
        if count / len(kept) <= max_share or len(counts) == 1:
            break
        victim = min((c for c in kept if c["outlet"] == outlet), key=_weakness)
        kept.remove(victim)
        dropped.append((victim, f"{outlet} above {max_share:.0%} of stories"))
    return kept, dropped


def _unique_ids(cards: list[dict]) -> None:
    seen: dict[str, int] = {}
    for card in cards:
        n = seen.get(card["id"], 0)
        seen[card["id"]] = n + 1
        if n:
            card["id"] = f"{card['id']}-{n + 1}"


def write_cards(cards: list[dict], out: Path) -> list[Path]:
    """Write one markdown file per card; returns the paths in card order."""
    out.mkdir(parents=True, exist_ok=True)
    _unique_ids(cards)
    paths = []
    for card in cards:
        front = {"id": card["id"], "type": "story", "title": card["title"].replace('"', "'"), "level": card["level"], "levels": card["levels"],
                 "country": card["country"], "outcome": card["outcome"] or "unknown", "outlet": card["outlet"],
                 "url": card["url"], "date": card["date"], "read": card["read"],
                 "sponsored": "yes" if card.get("sponsored") else "no",
                 "flags": ", ".join(card.get("flags", [])) or "none", "imported_from": card["origin"]}
        lines = ["---"] + [f"{k}: {v}" for k, v in front.items()] + ["---", "", f"# {card['title']}", ""]
        lines += [f"- **{name}:** {value}" for name, value in card["fields"].items() if name not in ("Source",)]
        path = out / f"{card['id']}.md"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        paths.append(path)
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("notes", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, default=Path("pipeline/stories"))
    parser.add_argument("--fixes", type=Path, default=Path("pipeline/config/card_fixes.json"))
    parser.add_argument("--max-share", type=float, default=0.25, help="most stories any one outlet may supply")
    args = parser.parse_args(argv)
    cards = []
    for notes in args.notes:
        found = parse_cards(notes.read_text(encoding="utf-8-sig"), origin=f"{notes.parent.name}/{notes.name}")
        print(f"{notes.name}: {len(found)} cards", file=sys.stderr)
        cards += found
    _unique_ids(cards)
    if args.fixes.exists():
        fixes = json.loads(args.fixes.read_text(encoding="utf-8-sig"))["fixes"]
        for fix in apply_fixes(cards, fixes):
            print(f"warning: fix not applied, text not found: {fix['id']}: {fix['find']!r}", file=sys.stderr)
    else:
        print(f"no fixes file at {args.fixes}; quotes imported as written", file=sys.stderr)
    kept, dropped = select_cards(cards, args.max_share)
    for old in args.out.glob("*.md"):
        old.unlink()  # the folder is fully regenerated each run
    paths = write_cards(kept, args.out)
    report = [f"# Story selection ({len(kept)} kept, {len(dropped)} dropped)", "",
              f"Rule: no outlet above {args.max_share:.0%} of stories; weakest cards dropped first "
              "(snippet-only, then unknown outcome, then oldest). Cards with no link are dropped.", "",
              "| Outlet | Kept |", "|---|---|"]
    counts: dict[str, int] = {}
    for c in kept:
        counts[c["outlet"]] = counts.get(c["outlet"], 0) + 1
    report += [f"| {o} | {n} ({n / len(kept):.0%}) |" for o, n in sorted(counts.items(), key=lambda kv: -kv[1])]
    report += ["", "## Dropped", "", "| Card | Why |", "|---|---|"]
    report += [f"| {c['title']} ({c['id']}) | {why} |" for c, why in dropped]
    (args.out / "_selection.md").write_text("\n".join(report) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {len(paths)} story files to {args.out}; dropped {len(dropped)} (see _selection.md)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
