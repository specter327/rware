from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import multiprocessing
import os

import pytest

from rware.asp.core.locked_registry import ProcessSafeJsonlBuildRegistry
from rware.asp.core.manifests import BuildRecord, BuildState


NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)


def _create_from_process(path: str, index: int) -> str:
    registry = ProcessSafeJsonlBuildRegistry(path)
    record = BuildRecord(
        build_id=f"build-{index}",
        pair_id=f"pair-{index}",
        copy_id=f"copy-{index}",
        asp_version=1,
        target_platform="linux",
        target_architecture="x86_64",
        state=BuildState.CREATED,
        created_at=NOW,
        updated_at=NOW,
    )
    registry.create(record)
    return record.build_id


def _record(index: int) -> BuildRecord:
    return BuildRecord(
        build_id=f"build-{index}",
        pair_id=f"pair-{index}",
        copy_id=f"copy-{index}",
        asp_version=1,
        target_platform="linux",
        target_architecture="x86_64",
        state=BuildState.CREATED,
        created_at=NOW,
        updated_at=NOW,
    )


def test_process_safe_registry_refreshes_stale_instances(tmp_path):
    path = tmp_path / "private" / "builds.jsonl"
    first = ProcessSafeJsonlBuildRegistry(path)
    second = ProcessSafeJsonlBuildRegistry(path)

    first.create(_record(1))
    second.create(_record(2))

    assert {item.build_id for item in first.records()} == {"build-1", "build-2"}
    assert {item.build_id for item in second.records()} == {"build-1", "build-2"}


def test_process_safe_registry_serializes_concurrent_process_writers(tmp_path):
    path = str(tmp_path / "private" / "builds.jsonl")
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=4, mp_context=context) as executor:
        results = list(executor.map(_create_from_process, [path] * 8, range(8)))

    assert set(results) == {f"build-{index}" for index in range(8)}
    registry = ProcessSafeJsonlBuildRegistry(path)
    assert len(registry.records()) == 8


def test_process_safe_registry_rejects_symlink_lock_file(tmp_path):
    path = tmp_path / "private" / "builds.jsonl"
    path.parent.mkdir(mode=0o700)
    target = path.parent / "target.lock"
    target.write_text("", encoding="utf-8")
    lock = path.with_name(path.name + ".lock")
    try:
        lock.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are unavailable")

    with pytest.raises(ValueError, match="symbolic link"):
        ProcessSafeJsonlBuildRegistry(path)


@pytest.mark.skipif(os.name == "nt", reason="POSIX file mode is not portable to Windows")
def test_process_safe_registry_lock_file_is_private(tmp_path):
    path = tmp_path / "private" / "builds.jsonl"
    ProcessSafeJsonlBuildRegistry(path)
    assert (path.parent / (path.name + ".lock")).stat().st_mode & 0o077 == 0
