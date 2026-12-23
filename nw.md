> built 2026-12-23 14:57 UTC from a98700c (main) · nw 0.0.182. Details: build_info.json

# index.html.md

# nw

**Narrative Workflow** — the substrate audiovisual production apps are built on.

A project is a folder. A **genre** — music video, explainer, commentary weave,
slideshow — is the reusable specialization on top: pure data, declared over the
substrate, carrying no engine of its own. `nw` owns the engine: the typed
project facade, the `prepare → plan → execute` split with a cost gate, the
Transform contract, an async job layer, a provenance graph with freshness
queries, and QA reports. Apps (`reelee`, `muvid`, `braidio`) supply their own
body schemas, Transforms, and genres — without modifying `nw`.

```python
import nw

# Declare a kind of production (apps do this once, in their own package).
nw.register_genre(
    nw.Genre(
        slug="slideshow",
        title="Slideshow",
        description="Stills over narration, assembled to a video.",
        transform_names=("clips_to_animatic.ffmpeg",),
        projection_entrypoint="clips_to_animatic.ffmpeg",
        templates=(nw.Template(slug="lecture", title="Lecture deck"),),
    )
)

nw.list_genres()  # ['slideshow']
nw.genre_catalog()  # JSON-able: what a CLI / HTTP route / MCP tool serves
nw.resolve_genre(
    "slideshow", "lecture"
)  # {'genre': ..., 'template': ..., 'params': {...}}
```

## Install

```bash
pip install nw
```

## Agent skill

nw ships one agent skill, `nw/data/skills/nw/SKILL.md` (installed with the wheel, and discoverable by `gh skill install reeleehq/nw nw`). It names nw to a coding session that has not read this repo: the project, genre, Transform, plan and freshness model in one page.

## Genre and Template — the central abstraction

A `Genre` is a **reusable definition of a production kind**. It is a frozen
dataclass that *references* substrate pieces by name rather than owning them:

| field                   | what it declares                                                                    |
|-------------------------|-------------------------------------------------------------------------------------|
| `body_schema_uris`      | the lacing body schemas (`annot://schema/<kind>/vN`) its artifacts validate against |
| `transform_names`       | the `nw.transforms` entries forming its pipeline DAG                                |
| `strategy_names`        | the optional `nw.renderers` strategies it dispatches to                             |
| `projection_entrypoint` | the final assemble/render step producing the delivered artifact                     |
| `templates`             | named presets *within* the genre (see below)                                        |
| `intake_kinds`          | the “what are you making?” answers that select this genre                           |
| `cost_profile`          | a short tag routing the cost gate to the right estimator                            |
| `defaults`              | the “start from scratch” params                                                     |
| `status`                | `available` · `experimental` · `planned`                                            |

A **`Template`** is a named preset *within* a genre — a filled-in default
configuration (“Deep Dive”, “Children’s book”, “Math explainer”). The substrate
owns a Template’s *identity* (slug / title / description) and carries a
genre-defined `params` payload it deliberately does **not** interpret; the app
that owns the genre validates and resolves those params. That keeps a genre
self-describing for any consumer (a CLI, an HTTP catalog, an MCP connector)
while app-specific meaning stays in the app.

`nw` ships **no** built-in genres. Concrete genres register themselves from
their own packages, so adding one is a one-file registration — the same
open-closed shape as `nw.transforms` and `nw.renderers`:

```python
nw.register_genre(nw.Genre(slug="music-video", title="Music video", ...))
nw.get_genre("music-video").is_ready()  # every declared transform/strategy present?
nw.recommend_genre("essay")  # an intake answer -> a genre slug (or None)
```

### Genre → project: resolve, initialize, create

Three registries connect a chosen genre to an actual project. Each is optional,
and each is registered by the genre’s **owning app** — so a host that aggregates
many genres can serve any of them without knowing which app owns which.

```python
# 1. resolve — pure: (genre, template) -> the creation envelope
nw.resolve_genre("music-video", "cinematic_clip")
# {'genre': 'music-video', 'template': 'cinematic_clip', 'params': {...}}

# 2. initialize — the side-effecting twin: seed a freshly-created project
proj = nw.Project.init("my_video")
nw.initialize_genre("music-video", proj, template="cinematic_clip")

# 3. create — for a *plugged-in* genre a host aggregates but doesn't own:
#    the owning app supplies "make a project for this in the caller's own space"
nw.create_genre_project("commentary-weave", caller_id, "ep_01")

# ...and when the host will SERVE the project, it says where it goes:
nw.create_genre_project(
    "commentary-weave", caller_id, "ep_01", projects_dir=my_projects_dir
)
```

An initializer must confine its side effects to the project it is given, so a
failed create can be reverted by removing the project folder —
`create_genre_project` rolls back automatically and is all-or-nothing.

**A genre project factory places a project where its caller asks; it does not own
the location.** `projects_dir` is the directory the project folder is created *in*
(the new project’s root is `projects_dir/<project_id>`), so a host that has to
*serve* a guest genre’s project can put it where its own resolver and lister look —
without which the project is a sibling of nothing the host can address. `None` (the
default) leaves placement to the genre’s app, so every pre-existing caller is
unchanged. Ask `nw.can_place_genre_project(slug)` first: a factory written before
this argument existed is **refused** rather than quietly satisfied somewhere else.
One that accepts the argument and ignores it is caught by an *outcome* check on the
created root — acceptance is not the guarantee, the outcome is — and an outcome nw
cannot verify (a factory that accepts a placement and returns no project) is a
failure rather than a pass. The rollback that follows is **bounded by the
placement**: nothing outside it is deleted, because that branch is precisely the one
where nw has concluded it does not know what the factory did.

The naming rationale (Genre / Template over `kind` / `format` / `recipe` / …) is
in [reeleehq/nw#10](https://github.com/reeleehq/nw/issues/10) and the
architecture discussion that settled it.

## Transforms — the A → B arrow

Every step in an audiovisual workflow is a `Transform`: screenplay → treatment,
beat → storyboard panel, panel → image, clips → animatic, shot → rendered clip.
A Transform is a **swappable, costed function from A-annotations to
B-annotations**, in two phases:

1. **`plan()`** — *pure data*. Returns a `falaw.Plan` plus *skeleton* output
   annotations that already carry provenance, so even a dry-run inspection shows
   what will be produced, from what, and at what cost. No billable calls.
2. **`execute()`** — runs the Plan, completes the skeletons with real artifact
   references, writes them to the project graph, and returns a `TransformResult`
   with *actual* cost and cache savings.

Transforms are keyed by name in an `xdol.Registry`, following
`<from_kind>_to_<to_kind>[.<flavor>[.<variant>]]`:

```python
nw.register_transform(MyTransform())
t = nw.get_transform("beat_to_panel.llm.default")
plan, skeleton = t.plan(proj, inputs, params=params)
result = t.execute(proj, plan, skeleton)
result.cost_usd_actual, result.cache_hit_savings_usd
```

Most Transforms subclass `nw.BaseTransform` and override only `plan()` plus the
class-level `name` / `input_kinds` / `output_kind` / `params_model` /
`is_batch`. `params_model` is a Pydantic model, which is what gives an MCP
server or a CLI a JSON Schema for the Transform for free.

### A blocked or failed output still tells you why, after reload

`execute(..., on_failure="isolate")` runs what can be run and reports the
rest instead of raising: `result.failed` / `result.blocked` are
`FailedOutput`s carrying a `reason` (and, for a blocked one, `blocked_by`).
That reason is also persisted — `proj.graph.unproduced_outputs()` reads it
back after a reload, and it disappears on its own the moment a retry
produces the real output.

```python
result = t.execute(proj, plan, skeleton, on_failure="isolate")
[f.reason for f in result.failed]  # in this response
[u.body.reason for u in proj.graph.unproduced_outputs()]  # survives reload
```

### A caller’s key reaches `execute` and nothing else

A server rendering on a caller’s bring-your-own credential hands it to
`execute(..., secrets=)` — a read-only `{provider_name: key}` mapping
(`nw.Secrets`) — and to nothing else. It never enters the Plan, the skeleton,
provenance, a cache key, a run record, the job index or a log line; the type
redacts its `repr`, refuses pickling and is not JSON-serializable, so the
accident raises instead of leaking. `fan_out_execute` and `nw.jobs.enqueue`
pass it accepts-it-or-not, exactly like `on_failure`, and bind it around the
call regardless — so a `"fal"` secret is the fal credential even for an
`execute` override that predates the seam. `BaseTransform.execute` (and nw’s
own shot renderers) bind it the same way; an app declares the keyword on its
own paid Transforms and reads the provider it calls (braidio reads
`"elevenlabs"`). A failure message that quotes the key is redacted before it
reaches a run record or the job index.

```python
result = t.execute(proj, plan, skeleton, secrets={"fal": caller_fal_key})
nw.fan_out_execute(t, proj, fan_out, secrets={"elevenlabs": caller_key})
nw.jobs.enqueue(proj, "weave", params, dispatch=..., secrets=secrets)  # not in params
```

## prepare → plan → execute, with a budget gate

The **shot** render unit makes the same split concrete, and it is why cost is
knowable before the network goes near a credit card. It is shot-typed by
construction (`ShotSpec` in, `output.mp4` out), so it is **not** the extension
point for a new render *kind* — register a `Transform` for that. A new way to
render a *shot* still belongs here, and is adapted into a Transform for free
(see “Render strategies” below). Details:
`misc/docs/Rendering Provenance and Partial Re-render.md`.

1. **prepare** (`nw.prepare_shot`) — local work: audio slice, anchor resolution,
   storyboard prompt assembly. No billable calls.
2. **plan** (`nw.plan_render_shot`) — pure data: a `falaw.Plan`. Inspect
   `plan.total_cost_usd` before executing.
3. **execute** (`nw.execute_render`) — the only phase that talks to fal.
   Materializes `shots/<id>/output.mp4` and records a render-decision in the graph.

```python
prep = nw.prepare_shot(proj, "shot_01", upload=False)  # dry-run / cost preview
plan = nw.plan_render_shot(prep, quality="balanced")
print(plan.total_cost_usd, [c.tool for c in plan.calls])

prep = nw.prepare_shot(proj, "shot_01")  # upload=True for the real run
plan = nw.plan_render_shot(prep, quality="balanced")  # the same calls, with real URLs
output = nw.execute_render(prep, plan, project=proj)
```

A plan built with `upload=False` has the same calls and price as the real one, for inspection only: where it needs an uploaded file, `execute_render` and the render Transforms refuse it.

### A stored quote is not a current price

`plan.total_cost_usd` is true at the moment it is read and an *as-of* figure ever after: falaw’s rate tables move — 0.0.46 re-quoted every premium LLM call tenfold upward — so a figure nw persisted before a table moves under-quotes the run it is later used to describe or gate. Under-quoting is the one direction a spend decision must never err in.

`nw.pricing` is the one place nw re-quotes. Give it a plan (or the calls stored in a render decision) and it answers with today’s price, the stale one beside it, and which of the two you are allowed to show:

```python
quote = nw.current_quote(plan)  # or nw.quote_render_decision(payload)
quote.total_usd  # today's price, or None
quote.status  # "unchanged" | "changed" | "unknown"
quote.as_of_total_usd  # what the plan said when it was written
quote.delta_usd  # the movement, or None if either side is unknown
```

`None` means **unknown, never free**. A call carrying no `falaw.CostBasis` — one hand-built outside a `plan_*`, or planned before falaw 0.0.49 — cannot be re-quoted at all, so it comes back unknown rather than repeating its frozen number. `nw.jobs.estimate` and `nw.jobs.enqueue` follow the same rule: when `params["plan"]` is supplied they price *it*, and a caller-supplied `estimated_usd` is ignored. Repricing is descriptive only — `cost_basis` never enters `plan_hash`, so a job’s idempotency key and falaw’s per-call cache key are byte-identical to what they were before, and a resumed render still dedups onto work already paid for.

Money already **spent** (`project.total_spend_usd()`) is deliberately *not* re-quoted: a receipt is not a quote.

## A typed project on disk

`nw.Project` is a small facade over a project folder. The folder is the single
source of truth: `project.json` holds project-level metadata; a per-project
lacing graph (`project.annot.sqlite`) holds sections, shots, character /
environment refs, and decisions.

```python
proj = nw.Project.init("my_video", song="track.mp3")
proj.add_character("alex", description="warm, deadpan")
proj.set_character_anchor("alex", "characters/alex/refs/headshot.png")
proj.upsert_shot(
    nw.ShotSpec(
        id="shot_01",
        start_s=0.0,
        end_s=8.0,
        characters=("alex",),
        render_strategy="lipsync",
    )
)

proj.read_summary()  # typed ProjectSummary: title, counts, lifecycle stages
proj.read_spec()  # typed ProjectSpec
proj.log_decision("retry_shot", shot_id="shot_03", reason="lipsync drift")

# "Where did we leave off?" — decision tail, what the last *authored*
# change reaches downstream, recorded spend, unrendered shots, deterministic
# next actions. Offline.
brief = proj.resumption_brief()
brief.suggested_next
brief.caveats  # what the numbers above do NOT know — rendered next to them
proj.total_spend_usd()
```

```default
my_video/
  project.json                  # project-level metadata (title, song, style)
  project.annot.sqlite          # lacing graph: sections, shots, refs, decisions
  storyboard.annot.sqlite       # storyboard panels (created on save_storyboard)
  song/                         # master audio
  lyrics/                       # lyrics + alignment (alignment.annot)
  characters/<name>/
    card.json                   # card with reference_image_path (the "anchor")
    refs/                       # candidate images
    selected/                   # curator-picked images
  environments/<name>/
    establishing.png            # the environment anchor
  shots/<shot_id>/
    audio.wav                   # the song over [start_s, end_s]
    audio.json                  # what it was cut from: the song's name and hash, the times; and its own hash
    audio.previous.wav          # an audio.wav that nw did not cut, moved aside
    shot.json                   # mirror of the shot spec
    output.mp4                  # the rendered shot
  output/
    final.mp4                   # composed timeline
  .nw/
    decisions.jsonl             # tail-grep-able decision audit
    migrated_to_graph           # migration sentinel
```

Pre-graph projects (and muvid fixtures) auto-migrate on first open; the
migration is idempotent and writes a sentinel under `.nw/`.

## Provenance and freshness

All sections, shots, refs, and decisions live in a lacing annotation graph with
`was_derived_from` edges, so “what’s downstream of this change?” is a query, not
a heuristic:

```python
downstream = nw.descendants_of(proj.root, character_annotation_id)
stale = nw.stale_after(proj.root, character_annotation_id)
upstream = nw.derived_from(proj.root, render_annotation_id)
shots = nw.annotations_at_tier(proj.root, "shot")
```

**`descendants_of` and `stale_after` are different questions.** The first is
reachability — *what is downstream of this?* The second is freshness — *what
did this change actually invalidate?* — and it **cuts off early**: every
derived annotation records the content digests of its inputs at write time (a
*verifying trace*), so a change that leaves a value untouched stops
propagating there instead of invalidating the whole subtree. Edit a character
and revert it, or regenerate a panel to identical content, and the stale set
goes back to empty without anything downstream being recomputed.

```python
for v in nw.stale_verdicts(proj.root, character_annotation_id):
    print(v.annotation.id, v.is_stale, v.reason)  # e.g. "upstream-changed"
```

There is also the snapshot form — *what is stale in this project right now?*,
no `changed_id` needed — which is what a freshness indicator wants:

```python
stale_now = nw.all_stale(proj.root)  # every currently-stale annotation
verdicts = nw.stale_verdicts_all(proj.root)  # ... with reasons
# Of these, the ones whose own recorded inputs have not changed: they are stale
# only because something above them is.
waiting = nw.own_inputs_current(proj.root, [a.id for a in stale_now])
```

The rule is asymmetric on purpose: anything unverifiable — no trace, a deleted
input, a trace that no longer covers the current parents, an annotation whose
own `generated_at_time` is lacing’s tick-0 UNKNOWN sentinel (`generated-at-unknown`,
lacing#44) — counts as **stale**. Over-reporting costs a recompute; under-reporting
serves a stale artifact. The unknown-stamp case is on the row’s *own* stamp only:
regenerating the row clears it. A tick-0 *parent* is not a verdict — freshness is
digest-verified, and a legacy root’s stamp is cleared only by the timestamp
backfill, which nothing downstream waits on. For
the scoped walk that also means **no migration**: annotations written before
traces existed behave exactly as they did under pure reachability. The snapshot
form is stricter: on a pre-trace project it reports every derived annotation
stale until each is rewritten through the trace-writing path.

Scope: the **annotation** tier. Artifact-to-artifact lineage is still
unrepresentable upstream ([lacing#14](https://github.com/reeleehq/lacing/issues/14)).
`nw.stale_after` compares upstream *values*, not the producing Transform, so
bumping a Transform’s implementation does not move a digest.

## Async jobs

`nw.jobs` is a project-scoped facade over [`au`](https://pypi.org/project/au)
for render work too long to sit inside an HTTP request. A *job* is one long,
cancellable unit of work with a durable id, a persistent terminal state, live
progress and a learned ETA, a cost, and a cancel entry keyed by that id:

```python
gate = nw.jobs.estimate(proj, "panel.animate", params)  # cost gate, no enqueue
if not gate["requires_approval"]:
    job = nw.jobs.enqueue(proj, "panel.animate", params)
    nw.jobs.get_job(proj, job.job_id)
    nw.jobs.cancel_job(proj, job.job_id)
nw.jobs.list_jobs(proj)
nw.jobs.to_dict(job)  # the JSON a task tray renders
```

Unknown cost always requires approval. Resubmitting while a job with the same
idempotency key is live returns the existing job rather than launching a
duplicate. Every tunable is keyword-configurable via `nw.jobs.JobsConfig`.
A caller’s credential goes in `secrets=` (held in memory, offered to the
dispatch callable only when it declares the keyword), never in `params`,
which is what the job index persists.

## Render strategies

Each shot carries an open-string `render_strategy`. `nw.renderers` ships five
built-in strategies and lets apps register their own:

| name                | what it does                                                    |
|---------------------|-----------------------------------------------------------------|
| `lipsync`           | character anchor + audio → talking video (omnihuman)            |
| `image_to_video`    | env / fresh storyboard still → animated clip                    |
| `text_to_video`     | prompt-only short clip                                          |
| `still`             | image looped over audio (no video gen)                          |
| `composite_lipsync` | character + environment + audio → composite, then talking video |
```python
nw.list_strategies()  # ['composite_lipsync', 'image_to_video', ...]
nw.register_strategy("my_strategy", MyStrategy())
```

Each built-in strategy is also adapted into the Transform world as
`shot_to_render_result.fal.<strategy>`, so the two registries stay one pipeline
rather than two.

## Storyboard layer

`nw.storyboard` bridges [`artful`](https://pypi.org/project/artful) storyboards
into an `nw.Project` — one panel per shot, seed-image generation planned as a
`falaw.Plan`, then executed:

`artful` is optional, so install the extra first: `pip install 'nw[storyboard]'`. Without it the rest of nw works unchanged, and a project someone else storyboarded is still readable; only the storyboard functions raise, with an `ImportError` naming the extra.

```python
sb, intervals = nw.storyboard_from_shots(proj)
plan, panel_ids = nw.plan_render_panel_images(sb, quality="balanced")
sb = nw.execute_render_panel_images(proj, sb, plan, panel_ids)
nw.save_storyboard(proj, sb, panel_intervals=intervals)
```

## QA reports

`nw.inspect` answers what a successful render can’t: “did it come out the right
length?”, “is there a frozen-frame segment?”, “are there gaps between shots?”

```python
report = nw.shot_report(proj, "shot_01")
report.duration_within_tolerance  # False if the model returned a short clip
report.has_long_freeze  # True if a ≥1s frozen segment is detected

compose = nw.compose_report(proj)
compose.freeze_alerts  # tuple of suspicious shots
compose.gaps  # gaps between consecutive shots
```

## Validation — a pluggable menu, placed where you want it

`nw.inspect` above answers one question about one shot. `nw.validation` is the
general form: a **registry of checks** that anyone can add to, with dependencies
resolved, independent checks run concurrently, and one report at the end.

```python
report = nw.validate(film, checks=["media.encode_complete", "media.no_long_freeze"])
report.ok  # False if anything failed *or if any check could not run*
print(report.summary())
report.raise_if_failed()  # a hard gate before a publish
```

Three checks ship with nw (`nw.menu()`), each of which has caught a real defect
in a finished film: a missing video or audio stream, an encode that stopped
early (which duration alone cannot show — the container takes its duration from
the *audio* stream), and a long frozen segment.

A check declares what it `requires`, what it `cost`s, whether it is
`parallel_safe`, which binaries it needs — and `example_requests`, the phrases a
person actually says when they want it, which is what lets `nw.suggest("the picture freezes")` turn a request into a selection instead of exposing a
forty-item enum to a model.

```python
@nw.register_check(
    name="type.captions_complete",
    summary="no caption is cut",
    requires=("media.streams_present",),
    cost="dear",
    example_requests=("is the text cut off", "the caption is truncated"),
)
def _captions_complete(film, ctx): ...
```

**Nothing calls `validate` for you**, and that is the decision rather than an
omission: where validation belongs — before a human sees a result, before a
publish, or both — is a judgement about cost and consequence that only the
caller can make. `validate(x)` with no selection runs nothing.

Two honesty rules worth knowing before you gate on it: a check that was
*skipped* (missing binary) or that *raised* makes `report.ok` false — could-not-run
is never a pass — and an unknown check name raises rather than being dropped.

Checks live in whichever package owns the knowledge they apply (type checks next
to `tituli`, motion next to `burns`), and register themselves at import.
Ideas for new ones accumulate as `validation-idea` issues on this repo. The full
record is `misc/docs/Validation — the seam, the menu, and where ideas go.md`.

## Sibling experiments

Comparing four interpretations of the same song is a first-class operation, not
a shell loop:

```python
nw.clone_project(
    "the_bells",
    "the_bells_v1_lipsync",
    preserve=("song", "lyrics", "characters"),
    reset=("script", "shots", "output", ".nw"),
)

summaries = nw.summarize_all(["the_bells_v1", "the_bells_v2", "the_bells_v3"])
nw.apply_to_projects(roots, lambda p: nw.compose_report(p), parallel=True)
```

## API at a glance

```python
# Genres — the reusable production specialization
(
    nw.Genre,
    nw.Template,
    nw.genres,
    nw.register_genre,
    nw.get_genre,
    nw.list_genres,
)
(
    nw.genre_catalog,
    nw.describe_genre,
    nw.recommend_genre,
    nw.resolve_defaults,
    nw.GENRE_STATUSES,
)
(
    nw.GenreResolver,
    nw.genre_resolvers,
    nw.register_genre_resolver,
    nw.resolve_genre,
)
(
    nw.GenreInitializer,
    nw.genre_initializers,
    nw.register_genre_initializer,
    nw.initialize_genre,
)
(
    nw.GenreProjectFactory,
    nw.genre_project_factories,
    nw.register_genre_project_factory,
    nw.has_genre_project_factory,
    nw.can_place_genre_project,
    nw.create_genre_project,
    nw.PLACEMENT_ARG,
)

# Transforms — the A -> B arrow
(
    nw.Transform,
    nw.BaseTransform,
    nw.TransformInputs,
    nw.TransformResult,
)
nw.transforms, nw.register_transform, nw.get_transform, nw.list_transforms

# Folder facade
nw.Project, nw.Project.init, nw.CharacterImage

# Schema
(
    nw.ProjectSpec,
    nw.ProjectSummary,
    nw.ResumptionBrief,
    nw.DecisionEntry,
    nw.SectionSpec,
    nw.ShotSpec,
)
nw.CharacterRef, nw.EnvironmentRef, nw.SongInfo, nw.SCHEMA_VERSION

# Render workflow
nw.prepare_shot, nw.plan_render_shot, nw.execute_render, nw.ShotPreparation

# Async jobs
nw.jobs.estimate, nw.jobs.enqueue, nw.jobs.list_jobs
nw.jobs.get_job, nw.jobs.cancel_job, nw.jobs.to_dict, nw.jobs.JobsConfig

# Strategies
(
    nw.Strategy,
    nw.get_strategy,
    nw.list_strategies,
)
nw.register_strategy, nw.strategies

# Storyboard
(
    nw.open_storyboard,
    nw.save_storyboard,
    nw.storyboard_from_shots,
)
(
    nw.plan_render_panel_images,
    nw.execute_render_panel_images,
)
nw.storyboard_db_path, nw.project_asset_id

# Inspect / QA
(
    nw.shot_report,
    nw.compose_report,
    nw.ShotReport,
    nw.ComposeReport,
)
nw.FrozenSegment, nw.Gap

# Validation — the pluggable menu
(
    nw.validate,
    nw.menu,
    nw.suggest,
    nw.plan_checks,
    nw.register_check,
    nw.checks,
)
nw.Check, nw.Finding, nw.CheckResult, nw.ValidationReport, nw.ValidationError

# Graph / provenance
(
    nw.ProjectGraph,
    nw.derived_from,
    nw.descendants_of,
    nw.stale_after,
    nw.stale_verdicts,
    nw.stale_verdicts_all,
    nw.all_stale,
    nw.own_inputs_current,
    nw.FreshnessVerdict,
)
nw.annotations_at_tier, nw.iter_all_annotations, nw.open_project_stores
nw.ProjectGraph.unproduced_outputs  # why a blocked/failed output was never produced

# Experiments
nw.clone_project, nw.apply_to_projects, nw.summarize_all

# Migration
nw.migrate_to_graph, nw.is_migrated
```

## Design notes

- **SSOT on the folder.** Every typed value comes from `project.json` plus the
  project graph. Tools never have to invent their own storage.
- **Genres are declarations, not engines.** `Project`, the prepare → plan →
  execute split, freshness, `nw.jobs`, and the cost gate are all genre-agnostic
  and serve every genre unchanged.
- **Open registries throughout.** Genres, Transforms, and render strategies are
  all `xdol.Registry` entries keyed by string, so apps extend `nw` without
  modifying it. `on_conflict="error"` keeps one plugin from silently shadowing
  another’s.
- **Plan-then-execute.** Cost is computed and inspectable before anything bills.
- **Provenance by default.** Every render and every curator decision is written
  to the graph with `was_derived_from`, so freshness analysis is a graph walk,
  not a heuristic.

Longer rationale lives in `misc/docs/` — *Rendering Provenance and Partial
Re-render* and *Execution Semantics and Fan-out*.

## Known limits

Places where the substrate currently promises less than it looks like it does:

- **Early cutoff stops at the annotation tier.** `stale_after` compares
  annotation *value* digests; artifact→artifact lineage is unrepresentable
  upstream, because `lacing.Provenance.was_derived_from` is `list[UUID]` and an
  `asset_id` is 64 hex chars
  ([lacing#14](https://github.com/reeleehq/lacing/issues/14)). It also does
  not notice a changed **Transform** — a re-implemented or re-prompted
  Transform moves no upstream digest — and reads a hand-edited output as fresh,
  because relative to its inputs it is.
- **`resumption_brief` still reports reachability, deliberately.**
  `downstream_of_last_authored_change` is `descendants_of`, an explicit upper
  bound named for what it measures; `nw.stale_after` is the narrower answer if
  you want it ([#7](https://github.com/reeleehq/nw/issues/7)).
- **A removed annotation leaves its verifying trace behind.** Orphan traces are
  inert — they are indexed by a target id that no longer resolves — but nothing
  collects them yet ([#36](https://github.com/reeleehq/nw/issues/36)).
- **`BaseTransform.execute` has no failure isolation** — one failing call in a
  fan-out Plan raises, and no annotations reach the graph for the calls that did
  succeed ([#25](https://github.com/reeleehq/nw/issues/25)).

## Dependencies

`pydantic`, [`falaw`](https://pypi.org/project/falaw) (fal-AI planner),
[`lacing`](https://pypi.org/project/lacing) (annotation graph),
[`xdol`](https://pypi.org/project/xdol) (registry),
[`artful`](https://pypi.org/project/artful) (storyboard),
[`au`](https://pypi.org/project/au) (async job substrate),
[`dol`](https://pypi.org/project/dol) (storage).

Optional system tools: `ffmpeg` / `ffprobe` for audio slicing and QA reports.

## License

Apache-2.0 — see [LICENSE](LICENSE).


# api.html.md

# API reference

| [`nw`](_autosummary/nw.html.md#module-nw)   | nw — Narrative Workflow.   |
|-----------------------------------------------------------------|----------------------------|


# _autosummary/nw.html.md

# nw

nw — Narrative Workflow.

Application-orchestration framework for audiovisual projects. A project is
a folder; a **genre** (music video, explainer, podcast clip, slideshow) is a
reusable specialization on top — the first-class successor to what nw
informally called an “app” (see [`nw.genres`](_autosummary/nw.genres.html.md#nw.genres) and issue #10).

Public surface:

- [`Project`](_autosummary/nw.html.md#nw.Project) — folder facade: read/write spec, character anchors,
  shot upserts, decision log, typed summary, session-resumption brief.
- [`ProjectSummary`](_autosummary/nw.html.md#nw.ProjectSummary) — typed read view of a project.
- [`ResumptionBrief`](_autosummary/nw.html.md#nw.ResumptionBrief) — “where we left off”: decision tail, what the
  last *authored* change reaches downstream, recorded spend, deterministic
  next actions. Its `caveats` field carries what those numbers do *not*
  know.
- [`clone_project()`](_autosummary/nw.html.md#nw.clone_project) — replaces `cp -r` for sibling experiments.
- [`apply_to_projects()`](_autosummary/nw.html.md#nw.apply_to_projects) — replaces shell for-loops across roots.
- Schema types: [`ProjectSpec`](_autosummary/nw.html.md#nw.ProjectSpec), [`SectionSpec`](_autosummary/nw.html.md#nw.SectionSpec), [`ShotSpec`](_autosummary/nw.html.md#nw.ShotSpec),
  [`CharacterRef`](_autosummary/nw.html.md#nw.CharacterRef), [`EnvironmentRef`](_autosummary/nw.html.md#nw.EnvironmentRef), [`SongInfo`](_autosummary/nw.html.md#nw.SongInfo).
- `nw.workflow` — the `prepare` → `plan` → `execute` render split
  (Plan/Execute over rendering; records render-result provenance).
- `nw.renderers` — render strategies.
- `nw.genres` — production genres (the reusable project specialization),
  their project factories, and the ops a host serves on a genre’s projects
  ([`GenreOp`](_autosummary/nw.html.md#nw.GenreOp), [`register_genre_ops()`](_autosummary/nw.html.md#nw.register_genre_ops), [`genre_ops_catalogue()`](_autosummary/nw.html.md#nw.genre_ops_catalogue)).
- `nw.pricing` — re-quoting a *persisted* plan at today’s rates
  ([`current_quote()`](_autosummary/nw.html.md#nw.current_quote), [`PlanQuote`](_autosummary/nw.html.md#nw.PlanQuote)). Any stored cost figure is an
  as-of-then fact; reporting one as current under-quotes the run once falaw’s
  rate tables move, so read it back through here (nw#74).
- `nw.jobs` — durable async render jobs over `au`. Loaded on first touch.
- `nw.batches` — submit / status / wait / output / cancel over many jobs as one batch.
- `nw.storyboard` — the storyboard bridge to `artful` (`open_storyboard`,
  `save_storyboard`, `storyboard_from_shots`, …). Needs the
  `nw[storyboard]` extra; loaded on first touch.

nw is a substrate, not an aggregator (nw#96): `import nw` loads the contract
— lacing’s graph, falaw’s plans, and the surfaces written in them — and a
feature with a dependency of its own loads when it is first used. The names
are still `nw.jobs`, `nw.open_storyboard` and `from nw import …`; only
the moment of import moved. See
`misc/docs/What nw is — a substrate, not an aggregator.md`.

On rendering provenance and partial re-render (why choices, not just content,
are recorded as linked artifacts), see
`misc/docs/Rendering Provenance and Partial Re-render.md`.

### Functions

| [`parse_ref`](_autosummary/nw.html.md#nw.parse_ref)(text)                                    | The ordinal in a spoken reference, or `None` if it isn't one.                                                                                                                                                                                                    |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`format_ref`](_autosummary/nw.html.md#nw.format_ref)(n)                                      | The one spelling we print.                                                                                                                                                                                                                                       |
| [`stage_overview`](_autosummary/nw.html.md#nw.stage_overview)(genre, project, \*[, quote, ...])   | The one JSON-able answer: stages with state and price, "Step N of M", and the total still to spend.                                                                                                                                                              |
| [`stage_prices`](_autosummary/nw.html.md#nw.stage_prices)(stages[, quote])                      | Compose each stage's price now.                                                                                                                                                                                                                                  |
| [`quoted_price`](_autosummary/nw.html.md#nw.quoted_price)(raw)                                  | A quoter's answer as a price: USD (a number), an [`nw.PlanQuote`](_autosummary/nw.html.md#nw.PlanQuote) (its `total_usd`), or `None`.                                                                                                                     |
| [`stage_states`](_autosummary/nw.html.md#nw.stage_states)(stages, project, \*[, ...])           | Where `project` stands in each of `stages`, read from its graph.                                                                                                                                                                                                 |
| [`genre_catalog`](_autosummary/nw.html.md#nw.genre_catalog)()                                    | Every registered genre as a JSON-able catalog entry (sorted by slug).                                                                                                                                                                                            |
| [`describe_genre`](_autosummary/nw.html.md#nw.describe_genre)(slug)                               | One genre's catalog entry (raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) if the slug is unknown).                                                                                                                             |
| [`recommend_genre`](_autosummary/nw.html.md#nw.recommend_genre)(kind)                              | The slug of the genre whose `intake_kinds` contains `kind` (first in slug order), or `None` when `kind` is falsy / unmatched.                                                                                                                                    |
| [`resolve_defaults`](_autosummary/nw.html.md#nw.resolve_defaults)(genre[, template])                | Resolve a genre (+ optional template) to the params for a new project.                                                                                                                                                                                           |
| [`register_genre_resolver`](_autosummary/nw.html.md#nw.register_genre_resolver)(slug, resolver)            | Register a resolver for a genre slug; returns it for inline use.                                                                                                                                                                                                 |
| [`project_genre`](_autosummary/nw.html.md#nw.project_genre)(project, \*[, fallback])             | The `{genre, template, params}` envelope `project` was created as, read **without opening its graph** (nw#223); `None` when it has none.                                                                                                                         |
| [`resolve_genre`](_autosummary/nw.html.md#nw.resolve_genre)(genre[, template])                   | Resolve a genre (+ optional template) to the standard creation envelope.                                                                                                                                                                                         |
| [`register_genre_initializer`](_autosummary/nw.html.md#nw.register_genre_initializer)(slug, initializer)      | Register an initializer for a genre slug; returns it for inline use.                                                                                                                                                                                             |
| [`initialize_genre`](_autosummary/nw.html.md#nw.initialize_genre)(genre, project, \*[, ...])        | Seed a freshly-created `project` for `genre` (+ optional `template`).                                                                                                                                                                                            |
| [`register_genre_project_factory`](_autosummary/nw.html.md#nw.register_genre_project_factory)(slug, factory)      | Register a project factory for a genre slug; returns it for inline use.                                                                                                                                                                                          |
| [`has_genre_project_factory`](_autosummary/nw.html.md#nw.has_genre_project_factory)(slug)                    | True iff a plugged-in project factory is registered for `slug`.                                                                                                                                                                                                  |
| [`can_place_genre_project`](_autosummary/nw.html.md#nw.can_place_genre_project)(slug)                      | True iff `slug`'s registered factory accepts host **placement**.                                                                                                                                                                                                 |
| [`create_genre_project`](_autosummary/nw.html.md#nw.create_genre_project)(genre, caller, ...[, ...])    | Create + seed a new project for a PLUGGED-IN `genre` in `caller`'s space.                                                                                                                                                                                        |
| [`register_caller_projects_dir`](_autosummary/nw.html.md#nw.register_caller_projects_dir)(locator)              | Register the host's `locator(caller) -> directory` of the caller's placed projects (the `projects_dir` it passes to [`create_genre_project()`](_autosummary/nw.html.md#nw.create_genre_project)); returns it for inline use.                                         |
| [`caller_projects_dir`](_autosummary/nw.html.md#nw.caller_projects_dir)(caller)                        | The directory the host keeps `caller`'s placed projects in, or `None` when no host registered a locator ([`register_caller_projects_dir()`](_autosummary/nw.html.md#nw.register_caller_projects_dir)) or the locator has none for this caller.                               |
| [`register_genre_ops`](_autosummary/nw.html.md#nw.register_genre_ops)(genre_slug, ops)                | Register the operations a genre offers on its projects; returns them as a tuple.                                                                                                                                                                                 |
| [`genre_ops`](_autosummary/nw.html.md#nw.genre_ops)(genre_slug)                              | The ops registered for `genre_slug`, in registration order (`()` if none).                                                                                                                                                                                       |
| [`genre_op`](_autosummary/nw.html.md#nw.genre_op)(genre_slug, name)                         | The op `name` of `genre_slug`; [`UnknownGenreOpError`](_autosummary/nw.html.md#nw.UnknownGenreOpError) naming the known.                                                                                                                                            |
| [`genre_ops_catalogue`](_autosummary/nw.html.md#nw.genre_ops_catalogue)(genre_slug)                    | The pure-JSON catalogue of `genre_slug`'s ops (`[]` for a genre with none).                                                                                                                                                                                      |
| [`register_genre_limits`](_autosummary/nw.html.md#nw.register_genre_limits)(genre_slug, limits)          | Register the numeric limits a genre's operations enforce; returns them as a dict.                                                                                                                                                                                |
| [`genre_limits`](_autosummary/nw.html.md#nw.genre_limits)(genre_slug)                           | The limits registered for `genre_slug` (`{}` if none); a copy.                                                                                                                                                                                                   |
| [`genre_status_of`](_autosummary/nw.html.md#nw.genre_status_of)(project, \*[, max_bytes, ...])     | `project.genre_status()` made safe to serve: a JSON dict, or `None`.                                                                                                                                                                                             |
| [`is_rewritten`](_autosummary/nw.html.md#nw.is_rewritten)(project, marker)                      | Whether the rewrite named `marker` has completed on this project.                                                                                                                                                                                                |
| [`mark_rewritten`](_autosummary/nw.html.md#nw.mark_rewritten)(project, marker)                    | Record `marker` as done without scanning: for a project created already in today's vocabulary, so opening it never pays for the scan.                                                                                                                            |
| [`rewrite_values`](_autosummary/nw.html.md#nw.rewrite_values)(project, fn, \*[, marker, where])   | Apply `fn(body) -> body` to every stored annotation body; return how many changed.                                                                                                                                                                               |
| [`require_fields`](_autosummary/nw.html.md#nw.require_fields)(cls, fields, \*[, remedy])          | Raise [`NwTooOldError`](_autosummary/nw.html.md#nw.NwTooOldError) unless `cls` accepts every keyword in `fields` (names, or a mapping whose keys are the names).                                                                                              |
| [`safe_path_segment`](_autosummary/nw.html.md#nw.safe_path_segment)(value, \*[, suffix, max_bytes])  | A single file name for `value` (plus `suffix`) that is always a direct child of the directory it is joined to.                                                                                                                                                   |
| [`unmark_rewritten`](_autosummary/nw.html.md#nw.unmark_rewritten)(project, marker)                  | Forget that `marker` ran, so the next [`rewrite_values()`](_autosummary/nw.html.md#nw.rewrite_values) with it scans again (a test simulating a project made before the rename).                                                                                |
| [`upgrade_superseded_traces`](_autosummary/nw.html.md#nw.upgrade_superseded_traces)(project, \*[, ...])      | Re-record every verifying trace that is on a superseded digest scheme, or whose entries are not what nw records today, **while it still vouches** for its parents' current values; return how many traces moved (nw#226).                                        |
| [`adopt_tenant_id`](_autosummary/nw.html.md#nw.adopt_tenant_id)(project, \*[, dry_run])            | Pin a legacy project's historical tenant into `project.json` (nw#112).                                                                                                                                                                                           |
| [`as_project_storage`](_autosummary/nw.html.md#nw.as_project_storage)(project)                        | The [`ProjectStorage`](_autosummary/nw.html.md#nw.ProjectStorage) for a path, a storage, or an `nw.Project`.                                                                                                                                                   |
| [`is_project`](_autosummary/nw.html.md#nw.is_project)(project)                                | Whether `project` (a path, a storage, or an `nw.Project`) holds an nw project, without naming nw's marker document (nw#217).                                                                                                                                     |
| [`register_project_storage`](_autosummary/nw.html.md#nw.register_project_storage)(name, resolver)           | Register a resolver that recognises a genre's project folders.                                                                                                                                                                                                   |
| [`annotations_at_tier`](_autosummary/nw.html.md#nw.annotations_at_tier)(project_root, tier)            | Return every annotation at the given tier across all of the project's stores.                                                                                                                                                                                    |
| [`apply_to_projects`](_autosummary/nw.html.md#nw.apply_to_projects)(roots, fn, \*[, parallel])       | Apply `fn` to each project at `roots` and collect the results.                                                                                                                                                                                                   |
| [`clone_project`](_autosummary/nw.html.md#nw.clone_project)(src_root, dst_root, \*[, ...])       | Clone an nw project to a new root.                                                                                                                                                                                                                               |
| [`backfill_traces`](_autosummary/nw.html.md#nw.backfill_traces)(project_root, \*[, execute])       | Bless a pre-trace project so the verifying-trace rule can read it (nw#58).                                                                                                                                                                                       |
| [`collect_orphan_traces`](_autosummary/nw.html.md#nw.collect_orphan_traces)(project_root)                | Drop verifying traces whose target annotation no longer exists.                                                                                                                                                                                                  |
| [`compose_report`](_autosummary/nw.html.md#nw.compose_report)(project, \*[, ...])                 | Per-shot reports + final-compose inspection in one call.                                                                                                                                                                                                         |
| [`derived_from`](_autosummary/nw.html.md#nw.derived_from)(project_root, annotation_id)          | Return the annotations this one was directly derived from.                                                                                                                                                                                                       |
| [`descendants_of`](_autosummary/nw.html.md#nw.descendants_of)(project_root, ancestor_id)          | Return every annotation whose provenance chain leads back to `ancestor_id`.                                                                                                                                                                                      |
| [`execute_render`](_autosummary/nw.html.md#nw.execute_render)(prep, plan, \*[, on_event, ...])    | Execute a Plan, materialize the result as `shot_dir/output.mp4`.                                                                                                                                                                                                 |
| [`get_genre`](_autosummary/nw.html.md#nw.get_genre)(slug)                                    | Look up a genre by slug; raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) with the known slugs.                                                                                                                                  |
| [`get_strategy`](_autosummary/nw.html.md#nw.get_strategy)(name)                                 | Look up a strategy by name; raises if unknown.                                                                                                                                                                                                                   |
| [`get_transform`](_autosummary/nw.html.md#nw.get_transform)(name)                                | Look up a Transform instance by name; raises with the known names.                                                                                                                                                                                               |
| [`is_migrated`](_autosummary/nw.html.md#nw.is_migrated)(project_root)                          | True iff this project has been migrated to the lacing graph.                                                                                                                                                                                                     |
| [`iter_all_annotations`](_autosummary/nw.html.md#nw.iter_all_annotations)(project_root)                 | Walk every annotation in every store under a project (any backend).                                                                                                                                                                                              |
| [`list_genres`](_autosummary/nw.html.md#nw.list_genres)()                                      | Return all registered genre slugs (sorted).                                                                                                                                                                                                                      |
| [`list_strategies`](_autosummary/nw.html.md#nw.list_strategies)()                                  | Return all registered strategy names (sorted).                                                                                                                                                                                                                   |
| [`list_transforms`](_autosummary/nw.html.md#nw.list_transforms)()                                  | Return all registered Transform names (sorted).                                                                                                                                                                                                                  |
| [`migrate_to_graph`](_autosummary/nw.html.md#nw.migrate_to_graph)(project_root, \*[, backup, ...])  | Migrate `project_root`'s project.json into the lacing graph.                                                                                                                                                                                                     |
| [`open_project_stores`](_autosummary/nw.html.md#nw.open_project_stores)(project_root)                  | Yield an iterator of open stores, one per scope, honouring the backend.                                                                                                                                                                                          |
| [`own_inputs_current`](_autosummary/nw.html.md#nw.own_inputs_current)(project_root, ids)              | Of `ids`, those whose own recorded inputs still match the current ones.                                                                                                                                                                                          |
| [`plan_render_shot`](_autosummary/nw.html.md#nw.plan_render_shot)(prep, \*[, quality, ...])         | Build a `falaw.Plan` for rendering a prepared shot.                                                                                                                                                                                                              |
| [`cost_records`](_autosummary/nw.html.md#nw.cost_records)(plan)                                 | The JSON-able per-call cost rows nw persists in a decision payload.                                                                                                                                                                                              |
| [`current_quote`](_autosummary/nw.html.md#nw.current_quote)(plan, \*[, pricers])                 | Re-quote `plan` at today's rates and report the result honestly.                                                                                                                                                                                                 |
| [`plan_from_cost_records`](_autosummary/nw.html.md#nw.plan_from_cost_records)(records)                    | Rebuild a re-quotable `falaw.Plan` from [`cost_records()`](_autosummary/nw.html.md#nw.cost_records) rows.                                                                                                                                                    |
| [`quote_from_cost_records`](_autosummary/nw.html.md#nw.quote_from_cost_records)(records, \*[, pricers])    | Today's price for the calls stored in a decision payload.                                                                                                                                                                                                        |
| [`quote_render_decision`](_autosummary/nw.html.md#nw.quote_render_decision)(payload, \*[, pricers])      | Today's price for a `render_shot` decision payload.                                                                                                                                                                                                              |
| [`unquotable`](_autosummary/nw.html.md#nw.unquotable)(reason)                                 | A quote for something that could not be re-quoted at all.                                                                                                                                                                                                        |
| [`prepare_shot`](_autosummary/nw.html.md#nw.prepare_shot)(project, shot_id, \*[, upload])       | Resolve all local inputs for rendering a shot.                                                                                                                                                                                                                   |
| [`register_genre`](_autosummary/nw.html.md#nw.register_genre)(genre)                              | Register a [`Genre`](_autosummary/nw.html.md#nw.Genre) under its `slug`; returns it for inline use.                                                                                                                                                   |
| [`register_strategy`](_autosummary/nw.html.md#nw.register_strategy)(name, impl)                      | Register a strategy.                                                                                                                                                                                                                                             |
| [`register_transform`](_autosummary/nw.html.md#nw.register_transform)(name[, impl, tags])             | Register a Transform under `name`.                                                                                                                                                                                                                               |
| [`transform_catalog`](_autosummary/nw.html.md#nw.transform_catalog)()                                | Every registered Transform as a JSON-able capability entry (sorted by name).                                                                                                                                                                                     |
| [`stamp_transform_identity`](_autosummary/nw.html.md#nw.stamp_transform_identity)(plan, transform)          | Fold `transform.impl_version` into every call's cache identity.                                                                                                                                                                                                  |
| [`work_item_instance_id`](_autosummary/nw.html.md#nw.work_item_instance_id)(transform_name, ...)         | The instance id of one fan-out unit: UUIDv5 of `(transform_name, mapping_key)`.                                                                                                                                                                                  |
| [`fan_out_plan`](_autosummary/nw.html.md#nw.fan_out_plan)(transform, project, items, \*, ...)   | Plan one Transform across `items` — each unit an ordinary `plan()` call.                                                                                                                                                                                         |
| [`fan_out_execute`](_autosummary/nw.html.md#nw.fan_out_execute)(transform, project, fan_out, \*)   | Execute a planned fan-out, one ordinary `transform.execute` per unit.                                                                                                                                                                                            |
| [`as_secrets`](_autosummary/nw.html.md#nw.as_secrets)(secrets)                                | Coerce a caller-supplied mapping to [`Secrets`](_autosummary/nw.html.md#nw.Secrets); empty → `None`.                                                                                                                                                    |
| [`redact`](_autosummary/nw.html.md#nw.redact)(text, secrets)                              | `text` with every secret value replaced by `<redacted:name>`.                                                                                                                                                                                                    |
| [`redact_exception`](_autosummary/nw.html.md#nw.redact_exception)(error, secrets)                   | The exception to re-raise so that nothing it *renders* carries a secret.                                                                                                                                                                                         |
| [`using_secrets`](_autosummary/nw.html.md#nw.using_secrets)(secrets)                             | Bind the secrets nw itself knows how to use, for the duration of a block.                                                                                                                                                                                        |
| [`shot_report`](_autosummary/nw.html.md#nw.shot_report)(project, shot_id, \*[, ...])           | Inspect `shots/<shot_id>/output.mp4` and return a typed report.                                                                                                                                                                                                  |
| [`menu`](_autosummary/nw.html.md#nw.menu)(\*[, cost])                                   | Every registered check, name-ordered — what a user chooses from.                                                                                                                                                                                                 |
| [`plan_checks`](_autosummary/nw.html.md#nw.plan_checks)(selection)                             | Order the selection into waves that may each run concurrently.                                                                                                                                                                                                   |
| [`register_check`](_autosummary/nw.html.md#nw.register_check)([check])                            | Add a check to the menu, as a call or as a decorator.                                                                                                                                                                                                            |
| [`suggest`](_autosummary/nw.html.md#nw.suggest)(request, \*[, include_paid])               | Checks whose `example_requests` look like what the user just asked for.                                                                                                                                                                                          |
| [`validate`](_autosummary/nw.html.md#nw.validate)(target, \*[, checks, max_workers, ...])   | Run `checks` against `target` and report.                                                                                                                                                                                                                        |
| [`select_validation`](_autosummary/nw.html.md#nw.select_validation)(placement, \*[, checks, ...])    | The check names that run at `placement`, profiles expanded; `()`: none.                                                                                                                                                                                          |
| [`checked_validation_settings`](_autosummary/nw.html.md#nw.checked_validation_settings)(raw, \*[, placements]) | `raw` (anything `select()` takes) as a [`ValidationSettings`](_autosummary/nw.html.md#nw.ValidationSettings) whose every name is a check or a profile, no profile named like a check (it would silently win), and every placement one of `placements`, when given. |
| [`validation_menu_rows`](_autosummary/nw.html.md#nw.validation_menu_rows)()                             | The menu as rows a model reads, derived from the registry: each check's `name`, `summary`, `cost` (a `paid` one runs only when named), `example_requests` and `requires`; then each package profile as a row with its `profile` list.                            |
| [`unreachable_row`](_autosummary/nw.html.md#nw.unreachable_row)(target, names, why)                | The row ([`ValidationReport.row()`](_autosummary/nw.html.md#nw.ValidationReport.row)'s shape) for a target nothing could look at (its bytes could not be reached): every selected check `could_not_run`, never a pass and never a fail.                              |
| [`veto_message`](_autosummary/nw.html.md#nw.veto_message)(rows, \*[, where])                    | A gate's refusal for report rows ([`ValidationReport.row()`](_autosummary/nw.html.md#nw.ValidationReport.row), [`unreachable_row()`](_autosummary/nw.html.md#nw.unreachable_row)), or `None` when every row is ok.                                                  |
| [`all_stale`](_autosummary/nw.html.md#nw.all_stale)(project_root)                            | Every annotation that is currently stale, regardless of cause.                                                                                                                                                                                                   |
| [`fresh_equivalents`](_autosummary/nw.html.md#nw.fresh_equivalents)(project_root, annotations, \*)   | For each of `annotations`, the existing node it would only duplicate.                                                                                                                                                                                            |
| [`fresh_ids`](_autosummary/nw.html.md#nw.fresh_ids)(project_root)                            | The ids of every annotation in the project the snapshot walk verifies fresh (parentless ones included: they are never stale) — nw#222.                                                                                                                           |
| [`freshness_pass`](_autosummary/nw.html.md#nw.freshness_pass)()                                   | Share one freshness walk across many [`fresh_equivalents()`](_autosummary/nw.html.md#nw.fresh_equivalents) lookups.                                                                                                                                               |
| [`stale_after`](_autosummary/nw.html.md#nw.stale_after)(project_root, changed_id)              | Return every annotation that `changed_id` actually invalidated.                                                                                                                                                                                                  |
| [`stale_verdicts`](_autosummary/nw.html.md#nw.stale_verdicts)(project_root, changed_id)           | Classify every annotation downstream of `changed_id`.                                                                                                                                                                                                            |
| [`stale_verdicts_all`](_autosummary/nw.html.md#nw.stale_verdicts_all)(project_root)                   | Classify every derived annotation in the project — the snapshot form.                                                                                                                                                                                            |
| [`summarize_all`](_autosummary/nw.html.md#nw.summarize_all)(roots)                               | Convenience: return a [`ProjectSummary`](_autosummary/nw.html.md#nw.ProjectSummary) for each project.                                                                                                                                                          |

### Classes

| [`Deliverable`](_autosummary/nw.html.md#nw.Deliverable)(path, content_type, filename[, ...])   | A finished thing a person can watch, hear, or download.                                                                     |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------|
| [`Resolver`](_autosummary/nw.html.md#nw.Resolver)(\*args, \*\*kwargs)                       | `resolve(email, project_id, artifact_id) -> Deliverable` — a genre's half.                                                  |
| [`BaseTransform`](_autosummary/nw.html.md#nw.BaseTransform)()                                    | Default [`Transform`](_autosummary/nw.html.md#nw.Transform) implementation.                                          |
| [`CharacterImage`](_autosummary/nw.html.md#nw.CharacterImage)(path, \*[, from_ref, ...])          | One image associated with a character.                                                                                      |
| [`CharacterRef`](_autosummary/nw.html.md#nw.CharacterRef)(\*, name[, description, ...])         | Pointer to a character folder under `characters/<name>/`.                                                                   |
| [`ComposeReport`](_autosummary/nw.html.md#nw.ComposeReport)(\*, output_path, has_final, ...)     | Inspection of the project-level final composed video.                                                                       |
| [`FreshnessVerdict`](_autosummary/nw.html.md#nw.FreshnessVerdict)(annotation, is_stale, reason)     | Why one reachable annotation was judged stale (or not).                                                                     |
| [`DecisionEntry`](_autosummary/nw.html.md#nw.DecisionEntry)(\*, kind[, at, payload])             | One entry of a project's decision log, flattened for display.                                                               |
| [`EnvironmentRef`](_autosummary/nw.html.md#nw.EnvironmentRef)(\*, name[, description, ...])       | Pointer to an environment folder under `environments/<name>/`.                                                              |
| [`FrozenSegment`](_autosummary/nw.html.md#nw.FrozenSegment)(\*, start_s, end_s)                  | A run of consecutive frames whose pixels don't change.                                                                      |
| [`Gap`](_autosummary/nw.html.md#nw.Gap)(\*, after_shot_id, before_shot_id, ...)        | A gap on the timeline between two shots.                                                                                    |
| [`Genre`](_autosummary/nw.html.md#nw.Genre)(slug, title[, description, ...])             | A reusable definition of a *production kind* over the nw substrate.                                                         |
| [`Template`](_autosummary/nw.html.md#nw.Template)(slug, title[, description, params])       | A named preset ("subgenre") *within* a genre — a filled-in default config.                                                  |
| [`Stage`](_autosummary/nw.html.md#nw.Stage)(slug, name[, free, transform_names, ...])    | One plain-English step of a genre.                                                                                          |
| [`StagePrice`](_autosummary/nw.html.md#nw.StagePrice)                                         |                                                                                                                             |
| [`Price`](_autosummary/nw.html.md#nw.Price)(total_usd, status)                           | A price today: `total_usd` and how it was arrived at.                                                                       |
| [`GenreOp`](_autosummary/nw.html.md#nw.GenreOp)(name, fn, title[, description, ...])       | One operation a genre offers on its projects — a row a host builds surfaces from.                                           |
| [`Project`](_autosummary/nw.html.md#nw.Project)(root, \*[, storage, auto_migrate])         | A folder-backed nw project.                                                                                                 |
| [`TraceUpgradeReport`](_autosummary/nw.html.md#nw.TraceUpgradeReport)([moved, left_alone])            | What [`upgrade_superseded_traces()`](_autosummary/nw.html.md#nw.upgrade_superseded_traces) did (nw#282).                             |
| [`ProjectGraph`](_autosummary/nw.html.md#nw.ProjectGraph)(project)                              | Typed read/write facade over the project's lacing graph store.                                                              |
| [`ProjectStorage`](_autosummary/nw.html.md#nw.ProjectStorage)(\*args, \*\*kwargs)                 | Where one project's documents and annotation stores live.                                                                   |
| [`FolderStorage`](_autosummary/nw.html.md#nw.FolderStorage)(root, \*[, init_folders])            | nw's historical layout: everything under `root`.                                                                            |
| [`MappingStorage`](_autosummary/nw.html.md#nw.MappingStorage)(\*, root, graph, docs[, ...])       | A project whose graph and documents live in mappings the caller owns.                                                       |
| [`StoredUnproducedOutput`](_autosummary/nw.html.md#nw.StoredUnproducedOutput)(annotation_id, body)        |                                                                                                                             |
| [`UnproducedOutputBodyV1`](_autosummary/nw.html.md#nw.UnproducedOutputBodyV1)(\*, transform_name[, ...])  | Body of an unproduced-output record.                                                                                        |
| [`ProjectSpec`](_autosummary/nw.html.md#nw.ProjectSpec)(\*[, schema_version, title, ...])      | The top-level project SSOT, persisted as `project.json`.                                                                    |
| [`ProjectSummary`](_autosummary/nw.html.md#nw.ProjectSummary)(\*, title, root, ...)               | Typed read view of a project — what `muvid status` printed, but typed.                                                      |
| [`ResumptionBrief`](_autosummary/nw.html.md#nw.ResumptionBrief)(\*, title, root[, ...])            | A "where we left off" snapshot, returned by [`nw.Project.resumption_brief()`](_autosummary/nw.html.md#nw.Project.resumption_brief). |
| [`SectionSpec`](_autosummary/nw.html.md#nw.SectionSpec)(\*, id, start_s, end_s[, label, ...])  | A non-overlapping span of the project's master timeline.                                                                    |
| [`ShotPreparation`](_autosummary/nw.html.md#nw.ShotPreparation)(project_root, shot, ...[, ...])    | Local-only inputs for rendering a single shot.                                                                              |
| [`ShotReport`](_autosummary/nw.html.md#nw.ShotReport)(\*, shot_id, output_path, ...[, ...])   | Inspection of one rendered shot.                                                                                            |
| [`ShotSpec`](_autosummary/nw.html.md#nw.ShotSpec)(\*, id, start_s, end_s[, ...])            | A timeline-locked visual unit.                                                                                              |
| [`SongInfo`](_autosummary/nw.html.md#nw.SongInfo)(\*, audio_path, duration_s[, ...])        | Metadata for the master audio file.                                                                                         |
| [`Strategy`](_autosummary/nw.html.md#nw.Strategy)(\*args, \*\*kwargs)                       | Render-strategy contract.                                                                                                   |
| [`Transform`](_autosummary/nw.html.md#nw.Transform)(\*args, \*\*kwargs)                      | A swappable, costed function from A-annotations to B-annotations.                                                           |
| [`TransformInputs`](_autosummary/nw.html.md#nw.TransformInputs)(primary[, context])                | The annotations a Transform consumes.                                                                                       |
| [`TransformResult`](_autosummary/nw.html.md#nw.TransformResult)(annotations[, artifacts, ...])     | The outputs of a Transform's [`execute()`](_autosummary/nw.html.md#nw.Transform.execute).                                    |
| [`FailedOutput`](_autosummary/nw.html.md#nw.FailedOutput)(skeleton, status[, reason, ...])      | An output annotation that was planned but never produced.                                                                   |
| [`PlanQuote`](_autosummary/nw.html.md#nw.PlanQuote)(\*, total_usd, status, ...[, reason])    | Today's price for a persisted plan, with the stale figure alongside.                                                        |
| [`WorkItem`](_autosummary/nw.html.md#nw.WorkItem)(\*, mapping_key[, parent_key, ...])       | One unit of a fan-out — the PDG-shaped work item (nw#26).                                                                   |
| [`FanOutUnit`](_autosummary/nw.html.md#nw.FanOutUnit)(item, instance_id, plan, skeleton)      | One planned unit: a work item plus its ordinary Transform plan.                                                             |
| [`FanOutPlan`](_autosummary/nw.html.md#nw.FanOutPlan)(transform_name, units)                  | The planned fan-out — pure data, like every plan in this federation.                                                        |
| [`FanOutItemResult`](_autosummary/nw.html.md#nw.FanOutItemResult)(item, instance_id, status)        | One unit's outcome, aligned 1:1 with the plan's units.                                                                      |
| [`FanOutResult`](_autosummary/nw.html.md#nw.FanOutResult)(transform_name, items)                | A fan-out run: one [`FanOutItemResult`](_autosummary/nw.html.md#nw.FanOutItemResult) per planned unit, in order.            |
| [`Secrets`](_autosummary/nw.html.md#nw.Secrets)([mapping])                                 | A read-only `{provider_name: key}` mapping that never prints or persists.                                                   |
| [`Check`](_autosummary/nw.html.md#nw.Check)(name, summary, run[, requires, ...])         | One validation, and everything a scheduler and a menu need to know.                                                         |
| [`CheckResult`](_autosummary/nw.html.md#nw.CheckResult)(name[, findings, skipped, ...])        | What one check produced, including the case where it could not run.                                                         |
| [`Finding`](_autosummary/nw.html.md#nw.Finding)(check, severity, message[, where, ...])    | One thing a check noticed.                                                                                                  |
| [`ValidationReport`](_autosummary/nw.html.md#nw.ValidationReport)(target[, results, elapsed_s])     | Everything a [`validate()`](_autosummary/nw.html.md#nw.validate) run produced.                                      |
| [`ValidationSettings`](_autosummary/nw.html.md#nw.ValidationSettings)(\*[, profiles, placements])     | What a host persists: named profiles, and which names each placement runs.                                                  |

### Exceptions

| [`CacheModeConflict`](_autosummary/nw.html.md#nw.CacheModeConflict)                | `use_cache=False` and `force=True` were passed together.                                       |
|-----------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------|
| [`UnknownGenreOpError`](_autosummary/nw.html.md#nw.UnknownGenreOpError)              | `genre_op` was asked for a name the genre does not register.                                   |
| [`GenreOpRefused`](_autosummary/nw.html.md#nw.GenreOpRefused)(\*args[, detail]) | An op DELIBERATELY declined — no song yet, an unknown clip, an edit that does not hold.        |
| [`GenreOpCancelled`](_autosummary/nw.html.md#nw.GenreOpCancelled)                 | An op stopped because the host asked it to (its `should_cancel` returned True).                |
| [`NwTooOldError`](_autosummary/nw.html.md#nw.NwTooOldError)                    | The installed nw lacks something a plugin needs.                                               |
| [`ValidationError`](_autosummary/nw.html.md#nw.ValidationError)(report)          | Raised by [`ValidationReport.raise_if_failed()`](_autosummary/nw.html.md#nw.ValidationReport.raise_if_failed). |

### *class* nw.BaseTransform

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Default [`Transform`](_autosummary/nw.html.md#nw.Transform) implementation.

Subclasses set the class attributes (`name`, `input_kinds`,
`output_kind`, optionally `params_model`) and implement `plan()`.
The default `execute()` runs the Plan, maps artifacts onto skeletons
1:1 via `_complete_annotation()`, writes to the project graph, and
reports cost. Transforms whose artifact→annotation mapping is not 1:1
(e.g. `clips_to_animatic`: N inputs → 1 output) override `execute()`.

That 1:1 mapping is an **invariant, checked before anything is spent**:
`execute()` raises when `len(skeleton) != len(plan.calls)`, the
same guard `nw.storyboard.execute_render_panel_images` already applies
to its own plan/id pairing. The zip below would otherwise stop at the
shorter sequence and drop the surplus with no error and no record —
harmless only for as long as the executor returns exactly one artifact
per call, which is precisely what per-call failure isolation changes.

#### generate_when *: [Literal](https://docs.python.org/3/library/typing.html#typing.Literal)['static', 'dynamic']* *= 'dynamic'*

When this Transform’s fan-out cardinality is knowable — `"static"`
or `"dynamic"` (nw#26). The default is `"dynamic"`: fail
expensive-looking, so an undeclared shape can never let a cost gate
quote a number for a cardinality nobody knows yet. Declare `"static"`
only when the work-item list is derivable from the graph before the
run (“one image per panel”).

#### impl_version *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= '1'*

Behaviour version — bump on “same interface, changed behaviour”, never
rename the registry key for it. See the [`Transform`](_autosummary/nw.html.md#nw.Transform) Protocol for
the full contract. At the default, no cache salt is applied, so every
key ever issued stays byte-identical; the first real bump is the first
salt.

#### is_batch *: [bool](https://docs.python.org/3/builtins/functions.html#bool)* *= False*

Whether `plan()` consumes all of `inputs.primary` at once (batch)
or a single primary annotation (one-to-one — the default). See the
[`Transform`](_autosummary/nw.html.md#nw.Transform) Protocol for the full contract. Batch Transforms
(`extract_*`, `clips_to_animatic`) set this to `True`.

#### params_model

alias of [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### quote(skeletons, `*`, params=None)

What `execute()` spends **outside** the `falaw.Plan`, in USD (nw#284).

An optional hook. Default `0.0`: nothing outside the Plan, so the
Plan’s own quote is the whole price. A Transform whose `execute` pays
a provider itself (a sound-effect or TTS call that never becomes a
Plan call) leaves the Plan empty, and every door that prices a stage
from the Plan would read a known `$0`; such a Transform overrides
this, returning `None` when the amount is unknown (`None` is
unknown, never free). A host adds this to the Plan’s quote, and can
test completeness: a Transform that overrides `execute` and plans an
empty Plan must either override `quote` or be on an explicit free
list. `skeletons` is what `plan()` returned for the same call,
and `params` the parameters it was planned with, an instance of
[`params_model`](_autosummary/nw.html.md#nw.BaseTransform.params_model) (the host converts a plain dict; `None` when the
host has none to give, e.g. a saved row read back). A Transform whose
price depends on its parameters rather than its skeletons (one that
plans no skeletons at all, such as an N-alternates render whose cost is
`count` times an image) reads them here; returning `None` when
`params` is `None` keeps “cannot tell” from reading as free.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

#### reuse_fresh_outputs *: [bool](https://docs.python.org/3/builtins/functions.html#bool)* *= False*

Whether `execute()` reuses an output’s *fresh equivalent* instead of
writing a duplicate (nw#203). Default `False`: every run writes.

A fresh equivalent of a completed output is a node already in the graph
with the same tier, `body_schema_uri` and reference, the same
*annotation* parents, an equal body (JSON-compared), and verified fresh by
the freshness walk — [`nw.freshness.fresh_equivalents()`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_equivalents) states the
rule. A re-run served from falaw’s cache completes to exactly such a
body, which is the duplicate this removes; a genuinely new render has a
new artifact id and is written as before. The record of an earlier
failure that the success settles is retired either way.

Declare `True` only when every caller can take this: such an output
comes back in `TransformResult.annotations` as the **existing** node,
so `result.annotations[i].id` may differ from `skeleton[i].id`. A
caller that deletes, re-ids or adopts the rows it is handed (as a “drop
what execute just wrote” step does) must compare those ids first, or it
deletes a live node — and leaves everything derived from it dangling. A
declaration rather than an `execute` keyword, so fan-outs and jobs
honour it with no plumbing.

Cost: one indexed tier read per `execute`, plus at most one freshness
walk, and none when no candidate exists. A **fan-out** shares them across
its units: `fan_out_execute()` opens a
[`nw.freshness.freshness_pass()`](_autosummary/nw.freshness.html.md#nw.freshness.freshness_pass), so a re-run whose units all reuse
pays one tier read and one walk in total, and a unit that writes makes
the next lookup walk again (nw#209).

### *exception* nw.CacheModeConflict

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

`use_cache=False` and `force=True` were passed together.

A `ValueError` subclass so callers that already catch `ValueError`
(and falaw’s own refusal of the same corner) keep working, while a caller
that wants to distinguish this one specific contradiction can.

### *class* nw.CharacterImage(path, `*`, from_ref=False, from_selected=False, is_anchor=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One image associated with a character.

Returned by [`Project.list_character_images()`](_autosummary/nw.html.md#nw.Project.list_character_images). Distinguishes:

- `from_ref`: file lives under `characters/<name>/refs/` — a candidate
  from generation or upload.
- `from_selected`: under `characters/<name>/selected/` — curator-picked.
- `is_anchor`: this is the file the character card currently points at as
  the “use this image” anchor (lipsync seed, etc.).

### *class* nw.CharacterRef(`*`, name, description='', reference_image_urls=(), costume='', age='', default_setting='', distinguishing_features=(), palette_anchors=(), do_not_do=())

Bases: `BaseModel`

Pointer to a character folder under `characters/<name>/`.

The stable-attribute fields mirror
[`nw.bodies.CharacterRefBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.CharacterRefBodyV1) field-for-field, and that is
load-bearing rather than cosmetic: [`nw.Project.read_spec()`](_autosummary/nw.html.md#nw.Project.read_spec) builds
a `CharacterRef` from the graph body and
[`nw.Project.write_spec()`](_autosummary/nw.html.md#nw.Project.write_spec) writes the body back from the
`CharacterRef`. Any field present on the body but missing here is
**silently erased** by the next `update_spec` — which is what used to
happen to `reference_image_urls`. Add a field to one, add it to both.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.Check(name, summary, run, requires=(), parallel_safe=True, cost='cheap', example_requests=(), requires_binaries=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One validation, and everything a scheduler and a menu need to know.

#### name

dotted and stable — it is what a user selects and what a
`requires` refers to.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### summary

one line, for the menu.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### run

`(target, context) -> findings`. May also return a
`(findings, produced)` pair when other checks depend on it.

* **Type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any), [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`Finding`](_autosummary/nw.validation.html.md#nw.validation.Finding)]]

#### requires

names of checks that must run first, whose `produced`
values arrive in `context`. Cycles raise at plan time.

* **Type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

#### parallel_safe

whether it may run alongside its independent peers.
`False` for anything that is not thread-safe or that saturates
the machine on its own (a full decode).

* **Type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### cost

rough wall-clock class — `"free"` (no subprocess),
`"cheap"` (seconds), `"dear"` (a full pass over the media), or
`"paid"` (spends money, e.g. a hosted OCR or transcription).
`"paid"` is never selected by [`suggest()`](_autosummary/nw.html.md#nw.suggest); it must be asked
for by name.

* **Type:**
  [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'free'`, `'cheap'`, `'dear'`, `'paid'`]

#### example_requests

things a person actually says that mean they want
this check. What lets a menu of forty be navigated, and what an
MCP surface matches against instead of exposing an enum.

* **Type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

#### requires_binaries

external programs it shells out to. A missing one
makes the check *skip with a reason*, never silently pass.

* **Type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### *class* nw.CheckResult(name, findings=(), skipped='', error='', elapsed_s=0.0, produced=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What one check produced, including the case where it could not run.

`skipped` and `error` are kept distinct from “found nothing”, because
conflating them is how a validation suite comes to report all-clear on a
machine where half of it never ran. A missing binary is not a pass.

#### *property* ok *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Ran, and found nothing at or above `FAILING_SEVERITY`.

### *class* nw.ComposeReport(`*`, output_path, has_final, total_duration_s, target_duration_s, shots, gaps=())

Bases: `BaseModel`

Inspection of the project-level final composed video.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.DecisionEntry(\*, kind, at=None, payload=<factory>)

Bases: `BaseModel`

One entry of a project’s decision log, flattened for display.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.Deliverable(path, content_type, filename, artifact_id='', project_id='', genre='', ref=None, title=None, duration_s=None, size_bytes=None, created_at=None, meta=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A finished thing a person can watch, hear, or download.

`path` is server-side and never leaves the host; it is what the transport
streams. Everything else exists so the host does not have to guess:

- `content_type` — what to serve it as. The genre knows; the host would
  otherwise re-derive it from a suffix.
- `filename` — what it should be called when it lands in someone’s
  Downloads folder. `music_video_test_02-cut-4.mp4` beats `b02fc05417ea`.
- `ref` — the speakable label (see [`format_ref()`](_autosummary/nw.html.md#nw.format_ref)).
- `artifact_id` — the stable, unambiguous id. `ref` is the convenience;
  this is the truth, and it is what a signed token is minted against.

The optional descriptive fields are what a listing surface renders, and what
lets a watch page say “10 seconds, 4.4 MB, made yesterday” without opening
the file.

#### *property* kind *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

`'video'`, `'audio'`, `'image'` or `'file'` — how to present it.

Derived from `content_type` so a genre never has to declare it twice.

```pycon
>>> Deliverable(Path('a.mp4'), 'video/mp4', 'a.mp4').kind
'video'
>>> Deliverable(Path('a.mp3'), 'audio/mpeg', 'a.mp3').kind
'audio'
>>> Deliverable(Path('a.pdf'), 'application/pdf', 'a.pdf').kind
'file'
```

#### *property* label *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The best short name for a human — the ref if it has one, else the id.

```pycon
>>> Deliverable(Path('a.mp4'), 'video/mp4', 'a.mp4', ref='cut 4').label
'cut 4'
>>> Deliverable(Path('a.mp4'), 'video/mp4', 'a.mp4', artifact_id='b02f').label
'b02f'
```

#### meta *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

Genre-specific extras a listing or watch page may show. Free-form on
purpose — the host renders what it recognises and ignores the rest, so a
genre can enrich its own surface without a change here.

### *class* nw.EnvironmentRef(`*`, name, description='', reference_image_urls=())

Bases: `BaseModel`

Pointer to an environment folder under `environments/<name>/`.

Mirrors [`nw.bodies.EnvironmentRefBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.EnvironmentRefBodyV1) field-for-field, for the
same load-bearing reason as [`CharacterRef`](_autosummary/nw.html.md#nw.CharacterRef) — see that docstring.
`reference_image_urls` (the lookbook the FE curates for a *location*)
was erased by every `update_spec` until this mirror was completed.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.FailedOutput(skeleton, status, reason='', error=None, blocked_by=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An output annotation that was planned but never produced.

Carries the *skeleton* rather than an id because the skeleton is what the
caller planned and what a retry would re-submit — and because a UI needs its
body to say which panel is missing, not just that something is.

#### blocked_by *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[int](https://docs.python.org/3/builtins/functions.html#int), ...]*

Indices of the calls whose failure blocked this one.

#### error *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[BaseException](https://docs.python.org/3/builtins/exceptions.html#BaseException)]*

The original exception, for a caller that classifies on falaw’s typed
hierarchy (`FalRateLimited` is worth retrying; `FalAccountLocked` is not).

#### reason *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

upstream panel 47
was filtered”\* rather than an unexplained hole.

* **Type:**
  Human-readable cause, from falaw. Renders as 

  ```
  *
  ```

  ”skipped

#### skeleton *: Annotation*

The annotation that would have been completed.

#### status *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

`"failed"` (its own call failed) or `"blocked"` (an upstream one did).

### *class* nw.FanOutItemResult(item, instance_id, status, result=None, error=None, reason='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One unit’s outcome, aligned 1:1 with the plan’s units.

#### *property* cost *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[Costed]*

its result’s, or what its error carries; `None` when
neither says.

* **Type:**
  What the unit cost

### *class* nw.FanOutPlan(transform_name, units)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The planned fan-out — pure data, like every plan in this federation.

Cost arithmetic follows falaw#18’s honest form exactly (same names, same
semantics): [`known_cost_usd`](_autosummary/nw.html.md#nw.FanOutPlan.known_cost_usd) is the priced part, and a correct
gate reads it **together with** [`unknown_call_count`](_autosummary/nw.html.md#nw.FanOutPlan.unknown_call_count) — the true
cost is the known sum *plus an unknown amount* over that many calls,
and the gate refuses when the count is nonzero rather than pretending
the unknown part is free.

#### *property* has_unknown_costs *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

True if any unit has a billable call with no price.

#### *property* known_cost_usd *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Sum of every unit plan’s priced, non-cache-hit calls.

#### *property* unknown_call_count *: [int](https://docs.python.org/3/builtins/functions.html#int)*

How many billable calls across all units carry no price.

### *class* nw.FanOutResult(transform_name, items)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A fan-out run: one [`FanOutItemResult`](_autosummary/nw.html.md#nw.FanOutItemResult) per planned unit, in order.

`len(result.items) == len(fan_out.units)` always — the same alignment
guarantee falaw’s `ExecutionReport` gives one level down.

#### *property* cost_total *: CostTotal*

The run’s cost, by `nw.transforms.total_cost()` over the units,
with any **failed** unit marking it unknown.

A unit that raised counts what its error carries (nw#313), and may have
been billed for more, so its spend is a lower bound by construction.
Without that, a failed run could read “all costs known, $0.00 spent” —
the exact under-report the federation’s unknown-cost rule exists to
prevent. `blocked` units never ran and are known-$0.

#### *property* cost_usd_actual *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Observed spend over the units that ran. A lower bound, like
[`TransformResult.cost_usd_actual`](_autosummary/nw.html.md#nw.TransformResult.cost_usd_actual) (whose caveat about billed-
but-failed calls applies per unit).

#### *property* has_unknown_costs *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

True when the run’s true spend is not fully known (see
[`cost_total`](_autosummary/nw.html.md#nw.FanOutResult.cost_total)).

#### to_record()

The run record — where work items live (never the graph document).

JSON-serializable as returned, provided every item’s `attributes`
is (their contract; a violation raises here, naming the item).
Annotations and artifacts are referenced by id; the annotations
themselves were already written to the graph by each unit’s ordinary
`execute`, and duplicating their bodies here would make the record
a second, driftable copy.

`failed_count` / `blocked_count` count outputs **within** a unit
(zero when the unit itself failed — its result is `None`); the
unit-level outcome is `status`. A consumer counting failed *units*
counts statuses, not these fields.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### *class* nw.FanOutUnit(item, instance_id, plan, skeleton)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One planned unit: a work item plus its ordinary Transform plan.

### *class* nw.Finding(check, severity, message, where='', remedy=None, evidence=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One thing a check noticed.

A finding is never a bare boolean. Whoever reads it — a human deciding
whether to publish, or a model deciding what to fix — needs to know *where*
in the work it is and *what* would make it go away, and a check that cannot
say those two things has not finished its job.

#### check

the name of the check that produced it.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### severity

`"info"`, `"warn"` or `"error"`; only `"error"`
makes a report not `ok`.

* **Type:**
  [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'info'`, `'warn'`, `'error'`]

#### message

what is wrong, in one sentence a human can act on.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### where

where in the work — a timestamp, a frame index, a shot id, a
path. Free-form because the checks are, but never empty for
anything above `"info"`.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### remedy

what would fix it, when the check knows. `None` when it
honestly does not.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### evidence

anything a reader would want to look at — an extracted
frame’s path, the numbers behind the verdict.

* **Type:**
  [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### *class* nw.FolderStorage(root, `*`, init_folders=('characters', 'environments', 'shots', 'output', 'lyrics', 'script', 'song', '.nw'))

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

nw’s historical layout: everything under `root`.

`project.json` and the other documents are JSON files under `root`;
the graph is `root/project.annot.sqlite` (or a Postgres tenant, by
[`nw.graph_backend`](_autosummary/nw.graph_backend.html.md#module-nw.graph_backend)); the storyboard and lyric-alignment scopes are
their legacy files. Legacy (pre-graph) projects are migrated on open by
[`nw.Project`](_autosummary/nw.html.md#nw.Project), which is why `migrates_legacy` is true here.

#### scope_paths()

`{scope_name: legacy_sqlite_path}` for this project’s stores.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

#### *property* tenant_id *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The shared-backend tenant key (`tenant_id_of()`).

### *class* nw.FreshnessVerdict(annotation, is_stale, reason, upstream_id=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Why one reachable annotation was judged stale (or not).

Emitted by [`stale_verdicts()`](_autosummary/nw.html.md#nw.stale_verdicts). `reason` is one of the
`REASON_*` constants; `upstream_id` names the parent that decided it
when a single parent did, so “why is this stale?” has an answer that does
not require re-deriving the walk by hand.

### *class* nw.FrozenSegment(`*`, start_s, end_s)

Bases: `BaseModel`

A run of consecutive frames whose pixels don’t change.

A short freeze (≤ 0.25s) is usually a model artifact; a long one (≥ 1s)
is almost always a bug — Hailuo Pro returning a too-short clip + a tpad
fallback that froze the last frame, etc.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.Gap(`*`, after_shot_id, before_shot_id, start_s, end_s)

Bases: `BaseModel`

A gap on the timeline between two shots.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.Genre(slug, title, description='', body_schema_uris=(), transform_names=(), strategy_names=(), projection_entrypoint=None, folder_conventions=dict(), status='available', templates=(), intake_kinds=(), cost_profile=None, defaults=dict(), stages=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A reusable definition of a *production kind* over the nw substrate.

Pure data: it *references* substrate pieces by name rather than owning
them, so declaring a genre never touches the engine.

```pycon
>>> slideshow = Genre(
...     slug="slideshow",
...     title="Slideshow",
...     description="Stills over narration, assembled to a video.",
...     transform_names=("clips_to_animatic.ffmpeg",),
...     projection_entrypoint="clips_to_animatic.ffmpeg",
... )
>>> slideshow.title
'Slideshow'
>>> slideshow.status
'available'
```

`projection_entrypoint`, when given, must be one of the genre’s own
declared transforms or strategies:

```pycon
>>> Genre(slug="bad", title="Bad", projection_entrypoint="nope")
Traceback (most recent call last):
    ...
ValueError: Genre 'bad': projection_entrypoint 'nope' is not among its transform_names or strategy_names
```

#### cost_profile *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

A short discriminator slug routing the cost gate to the right estimator
(e.g. `"tts"` = per-character audio, `"per_clip"` = per-render video).
The real numbers stay in the app; this is only the routing tag.

#### defaults *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]*

The “start from scratch” params for this genre (same opaque shape as a
[`Template`](_autosummary/nw.html.md#nw.Template)’s `params`) — used when no template is chosen.

#### intake_kinds *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ()*

Intake “what are you making?” answers that select this genre (the edge
[`recommend_genre()`](_autosummary/nw.html.md#nw.recommend_genre) walks). App data (e.g. reelee’s intake form) owns
the vocabulary; the genre just declares which answers it covers.

#### is_ready()

True iff every declared transform and strategy is registered.

A `planned` genre may legitimately be *not* ready; an `available`
one that isn’t ready is a wiring bug worth catching in a test.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### list_templates()

This genre’s Template slugs, in declared order.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### missing_strategies()

Declared `strategy_names` not (yet) present in `nw.renderers`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### missing_transforms()

Declared `transform_names` not (yet) present in `nw.transforms`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### stages *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Stage](_autosummary/nw.stages.html.md#nw.stages.Stage), ...]* *= ()*

The plain-English stages of this kind of production, in order (reelee#458;
[`nw.stages`](_autosummary/nw.stages.html.md#module-nw.stages) is the spec). Declared here once so the step list, “Step N
of M” and the remaining-cost total all read the engine, never an app’s text.

#### template(slug)

Look up one of this genre’s [`Template`](_autosummary/nw.html.md#nw.Template)s by slug (KeyError if absent).

* **Return type:**
  [`Template`](_autosummary/nw.html.md#nw.Template)

#### templates *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Template](_autosummary/nw.html.md#nw.Template), ...]* *= ()*

Named presets (“subgenres”) within this genre — see [`Template`](_autosummary/nw.html.md#nw.Template).

#### to_dict()

A JSON-able catalog entry — the shape apps serve to a frontend / MCP client.

Templates are emitted with their opaque `params` (not flattened), and
`intake_kinds`/`cost_profile`/`defaults` ride at the genre level, so a
consumer needs no app-specific knowledge to render the catalog.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### *class* nw.GenreOp(name, fn, title, description='', effect='write', runs='now', host_params=(), max_upload_bytes=None, spends=False, invalidates=None, quote=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One operation a genre offers on its projects — a row a host builds surfaces from.

`fn(project, **params) -> dict` does the work; `params` and the result are
JSON-able. `title` is a short plain-language imperative (“Find where each video
fits”) — it becomes a button or command title. `description` is model-facing and
defaults to `fn`’s docstring. `effect` is one of `GENRE_OP_EFFECTS`,
`runs` one of `GENRE_OP_RUNS`.

Construction validates everything, including that every parameter after the
project is annotated with a JSON-describable type — a bad op fails where it is
declared, not in front of a user.

`host_params` names parameters the HOST supplies, never a client: a streamed
upload’s temporary `path`, its original `filename`. They are left out of
[`params_schema`](_autosummary/nw.html.md#nw.GenreOp.params_schema) (so a client that sends one fails validation — the schema is
`additionalProperties: false`), they must be keyword parameters of `fn`, and
[`run()`](_autosummary/nw.html.md#nw.GenreOp.run) passes them through from its `host` argument without validating them
— the host produced them. A host reads `host_params` in [`to_dict()`](_autosummary/nw.html.md#nw.GenreOp.to_dict) to know
which ops take an upload. This is the boundary that stops a generic op route from
letting a client name a file on the server.

Two host parameters have agreed meanings: an upload’s `path` (with
`max_upload_bytes`, the op’s own ceiling the host enforces WHILE streaming, before
the op ever runs) and `CANCEL_PARAM` (a zero-argument callable the op polls,
raising [`GenreOpCancelled`](_autosummary/nw.html.md#nw.GenreOpCancelled)). A deliberate refusal is a
[`GenreOpRefused`](_autosummary/nw.html.md#nw.GenreOpRefused).

`spends` says the op MAY spend money (it can reach a paid API). The federation’s
rule is that an unknown cost forces approval, so a host must route a `spends` op
through its money approval — or not offer it. `False` (the default) is a claim the
genre makes: nothing this op calls bills anyone.

`quote` prices a `spends` op before it runs: `quote(project, **params)`
with the same client parameters [`run()`](_autosummary/nw.html.md#nw.GenreOp.run) takes, returning USD, an
[`nw.PlanQuote`](_autosummary/nw.html.md#nw.PlanQuote), or `None` (unknown). [`price()`](_autosummary/nw.html.md#nw.GenreOp.price) is the one reader:
a `spends` op with no `quote`, or whose quote raises or answers anything but
a non-negative number, is unknown, never free; a quote that raises
[`GenreOpRefused`](_autosummary/nw.html.md#nw.GenreOpRefused) is the op’s refusal, passed on. Only a `spends` op
takes one (an op that spends nothing is free by its own declaration).

`invalidates` names the genre’s `read` ops whose answer this op can make stale,
so a client holding several reads knows which to refresh after it (reelee#750); for
a `runs="job"` op, once the job has ended. Stale is not “re-run now”: a read that
itself `runs="job"` is refreshed when the person asks. [`register_genre_ops()`](_autosummary/nw.html.md#nw.register_genre_ops)
checks every name is a read op of the genre. `None` (the default) declares
nothing, and the catalogue says so (`null`), so a client tells “the genre named
no reads” from “the genre has not said” and keeps its own rule for the latter. A
read op invalidates nothing.

```pycon
>>> def _rename(project, *, title: str, loud: bool = False) -> dict:
...     '''Rename the project.'''
...     return {"title": title.upper() if loud else title}
>>> op = GenreOp("rename", _rename, title="Rename it")
>>> op.description, op.effect, op.runs
('Rename the project.', 'write', 'now')
>>> sorted(op.params_schema["properties"]), op.params_schema["required"]
(['loud', 'title'], ['title'])
>>> op.run(None, {"title": "x", "loud": True})
{'title': 'X'}
```

An op taking an upload, whose `path` only the host may give:

```pycon
>>> def _ingest(project, *, path: str, name: str = "") -> dict:
...     return {"path": path, "name": name}
>>> up = GenreOp("ingest", _ingest, title="Add a file", host_params=("path",))
>>> list(up.params_schema["properties"]), up.to_dict()["host_params"]
(['name'], ['path'])
>>> up.run(None, {"name": "a"}, host={"path": "/tmp/upload"})
{'path': '/tmp/upload', 'name': 'a'}
```

#### *property* params_model

The pydantic model of the op’s parameters (`extra="forbid"`).

#### *property* params_schema *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

JSON Schema (an object, `additionalProperties: false`) of the parameters.

#### price(project, params=None)

What running the op with `params` would cost now (reelee#1010).

`params` are checked as [`run()`](_autosummary/nw.html.md#nw.GenreOp.run) checks them (a malformed body raises
`pydantic.ValidationError`, it is not priced). An op with
`spends=False` is `free` at $0; a `spends` op is its `quote`’s
answer read by [`nw.pricing.quoted_price()`](_autosummary/nw.pricing.html.md#nw.pricing.quoted_price), `unknown` (`total_usd`
`None`, never $0) when it has none, when the quote raises, or when the
answer is no price. A [`GenreOpRefused`](_autosummary/nw.html.md#nw.GenreOpRefused) from the quote propagates: the
run would be refused too.

```pycon
>>> def _say(project, *, text: str) -> dict:
...     return {"said": text}
>>> GenreOp("say", _say, title="Say it").price(None, {"text": "hi"}).to_dict()
{'usd': 0.0, 'status': 'free'}
>>> paid = GenreOp("say", _say, title="Say it", spends=True)
>>> paid.price(None, {"text": "hi"}).to_dict()
{'usd': None, 'status': 'unknown'}
>>> quoted = GenreOp("say", _say, title="Say it", spends=True,
...                  quote=lambda project, *, text: 0.01 * len(text))
>>> quoted.price(None, {"text": "hi"}).to_dict()
{'usd': 0.02, 'status': 'quoted'}
```

* **Return type:**
  [`Price`](_autosummary/nw.pricing.html.md#nw.pricing.Price)

#### run(project, params=None, `*`, host=None)

Run the op on `project`: `params` (the CLIENT’s, validated against
[`params_schema`](_autosummary/nw.html.md#nw.GenreOp.params_schema)) plus `host` (the host’s, passed through as given).

`host` may carry only the op’s declared `host_params`; anything else is
a host bug and raises [`TypeError`](https://docs.python.org/3/builtins/exceptions.html#TypeError), as does a required host parameter the
host did not supply. A client parameter that is missing, unknown (a host
parameter included) or mistyped raises `pydantic.ValidationError`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### to_dict()

The op’s JSON row: everything but the function.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### validate_params(params=None)

`params` checked and coerced against [`params_schema`](_autosummary/nw.html.md#nw.GenreOp.params_schema).

Raises `pydantic.ValidationError` (a [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)) on a missing,
unknown or wrongly typed parameter. Only the parameters the caller passed are
returned, so the op’s own defaults stay the op’s.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### *exception* nw.GenreOpCancelled

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

An op stopped because the host asked it to (its `should_cancel` returned True).

Not a refusal and not a failure: a host that cancelled a job records it as
cancelled. Raised by the op, between steps, when it was given a
`CANCEL_PARAM` host parameter that says stop.

### *exception* nw.GenreOpRefused(\*args, detail=None)

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

An op DELIBERATELY declined — no song yet, an unknown clip, an edit that does not
hold. The base a genre derives its refusal type from (muvid’s `FootageError`).

A host maps exactly this to a client-facing refusal (reelee: `422`); any other
exception out of an op — a plain `ValueError` included — is a bug, reported as
one (`500` with the traceback logged). A `ValueError` so code already catching
that keeps working.

`detail` is the refusal as data, for a client to act on without parsing the
message (a spending limit’s figures, say). A job that raises it keeps it as
[`nw.jobs.Job.error_detail`](_autosummary/nw.jobs.html.md#nw.jobs.Job.error_detail). JSON-able values only; `None` when there is
nothing beyond the message.

```pycon
>>> GenreOpRefused("over the cap", detail={"limit_usd": 10.0}).detail
{'limit_usd': 10.0}
>>> GenreOpRefused("no song").detail is None
True
```

### *class* nw.MappingStorage(\*, root, graph, docs, scopes=(), store_factory=<function \_dflt_store_factory>, init_folders=(), asset_id=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A project whose graph and documents live in mappings the caller owns.

* **Parameters:**
  * **root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – The project’s folder, for files (media, renders) and for the
    asset id. nw writes no document or store file here.
  * **graph** ([`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)) – The mapping the graph store persists into.
  * **docs** ([`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]) – The mapping holding nw’s JSON documents (`project.json`, …).
  * **scopes** ([`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)]) – Further annotation scopes, `{scope_name: mapping}`; walked
    by `open_stores()` after the graph.
  * **store_factory** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)], `IntervalAnnotationStore`]) – `mapping -> IntervalAnnotationStore`. Defaults to
    `lacing.store.MappingStore`. One store object is kept per
    mapping, so every open sees the same in-memory index; the
    underlying store has no cross-process lock, so one writer at a
    time.
  * **init_folders** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]) – Subfolders [`nw.Project.init()`](_autosummary/nw.html.md#nw.Project.init) creates under
    `root` (none by default: the genre owns its layout).
  * **asset_id** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Fix the asset id instead of deriving it from `root` and
    the project’s title.

### *exception* nw.NwTooOldError

Bases: [`ImportError`](https://docs.python.org/3/builtins/exceptions.html#ImportError)

The installed nw lacks something a plugin needs. An `ImportError`
because it is raised while the plugin is being imported and registered,
where an environment that cannot provide a dependency is reported.

### *class* nw.PlanQuote(`*`, total_usd, status, as_of_total_usd, repriced, reason='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Today’s price for a persisted plan, with the stale figure alongside.

The stale figure is kept — as [`as_of_total_usd`](_autosummary/nw.html.md#nw.PlanQuote.as_of_total_usd), explicitly named
“as of then” — because an audit surface wants to show the movement. What
it must never do is *present* it as current; that is what
[`total_usd`](_autosummary/nw.html.md#nw.PlanQuote.total_usd) and [`status`](_autosummary/nw.html.md#nw.PlanQuote.status) are for.

#### as_of_total_usd *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[float](https://docs.python.org/3/builtins/functions.html#float)]*

What the persisted plan said, `None` if it already said unknown.

A fact about the moment it was written. Render it labelled as such, or
not at all.

#### *property* basis_changed *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

True when a rate table moved underneath at least one call.

The audit answer the frozen number could never give: it separates “the
price changed because the *table* changed” from “the price changed
because the plan did”. Read it beside [`status`](_autosummary/nw.html.md#nw.PlanQuote.status) — a `changed`
with this `False` is a caller quoting different quantities, not a
repricing event.

#### *property* delta_usd *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[float](https://docs.python.org/3/builtins/functions.html#float)]*

`total_usd - as_of_total_usd`, or `None` when either is unknown.

`None` rather than `0.0`: a plan that lost its price did not move
by zero.

#### *property* has_unknown_costs *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

True when the total cannot be known — the gate’s refusal condition.

The same judgement as `falaw.Plan.has_unknown_costs`, made at
re-quote time rather than at plan time.

#### reason *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Why the *whole* quote is unknown, when that is the situation.

Set by [`unquotable()`](_autosummary/nw.html.md#nw.unquotable) (the thing handed in was not a plan) and by
[`quote_render_decision()`](_autosummary/nw.html.md#nw.quote_render_decision) (the payload contradicts itself). Empty for
an ordinary re-quote, where the per-call reasons live on
[`repriced`](_autosummary/nw.html.md#nw.PlanQuote.repriced) instead.

#### repriced *: RepricedPlan*

falaw’s per-call diff — `status`, `basis_changed`, `reason` per
call. Read it for the audit view; [`total_usd`](_autosummary/nw.html.md#nw.PlanQuote.total_usd) is the headline.

#### status *: [Literal](https://docs.python.org/3/library/typing.html#typing.Literal)['unchanged', 'changed', 'unknown']*

Which of the three cases this plan fell into — see `QuoteStatus`.

#### to_dict()

JSON-able headline for a surface (an API response, a job record).

Deliberately not the whole per-call diff: a spend surface needs the
number, whether it is knowable, and whether it moved. Reach into
[`repriced`](_autosummary/nw.html.md#nw.PlanQuote.repriced) for the rest.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

#### total_usd *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[float](https://docs.python.org/3/builtins/functions.html#float)]*

Today’s billable total, or `None` when any billable call is
unpriceable today. `None` means unknown, never free (nw invariant #2).

### *class* nw.Price(total_usd, status)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A price today: `total_usd` and how it was arrived at. `total_usd is None`
means unknown, never free. `status` is `"free"` (declared), `"quoted"`, or
`"unknown"`. What a stage’s and a genre op’s price read as
([`nw.stages.stage_prices()`](_autosummary/nw.stages.html.md#nw.stages.stage_prices), [`nw.GenreOp.price()`](_autosummary/nw.html.md#nw.GenreOp.price)).

### *class* nw.Project(root, `*`, storage=None, auto_migrate=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A folder-backed nw project.

Construct from a path (must exist + must contain `project.json`); use
[`Project.init()`](_autosummary/nw.html.md#nw.Project.init) to bootstrap a new project on disk.

#### add_character(name, `*`, description='')

Add a character (idempotent: re-adds update the description).

Re-adding updates *only* the description: any stable attributes
already recorded on the character (costume, palette anchors,
`do_not_do` …) are carried over, so calling this again is not a
way to lose them.

* **Return type:**
  [`CharacterRef`](_autosummary/nw.schema.html.md#nw.schema.CharacterRef)

#### character_dir(name)

`characters/<name>`; `name` must be one path segment (nw#227).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

#### environment_dir(name)

`environments/<name>`; `name` must be one path segment (nw#227).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

#### genre_status()

Where this project stands, in the genre’s own terms. Override me.

The hook a host (reelee’s `project_status`) asks to add a genre’s
answer to its generic one (nw#133). The default is `None`: “this genre
says nothing”. An override returns **JSON-serializable data only**, with
no absolute paths or server-side layout and never large content inlined.
Callers go through [`genre_status_of()`](_autosummary/nw.html.md#nw.genre_status_of), which enforces that and
treats a raising hook as “no genre status”.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

#### *classmethod* init(root, `*`, title='', song=None, force=False, storage=None)

Create a new project on disk and return the [`Project`](_autosummary/nw.html.md#nw.Project) facade.

* **Parameters:**
  * **root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Folder to create. Must not exist (or pass `force=True` to
    overwrite an empty folder).
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Optional human-readable title; defaults to the folder name.
  * **song** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – Optional path to a master audio file. When given, the file
    is *copied* into `<root>/song/` and registered in the spec.
  * **force** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True, accept an existing folder if it’s empty (no
    `project.json`); refuse if a project already exists there.
  * **storage** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage)]) – Where the project’s documents and annotation stores
    live ([`nw.storage`](_autosummary/nw.storage.html.md#module-nw.storage)). `None` is nw’s own folder layout.
    A non-folder storage may share `root` with the app that owns
    it, so its folder only has to be free of an nw project. Its
    `root` must be `root` (`ValueError` otherwise).
* **Return type:**
  [`Project`](_autosummary/nw.project.html.md#nw.project.Project)

#### list_character_images(name)

Return all images associated with a character, with provenance flags.

Walks `characters/<name>/refs/` and `characters/<name>/selected/`.
Marks the file the card’s `reference_image_path` points at as
`is_anchor=True`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`CharacterImage`](_autosummary/nw.project.html.md#nw.project.CharacterImage)]

#### lock(name)

Exclusive lock `name` on this project (see `nw.storage.project_lock()`).

* **Return type:**
  [`AbstractContextManager`](https://docs.python.org/3/library/contextlib.html#contextlib.AbstractContextManager)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

#### log_decision(kind, \*\*payload)

Record a typed decision in the project graph + the JSONL audit log.

Decisions are project-local provenance: which character anchor was
picked, which model overrode the default, why a shot was retried.
Both surfaces stay in sync:

- The lacing graph (`decision` tier, body schema
  `annot://schema/decision/v1`) is the SSOT — reelee will surface
  these in inspector / network views.
- `.nw/decisions.jsonl` continues as a tail-grep-able audit trail.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### *classmethod* open_or_init(root, `*`, title='', storage=None)

The project at `root`: opened when it is one, else created (nw#217).

What a host keeping one project per production needs without naming
nw’s marker file. `storage` is resolved once (`None`: a genre’s
registered resolver, else nw’s folder layout, as [`Project`](_autosummary/nw.html.md#nw.Project)
resolves it) and used for both the check and the create, so a genre’s
layout is respected either way. `title` names a *new* project only;
an existing one keeps its own. A folder holding something that is not
a project is refused by [`init()`](_autosummary/nw.html.md#nw.Project.init) (`FileExistsError`), never
overwritten.

Two callers creating the same project at once both get it, on a host
whose temp directory takes advisory locks: the create runs under a
cross-process lock (`_creation_lock()`), and the loser finds the
winner’s project when it gets the lock. Where locking is unavailable
the create runs unlocked (logged at debug). An existing project is
opened without taking the lock.

The project is created at `storage.root`, the place the lock covers
and the one [`Project`](_autosummary/nw.html.md#nw.Project) opens; with an explicit `storage`,
`root` is only what resolved it.

* **Return type:**
  [`Project`](_autosummary/nw.project.html.md#nw.project.Project)

#### read_spec()

Read the project spec, synthesizing from the graph for graph-native fields.

Project-level metadata (title, song, global_style, notes,
schema_version) lives in `project.json`. Sections, shots,
characters, and environments live in the lacing graph and are
synthesized into the returned [`ProjectSpec`](_autosummary/nw.html.md#nw.ProjectSpec) for back-compat
with code that still reads via `read_spec()`.

* **Return type:**
  [`ProjectSpec`](_autosummary/nw.schema.html.md#nw.schema.ProjectSpec)

#### read_summary()

Return a typed read view of the project — all the facts at once.

* **Return type:**
  [`ProjectSummary`](_autosummary/nw.schema.html.md#nw.schema.ProjectSummary)

#### resolved_genre()

The `{genre, template, params}` envelope this project was created as.

The read accessor for the envelope `nw.genres.initialize_genre()`
persists at creation (nw#32) — same shape as
`nw.genres.resolve_genre()` returns, so consumers reuse or diff
the *effective* creation params without re-deriving them. `None`
for a project with no recorded genre (created before nw#32, or not
through the genre machinery).

The authoritative read (it opens the graph); a host lister that only
classifies projects reads the mirror with [`nw.project_genre()`](_autosummary/nw.html.md#nw.project_genre)
instead, which this call backfills for older projects.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

#### resumption_brief(`*`, recent=10)

Return a “where we left off” snapshot for the start of a session.

Pure data, fully offline: a decision-log tail, what is reachable
downstream of the last change, recorded spend, and a deterministic
list of suggested next actions. reelee renders it as prose and
injects it as the opening context of a session.

Read [`ResumptionBrief`](_autosummary/nw.schema.html.md#nw.schema.ResumptionBrief) before trusting the numbers —
two of them are upper bounds, and the brief says so in
`caveats` rather than only in a
docstring.

* **Parameters:**
  **recent** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – How many decision-log entries to include, most recent last.
* **Return type:**
  [`ResumptionBrief`](_autosummary/nw.schema.html.md#nw.schema.ResumptionBrief)

#### set_character_anchor(name, image_path)

Pick an existing image as the character’s anchor (lipsync seed, etc.).

Returns the updated card. Raises if the image isn’t under the
character’s folder, since cross-character anchoring is almost always
a mistake.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

#### set_global_style(style)

Set the project-level visual style hint.

* **Return type:**
  [`ProjectSpec`](_autosummary/nw.schema.html.md#nw.schema.ProjectSpec)

#### set_song(source, `*`, copy=True)

Register an audio file as the project’s master song.

Probes duration / sample-rate / bitrate via `mixing.audio.Audio` if
available, else leaves them at 0 (the spec accepts the SSOT-only
path with placeholder metadata).

* **Return type:**
  [`SongInfo`](_autosummary/nw.schema.html.md#nw.schema.SongInfo)

#### set_title(title)

Set the project title.

* **Return type:**
  [`ProjectSpec`](_autosummary/nw.schema.html.md#nw.schema.ProjectSpec)

#### shot_dir(shot_id)

`shots/<shot_id>`; the id must be one path segment (nw#227).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

#### total_spend_usd()

Sum the cost recorded on every decision in the project.

Prefers each decision’s *actual* per-artifact `cost_usd` and falls
back to its `total_estimated_cost_usd` when no artifact costs were
recorded.

**Deliberately not re-quoted.** This is money that was *billed*, and a
receipt is not a quote: re-pricing it through
[`nw.pricing.current_quote()`](_autosummary/nw.pricing.html.md#nw.pricing.current_quote) would rewrite history at today’s
rates. The consequence is that the estimate-based fallback is an
as-of-then figure — falaw’s tables have moved since (0.0.46 tenfold
upward on premium LLM calls), so a decision that recorded no artifact
costs contributes what it was quoted then, not what the same render
would cost now. That is the right answer for “what did this project
spend”; it is the wrong one for “what would this cost today”, and
[`nw.pricing.quote_render_decision()`](_autosummary/nw.pricing.html.md#nw.pricing.quote_render_decision) is what answers that (nw#74).

Walks **every store scope** (graph, storyboard, alignment), not just
the project graph: a decision written to the storyboard scope is money
that was spent, and counting only one scope would silently *under*-report
while `caveats` claims an upper bound.

**This is an upper bound on money usefully spent.** A render that was
billed and then failed is recorded exactly like one that succeeded,
because nothing in the execution layer records a per-branch outcome
yet. When failure isolation lands, this should sum over the *produced*
branches only — and this method is the one place that changes.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

#### update_spec(\*\*changes)

Apply field-level changes to the spec; return the new spec.

* **Return type:**
  [`ProjectSpec`](_autosummary/nw.schema.html.md#nw.schema.ProjectSpec)

#### write_spec(spec)

Write the spec.

For back-compat with existing code that builds a `ProjectSpec` and
calls `write_spec`, this routes graph-backed fields (sections,
shots, characters, environments) through the graph and persists the
rest as project.json metadata.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *class* nw.ProjectGraph(project)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Typed read/write facade over the project’s lacing graph store.

Use `Project.graph()` to get one rather than constructing directly.
Each method opens-and-closes the underlying store so concurrent
reads/writes from different processes are safe (SqliteStore is
file-locked).

#### add_annotation(ann, `*`, instance_id=None, call_index=None)

Write one annotation to the project graph, plus its verifying trace.

Registers `ann.tier` if it isn’t a known tier yet — `SqliteStore`
enforces a foreign key on `tier`, so writing under a fresh tier
(e.g. a Transform output kind) would otherwise fail. `add_tier` is
idempotent, so this is a no-op for the built-in project tiers.

This is the single choke point every *derived* annotation in nw and
reelee passes through, which is why the verifying trace
([`nw.bodies.verifying_trace`](_autosummary/nw.bodies.verifying_trace.html.md#module-nw.bodies.verifying_trace)) is recorded here rather than in
`derive_provenance`: that helper returns a `Provenance` and has
no store to write to, and threading one in would change a signature
with production callsites in three repos. Writing at persist time
also covers the paths that build a `Provenance` by hand.

Annotations with no `was_derived_from` parents get no trace — there
is nothing to verify, and they are nobody’s descendant.

It is also where a matching [`add_unproduced_output()`](_autosummary/nw.html.md#nw.ProjectGraph.add_unproduced_output) record is
retired (nw#44): a successful write is proof the thing that record
described has now been produced. `instance_id` / `call_index`
identify *this write’s* unit precisely (see
[`nw.bodies.unproduced_output`](_autosummary/nw.bodies.unproduced_output.html.md#module-nw.bodies.unproduced_output)’s module docstring for the key);
omit `instance_id` only when it is not known — the retirement then
falls back to `(transform_name, call_index, upstream)`, which still
cannot distinguish two DIFFERENT units sharing both an upstream set
and a `call_index` (the residual case the module docstring names),
so it may retire nothing, or (rarely) the wrong record.

\*\*Bypassing this method (a raw `store.add`) leaves a matching
unproduced-output record in place\*\* — it reads as a live blocker
after reload even though this write produced the thing it described.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### add_unproduced_output(skeleton, `*`, transform_name, status, reason='', error=None, blocked_by=(), instance_id=None, call_index=None, was_attributed_to=None)

Persist why a planned output was never produced (nw#44).

Mirrors one entry of `TransformResult.failed` / `.blocked`
([`nw.transforms.FailedOutput`](_autosummary/nw.html.md#nw.FailedOutput)) — pass its `skeleton`,
`status`, `reason`, `error` and `blocked_by` straight through.
Written under `nw.bodies.UNPRODUCED_OUTPUT_BODY_SCHEMA_URI`,
never under `skeleton.body_schema_uri` (see the module’s docstring
on why that tier is reserved for what was actually produced).

`instance_id` (a fan-out unit’s
`work_item_instance_id()`) and
`call_index` (this output’s position within its `execute()`
call’s skeleton tuple) together form the identity
[`add_annotation()`](_autosummary/nw.html.md#nw.ProjectGraph.add_annotation) retires by — see
[`nw.bodies.unproduced_output`](_autosummary/nw.bodies.unproduced_output.html.md#module-nw.bodies.unproduced_output)’s module docstring for the full
key. **Dedupes on that identity**: a record already outstanding for
the same key is removed before this one is written, so a unit
failing twice leaves one current record, not two.

Parentless, like a verifying trace.

`reason` never stores raw exception text — see the module
docstring’s “reason never carries raw exception text”. When
`error` is given, the original `reason` is logged
(`logging.getLogger("nw.graph")`, `WARNING`) and the persisted
`reason` becomes a fixed sentence naming `error`’s type.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### append_decision(body, `*`, was_attributed_to='user:nw', was_derived_from=())

Append a decision; never replaces an existing one (the log is append-only).

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### fresh_equivalents(annotations)

For each of `annotations`, the stored node it would only duplicate.

[`nw.freshness.fresh_equivalents()`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_equivalents) over this graph’s project — the
rule (and its cost: at most one freshness walk per call) is stated
there. Read-only. The write side of a reuse is
[`settle_unproduced_outputs()`](_autosummary/nw.html.md#nw.ProjectGraph.settle_unproduced_outputs).

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[`Annotation`], [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

#### genre_envelope()

The recorded genre envelope, or `None` for a genre-less project.

The read half of [`set_genre_envelope()`](_autosummary/nw.html.md#nw.ProjectGraph.set_genre_envelope); consumers should reach
it through [`nw.Project.resolved_genre()`](_autosummary/nw.html.md#nw.Project.resolved_genre), which returns the
plain-dict envelope shape `nw.genres.resolve_genre()` produces.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`GenreEnvelopeBodyV1`](_autosummary/nw.bodies.genre_envelope.html.md#nw.bodies.genre_envelope.GenreEnvelopeBodyV1)]

#### remove_annotation(annotation_id)

Remove one annotation from the project graph, with its verifying traces.

The delete counterpart of [`add_annotation()`](_autosummary/nw.html.md#nw.ProjectGraph.add_annotation) (nw#36): every trace
whose `for_annotation_id` names `annotation_id` goes with it, so a
deletion never leaves a sidecar behind — an orphaned trace is inert
for freshness but grows the store without bound, and if the id is
later re-used it can even answer a freshness query from digests
recorded for content that is no longer there.

Only the project graph store is touched — the store
[`add_annotation()`](_autosummary/nw.html.md#nw.ProjectGraph.add_annotation) writes to. Annotations living in the other
scopes (storyboard, alignment) are removed by their own facades;
[`collect_orphan_traces()`](_autosummary/nw.html.md#nw.collect_orphan_traces) is the project-wide backstop.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
* **Returns:**
  Whether `annotation_id` itself was present (its traces are
  removed either way).

#### set_genre_envelope(body, `*`, was_attributed_to='agent:nw.genres')

Record the resolved `{genre, template, params}` envelope; return its id.

Singleton per project (nw#32): the tier is the identity, so
re-initializing replaces the recorded envelope in place — the
annotation id is stable across replacements, like every entity
upsert. A no-op write (same envelope) writes nothing.

Also mirrored into the project’s documents (`GENRE_ENVELOPE_DOC`,
after the graph write), so a host lister can classify a project with
[`nw.project_genre()`](_autosummary/nw.html.md#nw.project_genre) without opening its graph (nw#223). The graph
stays the authority: two concurrent re-initializations can leave the
mirror one envelope behind (the write is not under a project lock),
and the next [`nw.Project.resolved_genre()`](_autosummary/nw.html.md#nw.Project.resolved_genre) heals it. A mirror
write that fails is logged and leaves the graph write standing.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### settle_unproduced_outputs(ann, `*`, instance_id=None, call_index=None)

Retire the unproduced-output records `ann`’s success settles, and
write nothing else.

The retirement half of [`add_annotation()`](_autosummary/nw.html.md#nw.ProjectGraph.add_annotation), for a success that is
**not** written because an equivalent node already exists
([`fresh_equivalents()`](_autosummary/nw.html.md#nw.fresh_equivalents), nw#203): the output was produced all the
same, so a record saying it is missing must go. Pass the annotation
*this run* completed (not the reused node): the record was built from
this run’s skeleton, so its `upstream` is this run’s
`was_derived_from` — which, since nw#55, may carry asset ids an
older reused node lacks. Same key and same arguments as
[`add_annotation()`](_autosummary/nw.html.md#nw.ProjectGraph.add_annotation); a no-op for an annotation no Transform made.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### unproduced_outputs(`*`, transform_name=None)

Every unproduced-output record still outstanding, oldest first.

A record disappears the moment [`add_annotation()`](_autosummary/nw.html.md#nw.ProjectGraph.add_annotation) writes a real
output for the same identity, or another [`add_unproduced_output()`](_autosummary/nw.html.md#nw.ProjectGraph.add_unproduced_output)
call for the same identity supersedes it (dedupe) — what this
returns is exactly “still missing”, survives a reload, and is not a
cache of any in-memory `TransformResult`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`StoredUnproducedOutput`](_autosummary/nw.graph.html.md#nw.graph.StoredUnproducedOutput)]

#### upsert_character_ref(body, `*`, was_attributed_to='user:nw')

Insert-or-update the character ref with this `name`; return its id.

The id is *stable* across edits — see `_upsert()`.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### upsert_entity(`*`, tier, body_schema_uri, body, interval=TimeInterval(RationalTime(0, 24000), RationalTime(0, 24000)), identity_key=None, was_attributed_to='user:nw')

Insert-or-update one *authored* entity of a genre’s own kind; return its id.

The general form of [`upsert_section()`](_autosummary/nw.html.md#nw.ProjectGraph.upsert_section) and its siblings, for a genre
whose authored inputs are not nw’s built-in tiers (a cut-out scene
document, a footage clip). `identity_key` names the body field that
identifies the entity; `None` makes the tier itself the identity (one
entity per project). The id survives every edit, so annotations derived
from the entity go stale when its value changes ([`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness))
instead of being orphaned; an edit that changes nothing writes nothing.
`body` is a dict or a pydantic model.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### upsert_environment_ref(body, `*`, was_attributed_to='user:nw')

Insert-or-update the environment ref with this `name`; return its id.

The id is *stable* across edits — see `_upsert()`.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### upsert_section(body, interval, `*`, was_attributed_to='user:nw')

Insert-or-update the section with this `section_id`; return its id.

The id is *stable* across edits — see `_upsert()`.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### upsert_shot(body, interval, `*`, was_attributed_to='user:nw')

Insert-or-update the shot with this `shot_id`; return its id.

The id is *stable* across edits — see `_upsert()`.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

### *class* nw.ProjectSpec(`*`, schema_version=1, title='', song=None, characters=(), environments=(), sections=(), shots=(), global_style='', notes='')

Bases: `BaseModel`

The top-level project SSOT, persisted as `project.json`.

Field names and order are chosen to round-trip identically with muvid’s
ProjectSpec for `schema_version=1`, so the_bells_v\* fixtures (and any
other muvid-shaped project) load and re-save without churn.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.ProjectStorage(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Where one project’s documents and annotation stores live.

`open_graph` creates the graph store if needed and ensures nw’s tiers.
`open_graph_readonly` must not write, and raises `FileNotFoundError`
when there is no graph yet. `open_stores` yields every annotation scope
the project has (graph included), each store closed before the next opens.

### *class* nw.ProjectSummary(`*`, title, root, schema_version, song_path, song_duration_s, character_count, environment_count, section_count, shot_count, rendered_shot_count, has_lyrics, has_alignment, has_script, has_final_compose)

Bases: `BaseModel`

Typed read view of a project — what `muvid status` printed, but typed.

Returned by [`Project.read_summary()`](_autosummary/nw.html.md#nw.Project.read_summary). Holds the small facts the user
most often wants: title, root, song path, counts of characters / shots /
sections / output, plus a coarse “stages_done” list naming the lifecycle
stages that have been reached.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### *property* stages_done *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Coarse stage list — what’s been reached, in lifecycle order.

### *class* nw.Resolver(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

`resolve(email, project_id, artifact_id) -> Deliverable` — a genre’s half.

`artifact_id` may be a raw id OR a reference the genre accepts (see
[`parse_ref()`](_autosummary/nw.html.md#nw.parse_ref)); resolving both is the genre’s job, because only it knows
the ordering that gives `cut 4` its meaning.

Raises `KeyError` when nothing resolves (the host answers 404) and
`PermissionError` when it resolves but is not the caller’s (403). Never
let a server path escape in the message.

### *class* nw.ResumptionBrief(\*, title, root, last_session_at=None, gap_seconds=None, recent_decisions=(), downstream_of_last_authored_change=<factory>, last_authored_change_id=None, total_spend_usd=0.0, unrendered_shot_ids=(), suggested_next=<factory>, caveats=<factory>)

Bases: `BaseModel`

A “where we left off” snapshot, returned by [`nw.Project.resumption_brief()`](_autosummary/nw.html.md#nw.Project.resumption_brief).

Pure data: no fal calls, no LLM, no network. reelee renders it as prose
and injects it as the first tool-result of a session.

\*\*The field names are chosen to be honest about what nw can currently
measure\*\*, because a confidently wrong number is worse than no number:

- `downstream_of_last_authored_change` is *not* “stale”. It is
  `nw.descendants_of` — pure provenance reachability, comparing no
  content and no timestamp — so this set includes everything already
  regenerated since the change. It is an **upper bound** on what needs
  attention, and it is named for what it measures.

  `nw.stale_after` is the narrower answer and it now cuts off early
  (nw#24), so switching this field to it would return a smaller and
  correct set. That is deliberately **not** done here: the field would
  then be named for the wrong measurement, and which of the two a
  resumption brief should show is nw#7’s call, not nw#24’s. Callers who
  want the exact set can call `nw.stale_after` with
  `last_authored_change_id`.
- The walk starts at the last **authored** change — the most recent
  annotation the user wrote (a shot, a section, a character or
  environment ref), never one a Transform derived. Walking from “the
  newest annotation” instead would be inverted: the newest node in a
  provenance graph is by construction a *leaf*, so its descendant set is
  empty in exactly the case the field exists for.
- `total_spend_usd` sums *every* recorded render decision across
  every store scope. Nothing records per-branch outcomes yet, so a render
  that failed after being billed is counted here exactly like one that
  succeeded. Also an upper bound.

`caveats` carries those qualifications as data — so a consumer
renders them next to the numbers instead of rediscovering them.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.Secrets(mapping=None, `/`, \*\*named)

Bases: [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

A read-only `{provider_name: key}` mapping that never prints or persists.

Construct from a mapping, keywords, or both; `None`/empty values are
dropped (absent means “not supplied”), a non-`str` key or value is a
`TypeError` — a secret is text, and an int or a bytes object here is a
caller bug worth failing on.

#### with_(\*\*named)

A copy with `named` layered on top (a boundary adding a provider).

* **Return type:**
  [`Secrets`](_autosummary/nw.secrets.html.md#nw.secrets.Secrets)

### *class* nw.SectionSpec(`*`, id, start_s, end_s, label='', energy='', mood='')

Bases: `BaseModel`

A non-overlapping span of the project’s master timeline.

`label` is free-form (“intro”, “verse”, “chorus”, “scene-1”, “act-2”,
…) so different apps (music-video, explainer, podcast-clip) can use
their own taxonomy.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.ShotPreparation(project_root, shot, shot_dir, audio_slice_path, audio_slice_url='', character_anchor_paths=dict(), character_anchor_urls=dict(), environment_anchor_path=None, environment_anchor_url='', lyric_lines=list(), storyboard_prompt='', global_style='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Local-only inputs for rendering a single shot.

Building a ShotPreparation is a pure-filesystem operation: no fal calls
that bill, no network beyond fal-storage uploads (which are free). The
upload step happens here so the resulting URLs are stable and the cache
key derived from them is honest.

Multiple downstream consumers (the planner, an inspection report, a UI
preview) can read this without re-doing the audio extraction.

#### audio_slice_path *: [Path](https://docs.python.org/3/library/pathlib.html#pathlib.Path)*

Local path to the song’s audio over [shot.start_s, shot.end_s].

#### audio_slice_url *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

fal-storage URL of the audio slice (set by [`prepare_shot()`](_autosummary/nw.html.md#nw.prepare_shot) when
a fal API key is available; empty otherwise — strategies that need URLs
will raise descriptively).

#### character_anchor_paths *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Path](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]*

Per-character path to the curated anchor image.

#### character_anchor_urls *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Per-character fal-storage URL of the anchor image.

#### environment_anchor_path *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[Path](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]*

Path to the environment establishing image, or None.

#### environment_anchor_url *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

fal-storage URL of the environment image; empty if no env image.

#### lyric_lines *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[dict](https://docs.python.org/3/builtins/stdtypes.html#dict)]*

List of `{"text", "start_s", "end_s", "line_index", "section"}` dicts.

#### storyboard_prompt *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

shot description + framing + camera + characters +
environment + style + lyric lines (when present).

* **Type:**
  Full prose prompt

### *class* nw.ShotReport(`*`, shot_id, output_path, duration_s, target_duration_s, duration_within_tolerance, has_video, has_audio, frame_count, fps, frozen_segments=(), freeze_total_s=0.0)

Bases: `BaseModel`

Inspection of one rendered shot.

#### *property* has_long_freeze *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Any freeze ≥ 1.0s is suspicious. Anything ≥ 0.5s is worth flagging.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.ShotSpec(`*`, id, start_s, end_s, section_id='', render_strategy='image_to_video', environment='', characters=(), description='', camera='', framing='medium', notes='')

Bases: `BaseModel`

A timeline-locked visual unit.

`[start_s, end_s)` is half-open. `render_strategy` is an open string
rather than a closed Literal, so apps can register their own strategies
via [`nw.renderers.register_strategy()`](_autosummary/nw.renderers.html.md#nw.renderers.register_strategy) (Phase 1b.3) without modifying
the schema.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.SongInfo(`*`, audio_path, duration_s, sample_rate=0, bitrate=0, bpm=None)

Bases: `BaseModel`

Metadata for the master audio file.

Compatible with muvid’s SongInfo by field name and type.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.Stage(slug, name, free=False, transform_names=(), body_schema_uris=(), description='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One plain-English step of a genre. Pure data; see the module docstring.

#### body_schema_uris *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ()*

Body schemas that evidence the stage when no transform makes it (an idea the
person typed in). Matched on the annotation’s `body_schema_uri`.

#### free *: [bool](https://docs.python.org/3/builtins/functions.html#bool)* *= False*

it never spends, so its price is `0.0` without asking anyone.

* **Type:**
  Declared free

#### *property* is_derivable *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the graph can show this stage at all.

#### transform_names *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ()*

Transforms that carry the stage out; an output is theirs when its
`was_generated_by` is `transform:<name>@...`.

### nw.StagePrice

alias of [`Price`](_autosummary/nw.pricing.html.md#nw.pricing.Price)

### *class* nw.StoredUnproducedOutput(annotation_id, body)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

### *class* nw.Strategy(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Render-strategy contract.

#### materialize(prep, plan, artifacts)

Turn executed Artifacts into `shot_dir/output.mp4`. May download +
run ffmpeg, but no fal calls.

* **Return type:**
  Path

#### plan(prep, `*`, quality='balanced', model_overrides=None)

Build a `falaw.Plan` for the prepared shot. No fal calls.

* **Return type:**
  `Plan`

### *class* nw.Template(slug, title, description='', params=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A named preset (“subgenre”) *within* a genre — a filled-in default config.

AV-general: the substrate owns the Template’s identity (`slug`/`title`/
`description`) and carries an opaque `params` payload it does **not**
interpret. The app that owns the genre puts meaning in `params` (reelee:
`{"output_intent": ..., "flavor": ...}`; braidio: `{"format_id": ...}`)
and validates/resolves it. Frozen + hashable (`params` is excluded from
identity and normalized to an immutable mapping), so a Template can live in a
`Genre.templates` tuple without breaking the genre’s `__hash__`.

```pycon
>>> t = Template(slug="cinematic_clip", title="Cinematic clip",
...              params={"flavor": "fal.cinematic"})
>>> t.params["flavor"]
'fal.cinematic'
>>> t.to_dict()["params"]
{'flavor': 'fal.cinematic'}
```

#### to_dict()

A JSON-able catalog entry: `{slug, title, description, params}`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### *class* nw.TraceUpgradeReport(moved=0, left_alone=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What [`upgrade_superseded_traces()`](_autosummary/nw.html.md#nw.upgrade_superseded_traces) did (nw#282).

`moved` is the count it has always returned. `left_alone` names each
trace it could have re-recorded but could not (the store write raised),
with the ids of the parents that trace vouches for: the parents a host
must not fill, because their dependents would read `upstream-changed`.
A trace that is already stale (or names a parent that is gone) is not
listed: it was never this function’s to freshen.

### *class* nw.Transform(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

A swappable, costed function from A-annotations to B-annotations.

Implementations usually subclass [`BaseTransform`](_autosummary/nw.html.md#nw.BaseTransform) rather than
satisfying this Protocol directly, but the Protocol is the contract the
registry and orchestrator depend on.

#### execute(project, plan, skeleton, `*`, use_cache=True, force=False, on_failure='halt', unit_instance_id=None, secrets=None)

Run `plan`, complete `skeleton`, write to the graph, return result.

`force=True` bypasses the cache **read** (the “regenerate this”
affordance) and keeps the cache **write**, so a forced re-run stays
reusable instead of billing the next consumer again (nw#72).
`use_cache=False` means “do not touch the cache at all”; pairing it
with `force=True` raises [`CacheModeConflict`](_autosummary/nw.html.md#nw.CacheModeConflict).

`on_failure` selects the failure policy — see `OnFailure`.
`"halt"` is the default so no existing caller changes behaviour.

#### WARNING
`on_failure` is **newer than some implementations**. A Transform
that overrides [`execute()`](_autosummary/nw.html.md#nw.Transform.execute) and predates nw#25 does not accept the
keyword, and this Protocol is `runtime_checkable`, which compares
*method names* and not signatures — so `isinstance` still passes
and the `TypeError` arrives at call time. reelee has ~18 such
overrides (reeleehq/reelee#299 tracks the migration).

Until they are migrated, a caller iterating over arbitrary registered
Transforms should pass `on_failure` only to ones it knows accept
it, or catch `TypeError`. Everything inheriting
[`BaseTransform`](_autosummary/nw.html.md#nw.BaseTransform)’s `execute` — the common case — already
does.

`unit_instance_id` (nw#44) is the same accepts-it-or-not shape,
newer still: `fan_out_execute()` passes a
fan-out unit’s own
`work_item_instance_id()` here, when
accepted, as the precise identity an unproduced-output record is
retired by. Not a Transform’s concern beyond forwarding it to
[`nw.graph.ProjectGraph.add_unproduced_output()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_unproduced_output) /
[`add_annotation()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_annotation) — [`BaseTransform`](_autosummary/nw.html.md#nw.BaseTransform)
already does.

`secrets` is the third keyword of that shape, and the one that
carries a **credential**: the caller’s per-call, bring-your-own API
key(s), as a read-only `{provider_name: key}` mapping
([`nw.Secrets`](_autosummary/nw.html.md#nw.Secrets); every entry point coerces a plain mapping to
it). It is the one input that is deliberately *not an input* — it
never enters the Plan, the skeleton, provenance, the cache identity,
a run record, the job index or a log line — and a Transform that
spends a caller’s credential reads it here and nowhere else.
`None` (the default, and what every call did before the seam
existed) means “resolve from the process environment”.
`fan_out_execute()` and
[`nw.jobs.enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) pass it accepts-it-or-not, so an override
that has no key to spend never sees it; [`BaseTransform`](_autosummary/nw.html.md#nw.BaseTransform) binds
a [`FAL_SECRET`](_autosummary/nw.secrets.html.md#nw.secrets.FAL_SECRET) as the fal credential for the
duration of the call, and `fan_out_execute` binds it around every
unit whether or not the keyword is accepted. An override that
declares the keyword and is called *directly* receives whatever the
caller passed — run it through [`nw.secrets.as_secrets()`](_autosummary/nw.secrets.html.md#nw.secrets.as_secrets) before
logging or formatting it. See [`nw.secrets`](_autosummary/nw.secrets.html.md#module-nw.secrets).

* **Return type:**
  [`TransformResult`](_autosummary/nw.html.md#nw.TransformResult)

#### generate_when *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

When this Transform’s fan-out cardinality is knowable (nw#26):
`"static"` (the work-item list is derivable before the run — a
pre-flight estimate is a real number) or `"dynamic"` (cardinality is
known only after an upstream call returns — the only honest pre-flight
estimate is *unknown*, which forces approval). Undeclared defaults to
`"dynamic"`: fail expensive-looking. See
`nw.transforms.fanout.GenerateWhen`.

#### impl_version *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Behaviour version of this implementation (nw#27).

“Same interface, changed behaviour” — a prompt-template edit, a
post-processing change — bumps this \*\*without renaming the registry
key\*\* (the name denotes the capability; a different capability gets a
different name). It is a lock, not a receipt: it enters provenance
(`transform:<name>@<impl_version>`) and, when it is not
`DFLT_IMPL_VERSION`, the falaw cache identity of every call
executed through `BaseTransform.execute()` — so a behaviour change
cannot keep serving results minted by the old behaviour. A Transform
that overrides `execute` must apply
[`stamp_transform_identity()`](_autosummary/nw.html.md#nw.stamp_transform_identity) itself; the lock only locks what
passes through it. One that runs a plan there also puts what it does with the
report inside `cost_on_failure`, or a failure says nothing of what
the run cost (nw#313).

#### input_kinds *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]*

Body-schema URIs this Transform reads. The first is the *primary*
kind; the rest are context kinds.

#### is_batch *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

How [`plan()`](_autosummary/nw.html.md#nw.Transform.plan) consumes `inputs.primary`.

`False` (one-to-one): [`plan()`](_autosummary/nw.html.md#nw.Transform.plan) operates on a *single* primary
annotation (`inputs.primary[0]`) — e.g. `beat_to_panel`, one beat in,
one panel out. A caller wanting to apply it across many annotations calls
[`plan()`](_autosummary/nw.html.md#nw.Transform.plan) once per annotation and composes the Plans.

`True` (batch): [`plan()`](_autosummary/nw.html.md#nw.Transform.plan) consumes *all* of `inputs.primary` at
once — e.g. `extract_characters` (every beat → an LLM call) or
`clips_to_animatic` (every clip → one animatic). A caller passes the
whole set in a single [`plan()`](_autosummary/nw.html.md#nw.Transform.plan) call.

This is the property an orchestrator needs to fan a Transform across a
project’s annotations correctly — it can’t be inferred from
`input_kinds`.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Globally-unique identifier in [`transforms`](_autosummary/nw.transforms.html.md#nw.transforms).

#### output_kind *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The body-schema URI this Transform produces.

#### params_model *: [type](https://docs.python.org/3/builtins/functions.html#type)*

Pydantic model class for this Transform’s per-call params;
`type(None)` means no params. On the Protocol — not just
[`BaseTransform`](_autosummary/nw.html.md#nw.BaseTransform) — so anything reading a Transform through the
contract (the capability catalogue, an MCP tool builder, the CLI
dispatcher) can rely on it (nw#27).

#### plan(project, inputs, `*`, params=None)

Build a `falaw.Plan` + skeleton output annotations.

Pure data. No billable calls. The skeleton annotations have provenance
filled in; their bodies’ artifact references are placeholders that
[`execute()`](_autosummary/nw.html.md#nw.Transform.execute) replaces.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[`Plan`, [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[`Annotation`, [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]]

### *class* nw.TransformInputs(primary, context=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The annotations a Transform consumes.

`primary` is the subject of the operation — a single-element tuple for
one-to-one Transforms, many for batch Transforms (e.g. `clips_to_animatic`
consumes every clip). `context` is side material keyed by kind name, so
a Transform that declares `input_kinds=(beat, character-ref)` receives
the Beat in `primary` and the CharacterRefs in `context["character-ref"]`.

### *class* nw.TransformResult(annotations, artifacts=(), cost_usd_actual=0.0, cache_hit_savings_usd=0.0, has_unknown_costs=False, failed=(), blocked=(), reused_ids=frozenset({}))

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The outputs of a Transform’s [`execute()`](_autosummary/nw.html.md#nw.Transform.execute).

#### annotations *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[Annotation, ...]*

The completed output annotation(s), as they stand in the project graph.

The annotations this run wrote — unless the Transform declares
`reuse_fresh_outputs` (nw#203): then an output whose fresh equivalent
already exists is returned as that **existing** node and nothing is
written, so its `id` is not the skeleton’s. Read ids from here, never
from the skeleton; which rows this run wrote is [`written`](_autosummary/nw.html.md#nw.TransformResult.written) (and
which it reused, [`reused_ids`](_autosummary/nw.html.md#nw.TransformResult.reused_ids)) — never infer it from skeleton ids
(nw#215).

#### artifacts *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[Artifact, ...]*

The `lacing.Artifact`s produced (images, videos, audio, json …).
Annotations reference these by `artifact_id` in their bodies.

#### blocked *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[FailedOutput](_autosummary/nw.html.md#nw.FailedOutput), ...]*

Outputs never attempted because an upstream call failed.

#### cache_hit_savings_usd *: [float](https://docs.python.org/3/builtins/functions.html#float)*

USD not spent because a call was served from cache.

Also observed rather than predicted — this changed source at the same time
as `cost_usd_actual`, from `Plan.cache_hit_savings_usd` (what planning
guessed would hit) to what actually hit.

#### cost_usd_actual *: [float](https://docs.python.org/3/builtins/functions.html#float)*

USD billed during execution, over the calls that \*\*succeeded and were not
cache hits\*\* — falaw’s observed `ExecutionReport.estimated_spend_usd`.
Since falaw#26 the per-`Artifact` `cost_usd` is *also* stamped from the
observed outcome, so the two now agree; the report stays the source here
because it is the run-level truth (and carries `has_unknown_costs`),
not because the artifacts lie anymore.

**A lower bound, despite the name.** falaw runs its converter *inside* the
unit of work, after the billed call, so a call fal charged for can still end
as `status="failed"` — and a failed call is excluded here, because falaw
cannot know whether the vendor billed it and inventing a number would be
worse. Under `"halt"` the run aborted anyway; under `"isolate"` it
continues, so a caller accumulating this across a fan-out with failures will
under-count — which is why [`has_unknown_costs`](_autosummary/nw.html.md#nw.TransformResult.has_unknown_costs) is then True (nw#214).

#### failed *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[FailedOutput](_autosummary/nw.html.md#nw.FailedOutput), ...]*

Outputs whose own call failed. Empty unless `on_failure="isolate"`.

#### has_unknown_costs *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

a call that may have
billed had no price, **or a call failed** (priced or not — the vendor may
have billed it, and falaw leaves it out of the sum; nw#214). Carried so
`$0.00` stays distinguishable from “we do not know”, which is the
distinction every cost gate in the federation is required to read.

* **Type:**
  Whether [`cost_usd_actual`](_autosummary/nw.html.md#nw.TransformResult.cost_usd_actual) is a lower bound

#### *property* is_complete *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether every planned output was produced.

#### reused_ids *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[UUID](https://docs.python.org/3/library/uuid.html#uuid.UUID)]*

Ids of the [`annotations`](_autosummary/nw.html.md#nw.TransformResult.annotations) returned as an existing node instead of
being written (`reuse_fresh_outputs`, nw#203), set by the default
`BaseTransform.execute()`.

**An obligation on an overriding** `execute`, like stamping
`impl_version` and recording unproduced outputs: one that returns a node
it did not write in this call must put that id here. The empty default is
right only for an override that writes everything it returns (nw#215).

#### *property* written *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[Annotation, ...]*

all of them minus the reused.

What a consumer that drops, re-ids or counts the rows a run produced
reads, instead of comparing ids against its skeletons (nw#215).

* **Type:**
  The [`annotations`](_autosummary/nw.html.md#nw.TransformResult.annotations) this run wrote

### *exception* nw.UnknownGenreOpError

Bases: [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError)

`genre_op` was asked for a name the genre does not register.

A [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) so a caller that already catches unknown-key lookups keeps
working; its message names the known ops, because “no such op” with no menu is a
dead end for a model choosing among them.

### *class* nw.UnproducedOutputBodyV1(`*`, transform_name, instance_id=None, call_index=None, upstream=(), output_kind='', status, reason='', error_type=None, blocked_by=())

Bases: `BaseModel`

Body of an unproduced-output record.

`status` mirrors `nw.transforms.fanout.UnitStatus`’s two
unproduced cases: `"failed"` (the call itself failed) or `"blocked"`
(an upstream call in the same plan failed first). `upstream` is stored
for the `call_index` fallback identity (see the module docstring); it
is not itself a sufficient key.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *exception* nw.ValidationError(report)

Bases: [`AssertionError`](https://docs.python.org/3/builtins/exceptions.html#AssertionError)

Raised by [`ValidationReport.raise_if_failed()`](_autosummary/nw.html.md#nw.ValidationReport.raise_if_failed).

### *class* nw.ValidationReport(target, results=(), elapsed_s=0.0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Everything a [`validate()`](_autosummary/nw.html.md#nw.validate) run produced.

#### target

what was validated.

* **Type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

#### results

one per check that was selected, in the order they were run.

* **Type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`CheckResult`](_autosummary/nw.validation.html.md#nw.validation.CheckResult), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

#### elapsed_s

wall-clock for the whole run.

* **Type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

#### *property* clean *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

No failing finding and no error among what ran; skips are ignored.

#### *property* complete *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Every selected check actually ran (none skipped, none errored).

#### *property* ok *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Every selected check ran and found nothing failing.

A check that was skipped (a missing binary) or that raised is not a
pass, so a gate on this gets the conservative answer. Use
[`clean`](_autosummary/nw.html.md#nw.ValidationReport.clean) for “no failures among the checks that ran”.

#### raise_if_failed()

Return self, or raise [`ValidationError`](_autosummary/nw.html.md#nw.ValidationError) — for a hard gate.

* **Return type:**
  [`ValidationReport`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport)

#### row(target=None)

This report as one row a host shows or gates on (nw#285): `ok` only
when every check RAN and passed; `failed`, and apart from it the two
ways not to run, which say nothing about the media: `could_not_run`
(skipped: a missing binary, an unreadable file) and `errored` (the
check raised); `reasons` for each, `remedies` from the failed
checks’ findings, and the [`summary()`](_autosummary/nw.html.md#nw.ValidationReport.summary). `target` names it (default:
the report’s own target).

```pycon
>>> ValidationReport("a.mp4", (CheckResult("x", skipped="no ffprobe"),)).row()["could_not_run"]
['x']
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### summary()

A few lines a human can read without unpacking the object.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### *class* nw.ValidationSettings(\*, profiles=<factory>, placements=<factory>)

Bases: `BaseModel`

What a host persists: named profiles, and which names each placement runs.

`profiles` maps a name to a list of check names; `placements` maps a
placement (the host’s string) to names, each a profile or a check. Empty,
the default: nothing runs anywhere (validation is never implicit).

```pycon
>>> ValidationSettings(placements={"before_publish": ["cheap"]}).placements
{'before_publish': ('cheap',)}
```

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.WorkItem(\*, mapping_key, parent_key=None, attributes=<factory>, scope_interval=None)

Bases: `BaseModel`

One unit of a fan-out — the PDG-shaped work item (nw#26).

`scope_interval` puts *time in the demand, not the graph* (Nuke’s
model): a pipeline that stores frame ranges in nodes must edit the graph
to change a range; one that stores them in the request does not. It is
an interval rather than a point because lacing’s `TimeInterval` admits
`start == end` as a valid point annotation — the point-demand case is
already representable, no second demand type needed.

#### *property* instance_id *: [UUID](https://docs.python.org/3/library/uuid.html#uuid.UUID)*

This item’s instance id is only defined *for a transform* — use
[`work_item_instance_id()`](_autosummary/nw.html.md#nw.work_item_instance_id). This property exists to raise a
helpful error instead of letting `item.instance_id` look like it
could mean something transform-free.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### nw.adopt_tenant_id(project, `*`, dry_run=False)

Pin a legacy project’s historical tenant into `project.json` (nw#112).

A project without a minted `tenant_id` is keyed on root + title (or the
song’s hash), so a folder removed and recreated by hand at the same path
and title would inherit the old Postgres graph. This writes the key the
project *currently resolves to* as its `tenant_id`: the tenant, and so
the data it already has, is unchanged, but the key stops depending on
root + title.

One-shot and idempotent, run by the host or a migration command (nw never
calls it): a project that already has a `tenant_id` is left alone.
Run it while the project is intact, since the song-hash form reads the
audio file. It only adds a key to `project.json`; it moves and deletes
no graph data.

Returns the adopted id, the already-minted one, or `None` when `project`
has no `project.json` or keeps its own keying (no `tenant_id`). Raises
`FileNotFoundError` when the song audio its tenant hashes is missing.
With `dry_run` nothing is written.

```pycon
>>> import tempfile, json, pathlib
>>> root = pathlib.Path(tempfile.mkdtemp())
>>> _ = (root / "project.json").write_text(json.dumps({"title": "t"}))
>>> adopt_tenant_id(root) == adopt_tenant_id(root)
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### nw.all_stale(project_root)

Every annotation that is currently stale, regardless of cause.

[`stale_verdicts_all()`](_autosummary/nw.html.md#nw.stale_verdicts_all) with the fresh verdicts dropped — the
snapshot counterpart of [`stale_after()`](_autosummary/nw.html.md#nw.stale_after), and the primitive a
freshness indicator or a “regenerate everything stale” verb should sit
on instead of re-deriving its own definition of the word.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]

### nw.annotations_at_tier(project_root, tier)

Return every annotation at the given tier across all of the project’s stores.

Useful for reelee views that lens on a single annotation kind:
`annotations_at_tier(root, "shot")` returns every shot annotation
regardless of which store it lives in (project graph vs. storyboard
vs. alignment).

Asks each store for the tier rather than deserializing every annotation
and filtering. `by_tier` is a real indexed query on all four lacing
backends and was called by nothing in nw; this walked the whole project
to answer a question about one tier. Measured on 2000 annotations with
200 at the tier: **33.5 ms → 3.9 ms**, and the gap widens with project
size because one is O(all rows) and the other O(matching).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]

### nw.apply_to_projects(roots, fn, `*`, parallel=False)

Apply `fn` to each project at `roots` and collect the results.

* **Parameters:**
  * **roots** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]) – Iterable of project roots. Each must point to an existing
    nw project.
  * **fn** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Project`](_autosummary/nw.project.html.md#nw.project.Project)], `T`]) – Callable taking a [`Project`](_autosummary/nw.html.md#nw.Project) and returning anything. Use this
    for per-project operations: parsing a script, estimating cost,
    rendering, gathering reports.
  * **parallel** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True, run `fn` in a thread pool. Useful when `fn`
    is I/O- or API-bound (e.g. a render). When False (default), runs
    sequentially in submission order — the safest semantics.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`T`]
* **Returns:**
  A list of `fn(project)` results in the same order as `roots`.

### Examples

```pycon
>>> # Estimate cost of all four sibling experiments without rendering:
>>> # totals = apply_to_projects(roots, lambda p: estimate_render_cost(p))
>>> # Apply the same script to all of them after a refactor:
>>> # apply_to_projects(roots, lambda p: parse_script(p))
```

### nw.as_project_storage(project)

The [`ProjectStorage`](_autosummary/nw.html.md#nw.ProjectStorage) for a path, a storage, or an `nw.Project`.

A path goes to the first registered resolver that recognises it, else to
[`FolderStorage`](_autosummary/nw.html.md#nw.FolderStorage).

* **Return type:**
  [`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage)

### nw.as_secrets(secrets)

Coerce a caller-supplied mapping to [`Secrets`](_autosummary/nw.html.md#nw.Secrets); empty → `None`.

The nw entry points — `nw.BaseTransform.execute()`,
[`nw.fan_out_execute()`](_autosummary/nw.html.md#nw.fan_out_execute), [`nw.jobs.enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) — run every incoming
`secrets` through this, so below *them* a Transform only ever sees the
redacting type. A Transform that **overrides** `execute` and is called
directly gets whatever the caller passed: an override that logs or
formats its `secrets` should `as_secrets` first (or the caller should
hand it a [`Secrets`](_autosummary/nw.html.md#nw.Secrets)), because a plain `dict` prints its values.

```pycon
>>> as_secrets(None) is None
True
>>> as_secrets({"fal": None}) is None
True
>>> as_secrets({"fal": "k"})
Secrets(<1 redacted: fal>)
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Secrets`](_autosummary/nw.secrets.html.md#nw.secrets.Secrets)]

### nw.backfill_traces(project_root, `*`, execute=False)

Bless a pre-trace project so the verifying-trace rule can read it (nw#58).

On a project whose annotations predate nw#24’s trace-writing, the
verifying-trace rule is a behavior change, not a wrapper: every derived
annotation reads stale (`no-trace`), and nothing heals them — regen
skips non-Transform-produced annotations, and body updates write no
trace. This writes, for each derived annotation with no trace, a trace
against its parents’ CURRENT content digests: blessing at-rest state as
fresh, which is exactly the old timestamp rule’s verdict for at-rest
data — semantics-preserving at the moment of migration.

**Report-only by default.** The first thing run against a real user’s
projects should be a read; pass `execute=True` to write. Idempotent
either way: an annotation that already has a usable trace is counted in
`already_traced` and never rewritten, so a partial run is simply
re-run rather than reasoned about. One caveat keeps “a read” honest at
the FILE level: stores are opened with `migrate=True`, so a store
stamped at an older lacing schema is upgraded ON OPEN even under the
default — run this only where the build that serves these stores is
already the new one (the D-vg-mcp-10 deploy ordering; a pre-migrated
file makes an old serving build refuse it).

**Not blessed, by design — the old rule’s own stale verdicts.** A parent
edited AFTER the annotation was derived is exactly the
pending-regeneration state the old timestamp rule reported stale;
blessing it would silently clear a real signal. Such annotations land in
`skipped` and stay no-trace-stale — same verdict, and a later regen
writes the true trace through the chokepoint. (Exact preservation in the
other direction is impossible — the trace rule recurses where the old
rule was one-hop — but that residual over-reports, the direction
[`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness) documents as the safe one.)

What is deliberately NOT blessed, each with a `skipped` entry naming
the annotation and the reason:

- a parent that no longer exists — that annotation is genuinely
  `upstream-missing`, and a fabricated trace would hide a real hole;
- a parent list carrying artifact refs (64-hex asset ids) — the
  annotation-tier trace cannot cover them (nw#55), and a trace over a
  subset of the parents reads as stale anyway (“upstream set is not
  exactly `was_derived_from`”), so writing one would be decoration;
- a parent whose body cannot be digested — broken data at the producer,
  same rule as `build_verifying_trace()`.

Parentless annotations are never stale by contract, so they are counted
(`parentless`) and need nothing.

Returns one project’s report — callers migrating a tree of projects loop
and get per-project summaries for free:
`{"project", "stores_found", "examined", "backfilled", "already_traced",
"traced_unusable", "parentless",
"skipped": [{"annotation_id", "reason"}, ...], "executed"}`.
`backfilled` is the count of traces written when `execute=True`, and
of traces that WOULD be written otherwise; `executed` says which
reading applies. Read `stores_found` before trusting zeros: a typo’d
or empty root reports all-zero COUNTS, and `stores_found == 0` is what
distinguishes “nothing to migrate” from “not a project here”.
`traced_unusable` counts annotations whose existing trace the
freshness rule cannot use (foreign digest scheme, mismatched upstream
set) — permanently stale, deliberately not overwritten here; expect it
to be zero on genuine pre-trace projects. A broken project (corrupt
store, unreadable `project.json`) RAISES rather than reporting —
catch per root in a tree loop so one damaged project is recorded, not
silently averaged away.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.caller_projects_dir(caller)

The directory the host keeps `caller`’s placed projects in, or `None` when
no host registered a locator ([`register_caller_projects_dir()`](_autosummary/nw.html.md#nw.register_caller_projects_dir)) or the
locator has none for this caller.

A guest genre’s tool opens `caller_projects_dir(caller) / <project_id>` only after
checking the folder is a direct child of it and a project of ITS genre; the
caller scoping is the host’s, inherited because the locator is per caller.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### nw.can_place_genre_project(slug)

True iff `slug`’s registered factory accepts host **placement**.

The question a host asks *before* offering “create a project of this genre here”:
a genre whose factory predates `PLACEMENT_ARG` can still be created, but
only in its own app’s workspace — where the host cannot address it. False for an
unregistered genre.

```pycon
>>> def _old(caller, project_id, *, title, template, params):
...     return {"project": None}
>>> def _new(caller, project_id, *, title, template, params, projects_dir=None):
...     return {"project": None}
>>> _ = register_genre_project_factory("_place_old", _old)
>>> _ = register_genre_project_factory("_place_new", _new)
>>> can_place_genre_project("_place_old"), can_place_genre_project("_place_new")
(False, True)
>>> can_place_genre_project("_place_nope")
False
>>> del genre_project_factories["_place_old"]
>>> del genre_project_factories["_place_new"]
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.checked_validation_settings(raw, `*`, placements=None)

`raw` (anything `select()` takes) as a [`ValidationSettings`](_autosummary/nw.html.md#nw.ValidationSettings)
whose every name is a check or a profile, no profile named like a check (it
would silently win), and every placement one of `placements`, when given.
Raises a plain `ValueError` with a readable message otherwise, on write
rather than at the next run.

* **Return type:**
  [`ValidationSettings`](_autosummary/nw.validation.html.md#nw.validation.ValidationSettings)

### nw.clone_project(src_root, dst_root, `*`, preserve=('song', 'lyrics', 'characters'), reset=('script', 'shots', 'output', '.nw'), title=None, force=False)

Clone an nw project to a new root.

* **Parameters:**
  * **src_root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to an existing nw project (must contain `project.json`).
  * **dst_root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Destination path. Must not exist (or pass `force=True` to
    overwrite). Never `src_root` itself nor a folder that holds
    it or something a link inside it leads to; a link to an earlier
    clone is fine, except in a `preserve` subtree. Inside
    `src_root`, only an nw project (an earlier clone) or an empty
    folder outside of the project’s own subtrees is overwritten.
    Never inside a folder that is copied, by way of a link either.
    When the links lead to too many folders to check, only a new
    `dst_root` is accepted.
  * **preserve** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Subtrees of `src_root` to copy verbatim into `dst_root`.
    Default: `("song", "lyrics", "characters")`.
  * **reset** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Subtrees of `dst_root` to (re)create as empty after copying.
    Default: `("script", "shots", "output", ".nw")`.
  * **title** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – New title for the cloned project. Defaults to `dst_root`’s
    folder name.
  * **force** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True, overwrite an existing `dst_root` (refuses by default
    to avoid clobbering work).
* **Return type:**
  [`ProjectSummary`](_autosummary/nw.schema.html.md#nw.schema.ProjectSummary)
* **Returns:**
  [`ProjectSummary`](_autosummary/nw.html.md#nw.ProjectSummary) of the cloned project.

### nw.collect_orphan_traces(project_root)

Drop verifying traces whose target annotation no longer exists.

The backstop for deletion paths that do not (or cannot) go through
`remove_annotations_with_traces()` — a direct `store.remove`, an
external tool, history from before deletions collected traces (nw#36).
Walks every store under the project; a trace is an orphan when its
`for_annotation_id` resolves in **none** of them. Idempotent, and safe
to run as routine maintenance: an orphaned trace is never consulted by
[`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness), so removing it changes no freshness answer.

A trace whose body cannot be read (not a dict, unparseable target id) is
left in place: it may be an orphan, but deleting what we cannot identify
is worse than carrying it.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)]
* **Returns:**
  The ids of the trace annotations removed, in store order.

### nw.compose_report(project, `*`, freeze_sample_fps=4.0, duration_tolerance_s=0.1)

Per-shot reports + final-compose inspection in one call.

* **Return type:**
  [`ComposeReport`](_autosummary/nw.inspect.html.md#nw.inspect.ComposeReport)

### nw.cost_records(plan)

The JSON-able per-call cost rows nw persists in a decision payload.

A serialized call cannot be re-quoted from `application` and
`arguments` alone — the quantity hints that priced it are estimator-only
and never reach the wire arguments. Carrying `cost_basis` alongside the
frozen figure is what makes the row re-quotable later by
[`quote_from_cost_records()`](_autosummary/nw.html.md#nw.quote_from_cost_records).

`cost_basis` is omitted when unset, exactly as falaw omits it, so a row
written by a caller that records no basis is byte-identical to what nw
wrote before nw#74.

```pycon
>>> from falaw import CallPlan, Plan
>>> call = CallPlan(tool="t", application="a", arguments={},
...                 output_kind="video", estimated_cost_usd=1.0)
>>> sorted(cost_records(Plan(calls=(call,)))[0])
['application', 'cache_status', 'estimated_cost_usd', 'tool']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### nw.create_genre_project(genre, caller, project_id, `*`, title=None, template=None, projects_dir=None)

Create + seed a new project for a PLUGGED-IN `genre` in `caller`’s space.

The *create*-counterpart to [`resolve_genre()`](_autosummary/nw.html.md#nw.resolve_genre) (params) + [`initialize_genre()`](_autosummary/nw.html.md#nw.initialize_genre)
(seed): resolve → the genre’s factory (create in the caller’s space) → initialize.
**All-or-nothing** — if seeding fails the just-created project is rolled back (its
folder removed) and the error re-raised. Returns the factory’s JSON-able info (minus
the live `project`) plus the resolved `{genre, template, params}` envelope, so the
caller can immediately address the new project (e.g. by `project_id`). The same
envelope is **persisted on the project** by the initialize step (nw#32) — under the
all-or-nothing guarantee, since a failure there rolls the whole create back — so the
association survives this call returning; read it back via
[`nw.Project.resolved_genre()`](_autosummary/nw.html.md#nw.Project.resolved_genre).

`projects_dir` is the **placement**: the directory to create the project folder
in, so a host that will *serve* the project can put it where its own resolver
looks. `None` (the default) leaves placement to the genre’s app, which is the
pre-placement behaviour. Ask [`can_place_genre_project()`](_autosummary/nw.html.md#nw.can_place_genre_project) first, or handle the
`TypeError` a pre-placement factory raises here — the request is refused \*\*before
any filesystem effect\*\*, never quietly satisfied somewhere else.

Raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) on an unknown genre/template, or a genre with no registered
factory (a host’s own genre is created by the host, not via this path);
[`TypeError`](https://docs.python.org/3/builtins/exceptions.html#TypeError) when `projects_dir` is given for a factory that does not accept
it; [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) (after rolling the create back) when a factory accepted a
placement and did not honour it.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.current_quote(plan, \*, pricers={'llm_rates': Pricer(quote=<function \_quote_from_llm_rates>, table='falaw/data/llm_rates.json', version=<functools._lru_cache_wrapper object>), 'model_catalogue': Pricer(quote = <function \_quote_from_catalogue>, table='falaw/data/models.json', version=<functools._lru_cache_wrapper object>)})

Re-quote `plan` at today’s rates and report the result honestly.

Pure data — `falaw.reprice_plan()` reads the committed rate tables and
does arithmetic. No network, no billing API, no cache peek, so this is
safe to call anywhere a `plan()` is (nw invariant #1).

* **Parameters:**
  * **plan** (`Plan`) – The plan to re-quote — typically one just rebuilt from a stored
    payload with [`plan_from_cost_records()`](_autosummary/nw.html.md#nw.plan_from_cost_records).
  * **pricers** ([`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), `Pricer`]) – Pricing rules by `falaw.CostBasis.pricer`. The seam for
    a caller with reconciled numbers of their own; see
    `falaw.reprice.Pricer`.
* **Return type:**
  [`PlanQuote`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote)

```pycon
>>> from falaw import Plan
>>> current_quote(Plan(calls=())).status
'unchanged'
```

### nw.derived_from(project_root, annotation_id)

Return the annotations this one was directly derived from.

Walks `provenance.was_derived_from` *one hop only* across all of the
project’s stores.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]

### nw.descendants_of(project_root, ancestor_id)

Return every annotation whose provenance chain leads back to `ancestor_id`.

Walks `provenance.was_derived_from` *transitively* across all of the
project’s lacing stores. This is the operation reelee’s freshness
analysis is built on (system overview §7): when a node changes, every
annotation in the closure of this set is “downstream of the change.”

Deterministic order: (generation time, id) — the same public ordering
contract as [`nw.freshness.stale_verdicts()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts). The closure used to be
returned in set-iteration (hash-derived) order, which leaked into every
consumer’s output (nw#39).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]

### nw.describe_genre(slug)

One genre’s catalog entry (raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) if the slug is unknown).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.execute_render(prep, plan, `*`, on_event=None, use_cache=True, project=None)

Execute a Plan, materialize the result as `shot_dir/output.mp4`.

Refuses to execute a plan-only Plan (one whose arguments still contain
`<plan-only:...>` placeholders) — those exist so the planner can show
cost without any uploads. For the real run, call [`prepare_shot()`](_autosummary/nw.html.md#nw.prepare_shot) with
`upload=True` and [`plan_render_shot()`](_autosummary/nw.html.md#nw.plan_render_shot) again.

* **Parameters:**
  * **prep** ([`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation)) – The [`ShotPreparation`](_autosummary/nw.html.md#nw.ShotPreparation) the Plan was built for.
  * **plan** (`Plan`) – A `falaw.Plan` (typically from [`plan_render_shot()`](_autosummary/nw.html.md#nw.plan_render_shot)).
  * **on_event** – Optional event subscriber forwarded to the falaw call layer.
  * **use_cache** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default), routes via `cached_call_fal` so
    cache hits skip the network.
  * **project** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Project`](_autosummary/nw.project.html.md#nw.project.Project)]) – Optional [`Project`](_autosummary/nw.html.md#nw.Project). When given, a render-decision
    annotation is appended to the project graph after execution
    with `was_derived_from = (shot_annotation_id,)`, so reelee’s
    freshness queries (`descendants_of` / `stale_after`) walk
    from the shot to its render output.
* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)
* **Returns:**
  Path to `shot_dir/output.mp4` (trimmed/padded to `prep.duration_s`).

### nw.fan_out_execute(transform, project, fan_out, `*`, use_cache=True, force=False, on_failure='isolate', secrets=None)

Execute a planned fan-out, one ordinary `transform.execute` per unit.

`on_failure` governs **both levels symmetrically**:

- within a unit, it is passed to the Transform’s `execute` (when the
  implementation accepts it — a pre-nw#25 override runs with its own
  halt-like behaviour inside the unit; cross-unit isolation still
  applies);
- across units, `"isolate"` (the default — it is the point of a
  fan-out) runs every unit and reports per-unit outcomes, while
  `"halt"` stops *submitting* units after the first raising unit and
  marks the rest `blocked`.

A unit whose `execute` **returns** is never a halt trigger, even when
its result is partial — the Transform already decided those failures
were survivable; only a raising unit halts.

Two protocol-violation shapes degrade rather than crash, deliberately:
an `execute` that rejects `use_cache`/`force` (or returns a
non-`TransformResult`) shows up as per-unit `failed` rows carrying
the `TypeError`/`AttributeError` — N identical rows for one
programming error reads worse than one loud raise, but the alternative
discards the run record for units that already spent. And a `**kwargs`
override that accepts-but-ignores `on_failure` runs its internal
default within the unit — undetectable by signature inspection in
principle; cross-unit policy is still honoured.

`use_cache` / `force` are forwarded per unit and mean what they mean
on [`Transform.execute()`](_autosummary/nw.html.md#nw.Transform.execute): `force` skips the cache **read** and keeps
the **write**, so re-forcing a 200-unit fan-out does not orphan 200 paid
results (nw#72). `use_cache=False, force=True` raises
`CacheModeConflict` **before the first unit runs**:
it is a contradiction decidable from the arguments alone, so it does not
get the degradation above — filing one programming error as N identical
failed rows is only the lesser evil for the shapes that cannot be checked
up front.

`secrets` — the caller’s per-call credentials ([`nw.Secrets`](_autosummary/nw.html.md#nw.Secrets);
any mapping is coerced) — reaches each unit two ways, so no registered
Transform can silently bill the server’s key. It is **passed** to
`execute` when the implementation declares the keyword (the same
accepts-it-or-not seam as `on_failure` and `unit_instance_id`), and it
is **bound** around every unit regardless — a `"fal"` secret is the fal
credential for the call ([`nw.secrets.using_secrets()`](_autosummary/nw.secrets.html.md#nw.secrets.using_secrets)) even for an
override that predates the seam. It reaches nothing else: not the units,
not the run record ([`FanOutResult.to_record()`](_autosummary/nw.html.md#nw.FanOutResult.to_record); a failing unit’s
`reason` is redacted), not a log line.

Units run inside one [`nw.freshness.freshness_pass()`](_autosummary/nw.freshness.html.md#nw.freshness.freshness_pass), so a Transform
that declares `reuse_fresh_outputs` walks freshness once for the whole
fan-out, not once per unit, until a unit writes (nw#209).

Units run **sequentially**. Concurrency *within* a unit is falaw’s
(`execute_plan_isolated` bounds it); concurrency *across* units is the
deferred-scheduler work nw#26 explicitly scopes out, and nothing here
forecloses it — units are planned independently and the result is
order-aligned, not order-dependent.

* **Return type:**
  [`FanOutResult`](_autosummary/nw.html.md#nw.FanOutResult)

### nw.fan_out_plan(transform, project, items, `*`, inputs_for, params=None)

Plan one Transform across `items` — each unit an ordinary `plan()` call.

`inputs_for` maps a work item to the [`TransformInputs`](_autosummary/nw.html.md#nw.TransformInputs)
its unit consumes; the item’s `attributes` carry any per-unit data it
needs to build them. No billable calls; pure data out.

Duplicate `mapping_key`s are refused: two units sharing a key share
an instance id, which destroys exactly the per-instance identity the key
exists to provide (retry, cost attribution, regenerate-just-this-one all
become ambiguous).

`stamp_transform_identity` is applied to each unit plan \*\*here, at plan
time\*\* — its own docstring asks orchestrators that hash or persist plans
before execution to do so, and a fan-out’s run record is such a
persistence. Idempotent, so `BaseTransform.execute()` re-stamping at
execute time changes nothing.

* **Return type:**
  [`FanOutPlan`](_autosummary/nw.html.md#nw.FanOutPlan)

### nw.format_ref(n)

The one spelling we print. Input is permissive; output never varies.

```pycon
>>> format_ref(1), format_ref(42)
('cut 1', 'cut 42')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.fresh_equivalents(project_root, annotations, \*, value_of=<function body_value>, reference_of=<function reference_value>)

For each of `annotations`, the existing node it would only duplicate.

Returns one entry per input, in order: the stored annotation equivalent to
it, or `None` when there is none (write it). An existing node `E` is
equivalent to a new annotation `A` when **all** of these hold:

- same `tier`, same `body_schema_uri` and the same `reference`
  (where it sits — `reference_of`, by default `reference_value()`,
  the JSON-compared reference). Stricter than braidio’s original rule,
  deliberately: two outputs at different places are different nodes even
  when every other field agrees, and a missed reuse only costs a write.
  A host whose references carry no place, only a per-node token, passes
  `reference_of=lambda a: None` so the reference is not compared
  (nw#218);
- the same producer, `provenance.was_generated_by`
  (`transform:<name>@<impl_version>`): another Transform’s node is not
  this one’s output, and after an `impl_version` bump the old
  version’s node must not keep coming back — freshness does not see a
  changed Transform (this module’s docstring), so the key has to;
- the same **annotation** parents (`annotation_parent_ids()`, as a
  set). Artifact parents (nw#55) are ignored: a node written before the
  declaration has none, and comparing them would refuse to reuse every
  such node. Freshness loses nothing by it — a declared asset id is read
  off a parent’s body, so replacing the artifact changes that parent’s
  value, which the walk below refuses;
- `value_of(E) == value_of(A)` — by default the whole body,
  JSON-normalised (`body_value()`). Generic on purpose: after a falaw
  cache hit the completed body *is* the earlier node’s body, while a
  genuinely new render carries a different artifact id and so is never
  equivalent. A caller comparing a *planned* value before execution
  (braidio’s `planned_value`, which drops output keys) passes its own;
- `E` is **verified fresh** by this module’s walk, with the same
  classification [`stale_verdicts_all()`](_autosummary/nw.html.md#nw.stale_verdicts_all) gives it. Ids are not enough:
  a parent rewritten in place keeps its id, so a node derived from its
  old value has “the same parents” and is exactly the node that must not
  be reused (braidio#51). Unverifiable means stale here too: a node whose
  verifying trace is gone is never reused. A parentless `E` is never
  stale (the snapshot’s own rule), so it counts as fresh;
- `E.id != A.id`.

When several stored nodes qualify, the most recently generated one wins.

Only **stored** nodes are candidates. Two equivalent annotations in the
same call are matched against the graph, not against each other, so a
caller that writes the `None` entries writes both; a later call then
returns the newest of the two for each, so the result can name one node
twice.

**No lock** spans this read and the caller’s write: two executes racing
on the same outputs both find nothing and both write — exactly what
happened without reuse, and nothing worse.

**Cost.** The cheap filter runs first: one indexed `by_tier` read per
distinct tier, each stored node’s key computed once. The freshness walk
runs **at most once per call**, over the candidates that survived it, and
**not at all** when none did — so a first run, or a run whose outputs are
all new, pays nothing for this. Pass every annotation of one write batch
in a single call to share the walk. Inside a [`freshness_pass()`](_autosummary/nw.html.md#nw.freshness_pass), the
tier reads and the walk are shared **across calls** too, until the next
write. Read-only: nothing is written.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[`Annotation`], [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.fresh_ids(project_root)

The ids of every annotation in the project the snapshot walk verifies
fresh (parentless ones included: they are never stale) — nw#222.

Inside a [`freshness_pass()`](_autosummary/nw.html.md#nw.freshness_pass), answered from the pass’s held walk,
taking it when none is held yet, so a host choosing among candidates
(“the current episode”, “the freshest take”) shares the one walk its
[`fresh_equivalents()`](_autosummary/nw.html.md#nw.fresh_equivalents) lookups use, and a write drops both. Outside a
pass, one walk per call. The set is shared within the pass: do not rely on
mutating it (it is a `frozenset`).

Parentless rows are in it too (imports, and nw’s sidecars: verifying
traces, unproduced-output records, the genre envelope), since nothing can
make them stale: use it for membership (“is this candidate fresh?”), not
as an inventory of fresh outputs.

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)]

### nw.freshness_pass()

Share one freshness walk across many [`fresh_equivalents()`](_autosummary/nw.html.md#nw.fresh_equivalents) lookups.

While the pass is open, each project’s tier reads and its freshness walk
are taken once, on the first lookup that needs them, and reused by every
later lookup — until a write drops them. Opening a pass reads and walks
nothing, so it costs nothing to a run that never looks anything up.
`fan_out_execute()` opens one around its units,
which is what turns a K-unit re-run with `reuse_fresh_outputs` from K
walks into one (nw#209). Nested passes share the outermost one.

**Why a held walk stays valid** (braidio#171’s rule): a node’s freshness
is a function of its own parents, so *adding* a node changes no other
node’s verdict. What can change one is a write to an existing node, a
deletion, or a trace written later. So the held state is dropped by
nw’s write paths themselves, not by callers reporting their outputs — no
caller can forget to:

- every write-open of [`ProjectGraph`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph) (`add_annotation`
  and every entity upsert, `remove_annotation`, `backfill_traces`,
  a genre spec’s entity sync). Unproduced-output records (nw#44) do not:
  they are parentless sidecars no node derives from, at a tier no lookup
  reads;
- [`remove_annotations_with_traces()`](_autosummary/nw.graph.html.md#nw.graph.remove_annotations_with_traces) (also a storyboard
  re-save);
- [`nw.rewrite_values()`](_autosummary/nw.html.md#nw.rewrite_values).

[`collect_orphan_traces()`](_autosummary/nw.graph.html.md#nw.graph.collect_orphan_traces) does not: an orphan trace is
never consulted, so removing one changes no answer.

Not seen: a write that bypasses nw’s writers (a raw `store.add` /
`store.remove` on an opened store) or another process. Either can make
a held answer stale for the rest of the pass — the window that, without
a pass, is the one between a lookup and its write. A Transform that
writes behind nw’s back should not declare `reuse_fresh_outputs`.

State is per context (a [`contextvars`](https://docs.python.org/3/library/contextvars.html#module-contextvars) variable) and keyed by the
**resolved project root**: two projects in one pass never share it, two
storages over one root do, and a thread that did not inherit the context
sees no pass. Invalidation is not per context: a write in *any* thread
moves a process-wide write epoch, and a held walk older than the epoch
is discarded on its next use — so a request thread editing a shot while
a fan-out runs on a worker drops that fan-out’s walk too. It over-drops
(a write to one project drops every project’s held walk), which is safe.

Held answers are **shared objects**: the annotations a lookup returns
inside a pass may be the same instances later lookups return. Do not
mutate them.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

### nw.genre_catalog()

Every registered genre as a JSON-able catalog entry (sorted by slug).

This is the generic, app-agnostic catalog an HTTP route / MCP tool serves; see
[`Genre.to_dict()`](_autosummary/nw.html.md#nw.Genre.to_dict) for the entry shape.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### nw.genre_limits(genre_slug)

The limits registered for `genre_slug` (`{}` if none); a copy.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.genre_op(genre_slug, name)

The op `name` of `genre_slug`; [`UnknownGenreOpError`](_autosummary/nw.html.md#nw.UnknownGenreOpError) naming the known.

* **Return type:**
  [`GenreOp`](_autosummary/nw.html.md#nw.GenreOp)

### nw.genre_ops(genre_slug)

The ops registered for `genre_slug`, in registration order (`()` if none).

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### nw.genre_ops_catalogue(genre_slug)

The pure-JSON catalogue of `genre_slug`’s ops (`[]` for a genre with none).

One dict per op — `name`, `title`, `description`, `effect`, `runs`,
`params_schema`, `host_params`, `max_upload_bytes`, `spends` — the shape a
host exports to a frontend’s codegen or an MCP
tool builder.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### nw.genre_status_of(project, `*`, max_bytes=65536, refuse_root=True)

`project.genre_status()` made safe to serve: a JSON dict, or `None`.

`None` when the project has no hook, the hook returns `None`, raises
(logged, never propagated: a broken genre must not take a generic status
down), or returns something that is not a JSON object (NaN/inf, non-string
keys coerced aside, circular, over `max_bytes` serialized). What comes back
is the *deserialized* JSON, so the caller gets exactly what was checked, not
the hook’s live object.

`refuse_root` is a best-effort guard for the contract’s “no absolute paths”:
any string naming the project root (or its resolved form) is refused. It is
not a path detector; the contract is still the hook author’s to keep.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### nw.get_genre(slug)

Look up a genre by slug; raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) with the known slugs.

The message reaches end users (a connector relays it), so it names the genres and
nothing about Python; an app registers one with [`register_genre()`](_autosummary/nw.html.md#nw.register_genre).

* **Return type:**
  [`Genre`](_autosummary/nw.html.md#nw.Genre)

### nw.get_strategy(name)

Look up a strategy by name; raises if unknown.

* **Return type:**
  [`Strategy`](_autosummary/nw.renderers.html.md#nw.renderers.Strategy)

### nw.get_transform(name)

Look up a Transform instance by name; raises with the known names.

* **Return type:**
  [`Transform`](_autosummary/nw.html.md#nw.Transform)

### nw.has_genre_project_factory(slug)

True iff a plugged-in project factory is registered for `slug`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.initialize_genre(genre, project, `*`, template=None, params=None)

Seed a freshly-created `project` for `genre` (+ optional `template`).

The side-effecting apply-counterpart to [`resolve_genre()`](_autosummary/nw.html.md#nw.resolve_genre). Dispatches to
the genre’s registered initializer ([`register_genre_initializer()`](_autosummary/nw.html.md#nw.register_genre_initializer)) when
one exists; **when none is registered this is a no-op** — the correct default
for a genre that seeds nothing on create (e.g. one whose preset is applied at
render time).

`params` is the resolved creation params (from [`resolve_genre()`](_autosummary/nw.html.md#nw.resolve_genre)); when
`None` it is resolved from the genre’s `template`/`defaults` here, so
`initialize_genre(genre, project)` seeds a project in the genre’s defaults in
one call. Raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) on an unknown genre or — **uniformly** — an
unknown `template` slug (matching [`resolve_genre()`](_autosummary/nw.html.md#nw.resolve_genre)).

**The envelope is persisted** (nw#32): after the initializer succeeds (or
no-ops), the resolved `{genre, template, params}` is recorded on the
project’s graph — so “what genre is this project?” stays answerable after
this call returns, on the host-creates path exactly as on
[`create_genre_project()`](_autosummary/nw.html.md#nw.create_genre_project)’s. Written *after* the seed on purpose: a
recorded envelope certifies a completed initialization, never a failed
one. A `project` stand-in without a `graph` (a test double, a
factory that returns no live project) skips the recording; read it back
via [`nw.Project.resolved_genre()`](_autosummary/nw.html.md#nw.Project.resolved_genre).

```pycon
>>> _ = register_genre(Genre(slug="_noinit_demo", title="Demo"))
>>> initialize_genre("_noinit_demo", object())  # no initializer -> no seed
>>> del genres["_noinit_demo"]
```

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.is_migrated(project_root)

True iff this project has been migrated to the lacing graph.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.is_project(project)

Whether `project` (a path, a storage, or an `nw.Project`) holds an nw
project, without naming nw’s marker document (nw#217).

A path is resolved like every other surface resolves one
([`as_project_storage()`](_autosummary/nw.html.md#nw.as_project_storage)), so a genre’s own layout is respected. Cheap,
and never writes: a missing folder is simply not a project.

```pycon
>>> import tempfile
>>> with tempfile.TemporaryDirectory() as d:
...     before = is_project(d)
...     FolderStorage(d).docs[PROJECT_FILE_NAME] = {"title": "t"}
...     before, is_project(d)
(False, True)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.is_rewritten(project, marker)

Whether the rewrite named `marker` has completed on this project.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.iter_all_annotations(project_root)

Walk every annotation in every store under a project (any backend).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[`Annotation`]

### nw.list_genres()

Return all registered genre slugs (sorted).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### nw.list_strategies()

Return all registered strategy names (sorted).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### nw.list_transforms()

Return all registered Transform names (sorted).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### nw.mark_rewritten(project, marker)

Record `marker` as done without scanning: for a project created already
in today’s vocabulary, so opening it never pays for the scan.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.menu(`*`, cost=None)

Every registered check, name-ordered — what a user chooses from.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Check`](_autosummary/nw.validation.html.md#nw.validation.Check), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.migrate_to_graph(project_root, `*`, backup=True, was_attributed_to='agent:nw.migrate')

Migrate `project_root`’s project.json into the lacing graph.

Idempotent: returns `{"already_migrated": 1, ...}` with zero writes if
the sentinel exists. Otherwise reads `project.json`, writes equivalent
annotations into `project.annot.sqlite`, drops the migrated arrays from
`project.json`, and writes the sentinel.

* **Parameters:**
  * **project_root** ([`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to a project root.
  * **backup** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default), copy the original `project.json` to
    `.nw/project.json.pre-graph.bak` before trimming.
  * **was_attributed_to** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Provenance for the migrator. Defaults to
    `"agent:nw.migrate"`; pass `"user:<handle>"` from a CLI.
* **Returns:**
  ```
  ``
  ```

  {“sections”: N, “shots”: N, “characters”: N, “environments”: N,
  : ”decisions”: N}\`\`.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

### nw.open_project_stores(project_root)

Yield an iterator of open stores, one per scope, honouring the backend.

The backend-aware replacement for `for p in all_project_stores(...):
SqliteStore(p)`. Under SQLite it visits each existing per-scope file;
under Postgres it visits each scope’s tenant in the shared DB. Use it for
both reads (walk `.all()`) and writes (`.remove` / `.add`).

Each store is closed before the next opens, so consume each store’s
annotations before advancing.

`project_root` may also be a [`nw.storage.ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage) (or a
path one of its registered resolvers recognises), in which case its own
scopes are walked.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[`IntervalAnnotationStore`]]

### nw.own_inputs_current(project_root, ids)

Of `ids`, those whose own recorded inputs still match the current ones.

One step, where [`stale_verdicts_all()`](_autosummary/nw.html.md#nw.stale_verdicts_all) follows the whole chain: a parent
that is itself out of date does not count against the row, only one whose
value differs from what the row recorded, or that is gone. (An artifact
parent’s id is the digest of its content, so it never differs, and it is not
looked up.) Left out of the answer: a row that cannot be verified (no trace,
an unknown time), one with no parents, and an id the project does not have.
Rows of a provenance cycle, which [`stale_verdicts_all()`](_autosummary/nw.html.md#nw.stale_verdicts_all) calls stale, can
be in it.

For a caller that is bringing stale rows up to date and had to leave one
of them as it is. Everything below that row stays `upstream-stale`, though
nothing recorded has changed for it, and making it again may be paid for.

It knows only what was **recorded**: a producer that also reads something it
does not list in `was_derived_from` may well write another value.

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)]

### nw.parse_ref(text)

The ordinal in a spoken reference, or `None` if it isn’t one.

`None` is the signal to fall through to treating the input as a raw
artifact id — which is why this never raises: “not an ordinal” is an
ordinary, expected answer, not an error.

```pycon
>>> parse_ref("cut 4"), parse_ref("CUT4"), parse_ref(" cut - 4 ")
(4, 4, 4)
>>> parse_ref("#11"), parse_ref("11")
(11, 11)
>>> parse_ref("b02fc05417ea") is None, parse_ref("") is None
(True, True)
```

Zero and negatives are not references — deliverables are numbered from 1, so
accepting `cut 0` would resolve to a neighbour under a naive index:

```pycon
>>> parse_ref("cut 0") is None
True
```

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.plan_checks(selection)

Order the selection into waves that may each run concurrently.

Every check in a wave has all its requirements satisfied by earlier waves,
so the waves are the schedule: run each in turn, in parallel within it.
A check that is not `parallel_safe` gets a wave to itself.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – on a dependency cycle, or a requirement that is not
      registered — both at plan time, before anything has been spent.
* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Check`](_autosummary/nw.validation.html.md#nw.validation.Check), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)], [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### Examples

```pycon
>>> plan_checks(())
()
```

### nw.plan_from_cost_records(records)

Rebuild a re-quotable `falaw.Plan` from [`cost_records()`](_autosummary/nw.html.md#nw.cost_records) rows.

The result is a **pricing** plan, not an executable one: `arguments` is
empty and `output_kind` is a placeholder, because a stored cost row does
not carry the wire payload and re-pricing does not read it. Never hand one
of these to `falaw.execute_plan()` — build a fresh plan for that.

Rows missing `cost_basis` come back basis-free, which is exactly what
makes them re-price as `"no_basis"` (unknown) rather than as their
frozen number.

* **Return type:**
  `Plan`

### nw.plan_render_shot(prep, `*`, quality='balanced', model_overrides=None)

Build a `falaw.Plan` for rendering a prepared shot.

Dispatches on `prep.shot.render_strategy` via [`nw.renderers`](_autosummary/nw.renderers.html.md#module-nw.renderers).

* **Parameters:**
  * **prep** ([`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation)) – A [`ShotPreparation`](_autosummary/nw.html.md#nw.ShotPreparation) from [`prepare_shot()`](_autosummary/nw.html.md#nw.prepare_shot).
  * **quality** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Default quality tier passed to the strategy.
  * **model_overrides** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Optional mapping of strategy-step → model_id, e.g.
    `{"avatar": "fal-ai/bytedance/omnihuman/v1.5"}` to bypass the
    default avatar model. The keys understood by each strategy are
    documented on the strategy itself.
* **Return type:**
  `Plan`
* **Returns:**
  A `falaw.Plan`. Caller can inspect `plan.total_cost_usd` and
  decide whether to run it with [`execute_render()`](_autosummary/nw.html.md#nw.execute_render), which refuses a plan
  that lacks the links of an `upload=False` preparation.

### nw.prepare_shot(project, shot_id, `*`, upload=True)

Resolve all local inputs for rendering a shot.

No billable fal calls. When `upload=True` (the default), local files
are uploaded to fal-storage so the planner can build a Plan with stable
URLs (uploads are free; the cache key derived from those URLs is honest).
When `upload=False` (e.g. for tests or dry-run reporting), the URL
fields are left empty.

Idempotent in spirit but not byte-stable: fal-storage URLs include
expiring signatures, so two `prepare_shot` calls on the same project
produce different URLs. The local file paths are byte-stable.

* **Parameters:**
  * **project** ([`Project`](_autosummary/nw.project.html.md#nw.project.Project)) – An [`nw.Project`](_autosummary/nw.html.md#nw.Project) instance.
  * **shot_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The shot’s id, as in `project.read_spec().shots[*].id`.
  * **upload** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default), upload local files to fal-storage and
    populate the `*_url` fields. When False, only the local paths
    are populated.
* **Return type:**
  [`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation)
* **Returns:**
  A [`ShotPreparation`](_autosummary/nw.html.md#nw.ShotPreparation) with local paths (and URLs if `upload`)
  ready to plan.

### nw.project_genre(project, `*`, fallback=None)

The `{genre, template, params}` envelope `project` was created as,
read **without opening its graph** (nw#223); `None` when it has none.

`project` is a path, a storage or an `nw.Project`. Reads the mirror
[`nw.graph.ProjectGraph.set_genre_envelope()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.set_genre_envelope) writes beside the graph,
so a host classifying N projects in a listing pays N small document reads,
not N graph opens (any of which can fail on a locked or corrupt graph).
[`nw.Project.resolved_genre()`](_autosummary/nw.html.md#nw.Project.resolved_genre) stays the authoritative read, and
backfills the mirror for a project whose envelope predates it; until then
such a project reads `None` here. An unreadable or malformed mirror also
reads `None`, never raises.

`fallback="graph"` (nw#280) adds a **read-only** second try for an
envelope that predates the mirror: the graph is opened with the read-only
opener (never creating or writing anything, and \*\*never backfilling the
mirror\*\*, so a listing stays a pure read) and an unreadable or absent graph
still reads `None`. The default, `None`, never opens a graph.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### nw.quote_from_cost_records(records, \*, pricers={'llm_rates': Pricer(quote=<function \_quote_from_llm_rates>, table='falaw/data/llm_rates.json', version=<functools._lru_cache_wrapper object>), 'model_catalogue': Pricer(quote = <function \_quote_from_catalogue>, table='falaw/data/models.json', version=<functools._lru_cache_wrapper object>)})

Today’s price for the calls stored in a decision payload.

The read-back half of [`cost_records()`](_autosummary/nw.html.md#nw.cost_records). `None` or a non-sequence
(a payload that recorded no calls at all) yields an empty plan’s quote —
`total_usd == 0.0`, `status == "unchanged"` — because “no calls” is a
known zero, not an unknown.

* **Return type:**
  [`PlanQuote`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote)

### nw.quote_render_decision(payload, \*, pricers={'llm_rates': Pricer(quote=<function \_quote_from_llm_rates>, table='falaw/data/llm_rates.json', version=<functools._lru_cache_wrapper object>), 'model_catalogue': Pricer(quote = <function \_quote_from_catalogue>, table='falaw/data/models.json', version=<functools._lru_cache_wrapper object>)})

Today’s price for a `render_shot` decision payload.

The counterpart to what `nw.workflow._record_render_decision()` wrote.
Read this — never `payload["total_estimated_cost_usd"]` — whenever a
stored render cost is about to be shown or gated on as a *current* figure.

A payload written before nw#74 carries no per-call basis, so it re-quotes
as `"unknown"` with `total_usd` `None`. That is the point: nobody
can say what it costs today, and saying so is better than repeating a
number that has since moved.

The stored `total_estimated_cost_usd` is the payload’s own headline, so
it — not the calls’ sum — is reported as [`PlanQuote.as_of_total_usd`](_autosummary/nw.html.md#nw.PlanQuote.as_of_total_usd).
When the two **disagree**, the whole payload is *unknown*: a total of $3
over a payload whose calls sum to $0 is a broken record, and answering
“$0, unchanged” would report a stored $3 as a known zero. nw’s own writer
never produces such a payload; a hand-edited or truncated one can, and
unknown is the only honest reading of it.

```pycon
>>> broken = quote_render_decision(
...     {"calls": [], "total_estimated_cost_usd": 3.0})
>>> broken.status, broken.total_usd, broken.as_of_total_usd
('unknown', None, 3.0)
>>> stale = quote_render_decision(
...     {"calls": [{"tool": "t", "application": "a",
...                 "estimated_cost_usd": 3.0}],
...      "total_estimated_cost_usd": 3.0})
>>> stale.status, stale.total_usd, stale.as_of_total_usd
('unknown', None, 3.0)
```

* **Return type:**
  [`PlanQuote`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote)

### nw.quoted_price(raw)

A quoter’s answer as a price: USD (a number), an [`nw.PlanQuote`](_autosummary/nw.html.md#nw.PlanQuote) (its
`total_usd`), or `None`. Anything that is not a finite, non-negative number
is unknown, never free: a price we could not read is not a price.

```pycon
>>> quoted_price(0.25), quoted_price(None).status, quoted_price(float("nan")).status
(Price(total_usd=0.25, status='quoted'), 'unknown', 'unknown')
>>> quoted_price(-1.0).status, quoted_price(True).status, quoted_price(10**400).status
('unknown', 'unknown', 'unknown')
```

* **Return type:**
  [`Price`](_autosummary/nw.pricing.html.md#nw.pricing.Price)

### nw.recommend_genre(kind)

The slug of the genre whose `intake_kinds` contains `kind` (first in slug
order), or `None` when `kind` is falsy / unmatched.

```pycon
>>> g = register_genre(Genre(slug="_rec_demo", title="Rec", intake_kinds=("essay",)))
>>> recommend_genre("essay")
'_rec_demo'
>>> recommend_genre("nope") is None and recommend_genre(None) is None
True
>>> del genres["_rec_demo"]
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.redact(text, secrets)

`text` with every secret value replaced by `<redacted:name>`.

For the places nw persists free text it did not author — an exception
message, a failure reason — while holding the values that must not land
there. Cheap, exact-substring, and a no-op with no secrets.

```pycon
>>> redact("boom: key sk-1 rejected", {"fal": "sk-1"})
'boom: key <redacted:fal> rejected'
>>> redact("nothing here", None)
'nothing here'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.redact_exception(error, secrets)

The exception to re-raise so that nothing it *renders* carries a secret.

Scrubs `args` and `__notes__` in place and, when `str(error)` is
still not clean — an exception whose message is built from a non-string
arg (`RuntimeError({"detail": key})`, `OSError(2, msg, path)`) or a
custom `__str__` — rebuilds it as `type(error)(scrubbed_text)`, falling
back to `RedactedError` when the type will not construct that way
or still renders the secret. The cause/context chain is scrubbed the same
way. Returns the object to raise: the original when it was already clean.

Applied where nw lets an exception escape toward a store it does not own
(the job worker: au persists the rendered text) or files it into a record
it does (a fan-out unit’s `reason`).

* **Return type:**
  [`BaseException`](https://docs.python.org/3/builtins/exceptions.html#BaseException)

### nw.register_caller_projects_dir(locator)

Register the host’s `locator(caller) -> directory` of the caller’s placed
projects (the `projects_dir` it passes to [`create_genre_project()`](_autosummary/nw.html.md#nw.create_genre_project)); returns
it for inline use. Registering the same locator again is a no-op — the same object,
or the same named function re-created by a module reload; a different one raises
[`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError) (two hosts in one process must not race for it).

```pycon
>>> _ = register_caller_projects_dir(lambda caller: f"/data/projects/{caller}")
>>> caller_projects_dir("u@x.com").as_posix()
'/data/projects/u@x.com'
>>> _reset_caller_projects_dir()
>>> caller_projects_dir("u@x.com") is None
True
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]]

### nw.register_check(check=None, \*\*kwargs)

Add a check to the menu, as a call or as a decorator.

As a call:

```default
register_check(Check(name="video.duration", summary="...", run=...))
```

As a decorator on the run function, with the rest as keywords:

```default
@register_check(name="video.duration", summary="...", cost="cheap")
def _duration(target, ctx): ...
```

### nw.register_genre(genre)

Register a [`Genre`](_autosummary/nw.html.md#nw.Genre) under its `slug`; returns it for inline use.

```pycon
>>> g = register_genre(Genre(slug="doctest_demo", title="Demo"))
>>> get_genre("doctest_demo").title
'Demo'
>>> "doctest_demo" in list_genres()
True
>>> del genres["doctest_demo"]  # keep the shared registry clean
```

* **Return type:**
  [`Genre`](_autosummary/nw.html.md#nw.Genre)

### nw.register_genre_initializer(slug, initializer)

Register an initializer for a genre slug; returns it for inline use.

Called by the genre’s owning app. `initializer(genre, template, project,
params) -> None` seeds a freshly-created project for the chosen genre/template
(see `GenreInitializer` for the side-effect contract);
[`initialize_genre()`](_autosummary/nw.html.md#nw.initialize_genre) dispatches to it. Independent of genre \*registration
order\* (keyed by the slug string). A genre that seeds nothing on create needs
no initializer at all.

```pycon
>>> _ = register_genre(Genre(slug="_init_demo", title="Demo",
...                          defaults={"look": "plain"}))
>>> seen = {}
>>> def _seed(genre, template, project, params):
...     seen["applied"] = (genre.slug, template, params)
>>> _ = register_genre_initializer("_init_demo", _seed)
>>> initialize_genre("_init_demo", object())  # params default to the genre's
>>> seen["applied"]
('_init_demo', None, {'look': 'plain'})
>>> del genres["_init_demo"]; del genre_initializers["_init_demo"]
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Genre`](_autosummary/nw.html.md#nw.Genre), [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Project`](_autosummary/nw.project.html.md#nw.project.Project), [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### nw.register_genre_limits(genre_slug, limits)

Register the numeric limits a genre’s operations enforce; returns them as a dict.

Called once by the genre’s **owning app**, beside [`register_genre_ops()`](_autosummary/nw.html.md#nw.register_genre_ops). A
frontend that validates the same bounds as the backend (a slider’s range, a snap
distance) reads them from here instead of mirroring them by hand. Values are plain
numbers; names are the app’s (`snake_case` by convention, with the unit as a
suffix: `edge_s`). Bounds of an operation’s own parameter belong in that op’s
`params_schema` (`minimum`/`maximum`); this is for limits with no parameter
to attach to.

```pycon
>>> register_genre_limits("_limits_demo", {"edge_s": 0.25})
{'edge_s': 0.25}
>>> genre_limits("_limits_demo")
{'edge_s': 0.25}
>>> genre_limits("_nobody")
{}
>>> del genre_limits_registry["_limits_demo"]
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.register_genre_ops(genre_slug, ops)

Register the operations a genre offers on its projects; returns them as a tuple.

Called once by the genre’s **owning app**, beside its project factory, so a host can
serve the genre’s project operations via [`genre_ops()`](_autosummary/nw.html.md#nw.genre_ops) without importing the
genre’s package. Names must be unique within the genre. Registering the same genre
twice raises (the registry refuses conflicts, as every nw genre registry does).

```pycon
>>> def _peek(project) -> dict:
...     '''Say hello.'''
...     return {"hello": True}
>>> _ = register_genre_ops("_ops_demo", [GenreOp("peek", _peek, title="Peek",
...                                              effect="read")])
>>> [op.name for op in genre_ops("_ops_demo")]
['peek']
>>> genre_op("_ops_demo", "peek").run(None)
{'hello': True}
>>> genre_ops("_nobody")
()
>>> del genre_ops_registry["_ops_demo"]
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### nw.register_genre_project_factory(slug, factory)

Register a project factory for a genre slug; returns it for inline use.

Called by the genre’s **owning app** so a host that aggregates the genre can create
its projects via [`create_genre_project()`](_autosummary/nw.html.md#nw.create_genre_project) without knowing its storage. See
`GenreProjectFactory` for the signature + the caller-space contract.

```pycon
>>> _ = register_genre(Genre(slug="_pf_demo", title="Demo",
...                          defaults={"format_id": "solo"}))
>>> made = {}
>>> def _f(caller, project_id, *, title, template, params):
...     made.update(caller=caller, project_id=project_id, params=params)
...     return {"project": None, "project_id": project_id}
>>> _ = register_genre_project_factory("_pf_demo", _f)
>>> create_genre_project("_pf_demo", "u@x.com", "p1")["project_id"]
'p1'
>>> (made["caller"], made["params"])
('u@x.com', {'format_id': 'solo'})
>>> del genres["_pf_demo"]; del genre_project_factories["_pf_demo"]
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### nw.register_genre_resolver(slug, resolver)

Register a resolver for a genre slug; returns it for inline use.

Called by the genre’s owning app. `resolver(genre, template) -> params` maps a
chosen template (or `None` for “start from scratch”) to that app’s bare params
payload; [`resolve_genre()`](_autosummary/nw.html.md#nw.resolve_genre) adds the `{genre, template, params}` envelope.
Independent of genre *registration order* (keyed by the slug string).

```pycon
>>> _ = register_genre(Genre(slug="_resolver_demo", title="Demo",
...                          defaults={"look": "plain"}))
>>> _ = register_genre_resolver("_resolver_demo",
...     lambda genre, template: {"look": genre.defaults["look"], "via": "resolver"})
>>> resolve_genre("_resolver_demo")
{'genre': '_resolver_demo', 'template': None, 'params': {'look': 'plain', 'via': 'resolver'}}
>>> del genres["_resolver_demo"]; del genre_resolvers["_resolver_demo"]
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Genre`](_autosummary/nw.html.md#nw.Genre), [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]], [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### nw.register_project_storage(name, resolver)

Register a resolver that recognises a genre’s project folders.

The resolver gets a resolved folder path and returns the
[`ProjectStorage`](_autosummary/nw.html.md#nw.ProjectStorage) for it, or `None` when the folder is not one of
its projects. It must be cheap and must not write: hosts call it for every
project they list.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)], [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage)]]

### nw.register_strategy(name, impl)

Register a strategy. Returns `impl` so it can be used inline.

* **Return type:**
  [`Strategy`](_autosummary/nw.renderers.html.md#nw.renderers.Strategy)

### nw.register_transform(name, impl=None, `*`, tags=())

Register a Transform under `name`. Two forms:

Direct — pass an instance:

```default
register_transform("clips_to_animatic.ffmpeg", ClipsToAnimatic())
```

Decorator — decorate a class; it is instantiated and the *instance* is
registered (so [`get_transform()`](_autosummary/nw.html.md#nw.get_transform) always returns something callable),
and the class is returned unchanged:

```default
@register_transform("beat_to_panel.llm.default")
class BeatToPanelLLM(BaseTransform):
    ...
```

Registration validates the contract the registry’s consumers depend on:
an empty `output_kind` is refused loudly, in the same spirit as the
registry’s `on_conflict="error"` — an agent’s unit of work must have a
declared output type, or “the job runs successfully but produces
nothing retrievable” becomes invisible to every layer that reports
success (nw#27).

`tags` is passed straight through to `xdol.Registry.register()`
(`transforms.keys_with_tag(tag)` / `transforms.search(tags=...)`
read it back). The field exists so a licence, a capability class, or a
cost class has somewhere to live *before* the registry opens to
third-party registrants — nw#29 stays closed to third parties for now
(see that issue and `misc/docs/Transform Registry — third-party
extension.md`); this is the one piece of that decision worth doing
regardless of when, or whether, the registry opens.

* **Return type:**
  [`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`Transform`](_autosummary/nw.html.md#nw.Transform), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`type`](https://docs.python.org/3/builtins/functions.html#type)], [`type`](https://docs.python.org/3/builtins/functions.html#type)]]

### nw.require_fields(cls, fields, `*`, remedy='upgrade nw')

Raise [`NwTooOldError`](_autosummary/nw.html.md#nw.NwTooOldError) unless `cls` accepts every keyword in
`fields` (names, or a mapping whose keys are the names).

The error names nw, the class, each missing keyword and `remedy` (say
which extra or floor carries the right nw). A class whose constructor
takes `**kwargs` accepts everything; a positional-only parameter is not
a keyword, so it does not count. A bare `str` is refused with
`TypeError`: iterated, it would blame nw for lacking each letter.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.resolve_defaults(genre, template=None)

Resolve a genre (+ optional template) to the params for a new project.

Returns `{"genre": slug, "template": template_or_None, "params": {...}}` — the
chosen [`Template`](_autosummary/nw.html.md#nw.Template)’s `params` when `template` is given, else the genre’s
`defaults`. Raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) on an unknown genre or template. The caller
(app) interprets `params` (reelee reads `output_intent`/`flavor`; braidio a
`format_id`).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.resolve_genre(genre, template=None)

Resolve a genre (+ optional template) to the standard creation envelope.

Always returns `{"genre": slug, "template": template_or_None, "params": {...}}` —
ONE stable contract for every host, regardless of whether the genre has a resolver.
`params` comes from the genre’s registered resolver
([`register_genre_resolver()`](_autosummary/nw.html.md#nw.register_genre_resolver)) when one exists, else from the generic
[`resolve_defaults()`](_autosummary/nw.html.md#nw.resolve_defaults) (the template’s params, or the genre’s `defaults`).

Raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) on an unknown genre or — **uniformly, resolver or not** —
an unknown `template` slug (the substrate owns template identity; a resolver only
interprets params, it doesn’t get to invent template slugs).

```pycon
>>> _ = register_genre(Genre(slug="_rg_demo", title="Demo",
...                          defaults={"flavor": "cinematic"}))
>>> resolve_genre("_rg_demo")  # no resolver registered -> generic params
{'genre': '_rg_demo', 'template': None, 'params': {'flavor': 'cinematic'}}
>>> del genres["_rg_demo"]
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.rewrite_values(project, fn, \*, marker=None, where=<function is_value_row>)

Apply `fn(body) -> body` to every stored annotation body; return how many changed.

`marker` names a one-time rewrite: when its marker exists nothing runs
(`0`); otherwise the lock is taken, the marker re-checked, the rewrite run,
and the marker written only after the pass finished cleanly. `None` runs
every time, under a lock of its own name, with no marker (idempotent `fn`
makes that safe).

`where(annotation) -> bool` picks the rows `fn` sees (default: everything
but verifying traces; `fn` can branch on `body_schema_uri` / tier there
instead of guessing from field names). `fn` gets a private copy of the body,
so mutating it in place is safe; return the new body.

With `marker=None` there is no done-record, so a caller must retry a raised
failure itself: the trace pass lands first, and until the body pass finishes
dependents read stale. A writer that does not take this lock and lands a trace
mid-rewrite leaves that trace stale (conservative, never wrong-fresh).

`project` is a path, a [`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage) or an
[`nw.Project`](_autosummary/nw.html.md#nw.Project); `marker` a slug (`MARKER_PATTERN`).

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### nw.safe_path_segment(value, `*`, suffix='', max_bytes=255)

A single file name for `value` (plus `suffix`) that is always a direct
child of the directory it is joined to.

```pycon
>>> safe_path_segment("p0a1", suffix=".png")
'p0a1.png'
>>> safe_path_segment("../../x", suffix=".png")
'x.9cdf6a50.png'
>>> safe_path_segment("..")
'_.5ec1f7e7'
>>> safe_path_segment("con", suffix=".png")
'_con.1143da2b.png'
```

Deterministic, so the same id always lands on the same file. `suffix` is
appended verbatim and is the caller’s (a literal like `".png"`, never
data). Raises `ValueError` when `suffix` leaves no room for a name
within `max_bytes`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.select_validation(placement, `*`, checks=None, settings=None, environ=None, env_prefix='NW_VALIDATE_', placements=None)

The check names that run at `placement`, profiles expanded; `()`: none.

First match wins: an explicit `checks=` (a name or names; `[]` selects
nothing); the environment variable `env_var()` names, when it holds at
least one name (a blank or comma-only value counts as unset); the
`settings`’ placement (a [`ValidationSettings`](_autosummary/nw.html.md#nw.ValidationSettings), its dict, or a
host’s own settings object); nothing. Never implicit. Only the chosen names
are checked, so a stale name saved for another placement, or overridden
here, does not stop this one; `checked_settings()` checks the whole
object on write. `placements`, when given, are the host’s known
placements, and another one raises `ValueError`; so does an unknown name.

```pycon
>>> select("before_publish", environ={})
()
>>> select("before_publish", environ={}, placements=["before_present"])
Traceback (most recent call last):
...
ValueError: unknown placement 'before_publish'; known: ['before_present']
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.shot_report(project, shot_id, `*`, freeze_sample_fps=4.0, duration_tolerance_s=0.1)

Inspect `shots/<shot_id>/output.mp4` and return a typed report.

* **Parameters:**
  * **project** ([`Project`](_autosummary/nw.project.html.md#nw.project.Project)) – The [`nw.Project`](_autosummary/nw.html.md#nw.Project).
  * **shot_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The shot id.
  * **freeze_sample_fps** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – How many frames per second to extract for the
    freeze detector (default 4 fps; a freeze must hold across at
    least two consecutive samples to count).
  * **duration_tolerance_s** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Acceptable difference between actual and
    target duration before flagging.
* **Return type:**
  [`ShotReport`](_autosummary/nw.inspect.html.md#nw.inspect.ShotReport)
* **Returns:**
  A [`ShotReport`](_autosummary/nw.html.md#nw.ShotReport).

### nw.stage_overview(genre, project, `*`, quote=None, active_transforms=())

The one JSON-able answer: stages with state and price, “Step N of M”, and the
total still to spend. `genre` is an [`nw.Genre`](_autosummary/nw.html.md#nw.Genre) or its slug.

`step` is the 1-based position of the first stage not `done` (`of` when all
are). `remaining_total_usd` sums the price of every stage not `done` and is
`None` when any of them is unknown.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.stage_prices(stages, quote=None)

Compose each stage’s price now. `quote(stage)` returns USD, an
[`nw.PlanQuote`](_autosummary/nw.html.md#nw.PlanQuote) (its `total_usd`), or `None`; no `quote` means every
paid stage is unknown. A raising quoter is unknown too: a price we could not
work out is not a price.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Price`](_autosummary/nw.pricing.html.md#nw.pricing.Price)]

### nw.stage_states(stages, project, `*`, active_transforms=())

Where `project` stands in each of `stages`, read from its graph.

`project` is anything the graph surfaces accept (a path, a storage, a
`nw.Project`). `active_transforms` are transform names with a job running
now, which the graph cannot know; a stage that owns one is `in_progress`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`StageState`](_autosummary/nw.stages.html.md#nw.stages.StageState)]

### nw.stale_after(project_root, changed_id)

Return every annotation that `changed_id` actually invalidated.

The freshness operation. `changed_id`’s descendants are walked and each
is checked against the upstream value digests it recorded when it was
written ([`nw.bodies.verifying_trace`](_autosummary/nw.bodies.verifying_trace.html.md#module-nw.bodies.verifying_trace)). A descendant whose recorded
inputs still match the current ones is **not** returned — that is the
early cutoff, and it is why this is not `descendants_of` under another
name. The full rule, and the four things it deliberately does not catch,
are in this module’s docstring.

The returned list does NOT include `changed_id` itself (it is the source
of the change, not a stale derivative).

`descendants_of` is unchanged and still answers the reachability
question — “what is downstream of this?” is legitimate and the two verbs
are no longer synonyms. Use [`stale_verdicts()`](_autosummary/nw.html.md#nw.stale_verdicts) when you need the
*reason* a given annotation is in (or out of) this set.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]

### nw.stale_verdicts(project_root, changed_id)

Classify every annotation downstream of `changed_id`.

The explained form of [`stale_after()`](_autosummary/nw.html.md#nw.stale_after): one verdict per reachable
annotation, stale or not, in a deterministic order (generation time, then
id). `changed_id` itself is never included — it is the source of the
change, not a derivative of it.

Use this when the *number* is being questioned. `stale_after` is the
same walk with the fresh verdicts dropped;
[`stale_verdicts_all()`](_autosummary/nw.html.md#nw.stale_verdicts_all) is the same classification with no
`changed_id` — the whole-project snapshot.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`FreshnessVerdict`](_autosummary/nw.freshness.html.md#nw.freshness.FreshnessVerdict)]

### nw.stale_verdicts_all(project_root)

Classify every derived annotation in the project — the snapshot form.

The question a freshness *indicator* asks: “what is stale in this
project right now?”, with no `changed_id` to anchor on. Same
verifying-trace classification as [`stale_verdicts()`](_autosummary/nw.html.md#nw.stale_verdicts), over a wider
frontier: every annotation with at least one provenance parent.

Two boundaries that are the point of this living here rather than each
consumer approximating it (nw#39):

- **Parentless annotations are never stale** and stay out of the walk —
  an imported screenplay must not read as stale forever. (nw-written
  verifying traces are parentless, so they stay out too.)
- **Upstream-stale recursion runs over the whole derived set.** The
  scoped walk only recurses into parents inside `reachable` (outside
  it a parent is by construction unaffected by the change); with no
  change there is no such boundary. The cycle guard covers termination.

**Legacy projects read all-stale, by design.** A derived annotation
written before verifying traces existed classifies `no-trace` →
stale, and unlike the scoped walk (which only surfaces it downstream
of an actual change) the snapshot reports it *always*, until it is
rewritten through the trace-writing path. A consumer replacing its own
weaker snapshot with this one is making a behavior change on pre-trace
projects, not installing a pure wrapper.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`FreshnessVerdict`](_autosummary/nw.freshness.html.md#nw.freshness.FreshnessVerdict)]

### nw.stamp_transform_identity(plan, transform)

Fold `transform.impl_version` into every call’s cache identity.

The reader that makes `impl_version` a lock instead of a receipt
(nw#27): a bumped version lands in each call’s falaw `key_extra`, so
a cached result minted by the old behaviour cannot be reused. At
`DFLT_IMPL_VERSION` nothing is stamped — every key ever issued
stays byte-identical, and the first real bump is the first salt.

Each stamped call’s `cache_status` is reset to `"unknown"`: the
plan-time peek keyed without the salt, so its prediction (typically
“hit” — the old-behaviour result is cached, invalidating it is the
point) would make cost gates quote $0.00 for a full re-bill.

`BaseTransform.execute()` applies this automatically. \*\*A Transform
that overrides\*\* `execute()` \*\*must apply it
itself\*\* — the lock only locks calls that pass through it (a
registry-wide conformance test is the honest guard). An orchestrator
that hashes or caches plans *before* execution (e.g. a job idempotency
key over `falaw.plan_hash`) should apply it at plan time so those
keys see the version too. Idempotent — stamping twice writes the same
value.

* **Return type:**
  `Plan`

### nw.suggest(request, `*`, include_paid=False)

Checks whose `example_requests` look like what the user just asked for.

Deliberately crude — a word-overlap score, not a model call — because this
runs on every request and its job is to narrow forty items to a handful
that a human or a model then confirms. `"paid"` checks are never
suggested: money is asked for by name.

### Examples

```pycon
>>> suggest("")
()
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Check`](_autosummary/nw.validation.html.md#nw.validation.Check), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.summarize_all(roots)

Convenience: return a [`ProjectSummary`](_autosummary/nw.html.md#nw.ProjectSummary) for each project.

Equivalent to `apply_to_projects(roots, lambda p: p.read_summary())`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ProjectSummary`](_autosummary/nw.schema.html.md#nw.schema.ProjectSummary)]

### nw.transform_catalog()

Every registered Transform as a JSON-able capability entry (sorted by name).

The typed-capability surface an HTTP route / MCP tool builder / agent
serves or selects from, mirroring [`nw.genre_catalog()`](_autosummary/nw.html.md#nw.genre_catalog) (nw#28): a
consumer needs no registry-internal knowledge to render or compose.
Entry shape:

```default
{name, input_kinds, output_kind, is_batch, generate_when,
 impl_version, reuse_fresh_outputs, params_schema}
```

`name` is the registry key (the addressable name). `params_schema`
is the params model’s JSON Schema — `{}` for a Transform with no
params — and is what an MCP tool definition is built from. The whole
list is JSON-serializable as returned.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### nw.unmark_rewritten(project, marker)

Forget that `marker` ran, so the next [`rewrite_values()`](_autosummary/nw.html.md#nw.rewrite_values) with it scans
again (a test simulating a project made before the rename). Idempotent: an
absent marker is not an error and writes nothing. A present one is removed
under `LOCK_NAME`, so a rewrite about to write it cannot undo the
removal; its value is never read, so a corrupt marker can be cleared too.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.unquotable(reason)

A quote for something that could not be re-quoted at all.

For the caller who was handed a *plan-shaped* thing that turned out not to
be a plan — an unparseable payload, an object of the wrong type. The honest
answer is `None` (unknown), not the frozen figure that came with it, and
not `0.0`.

[`PlanQuote.repriced`](_autosummary/nw.html.md#nw.PlanQuote.repriced) is an empty `falaw.RepricedPlan`: there
were no calls to diff. Read [`PlanQuote.reason`](_autosummary/nw.html.md#nw.PlanQuote.reason) for what went wrong.

```pycon
>>> q = unquotable("params['plan'] is not a falaw Plan")
>>> q.status, q.total_usd, q.has_unknown_costs
('unknown', None, True)
```

* **Return type:**
  [`PlanQuote`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote)

### nw.unreachable_row(target, names, why)

The row ([`ValidationReport.row()`](_autosummary/nw.html.md#nw.ValidationReport.row)’s shape) for a target nothing could
look at (its bytes could not be reached): every selected check
`could_not_run`, never a pass and never a fail.

```pycon
>>> unreachable_row("clip.mp4", ["video.duration"], "not fetched")["ok"]
False
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.upgrade_superseded_traces(project, `*`, marker='traces-on-current-digest-scheme', report=False, on_failure='skip')

Re-record every verifying trace that is on a superseded digest scheme, or
whose entries are not what nw records today, **while it still vouches** for
its parents’ current values; return how many traces moved (nw#226).

Per trace: an entry equal to [`upstream_entry()`](_autosummary/nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.upstream_entry)
today (digest and `excluded_paths` together) is kept; one whose recorded
digest still describes the parent
([`digest_vouches()`](_autosummary/nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.digest_vouches) under the entry’s scheme
and exclusions) is re-recorded as `upstream_entry` records it; any other
entry means the trace is already stale, and it is left alone (never
blessed). So a fresh dependent stays fresh and a stale one stays stale.

Why: a trace recorded under an old scheme digests the whole body, so a later
fill of a `Derived` field (a panel image’s `asset_id`) reads as an
upstream change, and each host repaired that per write (reelee’s
`_upgrade_traces`). Run once per project, it never meets the fill.

Idempotent; with `marker` (the default) it runs at most once per project,
under the same lock and marker discipline as [`rewrite_values()`](_autosummary/nw.html.md#nw.rewrite_values);
`marker=None` runs every time.

Returns the count of traces moved (`int`). A trace whose store write
raises is logged and left as it is; `report=True` returns a
[`TraceUpgradeReport`](_autosummary/nw.html.md#nw.TraceUpgradeReport) instead, naming each such trace and its parent
ids (`moved` still reads as the count, and `int(report)` works), and
`on_failure="raise"` re-raises the first such error (no marker is
written, so a later run tries again). A run skipped by the marker reports
nothing left alone.

### nw.using_secrets(secrets)

Bind the secrets nw itself knows how to use, for the duration of a block.

Today that is `FAL_SECRET`: when present it becomes the fal
credential (`falaw.using_fal_credentials()`) so every `call_fal`
inside the block authenticates with the caller’s key instead of the
server’s `FAL_KEY`. Anything else in `secrets` is left for the
Transform that declared it. With no fal secret this is a `nullcontext`,
so the `with` shape stays uniform.

* **Return type:**
  [`AbstractContextManager`](https://docs.python.org/3/library/contextlib.html#contextlib.AbstractContextManager)[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### nw.validate(target, `*`, checks=(), max_workers=4, on_error='report')

Run `checks` against `target` and report.

* **Parameters:**
  * **target** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – whatever the checks understand — a path to a rendered file, a
    `Project`, a `(video, annotations)` pair. This module does not
    care; it is the checks that agree with their caller.
  * **checks** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Check`](_autosummary/nw.validation.html.md#nw.validation.Check)]) – names or [`Check`](_autosummary/nw.html.md#nw.Check) objects. Requirements are pulled in
    automatically. Empty means empty: validation is placed, never
    assumed.
  * **max_workers** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – concurrency within a wave.
  * **on_error** ([`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'report'`, `'raise'`]) – `"report"` records a raising check as an errored
    [`CheckResult`](_autosummary/nw.html.md#nw.CheckResult) and carries on, so one broken plugin cannot
    hide the findings of the other nine. `"raise"` is for developing
    a check.
* **Return type:**
  [`ValidationReport`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport)
* **Returns:**
  A [`ValidationReport`](_autosummary/nw.html.md#nw.ValidationReport). Note that `report.ok` is `False` when
  a check *errored*, not only when one failed: a suite that could not run
  has not said the work is good.

### Examples

```pycon
>>> validate("x.mp4").ok
True
```

### nw.validation_menu_rows()

The menu as rows a model reads, derived from the registry: each check’s
`name`, `summary`, `cost` (a `paid` one runs only when named),
`example_requests` and `requires`; then each package profile as a row
with its `profile` list.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### nw.veto_message(rows, `*`, where='validation')

A gate’s refusal for report rows ([`ValidationReport.row()`](_autosummary/nw.html.md#nw.ValidationReport.row),
[`unreachable_row()`](_autosummary/nw.html.md#nw.unreachable_row)), or `None` when every row is ok. Names each
check that failed, errored or could not run, on which target, and what to
do: a failed check, its own remedy (or re-render, or drop the check); one
that errored or could not run, fix it or drop it, since neither is a pass.

```pycon
>>> veto_message([unreachable_row("a.mp4", ["video.duration"], "no bytes")])
'validation: video.duration could not run on a.mp4 (no bytes): fix that, or drop the check; it is not a pass'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.work_item_instance_id(transform_name, mapping_key)

The instance id of one fan-out unit: UUIDv5 of `(transform_name, mapping_key)`.

A **pure function**, deliberately: pure is async-safe by construction
(no ambient counter for a suspended coroutine to corrupt — the ComfyUI
`GraphBuilder` race) and stable under insertion (adding an item never
changes any other item’s id). The same (transform, key) pair yields the
same id on every machine, every run, forever — which is what makes
per-instance retry, cost attribution, and “regenerate just this one”
addressable across runs.

```pycon
>>> a = work_item_instance_id("panel_to_image.fal", "scene_1/panel_2")
>>> a == work_item_instance_id("panel_to_image.fal", "scene_1/panel_2")
True
>>> a != work_item_instance_id("panel_to_voiceover", "scene_1/panel_2")
True
```

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

### Modules

| [`freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness)                     | Freshness with **early cutoff** — what is *actually* out of date.                                                               |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------|
| [`inspect`](_autosummary/nw.inspect.html.md#module-nw.inspect)                         | QA helpers — typed reports about rendered shots.                                                                                |
| [`checks`](_autosummary/nw.checks.html.md#module-nw.checks)                           | The checks nw itself ships — a small, honest default menu.                                                                      |
| [`atomic_io`](_autosummary/nw.atomic_io.html.md#module-nw.atomic_io)                     | Small-file IO that a concurrent reader can never catch half-done (nw#243, nw#260).                                              |
| [`batches`](_autosummary/nw.batches.html.md#module-nw.batches)                         | nw.batches — many jobs, one handle: submit / status / wait / output / cancel.                                                   |
| [`bodies`](_autosummary/nw.bodies.html.md#module-nw.bodies)                           | Body schemas for nw's project-graph annotations.                                                                                |
| [`compat`](_autosummary/nw.compat.html.md#module-nw.compat)                           | What a plugin built against a newer nw checks before it registers (nw#164).                                                     |
| [`delivery`](_autosummary/nw.delivery.html.md#module-nw.delivery)                       | What a genre hands back when a human wants to *hold* what it made.                                                              |
| [`experiment`](_autosummary/nw.experiment.html.md#module-nw.experiment)                   | Experiment helpers — clone projects, apply operations across siblings.                                                          |
| [`genres`](_autosummary/nw.genres.html.md#nw.genres)                                  | A typed dict-backed plugin registry.                                                                                            |
| [`graph`](_autosummary/nw.graph.html.md#module-nw.graph)                             | The project annotation graph — read/write helpers + reelee-style traversals.                                                    |
| [`graph_backend`](_autosummary/nw.graph_backend.html.md#module-nw.graph_backend)             | Config-driven backend selection for nw's annotation graph stores.                                                               |
| [`jobs`](_autosummary/nw.jobs.html.md#module-nw.jobs)                               | nw.jobs — a project-scoped async **job** facade over `au`.                                                                      |
| [`media_catalog`](_autosummary/nw.media_catalog.html.md#module-nw.media_catalog)             | Make a genre project's media *retrievable* from its host — the host's artifact catalog.                                         |
| [`media_store`](_autosummary/nw.media_store.html.md#module-nw.media_store)                 | One content-addressed blob store per user, shared by every genre and host (nw#95).                                              |
| [`migrate`](_autosummary/nw.migrate.html.md#module-nw.migrate)                         | Idempotent migration: project.json (sections/shots/refs) → lacing graph.                                                        |
| [`paths`](_autosummary/nw.paths.html.md#module-nw.paths)                             | Turning a caller-editable id into a file name that cannot leave its directory.                                                  |
| [`pricing`](_autosummary/nw.pricing.html.md#module-nw.pricing)                         | Re-quoting a persisted plan at today's rates (nw#74).                                                                           |
| [`project`](_autosummary/nw.project.html.md#module-nw.project)                         | Project facade: a folder on disk → typed reads, typed writes, typed summary.                                                    |
| [`renderers`](_autosummary/nw.renderers.html.md#module-nw.renderers)                     | Render strategies — pluggable, plan-producing, **shot-typed**.                                                                  |
| [`rewrite`](_autosummary/nw.rewrite.html.md#module-nw.rewrite)                         | nw.rewrite — change stored annotation bodies without making dependents stale.                                                   |
| [`schema`](_autosummary/nw.schema.html.md#module-nw.schema)                           | Schema for an nw project — narrative-workflow SSOT data shapes.                                                                 |
| [`script_segmentation`](_autosummary/nw.script_segmentation.html.md#module-nw.script_segmentation) | `nw.script_segmentation` — narrow LLM-backed helper that converts a free-form script into a list of storyboard-panel proposals. |
| [`secrets`](_autosummary/nw.secrets.html.md#module-nw.secrets)                         | Execution secrets — credentials that reach `execute` and nothing else.                                                          |
| [`stages`](_autosummary/nw.stages.html.md#module-nw.stages)                           | Stages: the plain-English steps of a kind of production, owned by the engine (reelee#458).                                      |
| [`storage`](_autosummary/nw.storage.html.md#module-nw.storage)                         | Where a project's state lives: the project-storage seam (nw#101).                                                               |
| [`testing`](_autosummary/nw.testing.html.md#module-nw.testing)                         | Test helpers nw ships for its consumers (hosts, genres, plugins).                                                               |
| [`text_sync`](_autosummary/nw.text_sync.html.md#module-nw.text_sync)                     | Does a synced text track match the audio it describes? (nw#287)                                                                 |
| [`transforms`](_autosummary/nw.transforms.html.md#nw.transforms)                          | A typed dict-backed plugin registry.                                                                                            |
| [`validation`](_autosummary/nw.validation.html.md#module-nw.validation)                   | Pluggable validation of finished work — the seam, not the checks.                                                               |
| [`workflow`](_autosummary/nw.workflow.html.md#module-nw.workflow)                       | Workflow: prepare → plan → execute, for a **video shot**.                                                                       |


# _autosummary/nw.freshness.html.md

# nw.freshness

Freshness with **early cutoff** — what is *actually* out of date.

`descendants_of` answers a reachability question: “what is downstream of
this?”. [`stale_after()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_after) answers a freshness question: “what did this
change actually invalidate?”. Those are different questions, and until this
module existed nw answered the second with the first — a one-line alias, so
editing one beat in a 200-shot project reported every descendant stale
whether or not anything about it had changed.

In *Build Systems à la Carte* terms that is the **Make** cell: a dirty-bit
rebuilder, “early cutoff: no”. This module upgrades it to a \*\*verifying
trace\*\* rebuilder (Ninja, Shake, rustc/Salsa) using Salsa’s *backdating*
idea: compare the value you have against the value the consumer recorded,
and stop when they agree. One 32-byte digest comparison replaces loading a
40 MB video, which is what makes cutoff free rather than pointless.

## The rule, stated exactly

The walk has two frontiers over the same rule: [`stale_verdicts()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts) /
[`stale_after()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_after) classify everything reachable from a `changed_id`;
[`stale_verdicts_all()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts_all) / [`all_stale()`](_autosummary/nw.freshness.html.md#nw.freshness.all_stale) classify every annotation
with at least one provenance parent — the whole-project snapshot a
freshness indicator wants (parentless annotations are never stale, or an
imported screenplay would read stale forever). An annotation `X` on the
frontier is **stale** when any of these holds, and **fresh** only when none
does:

- `X` itself carries an **unknown** `generated_at_time` — lacing’s tick-0
  `UNKNOWN_GENERATED_AT` sentinel (rows written through the REST path
  before lacing#35 still carry it; lacing#44). A row that cannot be placed
  in time is unverifiable, and it is never read as “the oldest thing in the
  project”. Regenerating `X` writes a fresh stamp, so this clears itself,
- no verifying trace was recorded for `X` ([`nw.bodies.verifying_trace`](_autosummary/nw.bodies.verifying_trace.html.md#module-nw.bodies.verifying_trace)),
- the trace was written under a different digest scheme,
- the trace’s upstream set is not exactly `X.provenance.was_derived_from`,
- a recorded upstream annotation no longer exists,
- a recorded upstream is **itself stale** — its value is about to change,
- a recorded upstream’s *current* value digest differs from the recorded one.

**A tick-0 \*parent\* is not a verdict.** Only `X`’s own stamp is checked.
Freshness has been digest-verified since nw#39: whether `X`’s inputs
changed is answered by comparing the parents’ *current* value digests to
the ones `X` recorded, and a parent’s unknown timestamp says nothing about
that. Staling `X` for a tick-0 parent would also never converge — a
legacy authored root is never regenerated, so no recompute could clear it,
only the timestamp backfill (lacing#46) — and a `regen_all_stale` loop
built on this walk would spend forever on every project with a legacy REST
root. The one place a timestamp *does* decide something is the trace
backfill’s bless walk ([`nw.graph.backfill_traces()`](_autosummary/nw.graph.html.md#nw.graph.backfill_traces)), which now refuses
any row it cannot place against its parents.

Two consequences worth stating, because both are easy to get backwards:

**The comparison lives on the edge, not on the node.** It is tempting to
classify `X` as fresh and then prune the walk there. That is wrong: `X`
having up-to-date *inputs* says nothing about whether `X`’s own *value*
still equals what its children recorded. Rewriting `X` in place makes
`X` fresh and its children stale at the same instant. So every reachable
node is classified against **its own** recorded digests; the walk prunes
nothing.

**Unverifiable means stale.** Every branch above defaults to stale.
Over-reporting wastes a recompute — which the content-addressed `falaw`
cache makes close to free. Under-reporting serves a stale artifact as if it
were current, so every ambiguous case resolves the other way. For the
*scoped* walk this also means no data migration: an annotation written
before traces existed reads as `no-trace` and behaves exactly as it did
under pure reachability. The *snapshot* walk has no such equivalence — on a
pre-trace project it reports every derived annotation stale until each is
rewritten through the trace-writing path; see [`stale_verdicts_all()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts_all).

## What this does **not** catch

Stated so nobody reads more into the number than is there:

- **A changed Transform.** The trace records upstream *values*, not the
  producing code. Bumping a Transform’s implementation or prompt does not
  move any digest. `stale_after` answers “what did this *annotation* change
  invalidate”, not “what did this *code* change invalidate”.
- **A hand-edited output.** Editing `X`’s body directly leaves its trace
  matching its parents, so `X` reads fresh. That is the intended reading —
  a deliberate override is not stale relative to its inputs — but it does
  mean “fresh” is not “would regenerate identically”.
- **The plan → execute window.** The trace is written when the output is
  *persisted*, so an upstream mutated between planning and writing is
  recorded at its newer value. That needs a concurrent edit during a render.
- **An artifact’s bytes behind its id.** Artifact parents (64-hex asset
  ids in `was_derived_from`, representable since reeleehq/lacing#14 and
  written by `derive_provenance()` for
  inputs whose body schema declares its asset fields — nw#55,
  `nw.transforms.asset_refs`) are recorded in the trace’s
  > `upstream_assets` and never re-checked: an asset id *is* the SHA-256 of
  > its bytes, so it cannot change, only be replaced — and for a *declared*
  > ref, replacing it changes the body of the annotation that names it, which
  > that annotation’s own digest catches. A ref passed through
  > `derive_provenance(asset_refs=...)` has no naming annotation, so it is
  > trusted as-is: whether that artifact still exists, or has been superseded,
  > is not checked. An artifact parent counts toward “the trace’s upstream set
  > is exactly `was_derived_from`” like any other parent.

## Reuse: the fresh equivalent of a new output

[`fresh_equivalents()`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_equivalents) asks the walk a write-side question: \*is there
already a node this new annotation would only duplicate?\* (nw#203). Same
tier, `body_schema_uri` and reference, the same **annotation** parents, an
equal value ([`body_value()`](_autosummary/nw.freshness.html.md#nw.freshness.body_value)), and **verified fresh** — equality of
parents by id is not enough, because a parent rewritten in place keeps its
id (braidio#51). `nw.transforms.BaseTransform.execute()` uses it, for a
Transform that declares `reuse_fresh_outputs`, so that re-running it on
unchanged inputs (a falaw cache hit) returns the node it already wrote
instead of adding a second one. Inside a [`freshness_pass()`](_autosummary/nw.freshness.html.md#nw.freshness.freshness_pass) (which
`fan_out_execute()` opens around its units), one
walk serves every lookup until something is written (nw#209).

### Module Attributes

| [`STALE_REASONS`](_autosummary/nw.freshness.html.md#nw.freshness.STALE_REASONS)   | Every reason that resolves to *stale*.   |
|------------------------------------------------------------------|------------------------------------------|

### Functions

| [`all_stale`](_autosummary/nw.freshness.html.md#nw.freshness.all_stale)(project_root)                          | Every annotation that is currently stale, regardless of cause.                                                                                                                                                        |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`annotation_parent_ids`](_autosummary/nw.freshness.html.md#nw.freshness.annotation_parent_ids)(ann)                       | The **annotation** ids in `ann.provenance.was_derived_from`.                                                                                                                                                          |
| [`body_value`](_autosummary/nw.freshness.html.md#nw.freshness.body_value)(ann)                                  | `ann.body` JSON-normalised — the value two annotations are compared by.                                                                                                                                               |
| [`count_walks`](_autosummary/nw.freshness.html.md#nw.freshness.count_walks)()                                    | Count the freshness walks run *in this context* inside the block (nw#240).                                                                                                                                            |
| [`fresh_equivalents`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_equivalents)(project_root, annotations, \*) | For each of `annotations`, the existing node it would only duplicate.                                                                                                                                                 |
| [`fresh_ids`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_ids)(project_root)                          | The ids of every annotation in the project the snapshot walk verifies fresh (parentless ones included: they are never stale) — nw#222.                                                                                |
| [`freshness_pass`](_autosummary/nw.freshness.html.md#nw.freshness.freshness_pass)()                                 | Share one freshness walk across many [`fresh_equivalents()`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_equivalents) lookups.                                                                                                    |
| [`is_verifiable_digest_scheme`](_autosummary/nw.freshness.html.md#nw.freshness.is_verifiable_digest_scheme)(scheme)              | Whether a trace recorded under `scheme` can still be verified.                                                                                                                                                        |
| [`own_inputs_current`](_autosummary/nw.freshness.html.md#nw.freshness.own_inputs_current)(project_root, ids)            | Of `ids`, those whose own recorded inputs still match the current ones.                                                                                                                                               |
| [`reference_value`](_autosummary/nw.freshness.html.md#nw.freshness.reference_value)(ann)                             | `ann.reference` in json mode — where two annotations are compared to sit (the default `reference_of` of [`fresh_equivalents()`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_equivalents), whose identity key sorts and dumps it). |
| [`stale_after`](_autosummary/nw.freshness.html.md#nw.freshness.stale_after)(project_root, changed_id)            | Return every annotation that `changed_id` actually invalidated.                                                                                                                                                       |
| [`stale_verdicts`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts)(project_root, changed_id)         | Classify every annotation downstream of `changed_id`.                                                                                                                                                                 |
| [`stale_verdicts_all`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts_all)(project_root)                 | Classify every derived annotation in the project — the snapshot form.                                                                                                                                                 |
| [`walk_count`](_autosummary/nw.freshness.html.md#nw.freshness.walk_count)()                                     | How many freshness walks this process has run — a supported counter for a host's "one walk per no-op re-run" guard (nw#222).                                                                                          |

### Classes

| [`FreshnessVerdict`](_autosummary/nw.freshness.html.md#nw.freshness.FreshnessVerdict)(annotation, is_stale, reason)   | Why one reachable annotation was judged stale (or not).                                                             |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------|
| [`WalkCounter`](_autosummary/nw.freshness.html.md#nw.freshness.WalkCounter)(cell)                                | The count [`count_walks()`](_autosummary/nw.freshness.html.md#nw.freshness.count_walks) yields: `int(counter)` or `counter.value`. |

### *class* nw.freshness.FreshnessVerdict(annotation, is_stale, reason, upstream_id=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Why one reachable annotation was judged stale (or not).

Emitted by [`stale_verdicts()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts). `reason` is one of the
`REASON_*` constants; `upstream_id` names the parent that decided it
when a single parent did, so “why is this stale?” has an answer that does
not require re-deriving the walk by hand.

### nw.freshness.STALE_REASONS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('generated-at-unknown', 'no-trace', 'digest-scheme-changed', 'trace-parents-differ', 'trace-unreadable', 'upstream-missing', 'upstream-stale', 'upstream-changed', 'provenance-cycle')*

Every reason that resolves to *stale*. `REASON_FRESH` is the only
verdict that does not, which is the invariant that keeps “unverifiable means
stale” true by construction rather than by review.

### *class* nw.freshness.WalkCounter(cell)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The count [`count_walks()`](_autosummary/nw.freshness.html.md#nw.freshness.count_walks) yields: `int(counter)` or `counter.value`.

### nw.freshness.all_stale(project_root)

Every annotation that is currently stale, regardless of cause.

[`stale_verdicts_all()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts_all) with the fresh verdicts dropped — the
snapshot counterpart of [`stale_after()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_after), and the primitive a
freshness indicator or a “regenerate everything stale” verb should sit
on instead of re-deriving its own definition of the word.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]

### nw.freshness.annotation_parent_ids(ann)

The **annotation** ids in `ann.provenance.was_derived_from`.

`was_derived_from` also holds 64-hex artifact asset ids (lacing#31,
written for declared input schemas since nw#55). Code that means “the
annotations this node was derived from” reads this half only — which is
what lets a node written before #55 (no asset refs) still match one
written after it.

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)]

### nw.freshness.body_value(ann)

`ann.body` JSON-normalised — the value two annotations are compared by.

A body built in memory is a python-mode dump (tuples, UUIDs) while one read
back from a store is what JSON gave it (lists, strings); the wire value is
the same and must compare equal. Keys are sorted, so key order is not a
difference either.

* **Return type:**
  [`object`](https://docs.python.org/3/builtins/functions.html#object)

### nw.freshness.count_walks()

Count the freshness walks run *in this context* inside the block (nw#240).

The scoped counterpart of [`walk_count()`](_autosummary/nw.freshness.html.md#nw.freshness.walk_count), for a host’s “one walk per
no-op re-run” guard when other threads of the process also walk: a
walk another thread runs is not counted, since the count rides a
[`contextvars`](https://docs.python.org/3/library/contextvars.html#module-contextvars) variable. A unit run on another thread is counted only
where that thread runs in a copy of this context (`contextvars.copy_context().run`,
`asyncio` tasks, `asyncio.to_thread`); a plain `threading.Thread` or
pool worker starts with an empty context and is not. Blocks nest: each
counts the walks inside it.

```pycon
>>> with count_walks() as n:
...     pass
>>> n.value
0
```

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`WalkCounter`](_autosummary/nw.freshness.html.md#nw.freshness.WalkCounter)]

### nw.freshness.fresh_equivalents(project_root, annotations, \*, value_of=<function body_value>, reference_of=<function reference_value>)

For each of `annotations`, the existing node it would only duplicate.

Returns one entry per input, in order: the stored annotation equivalent to
it, or `None` when there is none (write it). An existing node `E` is
equivalent to a new annotation `A` when **all** of these hold:

- same `tier`, same `body_schema_uri` and the same `reference`
  (where it sits — `reference_of`, by default [`reference_value()`](_autosummary/nw.freshness.html.md#nw.freshness.reference_value),
  the JSON-compared reference). Stricter than braidio’s original rule,
  deliberately: two outputs at different places are different nodes even
  when every other field agrees, and a missed reuse only costs a write.
  A host whose references carry no place, only a per-node token, passes
  `reference_of=lambda a: None` so the reference is not compared
  (nw#218);
- the same producer, `provenance.was_generated_by`
  (`transform:<name>@<impl_version>`): another Transform’s node is not
  this one’s output, and after an `impl_version` bump the old
  version’s node must not keep coming back — freshness does not see a
  changed Transform (this module’s docstring), so the key has to;
- the same **annotation** parents ([`annotation_parent_ids()`](_autosummary/nw.freshness.html.md#nw.freshness.annotation_parent_ids), as a
  set). Artifact parents (nw#55) are ignored: a node written before the
  declaration has none, and comparing them would refuse to reuse every
  such node. Freshness loses nothing by it — a declared asset id is read
  off a parent’s body, so replacing the artifact changes that parent’s
  value, which the walk below refuses;
- `value_of(E) == value_of(A)` — by default the whole body,
  JSON-normalised ([`body_value()`](_autosummary/nw.freshness.html.md#nw.freshness.body_value)). Generic on purpose: after a falaw
  cache hit the completed body *is* the earlier node’s body, while a
  genuinely new render carries a different artifact id and so is never
  equivalent. A caller comparing a *planned* value before execution
  (braidio’s `planned_value`, which drops output keys) passes its own;
- `E` is **verified fresh** by this module’s walk, with the same
  classification [`stale_verdicts_all()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts_all) gives it. Ids are not enough:
  a parent rewritten in place keeps its id, so a node derived from its
  old value has “the same parents” and is exactly the node that must not
  be reused (braidio#51). Unverifiable means stale here too: a node whose
  verifying trace is gone is never reused. A parentless `E` is never
  stale (the snapshot’s own rule), so it counts as fresh;
- `E.id != A.id`.

When several stored nodes qualify, the most recently generated one wins.

Only **stored** nodes are candidates. Two equivalent annotations in the
same call are matched against the graph, not against each other, so a
caller that writes the `None` entries writes both; a later call then
returns the newest of the two for each, so the result can name one node
twice.

**No lock** spans this read and the caller’s write: two executes racing
on the same outputs both find nothing and both write — exactly what
happened without reuse, and nothing worse.

**Cost.** The cheap filter runs first: one indexed `by_tier` read per
distinct tier, each stored node’s key computed once. The freshness walk
runs **at most once per call**, over the candidates that survived it, and
**not at all** when none did — so a first run, or a run whose outputs are
all new, pays nothing for this. Pass every annotation of one write batch
in a single call to share the walk. Inside a [`freshness_pass()`](_autosummary/nw.freshness.html.md#nw.freshness.freshness_pass), the
tier reads and the walk are shared **across calls** too, until the next
write. Read-only: nothing is written.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[`Annotation`], [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.freshness.fresh_ids(project_root)

The ids of every annotation in the project the snapshot walk verifies
fresh (parentless ones included: they are never stale) — nw#222.

Inside a [`freshness_pass()`](_autosummary/nw.freshness.html.md#nw.freshness.freshness_pass), answered from the pass’s held walk,
taking it when none is held yet, so a host choosing among candidates
(“the current episode”, “the freshest take”) shares the one walk its
[`fresh_equivalents()`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_equivalents) lookups use, and a write drops both. Outside a
pass, one walk per call. The set is shared within the pass: do not rely on
mutating it (it is a `frozenset`).

Parentless rows are in it too (imports, and nw’s sidecars: verifying
traces, unproduced-output records, the genre envelope), since nothing can
make them stale: use it for membership (“is this candidate fresh?”), not
as an inventory of fresh outputs.

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)]

### nw.freshness.freshness_pass()

Share one freshness walk across many [`fresh_equivalents()`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_equivalents) lookups.

While the pass is open, each project’s tier reads and its freshness walk
are taken once, on the first lookup that needs them, and reused by every
later lookup — until a write drops them. Opening a pass reads and walks
nothing, so it costs nothing to a run that never looks anything up.
`fan_out_execute()` opens one around its units,
which is what turns a K-unit re-run with `reuse_fresh_outputs` from K
walks into one (nw#209). Nested passes share the outermost one.

**Why a held walk stays valid** (braidio#171’s rule): a node’s freshness
is a function of its own parents, so *adding* a node changes no other
node’s verdict. What can change one is a write to an existing node, a
deletion, or a trace written later. So the held state is dropped by
nw’s write paths themselves, not by callers reporting their outputs — no
caller can forget to:

- every write-open of [`ProjectGraph`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph) (`add_annotation`
  and every entity upsert, `remove_annotation`, `backfill_traces`,
  a genre spec’s entity sync). Unproduced-output records (nw#44) do not:
  they are parentless sidecars no node derives from, at a tier no lookup
  reads;
- [`remove_annotations_with_traces()`](_autosummary/nw.graph.html.md#nw.graph.remove_annotations_with_traces) (also a storyboard
  re-save);
- [`nw.rewrite_values()`](_autosummary/nw.html.md#nw.rewrite_values).

[`collect_orphan_traces()`](_autosummary/nw.graph.html.md#nw.graph.collect_orphan_traces) does not: an orphan trace is
never consulted, so removing one changes no answer.

Not seen: a write that bypasses nw’s writers (a raw `store.add` /
`store.remove` on an opened store) or another process. Either can make
a held answer stale for the rest of the pass — the window that, without
a pass, is the one between a lookup and its write. A Transform that
writes behind nw’s back should not declare `reuse_fresh_outputs`.

State is per context (a [`contextvars`](https://docs.python.org/3/library/contextvars.html#module-contextvars) variable) and keyed by the
**resolved project root**: two projects in one pass never share it, two
storages over one root do, and a thread that did not inherit the context
sees no pass. Invalidation is not per context: a write in *any* thread
moves a process-wide write epoch, and a held walk older than the epoch
is discarded on its next use — so a request thread editing a shot while
a fan-out runs on a worker drops that fan-out’s walk too. It over-drops
(a write to one project drops every project’s held walk), which is safe.

Held answers are **shared objects**: the annotations a lookup returns
inside a pass may be the same instances later lookups return. Do not
mutate them.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

### nw.freshness.is_verifiable_digest_scheme(scheme)

Whether a trace recorded under `scheme` can still be verified.

A trace is checked under the scheme it was *recorded* under (lacing keeps
every released scheme computable), so a lacing upgrade does not turn old
traces stale. Only a scheme lacing does not know is unverifiable. Note
that a scheme whose digest depends on registered body schemas (v2) needs
the verifier to register the same `Derived` markers as the producer, or
the producer none (see `vouches` in the verdict walk, nw#179).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.freshness.own_inputs_current(project_root, ids)

Of `ids`, those whose own recorded inputs still match the current ones.

One step, where [`stale_verdicts_all()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts_all) follows the whole chain: a parent
that is itself out of date does not count against the row, only one whose
value differs from what the row recorded, or that is gone. (An artifact
parent’s id is the digest of its content, so it never differs, and it is not
looked up.) Left out of the answer: a row that cannot be verified (no trace,
an unknown time), one with no parents, and an id the project does not have.
Rows of a provenance cycle, which [`stale_verdicts_all()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts_all) calls stale, can
be in it.

For a caller that is bringing stale rows up to date and had to leave one
of them as it is. Everything below that row stays `upstream-stale`, though
nothing recorded has changed for it, and making it again may be paid for.

It knows only what was **recorded**: a producer that also reads something it
does not list in `was_derived_from` may well write another value.

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)]

### nw.freshness.reference_value(ann)

`ann.reference` in json mode — where two annotations are compared to
sit (the default `reference_of` of [`fresh_equivalents()`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_equivalents), whose
identity key sorts and dumps it).

* **Return type:**
  [`object`](https://docs.python.org/3/builtins/functions.html#object)

### nw.freshness.stale_after(project_root, changed_id)

Return every annotation that `changed_id` actually invalidated.

The freshness operation. `changed_id`’s descendants are walked and each
is checked against the upstream value digests it recorded when it was
written ([`nw.bodies.verifying_trace`](_autosummary/nw.bodies.verifying_trace.html.md#module-nw.bodies.verifying_trace)). A descendant whose recorded
inputs still match the current ones is **not** returned — that is the
early cutoff, and it is why this is not `descendants_of` under another
name. The full rule, and the four things it deliberately does not catch,
are in this module’s docstring.

The returned list does NOT include `changed_id` itself (it is the source
of the change, not a stale derivative).

`descendants_of` is unchanged and still answers the reachability
question — “what is downstream of this?” is legitimate and the two verbs
are no longer synonyms. Use [`stale_verdicts()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts) when you need the
*reason* a given annotation is in (or out of) this set.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]

### nw.freshness.stale_verdicts(project_root, changed_id)

Classify every annotation downstream of `changed_id`.

The explained form of [`stale_after()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_after): one verdict per reachable
annotation, stale or not, in a deterministic order (generation time, then
id). `changed_id` itself is never included — it is the source of the
change, not a derivative of it.

Use this when the *number* is being questioned. `stale_after` is the
same walk with the fresh verdicts dropped;
[`stale_verdicts_all()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts_all) is the same classification with no
`changed_id` — the whole-project snapshot.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`FreshnessVerdict`](_autosummary/nw.freshness.html.md#nw.freshness.FreshnessVerdict)]

### nw.freshness.stale_verdicts_all(project_root)

Classify every derived annotation in the project — the snapshot form.

The question a freshness *indicator* asks: “what is stale in this
project right now?”, with no `changed_id` to anchor on. Same
verifying-trace classification as [`stale_verdicts()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts), over a wider
frontier: every annotation with at least one provenance parent.

Two boundaries that are the point of this living here rather than each
consumer approximating it (nw#39):

- **Parentless annotations are never stale** and stay out of the walk —
  an imported screenplay must not read as stale forever. (nw-written
  verifying traces are parentless, so they stay out too.)
- **Upstream-stale recursion runs over the whole derived set.** The
  scoped walk only recurses into parents inside `reachable` (outside
  it a parent is by construction unaffected by the change); with no
  change there is no such boundary. The cycle guard covers termination.

**Legacy projects read all-stale, by design.** A derived annotation
written before verifying traces existed classifies `no-trace` →
stale, and unlike the scoped walk (which only surfaces it downstream
of an actual change) the snapshot reports it *always*, until it is
rewritten through the trace-writing path. A consumer replacing its own
weaker snapshot with this one is making a behavior change on pre-trace
projects, not installing a pure wrapper.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`FreshnessVerdict`](_autosummary/nw.freshness.html.md#nw.freshness.FreshnessVerdict)]

### nw.freshness.walk_count()

How many freshness walks this process has run — a supported counter
for a host’s “one walk per no-op re-run” guard (nw#222).

A walk is one classification of verdicts (what [`stale_verdicts()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts),
[`stale_verdicts_all()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts_all), [`fresh_ids()`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_ids) outside or first inside a
pass, and [`fresh_equivalents()`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_equivalents) without a held walk each run once).
Process-wide and monotonic: read it before and after, and compare. Walks
run by other threads count too: use [`count_walks()`](_autosummary/nw.freshness.html.md#nw.freshness.count_walks) for the walks of
this context alone (nw#240).

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)


# _autosummary/nw.inspect.html.md

# nw.inspect

QA helpers — typed reports about rendered shots.

A render finishing without an exception doesn’t mean it’s *right*. The v3
fixture in muvid_project rendered successfully but produced a 5.87s clip
when 8s were asked for. The four-second freeze in v4 was visible only by
extracting frames and md5’ing them. These reports surface those defects
without a manual ffprobe / ffmpeg dance.

Public surface:

- [`shot_report()`](_autosummary/nw.inspect.html.md#nw.inspect.shot_report) — duration, frozen-frame segments, audio-video offset,
  whether the output is the requested length.
- [`compose_report()`](_autosummary/nw.inspect.html.md#nw.inspect.compose_report) — same but for the final composed video; plus
  per-shot rollup, gaps between shots, freeze alerts.

Both return frozen Pydantic models for typed downstream use.

### Functions

| [`compose_report`](_autosummary/nw.inspect.html.md#nw.inspect.compose_report)(project, \*[, ...])       | Per-shot reports + final-compose inspection in one call.        |
|-------------------------------------------------------------------------------------------|-----------------------------------------------------------------|
| [`shot_report`](_autosummary/nw.inspect.html.md#nw.inspect.shot_report)(project, shot_id, \*[, ...]) | Inspect `shots/<shot_id>/output.mp4` and return a typed report. |

### Classes

| [`ComposeReport`](_autosummary/nw.inspect.html.md#nw.inspect.ComposeReport)(\*, output_path, has_final, ...)   | Inspection of the project-level final composed video.   |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------|
| [`FrozenSegment`](_autosummary/nw.inspect.html.md#nw.inspect.FrozenSegment)(\*, start_s, end_s)                | A run of consecutive frames whose pixels don't change.  |
| [`Gap`](_autosummary/nw.inspect.html.md#nw.inspect.Gap)(\*, after_shot_id, before_shot_id, ...)      | A gap on the timeline between two shots.                |
| [`ShotReport`](_autosummary/nw.inspect.html.md#nw.inspect.ShotReport)(\*, shot_id, output_path, ...[, ...]) | Inspection of one rendered shot.                        |

### *class* nw.inspect.ComposeReport(`*`, output_path, has_final, total_duration_s, target_duration_s, shots, gaps=())

Bases: `BaseModel`

Inspection of the project-level final composed video.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.inspect.FrozenSegment(`*`, start_s, end_s)

Bases: `BaseModel`

A run of consecutive frames whose pixels don’t change.

A short freeze (≤ 0.25s) is usually a model artifact; a long one (≥ 1s)
is almost always a bug — Hailuo Pro returning a too-short clip + a tpad
fallback that froze the last frame, etc.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.inspect.Gap(`*`, after_shot_id, before_shot_id, start_s, end_s)

Bases: `BaseModel`

A gap on the timeline between two shots.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.inspect.ShotReport(`*`, shot_id, output_path, duration_s, target_duration_s, duration_within_tolerance, has_video, has_audio, frame_count, fps, frozen_segments=(), freeze_total_s=0.0)

Bases: `BaseModel`

Inspection of one rendered shot.

#### *property* has_long_freeze *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Any freeze ≥ 1.0s is suspicious. Anything ≥ 0.5s is worth flagging.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### nw.inspect.compose_report(project, `*`, freeze_sample_fps=4.0, duration_tolerance_s=0.1)

Per-shot reports + final-compose inspection in one call.

* **Return type:**
  [`ComposeReport`](_autosummary/nw.inspect.html.md#nw.inspect.ComposeReport)

### nw.inspect.shot_report(project, shot_id, `*`, freeze_sample_fps=4.0, duration_tolerance_s=0.1)

Inspect `shots/<shot_id>/output.mp4` and return a typed report.

* **Parameters:**
  * **project** ([`Project`](_autosummary/nw.project.html.md#nw.project.Project)) – The [`nw.Project`](_autosummary/nw.html.md#nw.Project).
  * **shot_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The shot id.
  * **freeze_sample_fps** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – How many frames per second to extract for the
    freeze detector (default 4 fps; a freeze must hold across at
    least two consecutive samples to count).
  * **duration_tolerance_s** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Acceptable difference between actual and
    target duration before flagging.
* **Return type:**
  [`ShotReport`](_autosummary/nw.inspect.html.md#nw.inspect.ShotReport)
* **Returns:**
  A [`ShotReport`](_autosummary/nw.inspect.html.md#nw.inspect.ShotReport).


# _autosummary/nw.checks.html.md

# nw.checks

The checks nw itself ships — a small, honest default menu.

These are the three that need nothing nw does not already shell out to, and
they are here because each of them has already caught a real defect in a
finished film:

* **a missing stream** — a render that produced a video track and no audio, or
  an audio track and no video, and returned a path either way;
* **an encode that stopped early** — a ten-minute cut killed by the OOM killer
  two-thirds of the way through, whose container still reported the full
  duration, because the container takes its duration from the *audio* stream.
  Every duration check passed. Counting frames is what catches it;
* **a long freeze** — a model returning a too-short clip and a `tpad`
  fallback holding the last frame for four seconds, which looks exactly like a
  deliberate hold until you measure it.

They are registered at import of [`nw`](_autosummary/nw.html.md#module-nw), so they are on the menu. They are
not *run* by anything: see [`nw.validation`](_autosummary/nw.validation.html.md#module-nw.validation) on why validation is placed by
a caller and never assumed.

Every check here is built on [`nw.inspect`](_autosummary/nw.inspect.html.md#module-nw.inspect), which is the older, direct form
of the same knowledge. That module stays: a caller who wants one typed report
about one shot should keep calling `shot_report`. These wrap it for callers
who want a *selection* of checks scheduled and reported together.

### Functions

| [`as_path`](_autosummary/nw.checks.html.md#nw.checks.as_path)(target)           | The media file a target refers to.   |
|----------------------------------------------------------------------------|--------------------------------------|
| [`register_builtin_checks`](_autosummary/nw.checks.html.md#nw.checks.register_builtin_checks)() | Put nw's own checks on the menu.     |

### nw.checks.as_path(target)

The media file a target refers to.

Checks are handed whatever the caller validates. These built-ins want a
file, so they accept a path, a string, or anything with a `path` or
`output_path` attribute — and say so plainly when they get none, rather
than reporting a clean bill of health on something they never opened.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### nw.checks.register_builtin_checks()

Put nw’s own checks on the menu. Idempotent.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/nw.atomic_io.html.md

# nw.atomic_io

Small-file IO that a concurrent reader can never catch half-done (nw#243, nw#260).

nw’s stores (the shared media store’s registry, the host media catalog’s rows)
keep small JSON/text files that a writer replaces while readers poll them.
Three helpers, all through `dol.atomic`:

- [`write_text_atomic()`](_autosummary/nw.atomic_io.html.md#nw.atomic_io.write_text_atomic): temp file, then `os.replace`, so a reader sees
  the old text or the new, never a truncated file;
- [`copy_file_atomic()`](_autosummary/nw.atomic_io.html.md#nw.atomic_io.copy_file_atomic): a whole file copied into place the same way (a
  blob copied across filesystems), on dol’s uniquely named `O_EXCL` temp, so
  two copies of one blob at once never share a temp file;
- [`replace_retrying()`](_autosummary/nw.atomic_io.html.md#nw.atomic_io.replace_retrying): `os.replace` alone;
- [`read_text_retrying()`](_autosummary/nw.atomic_io.html.md#nw.atomic_io.read_text_retrying): a read.

Each retries a Windows sharing violation (a reader or writer holding the file
for an instant), the policy `retry=` (keyword-only; default
`dol.atomic.DFLT_RETRY`, which retries nothing off Windows, where the
same error means a real permission problem). A missing file is never retried.
Stdlib and dol only, so any module can use it.

### Functions

| [`copy_file_atomic`](_autosummary/nw.atomic_io.html.md#nw.atomic_io.copy_file_atomic)(src, dst, \*[, retry, ...])   | Copy `src` to `dst` atomically: a copy that fails half-way never leaves a short `dst`, and a reader holding `dst` is outlasted.   |
|-------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------|
| [`read_text_retrying`](_autosummary/nw.atomic_io.html.md#nw.atomic_io.read_text_retrying)(path, \*[, retry])          | `path`'s UTF-8 text, retried on a sharing violation.                                                                              |
| [`replace_retrying`](_autosummary/nw.atomic_io.html.md#nw.atomic_io.replace_retrying)(src, dst, \*[, retry])        | `os.replace(src, dst)`, retried on a sharing violation.                                                                           |
| [`write_text_atomic`](_autosummary/nw.atomic_io.html.md#nw.atomic_io.write_text_atomic)(path, text, \*[, retry])     | `text` (UTF-8) to `path` atomically; parent folders are created.                                                                  |

### nw.atomic_io.copy_file_atomic(src, dst, `*`, retry=None, chunk_bytes=1048576)

Copy `src` to `dst` atomically: a copy that fails half-way never
leaves a short `dst`, and a reader holding `dst` is outlasted. Times and
mode are copied after (best effort), as `shutil.copy2` would.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.atomic_io.read_text_retrying(path, `*`, retry=None)

`path`’s UTF-8 text, retried on a sharing violation.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.atomic_io.replace_retrying(src, dst, `*`, retry=None)

`os.replace(src, dst)`, retried on a sharing violation.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.atomic_io.write_text_atomic(path, text, `*`, retry=None)

`text` (UTF-8) to `path` atomically; parent folders are created.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/nw.batches.html.md

# nw.batches

nw.batches — many jobs, one handle: submit / status / wait / output / cancel.

An agent driving a 200-shot fan-out should not burn a turn per poll and track
N job ids (reelee#261 B). A **batch** is a small durable record beside the job
records (`<jobs_dirname>/batches/<batch_id>.json`: `batch_id`, the ordered
`job_ids`, a `label`, `created_at`). Everything else is \*computed from the
member jobs on read\* and never stored, so a batch cannot drift from its jobs:

- [`enqueue_batch()`](_autosummary/nw.batches.html.md#nw.batches.enqueue_batch) enqueues each item through [`nw.jobs.enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue), so
  idempotency, ETA, cost, heartbeat and the reaper stay per-job and unchanged.
  The `batch_id` is a pure function of the ordered job ids, so re-submitting
  the same batch returns the same batch (and, per job, the same live jobs).
- [`status()`](_autosummary/nw.batches.html.md#nw.batches.status) — counts per job status, summed cost, `done`.
- [`wait()`](_autosummary/nw.batches.html.md#nw.batches.wait) — blocks until every member is terminal or `timeout` elapses,
  then returns the current aggregate with `timed_out`. Distinct from
  [`status()`](_autosummary/nw.batches.html.md#nw.batches.status), which never blocks. Woken by the project’s [`nw.jobs.JobNotifier`](_autosummary/nw.jobs.html.md#nw.jobs.JobNotifier)
  > (job finish / cancel) and re-checking at `poll_s` regardless, because the
  > reaper and cross-process workers change a job without notifying anyone here.
- [`output()`](_autosummary/nw.batches.html.md#nw.batches.output) — a partially failed batch yields its successes *and* its
  failures, never an all-or-nothing error.
- [`estimate_batch()`](_autosummary/nw.batches.html.md#nw.batches.estimate_batch) — the cost gate: the sum of per-item
  [`nw.jobs.estimate()`](_autosummary/nw.jobs.html.md#nw.jobs.estimate); an unknown item makes the whole batch unknown and
  > therefore approval-requiring (`None` is never free).
- [`cancel_batch()`](_autosummary/nw.batches.html.md#nw.batches.cancel_batch) — cancels every non-terminal member (job cancel is
  idempotent and a no-op on a finished job).

Items are mappings `{"kind": ..., "params": {...}}` (optionally `label`,
`idempotency_key`, and `estimated_usd` — a host’s own price for that
member, kept out of its job id, nw#144); a batch-level `kind=` is the default for items that omit
one. Item identity should be semantic (see `nw.transforms.fanout`’s
`mapping_key`): the default idempotency key hashes `params`.

Cost gating of the *spender* (a per-caller cap) belongs to the host’s
`enqueue` door, exactly as for a single job; this module adds only the dry-run.

### Module Attributes

| [`BATCHES_DIRNAME`](_autosummary/nw.batches.html.md#nw.batches.BATCHES_DIRNAME)   | Sub-directory of `config.jobs_dirname` holding batch records.                                                    |
|--------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------|
| [`DEFAULT_POLL_S`](_autosummary/nw.batches.html.md#nw.batches.DEFAULT_POLL_S)    | How often [`wait()`](_autosummary/nw.batches.html.md#nw.batches.wait) re-reads the members when nothing notifies it. |
| [`MISSING`](_autosummary/nw.batches.html.md#nw.batches.MISSING)           | Status key for a member whose job record is gone (it will never finish).                                         |
| [`ITEM_KEYS`](_autosummary/nw.batches.html.md#nw.batches.ITEM_KEYS)         | [`nw.jobs.enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue)'s per-job arguments.          |

### Functions

| [`batch_id_for`](_autosummary/nw.batches.html.md#nw.batches.batch_id_for)(project, items, \*[, kind])           | The id [`enqueue_batch()`](_autosummary/nw.batches.html.md#nw.batches.enqueue_batch) would give these items, without enqueueing (nw#286).   |
|-----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------|
| [`cancel_batch`](_autosummary/nw.batches.html.md#nw.batches.cancel_batch)(project, batch_id, \*[, config])      | Cancel every non-terminal member, then return [`status()`](_autosummary/nw.batches.html.md#nw.batches.status).                       |
| [`enqueue_batch`](_autosummary/nw.batches.html.md#nw.batches.enqueue_batch)(project, items, \*[, kind, ...])     | Enqueue every item as a job and record the batch.                                                                              |
| [`estimate_batch`](_autosummary/nw.batches.html.md#nw.batches.estimate_batch)(project, items, \*[, kind, config]) | Dry-run gate for a whole batch, without enqueueing anything.                                                                   |
| [`get_batch`](_autosummary/nw.batches.html.md#nw.batches.get_batch)(project, batch_id, \*[, config])         | The stored batch record, or `None` if unknown.                                                                                 |
| [`output`](_autosummary/nw.batches.html.md#nw.batches.output)(project, batch_id, \*[, config])            | Per-outcome results, in batch order within each bucket.                                                                        |
| [`status`](_autosummary/nw.batches.html.md#nw.batches.status)(project, batch_id, \*[, config])            | Aggregate of the member jobs, computed now.                                                                                    |
| [`wait`](_autosummary/nw.batches.html.md#nw.batches.wait)(project, batch_id, timeout, \*[, ...])        | Block until the batch is done or `timeout` seconds pass (a hard cap).                                                          |

### Classes

| [`BatchRecord`](_autosummary/nw.batches.html.md#nw.batches.BatchRecord)(batch_id, job_ids, label, created_at)   | The durable part of a batch.   |
|------------------------------------------------------------------------------------------------------|--------------------------------|

### nw.batches.BATCHES_DIRNAME *= 'batches'*

Sub-directory of `config.jobs_dirname` holding batch records.

### *class* nw.batches.BatchRecord(batch_id, job_ids, label, created_at)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The durable part of a batch. Everything else is derived from the jobs.

### nw.batches.DEFAULT_POLL_S *= 0.25*

How often [`wait()`](_autosummary/nw.batches.html.md#nw.batches.wait) re-reads the members when nothing notifies it.

### nw.batches.ITEM_KEYS *= frozenset({'estimated_usd', 'idempotency_key', 'kind', 'label', 'params'})*

[`nw.jobs.enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue)’s per-job arguments.

* **Type:**
  A batch item’s keys

### nw.batches.MISSING *= 'missing'*

Status key for a member whose job record is gone (it will never finish).

### nw.batches.batch_id_for(project, items, `*`, kind=None)

The id [`enqueue_batch()`](_autosummary/nw.batches.html.md#nw.batches.enqueue_batch) would give these items, without enqueueing (nw#286).

Mirrors [`nw.jobs.job_id_for()`](_autosummary/nw.jobs.html.md#nw.jobs.job_id_for): items are validated exactly as
`enqueue_batch` validates them (so the same errors), then resolved to job
ids, with items resolving to one job collapsed, and the batch id derived
from those. A host that must return a live batch on a retry, before
re-pricing against an approved ceiling, asks this, then [`get_batch()`](_autosummary/nw.batches.html.md#nw.batches.get_batch).
Writes nothing and reads no store.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.batches.cancel_batch(project, batch_id, `*`, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Cancel every non-terminal member, then return [`status()`](_autosummary/nw.batches.html.md#nw.batches.status). Idempotent.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.batches.enqueue_batch(project, items, `*`, kind=None, label=None, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'), enqueue=None, \*\*enqueue_kwargs)

Enqueue every item as a job and record the batch. Never blocks.

`enqueue_kwargs` (`dispatch`, `on_event`, `secrets`,
`capture_context`, `backend`, `submitted_by`) go to each `enqueue`
call unchanged.
Every item is validated (keys, `kind` in `dispatch`, `units`) before
the first one launches, so a bad item leaves nothing running. Re-submitting
a batch that exists returns it without enqueueing.

`enqueue` (default [`nw.jobs.enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue), called with the same
arguments) is the seam for a host’s own single-job door, so a batch member
is enqueued exactly as a lone job would be. It must enqueue the job
the item names (it may add server-side params only if they do not change
the job id): a returned job whose id differs from the item’s raises
`ValueError` and no batch is recorded, because the record would point at
the wrong job. That is a host bug, so it is raised loudly, not repaired:
the members enqueued before it keep running, and a retry may relaunch the
ones that have finished (and bill them again). With a custom `enqueue`
and no `dispatch`, the up-front `kind`-in-`dispatch` check is
skipped: the door owns its dispatch, so it owns that check.

Items resolving to the same job collapse to one member (first position wins).
An `enqueue_kwargs` key that is also an item key ([`ITEM_KEYS`](_autosummary/nw.batches.html.md#nw.batches.ITEM_KEYS)), or
an item `estimated_usd` that a custom `enqueue` does not accept, raises
`TypeError` before anything launches, rather than on a later member
after the first ones are running.

* **Return type:**
  [`BatchRecord`](_autosummary/nw.batches.html.md#nw.batches.BatchRecord)

### nw.batches.estimate_batch(project, items, `*`, kind=None, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Dry-run gate for a whole batch, without enqueueing anything.

`{estimated_usd, has_unknown_costs, approval_threshold_usd,
requires_approval, n_items, items}`. `estimated_usd` is the sum of the
known per-item estimates and is `None` as soon as any item is unknown;
unknown forces approval. The threshold applies to the *batch* total, and a
single item that alone requires approval does too.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.batches.get_batch(project, batch_id, `*`, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

The stored batch record, or `None` if unknown.

* **Return type:**
  [`BatchRecord`](_autosummary/nw.batches.html.md#nw.batches.BatchRecord) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.batches.output(project, batch_id, `*`, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Per-outcome results, in batch order within each bucket.

`{succeeded: [{job_id, result}], failed: [{job_id, error, error_kind}],
cancelled: [{job_id}], pending: [{job_id, status}]}`; a vanished member is
listed under `failed` with `error_kind="missing"`. `None` if unknown.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.batches.status(project, batch_id, `*`, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Aggregate of the member jobs, computed now. `None` if the batch is unknown.

`{batch_id, label, total, counts, done, cost, timed_out: False}`. `counts`
has one entry per status present (plus [`MISSING`](_autosummary/nw.batches.html.md#nw.batches.MISSING)); `done` is True when
no member is queued/running/cancelling. `cost` carries the sums with their
honesty flags: `estimated_usd` is `None` if any member’s is unknown, and
`actual_is_lower_bound` is True if any member’s is.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.batches.wait(project, batch_id, timeout, `*`, poll_s=0.25, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Block until the batch is done or `timeout` seconds pass (a hard cap).

`timeout` must be >= 0. Wakes on job finish/cancel via the project’s [`nw.jobs.JobNotifier`](_autosummary/nw.jobs.html.md#nw.jobs.JobNotifier) (managed
backend only; a custom `backend=` falls back to the `poll_s` re-read).

Returns the [`status()`](_autosummary/nw.batches.html.md#nw.batches.status) aggregate with `timed_out` True when the cap hit
first, so a caller can loop on it. `None` if the batch is unknown.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/nw.bodies.html.md

# nw.bodies

Body schemas for nw’s project-graph annotations.

Importing this package registers the schemas with lacing so any annotation
with a matching `body_schema_uri` validates correctly. The schemas are:

- `annot://schema/section/v1`        — timeline section (verse, scene-1, …)
- `annot://schema/shot/v1`           — renderable visual unit
- `annot://schema/character-ref/v1`  — pointer to a character folder
- `annot://schema/environment-ref/v1` — pointer to an environment folder
- `annot://schema/decision/v1`       — provenance-rich decision log entry
- `annot://schema/render-result/v1`  — output of a render Transform
- `annot://schema/verifying-trace/v1` — upstream value digests, for early cutoff
- `annot://schema/unproduced-output/v1` — why a planned output was never
  produced (nw#44), retired by a later successful retry
- `annot://schema/genre-envelope/v1` — the resolved {genre, template, params}
  the project was created as (singleton per project)
- `annot://schema/narration-track/v1`, `annot://schema/sound-design-config/v1`,
  `annot://schema/sound-design/v1` — the inputs and output of the
  `narration_to_sound_design.foley` Transform (nw#190)

These are deliberately small and project-agnostic. Reelee will be able to
walk the same graph for freshness analysis (“what’s downstream of this
character description?”) without bespoke storage.

### Functions

| [`build_verifying_trace`](_autosummary/nw.bodies.html.md#nw.bodies.build_verifying_trace)(\*, for_annotation_id, ...)   | Build the trace annotation for one derived annotation, or `None`.   |
|------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------|

### Classes

| [`CharacterRefBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.CharacterRefBodyV1)(\*, name[, description, ...])   | Body of a character-ref annotation.                                          |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|
| [`DecisionBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.DecisionBodyV1)(\*, kind[, payload])                | Body of a decision annotation.                                               |
| [`EnvironmentRefBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.EnvironmentRefBodyV1)(\*, name[, description, ...]) | Body of an environment-ref annotation.                                       |
| [`GenreEnvelopeBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.GenreEnvelopeBodyV1)(\*, genre[, template, params]) | Body of the (singleton) genre-envelope annotation.                           |
| [`RenderResultBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.RenderResultBodyV1)(\*, shot_id, strategy[, ...])   | Body of a render-result annotation.                                          |
| [`SectionBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.SectionBodyV1)(\*, section_id[, label, ...])        | Body of a section annotation.                                                |
| [`ShotBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.ShotBodyV1)(\*, shot_id[, section_id, ...])         | Body of a shot annotation.                                                   |
| [`NarrationTrackBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.NarrationTrackBodyV1)(\*, audio_path[, ...])        | Body of a narration-track annotation: one audio file + its sentences.        |
| [`SoundDesignConfigBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.SoundDesignConfigBodyV1)(\*[, enabled, ...])        | Body of a sound-design-config annotation: the switch and the knobs.          |
| [`SoundDesignBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.SoundDesignBodyV1)(\*[, artifact_id, ...])          | Body of a sound-design annotation: the mix and everything published with it. |
| [`UnproducedOutputBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.UnproducedOutputBodyV1)(\*, transform_name[, ...])  | Body of an unproduced-output record.                                         |
| [`UpstreamDigestV1`](_autosummary/nw.bodies.html.md#nw.bodies.UpstreamDigestV1)(\*, annotation_id, value_digest)  | One `(upstream annotation, its value digest)` pair.                          |
| [`VerifyingTraceBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.VerifyingTraceBodyV1)(\*, for_annotation_id, ...)   | Body of a verifying-trace annotation.                                        |

### *class* nw.bodies.CharacterRefBodyV1(\*, name, description='', reference_image_urls=<factory>, costume='', age='', default_setting='', distinguishing_features=<factory>, palette_anchors=<factory>, do_not_do=<factory>)

Bases: `BaseModel`

Body of a character-ref annotation.

Every field beyond `name` is optional with a benign default, so dumps
written by any earlier version of this schema load unchanged — this is
an **additive** enrichment of v1, not a new version, and needs no
lacing migration.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.DecisionBodyV1(\*, kind, payload=<factory>)

Bases: `BaseModel`

Body of a decision annotation.

`kind` names the operation (e.g. `"render_shot"`, `"set_character_anchor"`,
`"clone_project"`). `payload` is a free-form dict so producers don’t
need a schema-versioned table per kind. If a kind earns a richer schema
later, it can graduate into its own body URI without disturbing this one.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.EnvironmentRefBodyV1(\*, name, description='', reference_image_urls=<factory>)

Bases: `BaseModel`

Body of an environment-ref annotation.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.GenreEnvelopeBodyV1(\*, genre, template=None, params=<factory>)

Bases: `BaseModel`

Body of the (singleton) genre-envelope annotation.

Field-for-field the `nw.genres.resolve_genre()` envelope, so the
persisted record and the creation-time contract can never drift apart.

#### as_envelope()

The plain `{genre, template, params}` dict
`nw.genres.resolve_genre()` returns (`params` a fresh dict).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.NarrationTrackBodyV1(`*`, audio_path, artifact_id=None, segments, segment_starts=None)

Bases: `BaseModel`

Body of a narration-track annotation: one audio file + its sentences.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.RenderResultBodyV1(`*`, shot_id, strategy, output_path='', artifact_id=None, duration_s=0.0, total_estimated_cost_usd=0.0)

Bases: `BaseModel`

Body of a render-result annotation.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.SectionBodyV1(`*`, section_id, label='', energy='', mood='')

Bases: `BaseModel`

Body of a section annotation.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.ShotBodyV1(\*, shot_id, section_id='', render_strategy='image_to_video', environment='', characters=<factory>, description='', camera='', framing='medium', notes='')

Bases: `BaseModel`

Body of a shot annotation.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.SoundDesignBodyV1(\*, artifact_id=None, duration_s=0.0, timeline=<factory>, events=<factory>, credits=<factory>, captions_vtt='', master_report=<factory>, notes=<factory>)

Bases: `BaseModel`

Body of a sound-design annotation: the mix and everything published with it.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.SoundDesignConfigBodyV1(`*`, enabled=True, max_events=6, master='podcast', commercial_ok=True, max_usd=None, allow_generate=True)

Bases: `BaseModel`

Body of a sound-design-config annotation: the switch and the knobs.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.UnproducedOutputBodyV1(`*`, transform_name, instance_id=None, call_index=None, upstream=(), output_kind='', status, reason='', error_type=None, blocked_by=())

Bases: `BaseModel`

Body of an unproduced-output record.

`status` mirrors `nw.transforms.fanout.UnitStatus`’s two
unproduced cases: `"failed"` (the call itself failed) or `"blocked"`
(an upstream call in the same plan failed first). `upstream` is stored
for the `call_index` fallback identity (see the module docstring); it
is not itself a sufficient key.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.UpstreamDigestV1(`*`, annotation_id, value_digest, excluded_paths=None)

Bases: `BaseModel`

One `(upstream annotation, its value digest)` pair.

Reading ignores fields it does not know (nw#180): an nw older than a
trace’s writer then still verifies it with what it understands, instead
of dropping the whole trace and reading its child stale. That is safe
only under the rule this format keeps: \*\*a field that changes what a
digest means bumps `digest_scheme``** (an unknown scheme is stale), so
an ignored field can only be one that refines verification, like
``excluded_paths`.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.VerifyingTraceBodyV1(`*`, for_annotation_id, digest_scheme, upstream=(), upstream_assets=())

Bases: `BaseModel`

Body of a verifying-trace annotation.

`digest_scheme` is recorded rather than assumed: lacing documents that
changing `VALUE_FIELDS` or the canonicalisation is a breaking
cache-invalidation event and bumps the scheme string. A trace written
under an older scheme is not comparable, so [`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness) treats
the mismatch as *unverifiable* (therefore stale) instead of comparing
digests that mean different things.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### nw.bodies.build_verifying_trace(`*`, for_annotation_id, parent_ids, upstream, asset_id)

Build the trace annotation for one derived annotation, or `None`.

* **Parameters:**
  * **for_annotation_id** ([`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)) – Id of the annotation being described.
  * **parent_ids** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Its `provenance.was_derived_from` — annotation ids
    (`UUID`) and artifact asset ids (64-hex `str`, nw#55).
    Duplicates are collapsed, order preserved.
  * **upstream** ([`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[`Annotation`]) – The resolved parent annotations. \*\*Must cover every
    annotation id in 

    ```
    ``
    ```

    parent_ids\`\`\*\* — a trace that omits a parent
    would let that parent change unnoticed. Asset ids need no
    resolving: they are recorded as they are.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The project’s asset id, for the sentinel reference.
* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[`Annotation`]
* **Returns:**
  The trace annotation, or `None` when there is nothing to verify
  (no parents) or the trace would be incomplete (a parent could not be
  resolved, or its value could not be digested). `None` is the safe
  answer in both cases: [`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness) reads *no trace* as
  *unverifiable*, so the annotation keeps today’s conservative
  reachability behaviour instead of being silently declared fresh.

### Modules

| [`character_ref`](_autosummary/nw.bodies.character_ref.html.md#module-nw.bodies.character_ref)         | Body schema for character refs — pointers to a character folder.     |
|-------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------|
| [`decision`](_autosummary/nw.bodies.decision.html.md#module-nw.bodies.decision)                   | Body schema for decision-log entries.                                |
| [`environment_ref`](_autosummary/nw.bodies.environment_ref.html.md#module-nw.bodies.environment_ref)     | Body schema for environment refs.                                    |
| [`genre_envelope`](_autosummary/nw.bodies.genre_envelope.html.md#module-nw.bodies.genre_envelope)       | Body schema for the project's resolved genre envelope.               |
| [`render_result`](_autosummary/nw.bodies.render_result.html.md#module-nw.bodies.render_result)         | Body schema for render results — the output of a render Transform.   |
| [`section`](_autosummary/nw.bodies.section.html.md#module-nw.bodies.section)                     | Body schema for timeline sections (verse, chorus, scene-1, …).       |
| [`shot`](_autosummary/nw.bodies.shot.html.md#module-nw.bodies.shot)                           | Body schema for shots — the renderable visual unit.                  |
| [`sound_design`](_autosummary/nw.bodies.sound_design.html.md#module-nw.bodies.sound_design)           | Body schemas for sound design over a narration track (nw#190).       |
| [`unproduced_output`](_autosummary/nw.bodies.unproduced_output.html.md#module-nw.bodies.unproduced_output) | Body schema for unproduced-output records — nw#44.                   |
| [`verifying_trace`](_autosummary/nw.bodies.verifying_trace.html.md#module-nw.bodies.verifying_trace)     | Body schema for verifying traces — what makes early cutoff possible. |


# _autosummary/nw.bodies.character_ref.html.md

# nw.bodies.character_ref

Body schema for character refs — pointers to a character folder.

URI: `annot://schema/character-ref/v1`

A character-ref is the project-level *pointer* at a character folder
(`characters/<name>/`). The folder holds the canonical card.json,
reference images, voice samples. The annotation’s body carries the
*identity-stable* description of the character — the facts that have to be
re-asserted in every prompt that depicts them (costume, palette,
distinguishing features) — while anything bulkier lives in the folder.

Why a body schema rather than just a project.json field: with this
annotation, reelee can answer “what’s downstream of this character”
across the whole graph without parsing project.json — the character-ref
annotation is the parent node in the provenance graph.

**One vocabulary across the ecosystem.** The stable-attribute fields below
are named to match `artful.schema.ModelSheet`, which already models the
same concepts for a *rendered* model sheet. A character-ref is the
textual/authorial side and a model sheet is the rendered side of the same
character, so `palette_anchors`, `distinguishing_features` and
`do_not_do` are deliberately identical in name *and* type. The one
concept that does **not** overlap is costume: `ModelSheet.costume_set`
maps a costume label to a *render-result annotation id*, whereas a
character-ref needs the costume as prose a prompt builder can inject —
hence `CharacterRefBodyV1.costume` (a `str`), not `costume_set`.
That is a difference of kind, not a naming drift.

### Classes

| [`CharacterRefBodyV1`](_autosummary/nw.bodies.character_ref.html.md#nw.bodies.character_ref.CharacterRefBodyV1)(\*, name[, description, ...])   | Body of a character-ref annotation.   |
|-----------------------------------------------------------------------------------------------------|---------------------------------------|

### *class* nw.bodies.character_ref.CharacterRefBodyV1(\*, name, description='', reference_image_urls=<factory>, costume='', age='', default_setting='', distinguishing_features=<factory>, palette_anchors=<factory>, do_not_do=<factory>)

Bases: `BaseModel`

Body of a character-ref annotation.

Every field beyond `name` is optional with a benign default, so dumps
written by any earlier version of this schema load unchanged — this is
an **additive** enrichment of v1, not a new version, and needs no
lacing migration.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/nw.bodies.decision.html.md

# nw.bodies.decision

Body schema for decision-log entries.

URI: `annot://schema/decision/v1`

A decision is a typed, project-local provenance record: which character
anchor was picked, which model overrode the default, why a shot was
retried. Today nw also writes them to `.nw/decisions.jsonl` for
quick tail-grepping; the canonical form is this annotation.

Decisions are stored as **timeless** annotations (no interval) under a
sentinel zero-duration MediaRef pointing at the project’s asset_id.
Reelee will surface them in inspector / network views as the audit
trail for “why did this come out this way?”.

### Classes

| [`DecisionBodyV1`](_autosummary/nw.bodies.decision.html.md#nw.bodies.decision.DecisionBodyV1)(\*, kind[, payload])   | Body of a decision annotation.   |
|----------------------------------------------------------------------------------------|----------------------------------|

### *class* nw.bodies.decision.DecisionBodyV1(\*, kind, payload=<factory>)

Bases: `BaseModel`

Body of a decision annotation.

`kind` names the operation (e.g. `"render_shot"`, `"set_character_anchor"`,
`"clone_project"`). `payload` is a free-form dict so producers don’t
need a schema-versioned table per kind. If a kind earns a richer schema
later, it can graduate into its own body URI without disturbing this one.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/nw.bodies.environment_ref.html.md

# nw.bodies.environment_ref

Body schema for environment refs.

URI: `annot://schema/environment-ref/v1`

Same pattern as character-ref: small project-level pointer at an
`environments/<name>/` folder.

### Classes

| [`EnvironmentRefBodyV1`](_autosummary/nw.bodies.environment_ref.html.md#nw.bodies.environment_ref.EnvironmentRefBodyV1)(\*, name[, description, ...])   | Body of an environment-ref annotation.   |
|-------------------------------------------------------------------------------------------------------|------------------------------------------|

### *class* nw.bodies.environment_ref.EnvironmentRefBodyV1(\*, name, description='', reference_image_urls=<factory>)

Bases: `BaseModel`

Body of an environment-ref annotation.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/nw.bodies.genre_envelope.html.md

# nw.bodies.genre_envelope

Body schema for the project’s resolved genre envelope.

URI: `annot://schema/genre-envelope/v1`

The persisted form of the creation envelope `nw.genres.resolve_genre()`
returns — `{genre, template, params}` — so “what genre/template/params
created this project?” stays answerable after the create call returns
(nw#32). Before this schema existed the envelope went to the *caller* and
nowhere else: reopen the project tomorrow and nothing in it said what genre
it was, so nothing downstream (planner scoping, genre presets on a later
run, a host aggregating another app’s genre) could be genre-conditioned.

## Why an annotation rather than a `ProjectSpec` field

`project.json` is deliberately round-trip-compatible with muvid’s
`ProjectSpec` for `schema_version=1` (nw#30), and its
`extra="ignore"` means a foreign reader’s load/save cycle would silently
*drop* an unmodelled genre key — failing quietly, the worst failure shape.
The graph is nw’s SSOT direction, carries provenance for free, and the
precedent ([`nw.bodies.decision`](_autosummary/nw.bodies.decision.html.md#module-nw.bodies.decision) — a timeless, project-local, typed
record under a sentinel zero-duration reference) already exists. Same
shape here, singleton per project: stored under the `genre-envelope`
tier, replaced in place on re-initialization.

`params` is the *resolved* payload — the effective values after template
and defaults merged — and stays opaque to the substrate, exactly as in
[`nw.genres.Template`](_autosummary/nw.html.md#nw.Template): the app that owns the genre gives it meaning.

### Classes

| [`GenreEnvelopeBodyV1`](_autosummary/nw.bodies.genre_envelope.html.md#nw.bodies.genre_envelope.GenreEnvelopeBodyV1)(\*, genre[, template, params])   | Body of the (singleton) genre-envelope annotation.   |
|-------------------------------------------------------------------------------------------------------|------------------------------------------------------|

### *class* nw.bodies.genre_envelope.GenreEnvelopeBodyV1(\*, genre, template=None, params=<factory>)

Bases: `BaseModel`

Body of the (singleton) genre-envelope annotation.

Field-for-field the `nw.genres.resolve_genre()` envelope, so the
persisted record and the creation-time contract can never drift apart.

#### as_envelope()

The plain `{genre, template, params}` dict
`nw.genres.resolve_genre()` returns (`params` a fresh dict).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/nw.bodies.render_result.html.md

# nw.bodies.render_result

Body schema for render results — the output of a render Transform.

URI: `annot://schema/render-result/v1`

A render-result records that a shot was rendered: which strategy ran, where
the output landed, the video `lacing.Artifact` it produced, and the
cost as quoted at plan time (`total_estimated_cost_usd` is an as-of figure,
never a current one — see its field description and [`nw.pricing`](_autosummary/nw.pricing.html.md#module-nw.pricing)). Its
`provenance.was_derived_from` includes the shot annotation’s id, so a
freshness traversal from the shot finds the render.

This is the `output_kind` of the render-strategy Transforms (see
`nw.transforms._adapters.render_strategy`). It is intentionally small —
the heavy data (the actual mp4) is the referenced Artifact, not the body.

### Classes

| [`RenderResultBodyV1`](_autosummary/nw.bodies.render_result.html.md#nw.bodies.render_result.RenderResultBodyV1)(\*, shot_id, strategy[, ...])   | Body of a render-result annotation.   |
|-----------------------------------------------------------------------------------------------------|---------------------------------------|

### *class* nw.bodies.render_result.RenderResultBodyV1(`*`, shot_id, strategy, output_path='', artifact_id=None, duration_s=0.0, total_estimated_cost_usd=0.0)

Bases: `BaseModel`

Body of a render-result annotation.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/nw.bodies.section.html.md

# nw.bodies.section

Body schema for timeline sections (verse, chorus, scene-1, …).

URI: `annot://schema/section/v1`

A section is a labeled span of a project’s master timeline. Sections are
typically non-overlapping but the schema doesn’t enforce that — apps can
encode their own constraints.

### Classes

| [`SectionBodyV1`](_autosummary/nw.bodies.section.html.md#nw.bodies.section.SectionBodyV1)(\*, section_id[, label, ...])   | Body of a section annotation.   |
|------------------------------------------------------------------------------------------------|---------------------------------|

### *class* nw.bodies.section.SectionBodyV1(`*`, section_id, label='', energy='', mood='')

Bases: `BaseModel`

Body of a section annotation.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/nw.bodies.shot.html.md

# nw.bodies.shot

Body schema for shots — the renderable visual unit.

URI: `annot://schema/shot/v1`

A shot is a timeline-locked visual unit with a render strategy and
references to the characters / environment in frame. The interval lives
on the annotation’s `lacing.MediaRef` (so it shares an interval
space with sections, lyric alignments, viseme tracks, and storyboard
panels).

The render output (`output.mp4`) is a separate `lacing.Artifact`
whose `provenance.was_derived_from` includes this shot’s annotation id.
That’s what enables reelee’s “what’s downstream of this shot?” queries.

### Classes

| [`ShotBodyV1`](_autosummary/nw.bodies.shot.html.md#nw.bodies.shot.ShotBodyV1)(\*, shot_id[, section_id, ...])   | Body of a shot annotation.   |
|-----------------------------------------------------------------------------------------------|------------------------------|

### *class* nw.bodies.shot.ShotBodyV1(\*, shot_id, section_id='', render_strategy='image_to_video', environment='', characters=<factory>, description='', camera='', framing='medium', notes='')

Bases: `BaseModel`

Body of a shot annotation.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/nw.bodies.sound_design.html.md

# nw.bodies.sound_design

Body schemas for sound design over a narration track (nw#190).

Three URIs, the inputs and the output of the `narration_to_sound_design.foley`
Transform (`nw.transforms.sound_design`):

- `annot://schema/narration-track/v1` — **one** narration audio file (a path
  relative to the project root; absolute and escaping paths are refused) and
  the sentence-level text it speaks, in render order. The minimal shape any genre
  with a voice track can produce; a host with its own narration schema
  (braidio’s `narration-render/v1`) subclasses the Transform and overrides its
  extraction methods instead of converting to this one.
- `annot://schema/sound-design-config/v1` — the switch and the knobs:
  `enabled`, `max_events` (per segment), `master` (the delivery profile)
  and `commercial_ok` (the rights intent). Defaults mirror `foley.score`’s;
  they are restated here as named constants because registering the Transform
  must not import foley (`nw[sound]` is an extra). A test pins them against
  foley’s signature when foley is installed.
- `annot://schema/sound-design/v1` — the result: the produced mix’s
  `artifact_id` (a FLAC in falaw’s content store) and duration, foley’s editable timeline (`SoundDesignTimeline.to_dict()`;
  re-render it with `foley.weave(narration, SoundDesignTimeline.from_dict(...))`
  without re-running selection), the per-event rationale, the credits that must
  be published with the output, SDH captions, the measured master report and
  foley’s notes (e.g. “word timings are estimates”).

`narration-track/v1` and `sound-design/v1` name their audio under
`artifact_id`; `nw.transforms.asset_refs` declares both, so a sound
design’s provenance carries the narration audio’s asset id beside the two
annotation ids.

### Module Attributes

| [`DFLT_MAX_EVENTS`](_autosummary/nw.bodies.sound_design.html.md#nw.bodies.sound_design.DFLT_MAX_EVENTS)     | foley's density cap per segment (`foley.score(max_events=6)`).   |
|----------------------------------------------------------------------|------------------------------------------------------------------|
| [`DFLT_MASTER`](_autosummary/nw.bodies.sound_design.html.md#nw.bodies.sound_design.DFLT_MASTER)         | foley's delivery profile (`foley.score(master="podcast")`).      |
| [`DFLT_COMMERCIAL_OK`](_autosummary/nw.bodies.sound_design.html.md#nw.bodies.sound_design.DFLT_COMMERCIAL_OK)  | commercial publishing (`foley.licensing.DEFAULT_INTENDED_USE`).  |
| [`DFLT_ALLOW_GENERATE`](_autosummary/nw.bodies.sound_design.html.md#nw.bodies.sound_design.DFLT_ALLOW_GENERATE) | a sound no library has may be generated (a paid fallback).       |

### Classes

| [`NarrationTrackBodyV1`](_autosummary/nw.bodies.sound_design.html.md#nw.bodies.sound_design.NarrationTrackBodyV1)(\*, audio_path[, ...])   | Body of a narration-track annotation: one audio file + its sentences.        |
|------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|
| [`SoundDesignBodyV1`](_autosummary/nw.bodies.sound_design.html.md#nw.bodies.sound_design.SoundDesignBodyV1)(\*[, artifact_id, ...])     | Body of a sound-design annotation: the mix and everything published with it. |
| [`SoundDesignConfigBodyV1`](_autosummary/nw.bodies.sound_design.html.md#nw.bodies.sound_design.SoundDesignConfigBodyV1)(\*[, enabled, ...])   | Body of a sound-design-config annotation: the switch and the knobs.          |

### nw.bodies.sound_design.DFLT_ALLOW_GENERATE *= True*

a sound no library has may be generated (a paid fallback).

* **Type:**
  foley’s default

### nw.bodies.sound_design.DFLT_COMMERCIAL_OK *= True*

commercial publishing
(`foley.licensing.DEFAULT_INTENDED_USE`). Stated, not deferred, so the graph
records which intent a mix was licence-checked under.

* **Type:**
  foley’s default rights intent

### nw.bodies.sound_design.DFLT_MASTER *= 'podcast'*

foley’s delivery profile (`foley.score(master="podcast")`).

### nw.bodies.sound_design.DFLT_MAX_EVENTS *= 6*

foley’s density cap per segment (`foley.score(max_events=6)`).

### *class* nw.bodies.sound_design.NarrationTrackBodyV1(`*`, audio_path, artifact_id=None, segments, segment_starts=None)

Bases: `BaseModel`

Body of a narration-track annotation: one audio file + its sentences.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.sound_design.SoundDesignBodyV1(\*, artifact_id=None, duration_s=0.0, timeline=<factory>, events=<factory>, credits=<factory>, captions_vtt='', master_report=<factory>, notes=<factory>)

Bases: `BaseModel`

Body of a sound-design annotation: the mix and everything published with it.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.sound_design.SoundDesignConfigBodyV1(`*`, enabled=True, max_events=6, master='podcast', commercial_ok=True, max_usd=None, allow_generate=True)

Bases: `BaseModel`

Body of a sound-design-config annotation: the switch and the knobs.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/nw.bodies.unproduced_output.html.md

# nw.bodies.unproduced_output

Body schema for unproduced-output records — nw#44.

URI: `annot://schema/unproduced-output/v1`

`TransformResult.failed` / `.blocked` (nw#25) carry a reason for a
planned output that was never produced, but only within the response that
produced them — reload the project and the hole is unexplained again. This
schema is the persisted record of that reason, written through
[`nw.graph.ProjectGraph.add_unproduced_output()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_unproduced_output) at the same choke point
`execute()` writes successes through
(`RenderStrategyTransform.execute` self-stamps the same way, since it
overrides `execute` and bypasses the base implementation).

## Why a sidecar tier rather than the output kind’s own schema

Reading the live registry, most output kinds already validate as an empty
skeleton — so nothing on the *write* side forces a new tier. The *read* side
decides it: several consumers (e.g. a retry planner) compute “already
produced” from rows carrying the output kind’s `body_schema_uri`. A
tombstone written under that URI would mark the failed unit \*\*already
produced\*\*, and a retry would never be planned again — turning a transient
failure into a permanent one. So this is its own tier, never borrowing the
output kind’s URI, exactly like [`nw.bodies.verifying_trace`](_autosummary/nw.bodies.verifying_trace.html.md#module-nw.bodies.verifying_trace) never
borrows its target’s.

## Identity and lifecycle

A record’s retirement/dedup key is **not** just `(transform_name,
upstream)` — two units of the same fan-out (different `mapping_key`, e.g.
two panels of the same beat) can share an identical upstream set, and
keying on upstream alone let one unit’s success retire an *unrelated* unit’s
still-outstanding record. The real key is:

- `(transform_name, instance_id, call_index)` when `instance_id` is
  known — the fan-out unit’s own
  `nw.transforms.fanout.work_item_instance_id()` (a pure function of
  > `(transform_name, mapping_key)`), threaded from

  `fan_out_execute()` through an `execute()`
  : implementation that accepts the `unit_instance_id` keyword (the same
    accepts-it-or-not seam `accepts_keyword()`
    already uses for `on_failure`). `call_index` still has to agree even
    here: a unit’s own plan can carry more than one call, and matching on
    `instance_id` alone would collapse two of that unit’s own outputs into
    one key;
- `(transform_name, call_index, upstream)` otherwise — `call_index` is
  this output’s position within its `execute()` call’s `skeleton` tuple,
  which disambiguates multiple outputs of one batch call that share
  identical upstream parents even with no fan-out involved. This fallback
  is still not a full identity: two DIFFERENT units run outside a fan-out
  (no `instance_id` threaded at all) with identical upstream parents and
  the same `call_index` still alias, and one succeeding retires the
  other’s record too — the residual version of the original bug, scoped to
  callers that never pass `unit_instance_id`.

[`add_unproduced_output()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_unproduced_output) **dedupes on this key**:
a second record for the same identity replaces the first rather than
accumulating — a unit failing twice must not leave a first-run reason
readable as a live blocker after the unit has since failed differently (or
the record is stale but still there). [`add_annotation()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_annotation)
retires (removes) any record matching a real output’s identity the moment
that output is written — a successful retry clears its own record.

\*\*A write that bypasses `add_annotation` — a raw `store.add` — leaves
its matching record in place.\*\* It reads back as a live blocker after
reload even though the output was, in fact, produced. Route every derived
write through [`add_annotation()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_annotation), as the module
docstring on [`nw.graph`](_autosummary/nw.graph.html.md#module-nw.graph) already requires for verifying traces.

## Two properties this schema deliberately shares with the verifying trace

1. **Parentless.** `was_derived_from` is empty; the link to what it
   describes runs through the body’s own identity fields instead. Wiring it
   as a provenance edge would put every record into its subject’s
   `descendants_of` set, and — worse — [`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness) would read
   matching digests as fresh, reporting a hole as verified-fresh.
2. **Excluded from freshness by construction.** Because it is parentless it
   never appears in any `descendants_of` walk, so `stale_verdicts_all` /
   `/api/freshness` are untouched and no lacing migration is owed. It is
   also excluded from [`nw.Project()`](_autosummary/nw.html.md#nw.Project)’s resumption-brief “last authored
   change” the same way (`nw.project._BOOKKEEPING_TIERS`) — it is written
   *after* the run it describes, not authored by the user.

## `reason` never carries raw exception text

The graph is exportable project data, and an exception’s `str()` can carry
a signed URL, a local path, or other operational detail that does not belong
in it. When the `FailedOutput` this record is built from carries an
`error`, [`add_unproduced_output()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_unproduced_output) stores a
fixed sentence plus `error_type` here and logs the original reason instead
(`logging.getLogger("nw.graph")`, at `WARNING`). A `reason` with no
`error` (e.g. a `"blocked"` output’s falaw-supplied human string, the
whole point of nw#25 —  *“skipped: no dialogue in this panel”*) is stored
as-is.

### Classes

| [`UnproducedOutputBodyV1`](_autosummary/nw.bodies.unproduced_output.html.md#nw.bodies.unproduced_output.UnproducedOutputBodyV1)(\*, transform_name[, ...])   | Body of an unproduced-output record.   |
|------------------------------------------------------------------------------------------------------|----------------------------------------|

### *class* nw.bodies.unproduced_output.UnproducedOutputBodyV1(`*`, transform_name, instance_id=None, call_index=None, upstream=(), output_kind='', status, reason='', error_type=None, blocked_by=())

Bases: `BaseModel`

Body of an unproduced-output record.

`status` mirrors `nw.transforms.fanout.UnitStatus`’s two
unproduced cases: `"failed"` (the call itself failed) or `"blocked"`
(an upstream call in the same plan failed first). `upstream` is stored
for the `call_index` fallback identity (see the module docstring); it
is not itself a sufficient key.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/nw.bodies.verifying_trace.html.md

# nw.bodies.verifying_trace

Body schema for verifying traces — what makes early cutoff possible.

URI: `annot://schema/verifying-trace/v1`

A **verifying trace** records, for one derived annotation, the \*content
digest\* each of its provenance parents had at the moment it was written:

```default
output annotation  X   was_derived_from = [A, B]
verifying trace    T   for_annotation_id = X
                       upstream = [(A, sha256…), (B, sha256…)]
```

`provenance.was_derived_from` alone says only *which* annotations X came
from. That makes freshness a reachability question — “A changed, so
everything reachable from A is suspect” — which is the *Make* cell of the
`Build Systems à la Carte` taxonomy and cannot cut off early. The digests
turn it into a **verifying-trace rebuilder** (Ninja / Shake / Salsa): when
A’s current value digest still equals the one X recorded, X is provably
unaffected and the walk stops there. See [`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness) for the query
side.

## Why a sidecar annotation rather than a field on `lacing.Provenance`

`lacing.Provenance` is `frozen` / `extra="forbid"` and the
envelope has no migration ladder — `lacing.schema.register_migration`
migrates **bodies**, keyed by `body_schema_uri`, and the persisted store
refuses to open at a different `SCHEMA_VERSION`. Adding a field there is a
real on-disk migration against live project data.

lacing stores `body` as free-form JSON validated by `body_schema_uri`,
and `register_body_schema` is public API nw already calls six times, so a
new *body* type costs nothing. [`nw.bodies.decision`](_autosummary/nw.bodies.decision.html.md#module-nw.bodies.decision) is the precedent —
a timeless, project-local, typed provenance record stored under a sentinel
zero-duration reference. This is the same shape with a typed payload.
(reeleehq/reelee#253 decision D6.)

## Two properties this schema deliberately has

1. **A trace is not a descendant of what it describes.** Its
   `was_derived_from` is empty and the link runs through the body’s
   `for_annotation_id` instead. Wiring it as a provenance edge would put
   every trace into its target’s `descendants_of` set — i.e. bookkeeping
   would show up in the user-facing freshness answer.
2. **A missing trace means “stale”, never “fresh”.** [`build_verifying_trace()`](_autosummary/nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.build_verifying_trace)
   returns `None` rather than a partial record when a parent cannot be
   resolved, and [`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness) treats an annotation with no usable
   trace exactly as today’s reachability walk does. That is what makes this
   change need no migration: every pre-existing annotation keeps its current
   behaviour.

### Functions

| [`build_verifying_trace`](_autosummary/nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.build_verifying_trace)(\*, for_annotation_id, ...)   | Build the trace annotation for one derived annotation, or `None`.                                                                                                                                                                                     |
|------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`digest_vouches`](_autosummary/nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.digest_vouches)(parent, recorded, \*, scheme)        | Whether `recorded` (a digest a trace stored under `scheme`, with the `excluded` paths it left out) still describes `parent`'s value.                                                                                                                  |
| [`recorded_exclusions`](_autosummary/nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.recorded_exclusions)(entry)                          | The `excluded_paths` an upstream entry (model or JSON dict) recorded, as a set of tuples; `None` when it recorded none (an older trace, or an unmarked schema).                                                                                       |
| [`upstream_entry`](_autosummary/nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.upstream_entry)(parent, \*, scheme)                  | The `value_digest` (and `excluded_paths`, when there are any) to record for `parent` under `scheme`: computed under exactly the `Derived` paths recorded beside it, so the two cannot disagree even if the schema registry changes mid-call (nw#180). |

### Classes

| [`UpstreamDigestV1`](_autosummary/nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.UpstreamDigestV1)(\*, annotation_id, value_digest)   | One `(upstream annotation, its value digest)` pair.   |
|------------------------------------------------------------------------------------------------------|-------------------------------------------------------|
| [`VerifyingTraceBodyV1`](_autosummary/nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.VerifyingTraceBodyV1)(\*, for_annotation_id, ...)    | Body of a verifying-trace annotation.                 |

### *class* nw.bodies.verifying_trace.UpstreamDigestV1(`*`, annotation_id, value_digest, excluded_paths=None)

Bases: `BaseModel`

One `(upstream annotation, its value digest)` pair.

Reading ignores fields it does not know (nw#180): an nw older than a
trace’s writer then still verifies it with what it understands, instead
of dropping the whole trace and reading its child stale. That is safe
only under the rule this format keeps: \*\*a field that changes what a
digest means bumps `digest_scheme``** (an unknown scheme is stale), so
an ignored field can only be one that refines verification, like
``excluded_paths`.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.bodies.verifying_trace.VerifyingTraceBodyV1(`*`, for_annotation_id, digest_scheme, upstream=(), upstream_assets=())

Bases: `BaseModel`

Body of a verifying-trace annotation.

`digest_scheme` is recorded rather than assumed: lacing documents that
changing `VALUE_FIELDS` or the canonicalisation is a breaking
cache-invalidation event and bumps the scheme string. A trace written
under an older scheme is not comparable, so [`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness) treats
the mismatch as *unverifiable* (therefore stale) instead of comparing
digests that mean different things.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### nw.bodies.verifying_trace.build_verifying_trace(`*`, for_annotation_id, parent_ids, upstream, asset_id)

Build the trace annotation for one derived annotation, or `None`.

* **Parameters:**
  * **for_annotation_id** ([`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)) – Id of the annotation being described.
  * **parent_ids** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Its `provenance.was_derived_from` — annotation ids
    (`UUID`) and artifact asset ids (64-hex `str`, nw#55).
    Duplicates are collapsed, order preserved.
  * **upstream** ([`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[`Annotation`]) – The resolved parent annotations. \*\*Must cover every
    annotation id in 

    ```
    ``
    ```

    parent_ids\`\`\*\* — a trace that omits a parent
    would let that parent change unnoticed. Asset ids need no
    resolving: they are recorded as they are.
  * **asset_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The project’s asset id, for the sentinel reference.
* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[`Annotation`]
* **Returns:**
  The trace annotation, or `None` when there is nothing to verify
  (no parents) or the trace would be incomplete (a parent could not be
  resolved, or its value could not be digested). `None` is the safe
  answer in both cases: [`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness) reads *no trace* as
  *unverifiable*, so the annotation keeps today’s conservative
  reachability behaviour instead of being silently declared fresh.

### nw.bodies.verifying_trace.digest_vouches(parent, recorded, `*`, scheme, excluded=None)

Whether `recorded` (a digest a trace stored under `scheme`, with the
`excluded` paths it left out) still describes `parent`’s value.

- Recorded exclusions `D'` that are a strict subset of today’s markers
  `D`: recompute under exactly `D'` (nw#180; `D' == D` is today’s
  digest, which the fallback checks). Equal means the bodies agree
  outside `D'`, hence outside `D`, which is all today’s digest counts.
  A `D'` with a path that is no longer marked is never used: that field
  counts now, and the producer did not digest it.
- Otherwise, or on a miss: `lacing.value_digest_matches`, today’s digest
  plus what a producer that knew no markers would have recorded (nw#179).

Neither is a wrong hit; what is left (a marker removed) is a spurious miss.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.bodies.verifying_trace.recorded_exclusions(entry)

The `excluded_paths` an upstream entry (model or JSON dict) recorded,
as a set of tuples; `None` when it recorded none (an older trace, or
an unmarked schema).

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)]

### nw.bodies.verifying_trace.upstream_entry(parent, `*`, scheme)

The `value_digest` (and `excluded_paths`, when there are any) to
record for `parent` under `scheme`: computed under exactly the
`Derived` paths recorded beside it, so the two cannot disagree even if
the schema registry changes mid-call (nw#180). JSON-ready, so the trace
builder and `nw.rewrite` record entries the same way.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)


# _autosummary/nw.compat.html.md

# nw.compat

What a plugin built against a newer nw checks before it registers (nw#164).

A genre plugin passes keywords to nw’s types (`GenreOp(invalidates=...)`,
nw#161). When the installed nw predates one of them, a missing *name* fails
`import nw` loudly, but a missing *keyword* fails as `TypeError: ...
unexpected keyword argument`, which names neither nw nor the fix. A plugin
often gets nw through a host that pins an older floor than the plugin’s own
extra, so this happens in practice.

[`require_fields()`](_autosummary/nw.compat.html.md#nw.compat.require_fields) asks the class, never a version number: an editable
checkout records a stale version, so a version compare would refuse a working
source tree. Call it before registering anything, so a refusal leaves no
half-registered genre behind:

```default
>>> from nw import GenreOp
>>> require_fields(GenreOp, ["name", "fn", "invalidates"])
>>> require_fields(GenreOp, {"name": "x", "teleport": True})
Traceback (most recent call last):
  ...
nw.compat.NwTooOldError: the installed nw's GenreOp takes no keyword 'teleport'; upgrade nw
```

`require_fields` itself is new, so a plugin that may meet an nw from before
it guards the import too; past that, the plugin’s nw floor only needs to
cover the nw that added `require_fields`:

```default
try:
    from nw import require_fields
except ImportError as e:  # an nw from before nw#164
    raise ImportError("myplugin needs a newer nw; install myplugin[nw]") from e
```

### Functions

| [`require_fields`](_autosummary/nw.compat.html.md#nw.compat.require_fields)(cls, fields, \*[, remedy])   | Raise [`NwTooOldError`](_autosummary/nw.compat.html.md#nw.compat.NwTooOldError) unless `cls` accepts every keyword in `fields` (names, or a mapping whose keys are the names).   |
|----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### Exceptions

| [`NwTooOldError`](_autosummary/nw.compat.html.md#nw.compat.NwTooOldError)   | The installed nw lacks something a plugin needs.   |
|------------------------------------------------------------------|----------------------------------------------------|

### *exception* nw.compat.NwTooOldError

Bases: [`ImportError`](https://docs.python.org/3/builtins/exceptions.html#ImportError)

The installed nw lacks something a plugin needs. An `ImportError`
because it is raised while the plugin is being imported and registered,
where an environment that cannot provide a dependency is reported.

### nw.compat.require_fields(cls, fields, `*`, remedy='upgrade nw')

Raise [`NwTooOldError`](_autosummary/nw.compat.html.md#nw.compat.NwTooOldError) unless `cls` accepts every keyword in
`fields` (names, or a mapping whose keys are the names).

The error names nw, the class, each missing keyword and `remedy` (say
which extra or floor carries the right nw). A class whose constructor
takes `**kwargs` accepts everything; a positional-only parameter is not
a keyword, so it does not count. A bare `str` is refused with
`TypeError`: iterated, it would blame nw for lacking each letter.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/nw.delivery.html.md

# nw.delivery

What a genre hands back when a human wants to *hold* what it made.

Every genre in the federation renders something a person eventually wants to watch,
hear, or send to a client. Getting those bytes from the server to that person is
split along ownership lines, and this module owns the vocabulary in the middle:

- **The genre owns resolution.** Given a caller and an artifact reference, which
  file is it, and is it theirs? Only the genre knows its own workspace layout.
- **The host owns transport.** Signing, expiry, streaming, the watch page. Only
  the host knows its public URL, its secret, and its route.
- **This module owns the noun they exchange** — [`Deliverable`](_autosummary/nw.delivery.html.md#nw.delivery.Deliverable) (and its
  sibling [`ProjectSummary`](_autosummary/nw.delivery.html.md#nw.delivery.ProjectSummary)) — plus the four functions that pin the seam:
  [`Resolver`](_autosummary/nw.delivery.html.md#nw.delivery.Resolver), [`Lister`](_autosummary/nw.delivery.html.md#nw.delivery.Lister), [`ProjectLister`](_autosummary/nw.delivery.html.md#nw.delivery.ProjectLister) and
  [`Organiser`](_autosummary/nw.delivery.html.md#nw.delivery.Organiser). A genre registers the ones it offers
  > (`resolve` is mandatory; see [`check_delivery_source()`](_autosummary/nw.delivery.html.md#nw.delivery.check_delivery_source)), and absence
  > of the rest is a capability declaration, never an error.

nw is where this belongs because it is the one package every genre already
reaches and which reaches none of them: `muvid`, `braidio` and `reelee` all
depend on nw, and nw imports no genre. A type owned by any one of them would make
the other two depend sideways.

## Why this module exists at all

It is the repair for a defect that shipped, and the shape of the defect is the
argument for the module. reelee typed its resolver seam `-> Path`; muvid’s
resolver returned its own `ResolvedArtifact` dataclass carrying the content
type and a human filename. Both were reasonable in isolation, both were tested,
and both test suites were green — because each tested only its own side. In
production the host did `Path(resolved).suffix` on muvid’s dataclass and raised
`TypeError`, so \*\*every music-video download 500’d, and had since the day it
was registered.\*\* Nobody saw it, because a separate gap meant no caller could
obtain a token for that genre in the first place: the failure was unreachable,
so it was invisible, so it persisted while a paying user rendered five videos he
could never retrieve.

Two rules follow, and they are the module’s whole reason to be:

1. **One type, defined once, imported by both sides.** A seam described in two
   places is two seams that agree by luck.
2. **The richer half wins.** muvid returned `content_type` and `filename`
   because the transport genuinely needs both — a bare `Path` forces the host
   to re-derive a media type it was already told, and to name the download after
   an opaque id. [`Deliverable`](_autosummary/nw.delivery.html.md#nw.delivery.Deliverable) keeps them.

## The speakable reference

`Deliverable.ref` is the field a human says out loud. A render id like
`b02fc05417ea` is unusable in conversation — you cannot ask for “a bit less
reverb on b02fc05417ea” — so a genre assigns each deliverable a short label like
`cut 4`, stable for the life of the artifact, and accepts it anywhere the raw
id is accepted. [`parse_ref()`](_autosummary/nw.delivery.html.md#nw.delivery.parse_ref) is the shared parser so every genre reads the
same spellings (`4`, `cut 4`, `cut-4`, `#4`) rather than each inventing
its own near-miss.

The reference is *per project*, not global: it rides alongside a `project_id`
everywhere it is used, which is what keeps it short enough to say.

```pycon
>>> parse_ref("cut 4")
4
>>> parse_ref("cut-12"), parse_ref("#3"), parse_ref("7")
(12, 3, 7)
>>> parse_ref("b02fc05417ea") is None    # a raw id, not an ordinal
True
>>> format_ref(4)
'cut 4'
```

## Authorization is the genre’s job, and it is not optional

A [`Resolver`](_autosummary/nw.delivery.html.md#nw.delivery.Resolver) receives the caller’s email and MUST refuse anything that is
not that caller’s. It raises `KeyError` for “no such artifact” and, where the
distinction is safe to reveal, `PermissionError` for “not yours”. Where the
workspace is already email-scoped the two are indistinguishable and `KeyError`
is the right answer for both — saying which would leak the existence of another
tenant’s work.

A resolver that forgets this turns a signed-URL route into a cross-tenant read
primitive, which is why the Protocol takes `email` as its first argument rather
than letting the host pass it as an afterthought.

### Module Attributes

| [`REF_WORD`](_autosummary/nw.delivery.html.md#nw.delivery.REF_WORD)           | The noun a genre uses when it labels a deliverable for a human ("cut 4").                                                                                                            |
|---------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`Lister`](_autosummary/nw.delivery.html.md#nw.delivery.Lister)             | `list_deliverables(email, project_id=None) -> list[Deliverable]` — the other half of "give me my work".                                                                              |
| [`ProjectLister`](_autosummary/nw.delivery.html.md#nw.delivery.ProjectLister)      | `list_projects(email) -> list[ProjectSummary]` — every project of this caller's in the genre, newest-modified first, INCLUDING projects that have never rendered.                    |
| [`PLACED_META_KEY`](_autosummary/nw.delivery.html.md#nw.delivery.PLACED_META_KEY)    | The `ProjectSummary.meta` key a guest genre sets on a row for a project a HOST placed in the caller's bucket (muvid#334): "this row is the host's placed project, listed by me too". |
| [`MAX_TITLE_LEN`](_autosummary/nw.delivery.html.md#nw.delivery.MAX_TITLE_LEN)      | The longest title [`check_title()`](_autosummary/nw.delivery.html.md#nw.delivery.check_title) accepts.                                                                                            |
| [`DELIVERY_FUNCTIONS`](_autosummary/nw.delivery.html.md#nw.delivery.DELIVERY_FUNCTIONS) | The four halves a genre may register, in the order a capability report prints.                                                                                                       |

### Functions

| [`drop_guest_placed_duplicates`](_autosummary/nw.delivery.html.md#nw.delivery.drop_guest_placed_duplicates)(summaries, \*, ...)   | `summaries` without the `host` rows a guest genre already listed (nw#231).   |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|
| [`parse_ref`](_autosummary/nw.delivery.html.md#nw.delivery.parse_ref)(text)                                    | The ordinal in a spoken reference, or `None` if it isn't one.                |
| [`format_ref`](_autosummary/nw.delivery.html.md#nw.delivery.format_ref)(n)                                      | The one spelling we print.                                                   |
| [`check_title`](_autosummary/nw.delivery.html.md#nw.delivery.check_title)(title)                                 | Validate and normalise a human-assigned title; `ValueError` if refused.      |
| [`caller_key`](_autosummary/nw.delivery.html.md#nw.delivery.caller_key)(email)                                  | The one normalisation of a caller identity, applied at the seam.             |
| [`safe_message`](_autosummary/nw.delivery.html.md#nw.delivery.safe_message)(exc)                                  | An exception's message, reduced to what is safe to show a caller.            |
| [`check_delivery_source`](_autosummary/nw.delivery.html.md#nw.delivery.check_delivery_source)(genre, entry)                | Refuse a malformed registration at wiring time, not at first call.           |

### Classes

| [`Deliverable`](_autosummary/nw.delivery.html.md#nw.delivery.Deliverable)(path, content_type, filename[, ...])   | A finished thing a person can watch, hear, or download.                               |
|-----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| [`Resolver`](_autosummary/nw.delivery.html.md#nw.delivery.Resolver)(\*args, \*\*kwargs)                       | `resolve(email, project_id, artifact_id) -> Deliverable` — a genre's half.            |
| [`ProjectSummary`](_autosummary/nw.delivery.html.md#nw.delivery.ProjectSummary)(project_id[, title, genre, ...])    | A project a caller has — whether or not it has ever rendered.                         |
| [`Organiser`](_autosummary/nw.delivery.html.md#nw.delivery.Organiser)(\*args, \*\*kwargs)                      | `organise(email, project_id, artifact_id, *, title=…, tags=…, note=…) -> Deliverable` |

### nw.delivery.DELIVERY_FUNCTIONS *= ('resolve', 'list', 'list_projects', 'organise')*

The four halves a genre may register, in the order a capability report
prints. `resolve` is mandatory — a genre that cannot resolve a claim
cannot be served at all. The rest are optional, and ABSENCE IS A CAPABILITY
DECLARATION, not a hole: the host answers “this genre does not support
that” (and may report it), never errors on it, and NEVER falls back to a
store of its own.

### *class* nw.delivery.Deliverable(path, content_type, filename, artifact_id='', project_id='', genre='', ref=None, title=None, duration_s=None, size_bytes=None, created_at=None, meta=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A finished thing a person can watch, hear, or download.

`path` is server-side and never leaves the host; it is what the transport
streams. Everything else exists so the host does not have to guess:

- `content_type` — what to serve it as. The genre knows; the host would
  otherwise re-derive it from a suffix.
- `filename` — what it should be called when it lands in someone’s
  Downloads folder. `music_video_test_02-cut-4.mp4` beats `b02fc05417ea`.
- `ref` — the speakable label (see [`format_ref()`](_autosummary/nw.delivery.html.md#nw.delivery.format_ref)).
- `artifact_id` — the stable, unambiguous id. `ref` is the convenience;
  this is the truth, and it is what a signed token is minted against.

The optional descriptive fields are what a listing surface renders, and what
lets a watch page say “10 seconds, 4.4 MB, made yesterday” without opening
the file.

#### *property* kind *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

`'video'`, `'audio'`, `'image'` or `'file'` — how to present it.

Derived from `content_type` so a genre never has to declare it twice.

```pycon
>>> Deliverable(Path('a.mp4'), 'video/mp4', 'a.mp4').kind
'video'
>>> Deliverable(Path('a.mp3'), 'audio/mpeg', 'a.mp3').kind
'audio'
>>> Deliverable(Path('a.pdf'), 'application/pdf', 'a.pdf').kind
'file'
```

#### *property* label *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The best short name for a human — the ref if it has one, else the id.

```pycon
>>> Deliverable(Path('a.mp4'), 'video/mp4', 'a.mp4', ref='cut 4').label
'cut 4'
>>> Deliverable(Path('a.mp4'), 'video/mp4', 'a.mp4', artifact_id='b02f').label
'b02f'
```

#### meta *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

Genre-specific extras a listing or watch page may show. Free-form on
purpose — the host renders what it recognises and ignores the rest, so a
genre can enrich its own surface without a change here.

### nw.delivery.Lister

`list_deliverables(email, project_id=None) -> list[Deliverable]` — the other
half of “give me my work”. Without it a reference is undiscoverable: the user
can only name a deliverable they still remember. `project_id=None` means
every project of that caller’s in this genre.

alias of `Callable`[[…], `list[Deliverable]`]

### nw.delivery.MAX_TITLE_LEN *= 120*

The longest title [`check_title()`](_autosummary/nw.delivery.html.md#nw.delivery.check_title) accepts. Long enough for a real
episode title, short enough to render in one listing row.

### *class* nw.delivery.Organiser(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

`organise(email, project_id, artifact_id, *, title=…, tags=…, note=…) -> Deliverable`

The seam’s fourth function: rename, tag and annotate a DELIVERABLE, owned
by whoever assigns `Deliverable.ref` — never by the host. A
host-owned label store is refused on the record (the asset-surfaces ADR
§3.3): it mints a second naming vocabulary the resolvers cannot resolve,
so the very name a page taught the user would fail in the download tool.
Keeping naming genre-side is what makes names resolvable, because the same
code owns the write and the lookup.

This function arrives ONLY on the authenticated tool path. The signed
download token stays read-only (ADR §3.4) — it is a forwardable bearer
credential, safe precisely because it authorises reading one artifact and
nothing else. Which is why the Protocol takes `email` first and
authorizes exactly as [`Resolver`](_autosummary/nw.delivery.html.md#nw.delivery.Resolver) does, before anything is written.

The durability contract — each guarantee one a real genre can keep:

- **\`\`artifact_id\`\` never changes, and files are never renamed or
  moved.** The id is what a signed token is minted against, and some
  locations are load-bearing (braidio’s episode path is recorded in the
  annotation graph). A flat-set genre whose id is the file stem persists
  naming in a genre-owned sidecar, NOT by renaming the file — a rename is
  also how naming becomes destruction (`os.rename` silently replaces an
  existing target).
- **An accepted title resolves.** After `organise(..., title=T)`
  succeeds, the genre’s own `resolve` accepts `T` for this
  deliverable. Titles pass [`check_title()`](_autosummary/nw.delivery.html.md#nw.delivery.check_title), and a collision with an
  existing name in the genre’s namespace raises `ValueError` naming the
  holder. A genre whose `ref` IS its title mirrors the accepted title
  into `ref` — the label follows the rename; the id still does not.
- **Partial update, all-or-nothing.** `None` means “leave unchanged”;
  `""` clears the title or note, `[]` clears tags (replaced whole,
  never merged — read-modify-write is the caller’s). A field the genre
  cannot persist raises `ValueError` naming it, and nothing is written.
- **The return is a receipt, not an echo**: the Deliverable AS RE-READ
  from storage after the write, so the caller sees exactly what every
  later listing will — a genre that cannot re-read its own write has a
  durability bug this makes visible immediately.
- **\`\`tags\`\` and \`\`note\`\` surface in the returned Deliverable’s \`\`meta\`\`
  under the parameter’s own names** (`meta["tags"]`, `meta["note"]`).
  The spelling is pinned HERE, in the seam, so the write side and every
  listing renderer read one vocabulary.

Raises `KeyError` (host: 404) when nothing resolves, `PermissionError`
(403) where “not yours” is safe to reveal, `ValueError` (400) when a
requested change is refused. Deliberately NO delete: retrievability, cost
and destruction are three separate predicates, and destruction does not
ride a naming function — it would be a separately gated fifth function.

### nw.delivery.PLACED_META_KEY *= 'nw.placed'*

The `ProjectSummary.meta` key a guest genre sets on a row for a project a
HOST placed in the caller’s bucket (muvid#334): “this row is the host’s
placed project, listed by me too”. [`drop_guest_placed_duplicates()`](_autosummary/nw.delivery.html.md#nw.delivery.drop_guest_placed_duplicates)
reads it as a hint, never a verdict (nw#279). A guest sets
`meta[PLACED_META_KEY] = True` (exactly `True`), importing this constant
rather than re-spelling the key. The key is namespaced because genres
already use a bare `"placed"` for a count in their stage stats.

### nw.delivery.ProjectLister

`list_projects(email) -> list[ProjectSummary]` — every project of this
caller’s in the genre, newest-modified first, INCLUDING projects that have
never rendered. The genre is implicit: registration is per-genre, and the
host stamps the registry key onto any row whose `genre` arrives blank.

The error contract, stated once so no genre re-invents it: an empty list is
a POSITIVE CLAIM — “nothing exists under this exact [`caller_key()`](_autosummary/nw.delivery.html.md#nw.delivery.caller_key)” —
and an infrastructure failure must RAISE. The host surfaces a raise as a
per-genre problems entry; it never folds one into an empty result, because
a listing that silently omits a genre can honestly report “you have made
nothing” to a caller with work on disk (the `except: continue` defect).
A lister that degrades its own errors to `[]` rebuilds that defect one
layer down, where the host can no longer see it.

Two boundaries a lister must keep: it MUST NOT create a workspace directory
just to list it — emptiness is the only signal there is, and minting the
directory corrupts it (whether an empty answer means “no work” or “never
seen this caller” is the HOST’s copy to write, with the host’s knowledge of
the allowlist). And rows are the caller’s OWN projects; a genre MAY include
rows shared with the caller if it marks them (`meta["access"]="shared"`).

The keyword `after=` is RESERVED for a future pagination cursor — a genre
must not define it to mean anything else.

alias of `Callable`[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], `list[ProjectSummary]`]

### *class* nw.delivery.ProjectSummary(project_id, title='', genre='', created_at=None, modified_at=None, deliverable_count=None, meta=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A project a caller has — whether or not it has ever rendered.

[`Lister`](_autosummary/nw.delivery.html.md#nw.delivery.Lister) enumerates finished work, which means a footage project
with a song and twelve clips and no cut yet is invisible to every surface
in the system (reelee#333). This is the row that makes it findable.

Every existing workspace lister computes an mtime to sort by and then
throws it away — forcing a host that merges several genres’ listings to
re-guess an order it was already told. The richer half wins, so
`modified_at` stays, and `created_at` with it (every manifest already
records it; only the row dropped it).

`deliverable_count` is three-valued on purpose: `None` means “not
counted” (counting may cost a walk the genre chose not to pay), `0`
means counted and genuinely renderless — the project a surface must show
as “no cut yet” rather than omit. `meta` is the same escape valve
[`Deliverable.meta`](_autosummary/nw.delivery.html.md#nw.delivery.Deliverable.meta) is: the host renders what it recognises and
ignores the rest. A genre with internal drawers stamps a disambiguator
there (muvid: `{"muvid_genre": "footage"}`), because one genre
registration may span several workspaces and a `project_id` may appear
in more than one — hosts must not key merged rows by
`(genre, project_id)` alone.

#### *property* label *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The best short name for a human — the title if it has one, else the id.

```pycon
>>> ProjectSummary("we_ll_see", "We'll See").label
"We'll See"
>>> ProjectSummary("we_ll_see").label
'we_ll_see'
```

### nw.delivery.REF_WORD *= 'cut'*

The noun a genre uses when it labels a deliverable for a human (“cut 4”).
One word, so the label stays short enough to say in the middle of a sentence.

### *class* nw.delivery.Resolver(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

`resolve(email, project_id, artifact_id) -> Deliverable` — a genre’s half.

`artifact_id` may be a raw id OR a reference the genre accepts (see
[`parse_ref()`](_autosummary/nw.delivery.html.md#nw.delivery.parse_ref)); resolving both is the genre’s job, because only it knows
the ordering that gives `cut 4` its meaning.

Raises `KeyError` when nothing resolves (the host answers 404) and
`PermissionError` when it resolves but is not the caller’s (403). Never
let a server path escape in the message.

### nw.delivery.caller_key(email)

The one normalisation of a caller identity, applied at the seam.

Bucket keys are lowercased OAuth emails, and workspaces are created
lazily — so a caller who arrives as `Noel@Example.com` after months as
`noel@example.com` would silently mint a second, empty bucket, and their
entire body of work would vanish from every listing with no error. Two
normalisations that almost agree are two buckets; this is the one.

Hosts SHOULD route every seam call through it. It is offered, not
retroactively demanded: existing callers normalise where they already do,
and converge here as they touch those sites.

```pycon
>>> caller_key("  Noel@Example.COM ")
'noel@example.com'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.delivery.check_delivery_source(genre, entry)

Refuse a malformed registration at wiring time, not at first call.

The registration map — `{genre: {"resolve": fn, "list": fn,
"list_projects": fn, "organise": fn}}` — is assembled by hand in the
deployment repo, which makes it the luckiest point of the whole seam: a
key typo’d `"list_project"` does not fail, it silently disables the
capability for that genre, and an unreachable failure is an invisible one
(this module’s founding story). Call this on each entry when building the
map; it returns the entry unchanged so it composes inline.

**This is a pure shape check and must stay one** — no I/O, no imports, no
runtime state — so a deployment repo’s CI can run it over the assembled
map and catch the typo *before* the boot-time raise ever fires. The raise
is the backstop, not the detector; growing a check here that needs a live
store would put the whole-connector blast radius back.

Release-ordering corollary: a new key ships HERE before any genre
registers it, or an older nw on the box refuses a newer genre’s honest
registration.

```pycon
>>> entry = {"resolve": lambda e, p, a: None}
>>> check_delivery_source("g", entry) is entry
True
>>> check_delivery_source("g", {"list_project": None})
Traceback (most recent call last):
...
ValueError: unknown delivery-source keys for genre 'g': ['list_project'] (known: ['resolve', 'list', 'list_projects', 'organise'])
>>> check_delivery_source("g", {})
Traceback (most recent call last):
...
ValueError: delivery source for genre 'g' has no 'resolve' — a genre that cannot resolve a claim cannot be served
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.delivery.check_title(title)

Validate and normalise a human-assigned title; `ValueError` if refused.

The shared half of the naming rule, so every genre refuses the same
spellings rather than each inventing its own near-miss:

- **Never ref-shaped.** A title the shared parser reads as an ordinal
  (`"cut 4"`, `"#7"`, `"12"`) is refused everywhere — a resolver
  that tries [`parse_ref()`](_autosummary/nw.delivery.html.md#nw.delivery.parse_ref) first (muvid’s does today; any genre may
  tomorrow) would shadow it forever, so the user would have renamed their
  work into a name that resolves to a *different* artifact.
- **Never path-shaped.** No separators, no `.`/`..`, no control
  characters — a title participates in resolution, so it inherits the
  same hostility to traversal as any other id.

The OTHER half — “does this collide with an existing artifact_id, title
or filename in the genre’s own namespace?” — is the genre’s, because only
the genre knows its namespace. The contract there: a collision raises
`ValueError` naming the current holder, never silently reassigns.

This governs titles assigned through [`Organiser`](_autosummary/nw.delivery.html.md#nw.delivery.Organiser); genre CREATE
paths keep their own (often looser) rules, so a render *created* as
`"12"` may exist that `organise` would refuse to assign — asymmetric,
and deliberate: organise is the door new names arrive through.

```pycon
>>> check_title("  The Slow Open ")
'The Slow Open'
>>> check_title("cut 4")
Traceback (most recent call last):
...
ValueError: 'cut 4' reads as a reference; pick a name that is not 'cut <n>', '#<n>' or a bare number
>>> check_title("a/b")
Traceback (most recent call last):
...
ValueError: a title cannot contain path separators or control characters
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.delivery.drop_guest_placed_duplicates(summaries, `*`, host, genre_of, owner_of)

`summaries` without the `host` rows a guest genre already listed (nw#231).

A host that creates a guest genre’s project in the caller’s own bucket
(reelee placing a `music_video`) lists it from its own lister, and so does
the guest’s lister when it reads placed projects (muvid#296): one project,
two rows. Every aggregator over [`ProjectLister`](_autosummary/nw.delivery.html.md#nw.delivery.ProjectLister) s needs the same merge,
so it is here. A `host` row (`genre == host`) is dropped when a guest
row (any other `genre`) carries the same `project_id` and either:

- `owner_of(genre_of(project_id))` is that guest’s genre: the project’s
  recorded genre belongs to it, so it is not a host project that merely
  shares an id; or
- the recorded genre is unknown (`genre_of` returns nothing, e.g. an
  envelope that predates the mirror) and that guest row is marked placed
  (`meta[PLACED_META_KEY] is True`): the mark stands in for a missing
  read. A mark never overrides a recorded genre that is not the guest’s:
  a genuine host project is kept. `genre_of` maps a `project_id` to its genre slug, e.g.
  `lambda pid: (nw.project_genre(projects_dir / pid) or {}).get("genre")`
  ([`nw.project_genre()`](_autosummary/nw.html.md#nw.project_genre) returns the envelope and opens no graph);
  `owner_of` maps a slug to the genre (registry key) that lists it.

Only colliding host rows cost a `genre_of` call. Order is kept. Assumes
the host lists a caller’s placed projects from one folder (the
`register_caller_projects_dir` locator), so a colliding `project_id` is
one project: a host that lists several drawers must pre-filter its rows,
since every colliding host row is dropped. Rows must carry their genre (the
host stamps a blank one, per [`ProjectLister`](_autosummary/nw.delivery.html.md#nw.delivery.ProjectLister)).

```pycon
>>> rows = [ProjectSummary("p1", genre="host"), ProjectSummary("p1", genre="guest",
...         meta={PLACED_META_KEY: True}), ProjectSummary("p2", genre="host")]
>>> [(r.project_id, r.genre) for r in drop_guest_placed_duplicates(
...     rows, host="host", genre_of=lambda i: None, owner_of=lambda g: None)]
[('p1', 'guest'), ('p2', 'host')]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ProjectSummary`](_autosummary/nw.delivery.html.md#nw.delivery.ProjectSummary)]

### nw.delivery.format_ref(n)

The one spelling we print. Input is permissive; output never varies.

```pycon
>>> format_ref(1), format_ref(42)
('cut 1', 'cut 42')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.delivery.parse_ref(text)

The ordinal in a spoken reference, or `None` if it isn’t one.

`None` is the signal to fall through to treating the input as a raw
artifact id — which is why this never raises: “not an ordinal” is an
ordinary, expected answer, not an error.

```pycon
>>> parse_ref("cut 4"), parse_ref("CUT4"), parse_ref(" cut - 4 ")
(4, 4, 4)
>>> parse_ref("#11"), parse_ref("11")
(11, 11)
>>> parse_ref("b02fc05417ea") is None, parse_ref("") is None
(True, True)
```

Zero and negatives are not references — deliverables are numbered from 1, so
accepting `cut 0` would resolve to a neighbour under a naive index:

```pycon
>>> parse_ref("cut 0") is None
True
```

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.delivery.safe_message(exc)

An exception’s message, reduced to what is safe to show a caller.

The seam’s exception vocabulary — `KeyError` / `PermissionError` /
`ValueError` — passes through, because genre authors keep those
messages path-free BY CONTRACT (never let a server path escape in the
message; it is stated on [`Resolver`](_autosummary/nw.delivery.html.md#nw.delivery.Resolver) and it binds every seam
function). Anything else — an `OSError` proudly carrying a server path
— is reduced to its type name: a per-genre problems entry renders in a
tool response a non-developer reads. So is a `PermissionError` the
operating system raised, which its `errno` or `filename` tells from one
a genre wrote, and any message that names a server path: a store may raise
a `KeyError` with the text of the `OSError` it met.

```pycon
>>> safe_message(KeyError("no render named 'x'"))
'KeyError: "no render named \'x\'"'
>>> safe_message(OSError("[Errno 13] /somewhere/private/thing.mp3"))
'OSError'
>>> safe_message(PermissionError(13, "Permission denied", "/somewhere/private"))
'PermissionError'
>>> safe_message(KeyError("No such file: '/somewhere/private/thing.mp3'"))
'KeyError'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/nw.experiment.html.md

# nw.experiment

Experiment helpers — clone projects, apply operations across siblings.

Replaces the bash glue from the muvid_project run:

- `cp -r the_bells the_bells_v1_lipsync; cp -r the_bells the_bells_v2_…`
  becomes [`clone_project()`](_autosummary/nw.experiment.html.md#nw.experiment.clone_project) calls in a Python loop, with typed
  control over what’s preserved vs. reset.
- `for v in v1 v2 v3 v4; do muvid script-apply …; done` becomes
  [`apply_to_projects()`](_autosummary/nw.experiment.html.md#nw.experiment.apply_to_projects).

The “compare four interpretations” workflow is now a first-class feature
rather than a shell pipeline.

### Functions

| [`apply_to_projects`](_autosummary/nw.experiment.html.md#nw.experiment.apply_to_projects)(roots, fn, \*[, parallel])   | Apply `fn` to each project at `roots` and collect the results.   |
|-------------------------------------------------------------------------------------------------|------------------------------------------------------------------|
| [`clone_project`](_autosummary/nw.experiment.html.md#nw.experiment.clone_project)(src_root, dst_root, \*[, ...])   | Clone an nw project to a new root.                               |
| [`summarize_all`](_autosummary/nw.experiment.html.md#nw.experiment.summarize_all)(roots)                           | Convenience: return a `ProjectSummary` for each project.         |

### Exceptions

| [`CloneDropsGraphEntities`](_autosummary/nw.experiment.html.md#nw.experiment.CloneDropsGraphEntities)   | A clone of a graph-native project leaves entities behind that live only in the source's graph (nw#258).   |
|----------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------|

### *exception* nw.experiment.CloneDropsGraphEntities

Bases: [`UserWarning`](https://docs.python.org/3/builtins/exceptions.html#UserWarning)

A clone of a graph-native project leaves entities behind that live only
in the source’s graph (nw#258). `warnings.simplefilter("error",
CloneDropsGraphEntities)` makes it refuse instead.

Since nw#278 [`clone_project()`](_autosummary/nw.experiment.html.md#nw.experiment.clone_project) carries the character and environment
refs of the folders it preserves (and the sections when it preserves the
script), so it no longer warns for them; the class stays for hosts that
filter on it and for any entity a clone still cannot carry.

### nw.experiment.apply_to_projects(roots, fn, `*`, parallel=False)

Apply `fn` to each project at `roots` and collect the results.

* **Parameters:**
  * **roots** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]) – Iterable of project roots. Each must point to an existing
    nw project.
  * **fn** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Project`](_autosummary/nw.project.html.md#nw.project.Project)], `T`]) – Callable taking a `Project` and returning anything. Use this
    for per-project operations: parsing a script, estimating cost,
    rendering, gathering reports.
  * **parallel** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True, run `fn` in a thread pool. Useful when `fn`
    is I/O- or API-bound (e.g. a render). When False (default), runs
    sequentially in submission order — the safest semantics.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`T`]
* **Returns:**
  A list of `fn(project)` results in the same order as `roots`.

### Examples

```pycon
>>> # Estimate cost of all four sibling experiments without rendering:
>>> # totals = apply_to_projects(roots, lambda p: estimate_render_cost(p))
>>> # Apply the same script to all of them after a refactor:
>>> # apply_to_projects(roots, lambda p: parse_script(p))
```

### nw.experiment.clone_project(src_root, dst_root, `*`, preserve=('song', 'lyrics', 'characters'), reset=('script', 'shots', 'output', '.nw'), title=None, force=False)

Clone an nw project to a new root.

* **Parameters:**
  * **src_root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to an existing nw project (must contain `project.json`).
  * **dst_root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Destination path. Must not exist (or pass `force=True` to
    overwrite). Never `src_root` itself nor a folder that holds
    it or something a link inside it leads to; a link to an earlier
    clone is fine, except in a `preserve` subtree. Inside
    `src_root`, only an nw project (an earlier clone) or an empty
    folder outside of the project’s own subtrees is overwritten.
    Never inside a folder that is copied, by way of a link either.
    When the links lead to too many folders to check, only a new
    `dst_root` is accepted.
  * **preserve** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Subtrees of `src_root` to copy verbatim into `dst_root`.
    Default: `("song", "lyrics", "characters")`.
  * **reset** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Subtrees of `dst_root` to (re)create as empty after copying.
    Default: `("script", "shots", "output", ".nw")`.
  * **title** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – New title for the cloned project. Defaults to `dst_root`’s
    folder name.
  * **force** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True, overwrite an existing `dst_root` (refuses by default
    to avoid clobbering work).
* **Return type:**
  [`ProjectSummary`](_autosummary/nw.schema.html.md#nw.schema.ProjectSummary)
* **Returns:**
  `ProjectSummary` of the cloned project.

### nw.experiment.summarize_all(roots)

Convenience: return a `ProjectSummary` for each project.

Equivalent to `apply_to_projects(roots, lambda p: p.read_summary())`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ProjectSummary`](_autosummary/nw.schema.html.md#nw.schema.ProjectSummary)]


# _autosummary/nw.genres.html.md

# nw.genres

### nw.genres *= <Registry nw.genres>*

A typed dict-backed plugin registry.

* **Parameters:**
  * **name** – Optional name; appears in error messages and `repr`.
  * **on_conflict** – `'error'` (default) raises `RegistryConflict` when registering
    a key that already exists. `'replace'` silently overwrites.
    `'keep'` silently keeps the original.
  * **strict_setitem** – Opt-in (default `False`). By default `reg[k] = v` is an explicit
    assignment that replaces whatever is there, bypassing `on_conflict`.
    With `strict_setitem=True` it follows the `on_conflict` policy exactly
    like `register()` (so `MutableMapping.update` and `setdefault`
    do too; note `update` is not atomic: entries before the first conflict stay).
  * **(****reading** (*Keys that are aliases resolve to their canonical key everywhere*)

:param :
:param `reg[k] = v`:
:param `register()`:
:param `register_lazy()`):
:param so the `on_conflict`:
:param policy always applies to the canonical entry.:
:param Implements `MutableMapping` so anything that takes a mapping (`dict(...)`:
:param :
:param iteration:
:param length checks:
:param `in` lookups:
:param `.items()`) just works.:


# _autosummary/nw.graph.html.md

# nw.graph

The project annotation graph — read/write helpers + reelee-style traversals.

A nw project’s SSOT for sections, shots, character/environment refs, and
decisions is a per-project lacing `SqliteStore` at
`project.annot.sqlite`. This module wraps that store with typed helpers
so the rest of nw doesn’t need to know about tier names, MediaRef
construction, or annotation envelopes.

Usage from inside the package (illustrative — `project_root`, `shot_body`
and `TimeInterval` are the caller’s fixtures, not defined here, so the
executable lines are skipped rather than exercised):

```pycon
>>> from nw.graph import ProjectGraph
>>> g = ProjectGraph(project_root)
>>> g.upsert_shot_body(shot_body, interval=TimeInterval.from_seconds(0, 8))
>>> for shot in g.shots():
...     ...
```

For reelee’s freshness analysis (planned in §7 of the system overview),
[`derived_from()`](_autosummary/nw.graph.html.md#nw.graph.derived_from) and [`descendants_of()`](_autosummary/nw.graph.html.md#nw.graph.descendants_of) walk the
`provenance.was_derived_from` edges across **all** stores in a project
(project graph + storyboard + alignment). Those are *reachability* queries.
The freshness query that compares content — `nw.stale_after` — lives in
[`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness); this module is where its input, the verifying trace, is
written (see [`ProjectGraph.add_annotation()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_annotation)).

### Module Attributes

| [`GENRE_ENVELOPE_DOC`](_autosummary/nw.graph.html.md#nw.graph.GENRE_ENVELOPE_DOC)   | what [`nw.project_genre()`](_autosummary/nw.html.md#nw.project_genre) reads instead of opening the graph.   |
|-----------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------|

### Functions

| [`all_project_stores`](_autosummary/nw.graph.html.md#nw.graph.all_project_stores)(project_root)                  | Return the **existing** lacing-store file paths under a project.                                                                                                                        |
|----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`annotations_at_tier`](_autosummary/nw.graph.html.md#nw.graph.annotations_at_tier)(project_root, tier)           | Return every annotation at the given tier across all of the project's stores.                                                                                                           |
| [`backfill_traces`](_autosummary/nw.graph.html.md#nw.graph.backfill_traces)(project_root, \*[, execute])      | Bless a pre-trace project so the verifying-trace rule can read it (nw#58).                                                                                                              |
| [`collect_orphan_traces`](_autosummary/nw.graph.html.md#nw.graph.collect_orphan_traces)(project_root)               | Drop verifying traces whose target annotation no longer exists.                                                                                                                         |
| [`derived_from`](_autosummary/nw.graph.html.md#nw.graph.derived_from)(project_root, annotation_id)         | Return the annotations this one was directly derived from.                                                                                                                              |
| [`descendants_of`](_autosummary/nw.graph.html.md#nw.graph.descendants_of)(project_root, ancestor_id)         | Return every annotation whose provenance chain leads back to `ancestor_id`.                                                                                                             |
| [`iter_all_annotations`](_autosummary/nw.graph.html.md#nw.graph.iter_all_annotations)(project_root)                | Walk every annotation in every store under a project (any backend).                                                                                                                     |
| [`mirror_genre_envelope`](_autosummary/nw.graph.html.md#nw.graph.mirror_genre_envelope)(storage, body)              | Write `body` to `storage`'s [`GENRE_ENVELOPE_DOC`](_autosummary/nw.graph.html.md#nw.graph.GENRE_ENVELOPE_DOC) unless it already holds exactly that (so a repeated read-side backfill writes nothing). |
| [`open_project_stores`](_autosummary/nw.graph.html.md#nw.graph.open_project_stores)(project_root)                 | Yield an iterator of open stores, one per scope, honouring the backend.                                                                                                                 |
| [`remove_annotations_with_traces`](_autosummary/nw.graph.html.md#nw.graph.remove_annotations_with_traces)(store, ...[, ...]) | Remove annotations from `store`, plus every trace in it naming them.                                                                                                                    |

### Classes

| [`ProjectGraph`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph)(project)                        | Typed read/write facade over the project's lacing graph store.   |
|-----------------------------------------------------------------------------------------------|------------------------------------------------------------------|
| [`StoredCharacterRef`](_autosummary/nw.graph.html.md#nw.graph.StoredCharacterRef)(annotation_id, body)      |                                                                  |
| [`StoredDecision`](_autosummary/nw.graph.html.md#nw.graph.StoredDecision)(annotation_id, body)          |                                                                  |
| [`StoredEnvironmentRef`](_autosummary/nw.graph.html.md#nw.graph.StoredEnvironmentRef)(annotation_id, body)    |                                                                  |
| [`StoredSection`](_autosummary/nw.graph.html.md#nw.graph.StoredSection)(annotation_id, interval, body) |                                                                  |
| [`StoredShot`](_autosummary/nw.graph.html.md#nw.graph.StoredShot)(annotation_id, interval, body)    |                                                                  |
| [`StoredUnproducedOutput`](_autosummary/nw.graph.html.md#nw.graph.StoredUnproducedOutput)(annotation_id, body)  |                                                                  |

### nw.graph.GENRE_ENVELOPE_DOC *= '.nw/genre_envelope.json'*

what
[`nw.project_genre()`](_autosummary/nw.html.md#nw.project_genre) reads instead of opening the graph.

* **Type:**
  The document key mirroring a project’s genre envelope (nw#223)

### *class* nw.graph.ProjectGraph(project)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Typed read/write facade over the project’s lacing graph store.

Use `Project.graph()` to get one rather than constructing directly.
Each method opens-and-closes the underlying store so concurrent
reads/writes from different processes are safe (SqliteStore is
file-locked).

#### add_annotation(ann, `*`, instance_id=None, call_index=None)

Write one annotation to the project graph, plus its verifying trace.

Registers `ann.tier` if it isn’t a known tier yet — `SqliteStore`
enforces a foreign key on `tier`, so writing under a fresh tier
(e.g. a Transform output kind) would otherwise fail. `add_tier` is
idempotent, so this is a no-op for the built-in project tiers.

This is the single choke point every *derived* annotation in nw and
reelee passes through, which is why the verifying trace
([`nw.bodies.verifying_trace`](_autosummary/nw.bodies.verifying_trace.html.md#module-nw.bodies.verifying_trace)) is recorded here rather than in
`derive_provenance`: that helper returns a `Provenance` and has
no store to write to, and threading one in would change a signature
with production callsites in three repos. Writing at persist time
also covers the paths that build a `Provenance` by hand.

Annotations with no `was_derived_from` parents get no trace — there
is nothing to verify, and they are nobody’s descendant.

It is also where a matching [`add_unproduced_output()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_unproduced_output) record is
retired (nw#44): a successful write is proof the thing that record
described has now been produced. `instance_id` / `call_index`
identify *this write’s* unit precisely (see
[`nw.bodies.unproduced_output`](_autosummary/nw.bodies.unproduced_output.html.md#module-nw.bodies.unproduced_output)’s module docstring for the key);
omit `instance_id` only when it is not known — the retirement then
falls back to `(transform_name, call_index, upstream)`, which still
cannot distinguish two DIFFERENT units sharing both an upstream set
and a `call_index` (the residual case the module docstring names),
so it may retire nothing, or (rarely) the wrong record.

\*\*Bypassing this method (a raw `store.add`) leaves a matching
unproduced-output record in place\*\* — it reads as a live blocker
after reload even though this write produced the thing it described.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### add_unproduced_output(skeleton, `*`, transform_name, status, reason='', error=None, blocked_by=(), instance_id=None, call_index=None, was_attributed_to=None)

Persist why a planned output was never produced (nw#44).

Mirrors one entry of `TransformResult.failed` / `.blocked`
([`nw.transforms.FailedOutput`](_autosummary/nw.html.md#nw.FailedOutput)) — pass its `skeleton`,
`status`, `reason`, `error` and `blocked_by` straight through.
Written under `nw.bodies.UNPRODUCED_OUTPUT_BODY_SCHEMA_URI`,
never under `skeleton.body_schema_uri` (see the module’s docstring
on why that tier is reserved for what was actually produced).

`instance_id` (a fan-out unit’s
`work_item_instance_id()`) and
`call_index` (this output’s position within its `execute()`
call’s skeleton tuple) together form the identity
[`add_annotation()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_annotation) retires by — see
[`nw.bodies.unproduced_output`](_autosummary/nw.bodies.unproduced_output.html.md#module-nw.bodies.unproduced_output)’s module docstring for the full
key. **Dedupes on that identity**: a record already outstanding for
the same key is removed before this one is written, so a unit
failing twice leaves one current record, not two.

Parentless, like a verifying trace.

`reason` never stores raw exception text — see the module
docstring’s “reason never carries raw exception text”. When
`error` is given, the original `reason` is logged
(`logging.getLogger("nw.graph")`, `WARNING`) and the persisted
`reason` becomes a fixed sentence naming `error`’s type.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### append_decision(body, `*`, was_attributed_to='user:nw', was_derived_from=())

Append a decision; never replaces an existing one (the log is append-only).

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### fresh_equivalents(annotations)

For each of `annotations`, the stored node it would only duplicate.

[`nw.freshness.fresh_equivalents()`](_autosummary/nw.freshness.html.md#nw.freshness.fresh_equivalents) over this graph’s project — the
rule (and its cost: at most one freshness walk per call) is stated
there. Read-only. The write side of a reuse is
[`settle_unproduced_outputs()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.settle_unproduced_outputs).

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[`Annotation`], [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

#### genre_envelope()

The recorded genre envelope, or `None` for a genre-less project.

The read half of [`set_genre_envelope()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.set_genre_envelope); consumers should reach
it through [`nw.Project.resolved_genre()`](_autosummary/nw.html.md#nw.Project.resolved_genre), which returns the
plain-dict envelope shape `nw.genres.resolve_genre()` produces.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`GenreEnvelopeBodyV1`](_autosummary/nw.bodies.genre_envelope.html.md#nw.bodies.genre_envelope.GenreEnvelopeBodyV1)]

#### remove_annotation(annotation_id)

Remove one annotation from the project graph, with its verifying traces.

The delete counterpart of [`add_annotation()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_annotation) (nw#36): every trace
whose `for_annotation_id` names `annotation_id` goes with it, so a
deletion never leaves a sidecar behind — an orphaned trace is inert
for freshness but grows the store without bound, and if the id is
later re-used it can even answer a freshness query from digests
recorded for content that is no longer there.

Only the project graph store is touched — the store
[`add_annotation()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_annotation) writes to. Annotations living in the other
scopes (storyboard, alignment) are removed by their own facades;
[`collect_orphan_traces()`](_autosummary/nw.graph.html.md#nw.graph.collect_orphan_traces) is the project-wide backstop.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
* **Returns:**
  Whether `annotation_id` itself was present (its traces are
  removed either way).

#### set_genre_envelope(body, `*`, was_attributed_to='agent:nw.genres')

Record the resolved `{genre, template, params}` envelope; return its id.

Singleton per project (nw#32): the tier is the identity, so
re-initializing replaces the recorded envelope in place — the
annotation id is stable across replacements, like every entity
upsert. A no-op write (same envelope) writes nothing.

Also mirrored into the project’s documents ([`GENRE_ENVELOPE_DOC`](_autosummary/nw.graph.html.md#nw.graph.GENRE_ENVELOPE_DOC),
after the graph write), so a host lister can classify a project with
[`nw.project_genre()`](_autosummary/nw.html.md#nw.project_genre) without opening its graph (nw#223). The graph
stays the authority: two concurrent re-initializations can leave the
mirror one envelope behind (the write is not under a project lock),
and the next [`nw.Project.resolved_genre()`](_autosummary/nw.html.md#nw.Project.resolved_genre) heals it. A mirror
write that fails is logged and leaves the graph write standing.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### settle_unproduced_outputs(ann, `*`, instance_id=None, call_index=None)

Retire the unproduced-output records `ann`’s success settles, and
write nothing else.

The retirement half of [`add_annotation()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_annotation), for a success that is
**not** written because an equivalent node already exists
([`fresh_equivalents()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.fresh_equivalents), nw#203): the output was produced all the
same, so a record saying it is missing must go. Pass the annotation
*this run* completed (not the reused node): the record was built from
this run’s skeleton, so its `upstream` is this run’s
`was_derived_from` — which, since nw#55, may carry asset ids an
older reused node lacks. Same key and same arguments as
[`add_annotation()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_annotation); a no-op for an annotation no Transform made.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### unproduced_outputs(`*`, transform_name=None)

Every unproduced-output record still outstanding, oldest first.

A record disappears the moment [`add_annotation()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_annotation) writes a real
output for the same identity, or another [`add_unproduced_output()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.add_unproduced_output)
call for the same identity supersedes it (dedupe) — what this
returns is exactly “still missing”, survives a reload, and is not a
cache of any in-memory `TransformResult`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`StoredUnproducedOutput`](_autosummary/nw.graph.html.md#nw.graph.StoredUnproducedOutput)]

#### upsert_character_ref(body, `*`, was_attributed_to='user:nw')

Insert-or-update the character ref with this `name`; return its id.

The id is *stable* across edits — see `_upsert()`.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### upsert_entity(`*`, tier, body_schema_uri, body, interval=TimeInterval(RationalTime(0, 24000), RationalTime(0, 24000)), identity_key=None, was_attributed_to='user:nw')

Insert-or-update one *authored* entity of a genre’s own kind; return its id.

The general form of [`upsert_section()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.upsert_section) and its siblings, for a genre
whose authored inputs are not nw’s built-in tiers (a cut-out scene
document, a footage clip). `identity_key` names the body field that
identifies the entity; `None` makes the tier itself the identity (one
entity per project). The id survives every edit, so annotations derived
from the entity go stale when its value changes ([`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness))
instead of being orphaned; an edit that changes nothing writes nothing.
`body` is a dict or a pydantic model.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### upsert_environment_ref(body, `*`, was_attributed_to='user:nw')

Insert-or-update the environment ref with this `name`; return its id.

The id is *stable* across edits — see `_upsert()`.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### upsert_section(body, interval, `*`, was_attributed_to='user:nw')

Insert-or-update the section with this `section_id`; return its id.

The id is *stable* across edits — see `_upsert()`.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### upsert_shot(body, interval, `*`, was_attributed_to='user:nw')

Insert-or-update the shot with this `shot_id`; return its id.

The id is *stable* across edits — see `_upsert()`.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

### *class* nw.graph.StoredCharacterRef(annotation_id, body)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

### *class* nw.graph.StoredDecision(annotation_id, body)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

### *class* nw.graph.StoredEnvironmentRef(annotation_id, body)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

### *class* nw.graph.StoredSection(annotation_id, interval, body)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

### *class* nw.graph.StoredShot(annotation_id, interval, body)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

### *class* nw.graph.StoredUnproducedOutput(annotation_id, body)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

### nw.graph.all_project_stores(project_root)

Return the **existing** lacing-store file paths under a project.

SQLite-mode only — these are filesystem paths. Code that walks or mutates
project stores should route through [`open_project_stores()`](_autosummary/nw.graph.html.md#nw.graph.open_project_stores) (which
honours the backend seam) rather than opening these paths directly, so it
keeps working when the backend is Postgres.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### nw.graph.annotations_at_tier(project_root, tier)

Return every annotation at the given tier across all of the project’s stores.

Useful for reelee views that lens on a single annotation kind:
`annotations_at_tier(root, "shot")` returns every shot annotation
regardless of which store it lives in (project graph vs. storyboard
vs. alignment).

Asks each store for the tier rather than deserializing every annotation
and filtering. `by_tier` is a real indexed query on all four lacing
backends and was called by nothing in nw; this walked the whole project
to answer a question about one tier. Measured on 2000 annotations with
200 at the tier: **33.5 ms → 3.9 ms**, and the gap widens with project
size because one is O(all rows) and the other O(matching).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]

### nw.graph.backfill_traces(project_root, `*`, execute=False)

Bless a pre-trace project so the verifying-trace rule can read it (nw#58).

On a project whose annotations predate nw#24’s trace-writing, the
verifying-trace rule is a behavior change, not a wrapper: every derived
annotation reads stale (`no-trace`), and nothing heals them — regen
skips non-Transform-produced annotations, and body updates write no
trace. This writes, for each derived annotation with no trace, a trace
against its parents’ CURRENT content digests: blessing at-rest state as
fresh, which is exactly the old timestamp rule’s verdict for at-rest
data — semantics-preserving at the moment of migration.

**Report-only by default.** The first thing run against a real user’s
projects should be a read; pass `execute=True` to write. Idempotent
either way: an annotation that already has a usable trace is counted in
`already_traced` and never rewritten, so a partial run is simply
re-run rather than reasoned about. One caveat keeps “a read” honest at
the FILE level: stores are opened with `migrate=True`, so a store
stamped at an older lacing schema is upgraded ON OPEN even under the
default — run this only where the build that serves these stores is
already the new one (the D-vg-mcp-10 deploy ordering; a pre-migrated
file makes an old serving build refuse it).

**Not blessed, by design — the old rule’s own stale verdicts.** A parent
edited AFTER the annotation was derived is exactly the
pending-regeneration state the old timestamp rule reported stale;
blessing it would silently clear a real signal. Such annotations land in
`skipped` and stay no-trace-stale — same verdict, and a later regen
writes the true trace through the chokepoint. (Exact preservation in the
other direction is impossible — the trace rule recurses where the old
rule was one-hop — but that residual over-reports, the direction
[`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness) documents as the safe one.)

What is deliberately NOT blessed, each with a `skipped` entry naming
the annotation and the reason:

- a parent that no longer exists — that annotation is genuinely
  `upstream-missing`, and a fabricated trace would hide a real hole;
- a parent list carrying artifact refs (64-hex asset ids) — the
  annotation-tier trace cannot cover them (nw#55), and a trace over a
  subset of the parents reads as stale anyway (“upstream set is not
  exactly `was_derived_from`”), so writing one would be decoration;
- a parent whose body cannot be digested — broken data at the producer,
  same rule as `build_verifying_trace()`.

Parentless annotations are never stale by contract, so they are counted
(`parentless`) and need nothing.

Returns one project’s report — callers migrating a tree of projects loop
and get per-project summaries for free:
`{"project", "stores_found", "examined", "backfilled", "already_traced",
"traced_unusable", "parentless",
"skipped": [{"annotation_id", "reason"}, ...], "executed"}`.
`backfilled` is the count of traces written when `execute=True`, and
of traces that WOULD be written otherwise; `executed` says which
reading applies. Read `stores_found` before trusting zeros: a typo’d
or empty root reports all-zero COUNTS, and `stores_found == 0` is what
distinguishes “nothing to migrate” from “not a project here”.
`traced_unusable` counts annotations whose existing trace the
freshness rule cannot use (foreign digest scheme, mismatched upstream
set) — permanently stale, deliberately not overwritten here; expect it
to be zero on genuine pre-trace projects. A broken project (corrupt
store, unreadable `project.json`) RAISES rather than reporting —
catch per root in a tree loop so one damaged project is recorded, not
silently averaged away.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.graph.collect_orphan_traces(project_root)

Drop verifying traces whose target annotation no longer exists.

The backstop for deletion paths that do not (or cannot) go through
[`remove_annotations_with_traces()`](_autosummary/nw.graph.html.md#nw.graph.remove_annotations_with_traces) — a direct `store.remove`, an
external tool, history from before deletions collected traces (nw#36).
Walks every store under the project; a trace is an orphan when its
`for_annotation_id` resolves in **none** of them. Idempotent, and safe
to run as routine maintenance: an orphaned trace is never consulted by
[`nw.freshness`](_autosummary/nw.freshness.html.md#module-nw.freshness), so removing it changes no freshness answer.

A trace whose body cannot be read (not a dict, unparseable target id) is
left in place: it may be an orphan, but deleting what we cannot identify
is worse than carrying it.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)]
* **Returns:**
  The ids of the trace annotations removed, in store order.

### nw.graph.derived_from(project_root, annotation_id)

Return the annotations this one was directly derived from.

Walks `provenance.was_derived_from` *one hop only* across all of the
project’s stores.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]

### nw.graph.descendants_of(project_root, ancestor_id)

Return every annotation whose provenance chain leads back to `ancestor_id`.

Walks `provenance.was_derived_from` *transitively* across all of the
project’s lacing stores. This is the operation reelee’s freshness
analysis is built on (system overview §7): when a node changes, every
annotation in the closure of this set is “downstream of the change.”

Deterministic order: (generation time, id) — the same public ordering
contract as [`nw.freshness.stale_verdicts()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts). The closure used to be
returned in set-iteration (hash-derived) order, which leaked into every
consumer’s output (nw#39).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]

### nw.graph.iter_all_annotations(project_root)

Walk every annotation in every store under a project (any backend).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[`Annotation`]

### nw.graph.mirror_genre_envelope(storage, body)

Write `body` to `storage`’s [`GENRE_ENVELOPE_DOC`](_autosummary/nw.graph.html.md#nw.graph.GENRE_ENVELOPE_DOC) unless it
already holds exactly that (so a repeated read-side backfill writes
nothing).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.graph.open_project_stores(project_root)

Yield an iterator of open stores, one per scope, honouring the backend.

The backend-aware replacement for `for p in all_project_stores(...):
SqliteStore(p)`. Under SQLite it visits each existing per-scope file;
under Postgres it visits each scope’s tenant in the shared DB. Use it for
both reads (walk `.all()`) and writes (`.remove` / `.add`).

Each store is closed before the next opens, so consume each store’s
annotations before advancing.

`project_root` may also be a [`nw.storage.ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage) (or a
path one of its registered resolvers recognises), in which case its own
scopes are walked.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[`IntervalAnnotationStore`]]

### nw.graph.remove_annotations_with_traces(store, annotation_ids, `*`, annotations=None)

Remove annotations from `store`, plus every trace in it naming them.

The store-level primitive behind every nw deletion path
([`ProjectGraph.remove_annotation()`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph.remove_annotation), `write_spec`’s entity
reconciliation, the storyboard wipe). A verifying trace is a sidecar of
the annotation it describes; removing one without the other leaks an
inert row per deletion, forever (nw#36).

* **Parameters:**
  * **store** (`IntervalAnnotationStore`) – An **open** store — the caller owns its lifecycle.
  * **annotation_ids** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)]) – Ids to remove. Missing ids are ignored.
  * **annotations** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]]) – The store’s annotations, if the caller already
    materialized `list(store.all())` — avoids a second scan.
* **Return type:**
  [`set`](https://docs.python.org/3/builtins/stdtypes.html#set)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)]
* **Returns:**
  The subset of `annotation_ids` that was actually present. Trace
  removals are not reported: they are bookkeeping, not content.


# _autosummary/nw.graph_backend.html.md

# nw.graph_backend

Config-driven backend selection for nw’s annotation graph stores.

Phase 4 of the storage migration (reelee#177). A nw project keeps its
annotations in lacing `IntervalAnnotationStore``s — historically one
``SqliteStore` file per *scope* (the project graph, the storyboard, the
lyrics alignment). This module is the **single seam** that decides whether a
given scope is backed by SQLite (the default — byte-for-byte the old
behaviour, one file per scope) or by a shared Postgres database
(`lacing.store.PostgresStore`, tenant-scoped).

## The facade principle in action

Every nw site that needs a graph store — [`nw.migrate.open_project_graph()`](_autosummary/nw.migrate.html.md#nw.migrate.open_project_graph),
the storyboard load/save, the lyrics-alignment read, and the provenance walk in
[`nw.graph`](_autosummary/nw.graph.html.md#module-nw.graph) — routes through [`open_graph_store()`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.open_graph_store) /
[`iter_scope_stores()`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.iter_scope_stores) here. None of them learns *which* backend answered;
[`nw.graph.ProjectGraph`](_autosummary/nw.graph.html.md#nw.graph.ProjectGraph) and every typed accessor are unchanged.

## The environment contract

| Variable            | Meaning                                                                                                                                                   |
|---------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------|
| `NW_GRAPH_BACKEND`  | `sqlite` (**default**) | `postgres`. Unknown /<br/>empty → `sqlite`.                                                                                      |
| `NW_GRAPH_DB_URL`   | (postgres) psycopg conninfo URL for the shared DB.                                                                                                        |
| `NW_GRAPH_OWNER_ID` | (postgres, optional) tenant owner; defaults to<br/>lacing’s `DEFAULT_OWNER_ID`. Forward seam for the<br/>access layer (reelee#174); enforcement deferred. |

**Safety first.** The default (no env, or any unrecognized backend) is always
SQLite — *identical* to the behaviour before this module existed. A local run
never changes and never crashes because Postgres env happens to be unset; if
`NW_GRAPH_BACKEND=postgres` but `NW_GRAPH_DB_URL` is missing, we log a
warning and fall back to SQLite rather than failing.

## Tenant scoping across scopes

In SQLite mode each scope is a distinct file, so they never collide. In
Postgres mode they share tables, so each scope gets a distinct `project_id`
built from the project’s stable `project_asset_id` and the scope name:
`"<asset_id>:<scope>"`. [`iter_scope_stores()`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.iter_scope_stores) enumerates exactly the same
scope set the SQLite walk did, so [`nw.graph.iter_all_annotations()`](_autosummary/nw.graph.html.md#nw.graph.iter_all_annotations) yields
each annotation once under either backend.

### Functions

| [`selected_backend`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.selected_backend)([env])                        | Resolve the configured graph backend from the environment.                |
|-------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|
| [`graph_is_shared`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.graph_is_shared)([env])                         | Whether project graphs live in the shared database, not in project files. |
| [`open_graph_store`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.open_graph_store)(db_path, \*, asset_id[, ...]) | Open the annotation store for one scope, backend chosen by env.           |
| [`iter_scope_stores`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.iter_scope_stores)(scope_paths, \*, asset_id)   | Yield an iterator of open stores, one per scope, backend chosen by env.   |
| [`scope_name_for_db`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.scope_name_for_db)(db_path)                     | Map a legacy per-scope SQLite filename to its scope name.                 |

### Classes

| [`GraphBackend`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.GraphBackend)   |    |
|-----------------------------------------------------------------|----|

### nw.graph_backend.GraphBackend

alias of [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.graph_backend.graph_is_shared(env=None)

Whether project graphs live in the shared database, not in project files.

`postgres` selected *and* a database URL set: the condition under which
[`open_graph_store()`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.open_graph_store) opens Postgres. With `postgres` selected and no
URL the factory falls back to the per-project SQLite file, so this is
`False` (where [`selected_backend()`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.selected_backend) still says `"postgres"`). Ask
this, not `selected_backend`, before an operation that is only safe on a
per-project file, such as copying a project folder.

```pycon
>>> graph_is_shared({})
False
>>> graph_is_shared({"NW_GRAPH_BACKEND": "postgres"})
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.graph_backend.iter_scope_stores(scope_paths, `*`, asset_id, tenant=None, env=None)

Yield an iterator of open stores, one per scope, backend chosen by env.

The provenance walk in [`nw.graph.iter_all_annotations()`](_autosummary/nw.graph.html.md#nw.graph.iter_all_annotations) needs *every*
store under a project. In SQLite mode that’s “every existing per-scope
file”; in Postgres mode it’s “every scope’s tenant” — and this generator
enumerates exactly the same scope set under both backends, so each
annotation is yielded once either way.

* **Parameters:**
  * **scope_paths** ([`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]) – `{scope_name: legacy_sqlite_path}` — only paths that
    *exist* on disk are visited in SQLite mode; in Postgres mode every
    listed scope is visited (existence is a DB question, not a file
    one).
  * **asset_id** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – The project’s `project_asset_id` (Postgres tenant anchor),
    or a zero-argument callable returning it (never called in SQLite
    mode).
  * **tenant** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – What keys each Postgres tenant instead of `asset_id`; see
    [`open_graph_store()`](_autosummary/nw.graph_backend.html.md#nw.graph_backend.open_graph_store).
  * **env** ([`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Environment mapping. Defaults to `os.environ`.
* **Yields:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[`IntervalAnnotationStore`] – A single iterator that produces each scope’s open store in turn. Each
  store is closed before the next is opened, so callers must consume
  annotations eagerly per store (which the walk does).
* **Return type:**
  [*Iterator*](https://docs.python.org/3/library/typing.html#typing.Iterator)[[*Iterator*](https://docs.python.org/3/library/typing.html#typing.Iterator)[*IntervalAnnotationStore*]]

### nw.graph_backend.open_graph_store(db_path, `*`, asset_id, tenant=None, scope=None, rate=None, env=None)

Open the annotation store for one scope, backend chosen by env.

The single place that decides SQLite-vs-Postgres for a graph store. Callers
pass the legacy SQLite path (still the source of truth for *where* the file
lives in SQLite mode) plus the project’s `asset_id` (the tenant anchor in
Postgres mode).

* **Parameters:**
  * **db_path** ([`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The per-scope SQLite path (used directly in SQLite mode; in
    Postgres mode only its filename is used to derive the scope).
  * **asset_id** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – The project’s stable `project_asset_id` — the Postgres
    tenant anchor — or a zero-argument callable returning it. Ignored
    in SQLite mode, where a callable is never called (so a hot path
    can pass `lambda: storage.asset_id` without paying to derive it).
  * **tenant** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – What keys the Postgres tenant (same string-or-callable form),
    when it is not the asset id. A project’s graph is keyed on the id
    minted when it was created, so a recreated project does not
    inherit the old one’s graph. Defaults to `asset_id`.
  * **scope** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – The logical scope name (`"graph"` / `"storyboard"` /
    `"alignment"` / …). Defaults to deriving it from `db_path`.
  * **rate** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]) – Project-wide rate for the Postgres store. Defaults to lacing’s
    `DEFAULT_RATE`. Ignored in SQLite mode.
  * **env** ([`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Environment mapping. Defaults to `os.environ`.
* **Return type:**
  `IntervalAnnotationStore`
* **Returns:**
  A live `IntervalAnnotationStore` — `SqliteStore`
  (default) or a tenant-scoped `PostgresStore`. Caller closes it (or
  uses it as a context manager).

### nw.graph_backend.scope_name_for_db(db_path)

Map a legacy per-scope SQLite filename to its scope name.

`project.annot.sqlite` → `"graph"`; `storyboard.annot.sqlite` →
`"storyboard"`; `alignment.annot` → `"alignment"`. Anything else maps
to the file’s stem so a new store kind gets a stable scope automatically.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.graph_backend.selected_backend(env=None)

Resolve the configured graph backend from the environment.

Pure and side-effect-free. Any unrecognized / empty value resolves to
`"sqlite"` — the safe default that never changes a local run.

* **Parameters:**
  **env** ([`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Environment mapping to read. Defaults to `os.environ`.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  `"sqlite"` or `"postgres"`.


# _autosummary/nw.jobs.html.md

# nw.jobs

nw.jobs — a project-scoped async **job** facade over `au`.

A “job” is one long, cancellable unit of render work (a full-auto journey, a
single `panel.animate`, an `assemble_animatic` pass, …). It has a durable
id, a persistent terminal state, live progress + ETA, a cost, and a cancel
entry keyed by that id — everything a task tray needs and none of which a bare
HTTP request provides.

This module is the *only* place async substance lives for the render layer:
`au` supplies the submit → poll → result skeleton and the durable store;
`nw.jobs` adds the five render-domain concerns `au` has no data model for —
progress %, ETA, human label/kind, idempotency (dedup), and cost — plus the
5-state normalization, context-capture so a job outlives its request, and the
active-jobs index that makes membership meaningful. Consumers (reelee’s
`/api/jobs` closures) stay thin: they call [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) / [`estimate()`](_autosummary/nw.jobs.html.md#nw.jobs.estimate)
/ [`list_jobs()`](_autosummary/nw.jobs.html.md#nw.jobs.list_jobs) / [`get_job()`](_autosummary/nw.jobs.html.md#nw.jobs.get_job) / [`cancel_job()`](_autosummary/nw.jobs.html.md#nw.jobs.cancel_job) / [`to_dict()`](_autosummary/nw.jobs.html.md#nw.jobs.to_dict)
and serialize the result.

Design decisions (from the `nw.jobs`-on-`au` design report,
`misc/docs/research/async-job-manager-on-au.md`):

- \*\*Backend = `au.ThreadBackend``**, not ``ProcessBackend`. A fal render is
  I/O-bound (a blocking upstream wait), and the worker must share the live
  in-process `Project` graph and write events to the same channel the
  existing SSE tails. Process isolation buys no real fal cancel (fal still
  bills) while breaking the live-progress channel. Where bounded concurrent
  paid renders matter, swap in `StdLibQueueBackend(use_processes=False)` —
  a construction detail behind this facade.
- **au store is SSOT for \*status\* only.** `ThreadBackend` overwrites the
  store record with a bare `ComputationResult` at start (RUNNING) and end
  (COMPLETED), carrying no metadata — so every job-semantic field lives in a
  per-project **active-jobs index** (a `dol` mapping), which `au` cannot
  clobber. The index is also the membership authority: `au.FileSystemStore`
  synthesizes `PENDING` for a missing key, so store membership is
  meaningless.
- **Idempotency**: the au store key *is* the idempotency key
  (`sha256(project:kind:plan_hash-or-params)`). A resubmit while a job with
  that key is live returns the existing job instead of launching a duplicate.
- **Cancel is boundary-grained and race-proof.** `cancel_job` flips the au
  record terminal *and* sets a durable should-cancel flag; the `cancel_requested`
  flag is the authority for cancellation intent, so a job reads
  `cancelling` → `cancelled` even where the store’s compare-and-set does
  not span writers (au>=0.1.11 makes RUNNING, the outcome and CANCELLED
  compare-and-set, so the thread no longer overwrites a cancel, nw#216). The key
  stays live until that thread has exited, in this process or any replica
  sharing the store: each run carries a `run_token`, its heartbeat stamps
  only its own record, and `worker_exited_at` is written once the run’s
  outcome is in au’s store — by the managed backend’s middleware, or by the
  worker on any other backend (nw#124, nw#141, nw#149).
- **A job’s end is announced** to [`register_terminal_hook()`](_autosummary/nw.jobs.html.md#nw.jobs.register_terminal_hook) hooks, so a
  host records a completion in one place instead of after every door (nw#151).
- **ETA is learned from observed wall-time**, per `(model, operation, dur_bucket)`
  with back-off, median (not mean), honest “estimating…” before enough
  history, and **cache-hits excluded from learning**.
- **A cost never travels without its honesty flag.** `JobCost.actual_usd` is
  paired with `actual_is_lower_bound`, because a call that may have billed
  but has no price (or failed) contributes `0.0` to the sum — so a bare `$0` means
  *either* “nothing was spent” *or* “we do not know what was spent”, and a
  spend surface that cannot tell them apart shows the second as free.
- **An estimate is re-quoted, never remembered.** When `params["plan"]` is
  supplied, [`estimate()`](_autosummary/nw.jobs.html.md#nw.jobs.estimate) and [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) price it through
  [`nw.pricing.current_quote()`](_autosummary/nw.pricing.html.md#nw.pricing.current_quote) at today’s rates rather than trusting a
  > caller-supplied `estimated_usd` frozen at plan time — falaw’s rate tables
  > move, and a stale figure under-quotes the run (nw#74). Descriptive only:
  > `cost_basis` stays out of `plan_hash`, so the idempotency key above is
  > byte-identical to what it was before repricing existed, and a resumed render
  > still dedups onto work already paid for. A host that prices server-side
  > passes `enqueue(..., estimated_usd=)` instead: recorded as the job’s
  > estimate, and outside `params` so it never enters the job id (nw#144).

All tunables are keyword-configurable via [`JobsConfig`](_autosummary/nw.jobs.html.md#nw.jobs.JobsConfig); defaults live at
the top of this module — no magic numbers below.

### Module Attributes

| [`ESTIMATE_FROM_RENDER`](_autosummary/nw.jobs.html.md#nw.jobs.ESTIMATE_FROM_RENDER)   | Where a job's estimate came from (`estimate()["estimate_source"]`, and the record's `cost["estimate_source"]`): the host's `estimated_usd=`, the re-quoted `params["plan"]`, `params["estimated_usd"]`, or (record only) a render event that replaced a non-host figure.   |
|-------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`UNREADABLE_PLAN_REASON`](_autosummary/nw.jobs.html.md#nw.jobs.UNREADABLE_PLAN_REASON) | Why a quote came back unknown when the plan itself was unreadable.                                                                                                                                                                                                         |
| [`NEVER_STARTED_REASON`](_autosummary/nw.jobs.html.md#nw.jobs.NEVER_STARTED_REASON)   | A queued run older than `never_started_after_s` with no worker anywhere.                                                                                                                                                                                                   |
| [`terminal_hooks`](_autosummary/nw.jobs.html.md#nw.jobs.terminal_hooks)         | `{name: hook}`; each hook is called as `hook(project, job)` when a run ends ([`register_terminal_hook()`](_autosummary/nw.jobs.html.md#nw.jobs.register_terminal_hook)).                                                                                                                   |
| [`ERROR_KIND_REFUSED`](_autosummary/nw.jobs.html.md#nw.jobs.ERROR_KIND_REFUSED)     | `Job.error_kind` values — see [`Job.error_kind`](_autosummary/nw.jobs.html.md#nw.jobs.Job.error_kind).                                                                                                                                                                             |
| [`ERROR_KINDS`](_autosummary/nw.jobs.html.md#nw.jobs.ERROR_KINDS)            | The whole `Job.error_kind` vocabulary, in that order.                                                                                                                                                                                                                      |

### Functions

| [`archive_finished_runs`](_autosummary/nw.jobs.html.md#nw.jobs.archive_finished_runs)(project, \*[, config])       | Move every run that ended more than `config.index_retention_s` ago from the live index to the archive, now; return their ids (nw#174).                                 |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`cancel_job`](_autosummary/nw.jobs.html.md#nw.jobs.cancel_job)(project, job_id, \*[, config])          | Request cancellation.                                                                                                                                                  |
| [`check_job_spec`](_autosummary/nw.jobs.html.md#nw.jobs.check_job_spec)(params)                             | Raise what [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) would raise for malformed `params` (`ValueError` on a bad `units`), before anything is launched. |
| [`checked_usd`](_autosummary/nw.jobs.html.md#nw.jobs.checked_usd)(value, \*[, name])                     | `value` as a `float` if it is a price nw can gate on, else `ValueError`.                                                                                               |
| [`enqueue`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue)(project, kind, params, \*[, ...])          | Enqueue a billable render as a background job.                                                                                                                         |
| [`error_detail_of`](_autosummary/nw.jobs.html.md#nw.jobs.error_detail_of)(error, \*[, secrets])              | The refusal `error` carries as data, or `None`.                                                                                                                        |
| [`error_kind_of`](_autosummary/nw.jobs.html.md#nw.jobs.error_kind_of)(error)                               | `"refused"` | `"cancelled"` | `"crashed"` for an exception a job raised.                                                                                               |
| [`estimate`](_autosummary/nw.jobs.html.md#nw.jobs.estimate)(project, kind, params, \*[, ...])         | Dry-run cost gate **without enqueueing**.                                                                                                                              |
| [`get_job`](_autosummary/nw.jobs.html.md#nw.jobs.get_job)(project, job_id, \*[, config])             | One job (projecting the au status + mirrored index metadata).                                                                                                          |
| [`job_id_for`](_autosummary/nw.jobs.html.md#nw.jobs.job_id_for)(project, kind, params, \*[, ...])       | The id [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) would give this job, without enqueueing it.                                                          |
| [`job_notifier`](_autosummary/nw.jobs.html.md#nw.jobs.job_notifier)(project, \*[, config])                | This project's [`JobNotifier`](_autosummary/nw.jobs.html.md#nw.jobs.JobNotifier) (built with its runtime).                                                                  |
| [`latest_job`](_autosummary/nw.jobs.html.md#nw.jobs.latest_job)(project, \*, kind[, config])            | The newest run of `kind` (by `created_at`), wherever its record is: live, recently finished, or archived (nw#169).                                                     |
| [`list_jobs`](_autosummary/nw.jobs.html.md#nw.jobs.list_jobs)(project, \*[, status, kind, limit, ...]) | Jobs for this project, **newest first**, optionally filtered by status and by `kind` (the [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) dispatch key).    |
| `now_iso`()                                                                                         |                                                                                                                                                                        |
| [`predict_total_s`](_autosummary/nw.jobs.html.md#nw.jobs.predict_total_s)(eta_candidates, output_kind, ...)  | Predict the total render seconds for a job as `(p50, p90, confidence)`.                                                                                                |
| [`register_terminal_hook`](_autosummary/nw.jobs.html.md#nw.jobs.register_terminal_hook)(name, hook)                 | Call `hook(project, job)` when a job's run ends (nw#151).                                                                                                              |
| [`summarize`](_autosummary/nw.jobs.html.md#nw.jobs.summarize)(project_root, \*[, limit, config])       | This project's jobs **without provisioning it**.                                                                                                                       |
| [`to_dict`](_autosummary/nw.jobs.html.md#nw.jobs.to_dict)(job)                                       | Serialize a [`Job`](_autosummary/nw.jobs.html.md#nw.jobs.Job) to the JSON contract (design report §7.4).                                                            |

### Classes

| [`AtomicJsonFiles`](_autosummary/nw.jobs.html.md#nw.jobs.AtomicJsonFiles)(rootdir, \*[, retry_on, ...])     | A `{key: json-value}` directory store whose writes are **atomic**.                                             |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------|
| [`DurationLearningMiddleware`](_autosummary/nw.jobs.html.md#nw.jobs.DurationLearningMiddleware)(\*, durations, ...)    | Keyed, percentile duration learner — a cousin of `au.MetricsMiddleware`.                                       |
| [`Job`](_autosummary/nw.jobs.html.md#nw.jobs.Job)(job_id, kind, label, status, idempotency_key) | Projected, JSON-serializable view of one job (see [`to_dict()`](_autosummary/nw.jobs.html.md#nw.jobs.to_dict)). |
| [`JobCost`](_autosummary/nw.jobs.html.md#nw.jobs.JobCost)([estimated_usd, actual_usd, ...])         |                                                                                                                |
| [`JobNotifier`](_autosummary/nw.jobs.html.md#nw.jobs.JobNotifier)()                                     | A change counter with a wakeup: "some job of this project changed state".                                      |
| [`JobProgress`](_autosummary/nw.jobs.html.md#nw.jobs.JobProgress)([stage_index, stage_count, ...])      |                                                                                                                |
| [`JobsConfig`](_autosummary/nw.jobs.html.md#nw.jobs.JobsConfig)([n_min, sample_window_k, ...])         | Tunables for the job manager.                                                                                  |

### Exceptions

| [`JobAborted`](_autosummary/nw.jobs.html.md#nw.jobs.JobAborted)   | A render raised something that is not an `Exception` (`KeyboardInterrupt`, `asyncio.CancelledError`, a custom `BaseException`).   |
|---------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------|

### *class* nw.jobs.AtomicJsonFiles(rootdir, `*`, retry_on=None, attempts=7, backoff_s=0.01)

Bases: [`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)

A `{key: json-value}` directory store whose writes are **atomic**.

Drop-in for the `dol.JsonFiles` it replaced — same on-disk layout, one
plain-named file per key holding JSON — with the one difference this
module needs (reelee#298): `__setitem__` serializes fully in memory,
writes to a sibling temp file, and `os.replace`s it over the
destination. `os.replace` is atomic on POSIX and Windows, so a
concurrent reader observes either the old record or the new one — never
a truncated or empty file.

Why here: the job index is rewritten by the worker thread on every
mirrored event (and even on reads, for the pct floor) while reelee’s API
polls `get_job` concurrently. With a truncate-then-write store, a read
can land in the window after `open(..., "w")` and before the bytes —
`json.loads("")` — surfacing as an intermittent 500 precisely during a
cancel, when clients poll hardest. The au store already writes this way;
now every durable record this module owns does too.

A failed serialization touches nothing: the old record survives and no
temp file is left behind. Temp names start with `.` so iteration never
lists an in-flight write as a key.

Readers need no lock, on Windows too (nw#170): there a reader holding the
file open makes `os.replace` / `os.unlink` of it fail with
`PermissionError` until it closes, so a write retries those briefly
(`retry_on`, `attempts`, doubling from `backoff_s`: ~0.6 s in all by
default). A read is milliseconds; the retries outlast it, and they cost
nothing unless a write is actually refused. The collision also refuses
the *reader* for the instant of the swap, so a read retries the same way
(nw#225). Off Windows the default retries nothing, on either side. A file
that stays refused (a real access problem) raises after the ~0.6 s of
retries, per read.

The write and the delete are `dol.atomic_write()` /
`dol.atomic_delete()` with a `dol.atomic.Retry` (nw#213); files
are created `0o600`, as the store’s records always were.

### *class* nw.jobs.DurationLearningMiddleware(`*`, durations, index, lock, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Bases: `Middleware`

Keyed, percentile duration learner — a cousin of `au.MetricsMiddleware`.

Records the render wall-time under the job’s ETA-key candidates, so a cold
specific key backs off to a warmer coarse one. The specific `learned`
keys get the whole-job sample. The coarse `output_kind` key is \*\*shared
across operations\*\* and means *seconds per unit*, so a job that has
specific keys writes it only when it declared `params["units"]`, and
then with `elapsed / units`. Such a job of unknown multiplicity never
touches the shared bucket: forgetting `units` costs a cold coarse
bucket, never a corrupted one (nw#67 — a 4-render job used to write its
4-fold duration into the `image` bucket single-image jobs read from).
A job whose *only* key is the coarse one (no model/operation) keeps
learning in it as before — it has nowhere else to learn. Such a job that
really covers N units should still declare `units`, or it writes its
N-fold duration into the shared bucket, exactly as before nw#67. Two deliberate departures
from `au`’s built-in metrics:

- **Self-timed** (`time.monotonic` in `before_compute` → `after_compute`)
  rather than reading `result.duration`: `ThreadBackend` constructs a
  *fresh* COMPLETED `ComputationResult` whose `created_at` is the
  completion instant, so `result.duration` is ~0 and useless. (Surfaced
  as an `au` finding.)
- **Cache-hits are never learned** — a ~0s cache hit would drag the median
  to zero. The job’s `cached` flag (mirrored from a `cache_hit` event
  during the run) gates recording.

Its `_start` map doubles as the in-process **liveness signal** the stale
reaper uses (a RUNNING au record whose key is not in `_start` and whose
`started_at` is old is a dead worker).

#### after_compute(key, result)

Called after computation completes.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### before_compute(func, args, kwargs, key)

Called before computation starts.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### claim_locked(key, `*`, run_token)

Mark `key` live before its worker thread has started (caller holds
the lock). `before_compute` re-stamps the time; `after_compute` /
`on_error` release it, [`release_locked()`](_autosummary/nw.jobs.html.md#nw.jobs.DurationLearningMiddleware.release_locked) undoes it if the launch
itself fails. Without it a cancel plus a re-enqueue inside the window
before the thread registers launched a second worker (nw#128).

`run_token` is the run whose `worker_exited_at` the end hooks stamp:
they run after au’s terminal write, so a cancelled key is not freed for
another replica before the old run’s outcome has landed (nw#149).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### is_running_locked(key)

`is_running()` for a caller already holding the runtime lock
(it is this middleware’s lock too, and not reentrant).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### on_error(key, error)

Called when computation fails (`error` may be a BaseException).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### release_locked(key)

Undo [`claim_locked()`](_autosummary/nw.jobs.html.md#nw.jobs.DurationLearningMiddleware.claim_locked) when the launch itself failed.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.jobs.ERROR_KINDS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('refused', 'cancelled', 'crashed')*

The whole `Job.error_kind` vocabulary, in that order. A host that exports it
to clients reads this rather than listing the constants itself, so a kind added
here reaches it without an edit (nw#178, reelee#787). `Job.error_kind` only:
[`nw.batches.output()`](_autosummary/nw.batches.html.md#nw.batches.output) adds `batches.MISSING` for a job whose record is gone.

### nw.jobs.ERROR_KIND_REFUSED *= 'refused'*

`Job.error_kind` values — see [`Job.error_kind`](_autosummary/nw.jobs.html.md#nw.jobs.Job.error_kind).

### nw.jobs.ESTIMATE_FROM_RENDER *= 'render'*

Where a job’s estimate came from (`estimate()["estimate_source"]`, and the
record’s `cost["estimate_source"]`): the host’s `estimated_usd=`, the
re-quoted `params["plan"]`, `params["estimated_usd"]`, or (record only) a
render event that replaced a non-host figure. `None` = none.

### *class* nw.jobs.Job(job_id, kind, label, status, idempotency_key, params=dict(), submitted_by=None, created_at=None, started_at=None, finished_at=None, queue_wait_s=None, elapsed_s=None, progress=JobProgress(), predicted_total_s=None, remaining_s=None, eta_ts=None, eta_s=None, pct=None, confidence=None, label_hint=None, eta_key=None, cost=JobCost(), cached=False, worker_silent_s=None, provider_phase=None, provider_queue_position=None, provider_started_at=None, worker_responsive=None, artifact_ref=None, result=None, error=None, error_kind=None, error_detail=None, run_id=None, run_token=None, last_event_id=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Projected, JSON-serializable view of one job (see [`to_dict()`](_autosummary/nw.jobs.html.md#nw.jobs.to_dict)).

#### error_detail *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

the `detail` of the [`nw.GenreOpRefused`](_autosummary/nw.html.md#nw.GenreOpRefused) the job
raised ([`error_detail_of()`](_autosummary/nw.jobs.html.md#nw.jobs.error_detail_of)), so a client acts on it without parsing
`error`. `None` otherwise.

* **Type:**
  A refusal as data

#### error_kind *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

`"refused"` (the op
raised [`nw.GenreOpRefused`](_autosummary/nw.html.md#nw.GenreOpRefused) — a deliberate refusal with a message for the
person), `"cancelled"` (stopped on request, or the op raised
[`nw.GenreOpCancelled`](_autosummary/nw.html.md#nw.GenreOpCancelled)), `"crashed"` (anything else — a bug, or a worker
that stopped beating). `None` while running and on success. `error` keeps the
text either way.

* **Type:**
  Why a job did not succeed, for a screen to say so

#### provider_phase *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

`"in_queue"` (waiting
in its line) or `"in_progress"` (being made), as the render’s events reported it.

`None` is *unknown*, never “in progress”: a job that is not running, a cache
hit, a non-fal op, a provider that reports no queue state. `started_at` alone
cannot answer this: it is when OUR worker started, which includes however long the
provider kept the work in line.

* **Type:**
  Where the PROVIDER says the work is, while the job runs

#### provider_queue_position *: [int](https://docs.python.org/3/builtins/functions.html#int) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

The provider’s `queue_position` while `provider_phase` is `"in_queue"`
(0 = next), else `None`.

#### provider_started_at *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

When the provider first reported the work in progress (ISO UTC), else `None`.
A job that makes several provider calls reports the latest one’s start.

#### run_id *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

the `job_id`, the same
for every run of the key.

* **Type:**
  The job’s correlation id, stamped on its events

#### run_token *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

a re-run of the key gets a new one (nw#153), so a
host that dedupes terminal announcements keys on `(job_id, run_token)`.
`None` for a record written before runs had tokens.

* **Type:**
  This *run’s* identity

#### submitted_by *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

Who submitted the run, as the host named them at [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue)
(nw#192): an opaque id nw stores and returns, never interprets. `None`
when the host did not say, and for every run recorded before the field.

#### worker_responsive *: [bool](https://docs.python.org/3/builtins/functions.html#bool) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

Whether the worker is provably still alive, **by the reaper’s own rule**.

Derived from the same `_heartbeat_is_fresh` predicate `_maybe_reap`
consults, so a UI and the reaper can never disagree about what “alive”
means — a second definition living in a client is how a screen ends up
insisting a job is fine while the server is failing it.

`None` means *unknowable*, not *dead*: a job that is not running, or one
that never beat. `False` is a positive claim that contact has been lost.

#### worker_silent_s *: [float](https://docs.python.org/3/builtins/functions.html#float) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

Seconds since this job’s worker last stamped a heartbeat.

`None` when it has never beaten — a record written before heartbeats
existed, or a worker that died before its first beat. Absence is not a
duration, and rendering `None` as `0` would report the silent case as
the healthiest one.

### *exception* nw.jobs.JobAborted

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

A render raised something that is not an `Exception` (`KeyboardInterrupt`,
`asyncio.CancelledError`, a custom `BaseException`). The worker re-raises
it as this so au records the job FAILED instead of leaving it RUNNING forever.

### *class* nw.jobs.JobCost(estimated_usd=None, actual_usd=None, cache_hit_savings_usd=None, actual_is_lower_bound=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

#### actual_is_lower_bound *: [bool](https://docs.python.org/3/builtins/functions.html#bool) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

True when the run reported `has_unknown_costs` — some call that may
have billed is not in `actual_usd` (it had no price, or it failed:
falaw cannot know whether a failed call was billed, nw#214), so the figure
UNDER-states the spend. Also True when the run ended without its final
figures (its render raised, or its worker died and was reaped) after
reporting a spend (nw#232).

Its whole job is to keep a `$0` readable. Without it, `actual_usd`
conflates two answers a spend surface must never merge: “this run cost
nothing” (a cache hit — a known zero) and “we do not know what this run
cost” (an unpriceable call ran). A UI that renders the second as *free*,
or a bound that reads it as *under budget*, is the failure this field
exists to make impossible.

`None` means the render never reported either way — an older caller, or
a job that died before finishing. `None` is not `False`: absence of the
flag is not a claim that the total is exact.

#### estimated_usd *: [float](https://docs.python.org/3/builtins/functions.html#float) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

Predicted spend, re-quoted at today’s rates when a plan was supplied.

`None` means unknown, and unknown always requires approval — it is what
a plan whose calls carry no `falaw.CostBasis` re-prices to. Never
the plan-time figure passed in alongside such a plan: that number was true
when it was written and falaw’s rate tables have moved since (nw#74).

### *class* nw.jobs.JobNotifier

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A change counter with a wakeup: “some job of this project changed state”.

One per project runtime, so a change in one project never wakes another’s
waiters. Waiters read `count()` BEFORE inspecting jobs and hand it to
[`wait()`](_autosummary/nw.jobs.html.md#nw.jobs.JobNotifier.wait), so a change landing in between is not lost. The wakeup is a
*hint*: reaping and other processes’ workers change jobs without calling
`notify()`, so a waiter bounds its timeout and re-reads.

#### wait(seen, timeout)

Block until the counter moves past `seen` or `timeout` seconds pass.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *class* nw.jobs.JobProgress(stage_index=None, stage_count=None, current_transform=None, fraction=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

### *class* nw.jobs.JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s=<factory>, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Tunables for the job manager. All keyword-configurable; sensible defaults.

ETA knobs (`n_min` … `prior_total_s`) mirror the design report §5.7.

#### approval_threshold_usd *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 1.0*

Estimated cost at/above which a render requires explicit approval.

#### cache_hit_floor_s *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.5*

Predicted total for an all-cache-hit plan (`confidence="exact"`).

#### default_prior_total_s *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 30.0*

Prior when even the output kind is unknown.

#### dur_buckets_s *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[float](https://docs.python.org/3/builtins/functions.html#float), ...]* *= (4.0, 8.0, 12.0)*

Upper edges of the output-duration buckets for `per_second` models.

#### heartbeat_interval_s *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 20.0*

How often a running worker stamps `heartbeat_at` on its index record.

Liveness has to be a fact in the **shared store**, not in one process’s
memory, or a second API replica cannot tell a live job from a dead one.
Cheap: one small atomic file write per job per interval.

#### heartbeat_stale_s *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 120.0*

A heartbeat younger than this proves the worker is alive **anywhere**.

Generously larger than `heartbeat_interval_s`: the beat is a Python
thread, and a render holding the GIL in a C extension can delay it well
past one interval. The asymmetry is deliberate — a late beat costs a
slower reap, while an eager one destroys a live job’s record.

#### index_retention_s *: [float](https://docs.python.org/3/builtins/functions.html#float) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= 2592000.0*

A finished, announced run whose end is older than this leaves the live
index for the archive when [`list_jobs()`](_autosummary/nw.jobs.html.md#nw.jobs.list_jobs) next scans it (nw#169), so
the scan, and every poll, stays bounded by recent work instead of growing
with the project’s whole history. [`get_job()`](_autosummary/nw.jobs.html.md#nw.jobs.get_job) and [`cancel_job()`](_autosummary/nw.jobs.html.md#nw.jobs.cancel_job)
still answer for an archived id. `None` keeps every run in the index.

#### index_sweep_interval_s *: [float](https://docs.python.org/3/builtins/functions.html#float) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= 3600.0*

How often (per process and project) [`list_jobs()`](_autosummary/nw.jobs.html.md#nw.jobs.list_jobs) looks for runs to
archive, so the look is not repeated on every poll. `None`: never; the
host schedules [`archive_finished_runs()`](_autosummary/nw.jobs.html.md#nw.jobs.archive_finished_runs) instead (nw#174).

#### jobs_dirname *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= '.nw/jobs'*

Sub-path under `project.root` for the job stores (nw’s `.nw/` convention).

#### n_min *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 3*

Minimum samples for a key before its prediction is `"learned"` (not prior).

#### never_started_after_s *: [float](https://docs.python.org/3/builtins/functions.html#float) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

au
PENDING or no au entry, no `started_at`), with no worker here or beating
anywhere, is failed as `NEVER_STARTED_REASON` by the archive sweep
(nw#174), so an orphaned record (nw#117) ends instead of lingering.
`None` (default): a queued run is never failed for waiting, since a
custom backend’s queue can be long, and a run that starts after being
failed writes RUNNING over FAILED after its failure was announced.

* **Type:**
  A run still queued this long after it was created (never started

#### overrun_factor *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 1.5*

Synthesize `p90 = p50 * overrun_factor` when a real p90 isn’t available.

#### pct_ceil *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 99*

Never *compute* 100% — only the → succeeded transition sets 100.

#### prior_total_s *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [float](https://docs.python.org/3/builtins/functions.html#float)]*

Cold-start priors by output kind (drives the honest “estimating…” label).

#### sample_window_k *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 20*

Keep only the most-recent K duration samples per key (robust to drift).

#### stale_running_s *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 900.0*

A RUNNING record older than this with no live worker is reaped as
`FAILED("worker died — resumable")` (kills the stuck-toast bug).

#### terminal_hook_attempts *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 3*

How many announcements of one run a failing terminal hook gets before
nw gives up on it (logged once). Hooks that already succeeded for the run
are not called again, so a broken hook never makes the healthy ones re-fire
on every poll.

#### terminal_hook_lease_s *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 300.0*

How long a claim to announce a run excludes every other claimant, this
replica’s threads included (the `announce_claim` lease on its record).

Well above a slow hook: a lease that expires while its hooks still run lets
a second claimant announce the run again. A claimant that crashed mid-hooks
holds the run this long, then the next read retries it. Replicas’ clocks
are assumed to agree to well within it, as for `heartbeat_stale_s`.

### nw.jobs.NEVER_STARTED_REASON *= 'never started — resumable'*

A queued run older than `never_started_after_s` with no worker anywhere.

### nw.jobs.UNREADABLE_PLAN_REASON *= "params['plan'] could not be read as a falaw Plan, so its cost cannot be quoted; see the server log for what went wrong"*

Why a quote came back unknown when the plan itself was unreadable.

A fixed sentence rather than the exception text: this string reaches a job
surface, and an exception’s message is written for an operator reading a log,
not for whoever is deciding whether to approve a spend.

### nw.jobs.archive_finished_runs(project, `*`, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Move every run that ended more than `config.index_retention_s` ago
from the live index to the archive, now; return their ids (nw#174).

The same move [`list_jobs()`](_autosummary/nw.jobs.html.md#nw.jobs.list_jobs) makes on its throttled scan, for a host to
schedule off the request path, e.g. a big project’s first sweep after an
upgrade (seconds at 10k runs). With `index_sweep_interval_s=None` it is
the only sweep: `list_jobs` then never writes to archive.

An old run that is not over yet is settled first (`_settle_straggler()`):
a run nobody announced is read, which reaps a dead worker and announces
the end, and, only when `never_started_after_s` is set, a run queued
that long with no worker anywhere is failed as never started. They then
leave on a later sweep, so no record costs a lock on every sweep forever.
Best-effort per run, like `list_jobs`’s.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### nw.jobs.cancel_job(project, job_id, `*`, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Request cancellation. **Idempotent.** `None` if unknown.

Sets a durable should-cancel flag (a running stage stops at its next
boundary) *and* flips the au record terminal at once via `au.cancel_task`
(which builds the handle **with the backend** so `terminate` is reached).
The `cancel_requested` flag is authoritative, so the job reads
`cancelling` → `cancelled` even where the store’s compare-and-set does
not span writers (au>=0.1.11, nw#216).

**A job that has already finished is not cancelled — the call is a no-op**
and returns the job unchanged. Because the flag is authoritative for
status, setting it on a terminal record rewrote a SUCCEEDED job to
`cancelled` and dropped its `result` and `pct` (and a FAILED job’s
`error`): work that ran, finished and *billed*, reported as though it had
not. Cancelling is a request about the future, and there is no future left
to change.

* **Return type:**
  [`Job`](_autosummary/nw.jobs.html.md#nw.jobs.Job) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.jobs.check_job_spec(params)

Raise what [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) would raise for malformed `params`
(`ValueError` on a bad `units`), before anything is launched.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.jobs.checked_usd(value, `*`, name='estimated_usd')

`value` as a `float` if it is a price nw can gate on, else `ValueError`.

A `float` so that what is stored is JSON (a numpy scalar or a
`Fraction` passes the check and would fail the index write).

`None` (unknown) or a finite, non-negative real. A bool is refused (it is
an `int`), and so is NaN: `nan >= threshold` is `False`, so a NaN
price would pass every approval gate as cheap. So is an `int` too large
for a `float`, as `ValueError` rather than `OverflowError`, so a
caller that tolerates a bad price catches one exception type. `name`
is the figure the error message names.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.jobs.enqueue(project, kind, params, \*, on_event=None, dispatch=None, backend=None, idempotency_key=None, label=None, capture_context=None, secrets=None, estimated_usd=<object object>, submitted_by=None, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Enqueue a billable render as a background job. Returns a [`Job`](_autosummary/nw.jobs.html.md#nw.jobs.Job)
(`status="queued"`) **immediately** — the call never blocks and never
bills on the calling thread.

The request context (fal credentials + the resolved `Project`) is
captured now and re-established inside the worker so the job outlives its
request. If a *live* (non-terminal) job with the same `idempotency_key`
already exists, that job is returned instead of launching a duplicate.

* **Parameters:**
  * **project** – the `nw.Project` the render operates on.
  * **kind** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – dispatch key selecting the render callable (e.g.
    `"journey.full_auto"`, `"panel.animate"`).
  * **params** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)) – render parameters (also the ETA-key + default-idempotency
    basis). A `"plan"` entry must be a **\`\`falaw.plan_to_dict\`\`
    dict, not a live** `falaw.Plan`: the whole `params`
    mapping is JSON-serialized into the job index, so a `Plan`
    object raises there. The dict hashes to the identical
    `plan_hash` (`_plan_for_identity()`) and re-quotes the same
    way, so nothing is lost by serializing it — [`estimate()`](_autosummary/nw.jobs.html.md#nw.jobs.estimate),
    which never writes a record, accepts either. A `"units"` entry
    (a positive `int`) says how many `output_kind` units the
    job’s wall-time covers — `4` for four image renders. Only a job
    that declares it teaches the shared coarse `output_kind` ETA
    bucket, per unit (nw#67); see [`DurationLearningMiddleware`](_autosummary/nw.jobs.html.md#nw.jobs.DurationLearningMiddleware).
  * **on_event** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)], [`None`](https://docs.python.org/3/builtins/constants.html#None)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – sink for the render’s lifecycle events (reelee wires this to
    its `agent_log` / SSE tail). Events are stamped with
    `job_id`/`run_id` and mirrored into progress/cost/eta.
  * **dispatch** ([`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `{kind: callable}` table. Each callable is invoked as
    `callable(project, params, *, job_id, on_event, should_cancel)`
    (only the kwargs it declares are passed) and should return a
    JSON-serializable result payload.
  * **backend** (`ComputationBackend` | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – advanced override; default is the managed `ThreadBackend`
    (which carries the duration-learning middleware + liveness map).
  * **idempotency_key** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – dedup handle; default derived from `falaw.plan_hash`
    of `params["plan"]` when present, else a stable hash of params.
  * **label** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – human tray label; default derived from `kind`/`params`.
  * **capture_context** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], [`AbstractContextManager`](https://docs.python.org/3/library/contextlib.html#contextlib.AbstractContextManager)[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – optional caller-supplied context hook. Called **now**
    (on the request thread) to snapshot any request-scoped state the
    caller needs re-established inside the worker, returning a context
    manager entered around the render on the worker thread. `nw.jobs`
    handles fal credentials itself (`falaw` is its dependency); this
    hook is how a caller re-binds credentials it owns without `nw`
    importing them — e.g. reelee’s BYO vision (aix) + ElevenLabs keys,
    which otherwise fall back to owner/env in a background job because
    `ThreadBackend` does not copy `ContextVars` into the worker.
    The hook runs **under the runtime’s non-reentrant lock**
    (`rt.lock`, which also holds every other replica sharing the
    jobs root out of the index), so it must be quick and must not call
    back into `nw.jobs` (`enqueue`, `get_job`, `cancel`…): that
    would deadlock. If `backend.launch` then fails, the returned context
    manager is entered and exited once, so anything it acquired in the
    call itself is released (outside the lock, so its `__enter__`/
    `__exit__` run once, on the request thread); it is otherwise
    entered only by the worker.
  * **secrets** ([`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – the caller’s per-call credentials ([`nw.Secrets`](_autosummary/nw.html.md#nw.Secrets); any
    mapping is coerced), for a render that spends a bring-your-own
    key. Held **in memory only**: never written to the job index
    (`params` is — never put a key there), never logged, and it
    reaches the render callable only when that callable declares a
    `secrets` keyword — the same accepts-it-or-not rule as
    `job_id` / `on_event` / `should_cancel`. A `"fal"` secret
    is also bound as the worker’s fal credential
    ([`nw.secrets.using_secrets()`](_autosummary/nw.secrets.html.md#nw.secrets.using_secrets)), innermost, so an explicit key
    wins over an ambient one. The explicit counterpart of
    `capture_context`: what that hook re-binds ambiently, this
    threads by hand.
  * **estimated_usd** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None) | [`object`](https://docs.python.org/3/builtins/functions.html#object)) – the price the **host** computed for this job, recorded
    as its `cost.estimated_usd` in place of nw’s own (the plan
    re-quote, else `params["estimated_usd"]`, which a client may
    have chosen). `None` records *unknown*. Not part of `params`,
    so it never enters the job id: a price that drifts with the graph
    does not split dedup, and a dedup onto a live job keeps that
    job’s figure (nw#144). Omitted, nothing changes.
  * **submitted_by** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – who is submitting, as the host names its caller (a
    principal id), recorded as [`Job.submitted_by`](_autosummary/nw.jobs.html.md#nw.jobs.Job.submitted_by). Like
    `estimated_usd` it is not part of `params` and never enters the
    job id, so two callers submitting the same work share one job, and
    a dedup onto a live job keeps the submitter of the run already
    going; a re-run of a finished key records the new one. So the
    returned `Job.submitted_by` may differ from the argument: that is
    how a host detects that its caller joined a run someone else
    started, and must not bill the joiner for it.
  * **config** ([`JobsConfig`](_autosummary/nw.jobs.html.md#nw.jobs.JobsConfig)) – tunables (see [`JobsConfig`](_autosummary/nw.jobs.html.md#nw.jobs.JobsConfig)).
* **Raises:**
  * [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – if `kind` is not in `dispatch`.
  * [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – if `params["units"]` is present but not a positive `int`,
        `estimated_usd` is neither `None` nor a finite, non-negative
        number (see [`checked_usd()`](_autosummary/nw.jobs.html.md#nw.jobs.checked_usd)), or `submitted_by` is neither
        `None` nor a string with a non-space character.
* **Return type:**
  [`Job`](_autosummary/nw.jobs.html.md#nw.jobs.Job)

### nw.jobs.error_detail_of(error, `*`, secrets=None)

The refusal `error` carries as data, or `None`.

Only a [`nw.GenreOpRefused`](_autosummary/nw.html.md#nw.GenreOpRefused)’s `detail`, and only when it survives a
strict JSON round trip (the job store persists it, and a NaN or infinity
would make every response carrying the job unserialisable): a detail that
does not is dropped rather than failing the job’s bookkeeping. Every string
in it is redacted of `secrets`, as the job’s `error` text is.

```pycon
>>> from nw.genres import GenreOpRefused
>>> error_detail_of(GenreOpRefused("cap", detail={"limit_usd": 10.0}))
{'limit_usd': 10.0}
>>> error_detail_of(GenreOpRefused("cap", detail={"limit_usd": float("inf")})) is None
True
>>> error_detail_of(GenreOpRefused("x", detail={"echo": ["key=sk-1"]}), secrets={"fal": "sk-1"})
{'echo': ['key=<redacted:fal>']}
>>> error_detail_of(ValueError("bug")) is None
True
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.jobs.error_kind_of(error)

`"refused"` | `"cancelled"` | `"crashed"` for an exception a job raised.

```pycon
>>> from nw.genres import GenreOpRefused, GenreOpCancelled
>>> [error_kind_of(e) for e in (GenreOpRefused("no song"),
...                             GenreOpCancelled(), ValueError("bug"))]
['refused', 'cancelled', 'crashed']
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.jobs.estimate(project, kind, params, \*, estimated_usd=<object object>, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Dry-run cost gate **without enqueueing**.

Returns `{estimated_usd, estimate_source, has_unknown_costs,
approval_threshold_usd, requires_approval, quote}`. Unknown cost always
requires approval (preserves the one-price-per-clip gate).

**The gate quotes, it does not remember.** When `params["plan"]` is
present its cost is re-quoted at today’s rates through
[`nw.pricing.current_quote()`](_autosummary/nw.pricing.html.md#nw.pricing.current_quote), and a caller-supplied
`params["estimated_usd"]` is ignored — exactly as
`_default_idempotency_key()` ignores it for the dedup basis. A
persisted plan’s figure is frozen at plan time, and falaw’s rate tables
move (0.0.46 re-quoted premium LLM calls tenfold upward), so gating on
the stored number under-quotes the run: the one direction a spend
decision must never err in (nw#74).

A supplied plan that cannot be re-quoted — no `cost_basis` on its calls,
an unparseable payload, a model that has left the catalogue — yields
`estimated_usd=None`, which requires approval. Refusing to name a price
is the safe answer; repeating yesterday’s is not.

Without a plan the gate falls back to `params["estimated_usd"]`, whose
provenance nw cannot see; `quote` is then `None` to say so. When there
*is* a quote it carries `caller_estimated_usd` — what the caller passed,
reported beside today’s number rather than discarded, so a surface can
show the movement.

`estimated_usd` is a host’s own price, gated on exactly as
[`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) records it (`None` = unknown); the quote is still
reported beside it. `estimate_source` says which figure won:
`"host"`, `"plan"` (the re-quote) or `"caller"`
(`params["estimated_usd"]`), and `None` when there was none to take.

Raises `ValueError` on a malformed `params["units"]` or
`estimated_usd`, exactly as [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) does, so the gate never
approves what enqueue refuses.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.jobs.get_job(project, job_id, `*`, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

One job (projecting the au status + mirrored index metadata). `None` if
unknown. Reaps a stale-RUNNING record on read. Answers for an archived run
too (nw#169): a finished, announced run, so the read writes nothing.

* **Return type:**
  [`Job`](_autosummary/nw.jobs.html.md#nw.jobs.Job) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.jobs.job_id_for(project, kind, params, `*`, idempotency_key=None)

The id [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) would give this job, without enqueueing it.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.jobs.job_notifier(project, `*`, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

This project’s [`JobNotifier`](_autosummary/nw.jobs.html.md#nw.jobs.JobNotifier) (built with its runtime).

* **Return type:**
  [`JobNotifier`](_autosummary/nw.jobs.html.md#nw.jobs.JobNotifier)

### nw.jobs.latest_job(project, `*`, kind, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

The newest run of `kind` (by `created_at`), wherever its record is:
live, recently finished, or archived (nw#169). `None` if this project
never ran one. For the index alone, `list_jobs(p, kind=k, limit=1)`.

The answer is the newest of the index’s runs of `kind` and the run its
pointer names (nw#185): `rt.latest` holds, per kind, the newest
*archived* run, set by the one function that archives
(`_archive_if_settled()`) before the run leaves the index, so a poll
never scans the archive. A project whose archive predates the pointers is
backfilled by one scan (`_backfill_pointers()`); after it, a kind with
no pointer has no archived run. A pointer naming a vanished record or a
run of another kind (a reused `idempotency_key`) triggers a rescan that
repairs it.

Gap: a run archived by an nw older than this one (a replica not yet
upgraded) moves no pointer. The first backfill finds it; after that, only
a rescan does, which happens only when that kind’s pointer dangles, so
behind a valid pointer to an older run it is not found.

Like [`get_job()`](_autosummary/nw.jobs.html.md#nw.jobs.get_job), the read may reap a stale run.

* **Return type:**
  [`Job`](_autosummary/nw.jobs.html.md#nw.jobs.Job) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.jobs.list_jobs(project, `*`, status=None, kind=None, limit=50, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Jobs for this project, **newest first**, optionally filtered by status
and by `kind` (the [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) dispatch key). Both filters apply
before `limit`: `list_jobs(p, kind="footage.score", limit=1)` is the
newest run of that kind in the index however many newer runs of other
kinds there are (nw#185).

Backed by the per-project active-jobs index (not by scanning the au store,
whose missing-key-returns-PENDING gotcha makes membership meaningless).
Runs that ended more than `config.index_retention_s` ago move to the
archive during the scan and are not listed (`_archive_old_runs()`);
[`latest_job()`](_autosummary/nw.jobs.html.md#nw.jobs.latest_job) reaches the newest of a kind there.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Job`](_autosummary/nw.jobs.html.md#nw.jobs.Job)]

### nw.jobs.predict_total_s(eta_candidates, output_kind, `*`, durations, expected_cache_hit=False, units=None, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

Predict the total render seconds for a job as `(p50, p90, confidence)`.

Walks the ETA-key candidates most-specific-first; the first key with
`>= n_min` samples wins (median, with a real or synthesized p90). Falls
back through the coarse key, the output-kind key, then the cold prior. An
all-cache-hit plan short-circuits to `cache_hit_floor_s` (`"exact"`).

`units` scales the per-unit answers — a `learned_coarse` hit and the
cold prior — to the job; a specific `learned` key already holds
whole-job samples and is returned as is. `None` means one.

* **Return type:**
  `_Prediction`

### nw.jobs.register_terminal_hook(name, hook)

Call `hook(project, job)` when a job’s run ends (nw#151).

“Ends” is the first time the run is read terminal — succeeded, failed or
cancelled — wherever that happens: the managed backend’s worker as it
finishes, [`cancel_job()`](_autosummary/nw.jobs.html.md#nw.jobs.cancel_job), the stale-worker reaper, any [`get_job()`](_autosummary/nw.jobs.html.md#nw.jobs.get_job) /
[`list_jobs()`](_autosummary/nw.jobs.html.md#nw.jobs.list_jobs), or [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) about to replace a finished run nobody
read. A re-run of the key is a new run and is announced again.

- **Every project.** Hooks are process-wide: they fire for every project nw
  runs jobs in, a guest genre’s included, so a hook filters on `project`.
- **Cancelled as of the announcement.** A cancelled job is announced at
  once, while its worker may still be running (cancel is cooperative) and
  may still add cost, so the cost it is announced with may be refined later
  (nw#277, nw#268): the worker may add spend after the announcement, and a
  lower-bound flag settled later (`cost["actual_is_lower_bound"]`, nw#249,
  nw#262: the worker raised, or died without reporting its end) never reaches
  the hook. So a host that records or bills a cancelled run’s spend reads the
  job ([`get_job()`](_autosummary/nw.jobs.html.md#nw.jobs.get_job)) once its worker has ended (`worker_exited_at` is
  set), never the announcement; a figure taken from the announcement is a
  floor. Re-announcing a changed cost is the option held in reserve, for the
  day a host bills from the announcement.
- **On the reading thread**, outside nw’s locks (a hook may call back into
  `nw.jobs`). Inside [`list_jobs()`](_autosummary/nw.jobs.html.md#nw.jobs.list_jobs) it adds to that poll’s latency.
- **At least once, per hook.** A hook that raises is logged, never
  propagated, and called again on a later read, up to
  `JobsConfig.terminal_hook_attempts` announcements of that run; the hooks
  that already returned are not called again. The exception is
  [`enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) replacing a finished run: that run’s record is gone, so a
  > hook failing there is not retried.
- **Once, across replicas** sharing a jobs root on a lockable filesystem:
  the claim is a lease written on the run’s record under the index lock
  (`JobsConfig.terminal_hook_lease_s`), so a run is announced by one
  thread of one replica at a time. A host still dedupes, on
  `(job.job_id, job.run_token)` since a re-run shares the `job_id`, for
  the two cases that defeat it: a claimant that dies after a hook returned
  but before recording it (the run is re-announced once its lease
  expires), and a filesystem that refuses locks (nw logs a warning).

Runs recorded before this existed are never announced. Remove one with
`del terminal_hooks[name]`.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any), [`Job`](_autosummary/nw.jobs.html.md#nw.jobs.Job)], [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### nw.jobs.summarize(project_root, `*`, limit=50, config=JobsConfig(n_min=3, sample_window_k=20, pct_ceil=99, overrun_factor=1.5, cache_hit_floor_s=0.5, dur_buckets_s=(4.0, 8.0, 12.0), prior_total_s={'image': 12.0, 'video': 90.0, 'audio': 15.0}, default_prior_total_s=30.0, stale_running_s=900.0, heartbeat_interval_s=20.0, heartbeat_stale_s=120.0, terminal_hook_attempts=3, terminal_hook_lease_s=300.0, approval_threshold_usd=1.0, index_retention_s=2592000.0, never_started_after_s=None, index_sweep_interval_s=3600.0, jobs_dirname='.nw/jobs'))

This project’s jobs **without provisioning it**. Newest first.

[`list_jobs()`](_autosummary/nw.jobs.html.md#nw.jobs.list_jobs) looks like a read and is not. It calls `_runtime()`,
which creates `.nw/jobs/{au,index,durations}` and memoizes a
`_JobsRuntime` — \*which owns a render `ThreadBackend``* — into the
unbounded module-global ``_RUNTIMES`. Measured on a never-rendered
project:

```default
before: .nw/jobs exists? False   _RUNTIMES size: 0
list_jobs(project)  ->  0 rows
after : .nw/jobs exists? True ['au', 'durations', 'index']
        _RUNTIMES size: 1, runtime owns a ThreadBackend
```

A cross-project dashboard polling N projects is exactly the caller that
turns that into render machinery for every project a user has ever glanced
at, held for the life of the process. So this reads what is there and
creates nothing: \*\*no directory, no backend, no `_RUNTIMES` entry\*\*, and
`[]` for a project that has never run a job.

It also performs neither write `_read_job()` does:

- **No reaping.** Marking someone else’s job failed is a write, and a
  read-only fan-out across projects has no business doing it. A job that
  needs reaping will be reaped by a caller that is actually looking at it.
- \*\*No `pct_floor` persistence.\*\* The monotonic floor is a write too.
  Progress may therefore appear to tick backwards *within this view* if a
  prediction lengthens; that is the honest cost of not writing, and the
  per-project view still holds the floor.

Status still comes from the au store, never from the index record’s own
`status` field: `FileSystemStore` synthesizes `PENDING` for a missing
key, so membership lives in the index while *outcome* lives in the store,
and trusting the index’s copy reports finished jobs as queued.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Job`](_autosummary/nw.jobs.html.md#nw.jobs.Job)]

### nw.jobs.terminal_hooks *: Registry* *= <Registry nw.jobs.terminal_hooks>*

`{name: hook}`; each hook is called as `hook(project, job)` when a run
ends ([`register_terminal_hook()`](_autosummary/nw.jobs.html.md#nw.jobs.register_terminal_hook)). `on_conflict="error"` so two hosts
cannot silently claim one name.

### nw.jobs.to_dict(job)

Serialize a [`Job`](_autosummary/nw.jobs.html.md#nw.jobs.Job) to the JSON contract (design report §7.4).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)


# _autosummary/nw.media_catalog.html.md

# nw.media_catalog

Make a genre project’s media *retrievable* from its host — the host’s artifact catalog.

A still, a recording or a render that lands in a genre’s project is a file on disk,
recorded in the graph by its content-addressed id. The host serves media through
`GET /api/artifacts/{id}/bytes`, which answers only for ids registered in the
project’s catalog. Until something registers it, asking for an id the graph holds
answers **404**: a project that looks complete in every census and delivers nothing.

This module is that registration, written once (nw#92). braidio’s importer and
muvid’s hosted productions each carried a copy of it; two copies of a wire contract
whose row shape belongs to the host is how they drift. nw is where every genre
already meets the host (project factories, genre ops, [`nw.delivery`](_autosummary/nw.delivery.html.md#module-nw.delivery)), so the
writer lives here and the genres call it.

Two writes make an id resolvable, and the order between them is the whole
correctness argument:

1. the **blob** lands at `blobs/<sha256>` — the filename *is* the digest;
2. the **row** lands at `catalog/<sha256>.json`, second and only once the blob is
   there, because the host’s route reads the row first: a row with no blob behind
   it is not a 404, it is a 500 from inside a stream that already promised a 200.

Three decisions that are the point rather than detail:

- **The id IS the content hash** (SHA-256 of the bytes, 64 lowercase hex). The graph
  already recorded `artifact_id=<sha256>` in every body that names the file, so
  registering under any other id yields a populated catalog and a project that still
  404s on every id it holds. It is the digest lacing computes (pinned by a test).
- **Blobs are HARDLINKED, never copied.** The media is already inside the project; a
  copy would double a 300 MB production on the server’s disk. The link is safe, not
  merely cheap, *because* the name is the digest: a shared inode can only ever be
  rewritten with identical bytes. A destination that cannot link **refuses**
  ([`CrossDeviceCatalog`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CrossDeviceCatalog)) instead of quietly copying gigabytes, unless the
  caller asks to pay for the copy (`allow_cross_device_copy=True`).
- \*\*A row’s `url` is never a `file://` path.\*\* It is the host’s own bytes route.
  A row registered by hand with a `file://` url once reached an `<img src>` and
  put the owner’s home directory into a page’s DOM: a local path in a served record
  is a disclosure, and it is also wrong — the consumer is not on this machine.

**Writing another package’s record shape.** The layout is lacing’s
(`ArtifactStore.from_directory`: a `catalog/` of JSON documents beside a
`blobs/` of content-addressed files), but the row *shape* belongs to the host
that reads it, and the host validates with `extra="forbid"`. nw cannot import the
host (the dependency runs the other way), so the shape is carried here as a declared
**wire contract** — [`CatalogRow`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CatalogRow) — and `tests/test_media_catalog.py`
validates rows through the host’s own model whenever the host is importable.

**One refusal guards the whole module**: [`assert_local_backend()`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.assert_local_backend). Rows written
next to a project whose host reads its artifacts from an object store would make
every id 404 while the write reported success — the defect this module exists to
remove, reintroduced one layer up. [`HostArtifactCatalog`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.HostArtifactCatalog) checks it on every
registration unless told the caller already has.

**The shared store** (nw#95, [`nw.media_store`](_autosummary/nw.media_store.html.md#module-nw.media_store)) is the `store=` keyword of
[`HostArtifactCatalog`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.HostArtifactCatalog): opt-in, default `None` (the layout above, unchanged).

### Module Attributes

| [`DELIVERY_CATALOG_SUBPATH`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.DELIVERY_CATALOG_SUBPATH)                         | Where the host keeps a project's artifact store, relative to the project root: lacing's layout, the host's directory name.                  |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------|
| [`CATALOG_KINDS`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CATALOG_KINDS)                                    | a row whose `kind` the host's `Literal` does not name fails validation at read time, which turns one unservable file into a broken catalog. |
| [`BYTES_ROUTE`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.BYTES_ROUTE)                                      | The route the host serves a registered artifact from.                                                                                       |
| [`BACKEND_ENV_KEY`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.BACKEND_ENV_KEY)                                  | The host's backend switch.                                                                                                                  |
| [`catalog_row`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.catalog_row)(artifact_id, \*, kind, generated_at) | The function spelling of [`CatalogRow.build()`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CatalogRow.build).                                               |

### Functions

| [`assert_local_backend`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.assert_local_backend)([env, remedy])              | Refuse to register into a filesystem the host will not read.                                  |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------|
| [`catalog_row`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.catalog_row)(artifact_id, \*, kind, generated_at) | The function spelling of [`CatalogRow.build()`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CatalogRow.build). |
| [`hash_file`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.hash_file)(path, \*[, chunk_size])                | SHA-256 of a file's bytes, read in chunks: the content id of that file.                       |

### Classes

| [`CatalogReport`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CatalogReport)([rows_written, ...])           | What registering a batch of media did, and what the catalog could not hold.   |
|-----------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`CatalogRow`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CatalogRow)()                                 | The host's artifact record, as JSON — a wire contract, not a model.           |
| [`HostArtifactCatalog`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.HostArtifactCatalog)(project_root, \*[, ...]) | The artifact catalog of the project at `project_root`, in the host's layout.  |

### Exceptions

| [`CatalogBackendMismatch`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CatalogBackendMismatch)   | The host reads its artifacts from somewhere other than the project's blobs.   |
|---------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`CorruptBlob`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CorruptBlob)              | A blob already stored under a digest does not hold the bytes it names.        |
| [`CrossDeviceCatalog`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CrossDeviceCatalog)       | The project's blob store cannot hardlink the media (another filesystem).      |

### nw.media_catalog.BACKEND_ENV_KEY *= 'REELEE_ARTIFACT_BACKEND'*

The host’s backend switch. Read, never written. The host treats every value
other than these as its local backend (an unrecognised value falls back to the
filesystem), so only these are refused — refusing more would block a write the
host would in fact read.

### nw.media_catalog.BYTES_ROUTE *= '/api/artifacts/{artifact_id}/bytes'*

The route the host serves a registered artifact from. A row’s `url` is this,
never a local path.

### nw.media_catalog.CATALOG_KINDS *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= frozenset({'audio', 'image', 'json', 'video'})*

a row
whose `kind` the host’s `Literal` does not name fails validation at read time,
which turns one unservable file into a broken catalog. A `text` artifact (an
`.srt` sidecar) has no home here; it is reported unregistered, never coerced.

* **Type:**
  Content categories the host’s catalog can hold. Deliberately not extended

### *exception* nw.media_catalog.CatalogBackendMismatch

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

The host reads its artifacts from somewhere other than the project’s blobs.

### *class* nw.media_catalog.CatalogReport(rows_written=0, rows_unchanged=0, blobs_linked=0, blobs_present=0, blobs_copied=0, bytes_copied=0, cross_device=False, unregistered=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What registering a batch of media did, and what the catalog could not hold.

#### unregistered *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]]*

`(path, reason)` for a file the catalog cannot hold — today only a kind
outside [`CATALOG_KINDS`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CATALOG_KINDS). Reported, never silently dropped: an
unregistered artifact is one a caller will ask for and not get.

### *class* nw.media_catalog.CatalogRow

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The host’s artifact record, as JSON — a wire contract, not a model.

Deliberately not a pydantic model: this is *the host’s* schema, and nw has no
business owning a second authority for it. It is a dict-builder with every
field spelled out, so a failure to load on the host’s side shows up as a diff
against these lists rather than as an absence.

#### FIELDS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('id', 'kind', 'url', 'width', 'height', 'duration_seconds', 'cost_usd', 'provenance', 'content_hash')*

Every key a row EMITS, in the host’s own order.

An omission is safe and an addition is fatal, which is the opposite of how it
first reads. Every field the host declares is optional except `id`,
`kind`, `url` and `provenance.generated_at`, so a key left out takes its
default — while a key the host does not know fails validation for the
**whole catalog**, because the host’s index validates every row. One unknown
key does not cost one artifact; it costs all of them. So: emit the minimum,
and only fields that have been in the host’s model long enough to be
everywhere.

#### PROVENANCE_FIELDS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('source', 'model', 'request_id', 'prompt', 'generated_at', 'triggered_by')*

it is
the newest field in the host’s model (2026-09-19) and emitting it would make
every row unreadable by an older host, whole catalog at a time. The cost is a
download named after its id instead of a friendly name. Put it back once every
host this writes for is reliably newer than that date.

* **Type:**
  The provenance keys a row emits. `filename` is deliberately ABSENT

#### *static* build(artifact_id, `*`, kind, generated_at, width=None, height=None, duration_s=None, note='')

One record, ready to serialize.

```pycon
>>> row = CatalogRow.build("ab" * 32, kind="image",
...     generated_at="2026-09-20T00:00:00Z", width=800, height=600)
>>> row["id"] == row["content_hash"] == "ab" * 32
True
>>> row["url"]
'/api/artifacts/abababababababababababababababababababababababababababababababab/bytes'
>>> sorted(row) == sorted(CatalogRow.FIELDS)
True
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### *exception* nw.media_catalog.CorruptBlob

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

A blob already stored under a digest does not hold the bytes it names.

### *exception* nw.media_catalog.CrossDeviceCatalog

Bases: [`OSError`](https://docs.python.org/3/builtins/exceptions.html#OSError)

The project’s blob store cannot hardlink the media (another filesystem).

### nw.media_catalog.DELIVERY_CATALOG_SUBPATH *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('.reelee', 'artifacts')*

Where the host keeps a project’s artifact store, relative to the project root:
lacing’s layout, the host’s directory name.

### *class* nw.media_catalog.HostArtifactCatalog(project_root, `*`, allow_cross_device_copy=False, check_backend=True, subpath=('.reelee', 'artifacts'), store=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The artifact catalog of the project at `project_root`, in the host’s layout.

`allow_cross_device_copy` pays for a copy where a hardlink is impossible
(refused by default). `check_backend=False` is for a caller that already
called [`assert_local_backend()`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.assert_local_backend) once for a whole batch. `subpath` is
where the host keeps the store inside a project.

A reader asks [`blob_path()`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.HostArtifactCatalog.blob_path) for an artifact’s bytes rather than joining
onto `blobs_dir` itself: the per-project `blobs/` directory is today’s
store, not a promise (nw#95 designs a shared one).

```pycon
>>> import tempfile, pathlib
>>> with tempfile.TemporaryDirectory() as d:
...     media = pathlib.Path(d, "song.wav"); _ = media.write_bytes(b"RIFF")
...     cat = HostArtifactCatalog(d)
...     aid = cat.register(media, kind="audio")
...     cat.has(aid), aid in cat.registered_ids(), cat.blob_path(aid).name == aid
(True, True, True)
```

#### blob_path(artifact_id)

Where `artifact_id`’s bytes are, or `None` if they are not stored.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

#### has(artifact_id)

Whether `artifact_id` resolves: its row AND its blob are both there.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### iter_rows()

Every row, parsed, in id order. For tests and diagnostics.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

#### register(path, `*`, kind, artifact_id=None, generated_at=None, width=None, height=None, duration_s=None, note='', report=None)

Register `path` (a file inside the project); return its id, or `None`.

`None` only for a `kind` the catalog cannot hold, which `report` (when
given) records; the caller keeps the file without an id rather than
inventing one. Pass `artifact_id` when the file is already hashed (a
300 MB clip is not worth reading twice): its *shape* is checked, because the
host validates the same shape and a row written under anything else is
accepted here and refused there; its value is trusted. `generated_at` is
when the artifact was first registered (default: now) and never moves once
a row exists; re-registering an unchanged artifact does not rewrite its row.

The file must resolve inside the project. A hardlink shares an inode, so
linking a file that lives elsewhere (directly, or through a symlink) would
let a rewrite out there change the bytes under a digest that names them.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### registered_ids()

Every artifact id this catalog currently has a row for.

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### store *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[SharedMediaStore](_autosummary/nw.media_store.html.md#nw.media_store.SharedMediaStore)]* *= None*

a [`nw.media_store.SharedMediaStore`](_autosummary/nw.media_store.html.md#nw.media_store.SharedMediaStore). `None` (default) keeps the
historical behaviour, bytes hardlinked from the media into the project’s own
`blobs/`. Given a store, the bytes go to the store first and the project’s
`blobs/<sha256>` becomes a hardlink *to the store’s blob*, so the host reads
exactly what it did, no second copy exists, and every host naming the same
store shares one inode. The catalog is registered with the store so its GC
marks from this catalog’s rows too.

* **Type:**
  nw#95

### nw.media_catalog.assert_local_backend(env=None, `*`, remedy='skip registration deliberately')

Refuse to register into a filesystem the host will not read.

Everything else here fails loudly — a missing blob raises, an unlinkable
destination raises, an unholdable kind is reported. Writing a correct
`catalog/` and `blobs/` next to a project whose host resolves artifacts out
of an object store would instead report complete success and leave every id
404ing. A caller that wants the graph without the catalog skips registration
explicitly; it does not get it by accident. `remedy` lets a caller name its
own way of doing that in the message (an importer’s opt-out flag, say).

```pycon
>>> assert_local_backend({})
>>> assert_local_backend({"REELEE_ARTIFACT_BACKEND": "fs"})
>>> assert_local_backend({"REELEE_ARTIFACT_BACKEND": "local"})  # host reads fs
>>> assert_local_backend({"REELEE_ARTIFACT_BACKEND": "aws"})
Traceback (most recent call last):
    ...
nw.media_catalog.CatalogBackendMismatch: ...
```

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.media_catalog.catalog_row(artifact_id, `*`, kind, generated_at, width=None, height=None, duration_s=None, note='')

The function spelling of [`CatalogRow.build()`](_autosummary/nw.media_catalog.html.md#nw.media_catalog.CatalogRow.build).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.media_catalog.hash_file(path, `*`, chunk_size=1048576)

SHA-256 of a file’s bytes, read in chunks: the content id of that file.

The same digest lacing computes for an `asset_id` (pinned by a test), kept
here so the writers can be reasoned about without the graph layer.

```pycon
>>> import tempfile, pathlib
>>> with tempfile.TemporaryDirectory() as d:
...     p = pathlib.Path(d, "x"); _ = p.write_bytes(b"abc")
...     hash_file(p)
'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/nw.media_store.html.md

# nw.media_store

One content-addressed blob store per user, shared by every genre and host (nw#95).

Before this, each genre kept its own copy of a project’s media (`~/.local/share/
{muvid,braidio,reelee*}`) and each host instance (staging, dev) held a full copy of
the same project. This module is the one place the bytes live.

Decisions (owner-confirmed on reeleehq/nw#104; recommendations in nw#95):

1. **Layout** — `<root>/<tenant>/<lifecycle_class>/<sha256>`, with `root` =
   `~/.local/share/nw/media` (nw owns the writer, so nw owns the data home).
   `tenant` is `local` on a workstation and a caller’s hashed id when hosted.
2. **Blobs are keyed by content; rows are not.** Five renders with identical bytes
   are one blob and five rows, each with its own name, project and provenance.
   Nothing a user sees collapses; only the disk copy does. (This is the amendment to
   reelee’s `docs/adr_asset_surfaces.md` §6.)
3. **Hosts share blobs, keep a catalog each.** A host opts in by naming the store
   (`HostArtifactCatalog(..., store=...)`). The host keeps reading its own
   `blobs/<sha256>`; that entry is a hardlink to the store’s blob, so nothing is
   copied and the host is unchanged.

**Garbage collection** ([`SharedMediaStore.sweep()`](_autosummary/nw.media_store.html.md#nw.media_store.SharedMediaStore.sweep)) marks from *every* catalog
registered with the store, never one host’s. It is two-phase: a blob with no live row
anywhere is first *marked* (a timestamp), and only removed by a later sweep once it
has stayed unreferenced for `grace_s`; a row appearing in the meantime clears the
mark. It is a dry run unless `apply=True`. It refuses to run if a registered
catalog’s rows directory is missing or unreadable, because an unreadable catalog
cannot vouch for its blobs (`unregister_catalog` is the explicit way to retire one).
Reference count = the number of live rows naming a blob (`references()`).

```pycon
>>> import tempfile, pathlib
>>> with tempfile.TemporaryDirectory() as d:
...     store = SharedMediaStore(pathlib.Path(d, "store"))
...     src = pathlib.Path(d, "a.bin"); _ = src.write_bytes(b"abc")
...     aid = store.put(src)
...     store.has(aid), store.blob_path(aid).parent.parts[-2:]
(True, ('local', 'project'))
```

### Module Attributes

| [`DEFAULT_STORE_ROOT`](_autosummary/nw.media_store.html.md#nw.media_store.DEFAULT_STORE_ROOT)   | The store's data home, under nw's (not any genre's).                            |
|-----------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`DEFAULT_GRACE_S`](_autosummary/nw.media_store.html.md#nw.media_store.DEFAULT_GRACE_S)      | Seconds a blob must stay unreferenced, across two sweeps, before it is removed. |

### Functions

| [`hash_file`](_autosummary/nw.media_store.html.md#nw.media_store.hash_file)(path, \*[, chunk_size])   | SHA-256 of a file's bytes, read in chunks: the content id of that file.                               |
|--------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------|
| [`is_content_digest`](_autosummary/nw.media_store.html.md#nw.media_store.is_content_digest)(artifact_id)      | Whether `artifact_id` is a content id: exactly 64 lowercase hex characters, the SHA-256 of the bytes. |

### Classes

| [`SharedMediaStore`](_autosummary/nw.media_store.html.md#nw.media_store.SharedMediaStore)([root, tenant, ...])     | The blob store at `root` for one `tenant` and `lifecycle_class`.   |
|--------------------------------------------------------------------------------------------|--------------------------------------------------------------------|
| [`SweepReport`](_autosummary/nw.media_store.html.md#nw.media_store.SweepReport)([applied, live, marked, ...]) | What a sweep saw and (if applied) did.                             |

### Exceptions

| [`StoreCatalogUnreadable`](_autosummary/nw.media_store.html.md#nw.media_store.StoreCatalogUnreadable)   | A registered catalog cannot be read, so a sweep cannot know what it holds.   |
|---------------------------------------------------------------------------|------------------------------------------------------------------------------|

### nw.media_store.DEFAULT_GRACE_S *= 604800.0*

Seconds a blob must stay unreferenced, across two sweeps, before it is removed.

### nw.media_store.DEFAULT_STORE_ROOT *= PosixPath('~/.local/share/nw/media')*

The store’s data home, under nw’s (not any genre’s).

### *class* nw.media_store.SharedMediaStore(root=PosixPath('~/.local/share/nw/media'), `*`, tenant='local', lifecycle_class='project', allow_cross_device_copy=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The blob store at `root` for one `tenant` and `lifecycle_class`.

#### blob_path(artifact_id)

Where `artifact_id`’s bytes are, or `None` if not stored.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

#### clear_mark(aid)

Forget that `aid` was unreferenced (a host just used it).

`aid` must be a content digest: a host calls this, and a raw id like
`../../x` would otherwise delete a file outside the store (nw#253).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### put(path, `*`, artifact_id=None)

Store `path`’s bytes; return the digest. Idempotent.

Hardlinks when it can (the media is already on this filesystem), refuses
a cross-device store unless `allow_cross_device_copy`. A blob already
there is size-checked, not re-hashed.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### references()

`{sha256: live rows naming it}` across every registered catalog.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

#### register_catalog(rows_dir)

Record that the catalog whose rows live in `rows_dir` references this store.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### sweep(`*`, apply=False, grace_s=604800.0, now=None)

Mark unreferenced blobs; remove those unreferenced for `grace_s`.

Dry run unless `apply`. See the module docstring for the guarantees.

* **Return type:**
  [`SweepReport`](_autosummary/nw.media_store.html.md#nw.media_store.SweepReport)

#### unregister_catalog(rows_dir)

Retire a catalog (e.g. its project was deleted). Its blobs become sweepable.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### *exception* nw.media_store.StoreCatalogUnreadable

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

A registered catalog cannot be read, so a sweep cannot know what it holds.

### *class* nw.media_store.SweepReport(applied=False, live=0, marked=list(), still_in_grace=list(), removed=list(), unmarked=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a sweep saw and (if applied) did.

### nw.media_store.hash_file(path, `*`, chunk_size=1048576)

SHA-256 of a file’s bytes, read in chunks: the content id of that file.

The same digest lacing computes for an `asset_id` (pinned by a test), kept
here so the writers can be reasoned about without the graph layer.

```pycon
>>> import tempfile, pathlib
>>> with tempfile.TemporaryDirectory() as d:
...     p = pathlib.Path(d, "x"); _ = p.write_bytes(b"abc")
...     hash_file(p)
'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.media_store.is_content_digest(artifact_id)

Whether `artifact_id` is a content id: exactly 64 lowercase hex
characters, the SHA-256 of the bytes. The one check every reader applies
before an id becomes a file path (nw#194), so `../x`, `/etc/passwd`, a
prefix match or a trailing newline never reach the filesystem.

```pycon
>>> is_content_digest("ab" * 32), is_content_digest("../" + "a" * 64)
(True, False)
>>> is_content_digest("a" * 64 + "\n"), is_content_digest(None)
(False, False)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)


# _autosummary/nw.migrate.html.md

# nw.migrate

Idempotent migration: project.json (sections/shots/refs) → lacing graph.

Pre-graph nw projects (and all the_bells_v\* fixtures from the muvid era)
keep sections, shots, characters, and environments in `project.json` as
arrays. From Phase 3 forward, those live in a per-project lacing annotation
store so reelee can walk the graph for freshness analysis, provenance
queries, and view rendering. The backend is chosen by [`nw.graph_backend`](_autosummary/nw.graph_backend.html.md#module-nw.graph_backend)
— a per-project `SqliteStore` file by default, or a shared Postgres DB when
`NW_GRAPH_BACKEND=postgres` (Phase 4, reelee#177).

This module’s job is to bridge the two formats \*without losing data and
without requiring the user to do anything\*. [`migrate_to_graph()`](_autosummary/nw.migrate.html.md#nw.migrate.migrate_to_graph):

- Is idempotent — running it twice is a no-op.
- Only writes the graph; the original `project.json` is left in place
  (and trimmed of fields the graph now owns, with the original kept under
  `.nw/project.json.pre-graph.bak` so a downgrade is possible).
- Marks completion via a `.nw/migrated_to_graph` sentinel file.

Project-level metadata (title, song, global_style, notes, schema_version)
stays in `project.json`. Sections, shots, characters, environments,
decisions move into the graph.

### Functions

| [`is_migrated`](_autosummary/nw.migrate.html.md#nw.migrate.is_migrated)(project_root)                         | True iff this project has been migrated to the lacing graph.             |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [`migrate_to_graph`](_autosummary/nw.migrate.html.md#nw.migrate.migrate_to_graph)(project_root, \*[, backup, ...]) | Migrate `project_root`'s project.json into the lacing graph.             |
| [`open_project_graph`](_autosummary/nw.migrate.html.md#nw.migrate.open_project_graph)(project_root)                  | Open (and create on first call) the project's graph store, with tiers.   |
| [`open_project_graph_readonly`](_autosummary/nw.migrate.html.md#nw.migrate.open_project_graph_readonly)(project_root)         | Open the project's graph store to **read**, without taking a write lock. |
| [`project_asset_id`](_autosummary/nw.migrate.html.md#nw.migrate.project_asset_id)(project_root)                    | The asset_id used as the project's graph anchor.                         |
| `project_graph_db_path`(project_root)                                                              |                                                                          |
| [`project_tenant_id`](_autosummary/nw.migrate.html.md#nw.migrate.project_tenant_id)(project_root)                   | The id a shared backend keys the project's graph on.                     |

### nw.migrate.is_migrated(project_root)

True iff this project has been migrated to the lacing graph.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.migrate.migrate_to_graph(project_root, `*`, backup=True, was_attributed_to='agent:nw.migrate')

Migrate `project_root`’s project.json into the lacing graph.

Idempotent: returns `{"already_migrated": 1, ...}` with zero writes if
the sentinel exists. Otherwise reads `project.json`, writes equivalent
annotations into `project.annot.sqlite`, drops the migrated arrays from
`project.json`, and writes the sentinel.

* **Parameters:**
  * **project_root** ([`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to a project root.
  * **backup** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default), copy the original `project.json` to
    `.nw/project.json.pre-graph.bak` before trimming.
  * **was_attributed_to** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Provenance for the migrator. Defaults to
    `"agent:nw.migrate"`; pass `"user:<handle>"` from a CLI.
* **Returns:**
  ```
  ``
  ```

  {“sections”: N, “shots”: N, “characters”: N, “environments”: N,
  : ”decisions”: N}\`\`.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

### nw.migrate.open_project_graph(project_root)

Open (and create on first call) the project’s graph store, with tiers.

The backend (SQLite file by default, or a shared Postgres DB when
`NW_GRAPH_BACKEND=postgres`) is resolved by [`nw.graph_backend`](_autosummary/nw.graph_backend.html.md#module-nw.graph_backend) — the
single config-driven seam. Callers get an `IntervalAnnotationStore` and
never learn which backend answered.

* **Return type:**
  `IntervalAnnotationStore`

### nw.migrate.open_project_graph_readonly(project_root)

Open the project’s graph store to **read**, without taking a write lock.

[`open_project_graph()`](_autosummary/nw.migrate.html.md#nw.migrate.open_project_graph) calls `_ensure_tiers()`, which issues an
`add_tier` per project tier on *every* open. That is a write, so a reader
contended with any live writer — and on SQLite it does not merely wait.
Measured with a writer holding `BEGIN IMMEDIATE`:

| `SqliteStore(path)`        | OK in **0.19 ms**                  |
|----------------------------|------------------------------------|
| `open_project_graph(root)` | `OperationalError` after **5.4 s** |

**This read does not merely block — it raises**, and it raises slowly
enough to be mistaken for a hang and chased in the wrong layer. Phrasing
it as efficiency would invite a revert; phrasing it as blocking would
invite a busy-timeout tweak. The failure is categorical.

That matters the moment anything fans out across projects while a render
is running. Measured through the consumer that motivated it — listing
sibling projects, each of which reads a genre envelope — one contended
project cost **5429 ms** and *then* lost its metadata, because the caller
catches per project. Through this path the same call is **1.33 ms** and
keeps it.

Two deliberate differences from the read-write open, both following from
“a read does not write”:

- **No tier creation.** The store is opened as it is on disk. A tier that
  is missing simply has no annotations to return, which is the honest
  answer to a reader.
- **No migration.** [`open_project_graph()`](_autosummary/nw.migrate.html.md#nw.migrate.open_project_graph) passes `migrate=True` so a
  file written under an older lacing schema upgrades on open. Upgrading is
  a write, and a surface that silently migrated every project it *listed*
  would be the same class of defect as one that created metadata for them.
  `ProjectGraph` falls back to the read-write open for such a file, so
  the rare case pays the lock and the common case does not.

In Postgres mode this delegates to the ordinary open: MVCC readers do not
block writers, so the problem being solved is SQLite-specific and inventing
a second path there would add a seam with nothing behind it.

* **Raises:**
  [**FileNotFoundError**](https://docs.python.org/3/builtins/exceptions.html#FileNotFoundError) – in SQLite mode, when the project has no graph
      database yet. Creating one is a write; a reader is told plainly
      that there is nothing to read rather than quietly making it.
* **Return type:**
  `IntervalAnnotationStore`

### nw.migrate.project_asset_id(project_root)

The asset_id used as the project’s graph anchor.

For projects with a song registered in project.json, this is the SHA-256
of the song bytes. Otherwise a stable fallback derived from the title.

Mirrors `nw.storyboard.project_asset_id()` so the project graph and
the storyboard share an asset_id. The rule itself is
[`nw.storage.asset_id_of()`](_autosummary/nw.storage.html.md#nw.storage.asset_id_of), shared with non-folder storages.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.migrate.project_tenant_id(project_root)

The id a shared backend keys the project’s graph on.

The id minted at `Project.init` (`project.json`’s `tenant_id`); for a
project that predates it, its historical [`project_asset_id()`](_autosummary/nw.migrate.html.md#nw.migrate.project_asset_id). The rule
is [`nw.storage.tenant_id_of()`](_autosummary/nw.storage.html.md#nw.storage.tenant_id_of).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/nw.paths.html.md

# nw.paths

Turning a caller-editable id into a file name that cannot leave its directory.

Two modes, one module: [`safe_path_segment()`](_autosummary/nw.paths.html.md#nw.paths.safe_path_segment) **maps** any id to a safe
name (never refuses), and [`check_path_segment()`](_autosummary/nw.paths.html.md#nw.paths.check_path_segment) **validates** a name a
caller chose and refuses one that is not a single direct child (nw#227).

An id that came out of a body a caller can edit (a storyboard panel’s
`panel_id`, a clip’s id, a take’s key) is *data*, and joining data onto a
directory as `dir / f"{id}.png"` lets `../../x` write anywhere the process
can. [`safe_path_segment()`](_autosummary/nw.paths.html.md#nw.paths.safe_path_segment) is the one mapping from such an id to a single
path segment, shared by every genre that names files after ids (nw#220; reelee
fixed the same pattern for its Ken Burns clips in reelee#930).

The mapping, and why each part is there:

- **An id that is already a safe slug is kept as is**, so the file of a panel
  that has always rendered to `storyboard/<panel_id>.png` keeps that name and
  a re-render still overwrites it.
- \*\*Anything else becomes its slug, a `.` and a short digest of the id.\*\* The
  digest keeps two odd ids that slug alike (`a/b`, `a\b`) apart, and the
  `.` is never in a kept id, so a mapped name cannot equal a kept one.
- **The name fits a file name’s byte limit**, suffix included, and never spells
  a Windows device name (`CON`, `NUL`, `COM1` …), which Windows refuses
  whatever the extension.

Not handled: two kept ids differing only in case (`Panel1`, `panel1`) share
a file on a case-insensitive filesystem, so editing an id to `P0A1` beside
`p0a1` overwrites that file — inside the directory, never outside it. Folding
case would rename every existing mixed-case file, and the ids artful mints
(`new_panel_id`) are lowercase.

No dependency beyond the standard library.

### Module Attributes

| [`MAX_NAME_BYTES`](_autosummary/nw.paths.html.md#nw.paths.MAX_NAME_BYTES)   | The longest file name, in bytes, the filesystems nw runs on accept.   |
|-------------------------------------------------------------------|-----------------------------------------------------------------------|

### Functions

| [`check_path_segment`](_autosummary/nw.paths.html.md#nw.paths.check_path_segment)(value, \*[, what, pattern])    | `value`, refused unless it names a direct child of the directory it is joined to: not empty, not `.` or `..`, no `/`, `\`, NUL, or `:` (on Windows `D:x` joins to another drive) (nw#227).   |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`is_kept`](_autosummary/nw.paths.html.md#nw.paths.is_kept)(name)                                     | Whether [`safe_path_segment()`](_autosummary/nw.paths.html.md#nw.paths.safe_path_segment) keeps `name` verbatim (its stem).                                                                               |
| [`safe_path_segment`](_autosummary/nw.paths.html.md#nw.paths.safe_path_segment)(value, \*[, suffix, max_bytes]) | A single file name for `value` (plus `suffix`) that is always a direct child of the directory it is joined to.                                                                               |

### nw.paths.MAX_NAME_BYTES *= 255*

The longest file name, in bytes, the filesystems nw runs on accept.

### nw.paths.check_path_segment(value, `*`, what='path segment', pattern=None)

`value`, refused unless it names a direct child of the directory it is
joined to: not empty, not `.` or `..`, no `/`, `\`, NUL, or
`:` (on Windows `D:x` joins to another drive) (nw#227). Returns it
unchanged.

`pattern` is a stricter policy a caller adds (`fullmatch`), e.g. a
store whose names must be slugs. `what` names the value in the error.

```pycon
>>> check_path_segment("ep_01", what="project_id")
'ep_01'
>>> check_path_segment("../escape", what="project_id")
Traceback (most recent call last):
    ...
ValueError: invalid project_id: '../escape' is not a single path segment
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.paths.is_kept(name)

Whether [`safe_path_segment()`](_autosummary/nw.paths.html.md#nw.paths.safe_path_segment) keeps `name` verbatim (its stem).

```pycon
>>> is_kept("p0a1"), is_kept("x.9cdf6a50"), is_kept("nul")
(True, False, False)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.paths.safe_path_segment(value, `*`, suffix='', max_bytes=255)

A single file name for `value` (plus `suffix`) that is always a direct
child of the directory it is joined to.

```pycon
>>> safe_path_segment("p0a1", suffix=".png")
'p0a1.png'
>>> safe_path_segment("../../x", suffix=".png")
'x.9cdf6a50.png'
>>> safe_path_segment("..")
'_.5ec1f7e7'
>>> safe_path_segment("con", suffix=".png")
'_con.1143da2b.png'
```

Deterministic, so the same id always lands on the same file. `suffix` is
appended verbatim and is the caller’s (a literal like `".png"`, never
data). Raises `ValueError` when `suffix` leaves no room for a name
within `max_bytes`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/nw.pricing.html.md

# nw.pricing

Re-quoting a persisted plan at today’s rates (nw#74).

nw writes cost figures into places that are **read back later**: a
render-decision payload, a `RenderResultBodyV1` body, a job’s cost gate.
Each of those numbers is a `falaw.CallPlan.estimated_cost_usd` frozen at
plan time. falaw’s rate tables move — 0.0.46 re-quoted every premium LLM call
*tenfold upward* — so a figure nw stored before a table moves under-quotes the
run it is later used to describe or gate. Under-quoting is the one direction a
spend decision must never err in.

falaw 0.0.49 (falaw#60) supplies the two halves of the fix:
`falaw.CostBasis` (which pricer, what it priced, the quantity hints,
the rate table and its content digest) and `falaw.reprice_plan()` (pure
data: no network, no billing API, no cache peek). This module is nw’s single
adoption point for them, and it enforces one rule:

**A stored figure is never reported as current.** Reading a persisted cost
means calling [`current_quote()`](_autosummary/nw.pricing.html.md#nw.pricing.current_quote) first and reporting
[`PlanQuote.total_usd`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.total_usd) with [`PlanQuote.status`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.status) beside it. A plan
whose calls carry no basis re-prices to `None` — *unknown*, never its stale
number, and never zero.

Two things this module deliberately does **not** do:

- **It does not touch cache identity.** `cost_basis` is descriptive: falaw
  omits it from the serialized call when unset and keeps it out of
  `plan_hash` and the per-call cache key. So a resumed render still dedups
  on the same digest, and [`nw.jobs.enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue)’s idempotency key is unmoved
  by anything here — `tests/test_pricing.py` pins that.
- **It does not re-quote money already spent.**
  [`nw.Project.total_spend_usd()`](_autosummary/nw.html.md#nw.Project.total_spend_usd) sums what was *billed*, and a receipt is
  > not a quote: re-pricing it at today’s rates would rewrite history. Its
  > estimate-based fallback is an as-of figure and says so.

```pycon
>>> from falaw import CallPlan, Plan
>>> stale = CallPlan(tool="text_to_video", application="fal-ai/x",
...                  arguments={}, output_kind="video",
...                  estimated_cost_usd=0.25)
>>> quote = current_quote(Plan(calls=(stale,)))
>>> quote.status, quote.total_usd, quote.as_of_total_usd
('unknown', None, 0.25)
```

### Module Attributes

| [`QuoteStatus`](_autosummary/nw.pricing.html.md#nw.pricing.QuoteStatus)                 | What a re-quote was able to say about a whole plan.                           |
|------------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`TOTAL_AGREEMENT_ABS_TOL_USD`](_autosummary/nw.pricing.html.md#nw.pricing.TOTAL_AGREEMENT_ABS_TOL_USD) | How far a payload's stored total may sit from its calls' sum and still agree. |
| [`DISAGREEING_TOTAL_REASON`](_autosummary/nw.pricing.html.md#nw.pricing.DISAGREEING_TOTAL_REASON)    | Why a payload with an internally inconsistent total re-prices as unknown.     |

### Functions

| [`cost_records`](_autosummary/nw.pricing.html.md#nw.pricing.cost_records)(plan)                              | The JSON-able per-call cost rows nw persists in a decision payload.                                                                                       |
|--------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`current_quote`](_autosummary/nw.pricing.html.md#nw.pricing.current_quote)(plan, \*[, pricers])              | Re-quote `plan` at today's rates and report the result honestly.                                                                                          |
| [`plan_from_cost_records`](_autosummary/nw.pricing.html.md#nw.pricing.plan_from_cost_records)(records)                 | Rebuild a re-quotable `falaw.Plan` from [`cost_records()`](_autosummary/nw.pricing.html.md#nw.pricing.cost_records) rows.                                             |
| [`quote_from_cost_records`](_autosummary/nw.pricing.html.md#nw.pricing.quote_from_cost_records)(records, \*[, pricers]) | Today's price for the calls stored in a decision payload.                                                                                                 |
| [`quote_render_decision`](_autosummary/nw.pricing.html.md#nw.pricing.quote_render_decision)(payload, \*[, pricers])   | Today's price for a `render_shot` decision payload.                                                                                                       |
| [`quoted_price`](_autosummary/nw.pricing.html.md#nw.pricing.quoted_price)(raw)                               | A quoter's answer as a price: USD (a number), an [`nw.PlanQuote`](_autosummary/nw.html.md#nw.PlanQuote) (its `total_usd`), or `None`. |
| [`unquotable`](_autosummary/nw.pricing.html.md#nw.pricing.unquotable)(reason)                              | A quote for something that could not be re-quoted at all.                                                                                                 |

### Classes

| [`PlanQuote`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote)(\*, total_usd, status, ...[, reason])   | Today's price for a persisted plan, with the stale figure alongside.   |
|----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------|
| [`Price`](_autosummary/nw.pricing.html.md#nw.pricing.Price)(total_usd, status)                          | A price today: `total_usd` and how it was arrived at.                  |

### nw.pricing.DISAGREEING_TOTAL_REASON *= "the payload's total_estimated_cost_usd does not match the sum of its calls, so neither figure can be trusted as this render's price"*

Why a payload with an internally inconsistent total re-prices as unknown.

### *class* nw.pricing.PlanQuote(`*`, total_usd, status, as_of_total_usd, repriced, reason='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Today’s price for a persisted plan, with the stale figure alongside.

The stale figure is kept — as [`as_of_total_usd`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.as_of_total_usd), explicitly named
“as of then” — because an audit surface wants to show the movement. What
it must never do is *present* it as current; that is what
[`total_usd`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.total_usd) and [`status`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.status) are for.

#### as_of_total_usd *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[float](https://docs.python.org/3/builtins/functions.html#float)]*

What the persisted plan said, `None` if it already said unknown.

A fact about the moment it was written. Render it labelled as such, or
not at all.

#### *property* basis_changed *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

True when a rate table moved underneath at least one call.

The audit answer the frozen number could never give: it separates “the
price changed because the *table* changed” from “the price changed
because the plan did”. Read it beside [`status`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.status) — a `changed`
with this `False` is a caller quoting different quantities, not a
repricing event.

#### *property* delta_usd *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[float](https://docs.python.org/3/builtins/functions.html#float)]*

`total_usd - as_of_total_usd`, or `None` when either is unknown.

`None` rather than `0.0`: a plan that lost its price did not move
by zero.

#### *property* has_unknown_costs *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

True when the total cannot be known — the gate’s refusal condition.

The same judgement as `falaw.Plan.has_unknown_costs`, made at
re-quote time rather than at plan time.

#### reason *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Why the *whole* quote is unknown, when that is the situation.

Set by [`unquotable()`](_autosummary/nw.pricing.html.md#nw.pricing.unquotable) (the thing handed in was not a plan) and by
[`quote_render_decision()`](_autosummary/nw.pricing.html.md#nw.pricing.quote_render_decision) (the payload contradicts itself). Empty for
an ordinary re-quote, where the per-call reasons live on
[`repriced`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.repriced) instead.

#### repriced *: RepricedPlan*

falaw’s per-call diff — `status`, `basis_changed`, `reason` per
call. Read it for the audit view; [`total_usd`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.total_usd) is the headline.

#### status *: [Literal](https://docs.python.org/3/library/typing.html#typing.Literal)['unchanged', 'changed', 'unknown']*

Which of the three cases this plan fell into — see [`QuoteStatus`](_autosummary/nw.pricing.html.md#nw.pricing.QuoteStatus).

#### to_dict()

JSON-able headline for a surface (an API response, a job record).

Deliberately not the whole per-call diff: a spend surface needs the
number, whether it is knowable, and whether it moved. Reach into
[`repriced`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.repriced) for the rest.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

#### total_usd *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[float](https://docs.python.org/3/builtins/functions.html#float)]*

Today’s billable total, or `None` when any billable call is
unpriceable today. `None` means unknown, never free (nw invariant #2).

### *class* nw.pricing.Price(total_usd, status)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A price today: `total_usd` and how it was arrived at. `total_usd is None`
means unknown, never free. `status` is `"free"` (declared), `"quoted"`, or
`"unknown"`. What a stage’s and a genre op’s price read as
([`nw.stages.stage_prices()`](_autosummary/nw.stages.html.md#nw.stages.stage_prices), [`nw.GenreOp.price()`](_autosummary/nw.html.md#nw.GenreOp.price)).

### nw.pricing.QuoteStatus

What a re-quote was able to say about a whole plan.

- `"unchanged"` — every billable call re-quoted, and the total did not move.
- `"changed"` — re-quoted, and at least one call’s price moved. The total in
  [`PlanQuote.total_usd`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.total_usd) is today’s; the stored one was yesterday’s.
- `"unknown"` — at least one billable call could not be re-quoted (no basis,
  no pricer, a model that left the catalogue, a table that moved out from
  under it). [`PlanQuote.total_usd`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.total_usd) is `None`: unknown, never free, and
  never the frozen figure.

alias of [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[‘unchanged’, ‘changed’, ‘unknown’]

### nw.pricing.TOTAL_AGREEMENT_ABS_TOL_USD *= 1e-09*

How far a payload’s stored total may sit from its calls’ sum and still agree.

Floating-point slack on a sum of a handful of costs, nothing more — far below
the smallest sub-cent figure any rate table quotes, so it can never absorb a
real disagreement.

### nw.pricing.cost_records(plan)

The JSON-able per-call cost rows nw persists in a decision payload.

A serialized call cannot be re-quoted from `application` and
`arguments` alone — the quantity hints that priced it are estimator-only
and never reach the wire arguments. Carrying `cost_basis` alongside the
frozen figure is what makes the row re-quotable later by
[`quote_from_cost_records()`](_autosummary/nw.pricing.html.md#nw.pricing.quote_from_cost_records).

`cost_basis` is omitted when unset, exactly as falaw omits it, so a row
written by a caller that records no basis is byte-identical to what nw
wrote before nw#74.

```pycon
>>> from falaw import CallPlan, Plan
>>> call = CallPlan(tool="t", application="a", arguments={},
...                 output_kind="video", estimated_cost_usd=1.0)
>>> sorted(cost_records(Plan(calls=(call,)))[0])
['application', 'cache_status', 'estimated_cost_usd', 'tool']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### nw.pricing.current_quote(plan, \*, pricers={'llm_rates': Pricer(quote=<function \_quote_from_llm_rates>, table='falaw/data/llm_rates.json', version=<functools._lru_cache_wrapper object>), 'model_catalogue': Pricer(quote = <function \_quote_from_catalogue>, table='falaw/data/models.json', version=<functools._lru_cache_wrapper object>)})

Re-quote `plan` at today’s rates and report the result honestly.

Pure data — `falaw.reprice_plan()` reads the committed rate tables and
does arithmetic. No network, no billing API, no cache peek, so this is
safe to call anywhere a `plan()` is (nw invariant #1).

* **Parameters:**
  * **plan** (`Plan`) – The plan to re-quote — typically one just rebuilt from a stored
    payload with [`plan_from_cost_records()`](_autosummary/nw.pricing.html.md#nw.pricing.plan_from_cost_records).
  * **pricers** ([`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), `Pricer`]) – Pricing rules by `falaw.CostBasis.pricer`. The seam for
    a caller with reconciled numbers of their own; see
    `falaw.reprice.Pricer`.
* **Return type:**
  [`PlanQuote`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote)

```pycon
>>> from falaw import Plan
>>> current_quote(Plan(calls=())).status
'unchanged'
```

### nw.pricing.plan_from_cost_records(records)

Rebuild a re-quotable `falaw.Plan` from [`cost_records()`](_autosummary/nw.pricing.html.md#nw.pricing.cost_records) rows.

The result is a **pricing** plan, not an executable one: `arguments` is
empty and `output_kind` is a placeholder, because a stored cost row does
not carry the wire payload and re-pricing does not read it. Never hand one
of these to `falaw.execute_plan()` — build a fresh plan for that.

Rows missing `cost_basis` come back basis-free, which is exactly what
makes them re-price as `"no_basis"` (unknown) rather than as their
frozen number.

* **Return type:**
  `Plan`

### nw.pricing.quote_from_cost_records(records, \*, pricers={'llm_rates': Pricer(quote=<function \_quote_from_llm_rates>, table='falaw/data/llm_rates.json', version=<functools._lru_cache_wrapper object>), 'model_catalogue': Pricer(quote = <function \_quote_from_catalogue>, table='falaw/data/models.json', version=<functools._lru_cache_wrapper object>)})

Today’s price for the calls stored in a decision payload.

The read-back half of [`cost_records()`](_autosummary/nw.pricing.html.md#nw.pricing.cost_records). `None` or a non-sequence
(a payload that recorded no calls at all) yields an empty plan’s quote —
`total_usd == 0.0`, `status == "unchanged"` — because “no calls” is a
known zero, not an unknown.

* **Return type:**
  [`PlanQuote`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote)

### nw.pricing.quote_render_decision(payload, \*, pricers={'llm_rates': Pricer(quote=<function \_quote_from_llm_rates>, table='falaw/data/llm_rates.json', version=<functools._lru_cache_wrapper object>), 'model_catalogue': Pricer(quote = <function \_quote_from_catalogue>, table='falaw/data/models.json', version=<functools._lru_cache_wrapper object>)})

Today’s price for a `render_shot` decision payload.

The counterpart to what `nw.workflow._record_render_decision()` wrote.
Read this — never `payload["total_estimated_cost_usd"]` — whenever a
stored render cost is about to be shown or gated on as a *current* figure.

A payload written before nw#74 carries no per-call basis, so it re-quotes
as `"unknown"` with `total_usd` `None`. That is the point: nobody
can say what it costs today, and saying so is better than repeating a
number that has since moved.

The stored `total_estimated_cost_usd` is the payload’s own headline, so
it — not the calls’ sum — is reported as [`PlanQuote.as_of_total_usd`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.as_of_total_usd).
When the two **disagree**, the whole payload is *unknown*: a total of $3
over a payload whose calls sum to $0 is a broken record, and answering
“$0, unchanged” would report a stored $3 as a known zero. nw’s own writer
never produces such a payload; a hand-edited or truncated one can, and
unknown is the only honest reading of it.

```pycon
>>> broken = quote_render_decision(
...     {"calls": [], "total_estimated_cost_usd": 3.0})
>>> broken.status, broken.total_usd, broken.as_of_total_usd
('unknown', None, 3.0)
>>> stale = quote_render_decision(
...     {"calls": [{"tool": "t", "application": "a",
...                 "estimated_cost_usd": 3.0}],
...      "total_estimated_cost_usd": 3.0})
>>> stale.status, stale.total_usd, stale.as_of_total_usd
('unknown', None, 3.0)
```

* **Return type:**
  [`PlanQuote`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote)

### nw.pricing.quoted_price(raw)

A quoter’s answer as a price: USD (a number), an [`nw.PlanQuote`](_autosummary/nw.html.md#nw.PlanQuote) (its
`total_usd`), or `None`. Anything that is not a finite, non-negative number
is unknown, never free: a price we could not read is not a price.

```pycon
>>> quoted_price(0.25), quoted_price(None).status, quoted_price(float("nan")).status
(Price(total_usd=0.25, status='quoted'), 'unknown', 'unknown')
>>> quoted_price(-1.0).status, quoted_price(True).status, quoted_price(10**400).status
('unknown', 'unknown', 'unknown')
```

* **Return type:**
  [`Price`](_autosummary/nw.pricing.html.md#nw.pricing.Price)

### nw.pricing.unquotable(reason)

A quote for something that could not be re-quoted at all.

For the caller who was handed a *plan-shaped* thing that turned out not to
be a plan — an unparseable payload, an object of the wrong type. The honest
answer is `None` (unknown), not the frozen figure that came with it, and
not `0.0`.

[`PlanQuote.repriced`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.repriced) is an empty `falaw.RepricedPlan`: there
were no calls to diff. Read [`PlanQuote.reason`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote.reason) for what went wrong.

```pycon
>>> q = unquotable("params['plan'] is not a falaw Plan")
>>> q.status, q.total_usd, q.has_unknown_costs
('unknown', None, True)
```

* **Return type:**
  [`PlanQuote`](_autosummary/nw.pricing.html.md#nw.pricing.PlanQuote)


# _autosummary/nw.project.html.md

# nw.project

Project facade: a folder on disk → typed reads, typed writes, typed summary.

A nw project lives at a folder. `project.json` is the SSOT; every other
file is a derived artifact (lyrics, alignment store, character cards, shot
output videos, etc.).

The facade is deliberately small. It exposes:

- read/write/update of the `ProjectSpec`,
- folder helpers (`character_dir()`, `environment_dir()`,
  `shot_dir()`),
- the setter operations the muvid_project agent had to express via
  `python -c` glue (`set_title`, `set_global_style`,
  `set_character_anchor`, `list_character_images`),
- a typed `read_summary()` that returns the facts `muvid status`
  printed,
- a `log_decision()` append-only line writer.

It does NOT do rendering — that’s [`nw.workflow`](_autosummary/nw.workflow.html.md#module-nw.workflow) (Phase 1b.2).

### Module Attributes

| [`DEFAULT_GENRE_STATUS_MAX_BYTES`](_autosummary/nw.project.html.md#nw.project.DEFAULT_GENRE_STATUS_MAX_BYTES)   | Serialized size above which a genre status is refused as "large content".   |
|-----------------------------------------------------------------------------------|-----------------------------------------------------------------------------|

### Functions

| [`genre_status_of`](_autosummary/nw.project.html.md#nw.project.genre_status_of)(project, \*[, max_bytes, ...])   | `project.genre_status()` made safe to serve: a JSON dict, or `None`.   |
|---------------------------------------------------------------------------------------------------|------------------------------------------------------------------------|

### Classes

| [`CharacterImage`](_autosummary/nw.project.html.md#nw.project.CharacterImage)(path, \*[, from_ref, ...])   | One image associated with a character.   |
|----------------------------------------------------------------------------------------------|------------------------------------------|
| [`Project`](_autosummary/nw.project.html.md#nw.project.Project)(root, \*[, storage, auto_migrate])  | A folder-backed nw project.              |

### *class* nw.project.CharacterImage(path, `*`, from_ref=False, from_selected=False, is_anchor=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One image associated with a character.

Returned by [`Project.list_character_images()`](_autosummary/nw.project.html.md#nw.project.Project.list_character_images). Distinguishes:

- `from_ref`: file lives under `characters/<name>/refs/` — a candidate
  from generation or upload.
- `from_selected`: under `characters/<name>/selected/` — curator-picked.
- `is_anchor`: this is the file the character card currently points at as
  the “use this image” anchor (lipsync seed, etc.).

### nw.project.DEFAULT_GENRE_STATUS_MAX_BYTES *= 65536*

Serialized size above which a genre status is refused as “large content”.

### *class* nw.project.Project(root, `*`, storage=None, auto_migrate=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A folder-backed nw project.

Construct from a path (must exist + must contain `project.json`); use
[`Project.init()`](_autosummary/nw.project.html.md#nw.project.Project.init) to bootstrap a new project on disk.

#### add_character(name, `*`, description='')

Add a character (idempotent: re-adds update the description).

Re-adding updates *only* the description: any stable attributes
already recorded on the character (costume, palette anchors,
`do_not_do` …) are carried over, so calling this again is not a
way to lose them.

* **Return type:**
  [`CharacterRef`](_autosummary/nw.schema.html.md#nw.schema.CharacterRef)

#### character_dir(name)

`characters/<name>`; `name` must be one path segment (nw#227).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

#### environment_dir(name)

`environments/<name>`; `name` must be one path segment (nw#227).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

#### genre_status()

Where this project stands, in the genre’s own terms. Override me.

The hook a host (reelee’s `project_status`) asks to add a genre’s
answer to its generic one (nw#133). The default is `None`: “this genre
says nothing”. An override returns **JSON-serializable data only**, with
no absolute paths or server-side layout and never large content inlined.
Callers go through [`genre_status_of()`](_autosummary/nw.project.html.md#nw.project.genre_status_of), which enforces that and
treats a raising hook as “no genre status”.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

#### *classmethod* init(root, `*`, title='', song=None, force=False, storage=None)

Create a new project on disk and return the [`Project`](_autosummary/nw.project.html.md#nw.project.Project) facade.

* **Parameters:**
  * **root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Folder to create. Must not exist (or pass `force=True` to
    overwrite an empty folder).
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Optional human-readable title; defaults to the folder name.
  * **song** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – Optional path to a master audio file. When given, the file
    is *copied* into `<root>/song/` and registered in the spec.
  * **force** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True, accept an existing folder if it’s empty (no
    `project.json`); refuse if a project already exists there.
  * **storage** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage)]) – Where the project’s documents and annotation stores
    live ([`nw.storage`](_autosummary/nw.storage.html.md#module-nw.storage)). `None` is nw’s own folder layout.
    A non-folder storage may share `root` with the app that owns
    it, so its folder only has to be free of an nw project. Its
    `root` must be `root` (`ValueError` otherwise).
* **Return type:**
  [`Project`](_autosummary/nw.project.html.md#nw.project.Project)

#### list_character_images(name)

Return all images associated with a character, with provenance flags.

Walks `characters/<name>/refs/` and `characters/<name>/selected/`.
Marks the file the card’s `reference_image_path` points at as
`is_anchor=True`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`CharacterImage`](_autosummary/nw.project.html.md#nw.project.CharacterImage)]

#### lock(name)

Exclusive lock `name` on this project (see `nw.storage.project_lock()`).

* **Return type:**
  [`AbstractContextManager`](https://docs.python.org/3/library/contextlib.html#contextlib.AbstractContextManager)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

#### log_decision(kind, \*\*payload)

Record a typed decision in the project graph + the JSONL audit log.

Decisions are project-local provenance: which character anchor was
picked, which model overrode the default, why a shot was retried.
Both surfaces stay in sync:

- The lacing graph (`decision` tier, body schema
  `annot://schema/decision/v1`) is the SSOT — reelee will surface
  these in inspector / network views.
- `.nw/decisions.jsonl` continues as a tail-grep-able audit trail.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### *classmethod* open_or_init(root, `*`, title='', storage=None)

The project at `root`: opened when it is one, else created (nw#217).

What a host keeping one project per production needs without naming
nw’s marker file. `storage` is resolved once (`None`: a genre’s
registered resolver, else nw’s folder layout, as [`Project`](_autosummary/nw.project.html.md#nw.project.Project)
resolves it) and used for both the check and the create, so a genre’s
layout is respected either way. `title` names a *new* project only;
an existing one keeps its own. A folder holding something that is not
a project is refused by [`init()`](_autosummary/nw.project.html.md#nw.project.Project.init) (`FileExistsError`), never
overwritten.

Two callers creating the same project at once both get it, on a host
whose temp directory takes advisory locks: the create runs under a
cross-process lock (`_creation_lock()`), and the loser finds the
winner’s project when it gets the lock. Where locking is unavailable
the create runs unlocked (logged at debug). An existing project is
opened without taking the lock.

The project is created at `storage.root`, the place the lock covers
and the one [`Project`](_autosummary/nw.project.html.md#nw.project.Project) opens; with an explicit `storage`,
`root` is only what resolved it.

* **Return type:**
  [`Project`](_autosummary/nw.project.html.md#nw.project.Project)

#### read_spec()

Read the project spec, synthesizing from the graph for graph-native fields.

Project-level metadata (title, song, global_style, notes,
schema_version) lives in `project.json`. Sections, shots,
characters, and environments live in the lacing graph and are
synthesized into the returned `ProjectSpec` for back-compat
with code that still reads via `read_spec()`.

* **Return type:**
  [`ProjectSpec`](_autosummary/nw.schema.html.md#nw.schema.ProjectSpec)

#### read_summary()

Return a typed read view of the project — all the facts at once.

* **Return type:**
  [`ProjectSummary`](_autosummary/nw.schema.html.md#nw.schema.ProjectSummary)

#### resolved_genre()

The `{genre, template, params}` envelope this project was created as.

The read accessor for the envelope `nw.genres.initialize_genre()`
persists at creation (nw#32) — same shape as
`nw.genres.resolve_genre()` returns, so consumers reuse or diff
the *effective* creation params without re-deriving them. `None`
for a project with no recorded genre (created before nw#32, or not
through the genre machinery).

The authoritative read (it opens the graph); a host lister that only
classifies projects reads the mirror with [`nw.project_genre()`](_autosummary/nw.html.md#nw.project_genre)
instead, which this call backfills for older projects.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

#### resumption_brief(`*`, recent=10)

Return a “where we left off” snapshot for the start of a session.

Pure data, fully offline: a decision-log tail, what is reachable
downstream of the last change, recorded spend, and a deterministic
list of suggested next actions. reelee renders it as prose and
injects it as the opening context of a session.

Read [`ResumptionBrief`](_autosummary/nw.schema.html.md#nw.schema.ResumptionBrief) before trusting the numbers —
two of them are upper bounds, and the brief says so in
`caveats` rather than only in a
docstring.

* **Parameters:**
  **recent** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – How many decision-log entries to include, most recent last.
* **Return type:**
  [`ResumptionBrief`](_autosummary/nw.schema.html.md#nw.schema.ResumptionBrief)

#### set_character_anchor(name, image_path)

Pick an existing image as the character’s anchor (lipsync seed, etc.).

Returns the updated card. Raises if the image isn’t under the
character’s folder, since cross-character anchoring is almost always
a mistake.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

#### set_global_style(style)

Set the project-level visual style hint.

* **Return type:**
  [`ProjectSpec`](_autosummary/nw.schema.html.md#nw.schema.ProjectSpec)

#### set_song(source, `*`, copy=True)

Register an audio file as the project’s master song.

Probes duration / sample-rate / bitrate via `mixing.audio.Audio` if
available, else leaves them at 0 (the spec accepts the SSOT-only
path with placeholder metadata).

* **Return type:**
  [`SongInfo`](_autosummary/nw.schema.html.md#nw.schema.SongInfo)

#### set_title(title)

Set the project title.

* **Return type:**
  [`ProjectSpec`](_autosummary/nw.schema.html.md#nw.schema.ProjectSpec)

#### shot_dir(shot_id)

`shots/<shot_id>`; the id must be one path segment (nw#227).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

#### total_spend_usd()

Sum the cost recorded on every decision in the project.

Prefers each decision’s *actual* per-artifact `cost_usd` and falls
back to its `total_estimated_cost_usd` when no artifact costs were
recorded.

**Deliberately not re-quoted.** This is money that was *billed*, and a
receipt is not a quote: re-pricing it through
[`nw.pricing.current_quote()`](_autosummary/nw.pricing.html.md#nw.pricing.current_quote) would rewrite history at today’s
rates. The consequence is that the estimate-based fallback is an
as-of-then figure — falaw’s tables have moved since (0.0.46 tenfold
upward on premium LLM calls), so a decision that recorded no artifact
costs contributes what it was quoted then, not what the same render
would cost now. That is the right answer for “what did this project
spend”; it is the wrong one for “what would this cost today”, and
[`nw.pricing.quote_render_decision()`](_autosummary/nw.pricing.html.md#nw.pricing.quote_render_decision) is what answers that (nw#74).

Walks **every store scope** (graph, storyboard, alignment), not just
the project graph: a decision written to the storyboard scope is money
that was spent, and counting only one scope would silently *under*-report
while `caveats` claims an upper bound.

**This is an upper bound on money usefully spent.** A render that was
billed and then failed is recorded exactly like one that succeeded,
because nothing in the execution layer records a per-branch outcome
yet. When failure isolation lands, this should sum over the *produced*
branches only — and this method is the one place that changes.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

#### update_spec(\*\*changes)

Apply field-level changes to the spec; return the new spec.

* **Return type:**
  [`ProjectSpec`](_autosummary/nw.schema.html.md#nw.schema.ProjectSpec)

#### write_spec(spec)

Write the spec.

For back-compat with existing code that builds a `ProjectSpec` and
calls `write_spec`, this routes graph-backed fields (sections,
shots, characters, environments) through the graph and persists the
rest as project.json metadata.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.project.genre_status_of(project, `*`, max_bytes=65536, refuse_root=True)

`project.genre_status()` made safe to serve: a JSON dict, or `None`.

`None` when the project has no hook, the hook returns `None`, raises
(logged, never propagated: a broken genre must not take a generic status
down), or returns something that is not a JSON object (NaN/inf, non-string
keys coerced aside, circular, over `max_bytes` serialized). What comes back
is the *deserialized* JSON, so the caller gets exactly what was checked, not
the hook’s live object.

`refuse_root` is a best-effort guard for the contract’s “no absolute paths”:
any string naming the project root (or its resolved form) is refused. It is
not a path detector; the contract is still the hook author’s to keep.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]


# _autosummary/nw.renderers.html.md

# nw.renderers

Render strategies — pluggable, plan-producing, **shot-typed**.

**Scope.** A Strategy is the plug-in point of the *shot* render unit
([`nw.workflow`](_autosummary/nw.workflow.html.md#module-nw.workflow)) — and, through the adapter in
`nw/transforms/_adapters/render_strategy.py`, of the **general engine too**.
That adapter wraps *every* registered strategy at import time, so registering
one here publishes a `shot_to_render_result.fal.<name>` Transform for free,
and [`nw.genres.Genre`](_autosummary/nw.html.md#nw.Genre) validates a genre’s `strategy_names` against
this registry. The two registries are one pipeline with two front doors, not
two pipelines — the README says the same thing under “Render strategies”.

What a Strategy **cannot** express is a render that is not a video shot: it is
typed to a [`nw.workflow.ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation) in and an `output.mp4` out.
So the split is by render *kind*, not by registry:

- a new way to render a **shot** → register a Strategy here, and get the
  Transform adaptation for free;
- a new render **kind** — audio weave, slideshow, anything whose input is not a
  shot — → register a [`nw.transforms.Transform`](_autosummary/nw.html.md#nw.Transform) directly; that registry
  is the render-kind-agnostic one.

See nw#9.

A *strategy* knows how to turn a [`nw.workflow.ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation) into:

1. A `falaw.Plan` (pure data — [`Strategy.plan()`](_autosummary/nw.renderers.html.md#nw.renderers.Strategy.plan)).
2. A final `output.mp4` path, given the Plan’s executed Artifacts
   ([`Strategy.materialize()`](_autosummary/nw.renderers.html.md#nw.renderers.Strategy.materialize)).

Strategies are registered with an `xdol.Registry` keyed by name. Apps
can register their own strategies (e.g. `composite_lipsync`, `slideshow`,
`panel`) without modifying nw.

Built-in strategies (registered at import):

- `lipsync`            — character anchor + audio → talking video (omnihuman)
- `image_to_video`     — env / fresh storyboard still → animated clip
- `text_to_video`      — prompt-only short clip
- `still`              — image looped over audio (no video gen)
- `composite_lipsync`  — character + environment + audio → composite-then-talk
  : (“Thor in a bell tower playing piano, lipsynced”)

### Module Attributes

| [`strategies`](_autosummary/nw.renderers.html.md#nw.renderers.strategies)   | Public registry — apps add strategies via `strategies.register("name", impl)`.   |
|---------------------------------------------------------------|----------------------------------------------------------------------------------|

### Functions

| [`get_strategy`](_autosummary/nw.renderers.html.md#nw.renderers.get_strategy)(name)            | Look up a strategy by name; raises if unknown.   |
|--------------------------------------------------------------------------------|--------------------------------------------------|
| [`list_strategies`](_autosummary/nw.renderers.html.md#nw.renderers.list_strategies)()             | Return all registered strategy names (sorted).   |
| [`register_strategy`](_autosummary/nw.renderers.html.md#nw.renderers.register_strategy)(name, impl) | Register a strategy.                             |

### Classes

| [`Strategy`](_autosummary/nw.renderers.html.md#nw.renderers.Strategy)(\*args, \*\*kwargs)   | Render-strategy contract.   |
|---------------------------------------------------------------------------------|-----------------------------|

### *class* nw.renderers.Strategy(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Render-strategy contract.

#### materialize(prep, plan, artifacts)

Turn executed Artifacts into `shot_dir/output.mp4`. May download +
run ffmpeg, but no fal calls.

* **Return type:**
  Path

#### plan(prep, `*`, quality='balanced', model_overrides=None)

Build a `falaw.Plan` for the prepared shot. No fal calls.

* **Return type:**
  `Plan`

### nw.renderers.get_strategy(name)

Look up a strategy by name; raises if unknown.

* **Return type:**
  [`Strategy`](_autosummary/nw.renderers.html.md#nw.renderers.Strategy)

### nw.renderers.list_strategies()

Return all registered strategy names (sorted).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### nw.renderers.register_strategy(name, impl)

Register a strategy. Returns `impl` so it can be used inline.

* **Return type:**
  [`Strategy`](_autosummary/nw.renderers.html.md#nw.renderers.Strategy)

### nw.renderers.strategies *: Registry* *= <Registry nw.renderers>*

Public registry — apps add strategies via `strategies.register("name", impl)`.

### Modules

| [`composite_lipsync`](_autosummary/nw.renderers.composite_lipsync.html.md#module-nw.renderers.composite_lipsync)   | Strategy: composite_lipsync — character + environment + audio → talking video.   |
|------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`image_to_video`](_autosummary/nw.renderers.image_to_video.html.md#module-nw.renderers.image_to_video)         | Strategy: image_to_video — env or fresh-storyboard still → animated clip.        |
| [`lipsync`](_autosummary/nw.renderers.lipsync.html.md#module-nw.renderers.lipsync)                       | Strategy: lipsync — character anchor + audio → talking video.                    |
| [`still`](_autosummary/nw.renderers.still.html.md#module-nw.renderers.still)                           | Strategy: still — image looped over audio (no fal video gen).                    |
| [`text_to_video`](_autosummary/nw.renderers.text_to_video.html.md#module-nw.renderers.text_to_video)           | Strategy: text_to_video — prompt-only short clip.                                |


# _autosummary/nw.renderers.composite_lipsync.html.md

# nw.renderers.composite_lipsync

Strategy: composite_lipsync — character + environment + audio → talking video.

The keystone deliverable from interface_design_plan.md item E. Two-call plan:

1. `composite_character_in_environment` (Flux Kontext): take the character
   anchor and the environment anchor, produce one composited still where the
   character is *in* the environment.
2. `animate_face` (omnihuman): take that composited still + the audio slice,
   produce a lipsynced talking video.

The second call references the first via the `<from 0>` placeholder, so the
Plan is self-contained — caller can inspect `plan.total_cost_usd` before
either call fires.

Failure modes handled at plan time:

- No character anchor → plan() raises with a clear message.
- No environment anchor → plan() raises (composite needs both inputs).

For the case where the user has only a character (no environment), use the
plain `lipsync` strategy, which lipsyncs the character image directly.

model_overrides keys understood:

> - `image_edit` — override the composite model (e.g. flux-pro/kontext/max).
> - `avatar`     — override the lipsync model.

### Classes

| [`CompositeLipsyncStrategy`](_autosummary/nw.renderers.composite_lipsync.html.md#nw.renderers.composite_lipsync.CompositeLipsyncStrategy)()   | `render_strategy="composite_lipsync"`.   |
|-------------------------------------------------------------------------------|------------------------------------------|

### *class* nw.renderers.composite_lipsync.CompositeLipsyncStrategy

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

`render_strategy="composite_lipsync"`.

The “Thor in a bell tower playing piano, lipsynced to the song” strategy.


# _autosummary/nw.renderers.image_to_video.html.md

# nw.renderers.image_to_video

Strategy: image_to_video — env or fresh-storyboard still → animated clip.

Two-call workflow:

1. If the shot has an environment anchor, use it as the i2v seed (no image
   gen call needed). Otherwise, generate a fresh storyboard still via
   `falaw.generate_image`.
2. Animate the seed with `falaw.image_to_video`.

A future `seed` parameter (see interface_design_plan item D) will let
callers force the character anchor as the seed. For now, env > fresh-still.

model_overrides keys understood:

> - `image`          — image-gen model when generating a fresh still.
> - `image_to_video` — i2v model (e.g. hailuo, kling, seedance).

### Classes

| [`ImageToVideoStrategy`](_autosummary/nw.renderers.image_to_video.html.md#nw.renderers.image_to_video.ImageToVideoStrategy)()   | `render_strategy="image_to_video"`.   |
|---------------------------------------------------------------------------|---------------------------------------|

### *class* nw.renderers.image_to_video.ImageToVideoStrategy

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

`render_strategy="image_to_video"`.


# _autosummary/nw.renderers.lipsync.html.md

# nw.renderers.lipsync

Strategy: lipsync — character anchor + audio → talking video.

Calls `falaw.animate_face` (image+audio → talking video). Defaults to
`omnihuman/v1.5` at `quality="high"` because the default `ai-avatar`
hangs reliably (see muvid_project bugs_encountered.md, 2026-05-07).

If multiple characters are present, the first one is picked and a warning is
emitted — multi-character lipsync is composite_lipsync’s territory (Phase 2).

model_overrides keys understood:

> - `avatar` — override the `avatar_model_id` (e.g. omnihuman, ai-avatar).

### Classes

| [`LipsyncStrategy`](_autosummary/nw.renderers.lipsync.html.md#nw.renderers.lipsync.LipsyncStrategy)()   | `render_strategy="lipsync"`.   |
|----------------------------------------------------------------------|--------------------------------|

### *class* nw.renderers.lipsync.LipsyncStrategy

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

`render_strategy="lipsync"`.


# _autosummary/nw.renderers.still.html.md

# nw.renderers.still

Strategy: still — image looped over audio (no fal video gen).

Two paths:

- If the shot has an environment anchor or a character anchor on disk, no
  image-gen call is needed. The strategy returns a Plan with **zero** fal
  calls (cost = 0); `materialize()` just runs ffmpeg locally to loop
  the image over the audio slice.
- If neither anchor is set, plans one `generate_image` call to make a
  fresh storyboard still, then loops it locally.

This is the cheapest strategy — useful for sections where motion would be
distracting, or for placeholder rendering during development.

model_overrides keys understood:

> - `image` — image-gen model when generating a fresh still.

### Classes

| [`StillStrategy`](_autosummary/nw.renderers.still.html.md#nw.renderers.still.StillStrategy)()   | `render_strategy="still"`.   |
|--------------------------------------------------------------------|------------------------------|

### *class* nw.renderers.still.StillStrategy

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

`render_strategy="still"`.


# _autosummary/nw.renderers.text_to_video.html.md

# nw.renderers.text_to_video

Strategy: text_to_video — prompt-only short clip.

Single-call: `falaw.text_to_video`. No image inputs.

model_overrides keys understood:

> - `text_to_video` — t2v model (e.g. seedance, veo3).

### Classes

| [`TextToVideoStrategy`](_autosummary/nw.renderers.text_to_video.html.md#nw.renderers.text_to_video.TextToVideoStrategy)()   | `render_strategy="text_to_video"`.   |
|--------------------------------------------------------------------------|--------------------------------------|

### *class* nw.renderers.text_to_video.TextToVideoStrategy

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

`render_strategy="text_to_video"`.


# _autosummary/nw.rewrite.html.md

# nw.rewrite

nw.rewrite — change stored annotation bodies without making dependents stale.

A vocabulary rename or slug change rewrites values already stored in a project’s
annotations. Done by hand that needs four things every caller would otherwise
reimplement (nw#132; the first user was reelee’s style-id rename):

1. \*\*One atomic `store.update` per row\*\* — no remove-then-add gap where a reader
   finds the annotation missing.
2. \*\*Under 

   ```
   ``
   ```

   Project.lock\`\`\*\*, the marker re-checked inside, so concurrent opens
   rewrite once.
3. **Verifying traces re-stamped.** Freshness compares value digests; a bare
   rewrite makes everything downstream read `upstream-changed`. Traces that
   recorded a rewritten annotation’s *old* digest get the *new* one. Only a
   digest matching the old body is touched, so a trace that was already stale
   stays stale.
4. **A success-only marker**, so a failed pass is retried on the next open and
   never recorded as done.

[`rewrite_values()`](_autosummary/nw.rewrite.html.md#nw.rewrite.rewrite_values) is the primitive: `fn(body) -> body`, applied to every
annotation body in every scope of the project. It works through the project’s
[`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage) (a path, a storage, or an [`nw.Project`](_autosummary/nw.html.md#nw.Project)),
so a mapping-backed genre project is rewritten like a folder one. The marker lives
in the storage’s `docs` under [`MARKER_PREFIX`](_autosummary/nw.rewrite.html.md#nw.rewrite.MARKER_PREFIX).

Two passes, traces first: a crash between them leaves the old bodies in place, so
a retry still finds them (the traces already hold the new digests and are skipped)
and the body pass then makes dependents fresh again. Bodies are rewritten from the
row as just read, so a write that landed since the plan was made is kept.

`fn` must be pure and idempotent (it runs again on retry), and must return a new
body or an equal one; returning an unchanged body leaves the row untouched. It may
change *values* but not identity: annotation ids, provenance and timestamps are
kept, because a rename is not a change of look.

### Module Attributes

| [`MARKER_PREFIX`](_autosummary/nw.rewrite.html.md#nw.rewrite.MARKER_PREFIX)        | Key prefix, in `storage.docs`, of the success markers (`<prefix><name>.json`).                                                                                                                |
|-----------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`LOCK_NAME`](_autosummary/nw.rewrite.html.md#nw.rewrite.LOCK_NAME)            | The one `project_lock()` every rewrite takes.                                                                                                                                                 |
| [`MARKER_PATTERN`](_autosummary/nw.rewrite.html.md#nw.rewrite.MARKER_PATTERN)       | a slug, so it cannot escape [`MARKER_PREFIX`](_autosummary/nw.rewrite.html.md#nw.rewrite.MARKER_PREFIX).                                                                                                   |
| [`TRACE_UPGRADE_MARKER`](_autosummary/nw.rewrite.html.md#nw.rewrite.TRACE_UPGRADE_MARKER) | The marker [`upgrade_superseded_traces()`](_autosummary/nw.rewrite.html.md#nw.rewrite.upgrade_superseded_traces) records once a project's traces are all on today's digest scheme (bump it if the scheme moves again). |

### Functions

| [`is_rewritten`](_autosummary/nw.rewrite.html.md#nw.rewrite.is_rewritten)(project, marker)                    | Whether the rewrite named `marker` has completed on this project.                                                                                                                                                         |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`is_value_row`](_autosummary/nw.rewrite.html.md#nw.rewrite.is_value_row)(ann)                                | The default `where`: every annotation except nw's verifying traces.                                                                                                                                                       |
| [`mark_rewritten`](_autosummary/nw.rewrite.html.md#nw.rewrite.mark_rewritten)(project, marker)                  | Record `marker` as done without scanning: for a project created already in today's vocabulary, so opening it never pays for the scan.                                                                                     |
| [`rewrite_values`](_autosummary/nw.rewrite.html.md#nw.rewrite.rewrite_values)(project, fn, \*[, marker, where]) | Apply `fn(body) -> body` to every stored annotation body; return how many changed.                                                                                                                                        |
| [`unmark_rewritten`](_autosummary/nw.rewrite.html.md#nw.rewrite.unmark_rewritten)(project, marker)                | Forget that `marker` ran, so the next [`rewrite_values()`](_autosummary/nw.rewrite.html.md#nw.rewrite.rewrite_values) with it scans again (a test simulating a project made before the rename).                                         |
| [`upgrade_superseded_traces`](_autosummary/nw.rewrite.html.md#nw.rewrite.upgrade_superseded_traces)(project, \*[, ...])    | Re-record every verifying trace that is on a superseded digest scheme, or whose entries are not what nw records today, **while it still vouches** for its parents' current values; return how many traces moved (nw#226). |

### Classes

| [`LeftTrace`](_autosummary/nw.rewrite.html.md#nw.rewrite.LeftTrace)(trace_id, parent_ids)         | A trace [`upgrade_superseded_traces()`](_autosummary/nw.rewrite.html.md#nw.rewrite.upgrade_superseded_traces) could not re-record.   |
|------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------|
| [`TraceUpgradeReport`](_autosummary/nw.rewrite.html.md#nw.rewrite.TraceUpgradeReport)([moved, left_alone]) | What [`upgrade_superseded_traces()`](_autosummary/nw.rewrite.html.md#nw.rewrite.upgrade_superseded_traces) did (nw#282).             |

### nw.rewrite.LOCK_NAME *= 'rewrite-values'*

The one `project_lock()` every rewrite takes. Not per marker:
two different rewrites planning from the same original bodies would each
invalidate the other’s digests.

### *class* nw.rewrite.LeftTrace(trace_id, parent_ids)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A trace [`upgrade_superseded_traces()`](_autosummary/nw.rewrite.html.md#nw.rewrite.upgrade_superseded_traces) could not re-record.

### nw.rewrite.MARKER_PATTERN *= re.compile('[A-Za-z0-9][A-Za-z0-9_-]\*')*

a slug, so it cannot escape [`MARKER_PREFIX`](_autosummary/nw.rewrite.html.md#nw.rewrite.MARKER_PREFIX).

* **Type:**
  What a marker name may be

### nw.rewrite.MARKER_PREFIX *= '.nw/rewrites/'*

Key prefix, in `storage.docs`, of the success markers (`<prefix><name>.json`).

### nw.rewrite.TRACE_UPGRADE_MARKER *= 'traces-on-current-digest-scheme'*

The marker [`upgrade_superseded_traces()`](_autosummary/nw.rewrite.html.md#nw.rewrite.upgrade_superseded_traces) records once a project’s traces
are all on today’s digest scheme (bump it if the scheme moves again).

### *class* nw.rewrite.TraceUpgradeReport(moved=0, left_alone=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What [`upgrade_superseded_traces()`](_autosummary/nw.rewrite.html.md#nw.rewrite.upgrade_superseded_traces) did (nw#282).

`moved` is the count it has always returned. `left_alone` names each
trace it could have re-recorded but could not (the store write raised),
with the ids of the parents that trace vouches for: the parents a host
must not fill, because their dependents would read `upstream-changed`.
A trace that is already stale (or names a parent that is gone) is not
listed: it was never this function’s to freshen.

### nw.rewrite.is_rewritten(project, marker)

Whether the rewrite named `marker` has completed on this project.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.rewrite.is_value_row(ann)

The default `where`: every annotation except nw’s verifying traces.

A trace’s body is nw’s bookkeeping (digests, `for_annotation_id`), not a
stored value; a generic `fn` walking it would corrupt it, and the re-stamp
is what keeps it right.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.rewrite.mark_rewritten(project, marker)

Record `marker` as done without scanning: for a project created already
in today’s vocabulary, so opening it never pays for the scan.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.rewrite.rewrite_values(project, fn, \*, marker=None, where=<function is_value_row>)

Apply `fn(body) -> body` to every stored annotation body; return how many changed.

`marker` names a one-time rewrite: when its marker exists nothing runs
(`0`); otherwise the lock is taken, the marker re-checked, the rewrite run,
and the marker written only after the pass finished cleanly. `None` runs
every time, under a lock of its own name, with no marker (idempotent `fn`
makes that safe).

`where(annotation) -> bool` picks the rows `fn` sees (default: everything
but verifying traces; `fn` can branch on `body_schema_uri` / tier there
instead of guessing from field names). `fn` gets a private copy of the body,
so mutating it in place is safe; return the new body.

With `marker=None` there is no done-record, so a caller must retry a raised
failure itself: the trace pass lands first, and until the body pass finishes
dependents read stale. A writer that does not take this lock and lands a trace
mid-rewrite leaves that trace stale (conservative, never wrong-fresh).

`project` is a path, a [`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage) or an
[`nw.Project`](_autosummary/nw.html.md#nw.Project); `marker` a slug ([`MARKER_PATTERN`](_autosummary/nw.rewrite.html.md#nw.rewrite.MARKER_PATTERN)).

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### nw.rewrite.unmark_rewritten(project, marker)

Forget that `marker` ran, so the next [`rewrite_values()`](_autosummary/nw.rewrite.html.md#nw.rewrite.rewrite_values) with it scans
again (a test simulating a project made before the rename). Idempotent: an
absent marker is not an error and writes nothing. A present one is removed
under [`LOCK_NAME`](_autosummary/nw.rewrite.html.md#nw.rewrite.LOCK_NAME), so a rewrite about to write it cannot undo the
removal; its value is never read, so a corrupt marker can be cleared too.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### nw.rewrite.upgrade_superseded_traces(project, `*`, marker='traces-on-current-digest-scheme', report=False, on_failure='skip')

Re-record every verifying trace that is on a superseded digest scheme, or
whose entries are not what nw records today, **while it still vouches** for
its parents’ current values; return how many traces moved (nw#226).

Per trace: an entry equal to [`upstream_entry()`](_autosummary/nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.upstream_entry)
today (digest and `excluded_paths` together) is kept; one whose recorded
digest still describes the parent
([`digest_vouches()`](_autosummary/nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.digest_vouches) under the entry’s scheme
and exclusions) is re-recorded as `upstream_entry` records it; any other
entry means the trace is already stale, and it is left alone (never
blessed). So a fresh dependent stays fresh and a stale one stays stale.

Why: a trace recorded under an old scheme digests the whole body, so a later
fill of a `Derived` field (a panel image’s `asset_id`) reads as an
upstream change, and each host repaired that per write (reelee’s
`_upgrade_traces`). Run once per project, it never meets the fill.

Idempotent; with `marker` (the default) it runs at most once per project,
under the same lock and marker discipline as [`rewrite_values()`](_autosummary/nw.rewrite.html.md#nw.rewrite.rewrite_values);
`marker=None` runs every time.

Returns the count of traces moved (`int`). A trace whose store write
raises is logged and left as it is; `report=True` returns a
[`TraceUpgradeReport`](_autosummary/nw.rewrite.html.md#nw.rewrite.TraceUpgradeReport) instead, naming each such trace and its parent
ids (`moved` still reads as the count, and `int(report)` works), and
`on_failure="raise"` re-raises the first such error (no marker is
written, so a later run tries again). A run skipped by the marker reports
nothing left alone.


# _autosummary/nw.schema.html.md

# nw.schema

Schema for an nw project — narrative-workflow SSOT data shapes.

A project is a folder with a `project.json` at its root. The shape is
deliberately compatible with the layout muvid established for music-video
projects, so the_bells_v\* fixtures load directly into nw without
migration. nw generalizes muvid’s IR by:

- making `RenderStrategy` open (a string), so apps can register
  their own strategies (composite_lipsync, slideshow, panel, …) without
  touching nw,
- adding [`ProjectSummary`](_autosummary/nw.schema.html.md#nw.schema.ProjectSummary) as a typed read view returned by
  `Project.read_summary()`,
- promoting setters that muvid expressed via `python -c` glue
  (`set_title`, `set_global_style`, `set_character_anchor`).

Pydantic is used (instead of frozen dataclasses) for two reasons:

1. lacing already uses Pydantic — sharing the conventions keeps the
   ecosystem coherent.
2. nw will eventually round-trip schemas through HTTP/MCP; Pydantic gives
   JSON-Schema export and validation for free.

### Classes

| [`CharacterRef`](_autosummary/nw.schema.html.md#nw.schema.CharacterRef)(\*, name[, description, ...])        | Pointer to a character folder under `characters/<name>/`.                                                                                               |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`DecisionEntry`](_autosummary/nw.schema.html.md#nw.schema.DecisionEntry)(\*, kind[, at, payload])            | One entry of a project's decision log, flattened for display.                                                                                           |
| [`EnvironmentRef`](_autosummary/nw.schema.html.md#nw.schema.EnvironmentRef)(\*, name[, description, ...])      | Pointer to an environment folder under `environments/<name>/`.                                                                                          |
| [`ProjectSpec`](_autosummary/nw.schema.html.md#nw.schema.ProjectSpec)(\*[, schema_version, title, ...])     | The top-level project SSOT, persisted as `project.json`.                                                                                                |
| [`ProjectSummary`](_autosummary/nw.schema.html.md#nw.schema.ProjectSummary)(\*, title, root, ...)              | Typed read view of a project — what `muvid status` printed, but typed.                                                                                  |
| [`ResumptionBrief`](_autosummary/nw.schema.html.md#nw.schema.ResumptionBrief)(\*, title, root[, ...])           | A "where we left off" snapshot, returned by [`nw.Project.resumption_brief()`](_autosummary/nw.html.md#nw.Project.resumption_brief). |
| [`SectionSpec`](_autosummary/nw.schema.html.md#nw.schema.SectionSpec)(\*, id, start_s, end_s[, label, ...]) | A non-overlapping span of the project's master timeline.                                                                                                |
| [`ShotSpec`](_autosummary/nw.schema.html.md#nw.schema.ShotSpec)(\*, id, start_s, end_s[, ...])           | A timeline-locked visual unit.                                                                                                                          |
| [`SongInfo`](_autosummary/nw.schema.html.md#nw.schema.SongInfo)(\*, audio_path, duration_s[, ...])       | Metadata for the master audio file.                                                                                                                     |

### *class* nw.schema.CharacterRef(`*`, name, description='', reference_image_urls=(), costume='', age='', default_setting='', distinguishing_features=(), palette_anchors=(), do_not_do=())

Bases: `BaseModel`

Pointer to a character folder under `characters/<name>/`.

The stable-attribute fields mirror
[`nw.bodies.CharacterRefBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.CharacterRefBodyV1) field-for-field, and that is
load-bearing rather than cosmetic: [`nw.Project.read_spec()`](_autosummary/nw.html.md#nw.Project.read_spec) builds
a `CharacterRef` from the graph body and
[`nw.Project.write_spec()`](_autosummary/nw.html.md#nw.Project.write_spec) writes the body back from the
`CharacterRef`. Any field present on the body but missing here is
**silently erased** by the next `update_spec` — which is what used to
happen to `reference_image_urls`. Add a field to one, add it to both.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.schema.DecisionEntry(\*, kind, at=None, payload=<factory>)

Bases: `BaseModel`

One entry of a project’s decision log, flattened for display.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.schema.EnvironmentRef(`*`, name, description='', reference_image_urls=())

Bases: `BaseModel`

Pointer to an environment folder under `environments/<name>/`.

Mirrors [`nw.bodies.EnvironmentRefBodyV1`](_autosummary/nw.bodies.html.md#nw.bodies.EnvironmentRefBodyV1) field-for-field, for the
same load-bearing reason as [`CharacterRef`](_autosummary/nw.schema.html.md#nw.schema.CharacterRef) — see that docstring.
`reference_image_urls` (the lookbook the FE curates for a *location*)
was erased by every `update_spec` until this mirror was completed.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.schema.ProjectSpec(`*`, schema_version=1, title='', song=None, characters=(), environments=(), sections=(), shots=(), global_style='', notes='')

Bases: `BaseModel`

The top-level project SSOT, persisted as `project.json`.

Field names and order are chosen to round-trip identically with muvid’s
ProjectSpec for `schema_version=1`, so the_bells_v\* fixtures (and any
other muvid-shaped project) load and re-save without churn.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.schema.ProjectSummary(`*`, title, root, schema_version, song_path, song_duration_s, character_count, environment_count, section_count, shot_count, rendered_shot_count, has_lyrics, has_alignment, has_script, has_final_compose)

Bases: `BaseModel`

Typed read view of a project — what `muvid status` printed, but typed.

Returned by `Project.read_summary()`. Holds the small facts the user
most often wants: title, root, song path, counts of characters / shots /
sections / output, plus a coarse “stages_done” list naming the lifecycle
stages that have been reached.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### *property* stages_done *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Coarse stage list — what’s been reached, in lifecycle order.

### *class* nw.schema.ResumptionBrief(\*, title, root, last_session_at=None, gap_seconds=None, recent_decisions=(), downstream_of_last_authored_change=<factory>, last_authored_change_id=None, total_spend_usd=0.0, unrendered_shot_ids=(), suggested_next=<factory>, caveats=<factory>)

Bases: `BaseModel`

A “where we left off” snapshot, returned by [`nw.Project.resumption_brief()`](_autosummary/nw.html.md#nw.Project.resumption_brief).

Pure data: no fal calls, no LLM, no network. reelee renders it as prose
and injects it as the first tool-result of a session.

\*\*The field names are chosen to be honest about what nw can currently
measure\*\*, because a confidently wrong number is worse than no number:

- `downstream_of_last_authored_change` is *not* “stale”. It is
  `nw.descendants_of` — pure provenance reachability, comparing no
  content and no timestamp — so this set includes everything already
  regenerated since the change. It is an **upper bound** on what needs
  attention, and it is named for what it measures.

  `nw.stale_after` is the narrower answer and it now cuts off early
  (nw#24), so switching this field to it would return a smaller and
  correct set. That is deliberately **not** done here: the field would
  then be named for the wrong measurement, and which of the two a
  resumption brief should show is nw#7’s call, not nw#24’s. Callers who
  want the exact set can call `nw.stale_after` with
  `last_authored_change_id`.
- The walk starts at the last **authored** change — the most recent
  annotation the user wrote (a shot, a section, a character or
  environment ref), never one a Transform derived. Walking from “the
  newest annotation” instead would be inverted: the newest node in a
  provenance graph is by construction a *leaf*, so its descendant set is
  empty in exactly the case the field exists for.
- `total_spend_usd` sums *every* recorded render decision across
  every store scope. Nothing records per-branch outcomes yet, so a render
  that failed after being billed is counted here exactly like one that
  succeeded. Also an upper bound.

`caveats` carries those qualifications as data — so a consumer
renders them next to the numbers instead of rediscovering them.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.schema.SectionSpec(`*`, id, start_s, end_s, label='', energy='', mood='')

Bases: `BaseModel`

A non-overlapping span of the project’s master timeline.

`label` is free-form (“intro”, “verse”, “chorus”, “scene-1”, “act-2”,
…) so different apps (music-video, explainer, podcast-clip) can use
their own taxonomy.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.schema.ShotSpec(`*`, id, start_s, end_s, section_id='', render_strategy='image_to_video', environment='', characters=(), description='', camera='', framing='medium', notes='')

Bases: `BaseModel`

A timeline-locked visual unit.

`[start_s, end_s)` is half-open. `render_strategy` is an open string
rather than a closed Literal, so apps can register their own strategies
via [`nw.renderers.register_strategy()`](_autosummary/nw.renderers.html.md#nw.renderers.register_strategy) (Phase 1b.3) without modifying
the schema.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* nw.schema.SongInfo(`*`, audio_path, duration_s, sample_rate=0, bitrate=0, bpm=None)

Bases: `BaseModel`

Metadata for the master audio file.

Compatible with muvid’s SongInfo by field name and type.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'ignore'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].


# _autosummary/nw.script_segmentation.html.md

# nw.script_segmentation

`nw.script_segmentation` — narrow LLM-backed helper that converts a
free-form script into a list of storyboard-panel proposals.

This module is intentionally **focused and narrow**: it’s the smallest
possible thing that turns “user pasted some prose” into “n panels with
descriptions and durations” so a downstream UI can render them. It is
*not* a full [`nw.transforms.Transform`](_autosummary/nw.html.md#nw.Transform) — that abstraction will
absorb this work once it lands. For now we keep the surface as a plain
function with a dependency-injection seam (the `llm` arg), so:

- Tests can pass a deterministic stub (or a cassette-wrapped function)
  without needing API keys or network.
- The real implementation can swap between OpenAI / Anthropic / local
  models without callers caring.
- The cost-honesty rule (every billable call should be inspectable) is
  trivially upheld: the seam is the call.

Persisting the proposals as annotations is the *caller’s* job (this
module is pure — no project I/O). See
`reelee_backend.handlers.post_script_segment` for the wiring.

### Module Attributes

| [`LLM`](_autosummary/nw.script_segmentation.html.md#nw.script_segmentation.LLM)   | The LLM seam — any function taking a string prompt and returning a string response.   |
|--------------------------------------------------------|---------------------------------------------------------------------------------------|

### Functions

| [`build_prompt`](_autosummary/nw.script_segmentation.html.md#nw.script_segmentation.build_prompt)(script, \*, target_panel_count)   | The canonical prompt string sent to the LLM.                |
|-------------------------------------------------------------------------------------------------|-------------------------------------------------------------|
| [`segment_script_into_panels`](_autosummary/nw.script_segmentation.html.md#nw.script_segmentation.segment_script_into_panels)(script, \*, ...)    | Segment `script` into `target_panel_count` panel proposals. |

### Classes

| [`PanelProposal`](_autosummary/nw.script_segmentation.html.md#nw.script_segmentation.PanelProposal)(\*, description, duration_s[, ...])   | One storyboard panel proposed by the segmenter.   |
|------------------------------------------------------------------------------------------------------|---------------------------------------------------|

### nw.script_segmentation.LLM

The LLM seam — any function taking a string prompt and returning a
string response. Tests pass a cassette-wrapped stub; production passes
`oa.chat` (or whatever’s been wired).

alias of `Callable`[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### *class* nw.script_segmentation.PanelProposal(`*`, description, duration_s, notes=None)

Bases: `BaseModel`

One storyboard panel proposed by the segmenter.

The shape is intentionally close to `annot://schema/storyboard-panel/v1`
(the lacing body schema) so the caller can promote a proposal into a
real panel annotation with a minimal mapping step.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### nw.script_segmentation.build_prompt(script, `*`, target_panel_count)

The canonical prompt string sent to the LLM. Exposed so callers

+ tests can inspect / version it. **The cassette hashes this string**,
  so any change here invalidates recorded fixtures.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.script_segmentation.segment_script_into_panels(script, `*`, target_panel_count, llm)

Segment `script` into `target_panel_count` panel proposals.

Pure function — no I/O beyond the `llm` callable. The caller is
responsible for choosing / wrapping the LLM (e.g. with a cassette
or with caching).

* **Parameters:**
  * **script** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Free-form prose. Whitespace is preserved verbatim in
    the prompt, so trimming + canonicalisation is the caller’s
    decision.
  * **target_panel_count** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Soft target — the LLM is asked for exactly
    this many. Real-world deviations of ±1 are tolerated.
  * **llm** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – The text→text seam. Receives the formatted prompt, must
    return a string. The expected response is a JSON array of
    `{description, duration_s, notes}` objects.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`PanelProposal`](_autosummary/nw.script_segmentation.html.md#nw.script_segmentation.PanelProposal)]
* **Returns:**
  A list of validated [`PanelProposal`](_autosummary/nw.script_segmentation.html.md#nw.script_segmentation.PanelProposal) instances.
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – The LLM response could not be parsed as a JSON
      array of panels, or no valid panels survived validation.


# _autosummary/nw.secrets.html.md

# nw.secrets

Execution secrets — credentials that reach `execute` and nothing else.

A caller’s bring-your-own API key has to reach the one place that spends it
([`nw.Transform.execute()`](_autosummary/nw.html.md#nw.Transform.execute), or the render callable behind a
[`nw.jobs.enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue)) **without** going through the graph: a key must
never be persisted in a node body, provenance, a `falaw.Plan`, a cache
key, a run record, the job index or a log line. This module is the seam that
carries it, and [`Secrets`](_autosummary/nw.secrets.html.md#nw.secrets.Secrets) is what makes the invariant enforced rather
than promised.

**The shape.** `execute(..., *, secrets=...)` is a keyword-only argument,
passed accepts-it-or-not by [`nw.fan_out_execute()`](_autosummary/nw.html.md#nw.fan_out_execute) and by
[`nw.jobs.enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue)’s dispatch — the same seam `on_failure` (nw#25) and
`unit_instance_id` (nw#44) use — so a Transform that spends a caller’s
credential declares the keyword, and one that does not never sees it.
Secrets are keyed by **provider name** (`"fal"`, `"elevenlabs"`, …): nw
owns [`FAL_SECRET`](_autosummary/nw.secrets.html.md#nw.secrets.FAL_SECRET), an app owns the names of the providers it calls.

**Why a type, not a dict.** A [`Secrets`](_autosummary/nw.secrets.html.md#nw.secrets.Secrets) is a read-only
[`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping) whose `repr`/`str` redact every value,
that refuses to be pickled, and that is deliberately *not* a `dict` — so
`json.dumps` (and pydantic) of anything that accidentally holds one raises
instead of writing the key. Absent values are dropped at construction, so a
boundary can pass an optional header value straight through:
`Secrets(elevenlabs=request_header)` is empty — and falsy — when the header
was not sent, which every consumer reads as “use the process environment”.

```pycon
>>> s = Secrets(elevenlabs="sk-live-…", fal=None)
>>> sorted(s)
['elevenlabs']
>>> s
Secrets(<1 redacted: elevenlabs>)
>>> bool(Secrets(fal=None))
False
>>> import json
>>> json.dumps({"secrets": s})  # a record can never carry one by accident
Traceback (most recent call last):
    ...
TypeError: Object of type Secrets is not JSON serializable
```

### Module Attributes

| [`FAL_SECRET`](_autosummary/nw.secrets.html.md#nw.secrets.FAL_SECRET)   | `nw.BaseTransform.execute()` and the [`nw.jobs`](_autosummary/nw.jobs.html.md#module-nw.jobs) worker bind it as the fal credential (`falaw.using_fal_credentials()`) for the duration of the call.   |
|---------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### Functions

| [`as_secrets`](_autosummary/nw.secrets.html.md#nw.secrets.as_secrets)(secrets)              | Coerce a caller-supplied mapping to [`Secrets`](_autosummary/nw.secrets.html.md#nw.secrets.Secrets); empty → `None`.   |
|-----------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------|
| [`using_secrets`](_autosummary/nw.secrets.html.md#nw.secrets.using_secrets)(secrets)           | Bind the secrets nw itself knows how to use, for the duration of a block.                                       |
| [`redact`](_autosummary/nw.secrets.html.md#nw.secrets.redact)(text, secrets)            | `text` with every secret value replaced by `<redacted:name>`.                                                   |
| [`redact_exception`](_autosummary/nw.secrets.html.md#nw.secrets.redact_exception)(error, secrets) | The exception to re-raise so that nothing it *renders* carries a secret.                                        |
| [`failure_text`](_autosummary/nw.secrets.html.md#nw.secrets.failure_text)(error, secrets)     | `(scrubbed error, "<Type>: <message>")` for a failure nw records.                                               |

### Classes

| [`Secrets`](_autosummary/nw.secrets.html.md#nw.secrets.Secrets)([mapping])   | A read-only `{provider_name: key}` mapping that never prints or persists.   |
|-----------------------------------------------------------------------|-----------------------------------------------------------------------------|

### Exceptions

| [`RedactedError`](_autosummary/nw.secrets.html.md#nw.secrets.RedactedError)(message, \*, original_type)   | An exception re-raised in place of one whose rendered text quoted a secret and whose type could not be rebuilt with the scrubbed text.   |
|----------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------|

### nw.secrets.FAL_SECRET *= 'fal'*

`nw.BaseTransform.execute()` and the
[`nw.jobs`](_autosummary/nw.jobs.html.md#module-nw.jobs) worker bind it as the fal credential
(`falaw.using_fal_credentials()`) for the duration of the call.

* **Type:**
  The secret name nw itself consumes

### *exception* nw.secrets.RedactedError(message, `*`, original_type)

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

An exception re-raised in place of one whose rendered text quoted a secret
and whose type could not be rebuilt with the scrubbed text.

`original_type` names what it stood in for, so a caller classifying on
the falaw hierarchy still learns what happened; `str()` is the scrubbed
rendering. The typed fallback of [`redact_exception()`](_autosummary/nw.secrets.html.md#nw.secrets.redact_exception).

### *class* nw.secrets.Secrets(mapping=None, `/`, \*\*named)

Bases: [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

A read-only `{provider_name: key}` mapping that never prints or persists.

Construct from a mapping, keywords, or both; `None`/empty values are
dropped (absent means “not supplied”), a non-`str` key or value is a
`TypeError` — a secret is text, and an int or a bytes object here is a
caller bug worth failing on.

#### with_(\*\*named)

A copy with `named` layered on top (a boundary adding a provider).

* **Return type:**
  [`Secrets`](_autosummary/nw.secrets.html.md#nw.secrets.Secrets)

### nw.secrets.as_secrets(secrets)

Coerce a caller-supplied mapping to [`Secrets`](_autosummary/nw.secrets.html.md#nw.secrets.Secrets); empty → `None`.

The nw entry points — `nw.BaseTransform.execute()`,
[`nw.fan_out_execute()`](_autosummary/nw.html.md#nw.fan_out_execute), [`nw.jobs.enqueue()`](_autosummary/nw.jobs.html.md#nw.jobs.enqueue) — run every incoming
`secrets` through this, so below *them* a Transform only ever sees the
redacting type. A Transform that **overrides** `execute` and is called
directly gets whatever the caller passed: an override that logs or
formats its `secrets` should `as_secrets` first (or the caller should
hand it a [`Secrets`](_autosummary/nw.secrets.html.md#nw.secrets.Secrets)), because a plain `dict` prints its values.

```pycon
>>> as_secrets(None) is None
True
>>> as_secrets({"fal": None}) is None
True
>>> as_secrets({"fal": "k"})
Secrets(<1 redacted: fal>)
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Secrets`](_autosummary/nw.secrets.html.md#nw.secrets.Secrets)]

### nw.secrets.failure_text(error, secrets)

`(scrubbed error, "<Type>: <message>")` for a failure nw records.

The one way nw turns an exception it caught into text it files or logs
(a unit’s or an unproduced output’s `reason`): [`redact_exception()`](_autosummary/nw.secrets.html.md#nw.secrets.redact_exception)
first, the original type’s name even when that had to fall back to
[`RedactedError`](_autosummary/nw.secrets.html.md#nw.secrets.RedactedError), and a rendering that survives a `__str__` that
raises, so explaining a failure never becomes a second one (nw#205).

```pycon
>>> class Loud(Exception):
...     def __str__(self):
...         raise ValueError("no")
>>> failure_text(Loud(), None)[1].startswith("Loud: Loud(")
True
>>> failure_text(RuntimeError("key=sk-1"), {"fal": "sk-1"})[1]
'RuntimeError: key=<redacted:fal>'
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`BaseException`](https://docs.python.org/3/builtins/exceptions.html#BaseException), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### nw.secrets.redact(text, secrets)

`text` with every secret value replaced by `<redacted:name>`.

For the places nw persists free text it did not author — an exception
message, a failure reason — while holding the values that must not land
there. Cheap, exact-substring, and a no-op with no secrets.

```pycon
>>> redact("boom: key sk-1 rejected", {"fal": "sk-1"})
'boom: key <redacted:fal> rejected'
>>> redact("nothing here", None)
'nothing here'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.secrets.redact_exception(error, secrets)

The exception to re-raise so that nothing it *renders* carries a secret.

Scrubs `args` and `__notes__` in place and, when `str(error)` is
still not clean — an exception whose message is built from a non-string
arg (`RuntimeError({"detail": key})`, `OSError(2, msg, path)`) or a
custom `__str__` — rebuilds it as `type(error)(scrubbed_text)`, falling
back to [`RedactedError`](_autosummary/nw.secrets.html.md#nw.secrets.RedactedError) when the type will not construct that way
or still renders the secret. The cause/context chain is scrubbed the same
way. Returns the object to raise: the original when it was already clean.

Applied where nw lets an exception escape toward a store it does not own
(the job worker: au persists the rendered text) or files it into a record
it does (a fan-out unit’s `reason`).

* **Return type:**
  [`BaseException`](https://docs.python.org/3/builtins/exceptions.html#BaseException)

### nw.secrets.using_secrets(secrets)

Bind the secrets nw itself knows how to use, for the duration of a block.

Today that is [`FAL_SECRET`](_autosummary/nw.secrets.html.md#nw.secrets.FAL_SECRET): when present it becomes the fal
credential (`falaw.using_fal_credentials()`) so every `call_fal`
inside the block authenticates with the caller’s key instead of the
server’s `FAL_KEY`. Anything else in `secrets` is left for the
Transform that declared it. With no fal secret this is a `nullcontext`,
so the `with` shape stays uniform.

* **Return type:**
  [`AbstractContextManager`](https://docs.python.org/3/library/contextlib.html#contextlib.AbstractContextManager)[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]


# _autosummary/nw.stages.html.md

# nw.stages

Stages: the plain-English steps of a kind of production, owned by the engine (reelee#458).

A *stage* is a fact about a **kind of production** (short film, music video,
podcast), not about a screen: “Make the reference images” is several transforms, and
a person means the whole. Before this module the stage list existed only as display
text in an app, so “Step 3 of 6”, the stage list and the banner total could disagree
and none of them was real.

One source, three derived facts, each with a single owner:

- **Declaration** — [`Stage`](_autosummary/nw.stages.html.md#nw.stages.Stage), on [`nw.Genre.stages`](_autosummary/nw.html.md#nw.Genre.stages) (pure data: a
  plain-English `name`, whether it is `free`, and the `transform_names` /
  `body_schema_uris` that carry it out or evidence it).
- **State** — [`stage_states()`](_autosummary/nw.stages.html.md#nw.stages.stage_states), *derived from the graph and never stored*:
  `not_started` (nothing produced), `in_progress` (something produced but stale,
  or a job for one of its transforms is running), `done` (produced, none stale), or
  `unknown` (the stage names nothing the graph could show, so we do not guess).
  Staleness is [`nw.freshness.stale_verdicts_all()`](_autosummary/nw.freshness.html.md#nw.freshness.stale_verdicts_all)’s; the rule is not restated.
  The graph cannot say how many outputs a stage *should* have (how many shots), so
  `done` means “has output and none of it is out of date”, and the app can pass
  `active_transforms` to say a stage is mid-run.
- **Price** — [`stage_prices()`](_autosummary/nw.stages.html.md#nw.stages.stage_prices), composed **at ask time** from a caller-supplied
  `quote` (the app builds the plan; [`nw.current_quote()`](_autosummary/nw.html.md#nw.current_quote) re-prices it, the
  nw#74 rule). A free stage is `0.0` because it was *declared* free; a stage
  nobody can quote is `None` — **unknown, never free**.

[`stage_overview()`](_autosummary/nw.stages.html.md#nw.stages.stage_overview) is the one JSON-able answer every surface reads, so the step
list, “Step N of M” and the banner total cannot disagree. The remaining total is
`None` when any unfinished paid stage is unknown: a missing total beats a wrong
one (reelee-web#305).

```pycon
>>> from nw.genres import Genre
>>> g = Genre(slug="demo_stages", title="Demo", transform_names=("a.t",),
...           stages=(Stage("idea", "The idea", free=True),
...                   Stage("make", "Make it", transform_names=("a.t",))))
>>> [s.name for s in g.stages]
['The idea', 'Make it']
>>> stage_prices(g.stages, lambda s: 1.5)[1].total_usd
1.5
>>> stage_prices(g.stages, lambda s: None)[1].status
'unknown'
```

### Module Attributes

| [`STAGE_STATES`](_autosummary/nw.stages.html.md#nw.stages.STAGE_STATES)   | `not_started` / `in_progress` / `done` / `unknown` — see the module docstring.                                                          |
|-----------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| [`StagePrice`](_autosummary/nw.stages.html.md#nw.stages.StagePrice)     | A stage's price: [`nw.pricing.Price`](_autosummary/nw.pricing.html.md#nw.pricing.Price) (the name stages have always used). |

### Functions

| [`stage_overview`](_autosummary/nw.stages.html.md#nw.stages.stage_overview)(genre, project, \*[, quote, ...])   | The one JSON-able answer: stages with state and price, "Step N of M", and the total still to spend.       |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------|
| [`stage_prices`](_autosummary/nw.stages.html.md#nw.stages.stage_prices)(stages[, quote])                      | Compose each stage's price now.                                                                           |
| [`stage_states`](_autosummary/nw.stages.html.md#nw.stages.stage_states)(stages, project, \*[, ...])           | Where `project` stands in each of `stages`, read from its graph.                                          |
| [`validate_stages`](_autosummary/nw.stages.html.md#nw.stages.validate_stages)(genre_slug, stages, known)         | Raise `ValueError` unless `stages` are well-formed against the genre's own `known` transforms/strategies. |

### Classes

| [`Stage`](_autosummary/nw.stages.html.md#nw.stages.Stage)(slug, name[, free, transform_names, ...])   | One plain-English step of a genre.                                                                                                      |
|----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| [`StagePrice`](_autosummary/nw.stages.html.md#nw.stages.StagePrice)                                        | A stage's price: [`nw.pricing.Price`](_autosummary/nw.pricing.html.md#nw.pricing.Price) (the name stages have always used). |
| [`StageState`](_autosummary/nw.stages.html.md#nw.stages.StageState)(stage, state[, produced, stale])       |                                                                                                                                         |

### nw.stages.STAGE_STATES *= ('not_started', 'in_progress', 'done', 'unknown')*

`not_started` / `in_progress` / `done` / `unknown` — see the module docstring.

### *class* nw.stages.Stage(slug, name, free=False, transform_names=(), body_schema_uris=(), description='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One plain-English step of a genre. Pure data; see the module docstring.

#### body_schema_uris *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ()*

Body schemas that evidence the stage when no transform makes it (an idea the
person typed in). Matched on the annotation’s `body_schema_uri`.

#### free *: [bool](https://docs.python.org/3/builtins/functions.html#bool)* *= False*

it never spends, so its price is `0.0` without asking anyone.

* **Type:**
  Declared free

#### *property* is_derivable *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the graph can show this stage at all.

#### transform_names *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ()*

Transforms that carry the stage out; an output is theirs when its
`was_generated_by` is `transform:<name>@...`.

### nw.stages.StagePrice

A stage’s price: [`nw.pricing.Price`](_autosummary/nw.pricing.html.md#nw.pricing.Price) (the name stages have always used).

### *class* nw.stages.StageState(stage, state, produced=0, stale=0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

### nw.stages.stage_overview(genre, project, `*`, quote=None, active_transforms=())

The one JSON-able answer: stages with state and price, “Step N of M”, and the
total still to spend. `genre` is an [`nw.Genre`](_autosummary/nw.html.md#nw.Genre) or its slug.

`step` is the 1-based position of the first stage not `done` (`of` when all
are). `remaining_total_usd` sums the price of every stage not `done` and is
`None` when any of them is unknown.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.stages.stage_prices(stages, quote=None)

Compose each stage’s price now. `quote(stage)` returns USD, an
[`nw.PlanQuote`](_autosummary/nw.html.md#nw.PlanQuote) (its `total_usd`), or `None`; no `quote` means every
paid stage is unknown. A raising quoter is unknown too: a price we could not
work out is not a price.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Price`](_autosummary/nw.pricing.html.md#nw.pricing.Price)]

### nw.stages.stage_states(stages, project, `*`, active_transforms=())

Where `project` stands in each of `stages`, read from its graph.

`project` is anything the graph surfaces accept (a path, a storage, a
`nw.Project`). `active_transforms` are transform names with a job running
now, which the graph cannot know; a stage that owns one is `in_progress`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`StageState`](_autosummary/nw.stages.html.md#nw.stages.StageState)]

### nw.stages.validate_stages(genre_slug, stages, known)

Raise `ValueError` unless `stages` are well-formed against the genre’s own
`known` transforms/strategies. Called by [`nw.Genre`](_autosummary/nw.html.md#nw.Genre).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/nw.storage.html.md

# nw.storage

Where a project’s state lives: the project-storage seam (nw#101).

An nw project has three kinds of state, and this module is the one place that
decides where each of them is kept:

- **JSON documents** (`project.json`, `.nw/…` sentinels, entity cards):
  a `MutableMapping` keyed by project-relative POSIX path.
- **The annotation graph** (sections, shots, genre envelope, derived
  annotations, verifying traces), plus any other annotation *scopes* a project
  has (the storyboard, the lyric alignment): lacing
  `IntervalAnnotationStore`s.
- **Files** (media, renders): a folder, `root`. nw never abstracts these;
  a genre’s renderer writes where it writes.

[`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage) is the strategy. [`FolderStorage`](_autosummary/nw.storage.html.md#nw.storage.FolderStorage) is the
default and is exactly nw’s historical layout: `project.json` and a
`project.annot.sqlite` beside it, the backend chosen by
[`nw.graph_backend`](_autosummary/nw.graph_backend.html.md#module-nw.graph_backend). [`MappingStorage`](_autosummary/nw.storage.html.md#nw.storage.MappingStorage) keeps the graph and the
documents in mappings the *caller* owns, so an app that already persists its
data through `dol` stores (`an`’s project mall) hands nw those stores and
nw writes no second copy beside them. That removes the two couplings `an`’s
ADR 0004 recorded against adopting nw: a hard-wired layout and a second
persistence path.

Everything in nw that takes a “project” accepts a path **or** a storage, and
[`as_project_storage()`](_autosummary/nw.storage.html.md#nw.storage.as_project_storage) turns the first into the second. A path is
resolved by asking each registered *storage resolver* in turn (a genre
registers one with [`register_project_storage()`](_autosummary/nw.storage.html.md#nw.storage.register_project_storage) for the folders it
recognises), and falls back to [`FolderStorage`](_autosummary/nw.storage.html.md#nw.storage.FolderStorage). That is what lets a
host that only knows a project’s path (reelee opening a guest genre’s project)
reach a genre’s graph wherever the genre keeps it.

```pycon
>>> from lacing import MemoryStore
>>> s = MappingStorage(root=".", graph={}, docs={}, store_factory=lambda m: MemoryStore())
>>> as_project_storage(s) is s
True
```

### Module Attributes

| [`DFLT_INIT_FOLDERS`](_autosummary/nw.storage.html.md#nw.storage.DFLT_INIT_FOLDERS)   | The subfolders [`nw.Project.init()`](_autosummary/nw.html.md#nw.Project.init) creates in a [`FolderStorage`](_autosummary/nw.storage.html.md#nw.storage.FolderStorage) project: the music-video layout nw started with.   |
|----------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`TENANT_KEY`](_autosummary/nw.storage.html.md#nw.storage.TENANT_KEY)          | The key in `project.json` holding the id minted at `Project.init`.                                                                                                                                                               |
| [`project_storages`](_autosummary/nw.storage.html.md#nw.storage.project_storages)    | Storage resolvers, `name -> (root: Path) -> ProjectStorage | None`.                                                                                                                                                              |

### Functions

| [`adopt_tenant_id`](_autosummary/nw.storage.html.md#nw.storage.adopt_tenant_id)(project, \*[, dry_run])   | Pin a legacy project's historical tenant into `project.json` (nw#112).                                                       |
|--------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------|
| [`as_project_storage`](_autosummary/nw.storage.html.md#nw.storage.as_project_storage)(project)               | The [`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage) for a path, a storage, or an `nw.Project`.               |
| [`asset_id_of`](_autosummary/nw.storage.html.md#nw.storage.asset_id_of)(root, spec)                   | The asset id anchoring a project's annotations.                                                                              |
| [`is_project`](_autosummary/nw.storage.html.md#nw.storage.is_project)(project)                       | Whether `project` (a path, a storage, or an `nw.Project`) holds an nw project, without naming nw's marker document (nw#217). |
| [`tenant_id_of`](_autosummary/nw.storage.html.md#nw.storage.tenant_id_of)(root, spec)                  | The id a shared (Postgres) backend keys this project's graph on.                                                             |
| [`json_docs`](_autosummary/nw.storage.html.md#nw.storage.json_docs)(root)                           | The folder-backed store for a project's JSON documents.                                                                      |
| [`open_graph_for_read`](_autosummary/nw.storage.html.md#nw.storage.open_graph_for_read)(storage)              | Open `storage`'s graph for a read without writing; `None` if there is none.                                                  |
| [`register_project_storage`](_autosummary/nw.storage.html.md#nw.storage.register_project_storage)(name, resolver)  | Register a resolver that recognises a genre's project folders.                                                               |

### Classes

| [`FolderStorage`](_autosummary/nw.storage.html.md#nw.storage.FolderStorage)(root, \*[, init_folders])      | nw's historical layout: everything under `root`.                      |
|-----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| [`MappingStorage`](_autosummary/nw.storage.html.md#nw.storage.MappingStorage)(\*, root, graph, docs[, ...]) | A project whose graph and documents live in mappings the caller owns. |
| [`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage)(\*args, \*\*kwargs)           | Where one project's documents and annotation stores live.             |

### nw.storage.DFLT_INIT_FOLDERS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('characters', 'environments', 'shots', 'output', 'lyrics', 'script', 'song', '.nw')*

The subfolders [`nw.Project.init()`](_autosummary/nw.html.md#nw.Project.init) creates in a [`FolderStorage`](_autosummary/nw.storage.html.md#nw.storage.FolderStorage)
project: the music-video layout nw started with. A genre with another layout
passes its own `init_folders`.

### *class* nw.storage.FolderStorage(root, `*`, init_folders=('characters', 'environments', 'shots', 'output', 'lyrics', 'script', 'song', '.nw'))

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

nw’s historical layout: everything under `root`.

`project.json` and the other documents are JSON files under `root`;
the graph is `root/project.annot.sqlite` (or a Postgres tenant, by
[`nw.graph_backend`](_autosummary/nw.graph_backend.html.md#module-nw.graph_backend)); the storyboard and lyric-alignment scopes are
their legacy files. Legacy (pre-graph) projects are migrated on open by
[`nw.Project`](_autosummary/nw.html.md#nw.Project), which is why `migrates_legacy` is true here.

#### scope_paths()

`{scope_name: legacy_sqlite_path}` for this project’s stores.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

#### *property* tenant_id *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The shared-backend tenant key ([`tenant_id_of()`](_autosummary/nw.storage.html.md#nw.storage.tenant_id_of)).

### *class* nw.storage.MappingStorage(\*, root, graph, docs, scopes=(), store_factory=<function \_dflt_store_factory>, init_folders=(), asset_id=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A project whose graph and documents live in mappings the caller owns.

* **Parameters:**
  * **root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – The project’s folder, for files (media, renders) and for the
    asset id. nw writes no document or store file here.
  * **graph** ([`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)) – The mapping the graph store persists into.
  * **docs** ([`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]) – The mapping holding nw’s JSON documents (`project.json`, …).
  * **scopes** ([`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)]) – Further annotation scopes, `{scope_name: mapping}`; walked
    by `open_stores()` after the graph.
  * **store_factory** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)], `IntervalAnnotationStore`]) – `mapping -> IntervalAnnotationStore`. Defaults to
    `lacing.store.MappingStore`. One store object is kept per
    mapping, so every open sees the same in-memory index; the
    underlying store has no cross-process lock, so one writer at a
    time.
  * **init_folders** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]) – Subfolders [`nw.Project.init()`](_autosummary/nw.html.md#nw.Project.init) creates under
    `root` (none by default: the genre owns its layout).
  * **asset_id** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Fix the asset id instead of deriving it from `root` and
    the project’s title.

### *class* nw.storage.ProjectStorage(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Where one project’s documents and annotation stores live.

`open_graph` creates the graph store if needed and ensures nw’s tiers.
`open_graph_readonly` must not write, and raises `FileNotFoundError`
when there is no graph yet. `open_stores` yields every annotation scope
the project has (graph included), each store closed before the next opens.

### nw.storage.TENANT_KEY *= 'tenant_id'*

The key in `project.json` holding the id minted at `Project.init`.

### nw.storage.adopt_tenant_id(project, `*`, dry_run=False)

Pin a legacy project’s historical tenant into `project.json` (nw#112).

A project without a minted `tenant_id` is keyed on root + title (or the
song’s hash), so a folder removed and recreated by hand at the same path
and title would inherit the old Postgres graph. This writes the key the
project *currently resolves to* as its `tenant_id`: the tenant, and so
the data it already has, is unchanged, but the key stops depending on
root + title.

One-shot and idempotent, run by the host or a migration command (nw never
calls it): a project that already has a `tenant_id` is left alone.
Run it while the project is intact, since the song-hash form reads the
audio file. It only adds a key to `project.json`; it moves and deletes
no graph data.

Returns the adopted id, the already-minted one, or `None` when `project`
has no `project.json` or keeps its own keying (no `tenant_id`). Raises
`FileNotFoundError` when the song audio its tenant hashes is missing.
With `dry_run` nothing is written.

```pycon
>>> import tempfile, json, pathlib
>>> root = pathlib.Path(tempfile.mkdtemp())
>>> _ = (root / "project.json").write_text(json.dumps({"title": "t"}))
>>> adopt_tenant_id(root) == adopt_tenant_id(root)
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### nw.storage.as_project_storage(project)

The [`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage) for a path, a storage, or an `nw.Project`.

A path goes to the first registered resolver that recognises it, else to
[`FolderStorage`](_autosummary/nw.storage.html.md#nw.storage.FolderStorage).

* **Return type:**
  [`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage)

### nw.storage.asset_id_of(root, spec)

The asset id anchoring a project’s annotations.

The SHA-256 of the registered song’s bytes when there is one on disk,
else a stable hash of the project’s resolved root and title.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.storage.is_project(project)

Whether `project` (a path, a storage, or an `nw.Project`) holds an nw
project, without naming nw’s marker document (nw#217).

A path is resolved like every other surface resolves one
([`as_project_storage()`](_autosummary/nw.storage.html.md#nw.storage.as_project_storage)), so a genre’s own layout is respected. Cheap,
and never writes: a missing folder is simply not a project.

```pycon
>>> import tempfile
>>> with tempfile.TemporaryDirectory() as d:
...     before = is_project(d)
...     FolderStorage(d).docs[PROJECT_FILE_NAME] = {"title": "t"}
...     before, is_project(d)
(False, True)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.storage.json_docs(root)

The folder-backed store for a project’s JSON documents.

A `dol` `MutableMapping` keyed by project-relative POSIX path
(`"project.json"`, `"characters/<name>/card.json"`,
`"shots/<id>/shot.json"`, the `".nw/migrated_to_graph"` sentinel).
Values are Python objects; on disk they are `indent=2` JSON. Parent
directories are created on write; a missing key raises `KeyError`; a
delete removes the file (never to the OS trash, dol’s default). Writes are
atomic (`_AtomicFiles`, nw#244).

* **Return type:**
  [`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### nw.storage.open_graph_for_read(storage)

Open `storage`’s graph for a read without writing; `None` if there is none.

A read-write open ensures tiers, which writes on every open, so a read
contended with any live writer. Measured with a writer holding `BEGIN
IMMEDIATE`, a read of one project’s genre envelope took **5.4 s** and then
raised — and because callers of `resolved_genre` catch per project, what
a user saw was a listing that stalled for five seconds per contended
project and then quietly lost that project’s metadata. So this opens
read-only, with two fallbacks, each preserving a guarantee the read-write
open makes:

- \*\*No graph on disk returns 

  ```
  ``
  ```

  None\`\`\*\*, and the caller decides: a reader
  returns its empty answer (creating a store to discover it has no
  sections is the write this exists to avoid), a lock creates the graph.
- **A store on an older schema gets the read-write open**, which migrates
  it: the read-only open refuses (`SchemaMismatchError`) rather than
  migrates, and passing that up would strand every pre-D5 project until
  something wrote to it (nw#139). So the rare case pays the lock and the
  common case does not.

The caller owns the returned store and closes it (`close_quietly()`).

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[`IntervalAnnotationStore`]

### nw.storage.project_storages *: Registry* *= <Registry nw.project_storages>*

Storage resolvers, `name -> (root: Path) -> ProjectStorage | None`. Asked
in registration order by [`as_project_storage()`](_autosummary/nw.storage.html.md#nw.storage.as_project_storage); the first non-`None`
answer wins. `on_conflict="error"`, so two genres cannot silently claim
one name.

### nw.storage.register_project_storage(name, resolver)

Register a resolver that recognises a genre’s project folders.

The resolver gets a resolved folder path and returns the
[`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage) for it, or `None` when the folder is not one of
its projects. It must be cheap and must not write: hosts call it for every
project they list.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)], [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`ProjectStorage`](_autosummary/nw.storage.html.md#nw.storage.ProjectStorage)]]

### nw.storage.tenant_id_of(root, spec)

The id a shared (Postgres) backend keys this project’s graph on.

The id minted at `Project.init` and stored in `project.json`, so a
project folder removed and created again at the same path with the same
title is a *new* tenant with an empty graph. A project that predates the
mint has none; it keeps its historical tenant ([`asset_id_of()`](_autosummary/nw.storage.html.md#nw.storage.asset_id_of)), so the
graph it already has stays readable.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/nw.testing.html.md

# nw.testing

Test helpers nw ships for its consumers (hosts, genres, plugins).

Nothing here is imported by `import nw`; a consumer imports the module it
needs from its own tests or conftest: `nw.testing.postgres` (a per-test
Postgres graph backend) and [`nw.testing.transforms`](_autosummary/nw.testing.transforms.html.md#module-nw.testing.transforms) (does a Transform’s
result say truthfully what it wrote). Each module may need test-only
dependencies (`pytest`, and for `nw.testing.postgres` the
`pytest-postgresql` / `psycopg` pair plus a Postgres binary), and skips
cleanly where they are missing.

### Modules

| [`transforms`](_autosummary/nw.testing.transforms.html.md#module-nw.testing.transforms)   | Conformance check: a Transform's result says truthfully what it wrote (nw#234).   |
|--------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------|


# _autosummary/nw.testing.transforms.html.md

# nw.testing.transforms

Conformance check: a Transform’s result says truthfully what it wrote (nw#234).

`nw.transforms.TransformResult.reused_ids` is an **obligation** on an
overriding `execute`: report every returned node it did not write in this
call (nw#215). nw cannot check that at runtime (overrides legitimately mint
ids), but a Transform author’s test can:

```default
from nw.testing.transforms import recording_writes

with recording_writes(project) as writes:
    result = my_transform.execute(project, plan, skeleton)
writes.check(result)  # AssertionError naming every misreported row
```

A row counts as **written in the call** when its id is new, its content changed
(body, generation stamp or tier: an in-place entity upsert counts), or a
verifying trace naming it was recorded during the call (a derived node
re-written unchanged; nw’s `add_annotation` records one per write, under a
fresh id). What counts is fixed when the `with` block exits.
[`WriteRecord.check()`](_autosummary/nw.testing.transforms.html.md#nw.testing.transforms.WriteRecord.check) asserts every `result.written` row was, and every
`result.reused_ids` row was not. Run it over a host’s registered Transforms,
the way nw pins every `execute` signature.

To check **every** overriding `execute` a suite runs, with no test of its own
per Transform, put one line in `conftest.py` (nw#281):

```default
from nw.testing.transforms import make_truthful_writes_fixture

truthful_writes = make_truthful_writes_fixture()
```

It wraps the `execute` of each class that owns a registered Transform’s
`execute` and fails the test at teardown with every misreport, so a caller’s
broad `except` cannot swallow the lie and a Transform added later is covered.

### Functions

| [`make_truthful_writes_fixture`](_autosummary/nw.testing.transforms.html.md#nw.testing.transforms.make_truthful_writes_fixture)(\*[, ...])   | A pytest fixture checking every registered Transform's `execute` (nw#281).                                                                            |
|--------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`recording_writes`](_autosummary/nw.testing.transforms.html.md#nw.testing.transforms.recording_writes)(project)                 | Snapshot `project` now and, on exit, what the block wrote; [`WriteRecord.check()`](_autosummary/nw.testing.transforms.html.md#nw.testing.transforms.WriteRecord.check) a result made inside. |

### Classes

| [`WriteRecord`](_autosummary/nw.testing.transforms.html.md#nw.testing.transforms.WriteRecord)(project, before[, \_written])   | What [`recording_writes()`](_autosummary/nw.testing.transforms.html.md#nw.testing.transforms.recording_writes) saw: the project on entry and, once the block has exited, what was written inside it.   |
|----------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### *class* nw.testing.transforms.WriteRecord(project, before, \_written=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What [`recording_writes()`](_autosummary/nw.testing.transforms.html.md#nw.testing.transforms.recording_writes) saw: the project on entry and, once the
block has exited, what was written inside it.

#### check(result, `*`, require_traces=True)

Raise `AssertionError` unless `result.written` / `result.reused_ids`
tell the truth (a real raise, so `python -O` cannot skip it).

`require_traces` (default `True`) also flags a written **derived**
row (one with `was_derived_from` parents) that got no verifying trace
in the block: written by a raw `store.add`, or by `add_annotation`
with a parent it could not resolve or digest, it reads stale forever
(nw#271). Only rows the result reports are scanned; a derived row
written but not reported is out of this check’s reach.

`require_traces="resolvable"` (nw#281) asks for that trace only when
every annotation parent of the row is in the graph: a unit scenario
that never adds the parents cannot be traced, so unconditionally
requiring it flags no production bug, while turning it off no longer
catches a raw `store.add`.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### written_in_call()

Ids written inside the block: new, changed (body, stamp or tier), or
re-written unchanged (a fresh verifying trace names them). Fixed when the
block exits; computed live while still inside it.

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)]

### nw.testing.transforms.make_truthful_writes_fixture(\*, owner_filter=<function <lambda>>, require_traces='resolvable', autouse=True)

A pytest fixture checking every registered Transform’s `execute` (nw#281).

Like `falaw.testing.make_fake_assets_fixture`: call it in `conftest.py`
and bind the result to a name. While a test runs, the `execute` of each
class that owns a registered Transform’s `execute` is wrapped in
[`recording_writes()`](_autosummary/nw.testing.transforms.html.md#nw.testing.transforms.recording_writes); at teardown every misreport is raised together as
one `AssertionError`. A nested `execute` (a `super().execute` call)
is checked once, at the outermost call. Only results that carry
`written` / `reused_ids` are checked.

`owner_filter(cls) -> bool` narrows which classes are wrapped (e.g. only
the host’s own package); `require_traces` is passed to
[`WriteRecord.check()`](_autosummary/nw.testing.transforms.html.md#nw.testing.transforms.WriteRecord.check), default `"resolvable"`.

### nw.testing.transforms.recording_writes(project)

Snapshot `project` now and, on exit, what the block wrote;
[`WriteRecord.check()`](_autosummary/nw.testing.transforms.html.md#nw.testing.transforms.WriteRecord.check) a result made inside.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`WriteRecord`](_autosummary/nw.testing.transforms.html.md#nw.testing.transforms.WriteRecord)]


# _autosummary/nw.text_sync.html.md

# nw.text_sync

Does a synced text track match the audio it describes? (nw#287)

A timeline can drift from its audio while every unit test passes: a crossfade that
is in the sound and not in the timestamps adds a fraction of a second per clip, and
only a long production shows it. This compares each cue’s timestamps with where its
words are actually heard.

Hearing is a seam: [`text_sync_check()`](_autosummary/nw.text_sync.html.md#nw.text_sync.text_sync_check) takes `transcribe`, a callable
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

| [`text_sync_findings`](_autosummary/nw.text_sync.html.md#nw.text_sync.text_sync_findings)(cues, words, \*[, warn_s, ...])   | Findings for cues whose words are heard at another time than stated.                                                 |
|-------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------|
| [`text_sync_check`](_autosummary/nw.text_sync.html.md#nw.text_sync.text_sync_check)(transcribe, \*[, cost])              | A [`Check`](_autosummary/nw.validation.html.md#nw.validation.Check) that hears the audio with `transcribe`. |

### nw.text_sync.text_sync_check(transcribe, `*`, cost='dear', \*\*thresholds)

A [`Check`](_autosummary/nw.validation.html.md#nw.validation.Check) that hears the audio with `transcribe`.

The target it validates has `path` and `cues` (attributes or keys). Register
it where a transcriber is available:

```default
register_check(text_sync_check(my_word_transcriber))
```

Pass `cost="paid"` when the transcriber bills, so it is never auto-selected.

* **Return type:**
  [`Check`](_autosummary/nw.validation.html.md#nw.validation.Check)

### nw.text_sync.text_sync_findings(cues, words, `*`, warn_s=1.0, error_s=1.5, min_found=0.5, unheard_run=3, max_findings=10)

Findings for cues whose words are heard at another time than stated.

Reports, in this order: too few cues found to judge (which is not a pass),
runs of cues heard nowhere, drift across the file or a constant shift, and the
worst `max_findings` cues that differ from that overall picture. Cue numbers
count the cues as given. One-word cues are not judged on their own.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Finding`](_autosummary/nw.validation.html.md#nw.validation.Finding)]


# _autosummary/nw.transforms.html.md

# nw.transforms

### nw.transforms *= <Registry nw.transforms>*

A typed dict-backed plugin registry.

* **Parameters:**
  * **name** – Optional name; appears in error messages and `repr`.
  * **on_conflict** – `'error'` (default) raises `RegistryConflict` when registering
    a key that already exists. `'replace'` silently overwrites.
    `'keep'` silently keeps the original.
  * **strict_setitem** – Opt-in (default `False`). By default `reg[k] = v` is an explicit
    assignment that replaces whatever is there, bypassing `on_conflict`.
    With `strict_setitem=True` it follows the `on_conflict` policy exactly
    like `register()` (so `MutableMapping.update` and `setdefault`
    do too; note `update` is not atomic: entries before the first conflict stay).
  * **(****reading** (*Keys that are aliases resolve to their canonical key everywhere*)

:param :
:param `reg[k] = v`:
:param `register()`:
:param `register_lazy()`):
:param so the `on_conflict`:
:param policy always applies to the canonical entry.:
:param Implements `MutableMapping` so anything that takes a mapping (`dict(...)`:
:param :
:param iteration:
:param length checks:
:param `in` lookups:
:param `.items()`) just works.:


# _autosummary/nw.validation.html.md

# nw.validation

Pluggable validation of finished work — the seam, not the checks.

**What this is for.** A render that finishes without raising is not a render
that is *right*. A one-minute short shipped with a burnt-in lower third reading
`1981 · Centr…`; a ten-minute cut shipped two-thirds encoded with a container
duration taken from its audio stream, so every duration check passed; a Ken
Burns move jumped a whole pixel mid-panel for months. Each was found by a human
watching the finished file, which is the most expensive detector we have and the
only one that gets tired.

**What this module owns, and what it deliberately does not.** It owns the
*seam*: how a check is declared, how the menu of available checks is assembled,
how dependencies between them are resolved, in what order and with how much
concurrency they run, and what a run of them reports. It owns no domain
knowledge whatsoever — every actual check is a plugin, registered from wherever
the knowledge lives (nw ships the two that [`nw.inspect`](_autosummary/nw.inspect.html.md#module-nw.inspect) already knew how to
do; a check about on-screen type belongs next to `tituli`, one about camera
motion next to `burns`).

**Where it goes in a pipeline.** Nowhere, by default. Validation is a thing you
*place*, and where to place it is a judgement about cost and consequence:

* before showing a result to a human, if the checks are cheap;
* before an irreversible or outward-facing step — a publish, an upload, a send —
  where the checks earn their cost whatever they cost;
* both, with a cheaper selection at the first point than the second.

So the surface is one function, [`validate()`](_autosummary/nw.validation.html.md#nw.validation.validate), and callers place it. Nothing
in nw calls it for you; a gate you did not ask for is a gate that fires at the
wrong moment.

**Declaring a check**:

```default
from nw.validation import Check, checks

@checks.register_decorator("video.has_both_streams")
def _has_both_streams():
    return Check(
        name="video.has_both_streams",
        summary="the file actually contains a video and an audio stream",
        run=lambda target, ctx: (...),
        example_requests=("is the video ok", "did the render work"),
    )
```

`example_requests` is not decoration. A menu of forty checks is unusable by a
human and unselectable by a model; the phrases a person actually says are what
lets [`suggest()`](_autosummary/nw.validation.html.md#nw.validation.suggest) turn “make sure the captions look right” into a selection,
which is how this reaches an MCP tool surface without a forty-item enum.

### Examples

```pycon
>>> report = validate("some.mp4", checks=())   # nothing selected, nothing run
>>> report.ok, list(report.findings)
(True, [])
```

### Module Attributes

| [`checks`](_autosummary/nw.validation.html.md#nw.validation.checks)      | The menu.     |
|--------------------------------------------------------------|---------------|
| [`CHEAP_COSTS`](_autosummary/nw.validation.html.md#nw.validation.CHEAP_COSTS) | never `paid`. |

### Functions

| [`register_check`](_autosummary/nw.validation.html.md#nw.validation.register_check)([check])                          | Add a check to the menu, as a call or as a decorator.                                                                                                                                                                                                                                                           |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`resolve_checks`](_autosummary/nw.validation.html.md#nw.validation.resolve_checks)(selection)                        | Selection plus everything it requires, with names resolved to Checks.                                                                                                                                                                                                                                           |
| [`plan_checks`](_autosummary/nw.validation.html.md#nw.validation.plan_checks)(selection)                           | Order the selection into waves that may each run concurrently.                                                                                                                                                                                                                                                  |
| [`validate`](_autosummary/nw.validation.html.md#nw.validation.validate)(target, \*[, checks, max_workers, ...]) | Run `checks` against `target` and report.                                                                                                                                                                                                                                                                       |
| [`suggest`](_autosummary/nw.validation.html.md#nw.validation.suggest)(request, \*[, include_paid])             | Checks whose `example_requests` look like what the user just asked for.                                                                                                                                                                                                                                         |
| [`menu`](_autosummary/nw.validation.html.md#nw.validation.menu)(\*[, cost])                                 | Every registered check, name-ordered — what a user chooses from.                                                                                                                                                                                                                                                |
| [`package_profiles`](_autosummary/nw.validation.html.md#nw.validation.package_profiles)()                               | The profiles derived from the menu, never written by hand: `cheap` is every check whose cost is in [`CHEAP_COSTS`](_autosummary/nw.validation.html.md#nw.validation.CHEAP_COSTS) (so never a `paid` one).                                                                                                                        |
| [`expand_selection`](_autosummary/nw.validation.html.md#nw.validation.expand_selection)(names[, profiles])              | `names` (checks or profiles) as check names, profiles expanded, each once, in order.                                                                                                                                                                                                                            |
| [`select`](_autosummary/nw.validation.html.md#nw.validation.select)(placement, \*[, checks, settings, ...])   | The check names that run at `placement`, profiles expanded; `()`: none.                                                                                                                                                                                                                                         |
| [`checked_settings`](_autosummary/nw.validation.html.md#nw.validation.checked_settings)(raw, \*[, placements])          | `raw` (anything [`select()`](_autosummary/nw.validation.html.md#nw.validation.select) takes) as a [`ValidationSettings`](_autosummary/nw.validation.html.md#nw.validation.ValidationSettings) whose every name is a check or a profile, no profile named like a check (it would silently win), and every placement one of `placements`, when given. |
| [`menu_rows`](_autosummary/nw.validation.html.md#nw.validation.menu_rows)()                                      | The menu as rows a model reads, derived from the registry: each check's `name`, `summary`, `cost` (a `paid` one runs only when named), `example_requests` and `requires`; then each package profile as a row with its `profile` list.                                                                           |
| [`unreachable_row`](_autosummary/nw.validation.html.md#nw.validation.unreachable_row)(target, names, why)              | The row ([`ValidationReport.row()`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport.row)'s shape) for a target nothing could look at (its bytes could not be reached): every selected check `could_not_run`, never a pass and never a fail.                                                                             |
| [`veto_message`](_autosummary/nw.validation.html.md#nw.validation.veto_message)(rows, \*[, where])                  | A gate's refusal for report rows ([`ValidationReport.row()`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport.row), [`unreachable_row()`](_autosummary/nw.validation.html.md#nw.validation.unreachable_row)), or `None` when every row is ok.                                                                                                 |
| [`env_var`](_autosummary/nw.validation.html.md#nw.validation.env_var)(placement, \*[, env_prefix])             | The environment variable that selects checks for `placement`: the prefix, then the placement upper-cased with anything a shell cannot name made `_`.                                                                                                                                                            |

### Classes

| [`Finding`](_autosummary/nw.validation.html.md#nw.validation.Finding)(check, severity, message[, where, ...])   | One thing a check noticed.                                                             |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------|
| [`CheckResult`](_autosummary/nw.validation.html.md#nw.validation.CheckResult)(name[, findings, skipped, ...])       | What one check produced, including the case where it could not run.                    |
| [`ValidationReport`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport)(target[, results, elapsed_s])    | Everything a [`validate()`](_autosummary/nw.validation.html.md#nw.validation.validate) run produced. |
| [`Check`](_autosummary/nw.validation.html.md#nw.validation.Check)(name, summary, run[, requires, ...])        | One validation, and everything a scheduler and a menu need to know.                    |
| [`ValidationSettings`](_autosummary/nw.validation.html.md#nw.validation.ValidationSettings)(\*[, profiles, placements])    | What a host persists: named profiles, and which names each placement runs.             |

### Exceptions

| [`ValidationError`](_autosummary/nw.validation.html.md#nw.validation.ValidationError)(report)   | Raised by [`ValidationReport.raise_if_failed()`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport.raise_if_failed).   |
|----------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------|

### nw.validation.CHEAP_COSTS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('free', 'cheap')*

never `paid`.

* **Type:**
  The cost classes the package profile `cheap` draws from

### *class* nw.validation.Check(name, summary, run, requires=(), parallel_safe=True, cost='cheap', example_requests=(), requires_binaries=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One validation, and everything a scheduler and a menu need to know.

#### name

dotted and stable — it is what a user selects and what a
`requires` refers to.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### summary

one line, for the menu.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### run

`(target, context) -> findings`. May also return a
`(findings, produced)` pair when other checks depend on it.

* **Type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any), [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`Finding`](_autosummary/nw.validation.html.md#nw.validation.Finding)]]

#### requires

names of checks that must run first, whose `produced`
values arrive in `context`. Cycles raise at plan time.

* **Type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

#### parallel_safe

whether it may run alongside its independent peers.
`False` for anything that is not thread-safe or that saturates
the machine on its own (a full decode).

* **Type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### cost

rough wall-clock class — `"free"` (no subprocess),
`"cheap"` (seconds), `"dear"` (a full pass over the media), or
`"paid"` (spends money, e.g. a hosted OCR or transcription).
`"paid"` is never selected by [`suggest()`](_autosummary/nw.validation.html.md#nw.validation.suggest); it must be asked
for by name.

* **Type:**
  [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'free'`, `'cheap'`, `'dear'`, `'paid'`]

#### example_requests

things a person actually says that mean they want
this check. What lets a menu of forty be navigated, and what an
MCP surface matches against instead of exposing an enum.

* **Type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

#### requires_binaries

external programs it shells out to. A missing one
makes the check *skip with a reason*, never silently pass.

* **Type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### *class* nw.validation.CheckResult(name, findings=(), skipped='', error='', elapsed_s=0.0, produced=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What one check produced, including the case where it could not run.

`skipped` and `error` are kept distinct from “found nothing”, because
conflating them is how a validation suite comes to report all-clear on a
machine where half of it never ran. A missing binary is not a pass.

#### *property* ok *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Ran, and found nothing at or above `FAILING_SEVERITY`.

### *class* nw.validation.Finding(check, severity, message, where='', remedy=None, evidence=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One thing a check noticed.

A finding is never a bare boolean. Whoever reads it — a human deciding
whether to publish, or a model deciding what to fix — needs to know *where*
in the work it is and *what* would make it go away, and a check that cannot
say those two things has not finished its job.

#### check

the name of the check that produced it.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### severity

`"info"`, `"warn"` or `"error"`; only `"error"`
makes a report not `ok`.

* **Type:**
  [`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'info'`, `'warn'`, `'error'`]

#### message

what is wrong, in one sentence a human can act on.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### where

where in the work — a timestamp, a frame index, a shot id, a
path. Free-form because the checks are, but never empty for
anything above `"info"`.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### remedy

what would fix it, when the check knows. `None` when it
honestly does not.

* **Type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### evidence

anything a reader would want to look at — an extracted
frame’s path, the numbers behind the verdict.

* **Type:**
  [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### *exception* nw.validation.ValidationError(report)

Bases: [`AssertionError`](https://docs.python.org/3/builtins/exceptions.html#AssertionError)

Raised by [`ValidationReport.raise_if_failed()`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport.raise_if_failed).

### *class* nw.validation.ValidationReport(target, results=(), elapsed_s=0.0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Everything a [`validate()`](_autosummary/nw.validation.html.md#nw.validation.validate) run produced.

#### target

what was validated.

* **Type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

#### results

one per check that was selected, in the order they were run.

* **Type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`CheckResult`](_autosummary/nw.validation.html.md#nw.validation.CheckResult), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

#### elapsed_s

wall-clock for the whole run.

* **Type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

#### *property* clean *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

No failing finding and no error among what ran; skips are ignored.

#### *property* complete *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Every selected check actually ran (none skipped, none errored).

#### *property* ok *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Every selected check ran and found nothing failing.

A check that was skipped (a missing binary) or that raised is not a
pass, so a gate on this gets the conservative answer. Use
[`clean`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport.clean) for “no failures among the checks that ran”.

#### raise_if_failed()

Return self, or raise [`ValidationError`](_autosummary/nw.validation.html.md#nw.validation.ValidationError) — for a hard gate.

* **Return type:**
  [`ValidationReport`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport)

#### row(target=None)

This report as one row a host shows or gates on (nw#285): `ok` only
when every check RAN and passed; `failed`, and apart from it the two
ways not to run, which say nothing about the media: `could_not_run`
(skipped: a missing binary, an unreadable file) and `errored` (the
check raised); `reasons` for each, `remedies` from the failed
checks’ findings, and the [`summary()`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport.summary). `target` names it (default:
the report’s own target).

```pycon
>>> ValidationReport("a.mp4", (CheckResult("x", skipped="no ffprobe"),)).row()["could_not_run"]
['x']
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### summary()

A few lines a human can read without unpacking the object.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### *class* nw.validation.ValidationSettings(\*, profiles=<factory>, placements=<factory>)

Bases: `BaseModel`

What a host persists: named profiles, and which names each placement runs.

`profiles` maps a name to a list of check names; `placements` maps a
placement (the host’s string) to names, each a profile or a check. Empty,
the default: nothing runs anywhere (validation is never implicit).

```pycon
>>> ValidationSettings(placements={"before_publish": ["cheap"]}).placements
{'before_publish': ('cheap',)}
```

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid', 'frozen': True}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### nw.validation.checked_settings(raw, `*`, placements=None)

`raw` (anything [`select()`](_autosummary/nw.validation.html.md#nw.validation.select) takes) as a [`ValidationSettings`](_autosummary/nw.validation.html.md#nw.validation.ValidationSettings)
whose every name is a check or a profile, no profile named like a check (it
would silently win), and every placement one of `placements`, when given.
Raises a plain `ValueError` with a readable message otherwise, on write
rather than at the next run.

* **Return type:**
  [`ValidationSettings`](_autosummary/nw.validation.html.md#nw.validation.ValidationSettings)

### nw.validation.checks *: Registry* *= <Registry nw.validation.checks>*

The menu. `on_conflict="error"` so a plugin that shadows a built-in fails
loudly rather than quietly changing what “validated” means.

### nw.validation.env_var(placement, `*`, env_prefix='NW_VALIDATE_')

The environment variable that selects checks for `placement`: the
prefix, then the placement upper-cased with anything a shell cannot name
made `_`.

```pycon
>>> env_var("before-publish")
'NW_VALIDATE_BEFORE_PUBLISH'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### nw.validation.expand_selection(names, profiles=None)

`names` (checks or profiles) as check names, profiles expanded, each once,
in order. Raises `ValueError` for a name that is neither: a typo must not
quietly validate nothing.

```pycon
>>> expand_selection([], {})
()
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.validation.menu(`*`, cost=None)

Every registered check, name-ordered — what a user chooses from.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Check`](_autosummary/nw.validation.html.md#nw.validation.Check), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.validation.menu_rows()

The menu as rows a model reads, derived from the registry: each check’s
`name`, `summary`, `cost` (a `paid` one runs only when named),
`example_requests` and `requires`; then each package profile as a row
with its `profile` list.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### nw.validation.package_profiles()

The profiles derived from the menu, never written by hand: `cheap` is
every check whose cost is in [`CHEAP_COSTS`](_autosummary/nw.validation.html.md#nw.validation.CHEAP_COSTS) (so never a `paid` one).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]]

### nw.validation.plan_checks(selection)

Order the selection into waves that may each run concurrently.

Every check in a wave has all its requirements satisfied by earlier waves,
so the waves are the schedule: run each in turn, in parallel within it.
A check that is not `parallel_safe` gets a wave to itself.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – on a dependency cycle, or a requirement that is not
      registered — both at plan time, before anything has been spent.
* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Check`](_autosummary/nw.validation.html.md#nw.validation.Check), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)], [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### Examples

```pycon
>>> plan_checks(())
()
```

### nw.validation.register_check(check=None, \*\*kwargs)

Add a check to the menu, as a call or as a decorator.

As a call:

```default
register_check(Check(name="video.duration", summary="...", run=...))
```

As a decorator on the run function, with the rest as keywords:

```default
@register_check(name="video.duration", summary="...", cost="cheap")
def _duration(target, ctx): ...
```

### nw.validation.resolve_checks(selection)

Selection plus everything it requires, with names resolved to Checks.

A user picks what they care about; what those checks *need* is not their
problem. Raises `KeyError` for an unknown name — a silently dropped check
is the failure this whole module exists to prevent.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Check`](_autosummary/nw.validation.html.md#nw.validation.Check), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.validation.select(placement, `*`, checks=None, settings=None, environ=None, env_prefix='NW_VALIDATE_', placements=None)

The check names that run at `placement`, profiles expanded; `()`: none.

First match wins: an explicit `checks=` (a name or names; `[]` selects
nothing); the environment variable [`env_var()`](_autosummary/nw.validation.html.md#nw.validation.env_var) names, when it holds at
least one name (a blank or comma-only value counts as unset); the
`settings`’ placement (a [`ValidationSettings`](_autosummary/nw.validation.html.md#nw.validation.ValidationSettings), its dict, or a
host’s own settings object); nothing. Never implicit. Only the chosen names
are checked, so a stale name saved for another placement, or overridden
here, does not stop this one; [`checked_settings()`](_autosummary/nw.validation.html.md#nw.validation.checked_settings) checks the whole
object on write. `placements`, when given, are the host’s known
placements, and another one raises `ValueError`; so does an unknown name.

```pycon
>>> select("before_publish", environ={})
()
>>> select("before_publish", environ={}, placements=["before_present"])
Traceback (most recent call last):
...
ValueError: unknown placement 'before_publish'; known: ['before_present']
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.validation.suggest(request, `*`, include_paid=False)

Checks whose `example_requests` look like what the user just asked for.

Deliberately crude — a word-overlap score, not a model call — because this
runs on every request and its job is to narrow forty items to a handful
that a human or a model then confirms. `"paid"` checks are never
suggested: money is asked for by name.

### Examples

```pycon
>>> suggest("")
()
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Check`](_autosummary/nw.validation.html.md#nw.validation.Check), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.validation.unreachable_row(target, names, why)

The row ([`ValidationReport.row()`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport.row)’s shape) for a target nothing could
look at (its bytes could not be reached): every selected check
`could_not_run`, never a pass and never a fail.

```pycon
>>> unreachable_row("clip.mp4", ["video.duration"], "not fetched")["ok"]
False
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.validation.validate(target, `*`, checks=(), max_workers=4, on_error='report')

Run `checks` against `target` and report.

* **Parameters:**
  * **target** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – whatever the checks understand — a path to a rendered file, a
    `Project`, a `(video, annotations)` pair. This module does not
    care; it is the checks that agree with their caller.
  * **checks** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Check`](_autosummary/nw.validation.html.md#nw.validation.Check)]) – names or [`Check`](_autosummary/nw.validation.html.md#nw.validation.Check) objects. Requirements are pulled in
    automatically. Empty means empty: validation is placed, never
    assumed.
  * **max_workers** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – concurrency within a wave.
  * **on_error** ([`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'report'`, `'raise'`]) – `"report"` records a raising check as an errored
    [`CheckResult`](_autosummary/nw.validation.html.md#nw.validation.CheckResult) and carries on, so one broken plugin cannot
    hide the findings of the other nine. `"raise"` is for developing
    a check.
* **Return type:**
  [`ValidationReport`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport)
* **Returns:**
  A [`ValidationReport`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport). Note that `report.ok` is `False` when
  a check *errored*, not only when one failed: a suite that could not run
  has not said the work is good.

### Examples

```pycon
>>> validate("x.mp4").ok
True
```

### nw.validation.veto_message(rows, `*`, where='validation')

A gate’s refusal for report rows ([`ValidationReport.row()`](_autosummary/nw.validation.html.md#nw.validation.ValidationReport.row),
[`unreachable_row()`](_autosummary/nw.validation.html.md#nw.validation.unreachable_row)), or `None` when every row is ok. Names each
check that failed, errored or could not run, on which target, and what to
do: a failed check, its own remedy (or re-render, or drop the check); one
that errored or could not run, fix it or drop it, since neither is a pass.

```pycon
>>> veto_message([unreachable_row("a.mp4", ["video.duration"], "no bytes")])
'validation: video.duration could not run on a.mp4 (no bytes): fix that, or drop the check; it is not a pass'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/nw.workflow.html.md

# nw.workflow

Workflow: prepare → plan → execute, for a **video shot**.

**Scope — read this before extending anything here.** This module and
[`nw.renderers`](_autosummary/nw.renderers.html.md#module-nw.renderers) are the *shot* render unit: they bake in
[`nw.schema.ShotSpec`](_autosummary/nw.schema.html.md#nw.schema.ShotSpec), an open-string `render_strategy`, and an
`output.mp4`. They are **not** the render-kind-agnostic engine, and they are
**not** the place to add a new render *kind*. That engine is
[`nw.transforms`](_autosummary/nw.transforms.html.md#nw.transforms), whose `plan`/`execute` split is the same shape over
arbitrary annotation kinds — it is what reelee’s production video path and
braidio’s audio-weave path both ride.

\*\*This is a layer *under* that engine, not a path parallel to it — and it is
not dead code.\*\* The engine’s shot arrow is built on top of this module:
`nw/transforms/_adapters/render_strategy.py`, which publishes every
`shot_to_render_result.fal.<strategy>` Transform, calls [`prepare_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.prepare_shot)
in both its `plan` (`upload=params.upload`) and its `execute`
(`upload=False`); and [`plan_render_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.plan_render_shot) / [`execute_render()`](_autosummary/nw.workflow.html.md#nw.workflow.execute_render) both
call [`nw.renderers.get_strategy()`](_autosummary/nw.renderers.html.md#nw.renderers.get_strategy). So a “cleanup” here — dropping
[`prepare_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.prepare_shot)’s `upload=` keyword, deleting this module as unused —
silently breaks the Transform path that the docs hold up as the correct one.

What is true, and narrower than “legacy” sounds, is a statement about \*entry
points\*: measured 2026-08-27, [`prepare_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.prepare_shot), [`plan_render_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.plan_render_shot),
[`execute_render()`](_autosummary/nw.workflow.html.md#nw.workflow.execute_render) and [`nw.renderers.get_strategy()`](_autosummary/nw.renderers.html.md#nw.renderers.get_strategy) have **zero** call
sites outside nw (muvid has its own `muvid.schema.ShotSpec` and its own
ffmpeg strategies). Nothing downstream drives these functions *directly* today,
and new callers should go through the Transform registry instead — but inside
nw they are load-bearing. See `misc/docs/Rendering Provenance and Partial
Re-render.md` and nw#9.

The render pipeline has three phases, each cleanly separable:

1. **Prepare** ([`prepare_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.prepare_shot)) — *local* work: extract the audio slice
   for the shot, find character/environment anchor images, gather lyric lines,
   build the storyboard prompt. No fal calls. Output: [`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation),
   a typed bundle of local file paths and prose.
2. **Plan** ([`plan_render_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.plan_render_shot)) — *pure-data* work: given a
   [`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation), build a `falaw.Plan` of the fal calls
   > that will produce the shot. Returns the Plan + the list of artifacts
   > that haven’t been generated yet (e.g. uploads needed first). Still no
   > fal calls.
3. **Execute** ([`execute_render()`](_autosummary/nw.workflow.html.md#nw.workflow.execute_render)) — the *only* phase with fal contact.
   Uploads local files, drives the Plan, downloads outputs, trims/pads to
   the shot’s exact duration. Returns the final mp4 path.

This split is what enables:

- A budget gate that’s honest (cost is computed at plan time).
- Tests that exercise plan construction without a fal account.
- A UI that says “you’re about to spend $4.12, click confirm” before the
  network goes near a credit card.
- The “render then kill once audio.wav exists” hack from interface_design_plan
  (item #6) becomes one call: `prepare_shot(project, shot_id)`.

### Functions

| [`execute_render`](_autosummary/nw.workflow.html.md#nw.workflow.execute_render)(prep, plan, \*[, on_event, ...])   | Execute a Plan, materialize the result as `shot_dir/output.mp4`.   |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------|
| [`plan_render_shot`](_autosummary/nw.workflow.html.md#nw.workflow.plan_render_shot)(prep, \*[, quality, ...])        | Build a `falaw.Plan` for rendering a prepared shot.                |
| [`prepare_shot`](_autosummary/nw.workflow.html.md#nw.workflow.prepare_shot)(project, shot_id, \*[, upload])      | Resolve all local inputs for rendering a shot.                     |

### Classes

| [`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation)(project_root, shot, ...[, ...])   | Local-only inputs for rendering a single shot.   |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------|

### *class* nw.workflow.ShotPreparation(project_root, shot, shot_dir, audio_slice_path, audio_slice_url='', character_anchor_paths=dict(), character_anchor_urls=dict(), environment_anchor_path=None, environment_anchor_url='', lyric_lines=list(), storyboard_prompt='', global_style='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Local-only inputs for rendering a single shot.

Building a ShotPreparation is a pure-filesystem operation: no fal calls
that bill, no network beyond fal-storage uploads (which are free). The
upload step happens here so the resulting URLs are stable and the cache
key derived from them is honest.

Multiple downstream consumers (the planner, an inspection report, a UI
preview) can read this without re-doing the audio extraction.

#### audio_slice_path *: [Path](https://docs.python.org/3/library/pathlib.html#pathlib.Path)*

Local path to the song’s audio over [shot.start_s, shot.end_s].

#### audio_slice_url *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

fal-storage URL of the audio slice (set by [`prepare_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.prepare_shot) when
a fal API key is available; empty otherwise — strategies that need URLs
will raise descriptively).

#### character_anchor_paths *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Path](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]*

Per-character path to the curated anchor image.

#### character_anchor_urls *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Per-character fal-storage URL of the anchor image.

#### environment_anchor_path *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[Path](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]*

Path to the environment establishing image, or None.

#### environment_anchor_url *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

fal-storage URL of the environment image; empty if no env image.

#### lyric_lines *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[dict](https://docs.python.org/3/builtins/stdtypes.html#dict)]*

List of `{"text", "start_s", "end_s", "line_index", "section"}` dicts.

#### storyboard_prompt *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

shot description + framing + camera + characters +
environment + style + lyric lines (when present).

* **Type:**
  Full prose prompt

### nw.workflow.execute_render(prep, plan, `*`, on_event=None, use_cache=True, project=None)

Execute a Plan, materialize the result as `shot_dir/output.mp4`.

Refuses to execute a plan-only Plan (one whose arguments still contain
`<plan-only:...>` placeholders) — those exist so the planner can show
cost without any uploads. For the real run, call [`prepare_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.prepare_shot) with
`upload=True` and [`plan_render_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.plan_render_shot) again.

* **Parameters:**
  * **prep** ([`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation)) – The [`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation) the Plan was built for.
  * **plan** (`Plan`) – A `falaw.Plan` (typically from [`plan_render_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.plan_render_shot)).
  * **on_event** – Optional event subscriber forwarded to the falaw call layer.
  * **use_cache** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default), routes via `cached_call_fal` so
    cache hits skip the network.
  * **project** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Project`](_autosummary/nw.project.html.md#nw.project.Project)]) – Optional `Project`. When given, a render-decision
    annotation is appended to the project graph after execution
    with `was_derived_from = (shot_annotation_id,)`, so reelee’s
    freshness queries (`descendants_of` / `stale_after`) walk
    from the shot to its render output.
* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)
* **Returns:**
  Path to `shot_dir/output.mp4` (trimmed/padded to `prep.duration_s`).

### nw.workflow.plan_render_shot(prep, `*`, quality='balanced', model_overrides=None)

Build a `falaw.Plan` for rendering a prepared shot.

Dispatches on `prep.shot.render_strategy` via [`nw.renderers`](_autosummary/nw.renderers.html.md#module-nw.renderers).

* **Parameters:**
  * **prep** ([`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation)) – A [`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation) from [`prepare_shot()`](_autosummary/nw.workflow.html.md#nw.workflow.prepare_shot).
  * **quality** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Default quality tier passed to the strategy.
  * **model_overrides** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Optional mapping of strategy-step → model_id, e.g.
    `{"avatar": "fal-ai/bytedance/omnihuman/v1.5"}` to bypass the
    default avatar model. The keys understood by each strategy are
    documented on the strategy itself.
* **Return type:**
  `Plan`
* **Returns:**
  A `falaw.Plan`. Caller can inspect `plan.total_cost_usd` and
  decide whether to run it with [`execute_render()`](_autosummary/nw.workflow.html.md#nw.workflow.execute_render), which refuses a plan
  that lacks the links of an `upload=False` preparation.

### nw.workflow.prepare_shot(project, shot_id, `*`, upload=True)

Resolve all local inputs for rendering a shot.

No billable fal calls. When `upload=True` (the default), local files
are uploaded to fal-storage so the planner can build a Plan with stable
URLs (uploads are free; the cache key derived from those URLs is honest).
When `upload=False` (e.g. for tests or dry-run reporting), the URL
fields are left empty.

Idempotent in spirit but not byte-stable: fal-storage URLs include
expiring signatures, so two `prepare_shot` calls on the same project
produce different URLs. The local file paths are byte-stable.

* **Parameters:**
  * **project** ([`Project`](_autosummary/nw.project.html.md#nw.project.Project)) – An [`nw.Project`](_autosummary/nw.html.md#nw.Project) instance.
  * **shot_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The shot’s id, as in `project.read_spec().shots[*].id`.
  * **upload** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default), upload local files to fal-storage and
    populate the `*_url` fields. When False, only the local paths
    are populated.
* **Return type:**
  [`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation)
* **Returns:**
  A [`ShotPreparation`](_autosummary/nw.workflow.html.md#nw.workflow.ShotPreparation) with local paths (and URLs if `upload`)
  ready to plan.


# ai-agents.html.md

# For AI agents

`nw` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `nw`

Use nw (Narrative Workflow), the orchestration substrate of the audiovisual (av) production stack: a project is a folder, a genre specializes it, and work runs prepare → plan → execute behind a cost gate, with a provenance graph that says what is stale. Use when operating on an AV project folder, a “narrative workflow”, a genre or template (music video, commentary weave, slideshow), a Transform, a falaw Plan or its cost quote, “which shots need re-rendering”, “what is stale”, “render this project”, freshness, project storage, or validating finished AV work. Python: `import nw`.

```bash
gh skill install reeleehq/nw nw --agent claude-code
```

Source: [`nw/data/skills/nw`](https://github.com/reeleehq/nw/tree/HEAD/nw/data/skills/nw) (bundled with the pip package).

The bundled skills are also on disk after `pip install nw`, under the package’s `data/skills/` directory; link them into an agent without network access with `skill link-skills <that directory>`.

## Instruction files

Files agents read before working in this repository.

- [`CLAUDE.md`](https://github.com/reeleehq/nw/tree/HEAD/CLAUDE.md): read by Claude Code

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://reeleehq.github.io/nw/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`nw.md`](https://reeleehq.github.io/nw/nw.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://reeleehq.github.io/nw/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)


# about-this-build.html.md

# About this build

This documentation was built on **2026-12-23 14:57 UTC** from commit a98700c on branch main, for **nw 0.0.182** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | a98700c4ae2d21564adf5dd78f68c39fda50c087 |
| Branch              | main                                     |
| Tags at this commit | 0.0.182                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/nw           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/nw                                                                   |
| Run          | 51361454884                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 22af2c5ba7a0cfb1fc72918b5a5a6b610bde6ae3 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                             |
|---------------|-----------------------------|
| theme         | auto (Sphinx theme shibuya) |
| accent        | #26691b                     |
| api_generator | autosummary                 |
| ignore        | tests/, scrap/, examples/   |
| agent_outputs | true                        |
| aggregates    | md                          |
| ai_artifacts  | true                        |

## Package on PyPI

Latest release: 0.0.182, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/nw && cd nw
git checkout a98700c4ae2d21564adf5dd78f68c39fda50c087
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).


