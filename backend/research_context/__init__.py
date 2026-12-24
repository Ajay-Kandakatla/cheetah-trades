"""Pounce research context (spec 2026-12-24, `rc1`). RESEARCH ONLY — read-only, UNMEASURED.

Frozen numbers per signal and a fair test of them, kept OUTSIDE the app: pure functions plus an append-only file store.
Nothing in the app imports this package. Nothing here is a gate, a filter, a score, a grade or a second A+ rule;
strict SEPA 8/8, the A+ gates, the scanners, the broker, orders and risk are untouched. No Mongo write, no fetch.

Core (WP-1): `constants` (every number, tagged), `schema` (the field shape + the no-score check), `sessions` (time
rules), `readonly` (`ReadDb`: find / find_one / count_documents / distinct only).
"""
from research_context.constants import RC_VERSION

__all__ = ["RC_VERSION"]
