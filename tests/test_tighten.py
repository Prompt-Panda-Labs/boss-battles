"""Tests for shortening the still stretches in the demo videos: the plan only; ffmpeg is the boundary."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "video"))

import tighten as tv  # noqa: E402


def test_a_short_pause_is_left_alone():
    assert tv.keep_seconds(1.8) == 1.8
    assert tv.cut_plan([(10.0, 11.8)]) == []


def test_a_long_pause_keeps_its_start_and_a_share_of_the_rest():
    assert tv.keep_seconds(12.0) == tv.BASE_S + tv.SHARE * (12.0 - tv.BASE_S)
    assert tv.cut_plan([(10.0, 22.0)]) == [(14.0, 22.0)]


def test_a_longer_pause_still_keeps_longer_but_never_past_the_cap():
    assert tv.keep_seconds(6.0) < tv.keep_seconds(12.0) <= tv.MAX_S
    assert tv.keep_seconds(60.0) == tv.MAX_S


def test_a_still_stretch_that_runs_to_the_end_is_read_from_the_log():
    log = ("[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: 3.5\n"
           "[freezedetect @ 0x1] lavfi.freezedetect.freeze_duration: 4.8\n"
           "[freezedetect @ 0x1] lavfi.freezedetect.freeze_end: 8.3\n"
           "[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: 190.7\n")
    assert tv.parse_stills(log, duration=193.0) == [(3.5, 8.3), (190.7, 193.0)]
