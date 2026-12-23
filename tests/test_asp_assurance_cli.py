from pathlib import Path

import pytest

from rware.asp.assurance_cli import assure_directory


class _Status:
    def __init__(self, encrypted=()):
        self.encrypted = {Path(item) for item in encrypted}

    def verify_encrypted(self, path):
        return Path(path) in self.encrypted


class _Encrypt:
    def __init__(self, status):
        self.status = status
        self.calls = []

    def replace(self, path, *, replace_suffix):
        assert replace_suffix is True
        path = Path(path)
        destination = path.with_name(path.name + ".fscrypt")
        assert not destination.exists()
        destination.write_bytes(path.read_bytes()[::-1])
        path.unlink()
        self.status.encrypted.add(destination)
        self.calls.append(path)
        return destination


class _Manager:
    def __init__(self, *, key, suffix):
        assert key == "valid-base64-key"
        assert suffix == "fscrypt"
        self.status = _Status()
        self.file = type("FileAPI", (), {})()
        self.file.status = self.status
        self.file.encrypt = _Encrypt(self.status)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def test_assurance_preview_does_not_modify_files(tmp_path):
    sample = tmp_path / "sample.bin"
    sample.write_bytes(b"payload")
    manager = _Manager(key="valid-base64-key", suffix="fscrypt")

    report = assure_directory(
        tmp_path, key="valid-base64-key", manager_factory=lambda **_: manager,
    )

    assert report.scanned == 1
    assert report.candidates == (sample,)
    assert report.assured == ()
    assert sample.read_bytes() == b"payload"
    assert not (tmp_path / "sample.bin.fscrypt").exists()


def test_assurance_apply_encrypts_explicit_directory_files(tmp_path):
    sample = tmp_path / "sample.bin"
    sample.write_bytes(b"payload")
    manager = _Manager(key="valid-base64-key", suffix="fscrypt")

    report = assure_directory(
        tmp_path, key="valid-base64-key", apply=True,
        manager_factory=lambda **_: manager,
    )

    encrypted = tmp_path / "sample.bin.fscrypt"
    assert report.scanned == 1
    assert report.assured == (encrypted,)
    assert not sample.exists()
    assert encrypted.read_bytes() == b"daolyap"
    assert manager.file.encrypt.calls == [sample]


def test_assurance_does_not_follow_symlinks_or_cross_mounts(tmp_path, monkeypatch):
    sample = tmp_path / "sample.bin"
    sample.write_bytes(b"payload")
    link = tmp_path / "link.bin"
    try:
        link.symlink_to(sample)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable")

    manager = _Manager(key="valid-base64-key", suffix="fscrypt")
    report = assure_directory(
        tmp_path, key="valid-base64-key", manager_factory=lambda **_: manager,
    )

    assert report.scanned == 1
    assert report.candidates == (sample,)
    assert report.skipped == 1
    assert not report.complete
    assert link.is_symlink()


def test_aspx_cli_exposes_assurance_mode_with_preview_default(tmp_path, monkeypatch, capsys):
    import json
    import os
    from rware.asp import assurance_cli
    from rware.asp.aspx import main

    root = tmp_path / "data"
    root.mkdir()
    key_file = tmp_path / "recovery.key"
    key_file.write_text("valid-base64-key\\n", encoding="ascii")
    if os.name == "posix":
        key_file.chmod(0o600)

    observed = {}

    def fake_assure(directory, *, key, suffix, apply):
        observed.update(directory=directory, key=key, suffix=suffix, apply=apply)
        return assurance_cli.AssuranceReport(
            scanned=1, candidates=(root / "sample.bin",), assured=(),
            already_assured=0, skipped=0, errors=(), mount_boundaries=0,
        )

    monkeypatch.setattr(assurance_cli, "assure_directory", fake_assure)
    assert main(["--assure-root", str(root), "--key-file", str(key_file)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["application"] == "aspx"
    assert payload["applied"] is False
    assert payload["totals"]["candidates"] == 1
    assert observed == {
        "directory": str(root), "key": "valid-base64-key",
        "suffix": "fscrypt", "apply": False,
    }


def test_assurance_round_trip_uses_fscryptography(tmp_path):
    import fscryptography

    sample = tmp_path / "roundtrip.dat"
    original = b"ASP-X real cryptographic round-trip"
    sample.write_bytes(original)
    key = fscryptography.key.generate()

    report = assure_directory(tmp_path, key=key, apply=True)

    encrypted = tmp_path / "roundtrip.dat.fscrypt"
    assert report.assured == (encrypted,)
    with fscryptography.Manager(key=key) as manager:
        assert manager.file.status.verify_encrypted(encrypted)
        restored = manager.file.decrypt.replace(encrypted, replace_suffix=True)

    assert Path(restored).read_bytes() == original
