from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from rware.asp.execution_parameters import ExecutionParametersInterface


def test_inventory_parameters_are_shared_by_aspx_and_aspr(tmp_path):
    root = tmp_path / "scope"
    output = tmp_path / "inventory.json"

    aspx = ExecutionParametersInterface.inventory(
        application="aspx", root=str(root), output=str(output),
    )
    aspr = ExecutionParametersInterface.inventory(
        application="aspr", root=root, output=output,
    )

    assert aspx.operation == aspr.operation == "inventory"
    assert aspx.root == aspr.root == root
    assert aspx.output == aspr.output == output
    assert aspx.key_file is aspr.key_file is None
    assert aspx.apply is aspr.apply is False


def test_recovery_parameters_are_identical_for_cli_and_web_values(tmp_path):
    root = tmp_path / "recovery"
    key_file = tmp_path / "recovery.key"

    cli_parameters = ExecutionParametersInterface.recovery(
        root=str(root),
        key_file=str(key_file),
        suffix="fscrypt",
        apply=False,
    )
    web_parameters = ExecutionParametersInterface.recovery(
        root=root,
        key_file=key_file,
        suffix="fscrypt",
        apply=False,
    )

    assert cli_parameters == web_parameters
    assert cli_parameters.root == root
    assert cli_parameters.key_file == key_file
    assert cli_parameters.suffix == "fscrypt"
    assert cli_parameters.apply is False


def test_recovery_parameters_preserve_no_suffix_and_explicit_apply(tmp_path):
    parameters = ExecutionParametersInterface.recovery(
        root=tmp_path,
        key_file=tmp_path / "recovery.key",
        suffix=None,
        apply=True,
    )

    assert parameters.suffix is None
    assert parameters.apply is True


def test_execution_parameters_are_immutable(tmp_path):
    parameters = ExecutionParametersInterface.inventory(
        application="aspx", root=tmp_path,
    )

    with pytest.raises(FrozenInstanceError):
        parameters.apply = True


@pytest.mark.parametrize(
    "factory",
    [
        lambda path: ExecutionParametersInterface.key_generation(path),
        lambda path: ExecutionParametersInterface.inventory(
            application="aspx", root=path,
        ),
    ],
)
def test_executor_parameters_reject_invalid_application_modes(tmp_path, factory):
    parameters = factory(tmp_path / "target")
    assert parameters.application == "aspx"


def test_only_aspr_can_recover(tmp_path):
    with pytest.raises(ValueError, match="only ASP-R"):
        ExecutionParametersInterface(
            application="aspx",
            operation="recover",
            root=tmp_path,
            key_file=tmp_path / "recovery.key",
        )


def test_recovery_requires_root_and_key_file(tmp_path):
    with pytest.raises(ValueError, match="root and key_file"):
        ExecutionParametersInterface(
            application="aspr",
            operation="recover",
            root=tmp_path,
        )


def test_inventory_rejects_recovery_options(tmp_path):
    with pytest.raises(ValueError, match="does not accept recovery options"):
        ExecutionParametersInterface(
            application="aspr",
            operation="inventory",
            root=tmp_path,
            apply=True,
        )



def test_platform_inventory_parameters_are_asp_x_only(tmp_path):
    parameters = ExecutionParametersInterface.platform_inventory(
        output=tmp_path / "platform.json",
    )

    assert parameters.application == "aspx"
    assert parameters.operation == "platform-inventory"
    assert parameters.root is None
    assert parameters.key_file is None
    assert parameters.output == tmp_path / "platform.json"
    assert parameters.apply is False


def test_platform_inventory_rejects_root_and_recovery_options(tmp_path):
    with pytest.raises(ValueError, match="does not accept root or key_file"):
        ExecutionParametersInterface(
            application="aspx",
            operation="platform-inventory",
            root=tmp_path,
        )

    with pytest.raises(ValueError, match="only ASP-X"):
        ExecutionParametersInterface(
            application="aspr",
            operation="platform-inventory",
        )
