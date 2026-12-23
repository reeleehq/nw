"""Tests for nw.workflow — prepare_shot / plan_render_shot / execute_render."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from nw import (
    Project,
    ShotSpec,
    SectionSpec,
    list_strategies,
    plan_render_shot,
    prepare_shot,
)


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    """Isolate falaw cache + journal so cache hits don't bleed across tests."""
    monkeypatch.setenv("FALAW_DATA_DIR", str(tmp_path / "_falaw"))
    monkeypatch.setenv("FALAW_CACHE_DIR", str(tmp_path / "_falaw" / "cache"))
    from falaw.events import clear_subscribers
    from falaw.journal import _default_journal
    _default_journal.cache_clear()
    clear_subscribers()
    yield
    clear_subscribers()
    _default_journal.cache_clear()


def _patch_fal_storage(monkeypatch):
    """Stub fal_client.upload_file so prepare_shot(upload=True) works offline."""
    counter = [0]

    def upload_file(path):
        counter[0] += 1
        return f"https://fal.storage/test/upload-{counter[0]}.bin"

    fake = types.SimpleNamespace(
        InProgress=type("IP", (), {"__init__": lambda s, l: None}),
        upload_file=upload_file,
    )
    monkeypatch.setitem(sys.modules, "fal_client", fake)


def _seed_project_with_one_shot(tmp_path, *, strategy: str, has_song: bool = True,
                                 has_character: bool = False,
                                 has_environment: bool = False) -> Project:
    proj = Project.init(tmp_path / "p")
    if has_song:
        # Make a tiny silent wav so song_path() returns something that exists.
        song = proj.root / "song" / "song.wav"
        song.write_bytes(_minimal_wav_bytes())
        from nw.schema import SongInfo
        proj.update_spec(song=SongInfo(audio_path="song/song.wav", duration_s=10.0, sample_rate=8000, bitrate=64000))

    if has_character:
        proj.add_character("thor", description="narrator")
        anchor = proj.character_dir("thor") / "selected" / "thor.png"
        anchor.parent.mkdir(parents=True, exist_ok=True)
        anchor.write_bytes(b"PNG-bytes-here")
        proj.set_character_anchor("thor", anchor)

    if has_environment:
        proj.add_environment("bell_tower", description="Gothic")
        env_img = proj.environment_dir("bell_tower") / "establishing.png"
        env_img.write_bytes(b"PNG-env-here")

    proj.upsert_section(SectionSpec(id="verse", start_s=0.0, end_s=10.0))
    proj.upsert_shot(
        ShotSpec(
            id="s01",
            start_s=0.0, end_s=8.0,
            section_id="verse",
            render_strategy=strategy,
            characters=("thor",) if has_character else (),
            environment="bell_tower" if has_environment else "",
            description="bell tower at moonlight",
            framing="medium",
        )
    )
    return proj


def _minimal_wav_bytes() -> bytes:
    """A tiny valid WAV file (44 bytes header + 0 samples) for testing."""
    import struct
    sample_rate = 8000
    bytes_per_sample = 1
    n_channels = 1
    n_frames = sample_rate * 10  # 10 seconds
    bits_per_sample = bytes_per_sample * 8
    block_align = n_channels * bytes_per_sample
    byte_rate = sample_rate * block_align
    data_size = n_frames * block_align
    riff_size = 36 + data_size
    header = (
        b"RIFF"
        + struct.pack("<I", riff_size)
        + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, n_channels, sample_rate, byte_rate, block_align, bits_per_sample)
        + b"data"
        + struct.pack("<I", data_size)
    )
    return header + (b"\x80" * data_size)


# --- registry --------------------------------------------------------------


def test_built_in_strategies_registered():
    names = list_strategies()
    for expected in ("lipsync", "image_to_video", "text_to_video", "still"):
        assert expected in names


# --- prepare_shot ----------------------------------------------------------


def test_prepare_shot_extracts_audio_slice(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(tmp_path, strategy="still", has_character=True)
    prep = prepare_shot(proj, "s01", upload=False)
    assert prep.audio_slice_path.exists()
    assert prep.audio_slice_path.name == "audio.wav"


def test_prepare_shot_no_upload_leaves_urls_empty(tmp_path):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still", has_character=True)
    prep = prepare_shot(proj, "s01", upload=False)
    assert prep.audio_slice_url == ""
    assert prep.character_anchor_urls == {}
    assert prep.environment_anchor_url == ""


def test_prepare_shot_upload_populates_urls(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(
        tmp_path, strategy="lipsync", has_character=True
    )
    prep = prepare_shot(proj, "s01", upload=True)
    assert prep.audio_slice_url.startswith("https://")
    assert "thor" in prep.character_anchor_urls
    assert prep.character_anchor_urls["thor"].startswith("https://")


def test_prepare_shot_resolves_environment(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(
        tmp_path, strategy="image_to_video", has_environment=True
    )
    prep = prepare_shot(proj, "s01", upload=True)
    assert prep.environment_anchor_path is not None
    assert prep.environment_anchor_path.name == "establishing.png"
    assert prep.environment_anchor_url.startswith("https://")


def test_prepare_shot_unknown_id_raises(tmp_path):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still", has_character=True)
    with pytest.raises(KeyError, match="No shot 'nope'"):
        prepare_shot(proj, "nope", upload=False)


# --- plan_render_shot ------------------------------------------------------


def test_plan_lipsync_single_call_high_quality(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(tmp_path, strategy="lipsync", has_character=True)
    prep = prepare_shot(proj, "s01")
    plan = plan_render_shot(prep)
    assert len(plan.calls) == 1
    call = plan.calls[0]
    assert call.tool == "animate_face"
    # Default quality="balanced" gets bumped to "high" in lipsync to pick omnihuman.
    assert "omnihuman" in call.application
    assert call.estimated_cost_usd > 0
    assert call.metadata["strategy"] == "lipsync"


def test_plan_lipsync_avatar_override(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(tmp_path, strategy="lipsync", has_character=True)
    prep = prepare_shot(proj, "s01")
    plan = plan_render_shot(
        prep, model_overrides={"avatar": "fal-ai/ai-avatar"}
    )
    assert plan.calls[0].application == "fal-ai/ai-avatar"


def test_plan_lipsync_without_character_raises(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(tmp_path, strategy="lipsync", has_character=False)
    prep = prepare_shot(proj, "s01")
    with pytest.raises(RuntimeError, match="no character anchor"):
        plan_render_shot(prep)


def test_plan_image_to_video_with_environment_one_call(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(
        tmp_path, strategy="image_to_video", has_environment=True
    )
    prep = prepare_shot(proj, "s01")
    plan = plan_render_shot(prep)
    # Environment present → only the i2v call needed (no fresh-still gen).
    assert len(plan.calls) == 1
    assert plan.calls[0].tool == "image_to_video"


def test_plan_image_to_video_without_environment_two_calls(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(
        tmp_path, strategy="image_to_video", has_environment=False
    )
    prep = prepare_shot(proj, "s01")
    plan = plan_render_shot(prep)
    # No environment → fresh-still gen + i2v = 2 calls.
    assert len(plan.calls) == 2
    assert plan.calls[0].tool == "generate_image"
    assert plan.calls[1].tool == "image_to_video"
    # Second call references the first via placeholder.
    assert plan.calls[1].arguments.get("image_url") == "<from 0>"


def test_plan_text_to_video_single_call(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(tmp_path, strategy="text_to_video")
    prep = prepare_shot(proj, "s01")
    plan = plan_render_shot(prep)
    assert len(plan.calls) == 1
    assert plan.calls[0].tool == "text_to_video"


def test_plan_still_with_anchor_zero_calls(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(
        tmp_path, strategy="still", has_environment=True
    )
    prep = prepare_shot(proj, "s01")
    plan = plan_render_shot(prep)
    # When an anchor exists, "still" can run entirely locally.
    assert len(plan.calls) == 0
    assert plan.total_cost_usd == 0.0


def test_plan_still_without_anchor_one_call(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(
        tmp_path, strategy="still", has_character=False, has_environment=False
    )
    prep = prepare_shot(proj, "s01")
    plan = plan_render_shot(prep)
    assert len(plan.calls) == 1
    assert plan.calls[0].tool == "generate_image"


def test_plan_unknown_strategy_raises(tmp_path, monkeypatch):
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(
        tmp_path, strategy="weird_strategy", has_character=True
    )
    prep = prepare_shot(proj, "s01")
    with pytest.raises(KeyError, match="No render strategy 'weird_strategy'"):
        plan_render_shot(prep)


# --- end-to-end with stubbed fal --------------------------------------------


def test_end_to_end_lipsync_planning_only(tmp_path, monkeypatch):
    """The full happy-path planning workflow, no execute."""
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(tmp_path, strategy="lipsync", has_character=True)

    # Step 1: prepare (local + uploads).
    prep = prepare_shot(proj, "s01")
    assert prep.shot_id == "s01"

    # Step 2: plan (pure data, no fal).
    plan = plan_render_shot(prep)
    assert len(plan.calls) == 1
    assert plan.has_unknown_costs is False
    cost = plan.total_cost_usd
    assert cost > 0  # should be ~0.10/s * 8s = 0.80 for omnihuman

    # Inspect: budget gate works.
    if cost > 100:
        pytest.fail(f"cost {cost} suspiciously high; check pricing data")

    # All cost predictions are based on populated cost_estimate, not None.
    assert all(c.estimated_cost_usd is not None for c in plan.calls)


# --- the slice follows the shot and the song -------------------------------


def _slice_seconds(prep) -> float:
    import wave

    with wave.open(str(prep.audio_slice_path)) as w:
        return w.getnframes() / w.getframerate()


@pytest.fixture
def cuts(monkeypatch):
    """The real cuts made, as (song, start, end)."""
    from nw import workflow

    made, cut = [], workflow._cut_audio

    def counted(song, start_s, end_s, out):
        made.append((song.name, start_s, end_s))
        cut(song, start_s, end_s, out)

    monkeypatch.setattr(workflow, "_cut_audio", counted)
    return made


def test_the_slice_is_cut_once_while_nothing_changes(tmp_path, cuts):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    first = prepare_shot(proj, "s01", upload=False).audio_slice_path.read_bytes()
    assert prepare_shot(proj, "s01", upload=False).audio_slice_path.read_bytes() == first
    assert cuts == [("song.wav", 0.0, 8.0)]
    assert sorted(p.name for p in proj.shot_dir("s01").iterdir() if "audio" in p.name) == [
        "audio.json",
        "audio.wav",
    ]


def test_new_times_cut_the_slice_again(tmp_path, cuts):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    assert _slice_seconds(prepare_shot(proj, "s01", upload=False)) == pytest.approx(8, abs=0.1)
    shot = proj.read_spec().shot("s01")
    proj.upsert_shot(shot.model_copy(update={"start_s": 2.0, "end_s": 5.0}))
    assert _slice_seconds(prepare_shot(proj, "s01", upload=False)) == pytest.approx(3, abs=0.1)
    assert len(cuts) == 2


def test_a_new_start_alone_cuts_the_slice_again(tmp_path, cuts):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    prepare_shot(proj, "s01", upload=False)
    shot = proj.read_spec().shot("s01")
    proj.upsert_shot(shot.model_copy(update={"start_s": 2.0}))
    prepare_shot(proj, "s01", upload=False)
    assert cuts[1:] == [("song.wav", 2.0, 8.0)]


def test_a_new_song_cuts_the_slice_again_even_under_the_same_name(tmp_path, cuts):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    old = prepare_shot(proj, "s01", upload=False).audio_slice_path.read_bytes()
    other = tmp_path / "other" / "song.wav"
    other.parent.mkdir()
    other.write_bytes(_minimal_wav_bytes().replace(b"\x80", b"\x90"))
    proj.set_song(other)
    assert prepare_shot(proj, "s01", upload=False).audio_slice_path.read_bytes() != old
    assert len(cuts) == 2


def test_a_slice_with_no_record_is_cut_again(tmp_path, cuts):
    """Made by an earlier version, or by a run that stopped before the record."""
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    out = prepare_shot(proj, "s01", upload=False).audio_slice_path
    for record in (None, "{", "[]"):
        out.write_bytes(b"old")
        if record is None:
            out.with_suffix(".json").unlink()
        else:
            out.with_suffix(".json").write_text(record)
        with pytest.warns(UserWarning, match="kept as audio.previous"):
            again = prepare_shot(proj, "s01", upload=False).audio_slice_path
        assert again.read_bytes() != b"old"
    kept = sorted(out.parent.glob("audio.previous*.wav"))
    assert [p.read_bytes() for p in kept] == [b"old"] * 3


def test_the_slice_of_an_earlier_version_is_kept_when_it_is_the_same(tmp_path, recwarn):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    out = prepare_shot(proj, "s01", upload=False).audio_slice_path
    out.with_suffix(".json").unlink()
    prepare_shot(proj, "s01", upload=False)
    assert not list(out.parent.glob("audio.previous*"))
    assert not [w for w in recwarn if "previous" in str(w.message)]


def test_a_sound_put_there_by_hand_is_moved_aside_not_lost(tmp_path):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    out = prepare_shot(proj, "s01", upload=False).audio_slice_path
    out.write_bytes(b"mine")
    with pytest.warns(UserWarning, match="audio.previous.wav"):
        prepare_shot(proj, "s01", upload=False)
    assert (out.parent / "audio.previous.wav").read_bytes() == b"mine"
    assert _slice_seconds(prepare_shot(proj, "s01", upload=False)) == pytest.approx(8, abs=0.1)


@pytest.mark.filterwarnings("ignore:.*audio.previous")
def test_a_stop_between_the_slice_and_its_record_is_seen(tmp_path, monkeypatch):
    from nw import workflow

    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    prepare_shot(proj, "s01", upload=False)
    shot, write = proj.read_spec().shot("s01"), workflow.write_text_atomic
    proj.upsert_shot(shot.model_copy(update={"end_s": 3.0}))

    def stops(path, text):
        raise OSError("stopped")

    monkeypatch.setattr(workflow, "write_text_atomic", stops)
    with pytest.raises(OSError, match="stopped"):
        prepare_shot(proj, "s01", upload=False)
    monkeypatch.setattr(workflow, "write_text_atomic", write)
    proj.upsert_shot(shot)
    assert _slice_seconds(prepare_shot(proj, "s01", upload=False)) == pytest.approx(8, abs=0.1)


def test_a_cut_that_fails_leaves_the_slice_as_it_was(tmp_path, monkeypatch):
    from nw import workflow

    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    out = prepare_shot(proj, "s01", upload=False).audio_slice_path
    before = out.read_bytes()
    shot = proj.read_spec().shot("s01")

    def fails(song, start_s, end_s, cut):
        cut.write_bytes(b"half")
        raise OSError("disk full")

    monkeypatch.setattr(workflow, "_cut_audio", fails)
    proj.upsert_shot(shot.model_copy(update={"end_s": 5.0}))
    with pytest.raises(OSError, match="disk full"):
        prepare_shot(proj, "s01", upload=False)
    assert out.read_bytes() == before
    proj.upsert_shot(shot)
    assert prepare_shot(proj, "s01", upload=False).audio_slice_path.read_bytes() == before


def test_a_slice_is_used_when_the_song_is_not_there(tmp_path):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    before = prepare_shot(proj, "s01", upload=False).audio_slice_path.read_bytes()
    (proj.root / "song" / "song.wav").unlink()
    assert prepare_shot(proj, "s01", upload=False).audio_slice_path.read_bytes() == before


def test_without_the_song_a_slice_of_other_times_or_another_song_is_refused(tmp_path):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    prepare_shot(proj, "s01", upload=False)
    (proj.root / "song" / "song.wav").unlink()
    shot = proj.read_spec().shot("s01")
    proj.upsert_shot(shot.model_copy(update={"start_s": 2.0}))
    with pytest.raises(RuntimeError, match="0.0-8.0 s.*2.0-8.0 s.*not there"):
        prepare_shot(proj, "s01", upload=False)
    proj.upsert_shot(shot)
    other = tmp_path / "other.wav"
    other.write_bytes(_minimal_wav_bytes())
    proj.set_song(other, copy=False)
    other.unlink()
    with pytest.raises(RuntimeError, match="other.wav"):
        prepare_shot(proj, "s01", upload=False)


# --- plans made without uploads --------------------------------------------


def _calls(plan):
    return [(c.tool, c.application) for c in plan.calls]


@pytest.mark.parametrize("strategy", ["lipsync", "composite_lipsync", "image_to_video"])
@pytest.mark.parametrize("has_environment", [True, False])
def test_a_plan_without_uploads_has_the_calls_and_price_of_the_real_one(
    tmp_path, monkeypatch, strategy, has_environment
):
    if strategy == "composite_lipsync" and not has_environment:
        pytest.skip("needs an environment")
    _patch_fal_storage(monkeypatch)
    proj = _seed_project_with_one_shot(
        tmp_path, strategy=strategy, has_character=True, has_environment=has_environment
    )
    look = plan_render_shot(prepare_shot(proj, "s01", upload=False))
    real = plan_render_shot(prepare_shot(proj, "s01"))
    assert _calls(look) == _calls(real)
    assert look.total_cost_usd == real.total_cost_usd


@pytest.mark.parametrize("strategy", ["lipsync", "composite_lipsync", "image_to_video"])
def test_a_plan_without_uploads_is_refused_everywhere_before_any_call(
    tmp_path, monkeypatch, strategy
):
    from nw import annotations_at_tier, execute_render, workflow
    from nw.transforms import TransformInputs, get_transform
    from nw.transforms._adapters import render_strategy

    def never(*a, **k):
        raise AssertionError("a call was made")

    monkeypatch.setattr(workflow, "execute_plan_isolated", never)
    monkeypatch.setattr(render_strategy, "execute_plan_isolated", never)
    proj = _seed_project_with_one_shot(
        tmp_path, strategy=strategy, has_character=True, has_environment=True
    )
    prep = prepare_shot(proj, "s01", upload=False)
    with pytest.raises(RuntimeError, match="plan-only"):
        execute_render(prep, plan_render_shot(prep), project=proj)
    transform = get_transform(f"shot_to_render_result.fal.{strategy}")
    (shot,) = annotations_at_tier(proj.root, "shot")
    plan, skeleton = transform.plan(
        proj,
        TransformInputs(primary=(shot,)),
        params=render_strategy.RenderStrategyParams(upload=False),
    )
    for on_failure in ("halt", "isolate"):
        with pytest.raises(RuntimeError, match="plan-only"):
            transform.execute(proj, plan, skeleton, on_failure=on_failure)


def test_a_marker_inside_a_list_is_refused_too():
    from types import SimpleNamespace

    from nw.renderers._common import refuse_plan_only_plan, url_or_plan_only

    marker = url_or_plan_only("", Path("a.png"))
    call = SimpleNamespace(tool="t", arguments={"refs": [{"url": "https://x.test/b"}, marker]})
    with pytest.raises(RuntimeError, match=r"refs\[1\]"):
        refuse_plan_only_plan(SimpleNamespace(calls=[call]))


def _set_other_song(proj, folder, name="song.wav", sound=b"\x90", **kwargs):
    folder.mkdir(exist_ok=True)
    other = folder / name
    other.write_bytes(_minimal_wav_bytes().replace(b"\x80", sound))
    proj.set_song(other, **kwargs)
    return other


def test_a_slice_whose_song_is_not_there_is_used_with_a_warning(tmp_path):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    prepare_shot(proj, "s01", upload=False)
    _set_other_song(proj, tmp_path / "other", copy=False).unlink()  # of the same name
    with pytest.warns(UserWarning, match="cannot check"):
        prepare_shot(proj, "s01", upload=False)


def test_the_same_song_under_another_name_is_the_same_slice(tmp_path, cuts):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    prepare_shot(proj, "s01", upload=False)
    _set_other_song(proj, tmp_path / "other", "final_mix.wav", b"\x80")
    prepare_shot(proj, "s01", upload=False)
    assert len(cuts) == 1
    (proj.root / "song" / "final_mix.wav").unlink()
    with pytest.warns(UserWarning, match="final_mix.wav is not there"):
        prepare_shot(proj, "s01", upload=False)


def test_without_a_registered_song_only_the_times_are_compared(tmp_path, monkeypatch):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    prepare_shot(proj, "s01", upload=False)
    monkeypatch.setattr(type(proj), "song_path", lambda self: None)
    with pytest.warns(UserWarning, match="no song is registered"):
        prepare_shot(proj, "s01", upload=False)
    shot = proj.read_spec().shot("s01")
    proj.upsert_shot(shot.model_copy(update={"end_s": 3.0}))
    with pytest.raises(RuntimeError, match="no song is registered"):
        prepare_shot(proj, "s01", upload=False)


def test_a_file_put_there_during_the_cut_is_moved_aside(tmp_path, monkeypatch):
    from nw import workflow

    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    out = prepare_shot(proj, "s01", upload=False).audio_slice_path
    shot, cut = proj.read_spec().shot("s01"), workflow._cut_audio
    proj.upsert_shot(shot.model_copy(update={"end_s": 3.0}))

    def cut_and_put(*args):
        cut(*args)
        out.write_bytes(b"mine")

    monkeypatch.setattr(workflow, "_cut_audio", cut_and_put)
    with pytest.warns(UserWarning, match="audio.previous.wav") as warned:
        prepare_shot(proj, "s01", upload=False)
    assert (out.parent / "audio.previous.wav").read_bytes() == b"mine"
    (moved,) = [w for w in warned if "audio.previous.wav" in str(w.message)]
    assert moved.filename == __file__


@pytest.mark.filterwarnings("ignore")
def test_two_calls_that_move_the_same_file_aside_do_not_lose_it(tmp_path, monkeypatch):
    from nw import workflow

    path, move = tmp_path / "audio.wav", workflow.replace_retrying
    path.write_bytes(b"mine")

    def other_call_first(source, target):
        monkeypatch.setattr(workflow, "replace_retrying", move)
        workflow._move_aside(path)
        path.write_bytes(b"the other call's cut")
        move(source, target)

    monkeypatch.setattr(workflow, "replace_retrying", other_call_first)
    workflow._move_aside(path)
    assert (tmp_path / "audio.previous-2.wav").read_bytes() == b"mine"
    path.unlink(missing_ok=True)
    workflow._move_aside(path)  # moved by another call already
    assert len(list(tmp_path.iterdir())) == 2


def test_a_slice_with_the_same_sound_in_another_header_is_not_moved(tmp_path, recwarn):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    out = prepare_shot(proj, "s01", upload=False).audio_slice_path
    out.write_bytes(out.read_bytes() + b"note\x02\x00\x00\x00hi")
    out.with_suffix(".json").unlink()
    prepare_shot(proj, "s01", upload=False)
    assert not list(out.parent.glob("audio.previous*"))
    assert out.read_bytes().endswith(b"hi")  # the file with its notes stays


@pytest.mark.filterwarnings("ignore")
def test_calls_at_once_keep_one_file_aside(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    out = proj.shot_dir("s01") / "audio.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(5):
        out.write_bytes(b"mine")
        with ThreadPoolExecutor(8) as pool:
            calls = [pool.submit(prepare_shot, proj, "s01", upload=False) for _ in range(8)]
        assert all(call.result().audio_slice_path.exists() for call in calls)
        (kept,) = out.parent.glob("audio.previous*")
        assert kept.read_bytes() == b"mine"
        kept.unlink()


def test_a_call_uploads_the_sound_of_its_own_times(tmp_path, monkeypatch):
    """The first call is about to upload when the times change and a second one is made."""
    import threading
    import wave
    from concurrent.futures import ThreadPoolExecutor

    from nw.renderers import _common

    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    is_uploading, second_is_done = threading.Event(), threading.Event()

    def upload(path):
        if not is_uploading.is_set():
            is_uploading.set()
            second_is_done.wait(1)  # it waits for this call, so this times out
        with wave.open(str(path)) as w:
            return f"https://x.test/{w.getnframes() / w.getframerate():.1f}"

    def second_call():
        try:
            return prepare_shot(proj, "s01")
        finally:
            second_is_done.set()

    monkeypatch.setattr(_common, "upload_local_file", upload)
    shot = proj.read_spec().shot("s01")
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(prepare_shot, proj, "s01")
        assert is_uploading.wait(20)
        proj.upsert_shot(shot.model_copy(update={"end_s": shot.start_s + 1.0}))
        second = pool.submit(second_call)
        lasts = f"{shot.end_s - shot.start_s:.1f}"
        assert first.result(30).audio_slice_url == f"https://x.test/{lasts}"
        assert second.result(30).audio_slice_url == "https://x.test/1.0"
    assert lasts != "1.0"


def test_a_file_kept_for_its_sound_is_moved_aside_when_the_times_change(tmp_path):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    out = prepare_shot(proj, "s01", upload=False).audio_slice_path
    mine = out.read_bytes() + b"note\x02\x00\x00\x00hi"
    out.write_bytes(mine)
    out.with_suffix(".json").unlink()
    for _ in range(2):
        prepare_shot(proj, "s01", upload=False)
        assert out.read_bytes() == mine
    shot = proj.read_spec().shot("s01")
    proj.upsert_shot(shot.model_copy(update={"end_s": 3.0}))
    with pytest.warns(UserWarning, match="audio.previous.wav"):
        prepare_shot(proj, "s01", upload=False)
    assert (out.parent / "audio.previous.wav").read_bytes() == mine


def test_an_unknown_shot_writes_nothing(tmp_path):
    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    before = sorted(tmp_path.rglob("*"))
    with pytest.raises(KeyError, match="nope"):
        prepare_shot(proj, "nope", upload=False)
    assert sorted(tmp_path.rglob("*")) == before


def test_a_record_that_cannot_be_updated_does_not_stop_the_shot(tmp_path, monkeypatch):
    from nw import workflow

    proj = _seed_project_with_one_shot(tmp_path, strategy="still")
    prepare_shot(proj, "s01", upload=False)
    _set_other_song(proj, tmp_path / "other", "final_mix.wav", b"\x80")

    def read_only(path, text):
        raise PermissionError(path)

    monkeypatch.setattr(workflow, "write_text_atomic", read_only)
    prepare_shot(proj, "s01", upload=False)


def test_a_move_aside_that_fails_leaves_nothing_behind(tmp_path, monkeypatch):
    from nw import workflow

    def refused(source, target):
        raise PermissionError("in use")

    path = tmp_path / "audio.wav"
    path.write_bytes(b"mine")
    monkeypatch.setattr(workflow, "replace_retrying", refused)
    with pytest.raises(PermissionError):
        workflow._move_aside(path)
    assert list(tmp_path.iterdir()) == [path]


def test_a_wav_with_a_wrong_size_in_its_header_can_be_compared(tmp_path):
    from nw.workflow import _sound_in

    wav = _minimal_wav_bytes()
    note = b"LIST" + (26).to_bytes(4, "little") + bytes(26)
    path = tmp_path / "a.wav"
    path.write_bytes(wav[:4] + (36).to_bytes(4, "little") + wav[8:36] + note + wav[36:])
    assert _sound_in(path)
