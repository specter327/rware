"""rware application package.

ASP core imports do not eagerly load optional cryptography integrations.
"""
import importlib

__all__ = ["AssuranceEngine", "EngineEvent", "EngineStatistics", "FileOperationResult"]


def __getattr__(name):
    if name in __all__:
        module = importlib.import_module(".assurance", __name__)
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
