"""Turn the built article into plain text with markdown-ish structure, for reviewers who shouldn't wade through CSS.

Usage: py checks/to_text.py [dist/offline/index.html] > article.txt
"""

from __future__ import annotations

import sys
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
BLOCK = {"p", "li", "h1", "h2", "h3", "dt", "dd", "figcaption", "blockquote", "pre", "tr", "summary", "small"}


class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0
        self.pre = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("style", "script", "textarea"):
            self.skip += 1
        if tag == "textarea":
            self.out.append("\n\n[Text box: the quick version of the game, to copy]\n")
        if tag == "pre":
            self.pre += 1
            self.out.append("\n```\n")
        elif tag in ("h1", "h2", "h3"):
            self.out.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag == "li":
            self.out.append("\n- ")
        elif tag in ("td", "th"):
            self.out.append(" | ")
        elif tag in BLOCK:
            self.out.append("\n\n")
        if tag == "img":
            self.out.append(f"\n\n[Figure: {a.get('alt', '')}]\n")
        if tag == "video":
            self.out.append(f"\n\n[Video: {a.get('aria-label', '')}]\n")
        if tag == "p" and "ppbb-you" in (a.get("class") or ""):
            self.out.append("YOU: ")
        if tag == "p" and "ppbb-boss" in (a.get("class") or ""):
            self.out.append("BOSS: ")
        if tag == "p" and "ppbb-whisper" in (a.get("class") or ""):
            self.out.append("WHISPER: ")
        if tag == "span" and "ppbb-kicker" in (a.get("class") or ""):
            self._kicker = True
        if tag == "a" and a.get("href"):
            self.out.append("[")
            self._href = a["href"]

    def handle_endtag(self, tag):
        if tag == "span" and getattr(self, "_kicker", False):
            self.out.append(" | ")
            self._kicker = False
        if tag in ("style", "script", "textarea"):
            self.skip -= 1
        if tag == "pre":
            self.pre -= 1
            self.out.append("\n```\n")
        if tag == "a" and getattr(self, "_href", None):
            self.out.append(f"]({self._href})")
            self._href = None

    def handle_data(self, data):
        if self.skip:
            return
        self.out.append(data if self.pre else " ".join(data.split()) + (" " if data.endswith((" ", "\n")) else ""))


def main(argv: list[str]) -> int:
    page = Path(argv[0]) if argv else HERE / "dist" / "offline" / "index.html"
    doc = page.read_text(encoding="utf-8")
    parser = Text()
    parser.feed(doc.split("<article", 1)[1].split(">", 1)[1])
    text = "".join(parser.out)
    lines = [line.rstrip() for line in text.splitlines()]
    cleaned, blank = [], 0
    for line in lines:
        blank = blank + 1 if not line.strip() else 0
        if blank <= 1:
            cleaned.append(line.strip() if not line.startswith("```") else line)
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(cleaned).strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
