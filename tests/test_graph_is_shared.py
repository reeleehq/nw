"""``graph_is_shared`` agrees with what the store factory opens (nw#311).

No Postgres server needed: ``PostgresStore`` is replaced by a stand-in.
"""

import lacing.store
import pytest
from lacing import SqliteStore

from nw.graph_backend import graph_is_shared, iter_scope_stores, open_graph_store
from nw.migrate import open_project_graph_readonly

URL = "postgresql://nobody@localhost/none"


@pytest.mark.parametrize(
    "env, shared",
    [
        ({}, False),
        ({"NW_GRAPH_DB_URL": URL}, False),
        ({"NW_GRAPH_BACKEND": "postgres"}, False),
        ({"NW_GRAPH_BACKEND": "postgres", "NW_GRAPH_DB_URL": "  "}, False),
        ({"NW_GRAPH_BACKEND": " Postgres ", "NW_GRAPH_DB_URL": URL}, True),
    ],
)
def test_the_helper_and_the_factory_agree(tmp_path, monkeypatch, env, shared):
    monkeypatch.setattr(lacing.store, "PostgresStore", lambda *a, **k: "postgres")
    assert graph_is_shared(env) is shared
    store = open_graph_store(tmp_path / "project.annot.sqlite", asset_id="a", env=env)
    assert isinstance(store, SqliteStore) is not shared


def test_the_fallback_does_not_create_files_for_absent_scopes(tmp_path):
    db = tmp_path / "storyboard.annot.sqlite"
    env = {"NW_GRAPH_BACKEND": "postgres"}
    with iter_scope_stores({"storyboard": db}, asset_id="a", env=env) as stores:
        assert list(stores) == []
    assert not db.exists()


def test_a_read_in_the_fallback_warns_and_creates_nothing(
    tmp_path, monkeypatch, caplog
):
    monkeypatch.setenv("NW_GRAPH_BACKEND", "postgres")
    monkeypatch.delenv("NW_GRAPH_DB_URL", raising=False)
    with pytest.raises(FileNotFoundError):
        open_project_graph_readonly(tmp_path)
    assert "falling back" in caplog.text
    assert list(tmp_path.iterdir()) == []
