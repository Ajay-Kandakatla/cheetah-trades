# What a fund really holds: the evidence (2026-12-26)

Research. Nothing here is live. No fund counts as verified, and `industry_map.json` still says "unverified" on every row.

Asked (relayed for Ajay, 2026-12-26): "verify actual issuer-dated holdings, starting with the ETFs behind the current Top 10
(and BUG/CIBR for cyber), not broad industry labels or guessed membership ... return unknown if incomplete."

## The rule in code

`backend/sepa/antonacci/holdings.py`. No fetch, no write, no clock.

- **One record a fund.** It keeps the fund, the issuer, the link (https, on that issuer's own site), the rows (ticker, name,
  weight in percent) and hashes. Three dates are kept apart: the day the list is for, the day it was published, and when we
  read it. If the issuer does not say when it published, that stays empty.
- **Days are New York days** (2026-12-26). A list published after it was read is refused: two exact times are compared as
  times, a bare day only by the day. A list published on a later day than the day asked about is unknown: it was not out yet.
  Read later than the day asked about is fine: that day is a market session, and lists are read after it.
- **Weights that add up to no number** make the list not usable. One bad file never empties the Top 10.
- **The link must be this fund's.** One issuer runs many funds, so the site alone is not enough. A link that names another
  fund on our list is refused. State Street, First Trust and Global X put the ticker in the link, so there this fund's ticker
  must be in it (in the file's own path; only First Trust puts it after the "?"). iShares and Pacer links need not carry one: a wrong link there is caught only if it names another of our
  funds, so a person must check it.
- **Complete is worked out, never typed in.** The row count must equal the number the issuer states. Every weight must be a
  number at or above zero. No ticker twice. The sum of the weights is shown and does not decide anything.
- **`member(fund, ticker, at)`** answers one of three words:

| Answer | When |
|---|---|
| member | the exact ticker is in a complete list, with its weight |
| not_member | only from a complete list with no line that could be the same stock |
| unknown | no file, a bad file, another fund's file, a list of a later day, a list not published yet on that day, a list that is not complete, a ticker spelled another way (BRK.B and BRK/B, a foreign line), or a line with no ticker |

- A ticker found in a list that is not complete reads "listed (partial record)" and stays unknown.
- A card counts only a verified **member**, and only when the answer is about that row's own fund and stock.
- **Nothing is verified yet.** How old a list may be is Ajay's call. `MAX_AGE_DAYS` is None, so the age is shown and no card
  can count the answer. A page read (not a saved file) never counts either.
- **Where the files go.** In the folder named by the env var `FUND_HOLDINGS_DIR`. Nothing sets it. A folder inside a git tree
  is refused, because this repo is public.

## What was read on 2026-12-26

At most two page reads a fund. No file was downloaded. The pages were read through a tool that summarises them. **That is
weaker than a file:** a small model wrote down the rows. The funds behind the Top 10 of the 2026-12-24 session are XBI, RWR
and INDS.

| Fund | Stocks on our list | Issuer page | List day | Lines seen / stated | Result |
|---|---|---|---|---|---|
| XBI | ELVN, EXEL, HALO, BBIO, FTRE, TNGX | [ssga.com](https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-biotech-etf-xbi) | 12-23 (the count is dated 12-24) | 10 / 158, no tickers | all six unknown; none is in the ten shown |
| RWR | CURB, PECO | [ssga.com](https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-dow-jones-reit-etf-rwr) | 12-23 (the count is dated 12-24) | 10 / 94, no tickers | both unknown; neither is in the ten shown |
| INDS | SMA, EXR | paceretfs.com refused the read (403) | none | none | both unknown |
| BUG | none today | globalxetfs.com refused twice (429, too many requests) | none | none | unknown |
| CIBR | none today | [ftportfolios.com](https://www.ftportfolios.com/Retail/Etf/EtfHoldings.aspx?Ticker=CIBR) | 12-24 | 45 / 45, cash apart | the whole list was on the page; still a page read, so not verified |

So **none of the ten stocks is verified** as held by the fund we tie it to.

**The three CIBR numbers check out:** RBRK 2.91%, NTSK 1.15%, RDWR 0.21%, as of 2026-12-24. The 45 weights add up to 99.67%,
or 100.02% with the dollar cash line.

**Yahoo's cached top five** (`etf_info_cache`) is on file for XBI, RWR, BUG and CIBR, not for INDS. It is not the issuer's, it
has no list day, and it was saved on 12-02 (RWR: 12-23). HALO is in it for XBI. It proves nothing here.

## Proposed read (NOT done, needs Ajay's word)

Five funds, five files, **five requests in all**: one a fund, no retry, no other link followed.

| Fund | Address | Format | Seen on the issuer's page? |
|---|---|---|---|
| XBI | `https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-xbi.xlsx` | xlsx | yes |
| RWR | `https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-rwr.xlsx` | xlsx | yes |
| CIBR | the page above, saved as it is | html | yes, all 45 lines |
| BUG | `https://www.globalxetfs.com/funds/bug?download_full_holdings=true` | not known, likely csv | **no**: a search shows this form for a sister fund (GXDW) |
| INDS | none found | not known | **no**: a person must open the fund's page and copy the link |

- **Kept** outside the repo, in one folder: the raw file as it came, its hash, then the record made from it.
- **Checked** by `holdings.validate`, then the row count by hand against the issuer's page.
- **Three things to settle first.** No reader for these formats exists yet. The count must be for the same day as the list
  (State Street's page dates them one day apart). Cash lines must be left out when the issuer's count leaves them out (First
  Trust's does).
- XSD, IYZ, MLPX, XPH and REZ also have groups on the list but no stock in today's ten, so they are not asked for.

## Cyber coverage (report only, nothing changed)

Our cybersecurity theme has 13 names. Twelve of them are in CIBR's list. SAIL is not.

CIBR has 33 names our theme does not. Many are broad companies (Cisco, Broadcom, IBM) or trade abroad. Our theme is a pure
security list by choice, so most of the gap is expected. BUG's list was not readable; of the five names Yahoo shows for it,
QLYS is the one our theme lacks.

**RDWR (Radware):**
- **Not in our theme list,** and not named in the scan universe code (`sepa/universe.py`).
- **Not in the scan.** The 2026-12-24 scan has no row for it and no failure for it: it was never asked. It is in the two wide
  stored lists (Nasdaq-listed, Massive) but in none of the stored index lists (S&P, Russell, Nasdaq 100).
- **Bars are on file but old:** 501 closed days, the last one 2026-12-22, two sessions behind.
- **The volume floor is not what blocks it,** but it is close: about $20.5M a day against the $20M floor, on those older bars.

CHKP is in the same place: bars on file, not in the scan. Adding either name to the theme or the scan is Ajay's call.

Tests: `backend/tests/test_antonacci_holdings_2026_12_26.py` (synthetic lists only).
