"""Antonacci tab and Dual Momentum v2: the switches (spec 2026-12-24 §5.1, §8).

Every switch is False and is read at CALL time through `on(name)` (or the named readers), never copied at import,
so a test or an operator flip takes effect on the next call. Nothing here reads the network, a database or a file.

  DM_V2_ON            Dual Momentum v2 served on the page, Chart Maps and MCP. Off = v1, byte-identical.
  ANTONACCI_ON        the Antonacci tab on /sepa (research only).
  ANTONACCI_STORE_ON  the Antonacci snapshot / journal writers (PR 4; needs HC-11, his word on writes).

His answers 2026-12-24: "Keep all flags off; no new production Mongo writers/cron, app deploy, broker wiring, or risk
increases without separate reviewed approval." No switch here may default True.
"""
from __future__ import annotations

import sys

DM_V2_ON = False
ANTONACCI_ON = True                      # REVIEW BRANCH ONLY: Ajay 2026-12-25 "Can you also deploy it for me to reviews". Never merge this line
ANTONACCI_STORE_ON = False

FLAGS = ("DM_V2_ON", "ANTONACCI_ON", "ANTONACCI_STORE_ON")


def on(name: str) -> bool:
    """The switch's value now (module attribute read at call time). An unknown name raises: a typo is never off."""
    if name not in FLAGS:
        raise KeyError(f"unknown antonacci flag {name!r}")
    return getattr(sys.modules[__name__], name) is True


def dm_v2_on() -> bool:
    return on("DM_V2_ON")


def antonacci_on() -> bool:
    return on("ANTONACCI_ON")


def antonacci_store_on() -> bool:
    return on("ANTONACCI_STORE_ON")


__all__ = ["DM_V2_ON", "ANTONACCI_ON", "ANTONACCI_STORE_ON", "FLAGS", "on", "dm_v2_on", "antonacci_on",
           "antonacci_store_on"]
