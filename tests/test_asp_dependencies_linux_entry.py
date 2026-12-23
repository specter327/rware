import os

import pytest

from rware.asp.core.models import EvidenceOutcome
from rware.asp.providers.dependencies_linux_entry import LinuxFileDependencyProvider
from rware.asp.providers.local import LocalReadOnlyProvider


@pytest.mark.skipif(os.name != "posix" or not os.path.isdir("/proc"),
                    reason="requires GNU/Linux procfs")
def test_linux_dependency_provider_confirms_systemd_referenced_file(tmp_path):
    target = tmp_path / "worker"
    target.write_bytes(b"binary")
    unit = tmp_path / "worker.service"
    unit.write_text("[Service]\nExecStart=" + str(target) + "\n", encoding="utf-8")
    _, entries, _, operation = LocalReadOnlyProvider(tmp_path).scan()
    entry = next(item for item in entries if item.access_path == str(target))

    provider = LinuxFileDependencyProvider(
        unit_files_provider=lambda: (str(unit),),
        read_text=lambda path: unit.read_text(encoding="utf-8"),
        swaps_provider=lambda: (),
    )
    updated, evidences = provider.assess((entry,), operation.run_id, "test")

    assert updated[0].metadata.system_dependency is True
    assert len(evidences) == 1
    assert evidences[0].outcome is EvidenceOutcome.CONFIRMED
    assert evidences[0].details["system_dependency"] is True
    assert "SYSTEMD_UNIT_RESOURCE_REFERENCE" in evidences[0].details["dependency_kinds"]


@pytest.mark.skipif(os.name != "posix" or not os.path.isdir("/proc"),
                    reason="requires GNU/Linux procfs")
def test_linux_dependency_provider_does_not_infer_no_dependency_from_no_match(tmp_path):
    target = tmp_path / "ordinary.txt"
    target.write_text("ordinary", encoding="utf-8")
    _, entries, _, operation = LocalReadOnlyProvider(tmp_path).scan()
    entry = next(item for item in entries if item.access_path == str(target))

    provider = LinuxFileDependencyProvider(
        unit_files_provider=lambda: (),
        swaps_provider=lambda: (),
    )
    updated, evidences = provider.assess((entry,), operation.run_id, "test")

    assert updated[0].metadata.system_dependency is None
    assert len(evidences) == 1
    assert evidences[0].outcome is EvidenceOutcome.INCONCLUSIVE
    assert evidences[0].details["system_dependency"] is None
    assert any("does not establish absence" in item
               for item in evidences[0].limitations)


@pytest.mark.skipif(os.name != "posix" or not os.path.isdir("/proc"),
                    reason="requires GNU/Linux procfs")
def test_linux_dependency_provider_confirms_active_swap_file(tmp_path):
    target = tmp_path / "swapfile"
    target.write_bytes(b"swap")
    _, entries, _, operation = LocalReadOnlyProvider(tmp_path).scan()
    entry = next(item for item in entries if item.access_path == str(target))

    provider = LinuxFileDependencyProvider(
        unit_files_provider=lambda: (),
        swaps_provider=lambda: (str(target),),
    )
    updated, evidences = provider.assess((entry,), operation.run_id, "test")

    assert updated[0].metadata.system_dependency is True
    assert evidences[0].outcome is EvidenceOutcome.CONFIRMED
    assert "ACTIVE_SWAP_FILE" in evidences[0].details["dependency_kinds"]
