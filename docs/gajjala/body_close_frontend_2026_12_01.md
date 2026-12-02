# 🕯 Body-close trigger — frontend (2026-12-01)

Ajay 2026-12-01: "For triggers Ineed the candle body to go over not the wick" · "Sure lets do it".

**No component changed.** The board composes none of the body-close words: the backend serves every one of them
(`tab.plan_text`, `tab.state_label`, the chart line label, `tab.count_legend`, and `ledger.rule_text` with the
`track_mix` count), and the board prints them verbatim in the places where it printed the wick words. This package
only adds tests: `frontend/src/components/GajjalaBoard.body_close_2026_12_01.test.tsx` (12 tests). The served
values in it are the spec §3.9 sentences. The prices in it are test data.

| # | What is pinned | Where it prints |
|---|---|---|
| 1 | The served `plan_text` "Entry on a close above 1.98 · stop 1.85 · risk 6.6%" prints verbatim. **N:** "Entry above" is not in the DOM and not in the code of `GajjalaBoard.tsx` or `lib/gajjala.ts` (comments stripped). A read with no `plan_text` gets no plan line. | `gg-plan` on the card |
| 2 | The served line `{label: "BUY close > 1.98", tone: "buy", text: "1.98"}` reaches PatternChart unchanged. The PLAN row is still named **Entry** (rows are named by tone) and prints 1.98. **N:** the label never names a PLAN row and never prints in the PLAN rung. It is drawn verbatim only as the chart's gutter word. | PatternChart `.cm-rung-plan` / SVG |
| 3 | The A+ pill prints the served body-close state label verbatim, with class `gg-state-aplus`. | `gg-state` |
| 4 | The A+ and forming legend rows print verbatim inside the closed `gg-counts-legend` `<details>`. Each sentence appears once as text; the count span carries it as a title only. | counts-legend fold |
| 5 | A 🏁 `rule_text` that carries the body-close sentence plus `track_mix` (or `track_mix_none`) renders inside the closed `gg-tr-rule` `<details>`. Every element whose own text holds either sentence is inside a fold. **N:** on the owner's landing, only the action row (🔄 · 🧾 · ⓘ) shows above the sub strip. | 🏁 ⓘ fold |
| 6 | **N:** a read that carries the unknown keys `break_on` / `break_close` renders byte-for-byte the same as the same read without them. The board code reads neither key. | whole card / board |

Run: `cd frontend && rtk proxy npx vitest run src/components/GajjalaBoard.body_close_2026_12_01.test.tsx`, and
`rtk proxy npx tsc --noEmit -p tsconfig.json`.

UNMEASURED: these tests check that the served words print. They say nothing about whether the rule makes money.
