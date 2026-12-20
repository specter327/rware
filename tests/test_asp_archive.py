from dataclasses import replace

import pytest

from rware.asp.core.archive import ArchiveEntry, ArchiveEntryRole, ArchiveManifest


def archive_entries():
    return (
        ArchiveEntry("aspx.exe", ArchiveEntryRole.ASP_X, 1024, "a" * 64),
        ArchiveEntry("aspr.exe", ArchiveEntryRole.ASP_R, 2048, "b" * 64),
        ArchiveEntry("manifests/aspx.json", ArchiveEntryRole.ASP_X_MANIFEST, 512, "c" * 64),
        ArchiveEntry("manifests/aspr.json", ArchiveEntryRole.ASP_R_MANIFEST, 512, "d" * 64),
        ArchiveEntry("manifests/pair.json", ArchiveEntryRole.PAIR_MANIFEST, 768, "e" * 64),
    )


def test_archive_manifest_is_canonical_and_order_independent():
    first = ArchiveManifest(1, "pair-1", "copy-1", 1, archive_entries())
    second = ArchiveManifest(1, "pair-1", "copy-1", 1, tuple(reversed(archive_entries())))
    assert first.canonical_bytes() == second.canonical_bytes()
    assert first.sha256() == second.sha256()
    from hashlib import sha256
    assert first.sha256() == sha256(first.canonical_bytes()).hexdigest()


@pytest.mark.parametrize("path", [
    "../aspx.exe",
    "/aspx.exe",
    "C:/aspx.exe",
    "folder//aspx.exe",
    "folder/./aspx.exe",
    "folder/../aspx.exe",
    r"folder\aspx.exe",
])
def test_archive_entry_rejects_unsafe_paths(path):
    with pytest.raises(ValueError, match="archive paths"):
        ArchiveEntry(path, ArchiveEntryRole.ASP_X, 1, "a" * 64)


def test_archive_entry_rejects_invalid_digest_and_size():
    with pytest.raises(ValueError, match="SHA-256"):
        ArchiveEntry("aspx.exe", ArchiveEntryRole.ASP_X, 1, "A" * 64)
    with pytest.raises(ValueError, match="positive integer"):
        ArchiveEntry("aspx.exe", ArchiveEntryRole.ASP_X, 0, "a" * 64)


def test_archive_manifest_requires_exact_roles_and_unique_paths():
    entries = archive_entries()
    with pytest.raises(ValueError, match="each required role"):
        ArchiveManifest(1, "pair-1", "copy-1", 1, entries[:-1])
    with pytest.raises(ValueError, match="paths must be unique"):
        ArchiveManifest(1, "pair-1", "copy-1", 1, (
            entries[0], replace(entries[1], path=entries[0].path), *entries[2:],
        ))


def test_archive_manifest_rejects_unsupported_schema_and_invalid_version():
    with pytest.raises(ValueError, match="schema version"):
        ArchiveManifest(2, "pair-1", "copy-1", 1, archive_entries())
    with pytest.raises(ValueError, match="positive integer"):
        ArchiveManifest(1, "pair-1", "copy-1", True, archive_entries())
