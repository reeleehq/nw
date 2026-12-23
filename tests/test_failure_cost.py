"""An exception that ends a paid run carries what the run's calls cost (nw#313)."""

from __future__ import annotations

import importlib

import pytest

import nw
from nw.secrets import redact_exception
from nw.transforms import BaseTransform, CostTotal, cost_carried_by, cost_on_failure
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
    assert cost_carried_by(error) == CostTotal(pytest.approx(0.12), 0.0, True)


def test_a_first_call_that_fails_leaves_nothing_spent_by_the_others(ran):
    plan, skeleton, report = _run_of(1, failing=0)
    ran("nw.transforms", report)
    error = _error_of(lambda: BaseTransform().execute(_Project(), plan, skeleton))
    assert cost_carried_by(error) == CostTotal(0.0, 0.0, True)


def test_a_result_that_cannot_become_an_annotation_was_still_paid_for(ran):
    boom = ValueError("prose, not json")

    class Unreadable(BaseTransform):
        def _complete_annotation(self, skeleton, artifact):
            raise boom

    plan, skeleton, report = _run_of(4)
    ran("nw.transforms", report)
    error = _error_of(lambda: Unreadable().execute(_Project(), plan, skeleton))
    assert error is boom
    assert cost_carried_by(error) == CostTotal(pytest.approx(0.16), 0.0, False)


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
    assert cost_carried_by(error).cost_usd_actual == pytest.approx(0.08)


def test_a_shot_says_what_its_calls_cost(ran, monkeypatch):
    plan, _, report = _run_of(3, failing=2)
    ran("nw.transforms._adapters.render_strategy", report)
    monkeypatch.setattr("nw.workflow.prepare_shot", lambda *a, **k: object())
    error = _error_of(lambda: _render_transform().execute(_Project(), plan, _render_skeleton()))
    assert error is report.outcomes[2].error
    assert cost_carried_by(error) == CostTotal(pytest.approx(0.08), 0.0, True)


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
    assert cost_carried_by(error) == CostTotal(pytest.approx(0.12), 0.0, False)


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
    assert cost_carried_by(error) == CostTotal(pytest.approx(0.12), 0.0, True)


def test_a_shot_that_was_paid_for_and_not_materialized_says_its_cost(ran, monkeypatch):
    plan, _, report = _run_of(3)
    ran("nw.transforms._adapters.render_strategy", report)
    monkeypatch.setattr("nw.workflow.prepare_shot", lambda *a, **k: object())
    transform = _render_transform()

    def broken(prep, plan, artifacts):
        raise RuntimeError("ffmpeg died")

    monkeypatch.setattr(type(transform._strategy), "materialize", staticmethod(broken))
    error = _error_of(lambda: transform.execute(_Project(), plan, _render_skeleton()))
    assert str(error) == "ffmpeg died"
    assert cost_carried_by(error) == CostTotal(pytest.approx(0.12), 0.0, False)


def test_storyboard_pictures_that_cannot_be_fetched_were_still_paid_for(ran, monkeypatch, tmp_path):
    from types import SimpleNamespace

    def gone(url, path):
        raise OSError("the link expired")

    plan, skeleton = _plan(2, cost=0.04), _skel(2)
    made = {
        i: _artifact("ab"[i], skeleton[i].provenance).model_copy(update={"url": "https://x/p.png"})
        for i in range(2)
    }
    ran("nw.storyboard", _report(plan.calls, succeeded=made))
    monkeypatch.setattr("nw.storyboard._download_to", gone)
    error = _error_of(
        lambda: nw.execute_render_panel_images(
            SimpleNamespace(root=tmp_path), SimpleNamespace(panels=()), plan, ["a", "b"]
        )
    )
    assert str(error) == "the link expired"
    assert cost_carried_by(error) == CostTotal(pytest.approx(0.08), 0.0, False)


# --- the error itself -------------------------------------------------------


@pytest.mark.parametrize(
    "own, total",
    [
        ({"cost_usd_actual": 1.0, "has_unknown_costs": False}, CostTotal(1.08, 0.0, False)),
        ({"cost_usd_actual": 1.0, "cost_usd_actual_is_lower_bound": True}, CostTotal(1.08, 0.0, True)),
        ({"cost_usd_actual": None}, CostTotal(0.08, 0.0, True)),
        ({"cost_usd_actual": float("nan")}, CostTotal(0.08, 0.0, True)),
        ({"cost_usd_actual": -1.0}, CostTotal(0.08, 0.0, True)),
    ],
)
def test_a_cost_already_on_the_error_is_added_to(own, total):
    error = RuntimeError("inner")
    error.spend = own
    _, _, report = _run_of(2)
    with pytest.raises(RuntimeError), cost_on_failure(report):
        raise error
    got = cost_carried_by(error)
    assert (got.cost_usd_actual, got.has_unknown_costs) == (
        pytest.approx(total.cost_usd_actual),
        total.has_unknown_costs,
    )


@pytest.mark.parametrize("refusal", [AttributeError, ValueError])
def test_an_error_that_takes_no_attributes_is_raised_as_it_is(refusal):
    class Sealed(Exception):
        def __setattr__(self, name, value):
            raise refusal(name)

    boom = Sealed("no")
    _, _, report = _run_of(1)
    with pytest.raises(Sealed) as caught, cost_on_failure(report):
        raise boom
    assert caught.value is boom
    assert cost_carried_by(boom) is None


def test_an_error_with_a_spend_of_its_own_kind_keeps_it():
    error = RuntimeError("theirs")
    error.spend = 3.5
    _, _, report = _run_of(1)
    with pytest.raises(RuntimeError), cost_on_failure(report):
        raise error
    assert error.spend == 3.5 and cost_carried_by(error) is None


def test_the_cost_of_the_error_it_was_raised_from_is_added_to():
    _, _, report = _run_of(2)
    inner = RuntimeError("inner")
    inner.spend = {"cost_usd_actual": 1.0, "has_unknown_costs": False}
    with pytest.raises(ValueError) as caught, cost_on_failure(report):
        raise ValueError("outer") from inner
    assert cost_carried_by(caught.value) == CostTotal(pytest.approx(1.08), 0.0, False)


def test_an_interrupt_while_filing_says_what_the_run_cost():
    _, _, report = _run_of(2)
    with pytest.raises(KeyboardInterrupt) as caught, cost_on_failure(report):
        raise KeyboardInterrupt
    assert cost_carried_by(caught.value).cost_usd_actual == pytest.approx(0.08)


def test_what_the_cache_saved_is_carried_too():
    from types import SimpleNamespace

    report = SimpleNamespace(
        estimated_spend_usd=0.04, cache_hit_savings_usd=0.5, has_unknown_costs=False, failed=()
    )
    with pytest.raises(RuntimeError) as caught, cost_on_failure(report):
        raise RuntimeError("no")
    assert cost_carried_by(caught.value) == CostTotal(0.04, 0.5, False)


def test_what_a_run_cost_outlives_an_error_rebuilt_without_its_secret():
    error = RuntimeError({"detail": "sk-1"})  # str() is not built from string args
    error.spend = {"cost_usd_actual": 0.5, "has_unknown_costs": True, "note": "sk-1"}
    clean = redact_exception(error, {"fal": "sk-1"})
    assert clean is not error
    assert cost_carried_by(clean) == CostTotal(0.5, 0.0, True)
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
