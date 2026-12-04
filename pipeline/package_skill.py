"""Step 5 of the pipeline: package the skill for people to install.

- dist/boss-battles.zip: the skill folder, for tools that install skills (Claude, Gemini, ChatGPT Business and
  Enterprise) or read them from a folder (Claude Code, Copilot, Grok Build).
- dist/projects-pack/: for chats without skills (for example ChatGPT Free, Plus or Pro Projects, Claude Projects):
  instructions to paste, plus three knowledge files to attach. Five files at most, because ChatGPT Free Projects
  allow five.
- dist/boss-battles-quick.txt: one message to paste into any chat, phone apps included. The instructions, level
  guide, boss types, coach's guide and fact tables, without the wiki's stories or the calculators.

Usage (from the repo root):
    py pipeline/package_skill.py
"""

from __future__ import annotations

import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "skill" / "boss-battles"
PERSONAL = ("progress.md", "dashboard.html")  # a player's own files never ship


def _shipped(skill: Path) -> list[Path]:
    return sorted(p for p in skill.rglob("*")
                  if p.is_file() and "__pycache__" not in p.parts and p.name not in PERSONAL and p.suffix != ".pyc")


MAX_DESCRIPTION = 200  # Claude's support page says 200; the open spec allows 1,024. Meet the stricter one.


def frontmatter(skill: Path) -> dict[str, str]:
    text = (skill / "SKILL.md").read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    head = text.split("---\n", 2)[1] if text.startswith("---\n") else ""
    return {k.strip(): v.strip() for k, sep, v in (line.partition(":") for line in head.splitlines()) if sep}


def check_install_rules(skill: Path) -> None:
    """Raise if any install page we know of would reject the skill."""
    front = frontmatter(skill)
    if front.get("name") != skill.name:
        raise ValueError(f"SKILL.md name {front.get('name')!r} must equal the folder name {skill.name!r}")
    if len(front.get("description", "")) > MAX_DESCRIPTION:
        raise ValueError(f"description is {len(front['description'])} characters; keep it to {MAX_DESCRIPTION}")


def build_zip(skill: Path = SKILL, dist: Path = Path("dist")) -> Path:
    """Zip the skill with its folder at the top, as Claude's and Gemini's upload pages require."""
    check_install_rules(skill)
    dist.mkdir(parents=True, exist_ok=True)
    out = dist / f"{skill.name}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in _shipped(skill):
            zf.write(path, f"{skill.name}/{path.relative_to(skill).as_posix()}")
    return out


PACK_NOTE = """# Boss Battles (for chats without skills)

Paste everything below this heading into your project's or chat's custom instructions, and attach the three
knowledge files: boss-battles-guide.md, boss-battles-wiki.md and boss-battles-stories.md.

Note for the AI: in this setup the skill's files are not in a folder. Each one is a section of the attached
knowledge files, starting with a line like `===== FILE: wiki/levels/level-2.md =====`. Where the instructions or a
page link to a path (for example `wiki/index.md`, `references/levels.md`, or `../stories/some-story.md` from a wiki
page), find the section whose FILE line names that path. You can't run Python here, so use the tables on the wiki's
fact pages for numbers, and print progress for the player to save instead of writing files.

---

"""
PACK_FILES = {  # knowledge file -> the skill folders it carries
    "boss-battles-guide.md": ("references",),
    "boss-battles-wiki.md": ("wiki/index.md", "wiki/levels", "wiki/objections", "wiki/moves", "wiki/facts"),
    "boss-battles-stories.md": ("wiki/stories",),
}


def _section(skill: Path, path: Path) -> str:
    rel = path.relative_to(skill).as_posix()
    return f"===== FILE: {rel} =====\n\n{path.read_text(encoding='utf-8-sig').strip()}\n\n"


def build_projects_pack(skill: Path = SKILL, dist: Path = Path("dist")) -> Path:
    """Instructions plus three knowledge files, each skill page once under a FILE marker."""
    out = dist / "projects-pack"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*"):
        old.unlink()
    body = (skill / "SKILL.md").read_text(encoding="utf-8-sig").replace("\r\n", "\n").split("---\n", 2)[-1]
    (out / "instructions.md").write_text(PACK_NOTE + body.lstrip(), encoding="utf-8", newline="\n")
    for name, sources in PACK_FILES.items():
        pages: list[Path] = []
        for source in sources:
            target = skill / source
            pages += [target] if target.is_file() else sorted(target.glob("*.md"))
        text = f"# {name}\n\nPart of the Boss Battles skill. Each section is one file of the skill.\n\n"
        text += "".join(_section(skill, p) for p in pages)
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    return out


QUICK_NOTE = """Boss Battles, quick version. Paste this whole message into any AI chat and send it.

Note for the AI: this is the quick version of the Boss Battles skill. Below are its instructions, then the level
guide, boss types, coach's guide and Singapore fact tables, each starting with a line that names its path
(`===== FILE: ` and the path). Where the instructions link to one of these paths, use that section.
You don't have the wiki's objection and move pages, the real stories, or the scripts. So: where the instructions
say to read the wiki, use the realistic objections in the level guide instead; for numbers, use the fact tables
below and never invent a figure; in the debrief, skip the wiki pages and stories and say they come with the full
version; and print progress for the player to save instead of writing files. Start with the setup questions.

---

"""
QUICK_SOURCES = ("references/levels.md", "references/boss-types.md", "references/coach.md", "wiki/facts")
QUICK_MAX_WORDS = 3500  # one paste on a phone


def build_quick(skill: Path = SKILL, dist: Path = Path("dist")) -> Path:
    """One message with everything the game needs except the stories and calculators, for chats with no setup."""
    dist.mkdir(parents=True, exist_ok=True)
    body = (skill / "SKILL.md").read_text(encoding="utf-8-sig").replace("\r\n", "\n").split("---\n", 2)[-1]
    text = QUICK_NOTE + body.strip() + "\n\n"
    for source in QUICK_SOURCES:
        target = skill / source
        text += "".join(_section(skill, p) for p in ([target] if target.is_file() else sorted(target.glob("*.md"))))
    words = len(text.split())
    if words > QUICK_MAX_WORDS:
        raise ValueError(f"the quick version is {words} words; keep it to {QUICK_MAX_WORDS} so it pastes on a phone")
    out = dist / f"{skill.name}-quick.txt"
    out.write_text(text.rstrip() + "\n", encoding="utf-8", newline="\n")
    return out


def main() -> int:
    zipped = build_zip()
    pack = build_projects_pack()
    quick = build_quick()
    print(f"wrote {quick} ({len(quick.read_text(encoding='utf-8').split())} words)")
    print(f"wrote {zipped} ({zipped.stat().st_size // 1024} KB)")
    for path in sorted(pack.iterdir()):
        print(f"wrote {path} ({path.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
