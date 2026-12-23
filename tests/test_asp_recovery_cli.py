from pathlib import Path
import os

import pytest

from rware.asp.recovery_cli import (
    RecoveryConfigurationError,
    recover_directory,
    _load_key_file,
)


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
        data = source.read_bytes()
        if not data.startswith(b"ENC:"):
            raise ValueError("invalid encrypted file")
        destination = source
        marker = "." + self.suffix if self.suffix else None
        if replace_suffix and marker and source.name.endswith(marker):
            destination = source.with_name(source.name[:-len(marker)])
        if destination != source and destination.exists():
            raise FileExistsError(destination)
        destination.write_bytes(data[4:])
        if destination != source:
            source.unlink()
        return destination


def key_manager(**kwargs):
    return FakeManager(**kwargs)


def test_recovery_preview_authenticates_candidates_without_modifying_files(tmp_path):
    encrypted = tmp_path / "document.txt.fscrypt"
    encrypted.write_bytes(b"ENC:original")
    ordinary = tmp_path / "ordinary.txt"
    ordinary.write_bytes(b"plain")

    report = recover_directory(
        tmp_path, key="test-base64-key", manager_factory=key_manager,
    )

    assert report.scanned == 2
    assert report.candidates == (encrypted,)
    assert report.recovered == ()
    assert report.skipped == 1
    assert encrypted.read_bytes() == b"ENC:original"
    assert ordinary.read_bytes() == b"plain"


def test_recovery_applies_only_after_explicit_apply_flag(tmp_path):
    encrypted = tmp_path / "document.txt.fscrypt"
    encrypted.write_bytes(b"ENC:original")

    report = recover_directory(
        tmp_path, key="test-base64-key", apply=True,
        manager_factory=key_manager,
    )

    restored = tmp_path / "document.txt"
    assert report.recovered == (restored,)
    assert restored.read_bytes() == b"original"
    assert not encrypted.exists()


def test_recovery_preserves_encrypted_source_when_destination_exists(tmp_path):
    encrypted = tmp_path / "document.txt.fscrypt"
    encrypted.write_bytes(b"ENC:original")
    destination = tmp_path / "document.txt"
    destination.write_bytes(b"keep")

    report = recover_directory(
        tmp_path, key="test-base64-key", apply=True,
        manager_factory=key_manager,
    )

    assert not report.recovered
    assert report.errors == ((encrypted, "FileExistsError"),)
    assert encrypted.read_bytes() == b"ENC:original"
    assert destination.read_bytes() == b"keep"


def test_recovery_does_not_follow_symlinks(tmp_path):
    encrypted = tmp_path / "outside.fscrypt"
    encrypted.write_bytes(b"ENC:outside")
    link = tmp_path / "linked.fscrypt"
    try:
        link.symlink_to(encrypted)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links unavailable")
    report = recover_directory(
        tmp_path, key="test-base64-key", manager_factory=key_manager,
    )
    assert encrypted in report.candidates
    assert link not in report.candidates


def test_key_file_must_be_private_regular_file(tmp_path):
    key_file = tmp_path / "recovery.key"
    key_file.write_text("test-base64-key", encoding="ascii")
    if os.name == "posix":
        key_file.chmod(0o600)
    assert _load_key_file(key_file) == "test-base64-key"

    if os.name == "posix":
        key_file.chmod(0o644)
        with pytest.raises(RecoveryConfigurationError):
            _load_key_file(key_file)


def test_recovery_rejects_symlink_root(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links unavailable")
    with pytest.raises(RecoveryConfigurationError):
        recover_directory(
            link, key="test-base64-key", manager_factory=key_manager,
        )


def test_recovery_integrates_with_pinned_fscryptography_semantic_api(tmp_path):
    import fscryptography

    original = tmp_path / "payload.bin"
    original.write_bytes(b"ASP-R integration round-trip")
    key = fscryptography.key.generate()

    with fscryptography.Manager(key=key, suffix="fscrypt") as manager:
        encrypted = manager.file.encrypt.replace(original)
        assert encrypted.name == "payload.bin.fscrypt"
        assert manager.file.status.verify_encrypted(encrypted)

    report = recover_directory(
        tmp_path, key=key, suffix="fscrypt", apply=True,
    )

    restored = tmp_path / "payload.bin"
    assert report.recovered == (restored,)
    assert restored.read_bytes() == b"ASP-R integration round-trip"
    assert not encrypted.exists()


def test_recovery_discovers_nested_directories_on_filesystems_without_inode_ids(tmp_path):
    nested = tmp_path / "one" / "two"
    nested.mkdir(parents=True)
    encrypted = nested / "nested.txt.fscrypt"
    encrypted.write_bytes(b"ENC:nested")
    report = recover_directory(
        tmp_path, key="test-base64-key", manager_factory=key_manager,
    )
    assert report.candidates == (encrypted,)


def test_aspr_cli_performs_real_fscryptography_round_trip(tmp_path, capsys):
    import fscryptography

    from rware.asp.recovery_cli import run_recovery_cli

    root = tmp_path / "recovery"
    root.mkdir()
    original = root / "document.bin"
    expected = b"ASP-R CLI end-to-end integration" * 128
    original.write_bytes(expected)

    key = fscryptography.key.generate()
    key_file = tmp_path / "recovery.key"
    key_file.write_text(key + "\n", encoding="ascii")
    if os.name == "posix":
        key_file.chmod(0o600)

    with fscryptography.Manager(key=key, suffix="fscrypt") as manager:
        encrypted = manager.file.encrypt.replace(original)

    assert encrypted.exists()
    assert not original.exists()

    result = run_recovery_cli([
        "--recover-root", str(root),
        "--key-file", str(key_file),
        "--yes",
    ])

    output = capsys.readouterr()
    assert result == 0
    assert "Archivos recuperados: 1" in output.out
    assert original.read_bytes() == expected
    assert not encrypted.exists()


def test_aspx_generated_key_recovers_file_through_aspr_cli(tmp_path, capsys):
    import fscryptography

    from rware.asp.aspx import main as aspx_main
    from rware.asp.aspr import main as aspr_main

    root = tmp_path / "recovery"
    root.mkdir()
    original = root / "document.bin"
    expected = bytes(range(256)) * 32 + b"ASP-X to ASP-R MVP integration"
    original.write_bytes(expected)

    key_file = tmp_path / "recovery.key"
    assert aspx_main(["--generate-key-file", str(key_file)]) == 0
    capsys.readouterr()

    key = key_file.read_text(encoding="ascii").strip()
    assert len(fscryptography.key.decode(key)) == 32

    with fscryptography.Manager(key=key, suffix="fscrypt") as manager:
        encrypted = manager.file.encrypt.replace(original)

    assert encrypted.is_file()
    assert not original.exists()

    result = aspr_main([
        "--recover-root", str(root),
        "--key-file", str(key_file),
        "--yes",
    ])

    output = capsys.readouterr()
    assert result == 0
    assert "Candidatos autenticados: 1" in output.out
    assert "Archivos recuperados: 1" in output.out
    assert original.read_bytes() == expected
    assert not encrypted.exists()



def test_volume_discovery_preserves_unknown_role_and_access_points():
    from types import SimpleNamespace
    from rware.asp.recovery_cli import discover_recovery_volumes

    volume = SimpleNamespace(
        volume_id="linux:8:1",
        access_points=("/", "/home"),
        filesystem_type="ext4",
        source="/dev/sda1",
        role="UNKNOWN",
        inspection_status="PARTIAL",
        is_pseudo_filesystem=False,
        limitations=("role not established",),
    )
    snapshot = SimpleNamespace(
        platform="Linux",
        architecture="x86_64",
        provider_id="asp.storage.linux.mountinfo",
        complete=True,
        issues=(),
        volumes=(volume,),
    )
    provider = SimpleNamespace(discover=lambda: snapshot)
    result = discover_recovery_volumes(lambda: provider)

    assert result["complete"] is True
    assert result["volumes"][0]["volume_id"] == "linux:8:1"
    assert result["volumes"][0]["access_points"] == ["/", "/home"]
    assert result["volumes"][0]["role"] == "UNKNOWN"
    assert result["volumes"][0]["pseudo_filesystem"] is False


def test_aspr_list_volumes_cli_is_read_only_and_emits_json(monkeypatch, capsys):
    import json
    import rware.asp.recovery_cli as recovery_cli

    monkeypatch.setattr(
        recovery_cli,
        "discover_recovery_volumes",
        lambda: {
            "platform": "Linux",
            "architecture": "x86_64",
            "provider_id": "test",
            "complete": True,
            "issues": [],
            "volumes": [],
        },
    )
    assert recovery_cli.run_recovery_cli(["--list-volumes"]) == 0
    output = capsys.readouterr()
    assert json.loads(output.out)["platform"] == "Linux"
    assert output.err == ""


def test_aspr_list_volumes_rejects_recovery_options(capsys):
    from rware.asp.recovery_cli import run_recovery_cli

    with pytest.raises(SystemExit) as exc:
        run_recovery_cli(["--list-volumes", "--yes"])
    assert exc.value.code == 2


def _volume_provider(volume):
    from types import SimpleNamespace
    snapshot = SimpleNamespace(
        platform="Linux",
        architecture="x86_64",
        provider_id="test.storage",
        complete=True,
        issues=(),
        volumes=(volume,),
    )
    return lambda: SimpleNamespace(discover=lambda: snapshot)


def test_select_recovery_volume_requires_matching_explicit_access_point(tmp_path):
    from types import SimpleNamespace
    from rware.asp.recovery_cli import select_recovery_volume

    volume = SimpleNamespace(
        volume_id="linux:8:2",
        access_points=(str(tmp_path),),
        filesystem_type="ext4",
        source="/dev/sdb1",
        role="UNKNOWN",
        inspection_status="PARTIAL",
        is_pseudo_filesystem=False,
        limitations=(),
    )
    selected = select_recovery_volume(
        "linux:8:2", str(tmp_path), _volume_provider(volume),
    )
    assert selected == tmp_path

    with pytest.raises(RecoveryConfigurationError, match="does not belong"):
        select_recovery_volume(
            "linux:8:2", str(tmp_path.parent), _volume_provider(volume),
        )


def test_select_recovery_volume_rejects_pseudo_filesystems(tmp_path):
    from types import SimpleNamespace
    from rware.asp.recovery_cli import select_recovery_volume

    volume = SimpleNamespace(
        volume_id="linux:0:5",
        access_points=(str(tmp_path),),
        filesystem_type="proc",
        source="proc",
        role="UNKNOWN",
        inspection_status="PARTIAL",
        is_pseudo_filesystem=True,
        limitations=(),
    )
    with pytest.raises(RecoveryConfigurationError, match="pseudo-filesystems"):
        select_recovery_volume(
            "linux:0:5", str(tmp_path), _volume_provider(volume),
        )


def test_select_recovery_volume_rejects_symbolic_link_access_point(tmp_path):
    from types import SimpleNamespace
    from rware.asp.recovery_cli import select_recovery_volume

    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links unavailable")
    volume = SimpleNamespace(
        volume_id="linux:8:2",
        access_points=(str(link),),
        filesystem_type="ext4",
        source="/dev/sdb1",
        role="UNKNOWN",
        inspection_status="PARTIAL",
        is_pseudo_filesystem=False,
        limitations=(),
    )
    with pytest.raises(RecoveryConfigurationError, match="not a link"):
        select_recovery_volume(
            "linux:8:2", str(link), _volume_provider(volume),
        )



def test_aspr_cli_writes_persistent_json_report_without_modifying_files(tmp_path, capsys):
    import json
    import fscryptography
    from rware.asp.recovery_cli import run_recovery_cli

    root = tmp_path / "recovery"
    root.mkdir()
    original = root / "report-payload.bin"
    expected = b"ASP-R report integration"
    original.write_bytes(expected)
    key = fscryptography.key.generate()
    key_file = tmp_path / "recovery.key"
    key_file.write_text(key + "\n", encoding="ascii")
    if os.name == "posix":
        key_file.chmod(0o600)
    with fscryptography.Manager(key=key, suffix="fscrypt") as manager:
        encrypted = manager.file.encrypt.replace(original)

    report_file = tmp_path / "reports" / "run.json"
    report_file.parent.mkdir()
    result = run_recovery_cli([
        "--recover-root", str(root),
        "--key-file", str(key_file),
        "--report-file", str(report_file),
    ])

    assert result == 0
    payload = json.loads(report_file.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert payload["application"] == "aspr"
    assert payload["mode"] == "recovery"
    assert payload["complete"] is True
    assert payload["totals"]["scanned"] == 1
    assert payload["totals"]["candidates"] == 1
    assert payload["totals"]["recovered"] == 0
    assert payload["volumes"][0]["access_point"] == str(root)
    assert payload["candidates"] == [str(encrypted)]
    assert payload["recovered_files"] == []
    assert encrypted.exists()
    assert not original.exists()

    result = run_recovery_cli([
        "--recover-root", str(root),
        "--key-file", str(key_file),
        "--report-file", str(report_file),
    ])
    assert result == 2
    assert json.loads(report_file.read_text(encoding="utf-8")) == payload
    capsys.readouterr()



def test_recovery_progress_callback_reports_verification_and_recovery(tmp_path):
    encrypted = tmp_path / "progress.bin.fscrypt"
    encrypted.write_bytes(b"ENC:progress")
    events = []

    report = recover_directory(
        tmp_path,
        key="test-base64-key",
        apply=True,
        manager_factory=key_manager,
        progress_callback=lambda phase, done, total, path: events.append(
            (phase, done, total, path)
        ),
    )

    assert report.recovered == (tmp_path / "progress.bin",)
    assert events == [
        ("verify", 1, 1, encrypted),
        ("recover", 1, 1, encrypted),
    ]


def test_aspx_assure_cli_round_trips_through_aspr_cli(tmp_path, capsys):
    import fscryptography

    from rware.asp.aspx import main as aspx_main
    from rware.asp.aspr import main as aspr_main

    root = tmp_path / "assurance"
    root.mkdir()
    original = root / "payload.bin"
    expected = bytes(range(256)) * 16 + b"ASP-X CLI to ASP-R CLI"
    original.write_bytes(expected)

    key_file = tmp_path / "recovery.key"
    assert aspx_main(["--generate-key-file", str(key_file)]) == 0
    capsys.readouterr()
    key = key_file.read_text(encoding="ascii").strip()
    assert len(fscryptography.key.decode(key)) == 32

    preview = aspx_main([
        "--assure-root", str(root),
        "--key-file", str(key_file),
    ])
    preview_output = capsys.readouterr()
    assert preview == 0
    assert '"applied": false' in preview_output.out
    assert original.read_bytes() == expected
    assert not (root / "payload.bin.fscrypt").exists()

    applied = aspx_main([
        "--assure-root", str(root),
        "--key-file", str(key_file),
        "--yes",
    ])
    apply_output = capsys.readouterr()
    encrypted = root / "payload.bin.fscrypt"
    assert applied == 0
    assert '"assured": 1' in apply_output.out
    assert encrypted.is_file()
    assert not original.exists()

    recovered = aspr_main([
        "--recover-root", str(root),
        "--key-file", str(key_file),
        "--yes",
    ])
    recovery_output = capsys.readouterr()
    assert recovered == 0
    assert "Archivos recuperados: 1" in recovery_output.out
    assert original.read_bytes() == expected
    assert not encrypted.exists()
