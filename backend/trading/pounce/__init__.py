"""Pounce: the isolated paper planning / execution lane (spec_CDE rev 4, 2026-12-23).

Nothing here is enabled. params.POUNCE_ENABLED and every params.STRATEGY_FLAGS value ship False, and a flag turns on
only through enablement.enabled(), which needs a recorded artefact the build never writes. This package imports
nothing at load time.
"""
