import json

from rware.asp.cli import main
from rware.asp.providers.local import LocalReadOnlyProvider


def test_provider_is_read_only_and_conservative(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (root / "data.txt").write_text("sentinel", encoding="utf-8")
    nested = root / "nested"
    nested.mkdir()
    (nested / "item.bin").write_bytes(b"\x00\x01")
    before = {p.relative_to(root).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob("*")}
    volume, entries, evidence, result = LocalReadOnlyProvider(root).scan()
    after = {p.relative_to(root).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob("*")}
    assert before == after
    assert volume.functional_role.value == "UNKNOWN"
    assert {entry.relative_path for entry in entries} == {"data.txt", "nested", "nested/item.bin"}
    classifications = {entry.relative_path: entry.classification.value for entry in entries}
    assert classifications["data.txt"] == "UNKNOWN"
    assert classifications["nested/item.bin"] == "UNKNOWN"
    assert classifications["nested"] == "UNSUPPORTED"
    assert len(evidence) == len(entries) + 1
    assert result.summary.complete


def test_cli_writes_json_to_stdout(tmp_path, capsys):
    root = tmp_path / "target"
    root.mkdir()
    (root / "file.txt").write_text("data", encoding="utf-8")
    assert main(["--root", str(root)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["schema_version"] == 1
    assert report["entries"][0]["classification"] == "UNKNOWN"


def test_provider_rejects_symlink_root(tmp_path):
    root = tmp_path / "real"
    root.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(root, target_is_directory=True)
    except (OSError, NotImplementedError):
        return
    try:
        LocalReadOnlyProvider(link)
    except ValueError:
        pass
    else:
        raise AssertionError("symbolic-link root was accepted")


def test_provider_does_not_traverse_symlink_directory(tmp_path):
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (outside / "private.txt").write_text("not-in-scope", encoding="utf-8")
    link = root / "external"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        return
    _, entries, _, _ = LocalReadOnlyProvider(root).scan()
    assert len(entries) == 1
    assert entries[0].entry_type.value == "SYMBOLIC_LINK"



def test_provider_does_not_cross_mount_boundary(tmp_path, monkeypatch):
    root = tmp_path / "root"
    nested = root / "mounted"
    nested.mkdir(parents=True)
    (nested / "not-scanned.txt").write_text("outside-scope", encoding="utf-8")
    import rware.asp.providers.local as local_provider
    monkeypatch.setattr(
        local_provider, "_is_mount_boundary",
        lambda path, info, root_device: path == nested,
    )
    _, entries, _, operation = LocalReadOnlyProvider(root).scan()
    assert {entry.relative_path for entry in entries} == {"mounted"}
    assert any(issue.code == "MOUNT_BOUNDARY_SKIPPED" for issue in operation.issues)
