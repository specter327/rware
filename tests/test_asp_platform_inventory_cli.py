from dataclasses import dataclass, replace
import json
import uuid

from rware.asp.application_cli import run_executor_cli


@dataclass(frozen=True)
class _Decision:
    volume_id: str
    role: str
    authorized_for_assurance: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class _Assessment:
    run_id: str
    profile_id: str
    complete: bool
    authorization_decisions: tuple[_Decision, ...]


class _Coordinator:
    def __init__(self, assessment):
        self.assessment = assessment

    def assess(self, *, run_id, profile_id):
        assert profile_id == "asp.native.platform.v1"
        return replace(self.assessment, run_id=run_id)


def test_platform_inventory_cli_serializes_read_only_assessment(monkeypatch, tmp_path, capsys):
    from rware.asp.providers import coordinator

    assessment = _Assessment(
        run_id="platform-run-1",
        profile_id="asp.native.platform.v1",
        complete=False,
        authorization_decisions=(
            _Decision(
                volume_id="volume-1",
                role="UNKNOWN",
                authorized_for_assurance=False,
                reasons=("DEPENDENCY_ASSESSMENT_INCOMPLETE",),
            ),
        ),
    )
    monkeypatch.setattr(
        coordinator,
        "native_dependency_coordinator",
        lambda: _Coordinator(assessment),
    )

    result = run_executor_cli(
        program="aspx",
        description="ASP-X test",
        argv=["--platform-inventory"],
    )

    assert result == 2
    document = json.loads(capsys.readouterr().out)
    uuid.UUID(document["run_id"])
    assert document["inventory"] == {
        "kind": "PLATFORM",
        "profile_id": "asp.native.platform.v1",
        "scope": {"target": "HOST"},
        "complete": False,
    }
    decision = document["platform_assessment"]["authorization_decisions"][0]
    assert decision["role"] == "UNKNOWN"
    assert decision["authorized_for_assurance"] is False


def test_platform_inventory_cli_writes_exclusive_report(monkeypatch, tmp_path):
    from rware.asp.providers import coordinator

    assessment = _Assessment(run_id="platform-run-2", profile_id="asp.native.platform.v1", complete=False, authorization_decisions=())
    monkeypatch.setattr(
        coordinator,
        "native_dependency_coordinator",
        lambda: _Coordinator(assessment),
    )
    output = tmp_path / "platform.json"

    result = run_executor_cli(
        program="aspx",
        description="ASP-X test",
        argv=["--platform-inventory", "--output", str(output)],
    )

    assert result == 2
    first_report = json.loads(output.read_text(encoding="utf-8"))
    uuid.UUID(first_report["run_id"])
    assert first_report["inventory"]["kind"] == "PLATFORM"
    assert first_report["inventory"]["complete"] is False
    assert run_executor_cli(
        program="aspx",
        description="ASP-X test",
        argv=["--platform-inventory", "--output", str(output)],
    ) == 2
    assert json.loads(output.read_text(encoding="utf-8")) == first_report
