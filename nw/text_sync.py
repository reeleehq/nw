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
from collections.abc import Callable, Iterable, Mapping
from difflib import SequenceMatcher
from typing import Any

from .validation import Check, Finding

__all__ = ["text_sync_findings", "text_sync_check"]

CHECK_NAME = "text.matches_audio"

#: Per-cue offsets, after the BBC subtitle guidelines' synchronisation tolerance.
DFLT_WARN_S = 1.0
DFLT_ERROR_S = 1.5
#: Below this share of cues found in the audio, the verdict is "cannot tell".
DFLT_MIN_FOUND = 0.5
#: A cue edge is judged by a word at most this many words in from that edge.
_EDGE_WORDS = 2
DFLT_MAX_FINDINGS = 10


def _triple(item: Any) -> tuple[float, float, str]:
    if isinstance(item, Mapping):
        return float(item["start"]), float(item["end"]), str(item["text"])
    start, end, text = item
    return float(start), float(end), str(text)


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def _offsets(cues: list, words: list) -> dict[int, float]:
    """``{cue index: heard time - stated time}`` for the cues found in the audio."""
    heard = [(tok, s, e) for s, e, text in words for tok in _tokens(text)]
    said = [
        (tok, i, k)
        for i, (_, _, text) in enumerate(cues)
        for k, tok in enumerate(_tokens(text))
    ]
    last = {i: k for _, i, k in said}
    matcher = SequenceMatcher(
        None, [t for t, _, _ in said], [t for t, _, _ in heard], autojunk=False
    )
    starts: dict[int, float] = {}
    ends: dict[int, float] = {}
    for a, b, size in matcher.get_matching_blocks():
        for n in range(size):
            _, i, k = said[a + n]
            _, heard_start, heard_end = heard[b + n]
            if k < _EDGE_WORDS and i not in starts:
                # words before this one in the cue are spoken before it
                starts[i] = heard_start - cues[i][0] if k == 0 else None
            if k == last[i]:
                ends[i] = heard_end - cues[i][1]
    out = {}
    for i in range(len(cues)):
        offset = starts.get(i)
        if offset is None:
            offset = ends.get(i)
        if offset is not None:
            out[i] = offset
    return out


def _drift(points: list[tuple[float, float]]) -> float:
    """Change in offset across the file, from a least-squares line."""
    n = len(points)
    if n < 3:
        return 0.0
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    var = sum((x - mx) ** 2 for x, _ in points)
    if not var:
        return 0.0
    slope = sum((x - mx) * (y - my) for x, y in points) / var
    return slope * (max(x for x, _ in points) - min(x for x, _ in points))


def text_sync_findings(
    cues: Iterable[Any],
    words: Iterable[Any],
    *,
    warn_s: float = DFLT_WARN_S,
    error_s: float = DFLT_ERROR_S,
    min_found: float = DFLT_MIN_FOUND,
    max_findings: int = DFLT_MAX_FINDINGS,
) -> list[Finding]:
    """Findings for cues whose words are heard at another time than stated.

    Reports the worst ``max_findings`` cues, a ``drift`` finding when the offset
    grows or shrinks across the file, and an error when too few cues can be found
    in the audio to judge (which is not a pass).
    """
    cues = [c for c in map(_triple, cues) if _tokens(c[2])]
    words = sorted(map(_triple, words))
    if not cues:
        return []
    offsets = _offsets(cues, words)
    findings = []
    if len(offsets) < min_found * len(cues):
        findings.append(
            Finding(
                check=CHECK_NAME,
                severity="error",
                message=(
                    f"only {len(offsets)} of {len(cues)} cues were found in the "
                    f"audio, too few to judge their timing"
                ),
                where="whole file",
                remedy="check this is the track for this audio, and its language",
            )
        )
    drift = _drift([(cues[i][0], off) for i, off in offsets.items()])
    if abs(drift) >= warn_s:
        findings.append(
            Finding(
                check=CHECK_NAME,
                severity="error" if abs(drift) >= error_s else "warn",
                message=f"the text drifts from the audio by {drift:+.1f}s over the file",
                where="whole file",
                remedy=(
                    "look for time that is in the audio and not in the timeline, "
                    "or the reverse, at every clip edge (crossfades, padding)"
                ),
                evidence={"drift_s": round(drift, 3)},
            )
        )
    late = sorted(
        (i for i, off in offsets.items() if abs(off) >= warn_s),
        key=lambda i: -abs(offsets[i]),
    )
    for i in sorted(late[:max_findings]):
        off = offsets[i]
        findings.append(
            Finding(
                check=CHECK_NAME,
                severity="error" if abs(off) >= error_s else "warn",
                message=(
                    f"the words are heard {abs(off):.1f}s "
                    f"{'after' if off > 0 else 'before'} the text says"
                ),
                where=f"cue {i + 1} at {cues[i][0]:.1f}s",
                evidence={"offset_s": round(off, 3), "cues_off": len(late)},
            )
        )
    return findings


def text_sync_check(
    transcribe: Callable[[Any], Iterable[Any]], **thresholds: Any
) -> Check:
    """A :class:`~nw.validation.Check` that hears the audio with ``transcribe``.

    The target it validates has ``path`` and ``cues`` (attributes or keys). Register
    it where a transcriber is available::

        register_check(text_sync_check(my_word_transcriber))
    """

    def run(target: Any, _context: Mapping[str, Any]) -> list[Finding]:
        get = target.__getitem__ if isinstance(target, Mapping) else None
        path = get("path") if get else target.path
        cues = get("cues") if get else target.cues
        return text_sync_findings(cues, transcribe(path), **thresholds)

    return Check(
        name=CHECK_NAME,
        summary="the synced text matches the audio",
        run=run,
        cost="dear",
        parallel_safe=False,
        example_requests=(
            "are the captions in sync",
            "check the transcript timing",
            "does the text follow the sound",
        ),
    )
