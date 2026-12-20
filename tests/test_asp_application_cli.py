import json
import sys

import pytest

from rware.asp.aspx import main as aspx_main
from rware.asp.aspr import main as aspr_main
from rware.asp.cli import main as inventory_main


@pytest.mark.parametrize("main", [aspx_main, aspr_main])
def test_application_help_and_version_are_available(main, capsys):
    with pytest.raises(SystemExit) as help_exit:
        main(["--help"])
    assert help_exit.value.code == 0
    help_text = capsys.readouterr().out
    assert ("inventory-only" in help_text) if main is aspx_main else ("recover-root" in help_text)

    with pytest.raises(SystemExit) as version_exit:
        main(["--version"])
    assert version_exit.value.code == 0
    assert "0.1.0" in capsys.readouterr().out


@pytest.mark.parametrize("main", [aspx_main, aspr_main])
def test_application_refuses_operational_mode_until_engine_is_integrated(main, capsys):
    with pytest.raises(SystemExit) as result:
        main([])
    assert result.value.code == 2
    assert "required" in capsys.readouterr().err


@pytest.mark.parametrize("main", [aspx_main, aspr_main])
def test_application_inventory_mode_is_read_only_and_reports_json(main, tmp_path, capsys):
    (tmp_path / "sample.txt").write_text("fixture", encoding="utf-8")

    result = main(["--inventory-only", "--root", str(tmp_path)])

    assert result in {0, 2}
    document = json.loads(capsys.readouterr().out)
    assert document["schema_version"] == 1
    assert document["inventory"]["kind"] == "DIRECTORY"
    assert document["inventory"]["profile_id"] == "asp.readonly.local.v1"
    assert document["inventory"]["scope"]["root"] == str(tmp_path.resolve())
    assert isinstance(document["inventory"]["complete"], bool)
    if sys.platform.startswith("linux") and main is aspx_main:
        assert "platform_assessment" in document
        assert all(item["run_id"] == document["run_id"] for item in document["entries"])
        assert all(item["run_id"] == document["run_id"] for item in document["evidences"])
        assert document["volumes"][0]["functional_role"] in {
            "UNKNOWN", "PRIMARY", "SECONDARY"
        }
        assert all(
            item["classification"] in {
                "ELIGIBLE", "PROTECTED", "ACTIVE", "UNSUPPORTED", "UNKNOWN", "ERROR"
            }
            and isinstance(item["classification_reasons"], list)
            for item in document["entries"]
        )
        assert any(item["code"] == "ENTRY_ACTIVITY_ASSESSED"
                   for item in document["evidences"])
        assert any(item["code"] == "ENTRY_SYSTEM_DEPENDENCY_ASSESSED"
                   for item in document["evidences"])
    assert (tmp_path / "sample.txt").read_text(encoding="utf-8") == "fixture"


@pytest.mark.parametrize("main", [aspx_main, aspr_main])
def test_application_output_does_not_overwrite_existing_file(main, tmp_path, capsys):
    report = tmp_path / "report.json"
    report.write_text("preserve", encoding="utf-8")

    result = main([
        "--inventory-only",
        "--root", str(tmp_path),
        "--output", str(report),
    ])
    assert result == 2
    assert "File exists" in capsys.readouterr().err
    assert report.read_text(encoding="utf-8") == "preserve"

def test_pyinstaller_specifications_match_the_pair_executables():
    from pathlib import Path

    root = Path(__file__).parents[1] / "rware" / "asp"
    x_spec = (root / "specs" / "aspx.spec").read_text(encoding="utf-8")
    r_spec = (root / "specs" / "aspr.spec").read_text(encoding="utf-8")
    assert 'name="aspx"' in x_spec
    assert 'name="aspr"' in r_spec
    assert 'entrypoint = project_root / "rware" / "asp" / "entrypoints" / "aspx.py"' in x_spec
    assert 'entrypoint = project_root / "rware" / "asp" / "entrypoints" / "aspr.py"' in r_spec


def test_aspx_generates_private_recovery_key_without_overwriting(tmp_path, capsys):
    import os
    import stat
    import fscryptography

    key_file = tmp_path / "recovery.key"
    assert aspx_main(["--generate-key-file", str(key_file)]) == 0
    encoded = key_file.read_text(encoding="ascii").strip()
    assert isinstance(encoded, str)
    assert len(fscryptography.key.decode(encoded)) == 32
    assert encoded not in capsys.readouterr().out
    if os.name == "posix":
        assert stat.S_IMODE(key_file.stat().st_mode) == 0o600

    result = aspx_main(["--generate-key-file", str(key_file)])
    assert result == 2
    assert len(fscryptography.key.decode(key_file.read_text(encoding="ascii").strip())) == 32



def test_standalone_inventory_cli_uses_shared_report_and_never_overwrites(tmp_path, capsys):
    sample = tmp_path / "sample.txt"
    sample.write_text("fixture", encoding="utf-8")
    report = tmp_path / "inventory.json"

    result = inventory_main([
        "--root", str(tmp_path),
        "--output", str(report),
    ])

    assert result in {0, 2}
    document = json.loads(report.read_text(encoding="utf-8"))
    assert document["inventory"]["kind"] == "DIRECTORY"
    assert document["inventory"]["scope"]["root"] == str(tmp_path.resolve())
    assert document["inventory"]["profile_id"] == "asp.readonly.local.v1"
    assert sample.read_text(encoding="utf-8") == "fixture"

    assert inventory_main([
        "--root", str(tmp_path),
        "--output", str(report),
    ]) == 2
    assert json.loads(report.read_text(encoding="utf-8")) == document
