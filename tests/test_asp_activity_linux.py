import os

import pytest

from rware.asp.core.models import EvidenceOutcome
from rware.asp.providers.activity_linux import LinuxFileActivityProvider
from rware.asp.providers.local import LocalReadOnlyProvider


@pytest.mark.skipif(os.name != "posix" or not os.path.isdir("/proc"),
                    reason="requires GNU/Linux procfs")
def test_linux_activity_provider_confirms_a_visible_open_file(tmp_path):
    target = tmp_path / "payload.bin"
    target.write_bytes(b"payload")
    _, entries, _, operation = LocalReadOnlyProvider(tmp_path).scan()
    entry = next(item for item in entries if item.access_path == str(target))

    with target.open("rb"):
        updated, evidences = LinuxFileActivityProvider().assess(
            (entry,), operation.run_id, "test",
        )

    assert updated[0].metadata.active is True
    assert len(evidences) == 1
    assert evidences[0].outcome is EvidenceOutcome.CONFIRMED
    assert evidences[0].confidence.value == "HIGH"
    assert evidences[0].details["active"] is True


@pytest.mark.skipif(os.name != "posix" or not os.path.isdir("/proc"),
                    reason="requires GNU/Linux procfs")
def test_linux_activity_provider_never_infers_inactivity_from_no_visible_fd(tmp_path):
    target = tmp_path / "payload.bin"
    target.write_bytes(b"payload")
    _, entries, _, operation = LocalReadOnlyProvider(tmp_path).scan()
    entry = next(item for item in entries if item.access_path == str(target))

    updated, evidences = LinuxFileActivityProvider().assess(
        (entry,), operation.run_id, "test",
    )

    assert updated[0].metadata.active is None
    assert len(evidences) == 1
    assert evidences[0].outcome is EvidenceOutcome.INCONCLUSIVE
    assert evidences[0].details["active"] is None
    assert any("not proof of inactivity" in item
               for item in evidences[0].limitations)
