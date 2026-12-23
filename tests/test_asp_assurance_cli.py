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
    assert link.is_symlink()
