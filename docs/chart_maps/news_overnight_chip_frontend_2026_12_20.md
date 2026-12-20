# 📰 Overnight-news chip — front end (2026-12-20)

Ajay 2026-12-20: "During our scan for all stocks use this new results to have a bullish or bearish sentiment and also maintaing a track record... of if the reaction is actual winrate"

GG tag 🟡 display only. The chip gates, sorts, filters, pushes and trades nothing. UNMEASURED: it is a label, not a forecast. Backend side: `docs/chart_maps/news_overnight_chip_2026_12_20.md`. Spec: news_track §3.4, WP `fe-chip`.

## Where it mounts

| Surface | How it gets the block | Line |
|---|---|---|
| Chart Maps tiles (`GET /chart-maps`, every tab's tile grid) | **Prop-fed**: `tile.news_overnight`, added by the backend route on a COPY of the tile, for the view's reader only | `PatternChart.tsx`, inside `cm-tile-ident`, right after `<ShortInterestChip …/>`: `<NewsOvernightChip block={tile.news_overnight} />` |
| SEPA cards (`/sepa`) | **Symbol-fed**: one shared read of `GET /chart-maps/news/overnight/chips` (`by_symbol`) | `SepaCandidateCard.tsx`, on the always-visible symbol line, right after `<PromoOriginChip …/>`: `<NewsOvernightSymbolChip symbol={row.symbol} />` |

`CmTile` gains one field, `news_overnight?: unknown` (`lib/chartMaps.ts`), parsed by `lib/newsOvernightChip.parseNocChip`.

## What it prints

The SERVED `text` on the face (`📰 🟢 bullish · n 1 · UNMEASURED`, `📰 🔴 bearish · …`, `📰 no read · …`) and the SERVED five-line `title` in the hover (session and its news window, the headline counts and score, the badge line, the track-record line when there is one, "Display only"). Both are printed verbatim. The front end types no word, number or threshold. The badge word sits on the face because a phone has no hover.

Look: the house chip class (`cm-badge` on tiles, `sepa-tag` on cards) plus `-muted`, `noc-chip` and `noc-chip--<side>`. The body is neutral. The only difference between sides is a 1px left rule in the Overnight view's own bull / bear colours, and a no-read chip is dimmed (`styles/newsOvernightChip.css`).

**2026-12-21 — the `From:` line.** The served tooltip gains one line after the headline count, e.g.
`From: news feed 1 · StockTwits-linked 2` (which feed the name's headlines came from). The face is unchanged. A chip
with ANY StockTwits-linked headline keeps the word UNMEASURED on its face, even after the news feed gets a verdict
(the server decides; backend doc, "two feeds"). The front end changes nothing: `NewsOvernightChip.tsx`,
`lib/newsOvernightChip.ts` and `hooks/useNewsOvernightChips.ts` still print the served `text` and `title` verbatim.

Judgement call: the spec's `.noc-chip { font: inherit }` is built as `font-family: inherit`. The `font` shorthand would also reset the house chip's `font-size` and `font-weight`, so the chip would print larger than the 🩳 / 🚀 chips beside it.

## Why a `<button>`, never a link

The Chart Maps tile root is ONE router `<Link>`, and under `onOpenView` it is a `role="button"` div. The SEPA card is a click target (`onSelect`). A nested anchor is invalid HTML and would swallow the tap. So the chip is a `<button type="button">`. Its click runs `preventDefault()`, then `stopPropagation()`, then `navigate(href)`. The href is the served in-app URL of the Overnight view on that session, and it is kept only when it starts with `/chart-maps?`. Any other href (`https://…`, `javascript:…`, `//…`, `/sepa`) is dropped: the chip still shows, the click goes nowhere and it still stops the event.

## Why PatternChart needs no opt-out

PatternChart is also the tile of 🚩 Gajjala, 🥇 Luk, POTUS, EMA frames, Support and 👀 Watch. Those tiles come from other routes that never carry `news_overnight`, so they draw nothing. `chartOnly` (👀) returns before the head is built. The prop-fed chip never fetches.

## The hook — one request per page (`hooks/useNewsOvernightChips.ts`)

- **Owner mirror**: `allowed = !NO_OWNER_ONLY || useCachedUser()?.is_primary_admin === true`. The flag comes from `hooks/userCache`, never from `hooks/useUser` (61 test files mock it) and never from a fetch of its own. `App.tsx` / `NavBar.tsx` fill the cache on every page. A non-owner never asks. No admin e-mail is in the bundle. `NO_OWNER_ONLY` mirrors the backend `READERS` switch (H15).
- **One request**: a module state (`at, map, refreshMs, gated, failed`), one in-flight promise and one listener set, read through `useSyncExternalStore`. Fifty cards cost ONE `fetch(API + '/chart-maps/news/overnight/chips', { credentials: 'include', cache: 'no-store' })`.
- **Re-ask**: only after the SERVED `refresh_sec` (`C.NO_REFRESH_SEC`, 1800 s today). One timer, armed after a good answer, fires only while a chip is mounted. No served interval means no re-ask while mounted.
- **Failure path 1 — 404 = the gate's answer**: `gated = true` and an empty map, latched until a page reload. It is never asked again, even after every chip unmounts.
- **Failure path 2 — anything else** (a non-ok status, a throw, a body that is not an object): `failed = true`. The older map and its clock stay, so chips already on screen stay. No retry while a chip stays mounted, so there is no loop. When the LAST chip unmounts, `failed` clears, and the next mount asks once more (a 502 during a deploy does not blank the chips for the life of the tab). A failure that lands after every chip has left does not latch.
- A 200 with the store-down payload (`ok: false`, `by_symbol: {}`) is an answer: the map is empty and there are no chips.
- Known limit (spec §6.20): a page that always keeps one chip mounted retries a failure only after a route change.

## Tests

```bash
cd frontend
rtk proxy npx vitest run --reporter=dot src/lib/newsOvernightChip.test.ts src/hooks/useNewsOvernightChips.test.tsx src/components/NewsOvernightChip.test.tsx src/components/PatternChart.newsChip.test.tsx src/components/SepaCandidateCard.newsChip.test.tsx
rtk proxy npx tsc --noEmit -p tsconfig.json
```

| File | Covers (N = negative) |
|---|---|
| `lib/newsOvernightChip.test.ts` | the §3.1 block parses · N unknown side / blank or object text / list / null · N hostile hrefs → chip kept, href null · `parseNocMap` keeps good entries and drops bad ones · `refresh_sec` → ms · N 0 / negative / string / NaN / Infinity → null · N hostile bodies |
| `hooks/useNewsOvernightChips.test.tsx` | owner + 50 chips → ONE fetch with credentials · N no cached user / a non-primary user → zero fetches · the owner arriving late → one ask · re-ask only after the served `refresh_sec` (fake timers) · N no interval → no re-ask · N hostile payloads · N 404 latched across unmount / remount · N 500, a throwing fetch, a non-object body → one call while mounted, a second after the last chip leaves, then chips · a good map survives a failed refresh, no loop · N a failure landing after unmount does not latch |
| `components/NewsOvernightChip.test.tsx` | the served text and five-line title verbatim · `data-side` · classes · a click navigates and reaches neither a parent `<Link>` nor a parent `onClick` · N null / undefined / `{}` / `[]` / `'x'` render nothing · N no href / a hostile href → no navigation, event still stopped · source guards (no e-mail, no `dangerouslySetInnerHTML`, no "b·ounce", no anchor / `<Link` in the chip, no `hooks/useUser` import, no typed interval, one mount line each) |
| `components/PatternChart.newsChip.test.tsx` | the chip in the ident row on a tile with the block · N no block / a hostile block / `chartOnly` / `onOpenView` without the block → none · a click does not open the SEPA link · N it does not call `onOpenView` · N no href → nowhere · a prop-fed tile makes no `/chips` request |
| `components/SepaCandidateCard.newsChip.test.tsx` | owner + map → the chip on `.sepa-card__sym-line`, one fetch · N symbol absent · N non-owner / no user → zero fetches · a click does not call `onSelect` (control: the card's own click still does) |

Mutation check run (spec §5.2): making the hook latch on a 500 (`gated` instead of `failed`) fails 4 of the 14 hook tests. Reverted.

## Not built here

The ✨ entry, the `contracts.mjs` pin and the main doc §17 belong to the main session. The backend route, the block and the `/chips` GET are WP `be-chip`. The 🧾 Track record fold is WP `fe-track`. HIS CALL items 4–13 of the spec (reach, the no-read chip, who sees it, 🚩 / 👀 / 🥇, other lists, the chip look, the verdict word and the session date on the face) are unchanged. The safe defaults are built.
