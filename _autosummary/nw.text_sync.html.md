# nw.text_sync

Does a synced text track match the audio it describes? (nw#287)

A timeline can drift from its audio while every unit test passes: a crossfade that
is in the sound and not in the timestamps adds a fraction of a second per clip, and
only a long production shows it. This compares each cue’s timestamps with where its
words are actually heard.

Hearing is a seam: [`text_sync_check()`](#nw.text_sync.text_sync_check) takes `transcribe`, a callable
`path -> words`, so nw depends on no speech model. A word and a cue are each a
`(start_s, end_s, text)` triple or a mapping with `start`, `end` and `text`.

```pycon
>>> cues = [(0.0, 1.0, "Hello there"), (5.0, 6.0, "General Kenobi")]
>>> words = [(0.1, 0.4, "hello"), (0.5, 0.9, "there,"),
...          (7.1, 7.5, "general"), (7.6, 8.0, "Kenobi.")]
>>> [(f.severity, f.where) for f in text_sync_findings(cues, words)]
[('error', 'cue 2 at 5.0s')]
```

### Functions

| [`text_sync_findings`](#nw.text_sync.text_sync_findings)(cues, words, \*[, warn_s, ...])   | Findings for cues whose words are heard at another time than stated.                                                 |
|-------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------|
| [`text_sync_check`](#nw.text_sync.text_sync_check)(transcribe, \*[, cost])              | A [`Check`](nw.validation.html.md#nw.validation.Check) that hears the audio with `transcribe`. |

### nw.text_sync.text_sync_check(transcribe, `*`, cost='dear', \*\*thresholds)

A [`Check`](nw.validation.html.md#nw.validation.Check) that hears the audio with `transcribe`.

The target it validates has `path` and `cues` (attributes or keys). Register
it where a transcriber is available:

```default
register_check(text_sync_check(my_word_transcriber))
```

Pass `cost="paid"` when the transcriber bills, so it is never auto-selected.

* **Return type:**
  [`Check`](nw.validation.html.md#nw.validation.Check)

### nw.text_sync.text_sync_findings(cues, words, `*`, warn_s=1.0, error_s=1.5, min_found=0.5, unheard_run=3, max_findings=10)

Findings for cues whose words are heard at another time than stated.

Reports, in this order: too few cues found to judge (which is not a pass),
runs of cues heard nowhere, drift across the file or a constant shift, and the
worst `max_findings` cues that differ from that overall picture. Cue numbers
count the cues as given. One-word cues are not judged on their own.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Finding`](nw.validation.html.md#nw.validation.Finding)]
