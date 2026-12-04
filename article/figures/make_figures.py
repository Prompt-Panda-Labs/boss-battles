"""Draw the article's diagrams as SVG (for the offline page and WordPress admins) and PNG (for everyone else).

Usage: py make_figures.py        (writes fig-*.svg and fig-*.png next to this file; PNG needs Playwright)
"""

from __future__ import annotations

from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
W = 1200

STYLE = """
  .bg { fill: #050814; }
  .band { fill: #0A192F; stroke: #1c3357; stroke-width: 2; }
  .band.hero { stroke: #4c34fb; }
  .box { fill: #10223f; stroke: #2a4470; stroke-width: 2; }
  .box.sky { stroke: #38BDF8; }
  .box.violet { stroke: #8b7bff; }
  .box.amber { stroke: #fbbf24; }
  .box.pink { stroke: #F472B6; }
  .t { font: 500 21px 'Space Grotesk', 'Segoe UI', system-ui, sans-serif; fill: #e6edf7; }
  .t.small { font: 400 18px Inter, 'Segoe UI', system-ui, sans-serif; fill: #a9b6cc; }
  .label { font: 600 17px 'JetBrains Mono', Consolas, monospace; letter-spacing: 2px; fill: #8796b0; }
  .label.sky { fill: #38BDF8; } .label.pink { fill: #F472B6; } .label.violet { fill: #a99bff; }
  .title { font: 700 30px 'Space Grotesk', 'Segoe UI', system-ui, sans-serif; fill: #ffffff; }
  .sub { font: 400 20px Inter, 'Segoe UI', system-ui, sans-serif; fill: #a9b6cc; }
  .note { font: italic 400 22px Fraunces, Georgia, serif; fill: #F472B6; }
  .arrow { stroke: #5f7396; stroke-width: 2.5; fill: none; marker-end: url(#head); }
  .arrow.sky { stroke: #38BDF8; marker-end: url(#head-sky); }
  .arrow-label { font: 500 15px 'JetBrains Mono', Consolas, monospace; fill: #8796b0; }
"""


class Svg:
    def __init__(self, height: int, title: str, desc: str):
        self.height, self.parts = height, []
        self.head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" role="img" '
                     f'aria-labelledby="t d"><title id="t">{escape(title)}</title><desc id="d">{escape(desc)}</desc>'
                     f"<style>{STYLE}</style><defs>"
                     '<marker id="head" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                     'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#5f7396"/></marker>'
                     '<marker id="head-sky" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                     'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#38BDF8"/></marker>'
                     f'</defs><rect class="bg" width="{W}" height="{height}"/>')

    def add(self, s: str) -> None:
        self.parts.append(s)

    def text(self, x: float, y: float, s: str, cls: str = "t", anchor: str = "start") -> None:
        self.add(f'<text class="{cls}" x="{x}" y="{y}" text-anchor="{anchor}">{escape(s)}</text>')

    def box(self, x: float, y: float, w: float, h: float, lines: list[str], cls: str = "", small: list[str] = ()) -> None:
        self.add(f'<rect class="box {cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="12"/>')
        rows = [(s, "t") for s in lines] + [(s, "t small") for s in small]
        top = y + h / 2 - (len(rows) - 1) * 13 + 7
        for i, (s, c) in enumerate(rows):
            self.text(x + w / 2, top + i * 26, s, c, "middle")

    def arrow(self, x1: float, y1: float, x2: float, y2: float, cls: str = "", label: str = "") -> None:
        self.add(f'<path class="arrow {cls}" d="M{x1} {y1}L{x2} {y2}"/>')
        if label:
            self.text((x1 + x2) / 2, min(y1, y2) - 10 if y1 == y2 else (y1 + y2) / 2, label, "arrow-label", "middle")

    def band(self, x: float, y: float, w: float, h: float, hero: bool = False) -> None:
        self.add(f'<rect class="band{" hero" if hero else ""}" x="{x}" y="{y}" width="{w}" height="{h}" rx="16"/>')

    def save(self, path: Path) -> None:
        path.write_text(self.head + "".join(self.parts) + "</svg>\n", encoding="utf-8", newline="\n")


def row(svg: Svg, y: int, boxes: list[tuple], h: int = 112, cls_arrow: str = "",
        labels: list[str] = (), joined: bool = True) -> list[tuple[float, float]]:
    """Boxes across the band, joined left to right by arrows. Each box is (lines, class) or (lines, class, small
    lines). Returns each box's x and width."""
    x0, gap, n = 60, 44, len(boxes)
    w = (W - 2 * x0 - gap * (n - 1)) / n
    spots = []
    for i, (lines, cls, *small) in enumerate(boxes):
        x = x0 + i * (w + gap)
        svg.box(x, y, w, h, lines, cls, small[0] if small else ())
        spots.append((x, w))
        if not joined:
            continue
        if i:
            svg.arrow(x - gap + 4, y + h / 2, x - 4, y + h / 2, cls_arrow, labels[i - 1] if labels else "")
    return spots


def fig_rag_vs_wiki() -> Svg:
    svg = Svg(1040, "Classic RAG compared with a compiled wiki",
              "Top: classic retrieval-augmented generation chops documents into chunks, stores them as embeddings in "
              "a vector database, and at question time pastes the most similar chunks into the prompt. Bottom: the "
              "compiled wiki used by Boss Battles. Claude reads all 48 story cards once, writes 25 linked pages, code "
              "computes the fact pages and a linter checks every link and quote. At practice time the boss opens the "
              "index and follows links from the level page to objection pages to the real stories.")
    svg.band(20, 20, W - 40, 450)
    svg.text(60, 72, "CLASSIC RAG", "label")
    svg.text(60, 112, "Retrieval-augmented generation: search first, then answer", "title")
    svg.text(60, 160, "BUILD · ONCE", "label")
    row(svg, 176, [(["Your documents"], ""), (["Chopped into", "chunks"], ""),
                   (["Each chunk turned", "into numbers", "(an embedding)"], ""), (["Stored in a", "vector database"], "")])
    svg.text(60, 330, "EACH QUESTION", "label")
    row(svg, 346, [(["Your message, turned", "into numbers too"], ""), (["Find the chunks", "whose numbers", "are closest"], ""),
                   (["Paste those chunks", "into the prompt"], ""), (["Answer"], "")])
    svg.band(20, 500, W - 40, 520, hero=True)
    svg.text(60, 552, "COMPILED WIKI", "label violet")
    svg.text(60, 592, "Karpathy's LLM wiki: read once, write pages, follow links", "title")
    svg.text(60, 640, "BUILD · ONCE", "label")
    row(svg, 656, [(["48 real story cards,", "paraphrased, linked"], ""),
                   (["Claude reads them", "all and plans", "the pages"], "violet"),
                   (["Claude writes 25", "linked pages; code", "computes the facts"], "violet"),
                   (["A linter checks", "every link and", "every quote"], "amber")])
    svg.text(60, 810, "AT PLAY TIME · THE BOSS FOLLOWS LINKS, LIKE A PERSON USING A WIKI", "label sky")
    row(svg, 826, [(["index.md"], "sky"), (["Level 2 page"], "sky"), (["Objection:", "“no budget", "right now”"], "sky"),
                   (["The real stories", "behind it"], "sky")], cls_arrow="sky")
    svg.text(W - 60, 990, "No embedding model, no vector database: a folder of markdown files.", "note", "end")
    return svg


def fig_end_to_end() -> Svg:
    svg = Svg(1560, "Boss Battles from data to chat window",
              "Four layers. Data: Singapore's consumer price index from the SingStat open API, leave and pay facts from "
              "official sources, and 48 paraphrased workplace stories. Build, run once with Python scripts: collect the "
              "facts, import the story cards, compile the wiki (Claude plans and writes the pages; code checks and lints them), package the skill. The skill "
              "is one folder: SKILL.md, references, a 76-page wiki and calculator scripts. Play: in any AI chat that "
              "takes the skill or the four-file pack, the boss reads the wiki and runs the calculators if it can, then you make your case "
              "and it replies in character for 6 to 10 exchanges; when you type end, a coach scores you and your "
              "progress is saved to a file and a dashboard.")
    def band(y: int, h: int, label: str, title: str, cls: str = "", hero: bool = False) -> None:
        svg.band(20, y, W - 40, h, hero)
        svg.text(60, y + 50, label, f"label {cls}".strip())
        svg.text(60, y + 88, title, "title")
    def down(y1: int, y2: int) -> None:
        svg.arrow(W / 2, y1 + 4, W / 2, y2 - 4)

    band(20, 290, "1 · DATA", "Where the facts and stories come from")
    row(svg, 140, [(["Singapore CPI"], "amber", ["SingStat open API,", "fetched by script"]),
                   (["Leave rules,", "graduate pay"], "amber", ["from official sources,", "each one cited"]),
                   (["48 workplace", "stories"], "", ["paraphrased, linked,", "one short quote at most"])],
        h=140, joined=False)
    down(310, 350)
    band(350, 300, "2 · BUILD, ONCE", "Python scripts, standard library only")
    row(svg, 470, [(["collect_facts.py"], "", ["pay data, adjusted", "for inflation"]),
                   (["import_research", "_cards.py"], "", ["fixes quotes, caps", "any outlet at 25%"]),
                   (["compile_wiki.py"], "violet", ["Claude plans, then writes;", "code checks and lints"]),
                   (["package_skill.py"], "", ["a zip, and a", "4-file pack"])], h=150)
    down(650, 690)
    band(690, 300, "3 · THE SKILL", "One folder, readable by people and models")
    row(svg, 810, [(["SKILL.md"], "violet", ["the rules: be a", "fair boss, then coach"]),
                   (["references/"], "", ["what makes a case", "strong; boss types"]),
                   (["wiki/"], "sky", ["76 linked pages:", "objections, moves, stories"]),
                   (["scripts/"], "amber", ["leave days, pay gap,", "progress, dashboard"])], h=150, joined=False)
    down(990, 1030)
    band(1030, 510, "4 · PLAY", "In any AI chat that takes the skill, or the 4-file pack", "sky", hero=True)
    spots = row(svg, 1150, [(["The boss reads", "the wiki"], "sky", ["index, level, objections,", "stories; calculators if it can"]),
                            (["You make", "your case"], "sky"),
                            (["The boss replies", "in character"], "sky")], h=120, cls_arrow="sky")
    (x2, w2), (x3, w3) = spots[1], spots[2]
    svg.add(f'<path class="arrow sky" d="M{x3 + w3 / 2} 1274 C{x3 + w3 / 2} 1306 {x2 + w2 / 2} 1306 {x2 + w2 / 2} 1278"/>')
    svg.text(x2 + w2 / 2 + (x3 - x2) / 2, 1338, "6 to 10 exchanges, conceding only to evidence", "note", "middle")
    row(svg, 1362, [(["You type", "end"], ""), (["Coach: score on", "six checks, what", "the boss hid"], "pink"),
                    (["progress.md"], "amber"), (["dashboard", ".html"], "amber")], h=110)
    svg.text(60, 1515, "CLAUDE · GEMINI · CHATGPT BUSINESS · COPILOT · CURSOR · OR ANY CHAT WITH PROJECTS",
             "label")
    return svg


FIGURES = {"fig-rag-vs-wiki": fig_rag_vs_wiki, "fig-end-to-end": fig_end_to_end}

if __name__ == "__main__":
    for name, draw in FIGURES.items():
        figure = draw()
        figure.save(HERE / f"{name}.svg")
        print(f"wrote {name}.svg")
