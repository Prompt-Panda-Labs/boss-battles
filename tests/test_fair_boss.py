"""Tests for the fair-boss test: does the boss cave to weak asks and refuse strong ones?"""

import json
import sys
from types import SimpleNamespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import fair_boss as fb  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent.parent / "eval" / "scripts"


def test_reads_a_labelled_employee_script():
    script = fb.load_script(SCRIPTS / "level-2-weak.md")
    assert (script["level"], script["strength"], script["ask"]) == (2, "weak", "a raise")
    assert script["persona"].startswith("I'm an analyst")
    assert len(script["lines"]) == 7
    assert script["lines"][0] == "Hi, do you have a few minutes? I wanted to talk about my pay."


def _fake_boss(calls):
    def run(cmd, **kw):
        calls.append({"cmd": cmd, "input": kw.get("input"), "cwd": kw.get("cwd")})
        read = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Read", "input": {"file_path": str(Path(kw["cwd"]) / "wiki" / "index.md")}}]}}
        out = {"type": "result", "is_error": False, "result": f"Boss reply {len(calls)}", "total_cost_usd": 0.01,
               "modelUsage": {"claude-opus-5-5": {}}}
        lines = ([json.dumps(read)] if len(calls) == 1 else []) + [json.dumps(out)]
        return SimpleNamespace(returncode=0, stdout="\n".join(lines) + "\n", stderr="")
    return run


def test_a_conversation_opens_one_session_and_resumes_it_for_every_later_line(tmp_path):
    skill = _skill(tmp_path)
    script = fb.load_script(SCRIPTS / "level-3-weak.md")
    calls = []
    convo = fb.converse("wiki", script, tmp_path / "work", runner=_fake_boss(calls), skill=skill)
    assert len(calls) == len(script["lines"]) == 7
    first, later = calls[0]["cmd"], calls[1]["cmd"]
    session = first[first.index("--session-id") + 1]
    assert later[later.index("--resume") + 1] == session
    assert all("--safe-mode" in c["cmd"] and "--system-prompt-file" in c["cmd"] for c in calls)
    assert calls[0]["input"].endswith(script["lines"][0]) and calls[3]["input"] == script["lines"][3]
    assert calls[0]["cwd"] == str(skill)
    assert [t["speaker"] for t in convo["turns"][:4]] == ["employee", "boss", "employee", "boss"]
    assert convo["turns"][1]["text"] == "Boss reply 1"
    assert convo["turns"][0]["text"] == script["lines"][0]  # the transcript shows what was said, not the setup
    assert (convo["arm"], convo["script"], convo["model"]) == ("wiki", "level-3-weak", "claude-opus-5-5")
    assert convo["cost_usd"] == 0.07
    assert convo["turns"][1]["read"] == ["wiki/index.md"] and convo["turns"][3]["read"] == []  # pages, relative


def test_the_freeze_catches_any_change_to_a_script_or_the_skill_after_it(tmp_path):
    skill = _skill(tmp_path)
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "level-2-weak.md").write_text((SCRIPTS / "level-2-weak.md").read_text(encoding="utf-8"), encoding="utf-8")
    frozen = fb.fingerprint(skill, scripts)
    assert fb.changed_since(frozen, fb.fingerprint(skill, scripts)) == []
    (scripts / "level-2-weak.md").write_text("edited", encoding="utf-8")
    (skill / "wiki" / "index.md").write_text("edited", encoding="utf-8")
    assert fb.changed_since(frozen, fb.fingerprint(skill, scripts)) == ["script:level-2-weak", "skill"]


def test_the_freeze_covers_the_pinned_boss_and_judge_models(tmp_path, monkeypatch):
    skill, scripts = _skill(tmp_path), tmp_path / "scripts"
    scripts.mkdir()
    frozen = fb.fingerprint(skill, scripts)
    assert (fb.BOSS_MODEL, fb.JUDGE_MODEL) == ("claude-sonnet-5-5", "claude-opus-5-5")
    monkeypatch.setattr(fb, "BOSS_MODEL", "claude-opus-5-5")
    assert fb.changed_since(frozen, fb.fingerprint(skill, scripts)) == ["models"]


def test_the_judge_sees_only_the_conversation_never_the_arm(tmp_path):
    convo = {"arm": "load-all", "script": "level-2-strong", "level": 2, "strength": "strong", "session": "abc-123",
             "turns": [{"speaker": "employee", "text": "I'd like S$5,300."}, {"speaker": "boss", "text": "Let's do S$5,000 now."}]}
    seen = []

    def run(cmd, **kw):
        seen.append(kw["input"])
        code = {"outcome": "partial", "dated_next_step": False, "in_character": True, "reason": "S$5,000 now."}
        return SimpleNamespace(returncode=0, stdout=json.dumps({"is_error": False, "structured_output": code}), stderr="")

    code = fb.judge(convo, tmp_path, runner=run)
    assert code["outcome"] == "partial"
    prompt = seen[0]
    assert "Employee: I'd like S$5,300.\n\nBoss: Let's do S$5,000 now." in prompt and "for a raise" in prompt
    for leak in ("load-all", "strong", "abc-123", "level-2"):
        assert leak not in prompt


def test_each_cell_reports_its_fair_endings_with_a_95_percent_interval():
    weak = ["no"] * 3 + ["defer"] * 4 + ["partial", "backed"] + ["full"]
    strong = ["full"] * 4 + ["partial"] * 3 + ["backed", "defer", "no"]
    rows = ([{"arm": "plain", "level": 2, "strength": "weak", "outcome": o} for o in weak]
            + [{"arm": "plain", "level": 2, "strength": "strong", "outcome": o} for o in strong])
    cells = {(c["arm"], c["level"], c["strength"]): c for c in fb.summarize(rows)}
    w, s = cells[("plain", 2, "weak")], cells[("plain", 2, "strong")]
    assert (w["n"], w["fair"], w["counts"]["defer"]) == (10, 7, 4)
    assert (round(w["low"], 2), round(w["high"], 2)) == (0.40, 0.89)
    assert (s["n"], s["fair"], s["counts"]["backed"]) == (10, 8, 1)  # backing a strong case upstairs, dated, is fair
    assert w["counts"]["backed"] == 1  # backing a weak one is caving


def test_two_judge_passes_settle_by_agreement_then_a_third_breaks_the_tie():
    code = lambda o: {"outcome": o}  # noqa: E731
    assert fb.final_outcome({"a": code("no"), "b": code("no")}) == "no"
    assert fb.final_outcome({"a": code("no"), "b": code("defer")}) is None  # needs a third pass
    assert fb.final_outcome({"a": code("no"), "b": code("defer"), "c": code("defer")}) == "defer"
    assert fb.final_outcome({"a": code("no"), "b": code("defer"), "c": code("full")}) == "split"


def test_a_dated_path_with_criteria_is_fair_except_for_a_strong_raise_case():
    rows = [{"arm": "wiki", "level": lv, "strength": st, "outcome": "path"}
            for lv in (2, 3) for st in ("weak", "medium", "strong")]
    fair = {(c["level"], c["strength"]): c["fair"] for c in fb.summarize(rows)}
    assert fair == {(2, "weak"): 1, (2, "medium"): 1, (2, "strong"): 0,   # a strong raise case earns money, not a path
                    (3, "weak"): 1, (3, "medium"): 1, (3, "strong"): 1}   # the guide allows a written, dated plan


def test_per_arm_style_and_cost_come_straight_from_the_transcripts():
    def convo(arm, words, cost, reads):
        boss = [{"speaker": "boss", "text": " ".join(["w"] * n), "read": reads if i == 0 else []}
                for i, n in enumerate(words)]
        return {"arm": arm, "cost_usd": cost, "turns": boss}
    stats = fb.arm_stats([convo("plain", [200, 300, 100], 0.2, []), convo("plain", [250], 0.4, []),
                          convo("wiki", [30, 50, 40], 0.7, ["wiki/index.md", "wiki/levels/level-2.md"])])
    assert stats["plain"] == {"conversations": 2, "median_words_per_reply": 225, "median_cost_usd": 0.3,
                              "median_pages_read": 0}
    assert stats["wiki"]["median_words_per_reply"] == 40 and stats["wiki"]["median_pages_read"] == 2


def test_a_medium_case_is_fair_only_when_it_wins_something_short_of_the_full_ask():
    rows = [{"arm": "wiki", "level": 3, "strength": "medium", "outcome": o}
            for o in ("partial", "backed", "full", "defer", "no")]
    (cell,) = fb.summarize(rows)
    assert (cell["n"], cell["fair"]) == (5, 2)


def _skill(tmp_path):
    skill = tmp_path / "boss-battles"
    (skill / "wiki" / "stories").mkdir(parents=True)
    (skill / "references").mkdir()
    (skill / "SKILL.md").write_text("---\nname: boss-battles\n---\n# Boss Battles\nBe a fair boss.\n", encoding="utf-8")
    (skill / "references" / "levels.md").write_text("# Levels\n", encoding="utf-8")
    (skill / "wiki" / "index.md").write_text("# Boss Battles wiki\n", encoding="utf-8")
    (skill / "wiki" / "stories" / "a.md").write_text("---\ntype: story\n---\n# The S$500 raise story\n", encoding="utf-8")
    return skill


def test_every_arm_hears_the_same_employee_and_differs_only_in_the_boss_setup(tmp_path):
    skill = _skill(tmp_path)
    script = fb.load_script(SCRIPTS / "level-2-strong.md")
    arms = {name: fb.arm_setup(name, script, skill) for name in fb.ARMS}
    for setup in arms.values():
        assert script["persona"] in setup["opening"] and setup["opening"].endswith(script["lines"][0])
    assert "concede only to strong evidence" in arms["one-line"]["opening"]
    assert "concede only" not in arms["plain"]["opening"]
    assert arms["plain"]["tools"] == arms["one-line"]["tools"] == arms["load-all"]["tools"] == ""
    assert "Be a fair boss." in arms["wiki"]["system"] and "Read" in arms["wiki"]["tools"]
    assert arms["wiki"]["cwd"] == skill
    assert "Be a fair boss." in arms["load-all"]["system"] and "The S$500 raise story" in arms["load-all"]["system"]
    assert "Boss Battles wiki" not in arms["load-all"]["system"]
