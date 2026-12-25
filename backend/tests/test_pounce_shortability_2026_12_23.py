"""Pounce C3 — shortability (spec_CDE rev 4 §C3 [C4] [C8] [C9]; HIS-A2 "borrow/shortability assumptions"). The borrow
payload is the house's own golden served payload (tests/fixtures/ibkr_borrow_payload_2026_11_22.json); the SSR payload
is the house's golden too (ssr_payload_2026_11_24.json). Each refusal is reached by exactly one bad input; unknown
never reads as clear. The house display-only pins are checked against a planted second reader. Negatives first."""
from __future__ import annotations

import copy
import inspect
import json
import shutil
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from short_interest import borrow as BR
from short_interest import reg_sho as RS
from short_interest import ssr as SSR
from trading.pounce import params as P
from trading.pounce import shortability as SH
from trading.pounce import sizing as Z

BACKEND = Path(__file__).resolve().parents[1]
FIX = BACKEND / "tests" / "fixtures"
GOLD_BORROW = json.loads((FIX / "ibkr_borrow_payload_2026_11_22.json").read_text())
GOLD_SSR = json.loads((FIX / "ssr_payload_2026_11_24.json").read_text())
ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 11, 23, 14, 0, tzinfo=ET)


def borrow_payload(now=NOW, age_min=5, items=None, status="ok"):
    p = copy.deepcopy(GOLD_BORROW["payload"])
    first = (now - timedelta(minutes=age_min)).astimezone(timezone.utc).isoformat(timespec="seconds")
    p["file"]["first_read_at"] = first
    p["file"]["read_at"] = first
    p["status"] = status
    if items is not None:
        p["items"].update(items)
    return p


def listed_as(sym, like="AAPL"):
    it = copy.deepcopy(GOLD_BORROW["payload"]["items"][like])
    it["symbol"] = sym
    return {sym: it}


def snaps(sym="AAPL", *, borrow=None, sho="off", ssr="off", read_at=NOW):
    xp = {"kind": SSR.KIND, "status": "ok", "items": {}, "states": {sym: ssr}, "whys": {}}
    return {"read_at": read_at, "borrow_payload": borrow if borrow is not None else borrow_payload(),
            "sho_payload": {"kind": RS.KIND, "check": {sym: sho}}, "ssr_payload": xp}


def kind(r):
    return None if r["ok"] else r["refusal"]["kind"]


# ═════════════════════════════════════════════ each refusal, exactly one bad input
def test_good_read_passes_and_carries_the_borrow_facts():
    r = SH.read("AAPL", NOW, snaps())
    assert r["ok"] and r["refusal"] is None
    b = r["borrow"]
    assert b["source"] == "IBKR usa.txt (indicative)" and b["fee_rate_annual"] == D("0.25")
    assert b["available"] == 10_000_000 and b["available_floor"] is True
    assert b["days_per_year"] == BR.BR_DAYS_PER_YEAR == 365 and b["file_stamp"] == "2026.11.22 22:57:25"
    assert "not modeled" in b["recall"] and "no locate fee" in b["locate"]


@pytest.mark.parametrize("bad, want", [
    (lambda s: s.update(borrow_payload=None), "borrow_unknown"),
    (lambda s: s.update(borrow_payload=borrow_payload(status="failed")), "borrow_unknown"),
    (lambda s: s.update(borrow_payload=borrow_payload(status="pending")), "borrow_unknown"),
    (lambda s: s.update(borrow_payload=borrow_payload(age_min=BR.BR_STALE_MIN + 1)), "borrow_unknown"),
    (lambda s: s.update(borrow_payload=borrow_payload(age_min=-1)), "borrow_unknown"),
    (lambda s: s["borrow_payload"]["items"].pop("AAPL"), "borrow_unknown"),
    (lambda s: s["borrow_payload"]["items"].update(BR.fault_payload(["AAPL"])["items"]), "borrow_unknown"),
    (lambda s: s["borrow_payload"]["items"].update({"AAPL": GOLD_BORROW["payload"]["items"]["AKAN"]}),
     "not_in_borrow_file"),
    (lambda s: s["borrow_payload"]["items"].update({"AAPL": GOLD_BORROW["payload"]["items"]["AESG"]}),
     "borrow_fee_unknown"),
    (lambda s: s["sho_payload"]["check"].update(AAPL="on"), "sho_threshold_list"),
    (lambda s: s["sho_payload"]["check"].update(AAPL="unknown"), "sho_threshold_unknown"),
    (lambda s: s.update(sho_payload=None), "sho_threshold_unknown"),
    (lambda s: s["sho_payload"].pop("check"), "sho_threshold_unknown"),
    (lambda s: s.update(read_at=NOW - timedelta(days=1)), "sho_threshold_unknown"),
    (lambda s: s.update(read_at=NOW + timedelta(seconds=1)), "sho_threshold_unknown"),
    (lambda s: s.update(read_at=None), "sho_threshold_unknown"),
    (lambda s: s["ssr_payload"]["states"].update(AAPL="on"), "ssr_on"),
    (lambda s: s["ssr_payload"]["states"].update(AAPL="unknown"), "ssr_unknown"),
    (lambda s: s.update(ssr_payload=None), "ssr_unknown"),
    (lambda s: s["ssr_payload"].update(kind="other"), "ssr_unknown"),
])
def test_each_refusal_reached_by_exactly_one_bad_input(bad, want):
    s = snaps()
    bad(s)
    r = SH.read("AAPL", NOW, s)
    assert kind(r) == want and r["refusal"]["transient"] is True and r["borrow"] is None
    assert want in SH.READ_KINDS


def test_fee_cap_only_when_set(monkeypatch):
    s = snaps("DBGI")
    assert SH.read("DBGI", NOW, s)["ok"]
    monkeypatch.setattr(P, "POUNCE_HARD_TO_BORROW_FEE_PCT", 100)
    assert kind(SH.read("DBGI", NOW, s)) == "borrow_fee_cap"
    assert SH.read("DBGI", NOW, snaps("DBGI"))["ok"] is False
    monkeypatch.setattr(P, "POUNCE_HARD_TO_BORROW_FEE_PCT", D("196.2308"))
    assert SH.read("DBGI", NOW, s)["ok"]


def test_order_borrow_before_list_before_ssr():
    s = snaps(sho="on", ssr="on", borrow=borrow_payload(age_min=BR.BR_STALE_MIN + 1))
    assert kind(SH.read("AAPL", NOW, s)) == "borrow_unknown"
    s = snaps(sho="on", ssr="on")
    assert kind(SH.read("AAPL", NOW, s)) == "sho_threshold_list"
    s = snaps(sho="off", ssr="on")
    assert kind(SH.read("AAPL", NOW, s)) == "ssr_on"


def test_NEGATIVE_naive_now_or_bad_symbol_is_unknown():
    assert kind(SH.read("AAPL", NOW.replace(tzinfo=None), snaps())) == "borrow_unknown"
    assert kind(SH.read("", NOW, snaps())) == "borrow_unknown"
    assert kind(SH.read(None, NOW, snaps())) == "borrow_unknown"
    assert kind(SH.read("AAPL", NOW, None)) == "borrow_unknown"


# ═════════════════════════════════════════════ stale, absent ≠ 0, floor
def test_stale_file_is_borrow_unknown_not_clear(monkeypatch):
    s = snaps(borrow=borrow_payload(age_min=BR.BR_STALE_MIN + 1))
    assert kind(SH.read("AAPL", NOW, s)) == "borrow_unknown"
    assert kind(SH.read("AAPL", NOW, snaps(borrow=borrow_payload(age_min=BR.BR_STALE_MIN)))) is None
    monkeypatch.setattr(P, "POUNCE_BORROW_MAX_AGE_MIN", 120)
    assert SH.borrow_max_age_min() == 120 and SH.read("AAPL", NOW, s)["ok"]
    monkeypatch.setattr(P, "POUNCE_BORROW_MAX_AGE_MIN", None)
    assert SH.borrow_max_age_min() == BR.BR_STALE_MIN == 60


def test_absent_is_not_zero():
    s = snaps("AKAN")
    r = SH.read("AKAN", NOW, s)
    assert kind(r) == "not_in_borrow_file" and "absent is not zero" in r["refusal"]["why"]
    zero = dict(GOLD_BORROW["payload"]["items"]["AAPL"], available=0, available_floor=False, fee_pct=85.0)
    r0 = SH.read("ZERO", NOW, snaps("ZERO", borrow=borrow_payload(items={"ZERO": zero})))
    assert r0["ok"] and r0["borrow"]["available"] == 0
    assert SH.available(r0["borrow"], 1)["refusal"]["kind"] == "not_shortable"


def test_floor_counts_as_n():
    b = SH.read("AABB", NOW, snaps("AABB"))["borrow"]
    assert b["available"] == 10_000_000 and b["available_floor"] is True
    assert SH.available(b, 10_000_000)["ok"]
    r = SH.available(b, 10_000_001)
    assert r["refusal"]["kind"] == "not_shortable" and "at least" in r["refusal"]["why"]


def test_NEGATIVE_available_needs_a_borrow_and_whole_shares():
    assert SH.available(None, 5)["refusal"]["kind"] == "borrow_unknown"
    assert SH.available({"available": None}, 5)["refusal"]["kind"] == "borrow_unknown"
    b = SH.read("AAPL", NOW, snaps())["borrow"]
    for bad in (0, -1, 1.5, True, "3"):
        assert SH.available(b, bad)["refusal"]["kind"] == "not_shortable"


# ═════════════════════════════════════════════ SSR (house golden payload)
def _gold_ssr_snaps(sym):
    s = snaps(sym, borrow=borrow_payload(items=listed_as(sym)))
    s["ssr_payload"] = copy.deepcopy(GOLD_SSR["payload"])
    return s


def test_ssr_unknown_refused():
    for sym in ("ZZCO", "ZZNP", "PXED"):
        assert GOLD_SSR["payload"]["states"][sym] == "unknown"
        assert kind(SH.read(sym, NOW, _gold_ssr_snaps(sym))) == "ssr_unknown"


def test_ssr_off_with_an_official_list_passes():
    assert GOLD_SSR["payload"]["states"]["AAPL"] == "off"
    assert SH.read("AAPL", NOW, _gold_ssr_snaps("AAPL"))["ok"]


def test_computed_only_ssr_tag_counts_as_on():
    assert GOLD_SSR["payload"]["items"]["AKAN"]["source"] == "computed"
    assert kind(SH.read("AKAN", NOW, _gold_ssr_snaps("AKAN"))) == "ssr_on"
    assert GOLD_SSR["payload"]["items"]["GIPR"]["source"] == "official"
    assert kind(SH.read("GIPR", NOW, _gold_ssr_snaps("GIPR"))) == "ssr_on"
    s = _gold_ssr_snaps("AKAN")
    s["ssr_payload"]["states"]["AKAN"] = "off"
    assert kind(SH.read("AKAN", NOW, s)) == "ssr_on"


def test_ssr_inferred():
    pc = D("10.00")
    assert SH.SSR_TRIGGER_DROP_PCT == SSR.SSR_TRIGGER_DROP_PCT == 10
    assert SH.ssr_inferred(pc, pc * D("0.90"), pc) is True
    assert SH.ssr_inferred(pc, pc * D("0.95"), pc * D("0.8999")) is True
    assert SH.ssr_inferred(pc, pc * D("0.9001"), pc * D("0.9001")) is False
    assert SH.ssr_inferred(None, pc, pc) is True
    assert SH.ssr_inferred(pc, None, pc) is True and SH.ssr_inferred(pc, pc, None) is True
    assert SH.ssr_inferred(D("0"), pc, pc) is True
    assert SH.ssr_inferred(10.0, 9.0001, 9.5) is False and SH.ssr_inferred(10.0, 9.0, 9.5) is True


# ═════════════════════════════════════════════ read → size → available [C9]
def test_read_size_available_order(monkeypatch):
    assert list(inspect.signature(SH.read).parameters) == ["symbol", "now", "snaps"]
    assert list(inspect.signature(SH.available).parameters) == ["borrow", "qty"]
    calls = []
    real_read, real_avail = SH.read, SH.available
    monkeypatch.setattr(SH, "read", lambda *a: calls.append("read") or real_read(*a))
    monkeypatch.setattr(SH, "available", lambda b, q: calls.append(("available", q)) or real_avail(b, q))
    inputs = {"strategy": "LUK_SHORT", "side": "short", "trigger": D("20.10"), "stop": D("20.504"),
              "min_entry": D("20.003"), "session": "2026-11-23"}
    quote = {"bid": D("20.00"), "ask": D("20.01"), "bid_size": 100, "ask_size": 100, "quote_t": NOW,
             "source": "t", "basis": "live_nbbo"}
    vs = {"positions": [], "working_orders": [], "buying_power": D("50000")}
    assert Z.size(inputs, quote, vs, {})["refusal"]["kind"] == "cost_unknown"
    r = SH.read("AAPL", NOW, snaps())
    s = Z.size(inputs, quote, vs, {}, borrow=r["borrow"])
    calls.append("size")
    qty = s["legs"][0]["qty"]
    a = SH.available(r["borrow"], qty)
    assert a["ok"] and calls == ["read", "size", ("available", qty)]
    thin = dict(r["borrow"], available=qty - 1, available_floor=False)
    before = copy.deepcopy(s["legs"])
    a2 = SH.available(thin, qty)
    assert a2["refusal"]["kind"] == "not_shortable" and s["legs"] == before


def test_the_fee_enters_the_cost_and_so_the_size():
    inputs = {"strategy": "LUK_SHORT", "side": "short", "trigger": D("20.10"), "stop": D("20.504"),
              "min_entry": D("20.003"), "session": "2026-11-23"}
    quote = {"bid": D("20.00"), "ask": D("20.01"), "bid_size": 100, "ask_size": 100, "quote_t": NOW}
    vs = {"positions": [], "working_orders": [], "buying_power": D("50000")}
    cheap = Z.size(inputs, quote, vs, {}, borrow=SH.read("AAPL", NOW, snaps())["borrow"])
    dear = Z.size(inputs, quote, vs, {}, borrow=SH.read("RZAI", NOW, snaps("RZAI"))["borrow"])
    assert dear["cost_ps"] > cheap["cost_ps"] and dear["legs"][0]["qty"] < cheap["legs"][0]["qty"]
    assert dear["cost_parts"]["borrow_days"] == cheap["cost_parts"]["borrow_days"] > 0


# ═════════════════════════════════════════════ the one read: kick=False, Mongo only
def test_snapshots_read_with_kick_false(monkeypatch):
    seen = []

    def rec(name, ret):
        def f(*a, **k):
            seen.append((name, a, k))
            return ret
        return f
    monkeypatch.setattr(BR, "payload", rec("borrow", {"kind": BR.KIND}))
    monkeypatch.setattr(RS, "payload", rec("sho", {"kind": RS.KIND}))
    monkeypatch.setattr(SSR, "payload", rec("ssr", {"kind": SSR.KIND}))
    db = object()
    s = SH.snapshots(["aapl", "AKAN"], NOW, db)
    assert set(s) == set(SH.SNAP_KEYS) and s["read_at"] == NOW
    assert [n for n, _a, _k in seen] == ["borrow", "sho", "ssr"]
    for _n, a, k in seen:
        assert a == () and k["kick"] is False and k["db"] is db and k["now"] == NOW
    assert seen[0][2]["symbols"] == ["AAPL", "AKAN"] and seen[1][2]["check"] == ["AAPL", "AKAN"]


def test_NEGATIVE_a_raising_house_read_reads_unknown(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("synthetic")
    for mod in (BR, RS, SSR):
        monkeypatch.setattr(mod, "payload", boom)
    s = SH.snapshots(["AAPL"], NOW, None)
    assert s["borrow_payload"] is None and s["sho_payload"] is None and s["ssr_payload"] is None
    assert kind(SH.read("AAPL", NOW, s)) == "borrow_unknown"
    with pytest.raises(ValueError):
        SH.snapshots(["AAPL"], NOW.replace(tzinfo=None), None)


def test_NEGATIVE_shortability_source_never_starts_a_worker():
    src = (BACKEND / "trading" / "pounce" / "shortability.py").read_text()
    assert "kick_refresh" not in src and "_fetch" not in src and "reg_sho_runs" not in src
    assert "backfill_history" not in src and "kick=True" not in src
    assert src.count("payload(") == src.count("payload(kick=False")


# ═════════════════════════════════════════════ [C4] the house pins: exactly one reader; a planted second trips them
PIN_FILES = ("crontab", "trading/pounce/shortability.py", "chart_maps/gajjala/high_si.py",
             "chart_maps/gajjala/high_si_cross.py", "chart_maps/gajjala/si_ssr_names.py", "chart_maps/gajjala/si_track.py")


def _tree(tmp_path, planted=None):
    for rel in PIN_FILES:
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BACKEND / rel, dst)
    (tmp_path / "push").mkdir(exist_ok=True)
    if planted is not None:
        (tmp_path / "trading" / "pounce" / "sizing.py").write_text(planted)
    return tmp_path


def _pins():
    from tests import test_ibkr_borrow_2026_11_22 as T1
    from tests import test_reg_sho_closeout_day_2026_11_24 as T2
    from tests import test_reg_sho_threshold_2026_11_22 as T3
    return ((T1, T1.test_NEGATIVE_display_only_nothing_in_the_trading_paths_reads_it),
            (T2, T2.test_NEGATIVE_display_only_nothing_in_the_trading_paths_reads_it),
            (T3, T3.test_NEGATIVE_display_only_nothing_in_the_trading_paths_reads_it))


def test_house_pins_pass_with_shortability_as_the_one_reader(tmp_path, monkeypatch):
    root = _tree(tmp_path)
    for mod, fn in _pins():
        monkeypatch.setattr(mod, "BACKEND", root)
        fn()


@pytest.mark.parametrize("planted, trips", [
    ("from short_interest import borrow as BR\n", (0,)),
    ("x = 'ibkr_borrow'\n", (0,)),
    ("from short_interest import reg_sho as RS\nRS.payload(kick=False)\n", (1, 2)),
])
def test_NEGATIVE_a_planted_second_reader_trips_the_house_pins(tmp_path, monkeypatch, planted, trips):
    root = _tree(tmp_path, planted)
    for i, (mod, fn) in enumerate(_pins()):
        monkeypatch.setattr(mod, "BACKEND", root)
        if i in trips:
            with pytest.raises(AssertionError):
                fn()
        else:
            fn()


def test_NEGATIVE_a_kicking_shortability_trips_the_house_pins(tmp_path, monkeypatch):
    root = _tree(tmp_path)
    p = root / "trading" / "pounce" / "shortability.py"
    p.write_text(p.read_text() + "\n_x = BR.kick_refresh\n")
    for mod, fn in _pins()[:2]:
        monkeypatch.setattr(mod, "BACKEND", root)
        with pytest.raises(AssertionError):
            fn()


def test_house_words_amended_not_hidden():
    for rel in ("short_interest/borrow.py", "short_interest/ssr.py"):
        src = (BACKEND / rel).read_text()
        assert "One reader gates: the isolated Pounce simulator" in src and "Nothing live." in src
        assert "DISPLAY ONLY. Nothing here gates" not in src
    assert "enters no live lane; the isolated Pounce simulator (off) reads it to refuse simulated shorts" in \
        SSR.rules_line()
