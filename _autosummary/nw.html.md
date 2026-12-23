# nw

nw — Narrative Workflow.

Application-orchestration framework for audiovisual projects. A project is
a folder; a **genre** (music video, explainer, podcast clip, slideshow) is a
reusable specialization on top — the first-class successor to what nw
informally called an “app” (see [`nw.genres`](nw.genres.html.md#nw.genres) and issue #10).

Public surface:

- [`Project`](#nw.Project) — folder facade: read/write spec, character anchors,
  shot upserts, decision log, typed summary, session-resumption brief.
- [`ProjectSummary`](#nw.ProjectSummary) — typed read view of a project.
- [`ResumptionBrief`](#nw.ResumptionBrief) — “where we left off”: decision tail, what the
  last *authored* change reaches downstream, recorded spend, deterministic
  next actions. Its `caveats` field carries what those numbers do *not*
  know.
- [`clone_project()`](#nw.clone_project) — replaces `cp -r` for sibling experiments.
- [`apply_to_projects()`](#nw.apply_to_projects) — replaces shell for-loops across roots.
- Schema types: [`ProjectSpec`](#nw.ProjectSpec), [`SectionSpec`](#nw.SectionSpec), [`ShotSpec`](#nw.ShotSpec),
  [`CharacterRef`](#nw.CharacterRef), [`EnvironmentRef`](#nw.EnvironmentRef), [`SongInfo`](#nw.SongInfo).
- `nw.workflow` — the `prepare` → `plan` → `execute` render split
  (Plan/Execute over rendering; records render-result provenance).
- `nw.renderers` — render strategies.
- `nw.genres` — production genres (the reusable project specialization),
  their project factories, and the ops a host serves on a genre’s projects
  ([`GenreOp`](#nw.GenreOp), [`register_genre_ops()`](#nw.register_genre_ops), [`genre_ops_catalogue()`](#nw.genre_ops_catalogue)).
- `nw.pricing` — re-quoting a *persisted* plan at today’s rates
  ([`current_quote()`](#nw.current_quote), [`PlanQuote`](#nw.PlanQuote)). Any stored cost figure is an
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

| [`parse_ref`](#nw.parse_ref)(text)                                    | The ordinal in a spoken reference, or `None` if it isn't one.                                                                                                                                                                                                    |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`format_ref`](#nw.format_ref)(n)                                      | The one spelling we print.                                                                                                                                                                                                                                       |
| [`stage_overview`](#nw.stage_overview)(genre, project, \*[, quote, ...])   | The one JSON-able answer: stages with state and price, "Step N of M", and the total still to spend.                                                                                                                                                              |
| [`stage_prices`](#nw.stage_prices)(stages[, quote])                      | Compose each stage's price now.                                                                                                                                                                                                                                  |
| [`quoted_price`](#nw.quoted_price)(raw)                                  | A quoter's answer as a price: USD (a number), an [`nw.PlanQuote`](#nw.PlanQuote) (its `total_usd`), or `None`.                                                                                                                     |
| [`stage_states`](#nw.stage_states)(stages, project, \*[, ...])           | Where `project` stands in each of `stages`, read from its graph.                                                                                                                                                                                                 |
| [`genre_catalog`](#nw.genre_catalog)()                                    | Every registered genre as a JSON-able catalog entry (sorted by slug).                                                                                                                                                                                            |
| [`describe_genre`](#nw.describe_genre)(slug)                               | One genre's catalog entry (raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) if the slug is unknown).                                                                                                                             |
| [`recommend_genre`](#nw.recommend_genre)(kind)                              | The slug of the genre whose `intake_kinds` contains `kind` (first in slug order), or `None` when `kind` is falsy / unmatched.                                                                                                                                    |
| [`resolve_defaults`](#nw.resolve_defaults)(genre[, template])                | Resolve a genre (+ optional template) to the params for a new project.                                                                                                                                                                                           |
| [`register_genre_resolver`](#nw.register_genre_resolver)(slug, resolver)            | Register a resolver for a genre slug; returns it for inline use.                                                                                                                                                                                                 |
| [`project_genre`](#nw.project_genre)(project, \*[, fallback])             | The `{genre, template, params}` envelope `project` was created as, read **without opening its graph** (nw#223); `None` when it has none.                                                                                                                         |
| [`resolve_genre`](#nw.resolve_genre)(genre[, template])                   | Resolve a genre (+ optional template) to the standard creation envelope.                                                                                                                                                                                         |
| [`register_genre_initializer`](#nw.register_genre_initializer)(slug, initializer)      | Register an initializer for a genre slug; returns it for inline use.                                                                                                                                                                                             |
| [`initialize_genre`](#nw.initialize_genre)(genre, project, \*[, ...])        | Seed a freshly-created `project` for `genre` (+ optional `template`).                                                                                                                                                                                            |
| [`register_genre_project_factory`](#nw.register_genre_project_factory)(slug, factory)      | Register a project factory for a genre slug; returns it for inline use.                                                                                                                                                                                          |
| [`has_genre_project_factory`](#nw.has_genre_project_factory)(slug)                    | True iff a plugged-in project factory is registered for `slug`.                                                                                                                                                                                                  |
| [`can_place_genre_project`](#nw.can_place_genre_project)(slug)                      | True iff `slug`'s registered factory accepts host **placement**.                                                                                                                                                                                                 |
| [`create_genre_project`](#nw.create_genre_project)(genre, caller, ...[, ...])    | Create + seed a new project for a PLUGGED-IN `genre` in `caller`'s space.                                                                                                                                                                                        |
| [`register_caller_projects_dir`](#nw.register_caller_projects_dir)(locator)              | Register the host's `locator(caller) -> directory` of the caller's placed projects (the `projects_dir` it passes to [`create_genre_project()`](#nw.create_genre_project)); returns it for inline use.                                         |
| [`caller_projects_dir`](#nw.caller_projects_dir)(caller)                        | The directory the host keeps `caller`'s placed projects in, or `None` when no host registered a locator ([`register_caller_projects_dir()`](#nw.register_caller_projects_dir)) or the locator has none for this caller.                               |
| [`register_genre_ops`](#nw.register_genre_ops)(genre_slug, ops)                | Register the operations a genre offers on its projects; returns them as a tuple.                                                                                                                                                                                 |
| [`genre_ops`](#nw.genre_ops)(genre_slug)                              | The ops registered for `genre_slug`, in registration order (`()` if none).                                                                                                                                                                                       |
| [`genre_op`](#nw.genre_op)(genre_slug, name)                         | The op `name` of `genre_slug`; [`UnknownGenreOpError`](#nw.UnknownGenreOpError) naming the known.                                                                                                                                            |
| [`genre_ops_catalogue`](#nw.genre_ops_catalogue)(genre_slug)                    | The pure-JSON catalogue of `genre_slug`'s ops (`[]` for a genre with none).                                                                                                                                                                                      |
| [`register_genre_limits`](#nw.register_genre_limits)(genre_slug, limits)          | Register the numeric limits a genre's operations enforce; returns them as a dict.                                                                                                                                                                                |
| [`genre_limits`](#nw.genre_limits)(genre_slug)                           | The limits registered for `genre_slug` (`{}` if none); a copy.                                                                                                                                                                                                   |
| [`genre_status_of`](#nw.genre_status_of)(project, \*[, max_bytes, ...])     | `project.genre_status()` made safe to serve: a JSON dict, or `None`.                                                                                                                                                                                             |
| [`is_rewritten`](#nw.is_rewritten)(project, marker)                      | Whether the rewrite named `marker` has completed on this project.                                                                                                                                                                                                |
| [`mark_rewritten`](#nw.mark_rewritten)(project, marker)                    | Record `marker` as done without scanning: for a project created already in today's vocabulary, so opening it never pays for the scan.                                                                                                                            |
| [`rewrite_values`](#nw.rewrite_values)(project, fn, \*[, marker, where])   | Apply `fn(body) -> body` to every stored annotation body; return how many changed.                                                                                                                                                                               |
| [`require_fields`](#nw.require_fields)(cls, fields, \*[, remedy])          | Raise [`NwTooOldError`](#nw.NwTooOldError) unless `cls` accepts every keyword in `fields` (names, or a mapping whose keys are the names).                                                                                              |
| [`safe_path_segment`](#nw.safe_path_segment)(value, \*[, suffix, max_bytes])  | A single file name for `value` (plus `suffix`) that is always a direct child of the directory it is joined to.                                                                                                                                                   |
| [`unmark_rewritten`](#nw.unmark_rewritten)(project, marker)                  | Forget that `marker` ran, so the next [`rewrite_values()`](#nw.rewrite_values) with it scans again (a test simulating a project made before the rename).                                                                                |
| [`upgrade_superseded_traces`](#nw.upgrade_superseded_traces)(project, \*[, ...])      | Re-record every verifying trace that is on a superseded digest scheme, or whose entries are not what nw records today, **while it still vouches** for its parents' current values; return how many traces moved (nw#226).                                        |
| [`adopt_tenant_id`](#nw.adopt_tenant_id)(project, \*[, dry_run])            | Pin a legacy project's historical tenant into `project.json` (nw#112).                                                                                                                                                                                           |
| [`as_project_storage`](#nw.as_project_storage)(project)                        | The [`ProjectStorage`](#nw.ProjectStorage) for a path, a storage, or an `nw.Project`.                                                                                                                                                   |
| [`is_project`](#nw.is_project)(project)                                | Whether `project` (a path, a storage, or an `nw.Project`) holds an nw project, without naming nw's marker document (nw#217).                                                                                                                                     |
| [`register_project_storage`](#nw.register_project_storage)(name, resolver)           | Register a resolver that recognises a genre's project folders.                                                                                                                                                                                                   |
| [`annotations_at_tier`](#nw.annotations_at_tier)(project_root, tier)            | Return every annotation at the given tier across all of the project's stores.                                                                                                                                                                                    |
| [`apply_to_projects`](#nw.apply_to_projects)(roots, fn, \*[, parallel])       | Apply `fn` to each project at `roots` and collect the results.                                                                                                                                                                                                   |
| [`clone_project`](#nw.clone_project)(src_root, dst_root, \*[, ...])       | Clone an nw project to a new root.                                                                                                                                                                                                                               |
| [`backfill_traces`](#nw.backfill_traces)(project_root, \*[, execute])       | Bless a pre-trace project so the verifying-trace rule can read it (nw#58).                                                                                                                                                                                       |
| [`collect_orphan_traces`](#nw.collect_orphan_traces)(project_root)                | Drop verifying traces whose target annotation no longer exists.                                                                                                                                                                                                  |
| [`compose_report`](#nw.compose_report)(project, \*[, ...])                 | Per-shot reports + final-compose inspection in one call.                                                                                                                                                                                                         |
| [`derived_from`](#nw.derived_from)(project_root, annotation_id)          | Return the annotations this one was directly derived from.                                                                                                                                                                                                       |
| [`descendants_of`](#nw.descendants_of)(project_root, ancestor_id)          | Return every annotation whose provenance chain leads back to `ancestor_id`.                                                                                                                                                                                      |
| [`execute_render`](#nw.execute_render)(prep, plan, \*[, on_event, ...])    | Execute a Plan, materialize the result as `shot_dir/output.mp4`.                                                                                                                                                                                                 |
| [`get_genre`](#nw.get_genre)(slug)                                    | Look up a genre by slug; raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) with the known slugs.                                                                                                                                  |
| [`get_strategy`](#nw.get_strategy)(name)                                 | Look up a strategy by name; raises if unknown.                                                                                                                                                                                                                   |
| [`get_transform`](#nw.get_transform)(name)                                | Look up a Transform instance by name; raises with the known names.                                                                                                                                                                                               |
| [`is_migrated`](#nw.is_migrated)(project_root)                          | True iff this project has been migrated to the lacing graph.                                                                                                                                                                                                     |
| [`iter_all_annotations`](#nw.iter_all_annotations)(project_root)                 | Walk every annotation in every store under a project (any backend).                                                                                                                                                                                              |
| [`list_genres`](#nw.list_genres)()                                      | Return all registered genre slugs (sorted).                                                                                                                                                                                                                      |
| [`list_strategies`](#nw.list_strategies)()                                  | Return all registered strategy names (sorted).                                                                                                                                                                                                                   |
| [`list_transforms`](#nw.list_transforms)()                                  | Return all registered Transform names (sorted).                                                                                                                                                                                                                  |
| [`migrate_to_graph`](#nw.migrate_to_graph)(project_root, \*[, backup, ...])  | Migrate `project_root`'s project.json into the lacing graph.                                                                                                                                                                                                     |
| [`open_project_stores`](#nw.open_project_stores)(project_root)                  | Yield an iterator of open stores, one per scope, honouring the backend.                                                                                                                                                                                          |
| [`own_inputs_current`](#nw.own_inputs_current)(project_root, ids)              | Of `ids`, those whose own recorded inputs still match the current ones.                                                                                                                                                                                          |
| [`plan_render_shot`](#nw.plan_render_shot)(prep, \*[, quality, ...])         | Build a `falaw.Plan` for rendering a prepared shot.                                                                                                                                                                                                              |
| [`cost_records`](#nw.cost_records)(plan)                                 | The JSON-able per-call cost rows nw persists in a decision payload.                                                                                                                                                                                              |
| [`current_quote`](#nw.current_quote)(plan, \*[, pricers])                 | Re-quote `plan` at today's rates and report the result honestly.                                                                                                                                                                                                 |
| [`plan_from_cost_records`](#nw.plan_from_cost_records)(records)                    | Rebuild a re-quotable `falaw.Plan` from [`cost_records()`](#nw.cost_records) rows.                                                                                                                                                    |
| [`quote_from_cost_records`](#nw.quote_from_cost_records)(records, \*[, pricers])    | Today's price for the calls stored in a decision payload.                                                                                                                                                                                                        |
| [`quote_render_decision`](#nw.quote_render_decision)(payload, \*[, pricers])      | Today's price for a `render_shot` decision payload.                                                                                                                                                                                                              |
| [`unquotable`](#nw.unquotable)(reason)                                 | A quote for something that could not be re-quoted at all.                                                                                                                                                                                                        |
| [`prepare_shot`](#nw.prepare_shot)(project, shot_id, \*[, upload])       | Resolve all local inputs for rendering a shot.                                                                                                                                                                                                                   |
| [`register_genre`](#nw.register_genre)(genre)                              | Register a [`Genre`](#nw.Genre) under its `slug`; returns it for inline use.                                                                                                                                                   |
| [`register_strategy`](#nw.register_strategy)(name, impl)                      | Register a strategy.                                                                                                                                                                                                                                             |
| [`register_transform`](#nw.register_transform)(name[, impl, tags])             | Register a Transform under `name`.                                                                                                                                                                                                                               |
| [`transform_catalog`](#nw.transform_catalog)()                                | Every registered Transform as a JSON-able capability entry (sorted by name).                                                                                                                                                                                     |
| [`stamp_transform_identity`](#nw.stamp_transform_identity)(plan, transform)          | Fold `transform.impl_version` into every call's cache identity.                                                                                                                                                                                                  |
| [`work_item_instance_id`](#nw.work_item_instance_id)(transform_name, ...)         | The instance id of one fan-out unit: UUIDv5 of `(transform_name, mapping_key)`.                                                                                                                                                                                  |
| [`fan_out_plan`](#nw.fan_out_plan)(transform, project, items, \*, ...)   | Plan one Transform across `items` — each unit an ordinary `plan()` call.                                                                                                                                                                                         |
| [`fan_out_execute`](#nw.fan_out_execute)(transform, project, fan_out, \*)   | Execute a planned fan-out, one ordinary `transform.execute` per unit.                                                                                                                                                                                            |
| [`as_secrets`](#nw.as_secrets)(secrets)                                | Coerce a caller-supplied mapping to [`Secrets`](#nw.Secrets); empty → `None`.                                                                                                                                                    |
| [`redact`](#nw.redact)(text, secrets)                              | `text` with every secret value replaced by `<redacted:name>`.                                                                                                                                                                                                    |
| [`redact_exception`](#nw.redact_exception)(error, secrets)                   | The exception to re-raise so that nothing it *renders* carries a secret.                                                                                                                                                                                         |
| [`using_secrets`](#nw.using_secrets)(secrets)                             | Bind the secrets nw itself knows how to use, for the duration of a block.                                                                                                                                                                                        |
| [`shot_report`](#nw.shot_report)(project, shot_id, \*[, ...])           | Inspect `shots/<shot_id>/output.mp4` and return a typed report.                                                                                                                                                                                                  |
| [`menu`](#nw.menu)(\*[, cost])                                   | Every registered check, name-ordered — what a user chooses from.                                                                                                                                                                                                 |
| [`plan_checks`](#nw.plan_checks)(selection)                             | Order the selection into waves that may each run concurrently.                                                                                                                                                                                                   |
| [`register_check`](#nw.register_check)([check])                            | Add a check to the menu, as a call or as a decorator.                                                                                                                                                                                                            |
| [`suggest`](#nw.suggest)(request, \*[, include_paid])               | Checks whose `example_requests` look like what the user just asked for.                                                                                                                                                                                          |
| [`validate`](#nw.validate)(target, \*[, checks, max_workers, ...])   | Run `checks` against `target` and report.                                                                                                                                                                                                                        |
| [`select_validation`](#nw.select_validation)(placement, \*[, checks, ...])    | The check names that run at `placement`, profiles expanded; `()`: none.                                                                                                                                                                                          |
| [`checked_validation_settings`](#nw.checked_validation_settings)(raw, \*[, placements]) | `raw` (anything `select()` takes) as a [`ValidationSettings`](#nw.ValidationSettings) whose every name is a check or a profile, no profile named like a check (it would silently win), and every placement one of `placements`, when given. |
| [`validation_menu_rows`](#nw.validation_menu_rows)()                             | The menu as rows a model reads, derived from the registry: each check's `name`, `summary`, `cost` (a `paid` one runs only when named), `example_requests` and `requires`; then each package profile as a row with its `profile` list.                            |
| [`unreachable_row`](#nw.unreachable_row)(target, names, why)                | The row ([`ValidationReport.row()`](#nw.ValidationReport.row)'s shape) for a target nothing could look at (its bytes could not be reached): every selected check `could_not_run`, never a pass and never a fail.                              |
| [`veto_message`](#nw.veto_message)(rows, \*[, where])                    | A gate's refusal for report rows ([`ValidationReport.row()`](#nw.ValidationReport.row), [`unreachable_row()`](#nw.unreachable_row)), or `None` when every row is ok.                                                  |
| [`all_stale`](#nw.all_stale)(project_root)                            | Every annotation that is currently stale, regardless of cause.                                                                                                                                                                                                   |
| [`fresh_equivalents`](#nw.fresh_equivalents)(project_root, annotations, \*)   | For each of `annotations`, the existing node it would only duplicate.                                                                                                                                                                                            |
| [`fresh_ids`](#nw.fresh_ids)(project_root)                            | The ids of every annotation in the project the snapshot walk verifies fresh (parentless ones included: they are never stale) — nw#222.                                                                                                                           |
| [`freshness_pass`](#nw.freshness_pass)()                                   | Share one freshness walk across many [`fresh_equivalents()`](#nw.fresh_equivalents) lookups.                                                                                                                                               |
| [`stale_after`](#nw.stale_after)(project_root, changed_id)              | Return every annotation that `changed_id` actually invalidated.                                                                                                                                                                                                  |
| [`stale_verdicts`](#nw.stale_verdicts)(project_root, changed_id)           | Classify every annotation downstream of `changed_id`.                                                                                                                                                                                                            |
| [`stale_verdicts_all`](#nw.stale_verdicts_all)(project_root)                   | Classify every derived annotation in the project — the snapshot form.                                                                                                                                                                                            |
| [`summarize_all`](#nw.summarize_all)(roots)                               | Convenience: return a [`ProjectSummary`](#nw.ProjectSummary) for each project.                                                                                                                                                          |

### Classes

| [`Deliverable`](#nw.Deliverable)(path, content_type, filename[, ...])   | A finished thing a person can watch, hear, or download.                                                                     |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------|
| [`Resolver`](#nw.Resolver)(\*args, \*\*kwargs)                       | `resolve(email, project_id, artifact_id) -> Deliverable` — a genre's half.                                                  |
| [`BaseTransform`](#nw.BaseTransform)()                                    | Default [`Transform`](#nw.Transform) implementation.                                          |
| [`CharacterImage`](#nw.CharacterImage)(path, \*[, from_ref, ...])          | One image associated with a character.                                                                                      |
| [`CharacterRef`](#nw.CharacterRef)(\*, name[, description, ...])         | Pointer to a character folder under `characters/<name>/`.                                                                   |
| [`ComposeReport`](#nw.ComposeReport)(\*, output_path, has_final, ...)     | Inspection of the project-level final composed video.                                                                       |
| [`FreshnessVerdict`](#nw.FreshnessVerdict)(annotation, is_stale, reason)     | Why one reachable annotation was judged stale (or not).                                                                     |
| [`DecisionEntry`](#nw.DecisionEntry)(\*, kind[, at, payload])             | One entry of a project's decision log, flattened for display.                                                               |
| [`EnvironmentRef`](#nw.EnvironmentRef)(\*, name[, description, ...])       | Pointer to an environment folder under `environments/<name>/`.                                                              |
| [`FrozenSegment`](#nw.FrozenSegment)(\*, start_s, end_s)                  | A run of consecutive frames whose pixels don't change.                                                                      |
| [`Gap`](#nw.Gap)(\*, after_shot_id, before_shot_id, ...)        | A gap on the timeline between two shots.                                                                                    |
| [`Genre`](#nw.Genre)(slug, title[, description, ...])             | A reusable definition of a *production kind* over the nw substrate.                                                         |
| [`Template`](#nw.Template)(slug, title[, description, params])       | A named preset ("subgenre") *within* a genre — a filled-in default config.                                                  |
| [`Stage`](#nw.Stage)(slug, name[, free, transform_names, ...])    | One plain-English step of a genre.                                                                                          |
| [`StagePrice`](#nw.StagePrice)                                         |                                                                                                                             |
| [`Price`](#nw.Price)(total_usd, status)                           | A price today: `total_usd` and how it was arrived at.                                                                       |
| [`GenreOp`](#nw.GenreOp)(name, fn, title[, description, ...])       | One operation a genre offers on its projects — a row a host builds surfaces from.                                           |
| [`Project`](#nw.Project)(root, \*[, storage, auto_migrate])         | A folder-backed nw project.                                                                                                 |
| [`TraceUpgradeReport`](#nw.TraceUpgradeReport)([moved, left_alone])            | What [`upgrade_superseded_traces()`](#nw.upgrade_superseded_traces) did (nw#282).                             |
| [`ProjectGraph`](#nw.ProjectGraph)(project)                              | Typed read/write facade over the project's lacing graph store.                                                              |
| [`ProjectStorage`](#nw.ProjectStorage)(\*args, \*\*kwargs)                 | Where one project's documents and annotation stores live.                                                                   |
| [`FolderStorage`](#nw.FolderStorage)(root, \*[, init_folders])            | nw's historical layout: everything under `root`.                                                                            |
| [`MappingStorage`](#nw.MappingStorage)(\*, root, graph, docs[, ...])       | A project whose graph and documents live in mappings the caller owns.                                                       |
| [`StoredUnproducedOutput`](#nw.StoredUnproducedOutput)(annotation_id, body)        |                                                                                                                             |
| [`UnproducedOutputBodyV1`](#nw.UnproducedOutputBodyV1)(\*, transform_name[, ...])  | Body of an unproduced-output record.                                                                                        |
| [`ProjectSpec`](#nw.ProjectSpec)(\*[, schema_version, title, ...])      | The top-level project SSOT, persisted as `project.json`.                                                                    |
| [`ProjectSummary`](#nw.ProjectSummary)(\*, title, root, ...)               | Typed read view of a project — what `muvid status` printed, but typed.                                                      |
| [`ResumptionBrief`](#nw.ResumptionBrief)(\*, title, root[, ...])            | A "where we left off" snapshot, returned by [`nw.Project.resumption_brief()`](#nw.Project.resumption_brief). |
| [`SectionSpec`](#nw.SectionSpec)(\*, id, start_s, end_s[, label, ...])  | A non-overlapping span of the project's master timeline.                                                                    |
| [`ShotPreparation`](#nw.ShotPreparation)(project_root, shot, ...[, ...])    | Local-only inputs for rendering a single shot.                                                                              |
| [`ShotReport`](#nw.ShotReport)(\*, shot_id, output_path, ...[, ...])   | Inspection of one rendered shot.                                                                                            |
| [`ShotSpec`](#nw.ShotSpec)(\*, id, start_s, end_s[, ...])            | A timeline-locked visual unit.                                                                                              |
| [`SongInfo`](#nw.SongInfo)(\*, audio_path, duration_s[, ...])        | Metadata for the master audio file.                                                                                         |
| [`Strategy`](#nw.Strategy)(\*args, \*\*kwargs)                       | Render-strategy contract.                                                                                                   |
| [`Transform`](#nw.Transform)(\*args, \*\*kwargs)                      | A swappable, costed function from A-annotations to B-annotations.                                                           |
| [`TransformInputs`](#nw.TransformInputs)(primary[, context])                | The annotations a Transform consumes.                                                                                       |
| [`TransformResult`](#nw.TransformResult)(annotations[, artifacts, ...])     | The outputs of a Transform's [`execute()`](#nw.Transform.execute).                                    |
| [`FailedOutput`](#nw.FailedOutput)(skeleton, status[, reason, ...])      | An output annotation that was planned but never produced.                                                                   |
| [`PlanQuote`](#nw.PlanQuote)(\*, total_usd, status, ...[, reason])    | Today's price for a persisted plan, with the stale figure alongside.                                                        |
| [`WorkItem`](#nw.WorkItem)(\*, mapping_key[, parent_key, ...])       | One unit of a fan-out — the PDG-shaped work item (nw#26).                                                                   |
| [`FanOutUnit`](#nw.FanOutUnit)(item, instance_id, plan, skeleton)      | One planned unit: a work item plus its ordinary Transform plan.                                                             |
| [`FanOutPlan`](#nw.FanOutPlan)(transform_name, units)                  | The planned fan-out — pure data, like every plan in this federation.                                                        |
| [`FanOutItemResult`](#nw.FanOutItemResult)(item, instance_id, status)        | One unit's outcome, aligned 1:1 with the plan's units.                                                                      |
| [`FanOutResult`](#nw.FanOutResult)(transform_name, items)                | A fan-out run: one [`FanOutItemResult`](#nw.FanOutItemResult) per planned unit, in order.            |
| [`Secrets`](#nw.Secrets)([mapping])                                 | A read-only `{provider_name: key}` mapping that never prints or persists.                                                   |
| [`Check`](#nw.Check)(name, summary, run[, requires, ...])         | One validation, and everything a scheduler and a menu need to know.                                                         |
| [`CheckResult`](#nw.CheckResult)(name[, findings, skipped, ...])        | What one check produced, including the case where it could not run.                                                         |
| [`Finding`](#nw.Finding)(check, severity, message[, where, ...])    | One thing a check noticed.                                                                                                  |
| [`ValidationReport`](#nw.ValidationReport)(target[, results, elapsed_s])     | Everything a [`validate()`](#nw.validate) run produced.                                      |
| [`ValidationSettings`](#nw.ValidationSettings)(\*[, profiles, placements])     | What a host persists: named profiles, and which names each placement runs.                                                  |

### Exceptions

| [`CacheModeConflict`](#nw.CacheModeConflict)                | `use_cache=False` and `force=True` were passed together.                                       |
|-----------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------|
| [`UnknownGenreOpError`](#nw.UnknownGenreOpError)              | `genre_op` was asked for a name the genre does not register.                                   |
| [`GenreOpRefused`](#nw.GenreOpRefused)(\*args[, detail]) | An op DELIBERATELY declined — no song yet, an unknown clip, an edit that does not hold.        |
| [`GenreOpCancelled`](#nw.GenreOpCancelled)                 | An op stopped because the host asked it to (its `should_cancel` returned True).                |
| [`NwTooOldError`](#nw.NwTooOldError)                    | The installed nw lacks something a plugin needs.                                               |
| [`ValidationError`](#nw.ValidationError)(report)          | Raised by [`ValidationReport.raise_if_failed()`](#nw.ValidationReport.raise_if_failed). |

### *class* nw.BaseTransform

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Default [`Transform`](#nw.Transform) implementation.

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
rename the registry key for it. See the [`Transform`](#nw.Transform) Protocol for
the full contract. At the default, no cache salt is applied, so every
key ever issued stays byte-identical; the first real bump is the first
salt.

#### is_batch *: [bool](https://docs.python.org/3/builtins/functions.html#bool)* *= False*

Whether `plan()` consumes all of `inputs.primary` at once (batch)
or a single primary annotation (one-to-one — the default). See the
[`Transform`](#nw.Transform) Protocol for the full contract. Batch Transforms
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
[`params_model`](#nw.BaseTransform.params_model) (the host converts a plain dict; `None` when the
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
the freshness walk — [`nw.freshness.fresh_equivalents()`](nw.freshness.html.md#nw.freshness.fresh_equivalents) states the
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
[`nw.freshness.freshness_pass()`](nw.freshness.html.md#nw.freshness.freshness_pass), so a re-run whose units all reuse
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

Returned by [`Project.list_character_images()`](#nw.Project.list_character_images). Distinguishes:

- `from_ref`: file lives under `characters/<name>/refs/` — a candidate
  from generation or upload.
- `from_selected`: under `characters/<name>/selected/` — curator-picked.
- `is_anchor`: this is the file the character card currently points at as
  the “use this image” anchor (lipsync seed, etc.).

### *class* nw.CharacterRef(`*`, name, description='', reference_image_urls=(), costume='', age='', default_setting='', distinguishing_features=(), palette_anchors=(), do_not_do=())

Bases: `BaseModel`

Pointer to a character folder under `characters/<name>/`.

The stable-attribute fields mirror
[`nw.bodies.CharacterRefBodyV1`](nw.bodies.html.md#nw.bodies.CharacterRefBodyV1) field-for-field, and that is
load-bearing rather than cosmetic: [`nw.Project.read_spec()`](#nw.Project.read_spec) builds
a `CharacterRef` from the graph body and
[`nw.Project.write_spec()`](#nw.Project.write_spec) writes the body back from the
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
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any), [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`Finding`](nw.validation.html.md#nw.validation.Finding)]]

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
`"paid"` is never selected by [`suggest()`](#nw.suggest); it must be asked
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
- `ref` — the speakable label (see [`format_ref()`](#nw.format_ref)).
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

Mirrors [`nw.bodies.EnvironmentRefBodyV1`](nw.bodies.html.md#nw.bodies.EnvironmentRefBodyV1) field-for-field, for the
same load-bearing reason as [`CharacterRef`](#nw.CharacterRef) — see that docstring.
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
semantics): [`known_cost_usd`](#nw.FanOutPlan.known_cost_usd) is the priced part, and a correct
gate reads it **together with** [`unknown_call_count`](#nw.FanOutPlan.unknown_call_count) — the true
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

A fan-out run: one [`FanOutItemResult`](#nw.FanOutItemResult) per planned unit, in order.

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
[`TransformResult.cost_usd_actual`](#nw.TransformResult.cost_usd_actual) (whose caveat about billed-
but-failed calls applies per unit).

#### *property* has_unknown_costs *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

True when the run’s true spend is not fully known (see
[`cost_total`](#nw.FanOutResult.cost_total)).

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
[`nw.graph_backend`](nw.graph_backend.html.md#module-nw.graph_backend)); the storyboard and lyric-alignment scopes are
their legacy files. Legacy (pre-graph) projects are migrated on open by
[`nw.Project`](#nw.Project), which is why `migrates_legacy` is true here.

#### scope_paths()

`{scope_name: legacy_sqlite_path}` for this project’s stores.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

#### *property* tenant_id *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The shared-backend tenant key (`tenant_id_of()`).

### *class* nw.FreshnessVerdict(annotation, is_stale, reason, upstream_id=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Why one reachable annotation was judged stale (or not).

Emitted by [`stale_verdicts()`](#nw.stale_verdicts). `reason` is one of the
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
[`Template`](#nw.Template)’s `params`) — used when no template is chosen.

#### intake_kinds *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ()*

Intake “what are you making?” answers that select this genre (the edge
[`recommend_genre()`](#nw.recommend_genre) walks). App data (e.g. reelee’s intake form) owns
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

#### stages *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Stage](nw.stages.html.md#nw.stages.Stage), ...]* *= ()*

The plain-English stages of this kind of production, in order (reelee#458;
[`nw.stages`](nw.stages.html.md#module-nw.stages) is the spec). Declared here once so the step list, “Step N
of M” and the remaining-cost total all read the engine, never an app’s text.

#### template(slug)

Look up one of this genre’s [`Template`](#nw.Template)s by slug (KeyError if absent).

* **Return type:**
  [`Template`](#nw.Template)

#### templates *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Template](#nw.Template), ...]* *= ()*

Named presets (“subgenres”) within this genre — see [`Template`](#nw.Template).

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
[`params_schema`](#nw.GenreOp.params_schema) (so a client that sends one fails validation — the schema is
`additionalProperties: false`), they must be keyword parameters of `fn`, and
[`run()`](#nw.GenreOp.run) passes them through from its `host` argument without validating them
— the host produced them. A host reads `host_params` in [`to_dict()`](#nw.GenreOp.to_dict) to know
which ops take an upload. This is the boundary that stops a generic op route from
letting a client name a file on the server.

Two host parameters have agreed meanings: an upload’s `path` (with
`max_upload_bytes`, the op’s own ceiling the host enforces WHILE streaming, before
the op ever runs) and `CANCEL_PARAM` (a zero-argument callable the op polls,
raising [`GenreOpCancelled`](#nw.GenreOpCancelled)). A deliberate refusal is a
[`GenreOpRefused`](#nw.GenreOpRefused).

`spends` says the op MAY spend money (it can reach a paid API). The federation’s
rule is that an unknown cost forces approval, so a host must route a `spends` op
through its money approval — or not offer it. `False` (the default) is a claim the
genre makes: nothing this op calls bills anyone.

`quote` prices a `spends` op before it runs: `quote(project, **params)`
with the same client parameters [`run()`](#nw.GenreOp.run) takes, returning USD, an
[`nw.PlanQuote`](#nw.PlanQuote), or `None` (unknown). [`price()`](#nw.GenreOp.price) is the one reader:
a `spends` op with no `quote`, or whose quote raises or answers anything but
a non-negative number, is unknown, never free; a quote that raises
[`GenreOpRefused`](#nw.GenreOpRefused) is the op’s refusal, passed on. Only a `spends` op
takes one (an op that spends nothing is free by its own declaration).

`invalidates` names the genre’s `read` ops whose answer this op can make stale,
so a client holding several reads knows which to refresh after it (reelee#750); for
a `runs="job"` op, once the job has ended. Stale is not “re-run now”: a read that
itself `runs="job"` is refreshed when the person asks. [`register_genre_ops()`](#nw.register_genre_ops)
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

`params` are checked as [`run()`](#nw.GenreOp.run) checks them (a malformed body raises
`pydantic.ValidationError`, it is not priced). An op with
`spends=False` is `free` at $0; a `spends` op is its `quote`’s
answer read by [`nw.pricing.quoted_price()`](nw.pricing.html.md#nw.pricing.quoted_price), `unknown` (`total_usd`
`None`, never $0) when it has none, when the quote raises, or when the
answer is no price. A [`GenreOpRefused`](#nw.GenreOpRefused) from the quote propagates: the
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
  [`Price`](nw.pricing.html.md#nw.pricing.Price)

#### run(project, params=None, `*`, host=None)

Run the op on `project`: `params` (the CLIENT’s, validated against
[`params_schema`](#nw.GenreOp.params_schema)) plus `host` (the host’s, passed through as given).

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

`params` checked and coerced against [`params_schema`](#nw.GenreOp.params_schema).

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
[`nw.jobs.Job.error_detail`](nw.jobs.html.md#nw.jobs.Job.error_detail). JSON-able values only; `None` when there is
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
  * **init_folders** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]) – Subfolders [`nw.Project.init()`](#nw.Project.init) creates under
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

The stale figure is kept — as [`as_of_total_usd`](#nw.PlanQuote.as_of_total_usd), explicitly named
“as of then” — because an audit surface wants to show the movement. What
it must never do is *present* it as current; that is what
[`total_usd`](#nw.PlanQuote.total_usd) and [`status`](#nw.PlanQuote.status) are for.

#### as_of_total_usd *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[float](https://docs.python.org/3/builtins/functions.html#float)]*

What the persisted plan said, `None` if it already said unknown.

A fact about the moment it was written. Render it labelled as such, or
not at all.

#### *property* basis_changed *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

True when a rate table moved underneath at least one call.

The audit answer the frozen number could never give: it separates “the
price changed because the *table* changed” from “the price changed
because the plan did”. Read it beside [`status`](#nw.PlanQuote.status) — a `changed`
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

Set by [`unquotable()`](#nw.unquotable) (the thing handed in was not a plan) and by
[`quote_render_decision()`](#nw.quote_render_decision) (the payload contradicts itself). Empty for
an ordinary re-quote, where the per-call reasons live on
[`repriced`](#nw.PlanQuote.repriced) instead.

#### repriced *: RepricedPlan*

falaw’s per-call diff — `status`, `basis_changed`, `reason` per
call. Read it for the audit view; [`total_usd`](#nw.PlanQuote.total_usd) is the headline.

#### status *: [Literal](https://docs.python.org/3/library/typing.html#typing.Literal)['unchanged', 'changed', 'unknown']*

Which of the three cases this plan fell into — see `QuoteStatus`.

#### to_dict()

JSON-able headline for a surface (an API response, a job record).

Deliberately not the whole per-call diff: a spend surface needs the
number, whether it is knowable, and whether it moved. Reach into
[`repriced`](#nw.PlanQuote.repriced) for the rest.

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
([`nw.stages.stage_prices()`](nw.stages.html.md#nw.stages.stage_prices), [`nw.GenreOp.price()`](#nw.GenreOp.price)).

### *class* nw.Project(root, `*`, storage=None, auto_migrate=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A folder-backed nw project.

Construct from a path (must exist + must contain `project.json`); use
[`Project.init()`](#nw.Project.init) to bootstrap a new project on disk.

#### add_character(name, `*`, description='')

Add a character (idempotent: re-adds update the description).

Re-adding updates *only* the description: any stable attributes
already recorded on the character (costume, palette anchors,
`do_not_do` …) are carried over, so calling this again is not a
way to lose them.

* **Return type:**
  [`CharacterRef`](nw.schema.html.md#nw.schema.CharacterRef)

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
Callers go through [`genre_status_of()`](#nw.genre_status_of), which enforces that and
treats a raising hook as “no genre status”.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

#### *classmethod* init(root, `*`, title='', song=None, force=False, storage=None)

Create a new project on disk and return the [`Project`](#nw.Project) facade.

* **Parameters:**
  * **root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Folder to create. Must not exist (or pass `force=True` to
    overwrite an empty folder).
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Optional human-readable title; defaults to the folder name.
  * **song** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – Optional path to a master audio file. When given, the file
    is *copied* into `<root>/song/` and registered in the spec.
  * **force** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True, accept an existing folder if it’s empty (no
    `project.json`); refuse if a project already exists there.
  * **storage** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`ProjectStorage`](nw.storage.html.md#nw.storage.ProjectStorage)]) – Where the project’s documents and annotation stores
    live ([`nw.storage`](nw.storage.html.md#module-nw.storage)). `None` is nw’s own folder layout.
    A non-folder storage may share `root` with the app that owns
    it, so its folder only has to be free of an nw project. Its
    `root` must be `root` (`ValueError` otherwise).
* **Return type:**
  [`Project`](nw.project.html.md#nw.project.Project)

#### list_character_images(name)

Return all images associated with a character, with provenance flags.

Walks `characters/<name>/refs/` and `characters/<name>/selected/`.
Marks the file the card’s `reference_image_path` points at as
`is_anchor=True`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`CharacterImage`](nw.project.html.md#nw.project.CharacterImage)]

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
registered resolver, else nw’s folder layout, as [`Project`](#nw.Project)
resolves it) and used for both the check and the create, so a genre’s
layout is respected either way. `title` names a *new* project only;
an existing one keeps its own. A folder holding something that is not
a project is refused by [`init()`](#nw.Project.init) (`FileExistsError`), never
overwritten.

Two callers creating the same project at once both get it, on a host
whose temp directory takes advisory locks: the create runs under a
cross-process lock (`_creation_lock()`), and the loser finds the
winner’s project when it gets the lock. Where locking is unavailable
the create runs unlocked (logged at debug). An existing project is
opened without taking the lock.

The project is created at `storage.root`, the place the lock covers
and the one [`Project`](#nw.Project) opens; with an explicit `storage`,
`root` is only what resolved it.

* **Return type:**
  [`Project`](nw.project.html.md#nw.project.Project)

#### read_spec()

Read the project spec, synthesizing from the graph for graph-native fields.

Project-level metadata (title, song, global_style, notes,
schema_version) lives in `project.json`. Sections, shots,
characters, and environments live in the lacing graph and are
synthesized into the returned [`ProjectSpec`](#nw.ProjectSpec) for back-compat
with code that still reads via `read_spec()`.

* **Return type:**
  [`ProjectSpec`](nw.schema.html.md#nw.schema.ProjectSpec)

#### read_summary()

Return a typed read view of the project — all the facts at once.

* **Return type:**
  [`ProjectSummary`](nw.schema.html.md#nw.schema.ProjectSummary)

#### resolved_genre()

The `{genre, template, params}` envelope this project was created as.

The read accessor for the envelope `nw.genres.initialize_genre()`
persists at creation (nw#32) — same shape as
`nw.genres.resolve_genre()` returns, so consumers reuse or diff
the *effective* creation params without re-deriving them. `None`
for a project with no recorded genre (created before nw#32, or not
through the genre machinery).

The authoritative read (it opens the graph); a host lister that only
classifies projects reads the mirror with [`nw.project_genre()`](#nw.project_genre)
instead, which this call backfills for older projects.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

#### resumption_brief(`*`, recent=10)

Return a “where we left off” snapshot for the start of a session.

Pure data, fully offline: a decision-log tail, what is reachable
downstream of the last change, recorded spend, and a deterministic
list of suggested next actions. reelee renders it as prose and
injects it as the opening context of a session.

Read [`ResumptionBrief`](nw.schema.html.md#nw.schema.ResumptionBrief) before trusting the numbers —
two of them are upper bounds, and the brief says so in
`caveats` rather than only in a
docstring.

* **Parameters:**
  **recent** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – How many decision-log entries to include, most recent last.
* **Return type:**
  [`ResumptionBrief`](nw.schema.html.md#nw.schema.ResumptionBrief)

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
  [`ProjectSpec`](nw.schema.html.md#nw.schema.ProjectSpec)

#### set_song(source, `*`, copy=True)

Register an audio file as the project’s master song.

Probes duration / sample-rate / bitrate via `mixing.audio.Audio` if
available, else leaves them at 0 (the spec accepts the SSOT-only
path with placeholder metadata).

* **Return type:**
  [`SongInfo`](nw.schema.html.md#nw.schema.SongInfo)

#### set_title(title)

Set the project title.

* **Return type:**
  [`ProjectSpec`](nw.schema.html.md#nw.schema.ProjectSpec)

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
[`nw.pricing.current_quote()`](nw.pricing.html.md#nw.pricing.current_quote) would rewrite history at today’s
rates. The consequence is that the estimate-based fallback is an
as-of-then figure — falaw’s tables have moved since (0.0.46 tenfold
upward on premium LLM calls), so a decision that recorded no artifact
costs contributes what it was quoted then, not what the same render
would cost now. That is the right answer for “what did this project
spend”; it is the wrong one for “what would this cost today”, and
[`nw.pricing.quote_render_decision()`](nw.pricing.html.md#nw.pricing.quote_render_decision) is what answers that (nw#74).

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
  [`ProjectSpec`](nw.schema.html.md#nw.schema.ProjectSpec)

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
([`nw.bodies.verifying_trace`](nw.bodies.verifying_trace.html.md#module-nw.bodies.verifying_trace)) is recorded here rather than in
`derive_provenance`: that helper returns a `Provenance` and has
no store to write to, and threading one in would change a signature
with production callsites in three repos. Writing at persist time
also covers the paths that build a `Provenance` by hand.

Annotations with no `was_derived_from` parents get no trace — there
is nothing to verify, and they are nobody’s descendant.

It is also where a matching [`add_unproduced_output()`](#nw.ProjectGraph.add_unproduced_output) record is
retired (nw#44): a successful write is proof the thing that record
described has now been produced. `instance_id` / `call_index`
identify *this write’s* unit precisely (see
[`nw.bodies.unproduced_output`](nw.bodies.unproduced_output.html.md#module-nw.bodies.unproduced_output)’s module docstring for the key);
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
([`nw.transforms.FailedOutput`](#nw.FailedOutput)) — pass its `skeleton`,
`status`, `reason`, `error` and `blocked_by` straight through.
Written under `nw.bodies.UNPRODUCED_OUTPUT_BODY_SCHEMA_URI`,
never under `skeleton.body_schema_uri` (see the module’s docstring
on why that tier is reserved for what was actually produced).

`instance_id` (a fan-out unit’s
`work_item_instance_id()`) and
`call_index` (this output’s position within its `execute()`
call’s skeleton tuple) together form the identity
[`add_annotation()`](#nw.ProjectGraph.add_annotation) retires by — see
[`nw.bodies.unproduced_output`](nw.bodies.unproduced_output.html.md#module-nw.bodies.unproduced_output)’s module docstring for the full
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

[`nw.freshness.fresh_equivalents()`](nw.freshness.html.md#nw.freshness.fresh_equivalents) over this graph’s project — the
rule (and its cost: at most one freshness walk per call) is stated
there. Read-only. The write side of a reuse is
[`settle_unproduced_outputs()`](#nw.ProjectGraph.settle_unproduced_outputs).

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[`Annotation`], [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

#### genre_envelope()

The recorded genre envelope, or `None` for a genre-less project.

The read half of [`set_genre_envelope()`](#nw.ProjectGraph.set_genre_envelope); consumers should reach
it through [`nw.Project.resolved_genre()`](#nw.Project.resolved_genre), which returns the
plain-dict envelope shape `nw.genres.resolve_genre()` produces.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`GenreEnvelopeBodyV1`](nw.bodies.genre_envelope.html.md#nw.bodies.genre_envelope.GenreEnvelopeBodyV1)]

#### remove_annotation(annotation_id)

Remove one annotation from the project graph, with its verifying traces.

The delete counterpart of [`add_annotation()`](#nw.ProjectGraph.add_annotation) (nw#36): every trace
whose `for_annotation_id` names `annotation_id` goes with it, so a
deletion never leaves a sidecar behind — an orphaned trace is inert
for freshness but grows the store without bound, and if the id is
later re-used it can even answer a freshness query from digests
recorded for content that is no longer there.

Only the project graph store is touched — the store
[`add_annotation()`](#nw.ProjectGraph.add_annotation) writes to. Annotations living in the other
scopes (storyboard, alignment) are removed by their own facades;
[`collect_orphan_traces()`](#nw.collect_orphan_traces) is the project-wide backstop.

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
[`nw.project_genre()`](#nw.project_genre) without opening its graph (nw#223). The graph
stays the authority: two concurrent re-initializations can leave the
mirror one envelope behind (the write is not under a project lock),
and the next [`nw.Project.resolved_genre()`](#nw.Project.resolved_genre) heals it. A mirror
write that fails is logged and leaves the graph write standing.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### settle_unproduced_outputs(ann, `*`, instance_id=None, call_index=None)

Retire the unproduced-output records `ann`’s success settles, and
write nothing else.

The retirement half of [`add_annotation()`](#nw.ProjectGraph.add_annotation), for a success that is
**not** written because an equivalent node already exists
([`fresh_equivalents()`](#nw.fresh_equivalents), nw#203): the output was produced all the
same, so a record saying it is missing must go. Pass the annotation
*this run* completed (not the reused node): the record was built from
this run’s skeleton, so its `upstream` is this run’s
`was_derived_from` — which, since nw#55, may carry asset ids an
older reused node lacks. Same key and same arguments as
[`add_annotation()`](#nw.ProjectGraph.add_annotation); a no-op for an annotation no Transform made.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### unproduced_outputs(`*`, transform_name=None)

Every unproduced-output record still outstanding, oldest first.

A record disappears the moment [`add_annotation()`](#nw.ProjectGraph.add_annotation) writes a real
output for the same identity, or another [`add_unproduced_output()`](#nw.ProjectGraph.add_unproduced_output)
call for the same identity supersedes it (dedupe) — what this
returns is exactly “still missing”, survives a reload, and is not a
cache of any in-memory `TransformResult`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`StoredUnproducedOutput`](nw.graph.html.md#nw.graph.StoredUnproducedOutput)]

#### upsert_character_ref(body, `*`, was_attributed_to='user:nw')

Insert-or-update the character ref with this `name`; return its id.

The id is *stable* across edits — see `_upsert()`.

* **Return type:**
  [`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)

#### upsert_entity(`*`, tier, body_schema_uri, body, interval=TimeInterval(RationalTime(0, 24000), RationalTime(0, 24000)), identity_key=None, was_attributed_to='user:nw')

Insert-or-update one *authored* entity of a genre’s own kind; return its id.

The general form of [`upsert_section()`](#nw.ProjectGraph.upsert_section) and its siblings, for a genre
whose authored inputs are not nw’s built-in tiers (a cut-out scene
document, a footage clip). `identity_key` names the body field that
identifies the entity; `None` makes the tier itself the identity (one
entity per project). The id survives every edit, so annotations derived
from the entity go stale when its value changes ([`nw.freshness`](nw.freshness.html.md#module-nw.freshness))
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

Returned by [`Project.read_summary()`](#nw.Project.read_summary). Holds the small facts the user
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
[`parse_ref()`](#nw.parse_ref)); resolving both is the genre’s job, because only it knows
the ordering that gives `cut 4` its meaning.

Raises `KeyError` when nothing resolves (the host answers 404) and
`PermissionError` when it resolves but is not the caller’s (403). Never
let a server path escape in the message.

### *class* nw.ResumptionBrief(\*, title, root, last_session_at=None, gap_seconds=None, recent_decisions=(), downstream_of_last_authored_change=<factory>, last_authored_change_id=None, total_spend_usd=0.0, unrendered_shot_ids=(), suggested_next=<factory>, caveats=<factory>)

Bases: `BaseModel`

A “where we left off” snapshot, returned by [`nw.Project.resumption_brief()`](#nw.Project.resumption_brief).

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
  [`Secrets`](nw.secrets.html.md#nw.secrets.Secrets)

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

fal-storage URL of the audio slice (set by [`prepare_shot()`](#nw.prepare_shot) when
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
via [`nw.renderers.register_strategy()`](nw.renderers.html.md#nw.renderers.register_strategy) (Phase 1b.3) without modifying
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

alias of [`Price`](nw.pricing.html.md#nw.pricing.Price)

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

What [`upgrade_superseded_traces()`](#nw.upgrade_superseded_traces) did (nw#282).

`moved` is the count it has always returned. `left_alone` names each
trace it could have re-recorded but could not (the store write raised),
with the ids of the parents that trace vouches for: the parents a host
must not fill, because their dependents would read `upstream-changed`.
A trace that is already stale (or names a parent that is gone) is not
listed: it was never this function’s to freshen.

### *class* nw.Transform(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

A swappable, costed function from A-annotations to B-annotations.

Implementations usually subclass [`BaseTransform`](#nw.BaseTransform) rather than
satisfying this Protocol directly, but the Protocol is the contract the
registry and orchestrator depend on.

#### execute(project, plan, skeleton, `*`, use_cache=True, force=False, on_failure='halt', unit_instance_id=None, secrets=None)

Run `plan`, complete `skeleton`, write to the graph, return result.

`force=True` bypasses the cache **read** (the “regenerate this”
affordance) and keeps the cache **write**, so a forced re-run stays
reusable instead of billing the next consumer again (nw#72).
`use_cache=False` means “do not touch the cache at all”; pairing it
with `force=True` raises [`CacheModeConflict`](#nw.CacheModeConflict).

`on_failure` selects the failure policy — see `OnFailure`.
`"halt"` is the default so no existing caller changes behaviour.

#### WARNING
`on_failure` is **newer than some implementations**. A Transform
that overrides [`execute()`](#nw.Transform.execute) and predates nw#25 does not accept the
keyword, and this Protocol is `runtime_checkable`, which compares
*method names* and not signatures — so `isinstance` still passes
and the `TypeError` arrives at call time. reelee has ~18 such
overrides (reeleehq/reelee#299 tracks the migration).

Until they are migrated, a caller iterating over arbitrary registered
Transforms should pass `on_failure` only to ones it knows accept
it, or catch `TypeError`. Everything inheriting
[`BaseTransform`](#nw.BaseTransform)’s `execute` — the common case — already
does.

`unit_instance_id` (nw#44) is the same accepts-it-or-not shape,
newer still: `fan_out_execute()` passes a
fan-out unit’s own
`work_item_instance_id()` here, when
accepted, as the precise identity an unproduced-output record is
retired by. Not a Transform’s concern beyond forwarding it to
[`nw.graph.ProjectGraph.add_unproduced_output()`](nw.graph.html.md#nw.graph.ProjectGraph.add_unproduced_output) /
[`add_annotation()`](nw.graph.html.md#nw.graph.ProjectGraph.add_annotation) — [`BaseTransform`](#nw.BaseTransform)
already does.

`secrets` is the third keyword of that shape, and the one that
carries a **credential**: the caller’s per-call, bring-your-own API
key(s), as a read-only `{provider_name: key}` mapping
([`nw.Secrets`](#nw.Secrets); every entry point coerces a plain mapping to
it). It is the one input that is deliberately *not an input* — it
never enters the Plan, the skeleton, provenance, the cache identity,
a run record, the job index or a log line — and a Transform that
spends a caller’s credential reads it here and nowhere else.
`None` (the default, and what every call did before the seam
existed) means “resolve from the process environment”.
`fan_out_execute()` and
[`nw.jobs.enqueue()`](nw.jobs.html.md#nw.jobs.enqueue) pass it accepts-it-or-not, so an override
that has no key to spend never sees it; [`BaseTransform`](#nw.BaseTransform) binds
a [`FAL_SECRET`](nw.secrets.html.md#nw.secrets.FAL_SECRET) as the fal credential for the
duration of the call, and `fan_out_execute` binds it around every
unit whether or not the keyword is accepted. An override that
declares the keyword and is called *directly* receives whatever the
caller passed — run it through [`nw.secrets.as_secrets()`](nw.secrets.html.md#nw.secrets.as_secrets) before
logging or formatting it. See [`nw.secrets`](nw.secrets.html.md#module-nw.secrets).

* **Return type:**
  [`TransformResult`](#nw.TransformResult)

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
[`stamp_transform_identity()`](#nw.stamp_transform_identity) itself; the lock only locks what
passes through it. One that runs a plan there also puts what it does with the
report inside `cost_on_failure`, or a failure says nothing of what
the run cost (nw#313).

#### input_kinds *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]*

Body-schema URIs this Transform reads. The first is the *primary*
kind; the rest are context kinds.

#### is_batch *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

How [`plan()`](#nw.Transform.plan) consumes `inputs.primary`.

`False` (one-to-one): [`plan()`](#nw.Transform.plan) operates on a *single* primary
annotation (`inputs.primary[0]`) — e.g. `beat_to_panel`, one beat in,
one panel out. A caller wanting to apply it across many annotations calls
[`plan()`](#nw.Transform.plan) once per annotation and composes the Plans.

`True` (batch): [`plan()`](#nw.Transform.plan) consumes *all* of `inputs.primary` at
once — e.g. `extract_characters` (every beat → an LLM call) or
`clips_to_animatic` (every clip → one animatic). A caller passes the
whole set in a single [`plan()`](#nw.Transform.plan) call.

This is the property an orchestrator needs to fan a Transform across a
project’s annotations correctly — it can’t be inferred from
`input_kinds`.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Globally-unique identifier in [`transforms`](nw.transforms.html.md#nw.transforms).

#### output_kind *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The body-schema URI this Transform produces.

#### params_model *: [type](https://docs.python.org/3/builtins/functions.html#type)*

Pydantic model class for this Transform’s per-call params;
`type(None)` means no params. On the Protocol — not just
[`BaseTransform`](#nw.BaseTransform) — so anything reading a Transform through the
contract (the capability catalogue, an MCP tool builder, the CLI
dispatcher) can rely on it (nw#27).

#### plan(project, inputs, `*`, params=None)

Build a `falaw.Plan` + skeleton output annotations.

Pure data. No billable calls. The skeleton annotations have provenance
filled in; their bodies’ artifact references are placeholders that
[`execute()`](#nw.Transform.execute) replaces.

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

The outputs of a Transform’s [`execute()`](#nw.Transform.execute).

#### annotations *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[Annotation, ...]*

The completed output annotation(s), as they stand in the project graph.

The annotations this run wrote — unless the Transform declares
`reuse_fresh_outputs` (nw#203): then an output whose fresh equivalent
already exists is returned as that **existing** node and nothing is
written, so its `id` is not the skeleton’s. Read ids from here, never
from the skeleton; which rows this run wrote is [`written`](#nw.TransformResult.written) (and
which it reused, [`reused_ids`](#nw.TransformResult.reused_ids)) — never infer it from skeleton ids
(nw#215).

#### artifacts *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[Artifact, ...]*

The `lacing.Artifact`s produced (images, videos, audio, json …).
Annotations reference these by `artifact_id` in their bodies.

#### blocked *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[FailedOutput](#nw.FailedOutput), ...]*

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
under-count — which is why [`has_unknown_costs`](#nw.TransformResult.has_unknown_costs) is then True (nw#214).

#### failed *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[FailedOutput](#nw.FailedOutput), ...]*

Outputs whose own call failed. Empty unless `on_failure="isolate"`.

#### has_unknown_costs *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

a call that may have
billed had no price, **or a call failed** (priced or not — the vendor may
have billed it, and falaw leaves it out of the sum; nw#214). Carried so
`$0.00` stays distinguishable from “we do not know”, which is the
distinction every cost gate in the federation is required to read.

* **Type:**
  Whether [`cost_usd_actual`](#nw.TransformResult.cost_usd_actual) is a lower bound

#### *property* is_complete *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether every planned output was produced.

#### reused_ids *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[UUID](https://docs.python.org/3/library/uuid.html#uuid.UUID)]*

Ids of the [`annotations`](#nw.TransformResult.annotations) returned as an existing node instead of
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
  The [`annotations`](#nw.TransformResult.annotations) this run wrote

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

Raised by [`ValidationReport.raise_if_failed()`](#nw.ValidationReport.raise_if_failed).

### *class* nw.ValidationReport(target, results=(), elapsed_s=0.0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Everything a [`validate()`](#nw.validate) run produced.

#### target

what was validated.

* **Type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

#### results

one per check that was selected, in the order they were run.

* **Type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`CheckResult`](nw.validation.html.md#nw.validation.CheckResult), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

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
[`clean`](#nw.ValidationReport.clean) for “no failures among the checks that ran”.

#### raise_if_failed()

Return self, or raise [`ValidationError`](#nw.ValidationError) — for a hard gate.

* **Return type:**
  [`ValidationReport`](nw.validation.html.md#nw.validation.ValidationReport)

#### row(target=None)

This report as one row a host shows or gates on (nw#285): `ok` only
when every check RAN and passed; `failed`, and apart from it the two
ways not to run, which say nothing about the media: `could_not_run`
(skipped: a missing binary, an unreadable file) and `errored` (the
check raised); `reasons` for each, `remedies` from the failed
checks’ findings, and the [`summary()`](#nw.ValidationReport.summary). `target` names it (default:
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
[`work_item_instance_id()`](#nw.work_item_instance_id). This property exists to raise a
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

[`stale_verdicts_all()`](#nw.stale_verdicts_all) with the fresh verdicts dropped — the
snapshot counterpart of [`stale_after()`](#nw.stale_after), and the primitive a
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
  * **fn** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Project`](nw.project.html.md#nw.project.Project)], `T`]) – Callable taking a [`Project`](#nw.Project) and returning anything. Use this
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

The [`ProjectStorage`](#nw.ProjectStorage) for a path, a storage, or an `nw.Project`.

A path goes to the first registered resolver that recognises it, else to
[`FolderStorage`](#nw.FolderStorage).

* **Return type:**
  [`ProjectStorage`](nw.storage.html.md#nw.storage.ProjectStorage)

### nw.as_secrets(secrets)

Coerce a caller-supplied mapping to [`Secrets`](#nw.Secrets); empty → `None`.

The nw entry points — `nw.BaseTransform.execute()`,
[`nw.fan_out_execute()`](#nw.fan_out_execute), [`nw.jobs.enqueue()`](nw.jobs.html.md#nw.jobs.enqueue) — run every incoming
`secrets` through this, so below *them* a Transform only ever sees the
redacting type. A Transform that **overrides** `execute` and is called
directly gets whatever the caller passed: an override that logs or
formats its `secrets` should `as_secrets` first (or the caller should
hand it a [`Secrets`](#nw.Secrets)), because a plain `dict` prints its values.

```pycon
>>> as_secrets(None) is None
True
>>> as_secrets({"fal": None}) is None
True
>>> as_secrets({"fal": "k"})
Secrets(<1 redacted: fal>)
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Secrets`](nw.secrets.html.md#nw.secrets.Secrets)]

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
[`nw.freshness`](nw.freshness.html.md#module-nw.freshness) documents as the safe one.)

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
no host registered a locator ([`register_caller_projects_dir()`](#nw.register_caller_projects_dir)) or the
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

`raw` (anything `select()` takes) as a [`ValidationSettings`](#nw.ValidationSettings)
whose every name is a check or a profile, no profile named like a check (it
would silently win), and every placement one of `placements`, when given.
Raises a plain `ValueError` with a readable message otherwise, on write
rather than at the next run.

* **Return type:**
  [`ValidationSettings`](nw.validation.html.md#nw.validation.ValidationSettings)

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
  [`ProjectSummary`](nw.schema.html.md#nw.schema.ProjectSummary)
* **Returns:**
  [`ProjectSummary`](#nw.ProjectSummary) of the cloned project.

### nw.collect_orphan_traces(project_root)

Drop verifying traces whose target annotation no longer exists.

The backstop for deletion paths that do not (or cannot) go through
`remove_annotations_with_traces()` — a direct `store.remove`, an
external tool, history from before deletions collected traces (nw#36).
Walks every store under the project; a trace is an orphan when its
`for_annotation_id` resolves in **none** of them. Idempotent, and safe
to run as routine maintenance: an orphaned trace is never consulted by
[`nw.freshness`](nw.freshness.html.md#module-nw.freshness), so removing it changes no freshness answer.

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
  [`ComposeReport`](nw.inspect.html.md#nw.inspect.ComposeReport)

### nw.cost_records(plan)

The JSON-able per-call cost rows nw persists in a decision payload.

A serialized call cannot be re-quoted from `application` and
`arguments` alone — the quantity hints that priced it are estimator-only
and never reach the wire arguments. Carrying `cost_basis` alongside the
frozen figure is what makes the row re-quotable later by
[`quote_from_cost_records()`](#nw.quote_from_cost_records).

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

The *create*-counterpart to [`resolve_genre()`](#nw.resolve_genre) (params) + [`initialize_genre()`](#nw.initialize_genre)
(seed): resolve → the genre’s factory (create in the caller’s space) → initialize.
**All-or-nothing** — if seeding fails the just-created project is rolled back (its
folder removed) and the error re-raised. Returns the factory’s JSON-able info (minus
the live `project`) plus the resolved `{genre, template, params}` envelope, so the
caller can immediately address the new project (e.g. by `project_id`). The same
envelope is **persisted on the project** by the initialize step (nw#32) — under the
all-or-nothing guarantee, since a failure there rolls the whole create back — so the
association survives this call returning; read it back via
[`nw.Project.resolved_genre()`](#nw.Project.resolved_genre).

`projects_dir` is the **placement**: the directory to create the project folder
in, so a host that will *serve* the project can put it where its own resolver
looks. `None` (the default) leaves placement to the genre’s app, which is the
pre-placement behaviour. Ask [`can_place_genre_project()`](#nw.can_place_genre_project) first, or handle the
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
    payload with [`plan_from_cost_records()`](#nw.plan_from_cost_records).
  * **pricers** ([`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), `Pricer`]) – Pricing rules by `falaw.CostBasis.pricer`. The seam for
    a caller with reconciled numbers of their own; see
    `falaw.reprice.Pricer`.
* **Return type:**
  [`PlanQuote`](nw.pricing.html.md#nw.pricing.PlanQuote)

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
contract as [`nw.freshness.stale_verdicts()`](nw.freshness.html.md#nw.freshness.stale_verdicts). The closure used to be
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
cost without any uploads. For the real run, call [`prepare_shot()`](#nw.prepare_shot) with
`upload=True` and [`plan_render_shot()`](#nw.plan_render_shot) again.

* **Parameters:**
  * **prep** ([`ShotPreparation`](nw.workflow.html.md#nw.workflow.ShotPreparation)) – The [`ShotPreparation`](#nw.ShotPreparation) the Plan was built for.
  * **plan** (`Plan`) – A `falaw.Plan` (typically from [`plan_render_shot()`](#nw.plan_render_shot)).
  * **on_event** – Optional event subscriber forwarded to the falaw call layer.
  * **use_cache** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default), routes via `cached_call_fal` so
    cache hits skip the network.
  * **project** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Project`](nw.project.html.md#nw.project.Project)]) – Optional [`Project`](#nw.Project). When given, a render-decision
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
on [`Transform.execute()`](#nw.Transform.execute): `force` skips the cache **read** and keeps
the **write**, so re-forcing a 200-unit fan-out does not orphan 200 paid
results (nw#72). `use_cache=False, force=True` raises
`CacheModeConflict` **before the first unit runs**:
it is a contradiction decidable from the arguments alone, so it does not
get the degradation above — filing one programming error as N identical
failed rows is only the lesser evil for the shapes that cannot be checked
up front.

`secrets` — the caller’s per-call credentials ([`nw.Secrets`](#nw.Secrets);
any mapping is coerced) — reaches each unit two ways, so no registered
Transform can silently bill the server’s key. It is **passed** to
`execute` when the implementation declares the keyword (the same
accepts-it-or-not seam as `on_failure` and `unit_instance_id`), and it
is **bound** around every unit regardless — a `"fal"` secret is the fal
credential for the call ([`nw.secrets.using_secrets()`](nw.secrets.html.md#nw.secrets.using_secrets)) even for an
override that predates the seam. It reaches nothing else: not the units,
not the run record ([`FanOutResult.to_record()`](#nw.FanOutResult.to_record); a failing unit’s
`reason` is redacted), not a log line.

Units run inside one [`nw.freshness.freshness_pass()`](nw.freshness.html.md#nw.freshness.freshness_pass), so a Transform
that declares `reuse_fresh_outputs` walks freshness once for the whole
fan-out, not once per unit, until a unit writes (nw#209).

Units run **sequentially**. Concurrency *within* a unit is falaw’s
(`execute_plan_isolated` bounds it); concurrency *across* units is the
deferred-scheduler work nw#26 explicitly scopes out, and nothing here
forecloses it — units are planned independently and the result is
order-aligned, not order-dependent.

* **Return type:**
  [`FanOutResult`](#nw.FanOutResult)

### nw.fan_out_plan(transform, project, items, `*`, inputs_for, params=None)

Plan one Transform across `items` — each unit an ordinary `plan()` call.

`inputs_for` maps a work item to the [`TransformInputs`](#nw.TransformInputs)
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
  [`FanOutPlan`](#nw.FanOutPlan)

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
  classification [`stale_verdicts_all()`](#nw.stale_verdicts_all) gives it. Ids are not enough:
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
in a single call to share the walk. Inside a [`freshness_pass()`](#nw.freshness_pass), the
tier reads and the walk are shared **across calls** too, until the next
write. Read-only: nothing is written.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[`Annotation`], [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.fresh_ids(project_root)

The ids of every annotation in the project the snapshot walk verifies
fresh (parentless ones included: they are never stale) — nw#222.

Inside a [`freshness_pass()`](#nw.freshness_pass), answered from the pass’s held walk,
taking it when none is held yet, so a host choosing among candidates
(“the current episode”, “the freshest take”) shares the one walk its
[`fresh_equivalents()`](#nw.fresh_equivalents) lookups use, and a write drops both. Outside a
pass, one walk per call. The set is shared within the pass: do not rely on
mutating it (it is a `frozenset`).

Parentless rows are in it too (imports, and nw’s sidecars: verifying
traces, unproduced-output records, the genre envelope), since nothing can
make them stale: use it for membership (“is this candidate fresh?”), not
as an inventory of fresh outputs.

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`UUID`](https://docs.python.org/3/library/uuid.html#uuid.UUID)]

### nw.freshness_pass()

Share one freshness walk across many [`fresh_equivalents()`](#nw.fresh_equivalents) lookups.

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

- every write-open of [`ProjectGraph`](nw.graph.html.md#nw.graph.ProjectGraph) (`add_annotation`
  and every entity upsert, `remove_annotation`, `backfill_traces`,
  a genre spec’s entity sync). Unproduced-output records (nw#44) do not:
  they are parentless sidecars no node derives from, at a tier no lookup
  reads;
- [`remove_annotations_with_traces()`](nw.graph.html.md#nw.graph.remove_annotations_with_traces) (also a storyboard
  re-save);
- [`nw.rewrite_values()`](#nw.rewrite_values).

[`collect_orphan_traces()`](nw.graph.html.md#nw.graph.collect_orphan_traces) does not: an orphan trace is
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
[`Genre.to_dict()`](#nw.Genre.to_dict) for the entry shape.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### nw.genre_limits(genre_slug)

The limits registered for `genre_slug` (`{}` if none); a copy.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.genre_op(genre_slug, name)

The op `name` of `genre_slug`; [`UnknownGenreOpError`](#nw.UnknownGenreOpError) naming the known.

* **Return type:**
  [`GenreOp`](#nw.GenreOp)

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
nothing about Python; an app registers one with [`register_genre()`](#nw.register_genre).

* **Return type:**
  [`Genre`](#nw.Genre)

### nw.get_strategy(name)

Look up a strategy by name; raises if unknown.

* **Return type:**
  [`Strategy`](nw.renderers.html.md#nw.renderers.Strategy)

### nw.get_transform(name)

Look up a Transform instance by name; raises with the known names.

* **Return type:**
  [`Transform`](#nw.Transform)

### nw.has_genre_project_factory(slug)

True iff a plugged-in project factory is registered for `slug`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### nw.initialize_genre(genre, project, `*`, template=None, params=None)

Seed a freshly-created `project` for `genre` (+ optional `template`).

The side-effecting apply-counterpart to [`resolve_genre()`](#nw.resolve_genre). Dispatches to
the genre’s registered initializer ([`register_genre_initializer()`](#nw.register_genre_initializer)) when
one exists; **when none is registered this is a no-op** — the correct default
for a genre that seeds nothing on create (e.g. one whose preset is applied at
render time).

`params` is the resolved creation params (from [`resolve_genre()`](#nw.resolve_genre)); when
`None` it is resolved from the genre’s `template`/`defaults` here, so
`initialize_genre(genre, project)` seeds a project in the genre’s defaults in
one call. Raises [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError) on an unknown genre or — **uniformly** — an
unknown `template` slug (matching [`resolve_genre()`](#nw.resolve_genre)).

**The envelope is persisted** (nw#32): after the initializer succeeds (or
no-ops), the resolved `{genre, template, params}` is recorded on the
project’s graph — so “what genre is this project?” stays answerable after
this call returns, on the host-creates path exactly as on
[`create_genre_project()`](#nw.create_genre_project)’s. Written *after* the seed on purpose: a
recorded envelope certifies a completed initialization, never a failed
one. A `project` stand-in without a `graph` (a test double, a
factory that returns no live project) skips the recording; read it back
via [`nw.Project.resolved_genre()`](#nw.Project.resolved_genre).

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
([`as_project_storage()`](#nw.as_project_storage)), so a genre’s own layout is respected. Cheap,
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
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Check`](nw.validation.html.md#nw.validation.Check), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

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

`project_root` may also be a [`nw.storage.ProjectStorage`](nw.storage.html.md#nw.storage.ProjectStorage) (or a
path one of its registered resolvers recognises), in which case its own
scopes are walked.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[`IntervalAnnotationStore`]]

### nw.own_inputs_current(project_root, ids)

Of `ids`, those whose own recorded inputs still match the current ones.

One step, where [`stale_verdicts_all()`](#nw.stale_verdicts_all) follows the whole chain: a parent
that is itself out of date does not count against the row, only one whose
value differs from what the row recorded, or that is gone. (An artifact
parent’s id is the digest of its content, so it never differs, and it is not
looked up.) Left out of the answer: a row that cannot be verified (no trace,
an unknown time), one with no parents, and an id the project does not have.
Rows of a provenance cycle, which [`stale_verdicts_all()`](#nw.stale_verdicts_all) calls stale, can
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
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Check`](nw.validation.html.md#nw.validation.Check), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)], [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### Examples

```pycon
>>> plan_checks(())
()
```

### nw.plan_from_cost_records(records)

Rebuild a re-quotable `falaw.Plan` from [`cost_records()`](#nw.cost_records) rows.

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

Dispatches on `prep.shot.render_strategy` via [`nw.renderers`](nw.renderers.html.md#module-nw.renderers).

* **Parameters:**
  * **prep** ([`ShotPreparation`](nw.workflow.html.md#nw.workflow.ShotPreparation)) – A [`ShotPreparation`](#nw.ShotPreparation) from [`prepare_shot()`](#nw.prepare_shot).
  * **quality** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Default quality tier passed to the strategy.
  * **model_overrides** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Optional mapping of strategy-step → model_id, e.g.
    `{"avatar": "fal-ai/bytedance/omnihuman/v1.5"}` to bypass the
    default avatar model. The keys understood by each strategy are
    documented on the strategy itself.
* **Return type:**
  `Plan`
* **Returns:**
  A `falaw.Plan`. Caller can inspect `plan.total_cost_usd` and
  decide whether to run it with [`execute_render()`](#nw.execute_render), which refuses a plan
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
  * **project** ([`Project`](nw.project.html.md#nw.project.Project)) – An [`nw.Project`](#nw.Project) instance.
  * **shot_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The shot’s id, as in `project.read_spec().shots[*].id`.
  * **upload** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – When True (default), upload local files to fal-storage and
    populate the `*_url` fields. When False, only the local paths
    are populated.
* **Return type:**
  [`ShotPreparation`](nw.workflow.html.md#nw.workflow.ShotPreparation)
* **Returns:**
  A [`ShotPreparation`](#nw.ShotPreparation) with local paths (and URLs if `upload`)
  ready to plan.

### nw.project_genre(project, `*`, fallback=None)

The `{genre, template, params}` envelope `project` was created as,
read **without opening its graph** (nw#223); `None` when it has none.

`project` is a path, a storage or an `nw.Project`. Reads the mirror
[`nw.graph.ProjectGraph.set_genre_envelope()`](nw.graph.html.md#nw.graph.ProjectGraph.set_genre_envelope) writes beside the graph,
so a host classifying N projects in a listing pays N small document reads,
not N graph opens (any of which can fail on a locked or corrupt graph).
[`nw.Project.resolved_genre()`](#nw.Project.resolved_genre) stays the authoritative read, and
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

The read-back half of [`cost_records()`](#nw.cost_records). `None` or a non-sequence
(a payload that recorded no calls at all) yields an empty plan’s quote —
`total_usd == 0.0`, `status == "unchanged"` — because “no calls” is a
known zero, not an unknown.

* **Return type:**
  [`PlanQuote`](nw.pricing.html.md#nw.pricing.PlanQuote)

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
it — not the calls’ sum — is reported as [`PlanQuote.as_of_total_usd`](#nw.PlanQuote.as_of_total_usd).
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
  [`PlanQuote`](nw.pricing.html.md#nw.pricing.PlanQuote)

### nw.quoted_price(raw)

A quoter’s answer as a price: USD (a number), an [`nw.PlanQuote`](#nw.PlanQuote) (its
`total_usd`), or `None`. Anything that is not a finite, non-negative number
is unknown, never free: a price we could not read is not a price.

```pycon
>>> quoted_price(0.25), quoted_price(None).status, quoted_price(float("nan")).status
(Price(total_usd=0.25, status='quoted'), 'unknown', 'unknown')
>>> quoted_price(-1.0).status, quoted_price(True).status, quoted_price(10**400).status
('unknown', 'unknown', 'unknown')
```

* **Return type:**
  [`Price`](nw.pricing.html.md#nw.pricing.Price)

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
projects (the `projects_dir` it passes to [`create_genre_project()`](#nw.create_genre_project)); returns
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

Register a [`Genre`](#nw.Genre) under its `slug`; returns it for inline use.

```pycon
>>> g = register_genre(Genre(slug="doctest_demo", title="Demo"))
>>> get_genre("doctest_demo").title
'Demo'
>>> "doctest_demo" in list_genres()
True
>>> del genres["doctest_demo"]  # keep the shared registry clean
```

* **Return type:**
  [`Genre`](#nw.Genre)

### nw.register_genre_initializer(slug, initializer)

Register an initializer for a genre slug; returns it for inline use.

Called by the genre’s owning app. `initializer(genre, template, project,
params) -> None` seeds a freshly-created project for the chosen genre/template
(see `GenreInitializer` for the side-effect contract);
[`initialize_genre()`](#nw.initialize_genre) dispatches to it. Independent of genre \*registration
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
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Genre`](#nw.Genre), [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Project`](nw.project.html.md#nw.project.Project), [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### nw.register_genre_limits(genre_slug, limits)

Register the numeric limits a genre’s operations enforce; returns them as a dict.

Called once by the genre’s **owning app**, beside [`register_genre_ops()`](#nw.register_genre_ops). A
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
serve the genre’s project operations via [`genre_ops()`](#nw.genre_ops) without importing the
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
its projects via [`create_genre_project()`](#nw.create_genre_project) without knowing its storage. See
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
payload; [`resolve_genre()`](#nw.resolve_genre) adds the `{genre, template, params}` envelope.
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
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Genre`](#nw.Genre), [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]], [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### nw.register_project_storage(name, resolver)

Register a resolver that recognises a genre’s project folders.

The resolver gets a resolved folder path and returns the
[`ProjectStorage`](#nw.ProjectStorage) for it, or `None` when the folder is not one of
its projects. It must be cheap and must not write: hosts call it for every
project they list.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)], [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`ProjectStorage`](nw.storage.html.md#nw.storage.ProjectStorage)]]

### nw.register_strategy(name, impl)

Register a strategy. Returns `impl` so it can be used inline.

* **Return type:**
  [`Strategy`](nw.renderers.html.md#nw.renderers.Strategy)

### nw.register_transform(name, impl=None, `*`, tags=())

Register a Transform under `name`. Two forms:

Direct — pass an instance:

```default
register_transform("clips_to_animatic.ffmpeg", ClipsToAnimatic())
```

Decorator — decorate a class; it is instantiated and the *instance* is
registered (so [`get_transform()`](#nw.get_transform) always returns something callable),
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
  [`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`Transform`](#nw.Transform), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`type`](https://docs.python.org/3/builtins/functions.html#type)], [`type`](https://docs.python.org/3/builtins/functions.html#type)]]

### nw.require_fields(cls, fields, `*`, remedy='upgrade nw')

Raise [`NwTooOldError`](#nw.NwTooOldError) unless `cls` accepts every keyword in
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
chosen [`Template`](#nw.Template)’s `params` when `template` is given, else the genre’s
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
([`register_genre_resolver()`](#nw.register_genre_resolver)) when one exists, else from the generic
[`resolve_defaults()`](#nw.resolve_defaults) (the template’s params, or the genre’s `defaults`).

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

`project` is a path, a [`ProjectStorage`](nw.storage.html.md#nw.storage.ProjectStorage) or an
[`nw.Project`](#nw.Project); `marker` a slug (`MARKER_PATTERN`).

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
`settings`’ placement (a [`ValidationSettings`](#nw.ValidationSettings), its dict, or a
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
  * **project** ([`Project`](nw.project.html.md#nw.project.Project)) – The [`nw.Project`](#nw.Project).
  * **shot_id** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The shot id.
  * **freeze_sample_fps** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – How many frames per second to extract for the
    freeze detector (default 4 fps; a freeze must hold across at
    least two consecutive samples to count).
  * **duration_tolerance_s** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Acceptable difference between actual and
    target duration before flagging.
* **Return type:**
  [`ShotReport`](nw.inspect.html.md#nw.inspect.ShotReport)
* **Returns:**
  A [`ShotReport`](#nw.ShotReport).

### nw.stage_overview(genre, project, `*`, quote=None, active_transforms=())

The one JSON-able answer: stages with state and price, “Step N of M”, and the
total still to spend. `genre` is an [`nw.Genre`](#nw.Genre) or its slug.

`step` is the 1-based position of the first stage not `done` (`of` when all
are). `remaining_total_usd` sums the price of every stage not `done` and is
`None` when any of them is unknown.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### nw.stage_prices(stages, quote=None)

Compose each stage’s price now. `quote(stage)` returns USD, an
[`nw.PlanQuote`](#nw.PlanQuote) (its `total_usd`), or `None`; no `quote` means every
paid stage is unknown. A raising quoter is unknown too: a price we could not
work out is not a price.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Price`](nw.pricing.html.md#nw.pricing.Price)]

### nw.stage_states(stages, project, `*`, active_transforms=())

Where `project` stands in each of `stages`, read from its graph.

`project` is anything the graph surfaces accept (a path, a storage, a
`nw.Project`). `active_transforms` are transform names with a job running
now, which the graph cannot know; a stage that owns one is `in_progress`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`StageState`](nw.stages.html.md#nw.stages.StageState)]

### nw.stale_after(project_root, changed_id)

Return every annotation that `changed_id` actually invalidated.

The freshness operation. `changed_id`’s descendants are walked and each
is checked against the upstream value digests it recorded when it was
written ([`nw.bodies.verifying_trace`](nw.bodies.verifying_trace.html.md#module-nw.bodies.verifying_trace)). A descendant whose recorded
inputs still match the current ones is **not** returned — that is the
early cutoff, and it is why this is not `descendants_of` under another
name. The full rule, and the four things it deliberately does not catch,
are in this module’s docstring.

The returned list does NOT include `changed_id` itself (it is the source
of the change, not a stale derivative).

`descendants_of` is unchanged and still answers the reachability
question — “what is downstream of this?” is legitimate and the two verbs
are no longer synonyms. Use [`stale_verdicts()`](#nw.stale_verdicts) when you need the
*reason* a given annotation is in (or out of) this set.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[`Annotation`]

### nw.stale_verdicts(project_root, changed_id)

Classify every annotation downstream of `changed_id`.

The explained form of [`stale_after()`](#nw.stale_after): one verdict per reachable
annotation, stale or not, in a deterministic order (generation time, then
id). `changed_id` itself is never included — it is the source of the
change, not a derivative of it.

Use this when the *number* is being questioned. `stale_after` is the
same walk with the fresh verdicts dropped;
[`stale_verdicts_all()`](#nw.stale_verdicts_all) is the same classification with no
`changed_id` — the whole-project snapshot.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`FreshnessVerdict`](nw.freshness.html.md#nw.freshness.FreshnessVerdict)]

### nw.stale_verdicts_all(project_root)

Classify every derived annotation in the project — the snapshot form.

The question a freshness *indicator* asks: “what is stale in this
project right now?”, with no `changed_id` to anchor on. Same
verifying-trace classification as [`stale_verdicts()`](#nw.stale_verdicts), over a wider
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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`FreshnessVerdict`](nw.freshness.html.md#nw.freshness.FreshnessVerdict)]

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
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Check`](nw.validation.html.md#nw.validation.Check), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### nw.summarize_all(roots)

Convenience: return a [`ProjectSummary`](#nw.ProjectSummary) for each project.

Equivalent to `apply_to_projects(roots, lambda p: p.read_summary())`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ProjectSummary`](nw.schema.html.md#nw.schema.ProjectSummary)]

### nw.transform_catalog()

Every registered Transform as a JSON-able capability entry (sorted by name).

The typed-capability surface an HTTP route / MCP tool builder / agent
serves or selects from, mirroring [`nw.genre_catalog()`](#nw.genre_catalog) (nw#28): a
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

Forget that `marker` ran, so the next [`rewrite_values()`](#nw.rewrite_values) with it scans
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

[`PlanQuote.repriced`](#nw.PlanQuote.repriced) is an empty `falaw.RepricedPlan`: there
were no calls to diff. Read [`PlanQuote.reason`](#nw.PlanQuote.reason) for what went wrong.

```pycon
>>> q = unquotable("params['plan'] is not a falaw Plan")
>>> q.status, q.total_usd, q.has_unknown_costs
('unknown', None, True)
```

* **Return type:**
  [`PlanQuote`](nw.pricing.html.md#nw.pricing.PlanQuote)

### nw.unreachable_row(target, names, why)

The row ([`ValidationReport.row()`](#nw.ValidationReport.row)’s shape) for a target nothing could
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

Per trace: an entry equal to [`upstream_entry()`](nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.upstream_entry)
today (digest and `excluded_paths` together) is kept; one whose recorded
digest still describes the parent
([`digest_vouches()`](nw.bodies.verifying_trace.html.md#nw.bodies.verifying_trace.digest_vouches) under the entry’s scheme
and exclusions) is re-recorded as `upstream_entry` records it; any other
entry means the trace is already stale, and it is left alone (never
blessed). So a fresh dependent stays fresh and a stale one stays stale.

Why: a trace recorded under an old scheme digests the whole body, so a later
fill of a `Derived` field (a panel image’s `asset_id`) reads as an
upstream change, and each host repaired that per write (reelee’s
`_upgrade_traces`). Run once per project, it never meets the fill.

Idempotent; with `marker` (the default) it runs at most once per project,
under the same lock and marker discipline as [`rewrite_values()`](#nw.rewrite_values);
`marker=None` runs every time.

Returns the count of traces moved (`int`). A trace whose store write
raises is logged and left as it is; `report=True` returns a
[`TraceUpgradeReport`](#nw.TraceUpgradeReport) instead, naming each such trace and its parent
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
  * **checks** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Check`](nw.validation.html.md#nw.validation.Check)]) – names or [`Check`](#nw.Check) objects. Requirements are pulled in
    automatically. Empty means empty: validation is placed, never
    assumed.
  * **max_workers** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – concurrency within a wave.
  * **on_error** ([`Literal`](https://docs.python.org/3/library/typing.html#typing.Literal)[`'report'`, `'raise'`]) – `"report"` records a raising check as an errored
    [`CheckResult`](#nw.CheckResult) and carries on, so one broken plugin cannot
    hide the findings of the other nine. `"raise"` is for developing
    a check.
* **Return type:**
  [`ValidationReport`](nw.validation.html.md#nw.validation.ValidationReport)
* **Returns:**
  A [`ValidationReport`](#nw.ValidationReport). Note that `report.ok` is `False` when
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

A gate’s refusal for report rows ([`ValidationReport.row()`](#nw.ValidationReport.row),
[`unreachable_row()`](#nw.unreachable_row)), or `None` when every row is ok. Names each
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

| [`freshness`](nw.freshness.html.md#module-nw.freshness)                     | Freshness with **early cutoff** — what is *actually* out of date.                                                               |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------|
| [`inspect`](nw.inspect.html.md#module-nw.inspect)                         | QA helpers — typed reports about rendered shots.                                                                                |
| [`checks`](nw.checks.html.md#module-nw.checks)                           | The checks nw itself ships — a small, honest default menu.                                                                      |
| [`atomic_io`](nw.atomic_io.html.md#module-nw.atomic_io)                     | Small-file IO that a concurrent reader can never catch half-done (nw#243, nw#260).                                              |
| [`batches`](nw.batches.html.md#module-nw.batches)                         | nw.batches — many jobs, one handle: submit / status / wait / output / cancel.                                                   |
| [`bodies`](nw.bodies.html.md#module-nw.bodies)                           | Body schemas for nw's project-graph annotations.                                                                                |
| [`compat`](nw.compat.html.md#module-nw.compat)                           | What a plugin built against a newer nw checks before it registers (nw#164).                                                     |
| [`delivery`](nw.delivery.html.md#module-nw.delivery)                       | What a genre hands back when a human wants to *hold* what it made.                                                              |
| [`experiment`](nw.experiment.html.md#module-nw.experiment)                   | Experiment helpers — clone projects, apply operations across siblings.                                                          |
| [`genres`](nw.genres.html.md#nw.genres)                                  | A typed dict-backed plugin registry.                                                                                            |
| [`graph`](nw.graph.html.md#module-nw.graph)                             | The project annotation graph — read/write helpers + reelee-style traversals.                                                    |
| [`graph_backend`](nw.graph_backend.html.md#module-nw.graph_backend)             | Config-driven backend selection for nw's annotation graph stores.                                                               |
| [`jobs`](nw.jobs.html.md#module-nw.jobs)                               | nw.jobs — a project-scoped async **job** facade over `au`.                                                                      |
| [`media_catalog`](nw.media_catalog.html.md#module-nw.media_catalog)             | Make a genre project's media *retrievable* from its host — the host's artifact catalog.                                         |
| [`media_store`](nw.media_store.html.md#module-nw.media_store)                 | One content-addressed blob store per user, shared by every genre and host (nw#95).                                              |
| [`migrate`](nw.migrate.html.md#module-nw.migrate)                         | Idempotent migration: project.json (sections/shots/refs) → lacing graph.                                                        |
| [`paths`](nw.paths.html.md#module-nw.paths)                             | Turning a caller-editable id into a file name that cannot leave its directory.                                                  |
| [`pricing`](nw.pricing.html.md#module-nw.pricing)                         | Re-quoting a persisted plan at today's rates (nw#74).                                                                           |
| [`project`](nw.project.html.md#module-nw.project)                         | Project facade: a folder on disk → typed reads, typed writes, typed summary.                                                    |
| [`renderers`](nw.renderers.html.md#module-nw.renderers)                     | Render strategies — pluggable, plan-producing, **shot-typed**.                                                                  |
| [`rewrite`](nw.rewrite.html.md#module-nw.rewrite)                         | nw.rewrite — change stored annotation bodies without making dependents stale.                                                   |
| [`schema`](nw.schema.html.md#module-nw.schema)                           | Schema for an nw project — narrative-workflow SSOT data shapes.                                                                 |
| [`script_segmentation`](nw.script_segmentation.html.md#module-nw.script_segmentation) | `nw.script_segmentation` — narrow LLM-backed helper that converts a free-form script into a list of storyboard-panel proposals. |
| [`secrets`](nw.secrets.html.md#module-nw.secrets)                         | Execution secrets — credentials that reach `execute` and nothing else.                                                          |
| [`stages`](nw.stages.html.md#module-nw.stages)                           | Stages: the plain-English steps of a kind of production, owned by the engine (reelee#458).                                      |
| [`storage`](nw.storage.html.md#module-nw.storage)                         | Where a project's state lives: the project-storage seam (nw#101).                                                               |
| [`testing`](nw.testing.html.md#module-nw.testing)                         | Test helpers nw ships for its consumers (hosts, genres, plugins).                                                               |
| [`text_sync`](nw.text_sync.html.md#module-nw.text_sync)                     | Does a synced text track match the audio it describes? (nw#287)                                                                 |
| [`transforms`](nw.transforms.html.md#nw.transforms)                          | A typed dict-backed plugin registry.                                                                                            |
| [`validation`](nw.validation.html.md#module-nw.validation)                   | Pluggable validation of finished work — the seam, not the checks.                                                               |
| [`workflow`](nw.workflow.html.md#module-nw.workflow)                       | Workflow: prepare → plan → execute, for a **video shot**.                                                                       |
