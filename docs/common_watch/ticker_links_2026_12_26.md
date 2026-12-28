# 🔗 Every ticker opens its SEPA page (2026-12-26)

Ajay: "Whenever I see a ticker I need it to go to our details or ticker on SEPA please IN all these tabs."

**Page links only.** No chart, frame, rule, gate, list, alert, order or backend change. No edge is claimed.

## The rule
- The ticker's own text is the link to `/sepa/SYM`. It looks as it did, with an underline on hover and keyboard focus.
- What a tap on it did before is a separate small control next to it: "show card", "card", "chart" or "show". Its label for
  screen readers names the ticker.
- Back returns to the same tab and sub-view. The link carries `from` and `from_q`, so a new browser tab knows it too.
- Only a ticker links. `^VIX`, `SPX`, an option, `QQQ·50`, a blank or a group name stays text. A served address is used only
  if it is a path inside the app.

## The parts
| Part | Job |
|---|---|
| `lib/tickerSymbol.ts` | which strings are a ticker the page can open |
| `components/SymbolLink.tsx` | `SymbolLink` (one symbol), `SymbolText` (a symbol inside a served line), `ServedLink` (a served `/sepa/` address plus the way back), `SymbolGo` (the small control), `SymbolFromLabel` (the page's name for a shared chart) |
| `components/TickerLink.tsx` | the one link engine, as before |
| `lib/navSource.ts` | two new ways back: `sepa-short-term` and `sepa-antonacci`. Never a plain `/sepa`: it would claim every ticker page |

## Coverage
"Sweep" = `pages/TickerLinksAllTabs_2026_12_26.test.tsx`: the real page with its fixture, every fold open, no bare ticker, no
control inside another, there and back both ways. "Browser" = headless Chromium with mocked data at 1440 px and 430 px: click
or tap, Enter, Cmd click, middle click, Back, Back from a new tab. "Own" = the package test that clicks that exact place.

| Tab | Place | Before | Now | Tested |
|---|---|---|---|---|
| Watch List, Intraday and Swing | top strip | whole slot went to the card | ticker: SEPA. "show card": the card | own, sweep, browser |
| | top pick, section open or closed | opened or closed the section | SEPA; the header still opens and closes | own, sweep |
| | card header, history | nothing | SEPA | own, sweep |
| | row, and rows in folds | swing row opened its chart | ticker: SEPA. The rest, "chart": the chart | own, sweep |
| | chart captions, Luk chart head | nothing | SEPA, "Back to Watch List" | sweep |
| Gajjala | A+ line, recap, day 2, track rows, potentials | went to the card | ticker: SEPA. The rest of the line: the card | own, sweep, browser |
| | potential strip | jumped to the tile | ticker: SEPA. The rest: the tile | own, sweep |
| | card head, full screen, name chips | nothing, or scrolled | ticker: SEPA. "show": scrolls | own, sweep |
| | runners, phone minis, run chart title | opened the run chart | ticker: SEPA. "chart" or the gain: the run chart | own, sweep |
| | track record, watch line | went to the card | ticker: SEPA. "card": the card | own, sweep |
| | High SI, diverging, divergence, SSR, SI track, SI audit, POC | SEPA, no way back in a new tab | SEPA with the way back | own (parts, not the whole page) |
| | "best SYM" in the day line, broker list | nothing | SEPA | sweep, own |
| GG Watch | tile head, waiting line, Rules panel title | nothing, or scrolled | SEPA | own, sweep, browser |
| | name chips (also on Gajjala and Stock Fessor) | scrolled | ticker: SEPA. "show": scrolls. ×: removes (GG Watch only). Taller block on a phone, see "Not covered" | own, sweep, browser, height measured |
| | new and evening strips | went to the tile or card | ticker: SEPA. The rest: as before | own, sweep |
| | runner roster, its record table, not seated | opened the run chart, or nothing | ticker: SEPA. "chart": the run chart | own, sweep |
| Luk | cards, scans, QQQ / IWM lines, record | mixed | SEPA with the way back | own, sweep, browser |
| Stock Fessor | cards, quiet rows, record | mixed | SEPA | own, sweep, browser |
| BNF | table; names not read | SEPA; nothing | SEPA | own, sweep, browser |
| SEPA Short Term | rows, pools, Broken Trend; chart caption | SEPA, a new tab came back to the strict list; nothing | SEPA, back to this view | own, sweep, browser |
| Antonacci | Top 10, cards, A to Z | SEPA, but Back went to SEPA Short Term | Back goes to Antonacci | own, sweep, browser |
| | funds and industries | whole line opened the chart | ticker: SEPA. The name, "chart": the chart | own, sweep |
| | chart captions, fund names in a card, not-ranked lists | nothing | SEPA | own, sweep |
| Dual Momentum | tiles; next in line | SEPA; a new tab came back to `/sepa` | SEPA with the way back | own, sweep, browser |
| Chart Patterns | cards, "no pattern" chips, match cards | chips and match cards could not open a new tab | real links | own, sweep, browser |
| High Beta, Price and Sales | table, tiles | SEPA | unchanged; Back keeps the view and the sort | own, sweep, browser |

## Fixed while joining the parts
- The evening strip on GG Watch was cut to a sliver on a phone (an older style rule), so its names could not be seen.
- A name chip on a phone had its own padding on top of the 40 px link, so it was 47 px high. The padding is gone there: 42 px.
- Names that left a button lost the phone's 14 px size. They have it again.
- `TickerCell`, also used on other pages, no longer links a string that is not a ticker.

## Follow-up (2026-12-28)
- On a phone a Watch List ticker is now at least 40 px wide as well as 40 px tall. `F` was 9 px wide. The rule is for the
  Watch List only: on other tabs it would push the words after a ticker (Antonacci and BNF lines, by 5 to 19 px).
- A ticker opened from the Watch List in a new tab now reads "Back to Watch List". Every other tab keeps its name.
- Tests: `components/CommonWatchLinks_2026_12_28.test.tsx` (blocked cards, nothing nested, keyboard).

## Not covered
- A ticker inside a served sentence on a card, such as a fund in the "⋯" list or "no bars stored for SYM", is text.
- Names inside served sentences with no symbol field stay text: loss lines, the graveyard, skipped names, Luk's market note,
  one SEPA Short Term rule note.
- The TV-style chart prints the symbol in its own price readout. It is part of the chart and does not link.
- A Dual Momentum next-in-line row served with no address stays text; an older test pins that.
- Dual Momentum and High Beta tiles are still one big link with buttons inside. That was so before, on about 17 boards.
- In the track record table the "card" control is 18 px high on a phone, to keep the rows dense. The symbols in the A+ line,
  recap, potentials list and dense tables are also under 40 px.
- **The name chips above the charts take more room on a phone.** The "show" control makes each chip wider, so three fit in
  a row instead of four, and a chip is 42 px high (it was 38). Measured in headless Chromium at 430 px:

  | Names | Before the links | Now |
  |---|---|---|
  | 4 (GG Watch, Gajjala, Stock Fessor) | 38 px | 89 px (two rows) |
  | 18 (GG Watch) | 209 px | 323 px |
  | 60 (GG Watch) | 637 px | 978 px |

  A wide screen is unchanged. Keeping or dropping "show" on a phone is Ajay's call.
- After Back, SEPA Short Term and Antonacci open at the top with their folds closed.
- Opening a ticker that the last scan does not hold makes the server read it and add it to the saved scan. That is how the
  page worked before; more links make it more frequent.

## Tests
`lib/tickerSymbol.test.ts`, `components/SymbolLink.test.tsx`, `CommonWatchTaps.test.tsx`, `CommonWatchTickers_2026_12_26.test.tsx`,
`GgTickerLinks_2026_12_26.test.tsx`, `SwingTickers_2026_12_26.test.tsx`, `pages/TickerLinksAllTabs_2026_12_26.test.tsx` with
`test/tickerTabsWorld.ts`. Contract: "🔗 every ticker opens its SEPA page (2026-12-26)" in `frontend/scripts/contracts.mjs`.
