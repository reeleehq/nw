# nw — agent entry point

`nw` (Narrative Workflow) is the **orchestration substrate** of the `av` (formerly `video_gen`)
stack: the layer where lacing's annotation graph meets falaw's costed
execution. reelee, muvid, and braidio build audiovisual production apps on
it. Layering: `lacing → nw → falaw.Plan → backends` — nothing above
`falaw.Plan` may know which backend runs.

## The five surfaces (each module's docstring is the spec)

- **Transforms** (`nw/transforms/`) — the swappable, costed
  "A-annotation → B-annotation" step. Contract: `name` (registry key, denotes
  the *capability*), `input_kinds`/`output_kind` (body-schema URIs;
  registration refuses an empty `output_kind`), `is_batch`, `params_model`,
  and `impl_version` — a **lock, not a receipt**: "same interface, changed
  behaviour" bumps it *without renaming*, it enters provenance
  (`transform:<name>@<impl_version>`) and salts the falaw cache key
  (`stamp_transform_identity`; omit-if-default, so keys only change on a
  real bump). A Transform overriding `execute` must stamp itself.
  `transform_catalog()` is the JSON-able capability surface for agent/MCP
  builders. Fan-out (nw#26, `nw/transforms/fanout.py` — its docstring is the
  spec): PDG-shaped `WorkItem`s whose `mapping_key` must be deterministic AND
  semantic (bare integers and UUIDs are *refused at validation*), instance
  ids a pure function of `(transform_name, mapping_key)` (UUIDv5 — async-safe,
  stable under insertion), `generate_when: static|dynamic` on the declaration
  (default `dynamic`: fail expensive-looking; it is what lets a cost gate tell
  a real pre-quote from an honest unknown), per-unit isolation in
  `fan_out_execute` on top of falaw's per-call isolation, and work items in
  the **run record** (`FanOutResult.to_record()`), never the graph document —
  except *why* a unit's output was never produced (nw#44,
  `annot://schema/unproduced-output/v1`, keyed by `unit.instance_id`).
  **Secrets** (`nw/secrets.py`, braidio#58): a caller's bring-your-own key
  reaches `execute(..., secrets=)` as an `nw.Secrets` (a read-only
  `{provider: key}` mapping that redacts its `repr`, refuses pickling and is
  not JSON-serializable), passed accepts-it-or-not by `fan_out_execute` and
  `jobs.enqueue` — the same seam as `on_failure` / `unit_instance_id` — and
  **also bound ambiently** around every unit / worker call, so a `"fal"`
  secret is the fal credential even for an override that predates the seam.
  It is never persisted anywhere; `tests/test_execution_secrets.py` greps
  every store, record and log for a sentinel, and pins that every registered
  Transform's `execute` declares the keyword. Free text nw persists that it
  did not author (a unit's failure `reason`, a job's error) is run through
  `nw.redact` first, because a provider can echo the key in an auth error.
  `BaseTransform.execute` binds a `"fal"` secret as the fal credential for
  the call; an app owns its own provider names (`"elevenlabs"` is braidio's).
- **Freshness** (`nw/freshness.py`) — verifying-trace rebuild analysis with
  early cutoff (Salsa-style backdating). `stale_verdicts`/`stale_after`
  answer "what did *this* change invalidate"; `stale_verdicts_all`/`all_stale`
  answer "what is stale *right now*"; `own_inputs_current(project, ids)` answers
  one step only, "has anything this row was made from changed", for a caller
  that left a stale row as it is and must not remake all below it. Invariants: unverifiable means stale;
  parentless annotations are never stale; the module docstring states the
  exact rule and the four cases it deliberately does not catch.
  `fresh_equivalents(project, anns)` (nw#203) is the write-side question:
  the stored node each new annotation would only duplicate (same tier,
  schema, reference, producer `transform:<name>@<impl_version>`,
  *annotation* parents, JSON-equal body, **verified fresh** — equal parent
  ids are not enough, braidio#51); at most one walk per call, none without a
  candidate. `fan_out_execute` opens a `freshness_pass()`, so one walk
  serves every unit until a unit writes; the held walk is dropped at nw's
  write choke points (graph write-opens, `remove_annotations_with_traces`,
  `rewrite_values`), never by callers (nw#209). `nw.fresh_ids(project)` is the public read of that held walk (taking it when none is held; one walk per call outside a pass), and `nw.freshness.walk_count()` the supported counter for a host's one-walk guard (nw#222). A Transform declaring
  `reuse_fresh_outputs = True` (opt-in; `narration_to_sound_design.foley`
  does) has `BaseTransform.execute` return that node instead of writing a
  duplicate (still retiring the unproduced record its success settles), so
  `result.annotations[i].id` may differ from the skeleton's — a caller that
  deletes, re-ids or counts returned rows reads `result.written` (and
  `result.reused_ids`, nw#215), never skeleton ids.
- **Graph** (`nw/graph.py`) — `ProjectGraph` over lacing stores.
  `add_annotation` is **the single choke point every derived annotation
  passes through** and records the verifying trace at persist time; bypass
  it (raw `store.add`) and freshness classifies the result stale-forever.
  Deletion routes collect the annotation's traces; `collect_orphan_traces`
  is the GC backstop.
- **Pricing** (`nw/pricing.py`) — the one place a *persisted* cost figure is
  turned back into a current one. A stored `total_cost_usd` is an as-of fact;
  falaw's tables move, so reporting one as current under-quotes the run.
  `current_quote(plan)` / `quote_render_decision(payload)` return a
  `PlanQuote` (`total_usd`, `status`, `as_of_total_usd`); `None` means
  unknown, never free, and a call with no `falaw.CostBasis` is exactly that.
  Repricing is descriptive: `cost_basis` never enters `plan_hash` or the
  per-call cache key, so job idempotency is unmoved (nw#74). Money already
  *spent* (`Project.total_spend_usd`) is deliberately not re-quoted.
- **Genres & jobs** (`nw/genres.py`, `nw/jobs.py`) — the genre/template
  registry (`genre_catalog()`, resolved envelopes persisted on the project)
  and durable async jobs (idempotency by `falaw.plan_hash`; a run's end announced at least once to `nw.jobs.register_terminal_hook` hooks, nw#151 (a *cancelled* run is announced while its worker may still run: its announced cost is a floor, so read the job, never the announcement, to record or bill it, nw#268); store writes are
  atomic via temp-file + `os.replace`). **Placement** (nw#84): a
  `GenreProjectFactory` takes `projects_dir` — *a factory places a project
  where its caller asks; it does not own the location* — so a host that will
  **serve** a guest genre's project (reelee serving braidio's
  `commentary_weave`) puts it where its own resolver looks, instead of under
  the guest app's data home where nothing of the host's can address it.
  `None` = the app's own workspace, so every pre-existing caller and factory
  is unchanged; a pre-placement factory handed one is **refused** (ask
  `can_place_genre_project` first — the probe binds the whole call, because a
  positional-only `projects_dir` is a name in `parameters` that cannot be
  passed). One that accepts and ignores it is caught by an outcome check on
  the created root — **acceptance is not the guarantee, the outcome is** — and
  an outcome nw cannot verify is a failure, never a pass. The check is
  `got == projects_dir/<project_id>`, whole path and basename, because the
  host gets no root back and addresses the project by exactly that path, and
  because the realistic misplacement is the same tail under a different data
  root. The rollback is **bounded by the placement**: that branch is the one
  where nw has decided it does not know what the factory did, so recursively
  deleting the root it was handed — inside the *host's* tree — would turn a
  guest's off-by-one into the loss of a whole per-caller projects directory.

**Storage** (`nw/storage.py`, nw#101) — *where a project's state lives* is one strategy, `ProjectStorage`: its JSON `docs` mapping, its graph store (`open_graph` / `open_graph_readonly`, the latter never writes and raises `FileNotFoundError` when there is no graph) and every annotation scope (`open_stores`). `FolderStorage` is the default and is exactly the historical layout (`project.json` + `project.annot.sqlite` beside it, backend by `nw.graph_backend`, legacy migration on open). `MappingStorage` keeps graph and docs in mappings the **caller** owns (a genre's `dol` stores; `lacing.store.MappingStore` by default), so an app with its own persistence (an's mall) gets nw's graph and freshness with no second copy beside its data. Every surface that takes a project accepts a path **or** a storage (or an `nw.Project`); `as_project_storage` resolves a path through the resolvers genres register with `register_project_storage(name, resolver)` (cheap, never writes, `None` = not mine), falling back to `FolderStorage` — which is how a host that knows only a path reaches a guest genre's graph. Never open a project store by path in new code; go through the storage. A host never names `project.json` either: `nw.is_project(x)` asks (storage-aware, never writes) and `nw.Project.open_or_init(root, *, title=, storage=)` opens or creates, under a cross-process creation lock (nw#217).

**Genre status** (`nw.Project.genre_status()`, nw#133) — the hook a genre overrides to say where a project stands (default `None`); hosts call `nw.genre_status_of(project)`, which returns a checked JSON dict or `None` (raises, NaN, over `max_bytes`, or naming the project root all read as `None`).

**Cheap genre read** (`nw.project_genre(project)`, nw#223) — the `{genre, template, params}` envelope read from a document mirror (`.nw/genre_envelope.json` in `storage.docs`) written by `ProjectGraph.set_genre_envelope`, so a host lister classifies N projects without N graph opens. `Project.resolved_genre()` stays authoritative and keeps the mirror in step (backfills it for older projects, drops it when the graph has none); `rewrite_values` updates it too.

**Plugin compatibility** (`nw/compat.py`, nw#164) — a plugin built against a newer nw calls `nw.require_fields(cls, fields, *, remedy=)` before it registers anything: it raises `nw.NwTooOldError` (an `ImportError`) naming nw, the class, each keyword the installed nw lacks and the remedy, instead of a bare `TypeError`. It asks the class's signature, never a version (an editable checkout's version is stale).

**Rewriting stored values** (`nw/rewrite.py`, nw#132) — `nw.rewrite_values(project, fn, *, marker=None)` changes annotation bodies (`fn(body) -> body`) without making dependents stale: one atomic `store.update` per row, under the project lock, verifying traces re-stamped with the new value digest (an already-stale trace stays stale), and a success-only marker in `storage.docs` (`is_rewritten` / `mark_rewritten` / `unmark_rewritten`; never spell its key). Use it for any vocabulary rename or slug change; never hand-roll remove-then-add. `nw.upgrade_superseded_traces(project)` (same module, lock and marker discipline, nw#226) re-records every trace still on a superseded digest scheme that vouches for its parents' current values, once per project, so a later `Derived`-field fill never reads as an upstream change; a stale trace is never blessed.

**Sound design** (`nw/transforms/sound_design.py`, nw#190) — `narration_to_sound_design.foley`: `(narration-track/v1, sound-design-config/v1) → sound-design/v1` plus an audio artifact; `foley.score` runs in an in-process falaw executor registered for `backend="foley"` (`plan` is one call priced `None`, keyed on the audio's project-relative path and sha256; `BaseTransform.execute` does the rest; the mix is a FLAC blob in falaw's content store), foley is the `nw[sound]` extra, `enabled=False` plans nothing. A host with its own narration schema subclasses and overrides `narration_track(project, narration) -> NarrationTrack` (the seam `plan` calls; nw#221), or, when the narration body alone suffices, the three finer seams its default assembles: `narration_segments` / `narration_audio_path` / `narration_segment_starts`.

**Host media catalog** (`nw/media_catalog.py`, nw#92) — the one writer that makes a genre project's media retrievable from the host (`GET /api/artifacts/{id}/bytes`): blob at `blobs/<sha256>` first, row at `catalog/<sha256>.json` second, id = content hash, hardlinked (a cross-device copy only when paid for), never a `file://` url, refused when the host reads from an object store. The row shape is the host's (`extra="forbid"`), carried as the declared wire contract `CatalogRow` and checked against the host's own model in a subprocess when reelee is importable. braidio and muvid call it; the shared cross-genre store that replaces the per-project `blobs/` is nw#95 (design open).

## Dependencies: a substrate, not an aggregator (nw#96)

Required = what the contract is written in (`lacing`, `falaw`, `pydantic`, `dol`, `xdol`) plus `au`, which backs `nw.jobs` and installs nothing. A dependency only one feature needs is an **extra** named after the feature (`artful` → `nw[storyboard]`); executing plans against fal.ai is `nw[fal]` (→ `falaw[fal]`, which carries `fal-client`), while building and pricing them needs nothing extra, and `import nw` loads neither `fal_client` nor `httpx`, and the feature's module raises an `ImportError` naming it. `import nw` loads the contract only: a feature module whose import is not free goes in `_LAZY_SUBMODULES` / `_LAZY_ATTRS` in `nw/__init__.py`, never in an eager `from . import`. Pinned by `tests/test_import_footprint.py` (the required set is exact). Record: `misc/docs/What nw is — a substrate, not an aggregator.md`.

## Validation (`nw/validation.py`, checks in `nw/checks.py`)

A registry-based menu of checks over *finished* work, with `requires`
dependencies resolved, independent checks run concurrently, and one
`ValidationReport`. Three rules, each of which is the whole point:

- **Placed, never assumed.** Nothing in nw calls `validate()`; `validate(x)`
  with no selection runs nothing. Where a gate belongs — before a human sees a
  result, before a publish, or both — is the caller's judgement about cost and
  consequence, and a gate the substrate places fires at the wrong moment on
  somebody else's budget.
- **Could-not-run is not a pass.** A skipped (missing binary) or raised check
  makes `report.ok` false, and an unknown check name raises rather than being
  dropped.
- **A check declares how it is chosen.** `summary` and `example_requests` are
  required in spirit and the latter is test-enforced for built-ins: they are
  what lets `suggest()` match a request, which is how this reaches MCP as one
  tool instead of a forty-item enum. `cost="paid"` is never suggested.

A check's *code* belongs in the package that owns its knowledge (type → next to
`tituli`, motion → next to `burns`); it registers itself at import. **Ideas** for
new checks accumulate in one place: `validation-idea` issues on this repo
(`gh issue list -R reeleehq/nw --label validation-idea`). Record:
`misc/docs/Validation — the seam, the menu, and where ideas go.md`.

## Invariants that are easy to violate

1. **Plans are pure data.** No network, no billing, in any `plan()`.
2. **Costs: `None` means unknown, never free.** Read
   `ExecutionReport.estimated_spend_usd` (observed), not per-artifact sums.
3. **Cache identity is explicit.** A behaviour change must reach the cache
   key (`impl_version` → `key_extra`), or a stale artifact is served forever.
4. **Provenance edges are load-bearing.** `was_derived_from` is what
   freshness walks; write derived annotations through `ProjectGraph`.
5. **Tests never spend.** The suite is hermetic (falaw.testing transport +
   no-outbound guard); nw has no live-API tests.
6. **A secret is never persisted.** It travels only as the `secrets=` call
   argument (in memory) — never in a node body, provenance, a `Plan`, a cache
   key, `params`, the job index, a run record or a log line. Do not add a
   field for one anywhere a record is built; `nw.Secrets` makes the accident
   raise.

## Where to look

- `README.md` — user-facing tour; genre quickstart; the freshness story.
- Module docstrings are maintained as specs — `freshness.py`'s and
  `transforms/__init__.py`'s are the authoritative statements of their
  contracts.
- `misc/docs/` — design notes (execution semantics, fan-out).
- Issue tracker — issues carry implementation sketches and are kept honest;
  read the issue before re-deriving a design.
