"""Step 4 of the pipeline: check the compiled wiki before it ships.

The compiler runs these checks on its pages before writing them; run this script on a wiki folder to re-check
one by hand.

Usage (from the repo root):
    py pipeline/lint_wiki.py skill/boss-battles/wiki
"""

from __future__ import annotations

import argparse
import posixpath
import re
import sys
from pathlib import Path

LINK = re.compile(r"\[[^\]]*\]\((?P<target>[^)\s#]+\.md)(?:#[^)]*)?\)")
QUOTED = re.compile(r'"([^"\n]+)"')
CHECKED_QUOTE_WORDS = 4  # quoted spans this long or longer must be found in a story
MAX_QUOTE_WORDS = 25


def _plain(text: str) -> str:
    """Straighten curly quotes and apostrophes and squeeze spaces, so matching ignores typography."""
    for curly, straight in (("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("…", "...")):
        text = text.replace(curly, straight)
    return re.sub(r"\s+", " ", text)


def _links(path: str, text: str) -> list[str]:
    """Wiki paths a page links to, resolved relative to the page."""
    return [posixpath.normpath(posixpath.join(posixpath.dirname(path), m["target"])) for m in LINK.finditer(text)]


def lint(pages: dict[str, str]) -> list[str]:
    """Every problem found in a wiki given as path -> markdown. An empty list means it can ship."""
    problems = []
    for path, text in sorted(pages.items()):
        for target in _links(path, text):
            if target not in pages:
                problems.append(f"{path} links {target}, which does not exist")
    story_text = " ".join(_plain(t) for p, t in pages.items() if p.startswith("stories/"))
    for path, text in sorted(pages.items()):
        for quote in QUOTED.findall(_plain(text)):
            words = len(quote.split())
            if words > MAX_QUOTE_WORDS:
                problems.append(f"{path} has a quote over {MAX_QUOTE_WORDS} words: \"{quote[:60]}...\"")
            elif not path.startswith("stories/") and words >= CHECKED_QUOTE_WORDS:
                pieces = [q.strip(" ,;") for q in quote.split("...") if len(q.split()) >= CHECKED_QUOTE_WORDS]
                if any(piece not in story_text for piece in pieces):
                    problems.append(f"{path} quotes words found in no story: \"{quote}\"")
    for path, text in sorted(pages.items()):
        if path.startswith(("objections/", "moves/")) and not any(t.startswith("stories/") for t in _links(path, text)):
            problems.append(f"{path} links no story")
    from_index = set(_links("index.md", pages.get("index.md", "")))
    for path in sorted(pages):
        if path != "index.md" and path not in from_index:
            problems.append(f"{path} is not linked from index.md")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("wiki", type=Path)
    args = parser.parse_args(argv)
    pages = {p.relative_to(args.wiki).as_posix(): p.read_text(encoding="utf-8-sig") for p in args.wiki.rglob("*.md")}
    problems = lint(pages)
    for problem in problems:
        print(problem)
    print(f"{len(pages)} pages, {len(problems)} problems", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
