from pathlib import Path

from rware.asp.multi_recovery import recover_selected_volumes


class FakeManager:
    def __init__(self, *, key, suffix):
        assert key == "test-base64-key"
        self.suffix = suffix
        self.file = self
        self.status = self
        self.decrypt = self

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return None

    def verify_encrypted(self, path):
        return Path(path).read_bytes().startswith(b"ENC:")

    def replace(self, path, *, replace_suffix=True):
        source = Path(path)
        destination = source.with_name(source.name.removesuffix("." + self.suffix))
        if destination != source and destination.exists():
            raise FileExistsError(destination)
        destination.write_bytes(source.read_bytes()[4:])
        if destination != source:
            source.unlink()
        return destination


def manager_factory(**kwargs):
    return FakeManager(**kwargs)


def test_multi_volume_preview_reports_each_volume_and_totals(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (first / "one.bin.fscrypt").write_bytes(b"ENC:one")
    (second / "two.bin.fscrypt").write_bytes(b"ENC:two")
    (second / "ordinary.txt").write_bytes(b"plain")

    report = recover_selected_volumes(
        (("volume-a", first), ("volume-b", second)),
        key="test-base64-key",
        manager_factory=manager_factory,
    )

    assert report.scanned == 3
    assert len(report.candidates) == 2
    assert report.recovered == ()
    assert report.skipped == 1
    assert [(item.volume_id, item.scanned, item.candidates) for item in report.volumes] == [
        ("volume-a", 1, 1),
        ("volume-b", 2, 1),
    ]
    assert (first / "one.bin.fscrypt").read_bytes() == b"ENC:one"
    assert (second / "two.bin.fscrypt").read_bytes() == b"ENC:two"


def test_multi_volume_apply_recovers_all_selected_roots(tmp_path):
    roots = [tmp_path / "disk-a", tmp_path / "disk-b"]
    for index, root in enumerate(roots):
        root.mkdir()
        (root / f"file-{index}.txt.fscrypt").write_bytes(f"ENC:data-{index}".encode())

    report = recover_selected_volumes(
        (("a", roots[0]), ("b", roots[1])),
        key="test-base64-key",
        apply=True,
        manager_factory=manager_factory,
    )

    assert len(report.recovered) == 2
    assert (roots[0] / "file-0.txt").read_bytes() == b"data-0"
    assert (roots[1] / "file-1.txt").read_bytes() == b"data-1"
    assert [item.recovered for item in report.volumes] == [1, 1]


def test_multi_volume_deduplicates_overlapping_selected_roots(tmp_path):
    root = tmp_path / "volume"
    nested = root / "nested"
    nested.mkdir(parents=True)
    encrypted = nested / "payload.bin.fscrypt"
    encrypted.write_bytes(b"ENC:payload")

    report = recover_selected_volumes(
        (("whole", root), ("nested", nested)),
        key="test-base64-key",
        manager_factory=manager_factory,
    )

    assert report.scanned == 1
    assert len(report.candidates) == 1
    assert report.volumes[0].scanned == 1
    assert report.volumes[1].scanned == 0
    assert report.volumes[1].duplicate_files == 1



def test_multi_volume_progress_callback_reports_global_file_counts(tmp_path):
    first = tmp_path / "progress-a"
    second = tmp_path / "progress-b"
    first.mkdir()
    second.mkdir()
    (first / "one.fscrypt").write_bytes(b"ENC:one")
    (second / "two.fscrypt").write_bytes(b"ENC:two")
    events = []

    report = recover_selected_volumes(
        (("a", first), ("b", second)),
        key="test-base64-key",
        manager_factory=manager_factory,
        progress_callback=lambda phase, done, total, path: events.append(
            (phase, done, total, path.name)
        ),
    )

    assert len(report.candidates) == 2
    assert events == [
        ("verify", 1, 2, "one.fscrypt"),
        ("verify", 2, 2, "two.fscrypt"),
    ]
