"""Platform-independent ASP core."""
from .classifier import classify_entry
from .serialization import SCHEMA_VERSION, document_to_json, parse_document
from .storage import (
    StorageNormalizationResult, classify_volume, normalize_storage_snapshot,
)

__all__ = [
    "classify_entry", "classify_volume", "normalize_storage_snapshot",
    "StorageNormalizationResult", "SCHEMA_VERSION", "document_to_json",
    "parse_document",
]
