"""The synced-text check, with words supplied instead of a speech model."""

from types import SimpleNamespace

import pytest

from nw.text_sync import text_sync_check, text_sync_findings
from nw.validation import validate

_LINES = ["the first line here", "then a second one", "and a third arrives",
          "a fourth follows on", "the fifth is last"]


def _cues():
    return [(10.0 * i, 10.0 * i + 4, text) for i, text in enumerate(_LINES)]


def _words(offset=lambda i: 0.0, lines=_LINES):
    return [
        (10.0 * i + k + offset(i), 10.0 * i + k + 0.8 + offset(i), word)
        for i, text in enumerate(lines)
        for k, word in enumerate(text.split())
    ]


def test_a_track_in_sync_has_no_findings():
    assert text_sync_findings(_cues(), _words()) == []


def test_growing_offset_is_reported_as_drift_and_per_cue():
    findings = text_sync_findings(_cues(), _words(lambda i: 0.8 * i))
    assert findings[0].where == "whole file" and "+3.2s" in findings[0].message
    assert [(f.severity, f.where) for f in findings[1:]] == [
        ("error", "cue 3 at 20.0s"),
        ("error", "cue 4 at 30.0s"),
        ("error", "cue 5 at 40.0s"),
    ]


def test_a_missed_first_word_does_not_move_the_cue():
    words = [w for w in _words() if w[2] != "then"]
    assert text_sync_findings(_cues(), words) == []


def test_other_audio_is_an_error_not_a_pass():
    other = _words(lines=["completely unrelated speech entirely"] * 5)
    [finding] = text_sync_findings(_cues(), other)
    assert finding.severity == "error" and "too few" in finding.message


def test_the_check_runs_through_validate():
    check = text_sync_check(lambda path: _words(lambda i: 2.0))
    target = SimpleNamespace(path="audio.mp3", cues=_cues())
    report = validate(target, checks=(check,))
    assert not report.ok and report.complete
    as_mapping = {"path": "audio.mp3", "cues": _cues()}
    assert not validate(as_mapping, checks=(check,)).ok


def test_a_dropped_first_word_or_a_label_never_judges_the_cue_by_its_end():
    cues = [(10.0 * i, 10.0 * i + 9, f"JOHN: [sighs] {t}") for i, t in enumerate(_LINES)]
    assert text_sync_findings(cues, _words()) == []


def test_audio_cut_short_is_reported():
    findings = text_sync_findings(_cues(), _words(lines=_LINES[:3]), unheard_run=2)
    assert [f.where for f in findings] == ["cues 4 to 5, from 30.0s"]


def test_one_outlier_is_not_drift_and_a_constant_shift_is_said_once():
    [one] = text_sync_findings(_cues(), _words(lambda i: 6.0 if i == 4 else 0.0))
    assert one.where == "cue 5 at 40.0s"
    [all_of_them] = text_sync_findings(_cues(), _words(lambda i: 2.0))
    assert all_of_them.message == "the whole track is off by +2.0s"


def test_a_repeated_line_and_a_stray_word_raise_nothing():
    lines = ["sing it again now", "sing it again now", "sing it again now"]
    cues = [(10.0 * i, 10.0 * i + 4, t) for i, t in enumerate(lines)]
    assert text_sync_findings(cues, _words(lines=lines[:2])) == []


def test_cue_order_unspaced_scripts_and_whisper_words():
    assert text_sync_findings(_cues()[::-1], _words()) == []
    cues = [(0.0, 2.0, "\u4eca\u5929\u5929\u6c14\u5f88\u597d")]
    words = [{"start": 0.1 * k, "end": 0.1 * k + 0.1, "word": c} for k, c in enumerate(cues[0][2])]
    assert text_sync_findings(cues, words) == []


def test_a_misspelled_threshold_fails_when_the_check_is_built():
    with pytest.raises(TypeError):
        text_sync_check(lambda p: [], warn_sec=1.0)
    assert text_sync_check(lambda p: [], cost="paid").cost == "paid"
