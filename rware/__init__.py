"""rware application package.

ASP core imports do not eagerly load optional cryptography integrations.
"""

__all__ = ["AssuranceEngine", "EngineEvent", "EngineStatistics", "FileOperationResult"]


def __getattr__(name):
    if name in __all__:
        from . import assurance
        return getattr(assurance, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
