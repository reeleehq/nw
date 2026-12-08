"""Does a synced text track match the audio it describes? (nw#287)

A timeline can drift from its audio while every unit test passes: a crossfade that
is in the sound and not in the timestamps adds a fraction of a second per clip, and
only a long production shows it. This compares each cue's timestamps with where its
words are actually heard.

Hearing is a seam: :func:`text_sync_check` takes ``transcribe``, a callable
``path -> words``, so nw depends on no speech model. A word and a cue are each a
``(start_s, end_s, text)`` triple or a mapping with ``start``, ``end`` and ``text``.

>>> cues = [(0.0, 1.0, "Hello there"), (5.0, 6.0, "General Kenobi")]
>>> words = [(0.1, 0.4, "hello"), (0.5, 0.9, "there,"),
...          (7.1, 7.5, "general"), (7.6, 8.0, "Kenobi.")]
>>> [(f.severity, f.where) for f in text_sync_findings(cues, words)]
[('error', 'cue 2 at 5.0s')]
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from difflib import SequenceMatcher
from inspect import signature
from itertools import combinations
from statistics import median
from typing import Any

from .validation import Check, Finding

__all__ = ["text_sync_findings", "text_sync_check"]

CHECK_NAME = "text.matches_audio"

#: Per-cue offsets, after the BBC subtitle guidelines' synchronisation tolerance.
DFLT_WARN_S = 1.0
DFLT_ERROR_S = 1.5
#: Below this share of cues found in the audio, the verdict is "cannot tell".
DFLT_MIN_FOUND = 0.5
#: This many cues in a row heard nowhere is reported (truncated or wrong audio).
DFLT_UNHEARD_RUN = 3
DFLT_MAX_FINDINGS = 10
#: Words in a row that must match before they place a cue: one alone can be a
#: stray "the" far from where it belongs.
_MIN_RUN_WORDS = 2
#: Share of cues that must be off alike for it to be one shift of the whole track.
_MOSTLY = 0.8
#: Points used to fit the drift line; more add time and no precision.
_MAX_FIT_POINTS = 200

#: Han, kana and Thai are written without spaces: each character is a token.
_UNSPACED = "\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff"
_TOKEN = re.compile(rf"[{_UNSPACED}]|[^\W{_UNSPACED}]+")
#: Bracketed sound descriptions and a leading ``NAME:`` are shown, not spoken.
_NOT_SPOKEN = re.compile(r"\[[^\]]*\]|^\s*[A-Z][A-Z .'-]*:")


def _triple(item: Any) -> tuple[float, float, str]:
    if isinstance(item, Mapping):
        text = item["text"] if "text" in item else item["word"]
        return float(item["start"]), float(item["end"]), str(text)
    if hasattr(item, "start"):
        text = getattr(item, "text", None) or item.word
        return float(item.start), float(item.end), str(text)
    start, end, text = item
    return float(start), float(end), str(text)


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(unicodedata.normalize("NFKC", text).casefold())


def _match(spoken: list[list[str]], starts: list[float], words: list):
    """``(found, offsets)``: the cues heard, and ``heard - stated`` start times.

    Only a cue whose first word is matched gets an offset: a subtitle's end says
    when it leaves the screen, not when the speech stops. A line that occurs more
    than once gets none, since it may be matched to the wrong occurrence.
    """
    heard = [(tok, s) for s, _, text in words for tok in _tokens(text)]
    said = [(tok, i, k) for i, toks in enumerate(spoken) for k, tok in enumerate(toks)]
    repeats = Counter(tuple(toks) for toks in spoken)
    matcher = SequenceMatcher(
        None, [t for t, _, _ in said], [t for t, _ in heard], autojunk=False
    )
    found, offsets = set(), {}
    for a, b, size in matcher.get_matching_blocks():
        if size < _MIN_RUN_WORDS:
            continue
        for n in range(size):
            _, i, k = said[a + n]
            found.add(i)
            if k == 0 and repeats[tuple(spoken[i])] == 1:
                offsets[i] = heard[b + n][1] - starts[i]
    return found, offsets


def _drift(points: list[tuple[float, float]]) -> float:
    """Change in offset across the file, from a Theil-Sen line (outlier-proof)."""
    if len(points) < 3:
        return 0.0
    points = sorted(points)
    sample = points[:: max(1, len(points) // _MAX_FIT_POINTS)]
    slopes = [
        (y2 - y1) / (x2 - x1)
        for (x1, y1), (x2, y2) in combinations(sample, 2)
        if x2 != x1
    ]
    if not slopes:
        return 0.0
    return median(slopes) * (points[-1][0] - points[0][0])


def _is_constant(offsets: Iterable[float], shift: float, tolerance: float) -> bool:
    """Whether at least three cues, and most of them, are off by about ``shift``."""
    offsets = list(offsets)
    near = sum(abs(o - shift) <= tolerance for o in offsets)
    return len(offsets) >= 3 and near >= _MOSTLY * len(offsets)


def _unheard_runs(judgeable: list[int], found: set, *, at_least: int):
    run: list[int] = []
    for i in [*judgeable, None]:
        if i is not None and i not in found:
            run.append(i)
            continue
        if len(run) >= at_least:
            yield run
        run = []


def text_sync_findings(
    cues: Iterable[Any],
    words: Iterable[Any],
    *,
    warn_s: float = DFLT_WARN_S,
    error_s: float = DFLT_ERROR_S,
    min_found: float = DFLT_MIN_FOUND,
    unheard_run: int = DFLT_UNHEARD_RUN,
    max_findings: int = DFLT_MAX_FINDINGS,
) -> list[Finding]:
    """Findings for cues whose words are heard at another time than stated.

    Reports, in this order: too few cues found to judge (which is not a pass),
    runs of cues heard nowhere, drift across the file or a constant shift, and the
    worst ``max_findings`` cues that differ from that overall picture. Cue numbers
    count the cues as given. One-word cues are not judged on their own.
    """

    def finding(severity: str, message: str, where: str = "whole file", **kw):
        return Finding(
            check=CHECK_NAME, severity=severity, message=message, where=where, **kw
        )

    def grade(seconds: float) -> str:
        return "error" if abs(seconds) >= error_s else "warn"

    given = [_triple(c) for c in cues]
    order = sorted(range(len(given)), key=lambda i: given[i][0])
    spoken = [_tokens(_NOT_SPOKEN.sub(" ", given[i][2])) for i in order]
    starts = [given[i][0] for i in order]
    found, offsets = _match(spoken, starts, sorted(map(_triple, words)))
    judgeable = [i for i, toks in enumerate(spoken) if len(toks) >= _MIN_RUN_WORDS]
    if not judgeable:
        return []

    findings = []
    n_found = sum(i in found for i in judgeable)
    if n_found < min_found * len(judgeable):
        findings.append(
            finding(
                "error",
                f"only {n_found} of {len(judgeable)} cues were found in the audio, "
                f"too few to judge their timing",
                remedy="check this is the track for this audio, and its language",
            )
        )
    else:
        for run in _unheard_runs(judgeable, found, at_least=unheard_run):
            findings.append(
                finding(
                    "error",
                    f"{len(run)} cues in a row are not heard at all",
                    f"cues {order[run[0]] + 1} to {order[run[-1]] + 1}, "
                    f"from {starts[run[0]]:.1f}s",
                    remedy="check the audio is complete and carries this speech",
                )
            )

    drift = _drift([(starts[i], off) for i, off in offsets.items()])
    shift = median(offsets.values()) if offsets else 0.0
    expected = {i: 0.0 for i in offsets}
    if abs(drift) >= warn_s:
        findings.append(
            finding(
                grade(drift),
                f"the text drifts from the audio by {drift:+.1f}s over the file",
                remedy=(
                    "look for time that is in the audio and not in the timeline, "
                    "or the reverse, at every clip edge (crossfades, padding)"
                ),
                evidence={"drift_s": round(drift, 3)},
            )
        )
    elif abs(shift) >= warn_s and _is_constant(offsets.values(), shift, warn_s / 2):
        expected = {i: shift for i in offsets}
        findings.append(
            finding(
                grade(shift),
                f"the whole track is off by {shift:+.1f}s",
                remedy=f"move every cue by {shift:+.1f}s",
                evidence={"shift_s": round(shift, 3)},
            )
        )

    off = sorted(
        (i for i, o in offsets.items() if abs(o - expected[i]) >= warn_s),
        key=lambda i: -abs(offsets[i]),
    )
    for i in sorted(off[:max_findings]):
        seconds = offsets[i]
        findings.append(
            finding(
                grade(seconds),
                f"the words are heard {abs(seconds):.1f}s "
                f"{'after' if seconds > 0 else 'before'} the text says",
                f"cue {order[i] + 1} at {starts[i]:.1f}s",
                evidence={"offset_s": round(seconds, 3), "cues_off": len(off)},
            )
        )
    return findings


def text_sync_check(
    transcribe: Callable[[Any], Iterable[Any]],
    *,
    cost: str = "dear",
    **thresholds: Any,
) -> Check:
    """A :class:`~nw.validation.Check` that hears the audio with ``transcribe``.

    The target it validates has ``path`` and ``cues`` (attributes or keys). Register
    it where a transcriber is available::

        register_check(text_sync_check(my_word_transcriber))

    Pass ``cost="paid"`` when the transcriber bills, so it is never auto-selected.
    """
    signature(text_sync_findings).bind([], [], **thresholds)  # fail on a typo now

    def run(target: Any, _context: Mapping[str, Any]) -> list[Finding]:
        get = target.__getitem__ if isinstance(target, Mapping) else None
        path = get("path") if get else target.path
        cues = get("cues") if get else target.cues
        return text_sync_findings(cues, transcribe(path), **thresholds)

    return Check(
        name=CHECK_NAME,
        summary="the synced text matches the audio",
        run=run,
        cost=cost,
        parallel_safe=False,
        example_requests=(
            "are the captions in sync",
            "check the transcript timing",
            "does the text follow the sound",
        ),
    )
