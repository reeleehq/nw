"""An exception that ends a paid run carries what the run's calls cost (nw#313)."""

from __future__ import annotations

import importlib

import pytest

import nw
from nw.secrets import redact_exception
from nw.transforms import BaseTransform, CostTotal, cost_on_failure, failure_cost
from tests.test_transform_failure_isolation import (
    _artifact,
    _plan,
    _Project,
    _render_skeleton,
    _render_transform,
    _report,
    _skel,
)


def _run_of(n: int, *, failing: "int | None" = None, cost=0.04):
    """A plan of ``n`` priced calls, its skeletons, and the report of running it."""
    plan, skeleton = _plan(n, cost=cost), _skel(n)
    made = {i: _artifact("abcdef"[i], skeleton[i].provenance) for i in range(n)}
    failures = {} if failing is None else {failing: ("failed", "no")}
    return plan, skeleton, _report(plan.calls, succeeded=made, failures=failures)


@pytest.fixture
def ran(monkeypatch):
    """``ran(module, report)``: that module's paid run answers ``report``."""

    def install(module: str, report):
        monkeypatch.setattr(
            importlib.import_module(module), "execute_plan_isolated", lambda plan, **_: report
        )

    return install


def _error_of(run) -> BaseException:
    with pytest.raises(Exception) as caught:
        run()
    return caught.value


def test_a_transform_whose_last_call_fails_says_what_the_others_cost(ran):
    plan, skeleton, report = _run_of(4, failing=3)
    ran("nw.transforms", report)
    error = _error_of(lambda: BaseTransform().execute(_Project(), plan, skeleton))
    assert error is report.outcomes[3].error
    assert failure_cost(error) == CostTotal(pytest.approx(0.12), 0.0, True)


def test_a_first_call_that_fails_leaves_nothing_spent_by_the_others(ran):
    plan, skeleton, report = _run_of(1, failing=0)
    ran("nw.transforms", report)
    error = _error_of(lambda: BaseTransform().execute(_Project(), plan, skeleton))
    assert failure_cost(error) == CostTotal(0.0, 0.0, True)


def test_a_result_that_cannot_become_an_annotation_was_still_paid_for(ran):
    boom = ValueError("prose, not json")

    class Unreadable(BaseTransform):
        def _complete_annotation(self, skeleton, artifact):
            raise boom

    plan, skeleton, report = _run_of(4)
    ran("nw.transforms", report)
    error = _error_of(lambda: Unreadable().execute(_Project(), plan, skeleton))
    assert error is boom
    assert failure_cost(error) == CostTotal(pytest.approx(0.16), 0.0, False)


@pytest.mark.parametrize("on_failure", ["halt", "isolate"])
def test_a_graph_that_refuses_the_write_does_not_hide_the_cost(ran, on_failure):
    plan, skeleton, report = _run_of(2)
    ran("nw.transforms", report)
    project = _Project()

    def full(*_, **__):
        raise OSError("disk full")

    project.graph.add_annotation = full
    error = _error_of(
        lambda: BaseTransform().execute(project, plan, skeleton, on_failure=on_failure)
    )
    assert failure_cost(error).cost_usd_actual == pytest.approx(0.08)


def test_a_shot_says_what_its_calls_cost(ran, monkeypatch):
    plan, _, report = _run_of(3, failing=2)
    ran("nw.transforms._adapters.render_strategy", report)
    monkeypatch.setattr("nw.workflow.prepare_shot", lambda *a, **k: object())
    error = _error_of(lambda: _render_transform().execute(_Project(), plan, _render_skeleton()))
    assert error is report.outcomes[2].error
    assert failure_cost(error) == CostTotal(pytest.approx(0.08), 0.0, True)


def test_a_shot_rendered_directly_says_what_its_calls_cost(ran, monkeypatch):
    from types import SimpleNamespace

    plan, _, report = _run_of(3)
    ran("nw.workflow", report)

    class Broken:
        def materialize(self, prep, plan, artifacts):
            raise RuntimeError("ffmpeg died")

    monkeypatch.setattr("nw.workflow.get_strategy", lambda name: Broken())
    prep = SimpleNamespace(shot=SimpleNamespace(render_strategy="fake"))
    error = _error_of(lambda: nw.execute_render(prep, plan))
    assert failure_cost(error) == CostTotal(pytest.approx(0.12), 0.0, False)


def test_storyboard_pictures_say_what_the_others_cost(ran, tmp_path):
    from types import SimpleNamespace

    plan, _, report = _run_of(4, failing=3)
    ran("nw.storyboard", report)
    error = _error_of(
        lambda: nw.execute_render_panel_images(
            SimpleNamespace(root=tmp_path), None, plan, ["a", "b", "c", "d"]
        )
    )
    assert error is report.outcomes[3].error
    assert failure_cost(error) == CostTotal(pytest.approx(0.12), 0.0, True)


# --- the error itself -------------------------------------------------------


@pytest.mark.parametrize(
    "own, total",
    [
        ({"cost_usd_actual": 1.0, "has_unknown_costs": False}, CostTotal(1.08, 0.0, False)),
        ({"cost_usd_actual": 1.0, "cost_usd_actual_is_lower_bound": True}, CostTotal(1.08, 0.0, True)),
        ({"cost_usd_actual": None}, CostTotal(0.08, 0.0, True)),
        ({"cost_usd_actual": float("nan")}, CostTotal(0.08, 0.0, True)),
    ],
)
def test_a_cost_already_on_the_error_is_added_to(own, total):
    error = RuntimeError("inner")
    error.spend = own
    _, _, report = _run_of(2)
    with pytest.raises(RuntimeError), cost_on_failure(report):
        raise error
    got = failure_cost(error)
    assert (got.cost_usd_actual, got.has_unknown_costs) == (
        pytest.approx(total.cost_usd_actual),
        total.has_unknown_costs,
    )


def test_an_error_that_takes_no_attributes_is_raised_as_it_is():
    class Sealed(Exception):
        def __setattr__(self, name, value):
            raise AttributeError(name)

    boom = Sealed("no")
    _, _, report = _run_of(1)
    with pytest.raises(Sealed) as caught, cost_on_failure(report):
        raise boom
    assert caught.value is boom
    assert failure_cost(boom) is None


def test_what_a_run_cost_outlives_an_error_rebuilt_without_its_secret():
    error = RuntimeError({"detail": "sk-1"})  # str() is not built from string args
    error.spend = {"cost_usd_actual": 0.5, "has_unknown_costs": True, "note": "sk-1"}
    clean = redact_exception(error, {"fal": "sk-1"})
    assert clean is not error
    assert failure_cost(clean) == CostTotal(0.5, 0.0, True)
    assert "sk-1" not in str(vars(clean))


def test_a_fan_out_counts_what_a_unit_that_raised_had_cost():
    import uuid

    from nw.transforms.fanout import FanOutItemResult, FanOutResult, WorkItem

    _, _, report = _run_of(4, failing=3)
    error = RuntimeError("no")
    with pytest.raises(RuntimeError), cost_on_failure(report):
        raise error

    def unit(key, error):
        return FanOutItemResult(WorkItem(mapping_key=key), uuid.uuid4(), "failed", error=error)

    run = FanOutResult(transform_name="t", items=(unit("a", error), unit("b", ValueError("?"))))
    assert run.cost_total == CostTotal(pytest.approx(0.12), 0.0, True)
    record = run.to_record()
    assert [r["cost_usd_actual"] for r in record["items"]] == [pytest.approx(0.12), 0.0]
