import pytest

from rware.asp.builder.publication import (
    ArchivePublicationError, create_archive_manifest,
    publish_archive, scan_archive,
)
from rware.asp.core.archive import ArchiveEntryRole


ROLES = {
    "aspx.exe": ArchiveEntryRole.ASP_X,
    "aspr.exe": ArchiveEntryRole.ASP_R,
    "manifests/aspx.json": ArchiveEntryRole.ASP_X_MANIFEST,
    "manifests/aspr.json": ArchiveEntryRole.ASP_R_MANIFEST,
    "manifests/pair.json": ArchiveEntryRole.PAIR_MANIFEST,
}


def make_staging(path):
    (path / "manifests").mkdir(parents=True)
    for name, content in (
        ("aspx.exe", b"ASP-X"),
        ("aspr.exe", b"ASP-R"),
        ("manifests/aspx.json", b"{}"),
        ("manifests/aspr.json", b"{}"),
        ("manifests/pair.json", b"{}"),
    ):
        (path / name).write_bytes(content)


def test_scan_archive_enumerates_exact_declared_files(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    make_staging(staging)
    observations = scan_archive(staging, ROLES)
    assert len(observations) == 5
    assert {item.path for item in observations} == set(ROLES)


def test_scan_archive_rejects_unlisted_files(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    make_staging(staging)
    (staging / "extra.bin").write_bytes(b"extra")
    manifest = create_archive_manifest(
        staging, pair_id="pair-1", copy_id="copy-1", asp_version=1, roles=ROLES,
    )
    with pytest.raises(ValueError, match="exactly match"):
        publish_archive(staging, tmp_path / "published", manifest=manifest, roles=ROLES)


def test_scan_archive_rejects_symlink_entries(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    make_staging(staging)
    link = staging / "link.bin"
    try:
        link.symlink_to(staging / "aspx.exe")
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are unavailable")
    with pytest.raises(ValueError, match="symbolic link or non-regular"):
        create_archive_manifest(
            staging, pair_id="pair-1", copy_id="copy-1", asp_version=1, roles=ROLES,
        )


def test_publish_archive_atomically_moves_and_verifies_pair(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    make_staging(staging)
    manifest = create_archive_manifest(
        staging, pair_id="pair-1", copy_id="copy-1", asp_version=1, roles=ROLES,
    )
    destination = tmp_path / "archive" / "copy-1"
    destination.parent.mkdir()
    result = publish_archive(staging, destination, manifest=manifest, roles=ROLES)
    assert result == manifest
    assert not staging.exists()
    assert (destination / "aspx.exe").read_bytes() == b"ASP-X"
    assert (destination / "aspr.exe").read_bytes() == b"ASP-R"


def test_publish_archive_never_overwrites_existing_destination(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    make_staging(staging)
    manifest = create_archive_manifest(
        staging, pair_id="pair-1", copy_id="copy-1", asp_version=1, roles=ROLES,
    )
    destination = tmp_path / "archive"
    destination.mkdir()
    (destination / "preserve.txt").write_text("keep")
    with pytest.raises(FileExistsError):
        publish_archive(staging, destination, manifest=manifest, roles=ROLES)
    assert (destination / "preserve.txt").read_text() == "keep"
    assert staging.exists()


def test_scan_archive_rejects_symlink_root(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    make_staging(staging)
    link = tmp_path / "staging-link"
    try:
        link.symlink_to(staging, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are unavailable")
    with pytest.raises(ArchivePublicationError, match="root"):
        scan_archive(link, ROLES)
