from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

import pytest

from rware.asp.core.canonical import canonical_json_bytes, canonical_manifest_bytes, manifest_sha256


class Role(str, Enum):
    ASP_X = "ASP_X"


@dataclass(frozen=True)
class Sample:
    role: Role
    created_at: datetime


def test_canonical_encoding_normalizes_timezone_and_dataclasses():
    utc = Sample(Role.ASP_X, datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc))
    offset = Sample(
        Role.ASP_X,
        datetime(2026, 12, 19, 7, 0, tzinfo=timezone(timedelta(hours=-5))),
    )
    assert canonical_json_bytes(utc) == canonical_json_bytes(offset)


def test_canonical_encoding_uses_stable_json_representation():
    assert canonical_json_bytes({"z": 1, "a": [True, None, "á"]}) == (
        '{"a":[true,null,"á"],"z":1}'.encode("utf-8")
    )


def test_manifest_type_is_domain_separated():
    payload = {"schema_version": 1, "copy_id": "copy-1"}
    assert canonical_manifest_bytes("ASP_X", payload) != canonical_manifest_bytes("ASP_R", payload)
    assert manifest_sha256("ASP_X", payload) != manifest_sha256("ASP_R", payload)


def test_canonical_encoding_rejects_naive_datetime():
    with pytest.raises(ValueError, match="timezone-aware"):
        canonical_json_bytes(datetime(2026, 12, 19))


def test_canonical_encoding_rejects_non_string_mapping_keys():
    with pytest.raises(TypeError, match="keys must be strings"):
        canonical_json_bytes({1: "ambiguous"})


@pytest.mark.parametrize("value", [1.25, float("nan"), float("inf"), float("-inf")])
def test_canonical_encoding_rejects_floating_point_numbers(value):
    with pytest.raises(TypeError, match="floating-point"):
        canonical_json_bytes({"value": value})


@pytest.mark.parametrize("field", ["manifest_type", "canonicalization_profile"])
def test_manifest_discriminators_cannot_be_overridden_by_payload(field):
    with pytest.raises(ValueError, match="reserved"):
        canonical_manifest_bytes("ASP_X", {field: "ASP_R"})
