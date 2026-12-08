"""The synced-text check, with words supplied instead of a speech model."""

from types import SimpleNamespace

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
