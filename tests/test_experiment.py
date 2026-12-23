"""Tests for nw.experiment — clone_project + apply_to_projects."""

from __future__ import annotations

from pathlib import Path

import os
import pytest

import nw

from nw import (
    MappingStorage,
    Project,
    register_project_storage,
    ShotSpec,
    apply_to_projects,
    clone_project,
    summarize_all,
)


# The seeded project has a character, so cloning it warns (nw#258); the tests
# that are not about that warning do not need to hear it.
pytestmark = pytest.mark.filterwarnings("ignore::nw.experiment.CloneDropsGraphEntities")


def _seed_project(root: Path, *, title: str) -> Project:
    proj = Project.init(root, title=title)
    proj.add_character("thor", description="narrator")
    proj.upsert_shot(ShotSpec(id="s01", start_s=0, end_s=5))
    # Pretend the song was set:
    (proj.root / "song" / "song.wav").write_bytes(b"WAV")
    # Pretend a render happened:
    (proj.shot_dir("s01") / "output.mp4").write_bytes(b"mp4")
    # Pretend a script exists:
    (proj.root / "script" / "script.md").write_text("# script")
    return proj


def test_clone_preserves_song_and_characters_resets_outputs(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="Original")

    dst = tmp_path / "dst_v1"
    summary = clone_project(src, dst, title="V1")

    # Title was set to V1 on the clone.
    assert summary.title == "V1"
    # Song carries over.
    assert (dst / "song" / "song.wav").exists()
    # Characters carry over (preserve default).
    assert (dst / "characters" / "thor").is_dir()
    # Shots are reset to empty.
    assert (dst / "shots").is_dir()
    assert list((dst / "shots").iterdir()) == []
    # Output was reset.
    assert list((dst / "output").iterdir()) == []
    # Script subtree was reset (default).
    assert list((dst / "script").iterdir()) == []
    # Source unchanged.
    assert (src / "shots" / "s01" / "output.mp4").exists()


def test_clone_default_title_uses_dst_folder_name(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="Original")

    dst = tmp_path / "the_bells_v1_lipsync"
    summary = clone_project(src, dst)
    assert summary.title == "the_bells_v1_lipsync"


def test_clone_refuses_existing_dst(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    dst = tmp_path / "dst"
    clone_project(src, dst)
    with pytest.raises(FileExistsError):
        clone_project(src, dst)


def test_clone_force_overwrites(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    dst = tmp_path / "dst"
    clone_project(src, dst, title="first")
    clone_project(src, dst, title="second", force=True)
    assert Project(dst).read_spec().title == "second"


def test_clone_custom_preserve_and_reset(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="o")

    dst = tmp_path / "dst"
    # Preserve the script too; reset only output.
    clone_project(src, dst, preserve=("song", "characters", "script"), reset=("output",))
    assert (dst / "script" / "script.md").exists()  # preserved
    assert list((dst / "output").iterdir()) == []   # reset
    # Shots were NOT in the reset set, so they aren't present at all
    # (because they weren't preserved either) — directory may not exist.


def test_clone_logs_decision(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    dst = tmp_path / "dst"
    clone_project(src, dst)
    decisions_file = dst / ".nw" / "decisions.jsonl"
    assert decisions_file.exists()
    text = decisions_file.read_text()
    assert "clone_project" in text
    assert str(src) in text


# --- apply_to_projects -------------------------------------------------------


def test_apply_to_projects_sequential(tmp_path):
    roots = []
    for i, t in enumerate(["A", "B", "C"]):
        root = tmp_path / f"p{i}"
        _seed_project(root, title=t)
        roots.append(root)

    titles = apply_to_projects(roots, lambda p: p.read_spec().title)
    assert titles == ["A", "B", "C"]


def test_apply_to_projects_parallel(tmp_path):
    roots = []
    for i in range(4):
        root = tmp_path / f"p{i}"
        _seed_project(root, title=f"P{i}")
        roots.append(root)

    titles = apply_to_projects(roots, lambda p: p.read_spec().title, parallel=True)
    # Order is preserved even with parallel=True (matches roots iteration order).
    assert titles == ["P0", "P1", "P2", "P3"]


def test_summarize_all_returns_summaries(tmp_path):
    roots = []
    for i in range(2):
        root = tmp_path / f"p{i}"
        _seed_project(root, title=f"P{i}")
        roots.append(root)

    summaries = summarize_all(roots)
    assert len(summaries) == 2
    assert summaries[0].title == "P0"
    assert summaries[1].title == "P1"
    assert all(s.character_count == 1 for s in summaries)
    assert all(s.rendered_shot_count == 1 for s in summaries)


def test_clone_refuses_a_folder_that_is_not_a_project(tmp_path):
    (tmp_path / "plain").mkdir()
    with pytest.raises(FileNotFoundError, match="not an nw project"):
        clone_project(tmp_path / "plain", tmp_path / "dst")


def test_clone_refuses_a_genre_storage_project_by_name(tmp_path):
    """nw#236: a project whose documents live in a genre's storage cannot be
    cloned by copying folders; say so instead of 'no project.json'."""
    from lacing.store import MemoryStore

    from nw.storage import project_storages

    root = tmp_path / "genre_proj"
    stores: dict = {}
    storage = MappingStorage(
        root=root, graph={}, docs={},
        store_factory=lambda m: stores.setdefault(id(m), MemoryStore()),
    )
    Project.init(root, storage=storage)
    register_project_storage("test_clone", lambda r: storage if r == root.resolve() else None)
    try:
        with pytest.raises(ValueError, match="folder layout"):
            clone_project(root, tmp_path / "dst")
    finally:
        del project_storages["test_clone"]


def test_a_clone_is_its_own_tenant_and_is_not_re_migrated(tmp_path, monkeypatch):
    """nw#251: a copied tenant id would share the source's rows on a shared
    graph backend; a dropped sentinel would re-run the pre-graph migration."""
    import nw.project as project_module
    from nw.storage import TENANT_KEY, FolderStorage

    src = tmp_path / "src"
    _seed_project(src, title="Original")
    src_tenant = FolderStorage(src).docs["project.json"][TENANT_KEY]

    migrations = []
    real = project_module.migrate_to_graph
    monkeypatch.setattr(
        project_module, "migrate_to_graph", lambda root, **k: migrations.append(root) or real(root, **k)
    )
    clone_project(src, tmp_path / "dst")
    dst_tenant = FolderStorage(tmp_path / "dst").docs["project.json"][TENANT_KEY]
    assert dst_tenant and dst_tenant != src_tenant
    assert migrations == []
    assert (tmp_path / "dst" / ".nw" / "migrated_to_graph").is_file()
    assert FolderStorage(src).docs["project.json"][TENANT_KEY] == src_tenant  # source untouched


def test_a_clone_of_a_legacy_project_with_a_song_gets_its_own_tenant(tmp_path):
    """A project without a minted tenant falls back to its song's hash, which a
    preserved song/ shares: the clone must still not alias the source."""
    import json

    from nw.migrate import project_tenant_id
    from nw.storage import TENANT_KEY, FolderStorage

    src = tmp_path / "legacy"
    (src / "song").mkdir(parents=True)
    (src / "song" / "song.wav").write_bytes(b"RIFF-legacy")
    (src / "project.json").write_text(json.dumps({
        "schema_version": 1, "title": "legacy",
        "song": {"audio_path": "song/song.wav", "duration_s": 1.0},
    }))
    clone_project(src, tmp_path / "dst")
    assert FolderStorage(tmp_path / "dst").docs["project.json"][TENANT_KEY]
    assert project_tenant_id(tmp_path / "dst") != project_tenant_id(src)


def test_a_graph_native_clone_carries_the_refs_of_the_folders_it_preserves(tmp_path):
    """nw#278 (option A of nw#258): ``characters/`` brings its character-ref rows
    and ``environments/`` its environment-ref rows, anchored to the clone."""
    import warnings

    from nw.experiment import CloneDropsGraphEntities
    from nw.graph import ProjectGraph
    from nw.storage import TENANT_KEY, FolderStorage

    src = tmp_path / "src"
    proj = _seed_project(src, title="Original")  # adds character "thor"
    proj.add_environment("studio", description="a studio")
    with warnings.catch_warnings():  # nothing is dropped any more: no warning
        warnings.simplefilter("error", CloneDropsGraphEntities)
        clone_project(src, tmp_path / "dst", preserve=("song", "characters", "environments"))

    dst = ProjectGraph(tmp_path / "dst")
    assert [c.body.name for c in dst.character_refs()] == ["thor"]
    assert [e.body.name for e in dst.environment_refs()] == ["studio"]
    assert Project(tmp_path / "dst").read_spec().characters  # read_spec() lists them
    assert dst.asset_id != "" and FolderStorage(tmp_path / "dst").docs["project.json"][TENANT_KEY]
    # the source is untouched, and the clone's rows are its own (editing one leaves the other)
    Project(tmp_path / "dst").add_character("zed", description="new")
    assert [c.body.name for c in ProjectGraph(src).character_refs()] == ["thor"]


def test_a_clone_carries_only_the_refs_of_folders_it_preserves(tmp_path):
    from nw.graph import ProjectGraph

    src = tmp_path / "src"
    proj = _seed_project(src, title="Original")
    proj.add_environment("studio", description="a studio")
    clone_project(src, tmp_path / "only_song", preserve=("song",))
    assert ProjectGraph(tmp_path / "only_song").character_refs() == []
    assert ProjectGraph(tmp_path / "only_song").environment_refs() == []
    clone_project(src, tmp_path / "chars", preserve=("song", "characters"))
    assert len(ProjectGraph(tmp_path / "chars").character_refs()) == 1
    assert ProjectGraph(tmp_path / "chars").environment_refs() == []


def test_sections_follow_the_scripts_preserve_or_reset_choice(tmp_path):
    from nw.graph import ProjectGraph
    from nw.bodies.section import SectionBodyV1
    from lacing import TimeInterval

    src = tmp_path / "src"
    _seed_project(src, title="Original")
    ProjectGraph(src).upsert_section(
        SectionBodyV1(section_id="verse1", label="verse"), TimeInterval.from_seconds(0, 4)
    )
    clone_project(src, tmp_path / "default")  # script is reset by default
    assert ProjectGraph(tmp_path / "default").sections() == []
    clone_project(src, tmp_path / "kept", preserve=("song", "characters", "script"), reset=("shots", "output", ".nw"))
    assert [s.body.section_id for s in ProjectGraph(tmp_path / "kept").sections()] == ["verse1"]
    clone_project(src, tmp_path / "both", preserve=("script",), reset=("script",))  # reset wins
    assert ProjectGraph(tmp_path / "both").sections() == []


def test_a_clone_records_what_graph_rows_it_carried(tmp_path):
    from nw.graph import ProjectGraph

    src = tmp_path / "src"
    _seed_project(src, title="Original")
    clone_project(src, tmp_path / "dst")
    [decision] = [d for d in ProjectGraph(tmp_path / "dst").decisions() if d.body.kind == "clone_project"]
    assert decision.body.payload["carried_graph_rows"] == {"character-ref": 1}


def test_a_legacy_clone_still_gets_its_refs_by_migration_on_open(tmp_path):
    """No rows are carried from a legacy (unmigrated) source: its project.json is
    migrated on open, which is how it always got them."""
    from nw.experiment import _carry_graph_rows
    from nw.storage import FolderStorage

    src = tmp_path / "legacy"
    (src / "song").mkdir(parents=True)
    (src / "project.json").write_text('{"schema_version": 1, "title": "legacy"}')
    assert _carry_graph_rows(FolderStorage(src), tmp_path / "dst", preserved={"characters"}, reset=set()) == {}


def _files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("force", [True, False])
@pytest.mark.parametrize("target", [".", "..", "../..", "song", "link"])
def test_clone_target_must_not_hold_the_source(tmp_path, target, force):
    src = tmp_path / "shelf" / "src"
    _seed_project(src, title="o")
    (tmp_path / "shelf" / "neighbour.txt").write_text("kept")
    if target == "link":
        dst = tmp_path / "link"
        try:
            dst.symlink_to(src, target_is_directory=True)
        except OSError:
            pytest.skip("this system makes no symlinks")
    else:
        dst = src / target
    before = _files(tmp_path)
    with pytest.raises(ValueError if force else FileExistsError):
        clone_project(src, dst, force=force)
    assert _files(tmp_path) == before


def test_clone_target_is_compared_as_the_file_system_does(tmp_path):
    src = tmp_path / "Src"
    _seed_project(src, title="o")
    other_case = tmp_path / "sRC"
    if not other_case.exists():
        pytest.skip("names are case-sensitive here")
    before = _files(src)
    with pytest.raises(ValueError, match="source"):
        clone_project(src, other_case, force=True)
    assert _files(src) == before


def test_a_clone_kept_inside_its_source_can_be_replaced(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    dst = src / "variants" / "v1"
    clone_project(src, dst, title="first")
    clone_project(src, dst, title="second", force=True)
    assert Project(dst).read_spec().title == "second"
    assert Project(src).read_spec().title == "o"


def _link(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("this system makes no symlinks")


@pytest.mark.parametrize("target", ["src/song", "media", "media/song", "media/song/take"])
def test_clone_target_must_not_hold_what_the_source_links_to(tmp_path, target):
    src, media = tmp_path / "src", tmp_path / "media" / "song"
    _seed_project(src, title="o")
    media.parent.mkdir()
    (src / "song").rename(media)
    (media / "take").mkdir()
    _link(src / "song", media)
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="source|copied"):
        clone_project(src, tmp_path / target, force=True)
    assert _files(tmp_path) == before


def test_clone_target_must_not_hold_a_linked_file(tmp_path):
    src, media = tmp_path / "src", tmp_path / "media"
    _seed_project(src, title="o")
    media.mkdir()
    (src / "song" / "song.wav").rename(media / "song.wav")
    _link(src / "song" / "song.wav", media / "song.wav")
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="source"):
        clone_project(src, media, force=True)
    assert _files(tmp_path) == before
    clone_project(src, tmp_path / "dst")  # any other target is fine, twice
    clone_project(src, tmp_path / "dst", force=True)
    assert (tmp_path / "dst" / "song" / "song.wav").read_bytes() == b"WAV"


@pytest.mark.parametrize("argument", ["preserve", "reset"])
@pytest.mark.parametrize("name", ["../src/song", "a/../../src", "", ".", None])
def test_clone_subtrees_are_inside_the_project(tmp_path, argument, name):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    before = _files(tmp_path)
    name = str(src / "song") if name is None else name
    with pytest.raises(ValueError, match="subtree"):
        clone_project(src, tmp_path / "dst", **{argument: (name,)})
    assert _files(tmp_path) == before


@pytest.mark.parametrize("force", [True, False])
def test_clone_target_must_not_be_inside_a_copied_subtree(tmp_path, force):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    if force:
        _seed_project(src / "song" / "v1", title="kept")
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="copied"):
        clone_project(src, src / "song" / "v1", force=force)
    assert _files(tmp_path) == before


def test_clone_target_must_not_hold_a_link_on_the_way(tmp_path):
    src, hop, media = tmp_path / "src", tmp_path / "hop", tmp_path / "media" / "song"
    _seed_project(src, title="o")
    hop.mkdir()
    media.parent.mkdir()
    (src / "song").rename(media)
    _link(hop / "song", media)
    _link(src / "song", hop / "song")
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="source"):
        clone_project(src, hop, force=True)
    assert _files(tmp_path) == before and (src / "song" / "song.wav").exists()


@pytest.mark.parametrize("force", [True, False])
def test_clone_target_must_not_be_inside_a_folder_a_copied_one_links_to(tmp_path, force):
    src, media = tmp_path / "src", tmp_path / "media"
    _seed_project(src, title="o")
    (media / "more").mkdir(parents=True)
    _link(src / "song" / "extra", media)
    if force:
        _seed_project(media / "clone", title="kept")
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="copied"):
        clone_project(src, media / "clone", force=force)
    assert _files(tmp_path) == before


def test_clone_links_that_lead_nowhere_or_in_circles_are_no_obstacle(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    (src / "output").mkdir(exist_ok=True)
    _link(src / "output" / "nowhere", tmp_path / "gone")
    _link(src / "output" / "up", src)
    _link(src / "output" / "itself", src / "output" / "itself")
    (src / "variants" / "v1").mkdir(parents=True)  # empty: nothing to lose
    for dst in (tmp_path / "dst", src / "variants" / "v1"):
        for _ in range(2):
            clone_project(src, dst, force=True)
        assert (dst / "song" / "song.wav").read_bytes() == b"WAV"


@pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs POSIX permissions"
)
def test_clone_a_link_to_an_unreadable_folder_is_no_obstacle(tmp_path):
    src, closed = tmp_path / "src", tmp_path / "closed"
    _seed_project(src, title="o")
    (src / "output").mkdir(exist_ok=True)
    (closed / "in").mkdir(parents=True)
    _link(src / "output" / "closed", closed / "in")
    closed.chmod(0)
    try:
        for _ in range(2):
            clone_project(src, tmp_path / "dst", force=True)
    finally:
        closed.chmod(0o700)
    assert (tmp_path / "dst" / "song" / "song.wav").read_bytes() == b"WAV"


@pytest.mark.parametrize("target", ["one", "two", "media", "media/deep"])
def test_clone_target_must_not_hold_a_link_in_the_middle_of_a_path(tmp_path, target):
    """``song`` leads to ``one/a/song``, where ``a`` is a link to ``two/b``, itself one."""
    src, media = tmp_path / "src", tmp_path / "media" / "deep"
    _seed_project(src, title="o")
    for folder in (media, tmp_path / "one", tmp_path / "two"):
        folder.mkdir(parents=True)
    (src / "song").rename(media / "song")
    _link(tmp_path / "two" / "b", media)
    _link(tmp_path / "one" / "a", tmp_path / "two" / "b")
    _link(src / "song", tmp_path / "one" / "a" / "song")
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="source"):
        clone_project(src, tmp_path / target, force=True)
    assert _files(tmp_path) == before
    assert (src / "song" / "song.wav").read_bytes() == b"WAV"


def test_clone_target_must_not_hold_a_folder_a_relative_link_goes_through(tmp_path):
    src, hop = tmp_path / "src", tmp_path / "hop"
    _seed_project(src, title="o")
    hop.mkdir()
    (tmp_path / "media").mkdir()
    (src / "song").rename(tmp_path / "media" / "song")
    _link(hop / "up", tmp_path / "media")
    try:
        (src / "song").symlink_to(
            Path("..", "hop", "up", "song"), target_is_directory=True
        )
    except OSError:
        pytest.skip("this system makes no symlinks")
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="source"):
        clone_project(src, hop, force=True)
    assert _files(tmp_path) == before


def test_an_earlier_clone_with_links_of_its_own_can_be_replaced(tmp_path):
    src, media = tmp_path / "src", tmp_path / "media"
    _seed_project(src, title="o")
    media.mkdir()
    for clone in (tmp_path / "dst", src / "variants" / "v1"):
        clone_project(src, clone)
        _link(clone / "output" / "media", media)
        _link(clone / "output" / "source", src)
        clone_project(src, clone, force=True)
        assert (clone / "song" / "song.wav").read_bytes() == b"WAV"
    assert media.is_dir() and Project(src).read_spec().title == "o"


@pytest.mark.parametrize("subtree", ["shots", "song"])
def test_clone_target_must_not_hold_what_a_link_behind_a_link_leads_to(tmp_path, subtree):
    """``shots`` leads to ``ext``, where ``take1`` leads into the target."""
    src, ext, dst = tmp_path / "src", tmp_path / "ext", tmp_path / "dst"
    _seed_project(src, title="o")
    ext.mkdir()
    (dst / "take1").mkdir(parents=True)
    (dst / "take1" / "a.mp4").write_bytes(b"MP4")
    _link(ext / "take1", dst / "take1")
    _link(src / subtree / "ext", ext)
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="needs .*take1"):
        clone_project(src, dst, force=True)
    assert _files(tmp_path) == before


def test_clone_target_must_not_hold_a_folder_that_a_path_leaves_again(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    _seed_project(src, title="o")
    (dst / "sub").mkdir(parents=True)
    (tmp_path / "media").mkdir()
    (src / "song").rename(tmp_path / "media" / "song")
    through = Path("..", "dst", "sub", "..", "..", "media", "song")
    try:
        (src / "song").symlink_to(through, target_is_directory=True)
    except OSError:
        pytest.skip("this system makes no symlinks")
    if not (src / "song").exists():
        pytest.skip("this system reads '..' from the text")
    with pytest.raises(ValueError, match="needs .*sub"):
        clone_project(src, dst, force=True)
    assert (src / "song" / "song.wav").exists()


def test_a_link_to_the_earlier_clone_is_no_obstacle(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    for dst in (tmp_path / "dst", src / "variants" / "v1"):
        clone_project(src, dst)
        latest = src / "output" / f"latest-{dst.name}"
        latest.parent.mkdir(exist_ok=True)
        _link(latest, dst)
        _link(src / "output" / f"final-{dst.name}.mp4", dst / "output" / "not-yet.mp4")
        clone_project(src, dst, force=True)
        assert (latest / "song" / "song.wav").read_bytes() == b"WAV"


def test_a_link_to_a_target_that_is_no_project_is_refused(tmp_path):
    src, media = tmp_path / "src", tmp_path / "media"
    _seed_project(src, title="o")
    media.mkdir()
    (media / "a.mp4").write_bytes(b"MP4")
    _link(src / "media", media)
    with pytest.raises(ValueError, match="needs"):
        clone_project(src, media, force=True)
    assert (media / "a.mp4").exists()


@pytest.mark.parametrize("target", ["dst", "shelf/v1"])
def test_a_copied_link_to_a_target_that_is_not_there_yet_is_refused(tmp_path, target):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    _link(src / "song" / "next", tmp_path / Path(target).parts[0])
    with pytest.raises(ValueError, match="leads to it"):
        clone_project(src, tmp_path / target)
    assert not (tmp_path / target).exists()


def test_an_empty_folder_of_the_project_itself_is_no_target(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    (src / "shots").mkdir(exist_ok=True)
    with pytest.raises(ValueError, match="part of the source"):
        clone_project(src, src / "shots", force=True)


def test_a_preserved_subtree_behind_a_linked_parent_and_a_long_chain(tmp_path):
    src, media = tmp_path / "src", tmp_path / "media"
    _seed_project(src, title="o")
    (media / "mus").mkdir(parents=True)
    (media / "mus" / "a.wav").write_bytes(b"A")
    hops = [tmp_path / f"hop{n}" for n in range(20)]
    for hop, target in zip(hops, [media, *hops]):
        _link(hop, target)
    _link(src / "assets", hops[-1])
    with pytest.raises(ValueError, match="needs .*mus"):
        clone_project(src, media, preserve=("assets/mus",), force=True)
    assert (media / "mus" / "a.wav").exists()


def test_more_folders_than_can_be_checked_are_refused(tmp_path, monkeypatch):
    from nw import experiment

    src, big, dst = tmp_path / "src", tmp_path / "big", tmp_path / "dst"
    _seed_project(src, title="o")
    clone_project(src, dst)
    for n in range(30):
        (big / str(n)).mkdir(parents=True)
    (src / "output").mkdir(exist_ok=True)
    _link(src / "output" / "big", big)
    monkeypatch.setattr(experiment, "_MAX_FOLDERS", 25)
    with pytest.raises(ValueError, match="too many to check"):
        clone_project(src, dst, force=True)
    clone_project(src, tmp_path / "new")


def test_a_clone_finds_what_is_behind_many_links(tmp_path):
    """Each folder leads to the next: the way through all of them is too long to follow."""
    src, lib, dst = tmp_path / "src", tmp_path / "lib", tmp_path / "dst"
    _seed_project(src, title="o")
    clone_project(src, dst)
    (dst / "output" / "take.mp4").write_bytes(b"MP4")
    for n in range(60):
        (lib / f"t{n:02}").mkdir(parents=True)
        _link(lib / f"t{n:02}" / "next", lib / f"t{(n + 1) % 60:02}")
    _link(lib / "t37" / "take", dst / "output" / "take.mp4")
    (src / "output").mkdir(exist_ok=True)
    _link(src / "output" / "lib", lib)
    with pytest.raises(ValueError, match="needs .*take.mp4"):
        clone_project(src, dst, force=True)
    assert (src / "output" / "lib" / "t37" / "take").read_bytes() == b"MP4"


def test_only_folders_behind_links_count_for_the_limit(tmp_path, monkeypatch):
    from nw import experiment

    src, media = tmp_path / "src", tmp_path / "media"
    _seed_project(src, title="o")
    media.mkdir()
    (src / "output").mkdir(exist_ok=True)
    for n in range(20):
        (src / "song" / str(n)).mkdir()
        (media / f"{n}.mp4").write_bytes(b"MP4")
        _link(src / "output" / f"{n}.mp4", media / f"{n}.mp4")
    _link(src / "output" / "self", src)
    monkeypatch.setattr(experiment, "_MAX_FOLDERS", 3)
    for force in (False, True):
        clone_project(src, tmp_path / "dst", force=force)


@pytest.mark.parametrize("is_clone", [True, False])
def test_a_target_in_a_folder_that_a_link_leads_to(tmp_path, is_clone):
    src, shelf = tmp_path / "src", tmp_path / "shelf"
    _seed_project(src, title="o")
    shelf.mkdir()
    if is_clone:
        clone_project(src, shelf / "v1")
    else:
        (shelf / "v1").mkdir()
        (shelf / "v1" / "a.mp4").write_bytes(b"MP4")
    _link(src / "media", shelf)
    if is_clone:
        clone_project(src, shelf / "v1", force=True)
        return
    with pytest.raises(ValueError, match="would be removed"):
        clone_project(src, shelf / "v1", force=True)
    assert (src / "media" / "v1" / "a.mp4").exists()


@pytest.mark.parametrize("through", [False, True])
def test_a_link_to_the_earlier_clone_that_cannot_stay_is_refused(tmp_path, through):
    """One that is copied, or one that goes through a link inside the clone."""
    src, dst = tmp_path / "src", tmp_path / "dst"
    _seed_project(src, title="o")
    clone_project(src, dst)
    if through:
        _link(dst / "me", dst)
        (src / "output").mkdir(exist_ok=True)
        _link(src / "output" / "last", dst / "me")
    else:
        _link(src / "song" / "last", dst)
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="needs"):
        clone_project(src, dst, force=True)
    assert _files(tmp_path) == before


def test_a_link_that_leads_nowhere_through_the_target_is_no_obstacle(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    _seed_project(src, title="o")
    clone_project(src, dst)
    (src / "output").mkdir(exist_ok=True)
    _link(dst / "output" / "gone", dst / "output" / "nothing")
    _link(dst / "output" / "circle", dst / "output" / "circle")
    for name in ("gone", "circle"):
        _link(src / "output" / name, dst / "output" / name)
    clone_project(src, dst, force=True)


@pytest.mark.parametrize(
    "target, leads_to",
    [
        ("dst", "DST"),
        ("dst", "dst/song"),
        ("dst", "dst/../media"),
        ("new/dst", "new/../media"),
        ("d\u00e9j\u00e0", "de\u0301ja\u0300"),
    ],
)
def test_a_copied_link_to_or_into_a_target_to_come_is_refused(tmp_path, target, leads_to):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    (tmp_path / "media").mkdir()
    _link(src / "song" / "next", tmp_path / Path(leads_to))
    if (src / "song" / "next").exists():
        pytest.skip("this system reads '..' from the text")
    with pytest.raises(ValueError, match="leads to it"):
        clone_project(src, tmp_path / target)
    assert not (tmp_path / target).exists()


@pytest.mark.parametrize(
    "own", ["shots/s1", "script/a", "environments", "song/new", "storyboard"]
)
def test_an_empty_folder_inside_the_project_s_own_is_no_target(tmp_path, own):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    (src / own).mkdir(parents=True, exist_ok=True)
    with pytest.raises(ValueError):
        clone_project(src, src / own, force=True)
    assert (src / "project.json").exists() and (src / own).exists()


def test_a_subtree_to_copy_that_is_not_there_is_no_target(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    with pytest.raises(ValueError, match="leads to it"):
        clone_project(src, src / "stems", preserve=("song", "stems"))


def test_a_link_to_an_empty_target_is_no_obstacle(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    _seed_project(src, title="o")
    dst.mkdir()
    (src / "output").mkdir(exist_ok=True)
    _link(src / "output" / "next", dst)
    clone_project(src, dst, force=True)
    assert (src / "output" / "next" / "song" / "song.wav").exists()


def test_a_folder_with_files_inside_the_source_is_no_target(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    (src / "media").mkdir()
    (src / "media" / "a.mp4").write_bytes(b"MP4")
    with pytest.raises(ValueError, match="the target is a part of the source"):
        clone_project(src, src / "media", force=True)
    assert (src / "media" / "a.mp4").exists()


def test_an_empty_subtree_that_was_named_is_no_target(tmp_path):
    src = tmp_path / "src"
    _seed_project(src, title="o")
    (src / "stems").mkdir()
    for names in (dict(preserve=("song", "stems")), dict(reset=("stems",))):
        with pytest.raises(ValueError):
            clone_project(src, src / "stems", force=True, **names)
    assert (src / "stems").is_dir() and not list((src / "stems").iterdir())


def test_a_folder_that_is_copied_and_not_is_checked_as_copied(tmp_path):
    """``m`` holds the target, and is met twice: at the top, and in what is copied."""
    src, m = tmp_path / "src", tmp_path / "m"
    _seed_project(src, title="o")
    m.mkdir()
    clone_project(src, m / "new")
    _link(src / "m", m)
    (src / "song" / "deep" / "er").mkdir(parents=True)
    _link(src / "song" / "deep" / "er" / "m", m)
    with pytest.raises(ValueError, match="which is copied"):
        clone_project(src, m / "new", force=True)


def test_the_limit_is_not_for_a_new_target(tmp_path, monkeypatch):
    from nw import experiment

    src, big = tmp_path / "src", tmp_path / "big"
    _seed_project(src, title="o")
    for n in range(10):
        (big / str(n)).mkdir(parents=True)
    _link(src / "song" / "big", big)
    monkeypatch.setattr(experiment, "_MAX_FOLDERS", 3)
    clone_project(src, tmp_path / "new")
    assert (tmp_path / "new" / "song" / "big" / "9").is_dir()


@pytest.mark.skipif(
    os.name == "nt" or getattr(os, "geteuid", lambda: 0)() == 0,
    reason="needs a folder that this user cannot list",
)
def test_a_folder_that_cannot_be_listed_is_passed_over(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    _seed_project(src, title="o")
    clone_project(src, dst)
    closed = src / "output" / "closed"
    closed.mkdir(parents=True)
    closed.chmod(0o311)
    try:
        clone_project(src, dst, force=True)
    finally:
        closed.chmod(0o755)


def test_a_subtree_that_is_not_there_does_not_stop_a_clone(tmp_path, monkeypatch):
    """Where case counts, ``PROJ`` is another folder than the ``proj`` the source is in."""
    from nw import experiment

    src, dst = tmp_path / "proj" / "src", tmp_path / "PROJ"
    _seed_project(src, title="o")
    (src / "lyrics").rmdir()
    identity = experiment._identity
    monkeypatch.setattr(
        experiment,
        "_identity",
        lambda path: None if Path(path).name == "PROJ" else identity(path),
    )
    experiment._check_links_spare_target(src, dst, preserve=("song", "lyrics"))
