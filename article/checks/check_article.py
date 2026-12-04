"""Check the article before anyone reads it. Exit code 1 if any hard rule fails.

Hard rules (fail): no em dashes in my narration; no phrase from the voice guide's avoid list;
no British spellings; every pull quote matches a story card word for word; every chat excerpt matches a demo
transcript word for word; the quoted skill rule matches SKILL.md; WordPress-safe markup and scoped CSS.
Soft measures (reported): sentence length, the share of short sentences, and exclamation marks (the author's own
voice uses a few, so they're counted, not banned).

Usage: py checks/check_article.py [dist/offline/index.html]
"""

from __future__ import annotations

import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent / "repo" if (HERE.parent / "repo").is_dir() else HERE.parent  # beside the repo, or inside it

AVOID = ["delve", "tapestry", "testament", "pivotal", "crucial", "underscore", "showcasing", "intricate", "meticulous",
         "garner", "boasts", "bolstered", "leverage", "multifaceted", "foster", "realm", "landscape", "robust",
         "seamless", "holistic", "synergy", "game-changer", "game changer", "unlock", "unleash", "supercharge",
         "elevate", "empower", "transformative", "revolutionize", "cutting-edge", "powerful tool", "voila",
         "secret sauce", "crush it", "in today's fast", "in today's world", "ever-evolving", "picture this", "imagine a world", "let's dive",
         "dive in", "buckle up", "whether you're", "plays a crucial role", "serves as", "stands as", "a pivotal moment",
         "setting the stage", "valuable insights", "it's important to note", "in conclusion", "at the end of the day",
         "the bottom line", "happy negotiating", "now go forth", "not only", "here's the kicker", "the result?",
         "impressively", "much to my amazement", "spoiler alert", "simply", "nail it", "level up your"]
BRITISH = ["colour", "favour", "behaviour", "organis", "recognis", "realis(e|ed|es|ing|ation)", "practise", "learnt", "analyse", "centre",
           "programme", "labelled", "travelled", "cancelled", "modelling", "judgement", "favourite", "apologis",
           "summaris", "prioritis", "emphasis(e|ing)", "maths"]
SKIP_CLASSES = {"ppbb-chat", "ppbb-quote-line", "ppbb-checks", "ppbb-pre", "ppbb-sources", "ppbb-quick"}  # not my narration


class Split(HTMLParser):
    """Separates my narration from quoted material, and collects quotes, excerpts and links."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, set[str]]] = []
        self.narration: list[str] = []
        self.quotes: list[str] = []
        self.chat: list[str] = []
        self.pre: list[str] = []
        self.links: list[str] = []
        self.tags: set[str] = set()
        self._buf: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.add(tag)
        classes = set((a.get("class") or "").split())
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag in ("br", "img", "source", "track", "meta", "link", "hr", "input"):
            return
        self.stack.append((tag, classes))
        if classes & {"ppbb-quote-line", "ppbb-msg", "ppbb-whisper", "ppbb-pre"}:
            self._buf = []

    def handle_endtag(self, tag):
        while self.stack:
            t, classes = self.stack.pop()
            if classes & {"ppbb-quote-line", "ppbb-msg", "ppbb-whisper", "ppbb-pre"} and self._buf is not None:
                text = "".join(self._buf).strip()
                if "ppbb-quote-line" in classes:
                    self.quotes.append(text)
                elif "ppbb-pre" in classes:
                    self.pre.append(text)
                else:
                    self.chat.append(text)
                self._buf = None
            if t == tag:
                break
        if tag in ("p", "li", "h1", "h2", "h3", "dd", "dt", "figcaption", "td", "th", "span", "div"):
            self.narration.append("\n")

    def handle_data(self, data):
        if self._buf is not None:
            self._buf.append(data)
        if any(classes & SKIP_CLASSES for _, classes in self.stack):
            return
        if any(t in ("style", "script", "code", "pre", "table") for t, _ in self.stack):
            return
        self.narration.append(data)


def plain(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')).strip()


def sentences(text: str) -> list[str]:
    parts = []
    for block in text.split("\n"):
        block = block.strip()
        if not block:
            continue
        parts += [s for s in re.split(r"(?<=[.?!])\s+(?=[A-Z\"'(])", block) if len(s.split()) >= 1]
    return parts


def main(argv: list[str]) -> int:
    page = Path(argv[0]) if argv else HERE / "dist" / "offline" / "index.html"
    doc = page.read_text(encoding="utf-8")
    body = doc.split("<article", 1)[1]
    p = Split()
    p.feed(body)
    narration = "".join(p.narration)
    fails: list[str] = []

    fails += [f"em dash: {s[:90]}" for s in sentences(narration) if "—" in s]
    bangs = [s for s in sentences(narration) if "!" in s]
    low = plain(narration).lower()
    fails += [f"avoid-list phrase: '{w}'" for w in AVOID if re.search(r"\b" + re.escape(w), low)]
    fails += [f"British spelling: '{m.group(0)}'" for w in BRITISH for m in re.finditer(r"\b\w*" + w + r"\w*", low)]

    cards = "\n".join(plain(f.read_text(encoding="utf-8")) for f in (REPO / "pipeline" / "stories").glob("[!_]*.md"))
    for q in p.quotes:
        inner = plain(q).strip('"')
        if inner not in cards:
            fails.append(f"pull quote not found word for word in a story card: {inner[:80]}")
    said = ""
    for f in [*(REPO / "video" / "transcripts").glob("*.json"), *(REPO / "eval" / "runs" / "counted").glob("*__*.json"),
              *(REPO / "eval" / "runs" / "quick").glob("level-*.json")]:
        said += "\n".join(plain(t["text"]) for t in json.loads(f.read_text(encoding="utf-8"))["turns"]) + "\n"
    for line in p.chat:
        if plain(line) not in said:
            fails.append(f"chat excerpt not in any demo or test transcript: {line[:80]}")
    skill = plain((REPO / "skill" / "boss-battles" / "SKILL.md").read_text(encoding="utf-8"))
    rule = next((x for x in p.pre if x.startswith("Concede")), "")
    if not rule or any(plain(line) not in skill for line in rule.splitlines()):
        fails.append("the quoted rule doesn't match SKILL.md line for line")

    fails += [f"WordPress strips <{t}>" for t in ("script", "iframe", "source", "svg") if t in p.tags]
    style = re.search(r"<style>(.*?)</style>", doc, re.S)[1]
    style = re.sub(r"@font-face\s*{[^}]*}|@import[^;]*;", "", style)
    style = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
    if "<main>" in doc:  # offline shell: its own html and body rules never reach WordPress
        style = re.sub(r"\b(html|body)\s*{[^}]*}", "", style)
    style = re.sub(r"@media[^{]*{", "", style)  # keep the rules inside media queries, drop the wrapper
    for block in re.findall(r"([^{}]+){", style):
        for sel in re.split(r",(?![^()]*\))", block):  # commas inside :where(...) don't split selectors
            sel = sel.strip()
            if sel and not sel.startswith(".ppbb") and not re.match(r"^(from|to|\d+%)$", sel):
                fails.append(f"unscoped CSS selector: {sel}")

    sents = [s for s in sentences(narration) if len(s.split()) > 0]
    lengths = [len(s.split()) for s in sents]
    short = sum(n <= 6 for n in lengths) / len(lengths)
    words = len(plain(narration).split())
    print(f"narration: {words} words, {len(sents)} sentences, mean {sum(lengths) / len(lengths):.1f} words "
          f"(voice target about 12), {short:.0%} at 6 words or fewer (target about 35%)")
    print(f"checked {len(p.quotes)} pull quotes, {len(p.chat)} chat lines, {len(p.links)} links")
    print(f"exclamation marks: {len(bangs)}" + "".join(f"\n  {s[:90]}" for s in bangs))
    long = sorted(((n, s) for n, s in zip(lengths, sents)), reverse=True)[:5]
    print("longest sentences:\n" + "\n".join(f"  {n}: {s[:110]}" for n, s in long))
    for f in fails:
        print("FAIL", f)
    print("all hard rules pass" if not fails else f"{len(fails)} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
