"""The one rule for totalling what several Transform runs cost (nw#189).

A run of many Transforms (a fan-out's units, a host's multi-stage pipeline)
reports one total. Summing the three cost fields by hand in each place is how
two copies of the same rule drift, so they all call :func:`total_cost`:

- ``cost_usd_actual`` and ``cache_hit_savings_usd`` are float sums (``0.0``
  for no results, never the integer ``0``);
- ``has_unknown_costs`` is true when any result says so, when a total is not
  a finite number (a NaN or infinity is no reading of what was spent), **or**
  when the caller says something ``failed``: a step that raised may have been
  billed for calls its discarded result would have carried, so the total is
  then a lower bound, never a reading of "free".

One run's cost comes from its falaw ``ExecutionReport`` through
:func:`report_cost`, the same rule at the call level: a *failed* call is a
lower bound even when priced, since the vendor may have billed it before it
raised and falaw leaves it out of ``estimated_spend_usd`` (nw#214).

A run that *raises* returns no result to read a cost off, so :func:`cost_on_failure`
puts the report's cost on the exception and :func:`cost_carried_by` reads it back (nw#313).

Anything with those three attributes totals, a :class:`CostTotal` included, so
totals compose:

>>> from types import SimpleNamespace as R
>>> a = total_cost([R(cost_usd_actual=0.5, cache_hit_savings_usd=0.1, has_unknown_costs=False)])
>>> total_cost([a, a])
CostTotal(cost_usd_actual=1.0, cache_hit_savings_usd=0.2, has_unknown_costs=False)
>>> total_cost([], failed=True)
CostTotal(cost_usd_actual=0.0, cache_hit_savings_usd=0.0, has_unknown_costs=True)
"""

from __future__ import annotations

import contextlib
import math
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from typing import Optional, Protocol

#: The attribute an exception carries the cost of its run on: a dict of
#: :class:`CostTotal`'s fields, plain data so a host can read it without nw.
SPEND_ATTR = "spend"


class Costed(Protocol):
    """What :func:`total_cost` reads: a ``TransformResult``, or a ``CostTotal``."""

    cost_usd_actual: float
    cache_hit_savings_usd: float
    has_unknown_costs: bool


@dataclass(frozen=True, slots=True)
class CostTotal:
    """The cost of several runs, read as :class:`~nw.transforms.TransformResult`'s
    three cost fields are (whose caveats it inherits: ``cost_usd_actual`` is a
    lower bound when anything failed)."""

    cost_usd_actual: float = 0.0
    cache_hit_savings_usd: float = 0.0
    has_unknown_costs: bool = False


def report_cost(report) -> CostTotal:
    """One run's cost, read off its falaw ``ExecutionReport``.

    ``has_unknown_costs`` is the report's (an unpriced call that may have
    billed, falaw#141) **or** any failed call: falaw excludes a failed *priced*
    call from ``estimated_spend_usd`` without flagging it, because it cannot
    know whether the vendor billed — so the sum is then a lower bound (nw#214).
    A blocked call never ran and leaves the figure exact, and so does one falaw says
    cannot have billed (``CallOutcome.may_have_billed``: there was no key at all).

    >>> from types import SimpleNamespace as Report
    >>> r = Report(estimated_spend_usd=0.04, cache_hit_savings_usd=0.0,
    ...            has_unknown_costs=False, failed=("call",))
    >>> report_cost(r).has_unknown_costs
    True
    """
    return CostTotal(
        cost_usd_actual=report.estimated_spend_usd,
        cache_hit_savings_usd=report.cache_hit_savings_usd,
        has_unknown_costs=bool(report.has_unknown_costs)
        or any(getattr(call, "may_have_billed", True) for call in report.failed),
    )


def cost_carried_by(error: Optional[BaseException]) -> Optional[CostTotal]:
    """What ``error``, or what it was raised from, says its run cost
    (:func:`cost_on_failure`); ``None`` when none of them says.

    The first that names an amount or an unknown one speaks for the run: an outer error
    already added up what is inside it. A Transform may put a cost on its own error, in
    the same words or with ``cost_usd_actual_is_lower_bound`` for "unknown", which then
    decides. An amount that is no number, or is negative, is unknown.

    >>> try:
    ...     try:
    ...         raise RuntimeError("inner")
    ...     except RuntimeError as inner:
    ...         inner.spend = {"cost_usd_actual": 1.0}
    ...         raise ValueError("outer") from inner
    ... except ValueError as outer:
    ...     cost_carried_by(outer).cost_usd_actual
    1.0
    """
    seen: set[int] = set()
    nothing = None
    while error is not None and id(error) not in seen:
        cost = _own_cost(error)
        if cost is not None and (cost.cost_usd_actual or cost.has_unknown_costs):
            return cost
        nothing = nothing or cost
        seen.add(id(error))
        error = error.__cause__ or error.__context__
    return nothing


def _own_cost(error: BaseException) -> Optional[CostTotal]:
    carried = getattr(error, SPEND_ATTR, None)
    if not isinstance(carried, Mapping) or "cost_usd_actual" not in carried:
        return None

    def amount(name: str) -> Optional[float]:
        value = carried.get(name, 0.0)
        is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
        return (
            float(value) if is_number and math.isfinite(value) and value >= 0 else None
        )

    cost, saved = amount("cost_usd_actual"), amount("cache_hit_savings_usd")
    unknown = carried.get(
        "cost_usd_actual_is_lower_bound", carried.get("has_unknown_costs")
    )
    return CostTotal(
        cost or 0.0, saved or 0.0, bool(unknown) or cost is None or saved is None
    )


class cost_on_failure:
    """Around everything done with a falaw ``ExecutionReport`` once its calls have run: an
    exception raised here leaves carrying :func:`report_cost` of the report (nw#313).

    The exception is the original object, since callers classify on its type. A cost it
    already carries (a Transform inside this one paid too) is added to. One that takes no
    attributes, or whose ``spend`` is something else, is raised as it is.

    Raise a new exception per run: one object raised by two runs carries both costs. An
    interrupt while the calls run has no report, so it carries nothing.

    >>> from types import SimpleNamespace as Report
    >>> r = Report(estimated_spend_usd=0.12, cache_hit_savings_usd=0.0,
    ...            has_unknown_costs=False, failed=("call",))
    >>> try:
    ...     with cost_on_failure(r):
    ...         raise RuntimeError("the fourth image failed")
    ... except RuntimeError as e:
    ...     cost_carried_by(e)
    CostTotal(cost_usd_actual=0.12, cache_hit_savings_usd=0.0, has_unknown_costs=True)
    """

    # A class, not a generator: ``contextlib.contextmanager`` sets ``__traceback__`` on
    # the exception it passes on, which a frozen one refuses, hiding it behind that refusal.
    def __init__(self, report):
        self._report = report

    def __enter__(self) -> None:
        return None

    def __exit__(self, exc_type, error, traceback) -> None:
        if error is None:
            return
        with contextlib.suppress(Exception):  # nothing here may hide the error itself
            if not isinstance(getattr(error, SPEND_ATTR, None), (Mapping, type(None))):
                return
            spent = (report_cost(self._report), cost_carried_by(error))
            setattr(error, SPEND_ATTR, asdict(total_cost(filter(None, spent))))


def total_cost(results: Iterable[Costed], *, failed: bool = False) -> CostTotal:
    """Total ``results``' costs; ``failed`` says a step outside them raised.

    ``failed=True`` marks the total unknown (a lower bound) without changing
    the sums: what the failed step spent is not in ``results``.
    """
    results = tuple(results)
    cost = sum((r.cost_usd_actual for r in results), 0.0)
    saved = sum((r.cache_hit_savings_usd for r in results), 0.0)
    return CostTotal(
        cost_usd_actual=cost,
        cache_hit_savings_usd=saved,
        has_unknown_costs=failed
        or not (math.isfinite(cost) and math.isfinite(saved))
        or any(r.has_unknown_costs for r in results),
    )
