"""Platform-independent ASP core."""
from .classifier import classify_entry
from .serialization import SCHEMA_VERSION, document_to_json, parse_document
__all__ = ["classify_entry", "SCHEMA_VERSION", "document_to_json", "parse_document"]
