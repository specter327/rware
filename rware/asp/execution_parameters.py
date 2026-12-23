from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal


Application = Literal["aspx", "aspr"]
Operation = Literal["generate-key", "inventory", "platform-inventory", "recover"]


@dataclass(frozen=True, slots=True)
class ExecutionParametersInterface:
    """Immutable, normalized parameters shared by ASP execution interfaces.

    The contract intentionally covers only the operations available in the
    current MVP. It does not enable file assurance or automatic unit selection.
    """

    application: Application
    operation: Operation
    root: Path | None = None
    output: Path | None = None
    key_file: Path | None = None
    suffix: str | None = "fscrypt"
    apply: bool = False

    def __post_init__(self) -> None:
        if self.application not in {"aspx", "aspr"}:
            raise ValueError("application must be 'aspx' or 'aspr'")
        if self.operation not in {"generate-key", "inventory", "platform-inventory", "recover"}:
            raise ValueError("unsupported execution operation")
        if not isinstance(self.apply, bool):
            raise TypeError("apply must be bool")

        for field_name in ("root", "output", "key_file"):
            value = getattr(self, field_name)
            if value is not None:
                if not isinstance(value, (str, Path)) or not str(value).strip():
                    raise ValueError(f"{field_name} must be a non-empty path")
                object.__setattr__(self, field_name, Path(value).expanduser())

        if self.operation == "generate-key":
            if self.application != "aspx":
                raise ValueError("only ASP-X can generate recovery keys")
            if self.key_file is None or self.root is not None or self.output is not None:
                raise ValueError("key generation requires only key_file")
            if self.suffix != "fscrypt" or self.apply:
                raise ValueError("key generation does not accept recovery options")
            return

        if self.operation == "inventory":
            if self.root is None or self.key_file is not None:
                raise ValueError("inventory requires root and does not accept key_file")
            if self.suffix != "fscrypt" or self.apply:
                raise ValueError("inventory does not accept recovery options")
            return

        if self.operation == "platform-inventory":
            if self.application != "aspx":
                raise ValueError("only ASP-X can run platform inventory")
            if self.root is not None or self.key_file is not None:
                raise ValueError("platform inventory does not accept root or key_file")
            if self.suffix != "fscrypt" or self.apply:
                raise ValueError("platform inventory does not accept recovery options")
            return

        if self.application != "aspr":
            raise ValueError("only ASP-R can recover files")
        if self.root is None or self.key_file is None or self.output is not None:
            raise ValueError("recovery requires root and key_file only")
        if self.suffix is not None and (
            not isinstance(self.suffix, str) or not self.suffix
        ):
            raise ValueError("suffix must be a non-empty string or None")
        if not isinstance(self.apply, bool):
            raise TypeError("apply must be bool")

    @classmethod
    def key_generation(
        cls, key_file: str | Path,
    ) -> "ExecutionParametersInterface":
        return cls(
            application="aspx",
            operation="generate-key",
            key_file=key_file,
        )

    @classmethod
    def inventory(
        cls,
        *,
        application: Application,
        root: str | Path,
        output: str | Path | None = None,
    ) -> "ExecutionParametersInterface":
        return cls(
            application=application,
            operation="inventory",
            root=root,
            output=output,
        )

    @classmethod
    def platform_inventory(
        cls, *, output: str | Path | None = None,
    ) -> "ExecutionParametersInterface":
        return cls(
            application="aspx",
            operation="platform-inventory",
            output=output,
        )

    @classmethod
    def recovery(
        cls,
        *,
        root: str | Path,
        key_file: str | Path,
        suffix: str | None = "fscrypt",
        apply: bool = False,
    ) -> "ExecutionParametersInterface":
        return cls(
            application="aspr",
            operation="recover",
            root=root,
            key_file=key_file,
            suffix=suffix,
            apply=apply,
        )
