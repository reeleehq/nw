"""Experiment helpers — clone projects, apply operations across siblings.

Replaces the bash glue from the muvid_project run:

- ``cp -r the_bells the_bells_v1_lipsync; cp -r the_bells the_bells_v2_…``
  becomes :func:`clone_project` calls in a Python loop, with typed
  control over what's preserved vs. reset.
- ``for v in v1 v2 v3 v4; do muvid script-apply …; done`` becomes
  :func:`apply_to_projects`.

The "compare four interpretations" workflow is now a first-class feature
rather than a shell pipeline.
"""

from __future__ import annotations

import os
import shutil
import warnings
from uuid import uuid4
from pathlib import Path
from typing import Callable, Iterable, Iterator, Optional, TypeVar

from .project import Project
from .migrate import _TIER_CHARACTER_REF, _TIER_ENVIRONMENT_REF, is_migrated
from .storage import (
    PROJECT_FILE_NAME,
    TENANT_KEY,
    FolderStorage,
    as_project_storage,
    close_quietly,
    is_project,
    open_graph_for_read,
)
from .schema import ProjectSummary


T = TypeVar("T")

_MIGRATED_DOC = ".nw/migrated_to_graph"
"""The document key of the migrated-to-graph sentinel, as ``Project.init`` writes it."""


# Subtrees that make sense to preserve when cloning — copying these from src
# carries forward shared inputs (the song, the alignment, the casting).
_DEFAULT_PRESERVE: tuple[str, ...] = ("song", "lyrics", "characters")

# The graph tier a preserved folder's entities live in, for a graph-native
# source: a clone carries those rows with the folder (nw#278, option A of nw#258).
_GRAPH_TIER_OF_FOLDER: dict[str, str] = {
    "characters": _TIER_CHARACTER_REF,
    "environments": _TIER_ENVIRONMENT_REF,
}

# The folder whose preserve-or-reset choice sections follow: sections belong to
# the script, which a clone resets by default.
_SECTIONS_FOLLOW_FOLDER = "script"


class CloneDropsGraphEntities(UserWarning):
    """A clone of a graph-native project leaves entities behind that live only
    in the source's graph (nw#258). ``warnings.simplefilter("error",
    CloneDropsGraphEntities)`` makes it refuse instead.

    Since nw#278 :func:`clone_project` carries the character and environment
    refs of the folders it preserves (and the sections when it preserves the
    script), so it no longer warns for them; the class stays for hosts that
    filter on it and for any entity a clone still cannot carry."""


# Subtrees that make sense to reset (recreate empty) when cloning — these are
# per-experiment outputs that must NOT carry over.
_DEFAULT_RESET: tuple[str, ...] = ("script", "shots", "output", ".nw")


def clone_project(
    src_root: str | Path,
    dst_root: str | Path,
    *,
    preserve: Iterable[str] = _DEFAULT_PRESERVE,
    reset: Iterable[str] = _DEFAULT_RESET,
    title: Optional[str] = None,
    force: bool = False,
) -> ProjectSummary:
    """Clone an nw project to a new root.

    Args:
        src_root: Path to an existing nw project (must contain ``project.json``).
        dst_root: Destination path. Must not exist (or pass ``force=True`` to
            overwrite). Never ``src_root`` itself nor a folder that holds
            it or something it links to. Inside ``src_root``, only an nw project
            (such as an earlier clone) or an empty folder is overwritten.
        preserve: Subtrees of ``src_root`` to copy verbatim into ``dst_root``.
            Default: ``("song", "lyrics", "characters")``.
        reset: Subtrees of ``dst_root`` to (re)create as empty after copying.
            Default: ``("script", "shots", "output", ".nw")``.
        title: New title for the cloned project. Defaults to ``dst_root``'s
            folder name.
        force: When True, overwrite an existing ``dst_root`` (refuses by default
            to avoid clobbering work).

    Returns:
        :class:`ProjectSummary` of the cloned project.
    """
    src = Path(src_root).resolve()
    dst = Path(dst_root).resolve()

    # A clone copies folders, so it serves nw's folder layout only; ask the
    # storage rather than naming the marker file (nw#236).
    src_storage = as_project_storage(src)
    if not is_project(src_storage):
        raise FileNotFoundError(f"{src} is not an nw project.")
    if not isinstance(src_storage, FolderStorage):
        raise ValueError(
            f"{src} keeps its documents in {type(src_storage).__name__}, not "
            "nw's folder layout; clone_project copies folders only."
        )
    # Before any work: a caller who made the warning an error gets a refusal,
    # not a half-made clone.
    preserve, reset = tuple(preserve), tuple(reset)  # iterables are read more than once
    _check_subtree_names((*preserve, *reset))
    _warn_of_dropped_graph_entities(src_storage, set(preserve))

    if dst.exists():
        if not force:
            raise FileExistsError(
                f"{dst} already exists. Pass force=True to overwrite."
            )
        _check_target_spares_source(src, dst, preserve)
        shutil.rmtree(dst)
    else:
        _check_target_spares_source(src, dst, preserve)

    dst.mkdir(parents=True)

    # Copy the project document — always preserved (it's the SSOT pointer).
    shutil.copy2(src / PROJECT_FILE_NAME, dst / PROJECT_FILE_NAME)

    # Copy each preserve subtree, when it exists in src.
    preserve_set = set(preserve)
    for name in preserve_set:
        src_sub = src / name
        if src_sub.exists() and src_sub.is_dir():
            shutil.copytree(src_sub, dst / name)
        elif src_sub.exists() and src_sub.is_file():
            shutil.copy2(src_sub, dst / name)

    # Reset each "reset" subtree to an empty directory.
    for name in reset:
        target = dst / name
        if target.exists():
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
        target.mkdir()

    _make_independent(src, dst)
    carried = _carry_graph_rows(
        src_storage, dst, preserved=preserve_set, reset=set(reset)
    )

    # Update title if requested (or fall back to the dst folder name).
    proj = Project(dst)
    proj.set_title(title if title is not None else dst.name)
    proj.log_decision(
        "clone_project",
        src=str(src),
        preserve=sorted(preserve_set),
        reset=sorted(reset),
        carried_graph_rows=carried,
    )
    return proj.read_summary()


def _identity(path):
    """What tells one folder or file from another, however it is spelled.

    ``None`` when the system does not say: the path does not exist, or is not readable.
    """
    try:
        found = os.stat(path)
    except (OSError, ValueError):
        return None
    if not found.st_ino:  # a file system without file numbers
        return os.path.normcase(os.path.realpath(path))
    return found.st_dev, found.st_ino


def _is_link(path) -> bool:
    is_junction = getattr(os.path, "isjunction", None)  # Windows, Python 3.12
    return os.path.islink(path) or bool(is_junction and is_junction(path))


def _hops(link: Path) -> Iterator[Path]:
    """Each path that ``link`` leads to, one link at a time, then the resolved one."""
    path, seen = Path(link), set()
    while _is_link(path) and path not in seen:
        seen.add(path)
        path = path.parent / os.readlink(path)
        yield path
    yield Path(os.path.realpath(link))


def _places_of(src: Path, preserve: Iterable[str]) -> Iterator[tuple[Path, bool]]:
    """What ``src`` is made of beside its own content, as ``(path, is_copied)``.

    That is ``src``, its ``preserve`` subtrees, and what every link under it leads to.
    A link is followed further only where the clone copies, since the copy follows it
    too: the walk is never longer than the source and the copy.
    """
    seen = set()
    to_visit = [(src, False), *((src / name, True) for name in preserve)]
    while to_visit:
        path, copied = to_visit.pop()
        if path != src and _is_link(path):
            yield from ((hop, copied) for hop in _hops(path))
            if not copied:
                continue
        elif copied or path == src:
            yield path, copied
        place = (_identity(path), copied)
        if place[0] is None or place in seen or not os.path.isdir(path):
            continue
        seen.add(place)
        try:
            with os.scandir(path) as entries:
                to_visit += [
                    (Path(entry.path), copied)
                    for entry in entries
                    if entry.is_dir(follow_symlinks=False) or _is_link(entry.path)
                ]
        except OSError:
            continue


def _check_target_spares_source(src: Path, dst: Path, preserve: Iterable[str]) -> None:
    """Refuse a ``dst`` that the clone cannot be made at without harm to ``src``.

    An existing ``dst`` is removed first, so it must not be ``src``, hold it, or hold
    what a link inside ``src`` leads to. Nor may ``dst`` be inside a folder that is
    copied: the copy would copy itself. Folders are compared by identity, not by
    spelling: a case-insensitive file system has several spellings of one folder.
    """
    removed = _identity(dst)
    holders = {_identity(p) for p in dst.parents} - {None}
    if removed and _identity(src) in holders:
        if not is_project(dst) and (not dst.is_dir() or any(dst.iterdir())):
            raise ValueError(
                f"cannot clone {src} onto {dst}: the target is a part of the source."
            )
    for place, is_copied in _places_of(src, preserve):
        if removed and removed in {_identity(p) for p in (place, *place.parents)}:
            raise ValueError(
                f"cannot clone {src} onto {dst}: the target is the source, or holds "
                f"it or a part of it ({place})."
            )
        if is_copied and _identity(place) in holders:
            raise ValueError(
                f"cannot clone {src} into {dst}: it is inside {place}, which is copied."
            )


def _check_subtree_names(names: Iterable[str]) -> None:
    """Refuse a ``preserve`` or ``reset`` name that is not inside a project."""
    for name in names:
        path = Path(name)
        if not path.parts or path.anchor or ".." in path.parts:
            raise ValueError(f"{name!r} is not a subtree of a project")


def _warn_of_dropped_graph_entities(src: FolderStorage, preserved: set[str]) -> None:
    """Warn of preserved graph-only entities a clone cannot carry.

    A clone carries the character and environment refs of the folders it
    preserves (nw#278), so there is nothing left to warn of today; this is the
    one place to say so when a graph tier gains a folder but no carrier.
    """
    carried = {_TIER_CHARACTER_REF, _TIER_ENVIRONMENT_REF}
    uncarried = {
        t for f, t in _GRAPH_TIER_OF_FOLDER.items() if f in preserved
    } - carried
    if not uncarried or not is_migrated(src.root):
        return
    warnings.warn(
        f"clone_project: graph-only entities of {src.root.name} are not carried "
        f"into the clone, though their folders are ({', '.join(sorted(uncarried))}); see nw#258",
        CloneDropsGraphEntities,
        stacklevel=3,
    )


def _carry_graph_rows(
    src: FolderStorage, dst_root: Path, *, preserved: set[str], reset: set[str]
) -> dict[str, int]:
    """Copy the graph rows a graph-native source's preserved folders imply into the clone.

    ``characters/`` carries its ``character-ref`` rows and ``environments/`` its
    ``environment-ref`` rows; sections follow the script's choice (carried only
    when ``script`` is preserved and not also reset). The rows are written
    through :class:`ProjectGraph` on the clone, so they are anchored to the
    clone's own ``asset_id``, belong to its fresh tenant, and have their traces
    recorded. A legacy source carries nothing: the clone migrates its
    ``project.json`` on open, which yields the same rows. Returns the counts.
    """
    from .graph import ProjectGraph

    if not is_migrated(src.root):
        return {}
    source, target = ProjectGraph(src), ProjectGraph(dst_root)
    counts: dict[str, int] = {}
    if "characters" in preserved:
        refs = source.character_refs()
        for ref in refs:
            target.upsert_character_ref(ref.body)
        counts[_TIER_CHARACTER_REF] = len(refs)
    if "environments" in preserved:
        env_refs = source.environment_refs()
        for ref in env_refs:
            target.upsert_environment_ref(ref.body)
        counts[_TIER_ENVIRONMENT_REF] = len(env_refs)
    if _SECTIONS_FOLLOW_FOLDER in preserved and _SECTIONS_FOLLOW_FOLDER not in reset:
        sections = source.sections()
        for section in sections:
            target.upsert_section(section.body, section.interval)
        counts["section"] = len(sections)
    return {tier: n for tier, n in counts.items() if n}


def _make_independent(src: Path, dst: Path) -> None:
    """Make the copy at ``dst`` its own project, not an alias of ``src`` (nw#251).

    - **Always a fresh tenant id.** A shared (Postgres) graph backend keys a
      project's graph on it (nw#109), and a project without one falls back to
      its song's hash, which a preserved ``song/`` would share: either way the
      clone would read and write the source's rows. The clone never carries
      the source's graph, so nothing is lost; SQLite never reads the tenant.
    - **The migrated-to-graph sentinel survives a reset of** ``.nw``: without
      it, opening a clone of a graph-native project would run the pre-graph
      migration on it. A legacy (unmigrated) source still migrates on open.
    """
    src_docs, dst_docs = FolderStorage(src).docs, FolderStorage(dst).docs
    dst_docs[PROJECT_FILE_NAME] = {
        **dst_docs[PROJECT_FILE_NAME],
        TENANT_KEY: uuid4().hex,
    }
    if is_migrated(src) and not is_migrated(dst):
        dst_docs[_MIGRATED_DOC] = src_docs[_MIGRATED_DOC]


def apply_to_projects(
    roots: Iterable[str | Path],
    fn: Callable[[Project], T],
    *,
    parallel: bool = False,
) -> list[T]:
    """Apply ``fn`` to each project at ``roots`` and collect the results.

    Args:
        roots: Iterable of project roots. Each must point to an existing
            nw project.
        fn: Callable taking a :class:`Project` and returning anything. Use this
            for per-project operations: parsing a script, estimating cost,
            rendering, gathering reports.
        parallel: When True, run ``fn`` in a thread pool. Useful when ``fn``
            is I/O- or API-bound (e.g. a render). When False (default), runs
            sequentially in submission order — the safest semantics.

    Returns:
        A list of ``fn(project)`` results in the same order as ``roots``.

    Examples:
        >>> # Estimate cost of all four sibling experiments without rendering:
        >>> # totals = apply_to_projects(roots, lambda p: estimate_render_cost(p))
        >>> # Apply the same script to all of them after a refactor:
        >>> # apply_to_projects(roots, lambda p: parse_script(p))
    """
    projects = [Project(r) for r in roots]
    if not parallel:
        return [fn(p) for p in projects]

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=min(8, max(1, len(projects)))) as exe:
        futures = [exe.submit(fn, p) for p in projects]
        return [f.result() for f in futures]


def summarize_all(roots: Iterable[str | Path]) -> list[ProjectSummary]:
    """Convenience: return a :class:`ProjectSummary` for each project.

    Equivalent to ``apply_to_projects(roots, lambda p: p.read_summary())``.
    """
    return apply_to_projects(roots, lambda p: p.read_summary())
