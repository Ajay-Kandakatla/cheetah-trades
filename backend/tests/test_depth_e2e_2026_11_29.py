"""📖 IBKR live order book — the joined state-only test (spec 4 be-guards, test_depth_e2e, 2026-11-29).

Ajay 2026-11-29, verbatim: "Let's do IBKR with API please"
🔴 OUTSIDE Gajjala's playbook (he reads volume bars, not the book). DISPLAY ONLY, UNMEASURED, READ-ONLY.

C1 — the critic's scenario (critic/swallow.py) on the REAL code, joined end to end, no socket, no wall clock:
the real `DepthManager` + the real `FakeDepthProvider(replay_file=replay_states.jsonl, replay_loop=False)`, driven by
`replay_until()` and `tick_second()` by hand on a fake clock; the service app under `TestClient`; the api's real
`book_events` with `fetch` = the service's `/book/{sym}?if_rev=` through that client, 204 mapped to None, every body
read by the api's own strict parser. NEGATIVE cases are marked "N:".
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import pytest
from fastapi.testclient import TestClient

from orderflow import depth as D
from orderflow import depth_api as A
from orderflow import depth_service as S

BACKEND = Path(__file__).resolve().parents[1]
FIX = BACKEND / "tests" / "fixtures" / "depth" / "replay_states.jsonl"
T0 = 1764421200.0          # a whole second, a multiple of 15 and of 60
NOSUB_WORDS = "no depth subscription on the IBKR account"

Frame = Tuple[float, str, Optional[dict]]      # (seconds since T0, "book" | "hb", payload)


def _service_fetch(client: TestClient) -> Callable:
    """The api side's view of the service: `/book/{sym}?if_rev=` through the TestClient, 204 -> None (unchanged)."""
    async def fetch(symbol: str, last_rev: Optional[str]) -> Optional[dict]:
        params = {"if_rev": last_rev} if last_rev else None
        r = client.get(f"/book/{symbol}", params=params)
        if r.status_code == 204:
            assert r.content == b""
            return None
        assert r.status_code == 200, r.status_code
        payload = A.parse_strict(r.content)
        assert payload is not None, "the service served a body the api's strict parser rejects"
        return payload
    return fetch


def _rev1_fetch(client: TestClient) -> Callable:
    """Revision 1's rule, kept only to prove the test bites: 204 whenever `seq` and `col_seq` did not move."""
    seen = {}

    async def fetch(symbol: str, last_rev: Optional[str]) -> Optional[dict]:
        r = client.get(f"/book/{symbol}")
        payload = A.parse_strict(r.content)
        key = (payload["seq"], payload["col_seq"])
        if seen.get(symbol) == key:
            return None
        seen[symbol] = key
        return payload
    return fetch


def scenario(symbol: str, until: float, *, ping_s: float = D.STREAM_PING_S, rev1: bool = False) -> List[Frame]:
    clock = {"t": T0}
    prov = D.FakeDepthProvider(replay_file=str(FIX), replay_loop=False)
    m = S.DepthManager(prov, max_symbols=D.MAX_SYMBOLS_DEFAULT, num_rows=D.NUM_ROWS_DEFAULT,
                       clock=lambda: clock["t"], mono=lambda: clock["t"])
    m.on_conn(True)                               # what the provider's run() does first
    app = S.build_app(manager=m)                  # injected manager: no provider loop, we drive it
    frames: List[Frame] = []
    with TestClient(app) as client:
        for sym in ("AAPL", "NOSUB"):
            r = client.post("/subscribe", json={"symbol": sym})
            assert r.status_code == 200 and A.parse_strict(r.content)["ok"] is True
        last_sec = {"s": int(T0)}

        async def sleep(dt: float) -> None:
            clock["t"] += dt
            prov.replay_until(clock["t"] - T0)
            await m.drain()                       # the 1102 re-subscribe runs before the fresh book arrives
            while last_sec["s"] < int(clock["t"]):
                last_sec["s"] += 1
                m.tick_second(float(last_sec["s"]))

        async def gone() -> bool:
            return clock["t"] - T0 >= until

        async def go() -> None:
            fetch = _rev1_fetch(client) if rev1 else _service_fetch(client)
            async for chunk in A.book_events(symbol, fetch=fetch, is_disconnected=gone, now=lambda: clock["t"],
                                             sleep=sleep, ping_s=ping_s):
                at = round(clock["t"] - T0, 2)
                if chunk.startswith(b"event: book\ndata: "):
                    body = chunk[len(b"event: book\ndata: "):]
                    assert body.endswith(b"\n\n")
                    frames.append((at, "book", A.parse_strict(body.strip())))
                elif chunk == b"event: hb\ndata: {}\n\n":
                    frames.append((at, "hb", None))
                else:
                    assert chunk == b": connected\n\n", chunk

        asyncio.run(go())
    return frames


def books(frames: List[Frame]) -> List[Tuple[float, dict]]:
    return [(t, p) for t, kind, p in frames if kind == "book"]


def _visible(p: dict) -> tuple:
    return (p["state"], p["text"], p["ib_text"], p["venues_note"], p["sanity_note"], p["seq"], p["col_seq"],
            [(lv["price"], lv["size"]) for lv in p["bids"]], [(lv["price"], lv["size"]) for lv in p["asks"]])


# ── NOSUB: the 354 on an empty book reaches the owner as words ──────────────────────────────────────────────────
def test_c1_nosub_354_on_an_empty_book_reaches_the_stream_as_his_sentence():
    """C1: the state flips waiting -> no_subscription with no row ever arriving; that change alone moves `rev`, so the
    stream carries it (critic/swallow.py, re-run on the real manager + replay feed + service + book_events)."""
    got = books(scenario("NOSUB", 7.5))
    states = [p["state"] for _, p in got]
    assert states == [D.STATE_WAITING, D.STATE_WAITING, D.STATE_WAITING, D.STATE_NO_SUBSCRIPTION], states
    assert [p["ib_text"] for _, p in got[:2]] == [None, None]
    assert got[2][1]["ib_text"].startswith("IBKR 354: ")
    assert 1.0 <= got[2][0] < 2.0
    t_nosub, last = got[-1]
    assert last["text"] == D.state_words(D.STATE_NO_SUBSCRIPTION) and NOSUB_WORDS in last["text"]
    assert last["ib_text"].startswith("IBKR 354: ")
    assert 1.0 + D.FIRST_BOOK_WAIT_S <= t_nosub < 7.0


def test_negative_nosub_never_shows_a_level():
    """N (C1): a symbol with no subscription never gets a frame with levels, in any state."""
    for _, p in books(scenario("NOSUB", 7.5)):
        assert p["bids"] == [] and p["asks"] == [], p["state"]
        assert p["venues_seen"] == []
        assert p["text"], "a non-ok frame always carries words"


def test_negative_c1_revision_1_rule_swallows_the_flip_proof_the_test_bites():
    """N (C1): the same run with revision 1's 204 on `seq` + `col_seq` never delivers `no_subscription`."""
    states = [p["state"] for _, p in books(scenario("NOSUB", 7.5, rev1=True))]
    assert D.STATE_NO_SUBSCRIPTION not in states, states


# ── AAPL: a flowing book through an 1100 / 1102 and a partial-permission note ───────────────────────────────────
def test_c1_c6_aapl_upstream_down_blanks_then_resubscribe_restores_and_the_note_never_blanks():
    """C1: the 1100 on a live book is a state-only change and reaches the stream with NO levels; after the 1102
    re-subscribe (drained) the fresh book is `ok` again. C6: the 2152-class note at 13 s is `venues_note`, the book
    stays `ok` with its levels."""
    got = books(scenario("AAPL", 15.0))
    before = [(t, p) for t, p in got if t < 8.0]
    assert any(p["state"] == D.STATE_OK and p["bids"] and p["asks"] for _, p in before)
    assert all(p["venues_note"] is None for _, p in before)

    down = [(t, p) for t, p in got if 8.0 <= t < 11.0]
    assert down and down[0][0] == 8.0
    for _, p in down:
        assert p["state"] == D.STATE_UPSTREAM_DOWN
        assert p["bids"] == [] and p["asks"] == [] and p["agg"] is None
        assert p["text"] == D.state_words(D.STATE_UPSTREAM_DOWN)
        assert p["ib_text"].startswith("IBKR 1100: ")
        assert p["stale_as_of_et"] is not None and p["as_of_et"] is None

    back = [(t, p) for t, p in got if 12.0 <= t < 13.0]
    assert any(p["state"] == D.STATE_OK and len(p["bids"]) == 5 and len(p["asks"]) == 5 for _, p in back)

    noted = [(t, p) for t, p in got if t >= 13.0]
    assert noted
    for _, p in noted:
        assert p["state"] == D.STATE_OK and p["bids"] and p["asks"]
        assert p["venues_note"] and "made-up example text" in p["venues_note"]
    assert NOSUB_WORDS not in " ".join((p["text"] or "") for _, p in noted)
    assert all(p["state"] != D.STATE_NO_SUBSCRIPTION for _, p in got)


def test_aapl_the_size_update_at_14s_reaches_the_ladder():
    got = books(scenario("AAPL", 15.0))
    after = [p for t, p in got if t >= 14.0]
    assert after
    sizes = {lv["price"]: lv["size"] for lv in after[-1]["bids"]}
    assert sizes[189.98] == 900


def test_negative_between_changes_no_book_frame_only_hb():
    """N (C1, C3): every `book` frame carries a visible change from the one before; a quiet stretch carries only the
    named `hb` heartbeat."""
    for sym, until in (("NOSUB", 7.5), ("AAPL", 15.0)):
        got = books(scenario(sym, until))
        for (_, a), (_, b) in zip(got, got[1:]):
            assert _visible(a) != _visible(b), (sym, b["state"])
            assert a["rev"] != b["rev"]

    frames = scenario("NOSUB", 7.5, ping_s=1.0)
    quiet = [(t, kind) for t, kind, _ in frames if 2.0 <= t < 1.0 + D.FIRST_BOOK_WAIT_S]
    assert quiet and all(kind == "hb" for _, kind in quiet), quiet
    after = [(t, kind) for t, kind, _ in frames if t > 1.0 + D.FIRST_BOOK_WAIT_S]
    assert after and all(kind == "hb" for _, kind in after), after


@pytest.mark.parametrize("sym,until", [("NOSUB", 7.5), ("AAPL", 15.0)])
def test_the_stream_ends_on_disconnect_and_the_open_stream_counter_returns_to_zero(sym, until):
    before = A._open_streams
    scenario(sym, until)
    assert A._open_streams == before


def test_header_carries_the_ask_and_the_tags():
    text = Path(__file__).read_text(encoding="utf-8")
    head = text[:1500]
    for words in ("Let's do IBKR with API please", "🔴", "DISPLAY ONLY", "UNMEASURED", "READ-ONLY"):
        assert words in head, words
    low = text.lower()
    assert ("bou" + "nce") not in low and ("ed" + "ge") not in low
