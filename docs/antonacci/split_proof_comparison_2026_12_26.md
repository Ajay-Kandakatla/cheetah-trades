# Split proof: the same build without and with the file (2026-12-26)

**In one line:** with the file, every one of the 2,107 names goes from "splits not known" to an answer, nobody becomes
Ready, and the file stops proving anything at the close of Monday 2026-12-28.

Read only. Nothing is mounted live, no switch changed, no new vendor read. Research, not a live result.

- **A** = no file, as the live app runs. **B** = the approved file. Same clock (2026-12-26 12:00 ET), same stored bars, same
  stored split records, same scan, same SEPA Short Term build.
- Last session 2026-12-24. Code: commit `3e3cfa00`; run again on this PR's working tree with the same counts (one
  difference, the badge, below).
- The numbers come from `backend/scripts/split_proof_compare.py`. This page holds counts and our own tickers only: no vendor
  row, no ratio, no split date by name.

## 1. The file

| Check | Result |
|---|---|
| Content hash | `ea2419476b6cdd325b4ea4156a85d416868e6085082a077f32778628b18f0f3e` |
| File hash | `3886740fcf56a48cf2e429cbe3ed6723bedf38434b9b335bfe710927cdd9910d` |
| Rebuilt from its own raw pages | same, byte for byte |
| Rows, names | 1,960 rows, 1,633 names, 2 pages |
| Days it proves | 2025-12-16 to 2026-12-24 |

## 2. What changes

| Surface | Names | Unknown to clear | Unknown to "every day read, but the bars jump" | Blocked before and after | Newly passes |
|---|---|---|---|---|---|
| Dual Momentum v2, page names | 2,107 | 2,078 | 25 | 4 | 0 picks, 0 research names |
| Dual Momentum v2, MCP names | 2,105 | 2,076 | 25 | 4 | 0 picks, 0 research names |
| Antonacci stocks, every one judged | 750 | 735 | 14 | 1 | 13 pass the eligibility check |
| Antonacci board as it is built | 0 judged | 0 | 0 | 0 | 0 gates, 0 cards |
| Top 10 pool (stocks whose bars are read) | 190 | 184 proven | 6 stay not proven | - | see below |
| SEPA Short Term | 977 names, 1,622 rows | - | - | - | nothing: it never reads the file |

- Clear to unknown: **0**. Clear to blocked by a split now known: **0**. (A has no clear name at all, so neither could
  happen there. Unknown to blocked was also 0.)
- Without the file, 1,430 names are unknown because only an old record is stored, 677 because nothing is stored.
- **The 13** that pass the Antonacci eligibility check: AJG, BAX, BBIO, ELVN, EW, EXEL, FTRE, HALO, LIVN, SIGI, STE, TFX,
  ZBH. None reaches the board: no industry passes its own gate today (the board judged 0 of the 750), and the bill is not
  loaded. The other 711 wait for a deal check; 26 stay blocked.
- **Dual Momentum v2:** 1,774 names move from blocked to unknown. They wait only for the Treasury bill (and most for a deal
  check). 333 of the page's names stay blocked for other reasons.

### Top 10

- The list is the same ten names in the same order. **No tag in the ten changes.**
- Of all 17 names that pass, one tag changes: CUZ, "Watch only" to "Almost".
- Setups done: 9 before, 9 after. Almost: 8 before, 8 after. The file changes no setup, only whether splits are proven.

## 3. Is anybody Ready?

**No.** Dual Momentum picks 0, Antonacci cards 0, Top 10 "Ready" 0, on both sides.

One caution. The house market state lives in the live app's memory, so this run reads it as "not known", and that alone
holds a Ready tag. So the lists were asked again as if the house read said each state:

| House market | Side | Commit `3e3cfa00` | This PR (new badge) |
|---|---|---|---|
| in correction | A and B | 0 Ready | 0 Ready |
| not in correction | A | 0 Ready | 0 Ready |
| not in correction | B | **4 Ready: CURB, EXEL, EXR, SMA** | **0 Ready**: the four read "Setup ready — watch only" |

So on the older code, the file plus a better market would have shown four names as Ready with no Treasury bill and no
fund holdings. The badge change in this PR closes that. **Do not mount the file on code without it.**

## 4. False positives, both ways

**A said nothing about a split, and there was one**
- 56 names have a split inside their 12 judged months. A knew of 15.
- 43 names have at least one split day only the file knows. **42 were checked:** in none of them do our stored bars show an
  unadjusted price on that day. **1 (SHAZ) cannot be checked:** there is no stored bar that day.
- 3 of the 43 (AGL, BOIL, SHAZ) show a jump on **another** day, 37 days or more from the split only the file knows.
- SEPA Short Term lists 9 of the 43 (APTV, BDX, BKNG, CRWD, FDX, MNST, POWL, REZI, SHAZ). It reads only the old stored
  rows, so it does not know of those splits. No price harm found.

**B says every day was read, and the bars still jump**
- 25 names moved in one day by more than `split_flag_up_ratio` or less than `split_flag_down_ratio` (SEPA Short Term's own
  two numbers, `SST-STATE`) with no split on file for that day. The script counts them a second time from the closes: same 25.
- They look like real news moves (many are biotech). But the file covers **splits only**: a spin-off is not in it. CTVA is
  one of the 4 blocked names for that kind of cliff.
- **The surfaces treat them differently.** The Top 10 holds them (ERAS, KOD, LQDA, MRNA, REPL, SLS stay "splits not
  proven"). Dual Momentum v2 and the Antonacci check only add the words "possible split" and do **not** block: 22 of the 25
  are held there by the bill or the deal check alone. HIS CALL 1.

**Blocked, and probably wrongly**
- 3 of the 4 blocked names (CBSH, FER, SCCO) had very small stock dividends. The rule asks "is this day's move nearer to
  the split than to no move at all"; for a tiny split an ordinary red day passes that test. It errs on the safe side and is
  the same with or without the file. Nothing was changed. HIS CALL 2.

## 5. Six names or seven?

Both counts are right. They are two different lists with no name in common:

| List | Names | Name-days | What it is |
|---|---|---|---|
| Two ratios | **6** | 8 | the file itself gives one name two different ratios on one day |
| Not listed | **7** | 7 | our stored by-day records hold a split that the file does not list |

- The message's "six conflicting tickers" is the first list. The earlier note's seven is the second.
- **None of the 13 is in the 2,107-name universe.**
- **All 13 read unknown** ("the splits on file do not agree"), for the 12 judged months and for every day the file proves.
- **Changed on 2026-12-26** (the words: "six conflicting tickers must fail closed"). One of the six has its only conflict
  on 2025-12-16, the first day of the file, about a week before the 12 judged months start. It used to read covered. Now a
  name with two ratios for one day **in the file** is unknown whatever days are asked about.
- The other list keeps its rule: a stored split the file lacks counts only on a day that is judged.
- Checked on the real file: all six read unknown for the judged year, and no count on this page moved.

## 6. After 12-24

Same data, clock moved to Monday 2026-12-28 17:00 ET (session 12-28):

- **2,107 of 2,107 names: "splits not read since 2026-12-24".** 0 clear, 0 eligible, 0 listed. (4 of them also carry their
  own split block.)
- A fresh old-style record does not help: still unknown.
- So a live mount is worth something only until the first close after 12-24. After that it needs a new approved read, and
  `APPROVED_LTE` in `split_market_read.py` refuses any later day until it is changed.

## 7. His call

1. Should an unexplained one-day jump **block** Dual Momentum v2 and the Antonacci check, as it already holds the Top 10?
2. Small stock dividends that block a name by chance: leave it (safe side), or set a rule? No number is proposed here.
3. Should SEPA Short Term also read the file, so its "possible split" cap knows all the splits?
4. Mounting the file live: only with his word, on code with the new badge, and with a plan for fresh days.

## 8. Run it again

```bash
python scripts/split_proof_compare.py --proof /read/split_market_read.json --read-dir /read --content-sha ea2419476b6cdd325b4ea4156a85d416868e6085082a077f32778628b18f0f3e --file-sha 3886740fcf56a48cf2e429cbe3ed6723bedf38434b9b335bfe710927cdd9910d --now 2026-12-26T12:00:00-05:00 --late 2026-12-28T17:00:00-05:00 --out /out
```

In a throwaway container with `/read` (the research folder) and the app mounted read-only. About 4 minutes. It judges the
file first and stops if a hash or a page is wrong (the two hashes are those of section 1); it refuses to write inside this app or any git tree; it prints counts.
The run made 0 database writes and 0 outside calls (a guard counted them; it answered one index request itself).

Tests: `backend/tests/test_split_proof_compare_2026_12_26.py`.
