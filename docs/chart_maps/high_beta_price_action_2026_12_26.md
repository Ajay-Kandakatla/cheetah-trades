# High Beta: strong and weak price action (watch only, off by default)

2026-12-26. Ajay asked for strong and weak price action from the existing High
Beta list, strongest first.

**Status: off.** `PRICE_ACTION_ON = False` in
`backend/chart_maps/high_beta_price_action.py`, read per call. While it is off
nothing is computed, the payload has no `price_action` key, the rules panel does
not mention it, the page has no extra buttons, and `?hb_view=strong` or
`?hb_view=weak` draws Price. Turning it on is Ajay's call; the commit that does
it also rewords the new-feature entry.

**No validated entry or short edge.** The only study so far is survivors-only
(names that left the lists or were delisted are missing) and is being redone on
the app's own cache by Dot. No result from it is quoted here.

## The rule

Both the stock and SPY need 100 consecutive completed sessions of daily bars.
EMA20 and EMA50 start at the first of those closes.

- **Strong:** the 5- and 21-session returns both beat SPY, the close is above the
  highest high of the prior five sessions, and close > EMA20 > EMA50.
- **Weak:** the strict reverse, with the lowest low of the prior five sessions.
- **Mixed:** complete data, neither rule met.
- **Unknown:** the data could not be read (see below).

Order: 21-session return minus SPY's, then 5-session, then symbol; strongest
first for Strong, weakest first for Weak. Nothing is rounded before the rule or
the order. Up to 20 names per side, with the full counts beside them. Every High
Beta name is classified, before the red-only view, the boxes, the liquidity floor
and the chart limit.

## The calendar and freshness

Only completed exchange sessions count, on the app's own market calendar
(holidays and half days included). The signal day (`high_beta_tab.signal_day`):

- market open or after hours: the market day before the session, never the bar
  still being built;
- closed (overnight, premarket, weekend, holiday): the last session itself.

The views hide only when the block's session is not the signal day expected at
the moment of the request, for example right after the evening roll while the
new read is still running. **Memo age never hides them:** a memo that is
refreshing or past its age limit still describes the same completed bars, so it
stays on screen with its date. The server decides this
(`high_beta_price_action.served`); the page only draws the state it is sent.

The closed read never reuses the read taken while the day's bar was developing.
If SPY's cached bars do not reach the signal day, both views say so and list no
name. A single stock whose bars do not reach it is counted as unknown.

## What is unknown

- Borrow, locate, short-sale restriction, spreads and slippage: not read.
- 5-minute and 60-minute action: not read. Sector relative strength: not read.
- Final prints and split history are not checked independently. A jump of 2x or
  more between a close and the next open is held out as unknown.
- Missing, duplicate or invalid daily bars are held out as unknown.
- β uses bars before the session, so its date can differ from the signal day;
  the page prints both.

The last-full-week move and the EMA20 wording are context only.

## Scope

Display only. No new endpoint, provider call, write, schedule, alert or order,
and no change to Gajjala, Luk or Watch List. Phone: the symbol column stays put
while the table scrolls sideways, and a button names the columns off screen.
Tickers open the stock's own page.

Tests: `backend/tests/test_high_beta_price_action.py`,
`frontend/src/components/HighBetaPriceAction.test.tsx`. Their rows are invented.
