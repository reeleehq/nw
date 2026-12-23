"""Transforms — the unified, swappable "A-annotation → B-annotation" step.

A :class:`Transform` generalizes :class:`nw.renderers.Strategy`: where a
Strategy turns a prepared *shot* into a rendered clip, a Transform turns any
input annotation(s) into any output annotation(s). Every "A → B" arrow in an
audiovisual workflow — screenplay → treatment, beat → storyboard panel, panel
→ image, clips → animatic, shot → rendered clip — is a Transform.

Two-phase, mirroring ``nw.workflow`` (prepare → plan → execute):

1. :meth:`Transform.plan` — *pure data*. Returns a :class:`falaw.Plan` plus
   *skeleton* output annotations. The skeletons already carry provenance
   (``was_derived_from`` points at the inputs), so even a dry-run plan
   inspection shows what will be produced and from what. No billable calls.
2. :meth:`Transform.execute` — runs the Plan via ``falaw.execute_plan``,
   completes the skeleton annotations with real artifact references, writes
   them to the project graph, and returns a :class:`TransformResult` with
   *actual* cost and cache savings.

**Reusing a fresh output is opt-in** (nw#203): a Transform that declares
``reuse_fresh_outputs = True`` does not write a completed output whose
*fresh equivalent* is already in the graph — same tier, schema, reference,
annotation parents and value, verified fresh
(:func:`nw.freshness.fresh_equivalents`) — and returns that existing node
instead, so re-running on unchanged inputs adds nothing. Its
``result.annotations[i].id`` may then differ from the skeleton's: a caller
that deletes or re-ids returned rows must touch only ``result.written`` (the
reused ids are ``result.reused_ids``, nw#215), or it destroys a live node it
did not create. Off by default for exactly that reason. An overriding
``execute`` that returns a node it did not write owes the same report.

``execute``'s two cache knobs are a read half and a write half, not one
switch: ``force=True`` skips the cache **read** and keeps the **write** (so a
"regenerate this" run stays reusable instead of billing the next consumer
again), while ``use_cache=False`` means "do not touch the cache at all".
:mod:`nw.transforms._cache_mode` owns the mapping onto falaw's
``(use_cache, refresh)`` and refuses the one pair that has no meaning (nw#72).

Transforms are registered with an :class:`xdol.Registry` keyed by name, so
apps (``reelee``, ``muvid``, …) add their own without modifying ``nw``.

Applying one Transform across N units — a **fan-out** — goes through
:mod:`nw.transforms.fanout` (nw#26): PDG-shaped :class:`WorkItem`\\ s with a
mandatory semantic ``mapping_key``, instance ids as a pure function of
``(transform_name, mapping_key)``, the ``generate_when`` static/dynamic
declaration, and per-unit failure isolation. Its module docstring is the
spec.

A caller's **credentials** — a bring-your-own API key — reach
:meth:`Transform.execute` through ``secrets=`` (:mod:`nw.secrets`), passed
accepts-it-or-not like ``on_failure``, and reach nothing that persists: not
the Plan, the skeleton, provenance, a cache key, a run record or a log line.
That module's docstring is the spec for the invariant.

Naming convention for ``Transform.name``::

    <from_kind>_to_<to_kind>[.<flavor>[.<variant>]]
    e.g. "beat_to_panel.llm.default", "panel_to_image.fal.flux_kontext",
         "shot_to_render_result.fal.lipsync"

Most Transforms subclass :class:`BaseTransform` (which supplies a default
:meth:`~BaseTransform.execute`) and override only :meth:`~BaseTransform.plan`
plus the class-level ``name`` / ``input_kinds`` / ``output_kind`` /
``params_model`` attributes.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, replace
from pathlib import Path
from collections.abc import Mapping, Sequence
from typing import Callable, Literal, Optional, Protocol, runtime_checkable
from uuid import UUID

from pydantic import BaseModel
from xdol import Registry

from falaw import Plan, execute_plan_isolated
from lacing import Annotation, Artifact

from nw.secrets import (
    FAL_SECRET,
    Secrets,
    as_secrets,
    failure_text,
    redact,
    redact_exception,
    using_secrets,
)
from nw.transforms._cache_mode import CacheModeConflict, resolve_cache_mode
from nw.transforms.costs import cost_on_failure, report_cost
from nw.transforms.fanout import (
    DFLT_GENERATE_WHEN,
    WORK_ITEM_NAMESPACE,
    FanOutItemResult,
    FanOutPlan,
    FanOutResult,
    FanOutUnit,
    GenerateWhen,
    UnitStatus,
    WorkItem,
    fan_out_execute,
    fan_out_plan,
    work_item_instance_id,
)


# ---------------------------------------------------------------------------
# Input / output bundles  (frozen dataclasses — matches nw.ShotPreparation
# and falaw.Plan; Pydantic is reserved for wire-validated annotation bodies)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TransformInputs:
    """The annotations a Transform consumes.

    ``primary`` is the subject of the operation — a single-element tuple for
    one-to-one Transforms, many for batch Transforms (e.g. ``clips_to_animatic``
    consumes every clip). ``context`` is side material keyed by kind name, so
    a Transform that declares ``input_kinds=(beat, character-ref)`` receives
    the Beat in ``primary`` and the CharacterRefs in ``context["character-ref"]``.
    """

    primary: tuple[Annotation, ...]
    context: dict[str, tuple[Annotation, ...]] = field(default_factory=dict)


DFLT_IMPL_VERSION = "1"
"""The ``impl_version`` every Transform starts at.

Doubles as the omit-if-default sentinel for the cache salt: at this value
:func:`stamp_transform_identity` stamps nothing, so every falaw cache key
and cassette ever issued stays byte-identical. The first real bump is the
first salt (nw#27)."""

OnFailure = Literal["halt", "isolate"]
"""What a Transform does when one of its calls fails.

``"halt"`` — the default and the historical behaviour: stop at the first
failure and re-raise it, writing nothing to the graph.

``"isolate"`` — run what can be run, write every success to the graph, and
report the rest. The policy to use for a **fan-out**: with 200 panels, one
rate-limited call discarding 199 paid renders is the failure mode this exists
to prevent.
"""


@dataclass(frozen=True, slots=True)
class FailedOutput:
    """An output annotation that was planned but never produced.

    Carries the *skeleton* rather than an id because the skeleton is what the
    caller planned and what a retry would re-submit — and because a UI needs its
    body to say which panel is missing, not just that something is.
    """

    skeleton: Annotation
    """The annotation that would have been completed."""

    status: str
    """``"failed"`` (its own call failed) or ``"blocked"`` (an upstream one did)."""

    reason: str = ""
    """Human-readable cause, from falaw. Renders as *"skipped: upstream panel 47
    was filtered"* rather than an unexplained hole."""

    error: Optional[BaseException] = None
    """The original exception, for a caller that classifies on falaw's typed
    hierarchy (``FalRateLimited`` is worth retrying; ``FalAccountLocked`` is not)."""

    blocked_by: tuple[int, ...] = ()
    """Indices of the calls whose failure blocked this one."""


@dataclass(frozen=True, slots=True)
class TransformResult:
    """The outputs of a Transform's :meth:`~Transform.execute`."""

    annotations: tuple[Annotation, ...]
    """The completed output annotation(s), as they stand in the project graph.

    The annotations this run wrote — unless the Transform declares
    ``reuse_fresh_outputs`` (nw#203): then an output whose fresh equivalent
    already exists is returned as that **existing** node and nothing is
    written, so its ``id`` is not the skeleton's. Read ids from here, never
    from the skeleton; which rows this run wrote is :attr:`written` (and
    which it reused, :attr:`reused_ids`) — never infer it from skeleton ids
    (nw#215)."""

    artifacts: tuple[Artifact, ...] = ()
    """The ``lacing.Artifact``\\ s produced (images, videos, audio, json …).
    Annotations reference these by ``artifact_id`` in their bodies."""

    cost_usd_actual: float = 0.0
    """USD billed during execution, over the calls that **succeeded and were not
    cache hits** — falaw's observed :attr:`ExecutionReport.estimated_spend_usd`.
    Since falaw#26 the per-``Artifact`` ``cost_usd`` is *also* stamped from the
    observed outcome, so the two now agree; the report stays the source here
    because it is the run-level truth (and carries ``has_unknown_costs``),
    not because the artifacts lie anymore.

    **A lower bound, despite the name.** falaw runs its converter *inside* the
    unit of work, after the billed call, so a call fal charged for can still end
    as ``status="failed"`` — and a failed call is excluded here, because falaw
    cannot know whether the vendor billed it and inventing a number would be
    worse. Under ``"halt"`` the run aborted anyway; under ``"isolate"`` it
    continues, so a caller accumulating this across a fan-out with failures will
    under-count — which is why :attr:`has_unknown_costs` is then True (nw#214)."""

    cache_hit_savings_usd: float = 0.0
    """USD not spent because a call was served from cache.

    Also observed rather than predicted — this changed source at the same time
    as ``cost_usd_actual``, from ``Plan.cache_hit_savings_usd`` (what planning
    guessed would hit) to what actually hit."""

    has_unknown_costs: bool = False
    """Whether :attr:`cost_usd_actual` is a lower bound: a call that may have
    billed had no price, **or a call failed** (priced or not — the vendor may
    have billed it, and falaw leaves it out of the sum; nw#214). Carried so
    ``$0.00`` stays distinguishable from "we do not know", which is the
    distinction every cost gate in the federation is required to read."""

    failed: tuple[FailedOutput, ...] = ()
    """Outputs whose own call failed. Empty unless ``on_failure="isolate"``."""

    blocked: tuple[FailedOutput, ...] = ()
    """Outputs never attempted because an upstream call failed."""

    reused_ids: frozenset[UUID] = frozenset()
    """Ids of the :attr:`annotations` returned as an existing node instead of
    being written (``reuse_fresh_outputs``, nw#203), set by the default
    :meth:`BaseTransform.execute`.

    **An obligation on an overriding** ``execute``, like stamping
    ``impl_version`` and recording unproduced outputs: one that returns a node
    it did not write in this call must put that id here. The empty default is
    right only for an override that writes everything it returns (nw#215)."""

    @property
    def written(self) -> tuple[Annotation, ...]:
        """The :attr:`annotations` this run wrote: all of them minus the reused.

        What a consumer that drops, re-ids or counts the rows a run produced
        reads, instead of comparing ids against its skeletons (nw#215)."""
        return tuple(a for a in self.annotations if a.id not in self.reused_ids)

    @property
    def is_complete(self) -> bool:
        """Whether every planned output was produced."""
        return not self.failed and not self.blocked


# ---------------------------------------------------------------------------
# The Transform contract
# ---------------------------------------------------------------------------


@runtime_checkable
class Transform(Protocol):
    """A swappable, costed function from A-annotations to B-annotations.

    Implementations usually subclass :class:`BaseTransform` rather than
    satisfying this Protocol directly, but the Protocol is the contract the
    registry and orchestrator depend on.
    """

    name: str
    """Globally-unique identifier in :data:`transforms`."""

    input_kinds: tuple[str, ...]
    """Body-schema URIs this Transform reads. The first is the *primary*
    kind; the rest are context kinds."""

    output_kind: str
    """The body-schema URI this Transform produces."""

    generate_when: str
    """When this Transform's fan-out cardinality is knowable (nw#26):
    ``"static"`` (the work-item list is derivable before the run — a
    pre-flight estimate is a real number) or ``"dynamic"`` (cardinality is
    known only after an upstream call returns — the only honest pre-flight
    estimate is *unknown*, which forces approval). Undeclared defaults to
    ``"dynamic"``: fail expensive-looking. See
    :data:`nw.transforms.fanout.GenerateWhen`."""

    is_batch: bool
    """How :meth:`plan` consumes ``inputs.primary``.

    ``False`` (one-to-one): :meth:`plan` operates on a *single* primary
    annotation (``inputs.primary[0]``) — e.g. ``beat_to_panel``, one beat in,
    one panel out. A caller wanting to apply it across many annotations calls
    :meth:`plan` once per annotation and composes the Plans.

    ``True`` (batch): :meth:`plan` consumes *all* of ``inputs.primary`` at
    once — e.g. ``extract_characters`` (every beat → an LLM call) or
    ``clips_to_animatic`` (every clip → one animatic). A caller passes the
    whole set in a single :meth:`plan` call.

    This is the property an orchestrator needs to fan a Transform across a
    project's annotations correctly — it can't be inferred from
    ``input_kinds``."""

    impl_version: str
    """Behaviour version of this implementation (nw#27).

    "Same interface, changed behaviour" — a prompt-template edit, a
    post-processing change — bumps this **without renaming the registry
    key** (the name denotes the capability; a different capability gets a
    different name). It is a lock, not a receipt: it enters provenance
    (``transform:<name>@<impl_version>``) and, when it is not
    :data:`DFLT_IMPL_VERSION`, the falaw cache identity of every call
    executed through :meth:`BaseTransform.execute` — so a behaviour change
    cannot keep serving results minted by the old behaviour. A Transform
    that overrides ``execute`` must apply
    :func:`stamp_transform_identity` itself; the lock only locks what
    passes through it. One that runs a plan there also puts what it does with the
    report inside :class:`cost_on_failure`, or a failure says nothing of what
    the run cost (nw#313)."""

    params_model: type
    """Pydantic model class for this Transform's per-call params;
    ``type(None)`` means no params. On the Protocol — not just
    :class:`BaseTransform` — so anything reading a Transform through the
    contract (the capability catalogue, an MCP tool builder, the CLI
    dispatcher) can rely on it (nw#27)."""

    def plan(
        self,
        project,  # nw.Project — annotated loosely to avoid an import cycle
        inputs: TransformInputs,
        *,
        params: Optional[BaseModel] = None,
    ) -> tuple[Plan, tuple[Annotation, ...]]:
        """Build a :class:`falaw.Plan` + skeleton output annotations.

        Pure data. No billable calls. The skeleton annotations have provenance
        filled in; their bodies' artifact references are placeholders that
        :meth:`execute` replaces.
        """
        ...

    def execute(
        self,
        project,
        plan: Plan,
        skeleton: tuple[Annotation, ...],
        *,
        use_cache: bool = True,
        force: bool = False,
        on_failure: OnFailure = "halt",
        unit_instance_id: Optional[str] = None,
        secrets: Optional[Mapping[str, str]] = None,
    ) -> TransformResult:
        """Run ``plan``, complete ``skeleton``, write to the graph, return result.

        ``force=True`` bypasses the cache **read** (the "regenerate this"
        affordance) and keeps the cache **write**, so a forced re-run stays
        reusable instead of billing the next consumer again (nw#72).
        ``use_cache=False`` means "do not touch the cache at all"; pairing it
        with ``force=True`` raises :class:`CacheModeConflict`.

        ``on_failure`` selects the failure policy — see :data:`OnFailure`.
        ``"halt"`` is the default so no existing caller changes behaviour.

        .. warning::

           ``on_failure`` is **newer than some implementations**. A Transform
           that overrides :meth:`execute` and predates nw#25 does not accept the
           keyword, and this Protocol is ``runtime_checkable``, which compares
           *method names* and not signatures — so ``isinstance`` still passes
           and the ``TypeError`` arrives at call time. reelee has ~18 such
           overrides (reeleehq/reelee#299 tracks the migration).

           Until they are migrated, a caller iterating over arbitrary registered
           Transforms should pass ``on_failure`` only to ones it knows accept
           it, or catch ``TypeError``. Everything inheriting
           :class:`BaseTransform`'s ``execute`` — the common case — already
           does.

        ``unit_instance_id`` (nw#44) is the same accepts-it-or-not shape,
        newer still: :func:`~nw.transforms.fanout.fan_out_execute` passes a
        fan-out unit's own
        :func:`~nw.transforms.fanout.work_item_instance_id` here, when
        accepted, as the precise identity an unproduced-output record is
        retired by. Not a Transform's concern beyond forwarding it to
        :meth:`nw.graph.ProjectGraph.add_unproduced_output` /
        :meth:`~nw.graph.ProjectGraph.add_annotation` — :class:`BaseTransform`
        already does.

        ``secrets`` is the third keyword of that shape, and the one that
        carries a **credential**: the caller's per-call, bring-your-own API
        key(s), as a read-only ``{provider_name: key}`` mapping
        (:class:`nw.Secrets`; every entry point coerces a plain mapping to
        it). It is the one input that is deliberately *not an input* — it
        never enters the Plan, the skeleton, provenance, the cache identity,
        a run record, the job index or a log line — and a Transform that
        spends a caller's credential reads it here and nowhere else.
        ``None`` (the default, and what every call did before the seam
        existed) means "resolve from the process environment".
        :func:`~nw.transforms.fanout.fan_out_execute` and
        :func:`nw.jobs.enqueue` pass it accepts-it-or-not, so an override
        that has no key to spend never sees it; :class:`BaseTransform` binds
        a :data:`~nw.secrets.FAL_SECRET` as the fal credential for the
        duration of the call, and ``fan_out_execute`` binds it around every
        unit whether or not the keyword is accepted. An override that
        declares the keyword and is called *directly* receives whatever the
        caller passed — run it through :func:`nw.secrets.as_secrets` before
        logging or formatting it. See :mod:`nw.secrets`.
        """
        ...


# ---------------------------------------------------------------------------
# Default implementation most Transforms inherit from
# ---------------------------------------------------------------------------


class BaseTransform:
    """Default :class:`Transform` implementation.

    Subclasses set the class attributes (``name``, ``input_kinds``,
    ``output_kind``, optionally ``params_model``) and implement :meth:`plan`.
    The default :meth:`execute` runs the Plan, maps artifacts onto skeletons
    1:1 via :meth:`_complete_annotation`, writes to the project graph, and
    reports cost. Transforms whose artifact→annotation mapping is not 1:1
    (e.g. ``clips_to_animatic``: N inputs → 1 output) override :meth:`execute`.

    That 1:1 mapping is an **invariant, checked before anything is spent**:
    :meth:`execute` raises when ``len(skeleton) != len(plan.calls)``, the
    same guard ``nw.storyboard.execute_render_panel_images`` already applies
    to its own plan/id pairing. The zip below would otherwise stop at the
    shorter sequence and drop the surplus with no error and no record —
    harmless only for as long as the executor returns exactly one artifact
    per call, which is precisely what per-call failure isolation changes.
    """

    name: str = ""
    input_kinds: tuple[str, ...] = ()
    output_kind: str = ""
    params_model: type = type(None)
    """Pydantic model class for this Transform's per-call params. Exposed as
    JSON Schema to the MCP server and the CLI. ``type(None)`` means no params."""
    impl_version: str = DFLT_IMPL_VERSION
    """Behaviour version — bump on "same interface, changed behaviour", never
    rename the registry key for it. See the :class:`Transform` Protocol for
    the full contract. At the default, no cache salt is applied, so every
    key ever issued stays byte-identical; the first real bump is the first
    salt."""
    is_batch: bool = False
    """Whether :meth:`plan` consumes all of ``inputs.primary`` at once (batch)
    or a single primary annotation (one-to-one — the default). See the
    :class:`Transform` Protocol for the full contract. Batch Transforms
    (``extract_*``, ``clips_to_animatic``) set this to ``True``."""
    generate_when: GenerateWhen = DFLT_GENERATE_WHEN
    """When this Transform's fan-out cardinality is knowable — ``"static"``
    or ``"dynamic"`` (nw#26). The default is ``"dynamic"``: fail
    expensive-looking, so an undeclared shape can never let a cost gate
    quote a number for a cardinality nobody knows yet. Declare ``"static"``
    only when the work-item list is derivable from the graph before the
    run ("one image per panel")."""

    reuse_fresh_outputs: bool = False
    """Whether :meth:`execute` reuses an output's *fresh equivalent* instead of
    writing a duplicate (nw#203). Default ``False``: every run writes.

    A fresh equivalent of a completed output is a node already in the graph
    with the same tier, ``body_schema_uri`` and reference, the same
    *annotation* parents, an equal body (JSON-compared), and verified fresh by
    the freshness walk — :func:`nw.freshness.fresh_equivalents` states the
    rule. A re-run served from falaw's cache completes to exactly such a
    body, which is the duplicate this removes; a genuinely new render has a
    new artifact id and is written as before. The record of an earlier
    failure that the success settles is retired either way.

    Declare ``True`` only when every caller can take this: such an output
    comes back in ``TransformResult.annotations`` as the **existing** node,
    so ``result.annotations[i].id`` may differ from ``skeleton[i].id``. A
    caller that deletes, re-ids or adopts the rows it is handed (as a "drop
    what execute just wrote" step does) must compare those ids first, or it
    deletes a live node — and leaves everything derived from it dangling. A
    declaration rather than an ``execute`` keyword, so fan-outs and jobs
    honour it with no plumbing.

    Cost: one indexed tier read per ``execute``, plus at most one freshness
    walk, and none when no candidate exists. A **fan-out** shares them across
    its units: :func:`~nw.transforms.fanout.fan_out_execute` opens a
    :func:`nw.freshness.freshness_pass`, so a re-run whose units all reuse
    pays one tier read and one walk in total, and a unit that writes makes
    the next lookup walk again (nw#209)."""

    def plan(
        self,
        project,
        inputs: TransformInputs,
        *,
        params: Optional[BaseModel] = None,
    ) -> tuple[Plan, tuple[Annotation, ...]]:
        raise NotImplementedError(f"{type(self).__name__} must implement plan().")

    def quote(
        self,
        skeletons: Sequence[Annotation],
        *,
        params: Optional[BaseModel] = None,
    ) -> Optional[float]:
        """What :meth:`execute` spends **outside** the ``falaw.Plan``, in USD (nw#284).

        An optional hook. Default ``0.0``: nothing outside the Plan, so the
        Plan's own quote is the whole price. A Transform whose ``execute`` pays
        a provider itself (a sound-effect or TTS call that never becomes a
        Plan call) leaves the Plan empty, and every door that prices a stage
        from the Plan would read a known ``$0``; such a Transform overrides
        this, returning ``None`` when the amount is unknown (``None`` is
        unknown, never free). A host adds this to the Plan's quote, and can
        test completeness: a Transform that overrides ``execute`` and plans an
        empty Plan must either override ``quote`` or be on an explicit free
        list. ``skeletons`` is what :meth:`plan` returned for the same call,
        and ``params`` the parameters it was planned with, an instance of
        :attr:`params_model` (the host converts a plain dict; ``None`` when the
        host has none to give, e.g. a saved row read back). A Transform whose
        price depends on its parameters rather than its skeletons (one that
        plans no skeletons at all, such as an N-alternates render whose cost is
        ``count`` times an image) reads them here; returning ``None`` when
        ``params`` is ``None`` keeps "cannot tell" from reading as free.
        """
        return 0.0

    def execute(
        self,
        project,
        plan: Plan,
        skeleton: tuple[Annotation, ...],
        *,
        use_cache: bool = True,
        force: bool = False,
        on_failure: OnFailure = "halt",
        unit_instance_id: Optional[str] = None,
        secrets: Optional[Mapping[str, str]] = None,
    ) -> TransformResult:
        if len(skeleton) != len(plan.calls):
            raise ValueError(
                f"{type(self).__name__}.execute: plan has {len(plan.calls)} "
                f"calls but skeleton has {len(skeleton)} annotations. The "
                "default execute maps artifacts onto skeletons 1:1 and zips "
                "them, so a mismatch would silently drop the surplus — pass "
                "the plan and skeleton that plan() returned together, or "
                "override execute() if this Transform's mapping is not 1:1."
            )
        if on_failure not in ("halt", "isolate"):
            raise ValueError(
                f"{type(self).__name__}.execute: on_failure must be 'halt' or "
                f"'isolate', got {on_failure!r}."
            )
        # `force` is a READ instruction, so it maps to falaw's `refresh` and
        # nothing else. The old `use_cache and not force` also disabled the
        # cache WRITE, so a forced run discarded the result it had just paid
        # for and the next consumer re-billed it (nw#72, falaw#49).
        cache_on, refresh = resolve_cache_mode(use_cache=use_cache, force=force)
        plan = stamp_transform_identity(plan, self)
        secrets = as_secrets(secrets)
        # One engine, two policies. `halt` is `execute_plan` — falaw defines the
        # latter as exactly this call plus `artifacts_or_raise()` — so it keeps
        # re-raising the *original* typed exception, unwrapped, which is what
        # every existing caller classifies on.
        #
        # The caller's credentials are bound for exactly this call, then
        # released: a `"fal"` secret is the fal credential every call in the
        # plan authenticates with (``nw.secrets``). They reach nothing below —
        # not the report, not the artifacts, not the annotations.
        with using_secrets(secrets):
            report = execute_plan_isolated(
                plan,
                use_cache=cache_on,
                refresh=refresh,
                halt_on_failure=on_failure == "halt",
            )
        with cost_on_failure(report):
            return self._file_report(
                project,
                skeleton,
                report,
                on_failure=on_failure,
                unit_instance_id=unit_instance_id,
                secrets=secrets,
            )

    def _file_report(
        self,
        project,
        skeleton: tuple[Annotation, ...],
        report,
        *,
        on_failure: OnFailure,
        unit_instance_id: Optional[str],
        secrets: Optional[Mapping[str, str]],
    ) -> TransformResult:
        """Write what a run produced to the graph, and say what it did not produce.
        Its calls are paid for by now, so :meth:`execute` has every exception raised here
        carry what they cost."""
        if on_failure == "halt":
            report.artifacts_or_raise()

        # Zip against `report.outcomes`, never against the artifacts: outcomes
        # is full-length in plan order **by construction**, while the artifact
        # list is short exactly when something failed — so zipping that would
        # pair panel 48's artifact onto panel 47's skeleton the moment one call
        # dropped out, silently, which is the defect this issue named.
        completed: list[Annotation] = []
        completed_indices: list[int] = []
        failed: list[FailedOutput] = []
        failed_indices: list[int] = []
        blocked: list[FailedOutput] = []
        blocked_indices: list[int] = []
        for i, (skel, outcome) in enumerate(
            zip(skeleton, report.outcomes, strict=True)
        ):
            if outcome.ok:
                try:
                    completed.append(self._complete_annotation(skel, outcome.artifact))
                    completed_indices.append(i)
                except Exception as e:  # noqa: BLE001 — see below
                    # A call that **succeeded and was billed** can still fail to
                    # become an annotation: falaw degrades an unreadable asset to
                    # a `json` artifact with `path=None`, a `text` artifact has no
                    # obvious target field, and an LLM that prefaces its JSON with
                    # prose makes `json.loads` raise. Letting that propagate is
                    # this issue's own defect one layer up — it would discard
                    # every paid sibling in the run. So a completion failure is
                    # an *unproduced output*, exactly like an execution failure.
                    if on_failure == "halt":
                        raise
                    e, text = failure_text(e, secrets)
                    failed.append(
                        FailedOutput(
                            skeleton=skel,
                            status="failed",
                            reason=(
                                f"the call succeeded but its result could not be "
                                f"turned into a {self.output_kind or 'output'} "
                                f"annotation: {text}"
                            ),
                            error=e,
                        )
                    )
                    failed_indices.append(i)
                continue
            # As for a completion failure above: the error is scrubbed of the
            # caller's secrets, and when falaw gives no reason (it does not, for
            # a failed call) the error's own text is the reason, so the record
            # says why (nw#205).
            error, text = (
                failure_text(outcome.error, secrets)
                if outcome.error is not None
                else (None, "")
            )
            unproduced = FailedOutput(
                skeleton=skel,
                status=outcome.status,
                reason=redact(outcome.reason, secrets) or text,
                error=error,
                blocked_by=tuple(outcome.blocked_by),
            )
            if outcome.status == "blocked":
                blocked.append(unproduced)
                blocked_indices.append(i)
            else:
                failed.append(unproduced)
                failed_indices.append(i)

        # Successes reach the graph before the failure is reported. They are
        # paid for; discarding them because a sibling call failed is the waste
        # falaw#20 removed one layer down, and it would be reintroduced here by
        # returning early. `call_index`/`unit_instance_id` are the identity a
        # matching unproduced-output record is retired by (nw#44) — passed
        # through so a retry's success clears its own record.
        #
        # For a Transform that declares `reuse_fresh_outputs`, a success whose
        # node already exists — same value, same parents, verified fresh (a
        # re-run served from falaw's cache) — is not written again: the
        # existing node is returned in its place, and the record its success
        # settles is still retired (nw#203).
        reuse = _reuse_seam(project.graph) if self.reuse_fresh_outputs else None
        equivalents = _equivalents_or_none(reuse, completed, transform=self.name)
        produced: list[Annotation] = []
        reused_ids: set[UUID] = set()
        for i, ann, existing in zip(
            completed_indices, completed, equivalents, strict=True
        ):
            if existing is None:
                project.graph.add_annotation(
                    ann, instance_id=unit_instance_id, call_index=i
                )
                produced.append(ann)
            else:
                reuse.settle(ann, instance_id=unit_instance_id, call_index=i)
                produced.append(existing)
                reused_ids.add(existing.id)
        # A failed/blocked output's reason otherwise lives only in this
        # in-memory result — gone the moment the caller drops it, and
        # unexplained again on reload (nw#44).
        for i, unproduced in zip(
            (*failed_indices, *blocked_indices), (*failed, *blocked)
        ):
            project.graph.add_unproduced_output(
                unproduced.skeleton,
                transform_name=self.name,
                status=unproduced.status,
                reason=unproduced.reason,
                error=unproduced.error,
                blocked_by=unproduced.blocked_by,
                instance_id=unit_instance_id,
                call_index=i,
            )
        cost = report_cost(report)
        return TransformResult(
            annotations=tuple(produced),
            artifacts=tuple(report.produced),
            cost_usd_actual=cost.cost_usd_actual,
            cache_hit_savings_usd=cost.cache_hit_savings_usd,
            has_unknown_costs=cost.has_unknown_costs,
            failed=tuple(failed),
            blocked=tuple(blocked),
            reused_ids=frozenset(reused_ids),
        )

    def _complete_annotation(
        self, skeleton: Annotation, artifact: Artifact
    ) -> Annotation:
        """Map one executed ``artifact`` onto its ``skeleton`` annotation.

        Two default behaviours, by artifact kind:

        - **media** (``image`` / ``video`` / ``audio`` / ``binary``) — reference
          the artifact by content id: ``body["artifact_id"] = artifact.asset_id``.
        - **``json``** — the LLM-backed-Transform case: read the materialized
          JSON file (``artifact.path``, written by ``falaw``'s converter),
          shallow-merge its keys into the skeleton body. The skeleton's
          placeholder fields get overwritten by the LLM's values.

        ``text`` artifacts still raise — a bare string has no obvious target
        field, so a Transform producing ``text`` must override this (or
        ``execute``) to say where the text goes.
        """
        if artifact.kind == "json":
            if not artifact.path:
                raise ValueError(
                    f"{type(self).__name__}: json artifact has no `path` to read; "
                    "expected falaw's converter to have materialized it."
                )
            payload = json.loads(Path(artifact.path).read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError(
                    f"{type(self).__name__}: json artifact is not an object "
                    f"({type(payload).__name__}); override _complete_annotation()."
                )
            new_body = {**skeleton.body, **payload}
            return skeleton.model_copy(update={"body": new_body})
        if artifact.kind == "text":
            raise NotImplementedError(
                f"{type(self).__name__} produces 'text' artifacts; override "
                "_complete_annotation() (or execute()) to say where the text goes."
            )
        new_body = {**skeleton.body, "artifact_id": artifact.asset_id}
        return skeleton.model_copy(update={"body": new_body})


@dataclass(frozen=True, slots=True)
class _ReuseSeam:
    """The two graph methods reuse needs: find the equivalents, settle a
    reused success's unproduced-output record."""

    find: Callable
    settle: Callable


_logger = logging.getLogger(__name__)


def _equivalents_or_none(reuse, completed, *, transform: str) -> tuple:
    """``reuse.find(completed)``, or all ``None`` (write every output) when there
    is no seam, nothing to find, or the lookup fails: reuse saves a write, and a
    lookup that raises must not cost the run's paid outputs (nw#203)."""
    if reuse is None or not completed:
        return tuple(None for _ in completed)
    try:
        return tuple(reuse.find(completed))
    except Exception:  # noqa: BLE001 — see the docstring
        _logger.warning(
            "%s: fresh-output lookup failed; writing every output",
            transform,
            exc_info=True,
        )
        return tuple(None for _ in completed)


def _reuse_seam(graph) -> Optional[_ReuseSeam]:
    """``graph``'s reuse methods, or ``None`` when it lacks either.

    :meth:`nw.graph.ProjectGraph.fresh_equivalents` (the rule:
    :func:`nw.freshness.fresh_equivalents`, asked once for the whole batch,
    so one ``execute`` pays at most one freshness walk) and
    :meth:`~nw.graph.ProjectGraph.settle_unproduced_outputs`. Both or
    neither: a graph that can find an equivalent but not retire the record
    its success settles would leave a live blocker behind. A test double or
    a host's duck-typed graph predating nw#203 lacking either reuses
    nothing — exactly the behaviour before reuse existed.
    """
    find = getattr(graph, "fresh_equivalents", None)
    settle = getattr(graph, "settle_unproduced_outputs", None)
    if find is None or settle is None:
        return None
    return _ReuseSeam(find=find, settle=settle)


# ---------------------------------------------------------------------------
# The registry
# ---------------------------------------------------------------------------

transforms: Registry = Registry(name="nw.transforms", on_conflict="error")
"""Public registry of Transform instances. ``on_conflict="error"`` so a
misconfigured plugin fails loudly instead of silently shadowing a built-in."""


def stamp_transform_identity(plan: Plan, transform: Transform) -> Plan:
    """Fold ``transform.impl_version`` into every call's cache identity.

    The reader that makes ``impl_version`` a lock instead of a receipt
    (nw#27): a bumped version lands in each call's falaw ``key_extra``, so
    a cached result minted by the old behaviour cannot be reused. At
    :data:`DFLT_IMPL_VERSION` nothing is stamped — every key ever issued
    stays byte-identical, and the first real bump is the first salt.

    Each stamped call's ``cache_status`` is reset to ``"unknown"``: the
    plan-time peek keyed without the salt, so its prediction (typically
    "hit" — the old-behaviour result is cached, invalidating it is the
    point) would make cost gates quote $0.00 for a full re-bill.

    :meth:`BaseTransform.execute` applies this automatically. **A Transform
    that overrides** :meth:`~BaseTransform.execute` **must apply it
    itself** — the lock only locks calls that pass through it (a
    registry-wide conformance test is the honest guard). An orchestrator
    that hashes or caches plans *before* execution (e.g. a job idempotency
    key over ``falaw.plan_hash``) should apply it at plan time so those
    keys see the version too. Idempotent — stamping twice writes the same
    value.
    """
    version = str(getattr(transform, "impl_version", DFLT_IMPL_VERSION))
    if version == DFLT_IMPL_VERSION:
        return plan
    return Plan(
        calls=tuple(
            replace(
                call,
                key_extra={**call.key_extra, "transform_impl": version},
                # The plan-time cache peek keyed WITHOUT the salt, so its
                # prediction is void: a "hit" here would make the gates
                # quote $0.00 for what the salted execution re-bills in
                # full. "unknown" makes the quote the full price - the
                # honest, conservative number for a deliberate
                # invalidation.
                cache_status="unknown",
            )
            for call in plan.calls
        )
    )


def cache_key(transform: Transform, *parts) -> str:
    """A stable identity for a non-fal Transform's output (nw#54).

    falaw's content-addressed cache covers fal calls; a Transform that spends
    money or CPU WITHOUT going through fal (ElevenLabs TTS, an ffmpeg
    extraction) has to carry its own compare-and-skip identity. Before this
    existed, each such Transform hand-rolled one — braidio's two paid
    Transforms imported the digest from a *private* module of another
    package, where a reshaping would have silently changed cache keys on
    paid calls.

    The digest: SHA-256 over ``parts``, ``\\0``-delimited (``None`` → empty,
    ``str`` → utf-8, ``bytes`` verbatim). Give ``parts`` a distinguishing
    leading tag (``"narration"``, ``"segment"``) so two Transforms hashing
    similar inputs cannot collide.

    ``impl_version`` reaches the key with the SAME omit-if-default rule as
    :func:`stamp_transform_identity`, and for the same two reasons. A key
    that ignored ``impl_version`` would reintroduce the exact bug the field
    exists to prevent — "same interface, changed behaviour" serving a stale
    artifact forever (invariant 3). And at :data:`DFLT_IMPL_VERSION` nothing
    extra is folded, so every key ever issued by the hand-rolled
    predecessors stays byte-identical: adopting this helper re-bills
    nothing, and the first real bump is the first salt (which folds
    ``transform.name`` too, scoping the invalidation to the bumped
    Transform).

    >>> class _T:  # a stand-in transform
    ...     name = "narration_render.tts"
    ...     impl_version = "1"
    >>> k1 = cache_key(_T(), "narration", "hello", None)
    >>> k1 == cache_key(_T(), "narration", "hello", None)   # stable
    True
    >>> _T.impl_version = "2"
    >>> cache_key(_T(), "narration", "hello", None) == k1   # the bump salts
    False
    """
    import hashlib

    h = hashlib.sha256()

    def _feed(part) -> None:
        if part is None:
            part = b""
        elif isinstance(part, str):
            part = part.encode()
        elif not isinstance(part, bytes):
            part = str(part).encode()
        h.update(part)
        h.update(b"\0")

    for part in parts:
        _feed(part)
    version = str(getattr(transform, "impl_version", DFLT_IMPL_VERSION))
    if version != DFLT_IMPL_VERSION:
        _feed(f"transform:{getattr(transform, 'name', '')}@{version}")
    return h.hexdigest()


def cached_output(project_root, tier: str, key: str):
    """An existing completed ``tier`` annotation with this ``cache_key``, or None.

    The lookup half of :func:`cache_key`: a Transform checks here before
    doing billable/expensive work, and skips when a completed node (one with
    a non-null ``artifact_id``) already carries the key in its body.

    A linear scan of the tier — honest about scale: fine at project size
    (tens to hundreds of nodes), and the day a project outgrows it the fix
    is an index behind this same signature, not a second lookup convention
    per genre.
    """
    from nw.graph import annotations_at_tier

    for ann in annotations_at_tier(project_root, tier):
        body = ann.body or {}
        if body.get("cache_key") == key and body.get("artifact_id"):
            return ann
    return None


def register_transform(
    name: str,
    impl: Optional[Transform] = None,
    *,
    tags: tuple[str, ...] = (),
) -> Transform | Callable[[type], type]:
    """Register a Transform under ``name``. Two forms:

    Direct — pass an instance::

        register_transform("clips_to_animatic.ffmpeg", ClipsToAnimatic())

    Decorator — decorate a class; it is instantiated and the *instance* is
    registered (so :func:`get_transform` always returns something callable),
    and the class is returned unchanged::

        @register_transform("beat_to_panel.llm.default")
        class BeatToPanelLLM(BaseTransform):
            ...

    Registration validates the contract the registry's consumers depend on:
    an empty ``output_kind`` is refused loudly, in the same spirit as the
    registry's ``on_conflict="error"`` — an agent's unit of work must have a
    declared output type, or "the job runs successfully but produces
    nothing retrievable" becomes invisible to every layer that reports
    success (nw#27).

    ``tags`` is passed straight through to :meth:`xdol.Registry.register`
    (``transforms.keys_with_tag(tag)`` / ``transforms.search(tags=...)``
    read it back). The field exists so a licence, a capability class, or a
    cost class has somewhere to live *before* the registry opens to
    third-party registrants — nw#29 stays closed to third parties for now
    (see that issue and ``misc/docs/Transform Registry — third-party
    extension.md``); this is the one piece of that decision worth doing
    regardless of when, or whether, the registry opens.
    """

    def _checked(instance: Transform) -> Transform:
        version = getattr(instance, "impl_version", DFLT_IMPL_VERSION)
        if not isinstance(version, str):
            raise ValueError(
                f"register_transform({name!r}): {type(instance).__name__}."
                f"impl_version must be a str, got {version!r} "
                f"({type(version).__name__}). A non-str version defeats the "
                "omit-if-default cache sentinel while rendering identically "
                "in provenance."
            )
        if not getattr(instance, "output_kind", ""):
            raise ValueError(
                f"register_transform({name!r}): {type(instance).__name__} "
                "declares no output_kind. Every Transform must declare the "
                "body-schema URI it produces — an undeclared output type is "
                "a unit of work whose success is unverifiable."
            )
        shape = getattr(instance, "generate_when", DFLT_GENERATE_WHEN)
        if shape not in ("static", "dynamic"):
            raise ValueError(
                f"register_transform({name!r}): {type(instance).__name__}."
                f"generate_when must be 'static' or 'dynamic', got {shape!r}. "
                "The declaration is what lets a cost gate tell a real "
                "pre-flight estimate from an honest unknown (nw#26) — an "
                "unrecognised value would be read as neither."
            )
        return instance

    if impl is None:

        def _decorator(cls: type) -> type:
            transforms.register(name, _checked(cls()), tags=tags)
            return cls

        return _decorator
    return transforms.register(name, _checked(impl), tags=tags)


def get_transform(name: str) -> Transform:
    """Look up a Transform instance by name; raises with the known names."""
    if name not in transforms:
        known = sorted(transforms.keys())
        raise KeyError(
            f"No Transform {name!r}; registered: {known}. Apps register "
            "custom Transforms via `nw.register_transform(name, impl)` or the "
            "`@nw.register_transform('name')` class decorator."
        )
    return transforms[name]


def list_transforms() -> list[str]:
    """Return all registered Transform names (sorted)."""
    return sorted(transforms.keys())


def transform_catalog() -> list[dict]:
    """Every registered Transform as a JSON-able capability entry (sorted by name).

    The typed-capability surface an HTTP route / MCP tool builder / agent
    serves or selects from, mirroring :func:`nw.genre_catalog` (nw#28): a
    consumer needs no registry-internal knowledge to render or compose.
    Entry shape::

        {name, input_kinds, output_kind, is_batch, generate_when,
         impl_version, reuse_fresh_outputs, params_schema}

    ``name`` is the registry key (the addressable name). ``params_schema``
    is the params model's JSON Schema — ``{}`` for a Transform with no
    params — and is what an MCP tool definition is built from. The whole
    list is JSON-serializable as returned.
    """
    entries = []
    for name in list_transforms():
        transform = transforms[name]
        params_model = getattr(transform, "params_model", type(None))
        entries.append(
            {
                "name": name,
                "input_kinds": list(transform.input_kinds),
                "output_kind": transform.output_kind,
                "is_batch": transform.is_batch,
                "generate_when": getattr(
                    transform, "generate_when", DFLT_GENERATE_WHEN
                ),
                "impl_version": getattr(transform, "impl_version", DFLT_IMPL_VERSION),
                "reuse_fresh_outputs": bool(
                    getattr(transform, "reuse_fresh_outputs", False)
                ),
                "params_schema": (
                    {}
                    if params_model is type(None)
                    else params_model.model_json_schema()
                ),
            }
        )
    return entries


# --- totalling several runs' costs (nw#189)
from .costs import (  # noqa: E402
    CostTotal,
    cost_on_failure,
    cost_carried_by,
    report_cost,
    total_cost,
)

# --- import adapters so the built-in render-strategy Transforms self-register
from . import _adapters as _adapters  # noqa: E402,F401

# --- narration -> sound design via foley (nw#190); foley itself loads in execute
from . import sound_design as sound_design  # noqa: E402,F401

# --- artifact-tier lineage: which artifacts a body schema names (nw#55)
from .asset_refs import (  # noqa: E402
    AssetRefDeclarationError,
    asset_fields,
    asset_refs_of,
    register_asset_refs,
)


__all__ = [
    "Transform",
    "TransformInputs",
    "TransformResult",
    "BaseTransform",
    "DFLT_IMPL_VERSION",
    "transforms",
    "register_transform",
    "get_transform",
    "list_transforms",
    "transform_catalog",
    "stamp_transform_identity",
    "CacheModeConflict",
    "resolve_cache_mode",
    "cache_key",
    "cached_output",
    # execution secrets — the per-caller credential seam
    "Secrets",
    "FAL_SECRET",
    "as_secrets",
    "redact",
    "redact_exception",
    "using_secrets",
    # fan-out (nw#26)
    "GenerateWhen",
    "DFLT_GENERATE_WHEN",
    "WORK_ITEM_NAMESPACE",
    "WorkItem",
    "work_item_instance_id",
    "FanOutUnit",
    "FanOutPlan",
    "fan_out_plan",
    "UnitStatus",
    "FanOutItemResult",
    "FanOutResult",
    "fan_out_execute",
    # totalling several runs' costs (nw#189)
    "CostTotal",
    "total_cost",
    "cost_on_failure",
    "cost_carried_by",
    "report_cost",
    # artifact-tier lineage (nw#55)
    "AssetRefDeclarationError",
    "asset_fields",
    "asset_refs_of",
    "register_asset_refs",
]
