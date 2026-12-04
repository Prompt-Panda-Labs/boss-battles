"""Tests for packaging the skill: one zip for tools with skills, one small pack for chats without them."""

import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

import package_skill as pk  # noqa: E402


def _skill(tmp_path, description="Practice asking your boss for things. Use for Boss Battles."):
    skill = tmp_path / "boss-battles"
    for folder in ("references", "wiki/levels", "wiki/stories", "scripts/__pycache__"):
        (skill / folder).mkdir(parents=True)
    (skill / "SKILL.md").write_text(f"---\nname: boss-battles\ndescription: {description}\n---\n\n# Boss Battles\n"
                                    "Read [wiki/index.md](wiki/index.md).\n", encoding="utf-8")
    (skill / "references" / "levels.md").write_text("# Levels\n", encoding="utf-8")
    (skill / "wiki" / "index.md").write_text("# Wiki\n- [L2](levels/level-2.md)\n", encoding="utf-8")
    (skill / "wiki" / "levels" / "level-2.md").write_text("# Level 2\n- [A](../stories/a.md)\n", encoding="utf-8")
    (skill / "wiki" / "stories" / "a.md").write_text("# Story A\n", encoding="utf-8")
    (skill / "scripts" / "pay_gap.py").write_text("print(1)\n", encoding="utf-8")
    (skill / "scripts" / "__pycache__" / "pay_gap.cpython-313.pyc").write_bytes(b"x")
    (skill / "progress.md").write_text("my rounds\n", encoding="utf-8")
    return skill


def test_the_zip_holds_one_top_level_folder_named_like_the_skill_without_personal_files(tmp_path):
    out = pk.build_zip(_skill(tmp_path), tmp_path / "dist")
    names = zipfile.ZipFile(out).namelist()
    assert out.name == "boss-battles.zip"
    assert "boss-battles/SKILL.md" in names and "boss-battles/wiki/stories/a.md" in names
    assert all(n.startswith("boss-battles/") for n in names)
    assert not any("__pycache__" in n or n.endswith("progress.md") for n in names)


def test_the_projects_pack_fits_five_files_and_carries_every_page_once(tmp_path):
    skill = _skill(tmp_path)
    out = pk.build_projects_pack(skill, tmp_path / "dist")
    files = sorted(p.name for p in out.iterdir())
    assert files == ["boss-battles-guide.md", "boss-battles-stories.md", "boss-battles-wiki.md", "instructions.md"]
    packed = "".join((out / f).read_text(encoding="utf-8") for f in files if f != "instructions.md")
    for page in ("references/levels.md", "wiki/index.md", "wiki/levels/level-2.md", "wiki/stories/a.md"):
        assert packed.count(f"===== FILE: {page} =====") == 1
    assert "progress.md" not in packed and "pay_gap.py" not in packed
    instructions = (out / "instructions.md").read_text(encoding="utf-8")
    assert "Read [wiki/index.md](wiki/index.md)." in instructions and "name: boss-battles" not in instructions
    assert "FILE:" in instructions  # tells the model how to find a linked page in the attached files


def test_the_zip_refuses_a_skill_that_breaks_the_strictest_install_rules(tmp_path):
    with pytest.raises(ValueError, match="200"):
        pk.build_zip(_skill(tmp_path, description="x" * 201), tmp_path / "dist")
    other = tmp_path / "other"
    other.mkdir()
    renamed = _skill(other)
    renamed = renamed.rename(other / "boss-battles-v2")
    with pytest.raises(ValueError, match="folder"):
        pk.build_zip(renamed, tmp_path / "dist")


def test_the_quick_version_is_one_paste_with_the_rules_but_no_stories_or_scripts(tmp_path):
    skill = _skill(tmp_path)
    (skill / "references" / "coach.md").write_text("# Coach\nScore each check.\n", encoding="utf-8")
    (skill / "wiki" / "facts").mkdir()
    (skill / "wiki" / "facts" / "leave.md").write_text("# Leave\n| Months | Days |\n", encoding="utf-8")
    out = pk.build_quick(skill, tmp_path / "dist")
    text = out.read_text(encoding="utf-8")
    assert out.name == "boss-battles-quick.txt"
    assert text.startswith("Boss Battles, quick version.") and "name: boss-battles" not in text
    for page in ("references/levels.md", "references/coach.md", "wiki/facts/leave.md"):
        assert text.count(f"===== FILE: {page} =====") == 1
    assert "Story A" not in text and "print(1)" not in text and "my rounds" not in text
    (skill / "references" / "levels.md").write_text("word " * 4000, encoding="utf-8")
    with pytest.raises(ValueError, match="pastes on a phone"):
        pk.build_quick(skill, tmp_path / "dist")

