"""Common Watch adapters. One module per source; each is imported on first use, so one broken module blanks one source."""
import importlib

MODULES = {"gajjala": "gajjala", "luk": "luk", "stockfessor": "stockfessor", "minervini": "sst", "bnf": "bnf",
           "antonacci": "antonacci", "patterns": "patterns", "growth": "growth", "long_term": "long_term"}


def get(source: str):
    """The adapter module of a source. KeyError on an unknown name."""
    return importlib.import_module(f"{__name__}.{MODULES[source]}")
