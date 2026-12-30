# Every alert opens its chart (2026-12-30)

Ajay, through Dot: *"wants all alerts clickable directly to exact ticker/chart and appropriate timeframe, with 9/21/50 EMA, VWAP,
volume/profile, MACD, ATR9/ADR9, RVOL, existing supply/demand/OB available by default in alert-opened chart (not changing unrelated
chart saved preferences). Please do narrow build/test of deep links and indicator defaults, no new feed or order paths."*

**Display and navigation only. UNMEASURED.** Nothing here rings, gates, ranks, sizes or trades, and no study says any of these lines
helps. The chart is for the account owner only, as ⤢ is.

## The address

`/chart/SYM?k=KIND&to=PAGE`. It opens the shared ⤢ chart on the alert's own frame. Closing it lands on `to`, the page the alert opened
before. `tf=` may be added to ask for a frame. `k` is first on purpose: a login redirect can cut the address at its first `&`, and then
the ticker and the frame still survive; only the way back is lost.

No push payload changed. The worker (`frontend/public/sw.js`, `tapUrl`) builds the address from `kind`, `ticker` and `url`, which every
stock push already carries. It holds no frame table.

## Where the chart is

| surface | main target | chart |
|---|---|---|
| push tap | the chart; closing it opens the page the push opened before | itself |
| /alerts, rows and every entry of a consolidated push | ticker: its SEPA page | ⤢ beside it |
| 🔔 bell, /notifications | title: the chart. Chips: the SEPA page | the title |
| breakout toast | card: the SEPA page | ⤢ in its head, before ✕ |

A title keeps its own page when the push names no single stock, when it is an Auto-Pilot trade event, and when opening the link is
itself the acknowledgement (`?ack=`). Anyone but the owner sees no ⤢ and every link as it was.

## The frame

One table, `ALERT_FRAME` in `frontend/src/lib/alertChart.ts`. First match wins: `tf=` in the address, `tf=` in the alert's own url, the
Horizontal Fade sub (15 minutes; 5 on the retired 1-minute page), the kind's row, then Daily with a sentence that says why. On /alerts
the ⤢ of a push's own ticker reads the push's url, so it opens the frame the push tap opens.

| frame | alerts |
|---|---|
| 5-minute | Gajjala A+, potentials, dried volume, the High SI cross, the audited A+ rows, Luk setups, the scalp tape |
| 1-minute | the 1-minute Gajjala page, the opening-range setups |
| Daily | Pankaj zones, holdings, supply / demand, key levels, stage and breakout alerts, the daily setups |
| Daily, and it says so | price, promo, tape, medical, federal, overnight: these are not read off one chart frame |

A new alert kind must be added to that table; a test fails until it is.

## What is on from the start

EMA 9 / 21 / 50, VWAP, volume, MACD 12 / 26 / 9, 📊 volume profile, supply / demand zones and 🔑 levels, ATR9 / ADR9, and one line of
relative volume. They are held in memory for that one open (`hooks/useAlertChart.ts`): his saved choices of these lines are
not read and not written, and the next normal ⤢ shows his own list. A line he draws and the 📖 heat tick still save, as on every ⤢.

Relative volume is the last COMPLETED session, never today's live volume. It rides the daily read ⤢ already makes
(`&rvol=1&live=0`) and is worked out by the growth board's own engine (`rvol_obs`). When one of its two sessions was a half day, the
line says so. No new request, stream or timer.

## Limits

- **No order blocks.** ⤢ does not draw them and this build does not add them.
- **Minute bars are one stored session.** Tapped the same evening, the alert's bar is on the chart. From the next pre-market the frame
  shows the new session, so an old alert's bar is gone. The head prints the as-of time.
- **An A+ on the Fade opens on 5m**, not 15m, and nothing on the chart says so: the A+ push's url is the 👀 Watch and names no setup.
- **Two clicks inside the chart still save**, as on every ⤢: a line he draws on it, and the 📖 heat tick.
- Early in the day there are few bars: MACD needs 26 and its signal line 34. The chart says so.
- VWAP restarts each day, so Daily has none. Many names have no stored 1-minute bars or volume profile; the chart says that too.
- **The phone tap is unproven until a real push is tapped.** The worker's address is tested in code only, and no test push was sent.
  Each device picks up the new worker after the app has been opened once.
- **Rollback:** an older frontend has no `/chart` route. A phone still on the new worker then lands on the default page when a push is
  tapped, until its browser refreshes the worker. Read from the code, not reproduced.
- **The relative volume line needs api + frontend.** With the older api there is no line and nothing else changes.
- Pushes from the setups and Kell scans carry no ticker, so they keep their list page. The Mac app opens the page it always opened.

## Rebuild

Frontend alone gives everything except the relative volume line. With that line: api and frontend together. The cron container is not
part of this change.

## HIS CALL

1. A push tap opens the chart. The other choice is the alert's own page: one line, `ALERT_TAP_OPENS`.
2. Alerts with no chart frame open Daily. The other choice is 5-minute.
3. Auto-Pilot pushes keep opening /trading.
4. Live minute bars instead of stored ones (`EXPAND_READS`): new price reads on every open.
5. Order blocks on ⤢: a new overlay.

Pinned by `frontend/scripts/contracts.mjs` ("🔔 every alert opens its chart (2026-12-30)").
