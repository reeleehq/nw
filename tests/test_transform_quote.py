"""``BaseTransform.quote``: what ``execute`` spends outside the Plan (nw#284)."""

from __future__ import annotations

from nw.transforms import BaseTransform


def test_a_transform_spends_nothing_outside_its_plan_by_default():
    assert BaseTransform().quote(()) == 0.0


def test_a_transform_can_declare_unknown_outside_spend():
    class Pays(BaseTransform):
        def quote(self, skeletons, *, params=None):
            return None  # unknown, never free

    assert Pays().quote(()) is None


def test_a_transform_can_price_from_its_params():
    """A Transform that plans no skeletons prices from what it was asked for."""
    from pydantic import BaseModel

    class Params(BaseModel):
        count: int

    class PerCount(BaseTransform):
        def quote(self, skeletons, *, params=None):
            return None if params is None else 0.05 * params.count

    assert PerCount().quote((), params=Params(count=4)) == 0.2
    assert PerCount().quote(()) is None


def test_the_default_accepts_params():
    from pydantic import BaseModel

    class Params(BaseModel):
        count: int = 1

    assert BaseTransform().quote((), params=Params()) == 0.0


def test_params_is_keyword_only():
    import pytest
    from pydantic import BaseModel

    class Params(BaseModel):
        count: int = 1

    with pytest.raises(TypeError):
        BaseTransform().quote((), Params())
