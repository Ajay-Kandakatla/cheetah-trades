# 📑 Cheat sheet beside the Playbook videos — backend (2026-11-29)

## The ask (verbatim)

Ajay 2026-11-29 (Sun), with a screenshot of chapter 04 of the 📚 Playbook learning film (slug `2026-11-28_vpa_vap`,
table "Buying signs: our rule, her page"):

> "Also Can you create a cheat sheet off sell off and Buying and put the images on next to the videos here? like I wanna see the candles adn volume here in the excamples. Same for Selling off too"

> "So on thie table I wanna see what the Candle is like and volume is like"

The cheat sheet is the film's two tables, one for selling and one for buying. Every row has a picture of what the candles
and the volume look like: a **sketch** (our drawing) and, when the engine finds one, a **real example** (5-min bars we
already store). It shows next to chapter 03 and 04 in the app. Scope 🟡: Coulling's book is on Gajjala's reading list,
not his rules. Display only. No rule, gate, threshold, push or trade. **UNMEASURED.**

## Files

| File | What |
|---|---|
| `backend/chart_maps/replays/constants.py` | the `PLAYBOOK_SHEET_*` block (every served word, cap and pattern) |
| `backend/chart_maps/replays/playbook_sheet.py` | the accept rule, the newest-complete-build rule, the cache, the payload, `resolve_sheet` |
| `backend/chart_maps/replays/playbook_sheet_api.py` | ONE owner-only route for the PNG bytes |
| `backend/chart_maps/replays/playbook.py` | a logger and the never-fatal call in `payload()` |
| `backend/chart_maps/replays/api.py` | `router.include_router(sheet_router)`. api.py keeps its four own routes |
| `backend/tests/test_replays_playbook_sheet_2026_11_29.py` | the tests, negatives included |

## Where the files live

`videos/playbook/<film-slug>/cheatsheet/` (inside the existing read-only bind). One PNG plus one sidecar
`<name>.json` per picture. Names carry the build id (`build = build_id.lower()`):

- `b{build}_{side}_{nn:02d}_{image}.png`, where image is `sketch` or `example` (`C.PLAYBOOK_SHEET_NAME_FMT`)
- `b{build}_{side}_table_wide.png` (`C.PLAYBOOK_SHEET_TABLE_NAME_FMT`)
- pattern `^[a-z0-9][a-z0-9_]{0,99}\.png$`, applied with fullmatch only

## Sidecar (the subset the app reads; extra keys are allowed)

```json
{"kind": "playbook_sheet", "schema": 1, "build_id": "20261129T151500",
 "file": "b20261129t151500_selling_01_sketch.png", "bytes": 61234, "width": 1120, "height": 700,
 "image": "sketch", "film": {"slug": "2026-11-28_vpa_vap"}, "side": "selling", "chapter_id": "vpa_03_selling",
 "table_heading": "Selling signs: our rule, her page",
 "row": {"nn": 1, "sign": "Top climax", "rule_text": "…", "page": "p.63-65", "rule_id": "S-climax"},
 "sketch": {"caption": "…"},
 "example": {"id": "AKAN|2026-11-24|09:50", "ticker": "AKAN", "date": "2026-11-24", "tf": "5-min",
             "start_et": "09:45", "end_et": "09:50", "vr": 2.31, "source_kind": "film_data"},
 "no_example_text": null,
 "honesty": "sketch = drawing; example picked by our engine; not a signal; UNMEASURED"}
```

- A `sketch` has `example` set to the pick, or `null` with `no_example_text` = "no clean real example found in the bars
  searched".
- An `example` must have a non-null `example`.
- A `table_wide` has `row`, `sketch` and `example` set to null, plus
  `rows: [{nn, sign, rule_id, example_id | null}]`. This list is the build's completeness manifest.

## Accept rule (`playbook_sheet._image`)

A failure at any step adds 1 to `skipped_bad` and writes one `log.warning`. It never causes a 500. The checks, in order:

1. The body is a dict, with `kind` and `schema` (an int, not a bool) and `build_id` matching `^\d{8}T\d{6}$`.
2. `file` = the json's stem + `.png`, and that file is present in the same scandir.
3. `image` and `side` are known values, and `film.slug` equals the folder name. Publishing with the folder name
   `2026-11-28_vpa_film` as the slug is refused (C2).
4. For a sketch or example: `row.nn` is 1..20, `rule_id` matches the engine's rule-id pattern, and sign, rule_text and
   page are clean texts.
5. The name equals the NAME_FMT / TABLE_NAME_FMT rendering of the sidecar's own build, side, nn and image (C6).
6. The PNG is a regular file (checked with lstat and `O_NOFOLLOW`) of 1..4,000,000 bytes, with the PNG magic and an IHDR.
   `bytes` equals the file size. `width` and `height` are 1..4000 and equal the IHDR.
7. `chapter_id` and `table_heading` are clean, and `honesty` matches word for word.
8. The example block, when present: id, ticker, a real calendar date, `tf` in (`5-min`), HH:MM times, `vr` finite and
   above 0, and a known `source_kind`.
9. A table's `rows` hold 1..20 entries with unique nn.
10. No text may carry the b-word, checked case-insensitively with `C.PLAYBOOK_SHEET_BANNED`.

Sidecars are read through `os.lstat` S_ISREG, a 65,536-byte cap, `O_NOFOLLOW` and strict JSON (NaN and Infinity are
refused). They are never read through `store._read_sidecar`, which follows symlinks and has no cap. A PNG with no
sidecar also counts as `skipped_bad`.

## Newest COMPLETE build (C6)

A build is complete when both of these hold for each side (selling, buying):

- it has a `table_wide` image;
- each row that table lists has a sketch with the same sign and rule_id, and the sketch's example id equals the row's
  `example_id`. When `example_id` is set, the build also has the example image with that id.

The server serves the newest complete build. Builds newer than that one that are not complete add to
`builds_incomplete` and produce one warning. Every image of any other build, and every image of the served build that
its tables do not list, adds to `stale`. Those images are not routable and return 404. The publisher writes the two
table pictures LAST, so a build that is still being published is never served. Nothing is ever deleted. If a folder
holds more than `PLAYBOOK_SHEET_FILES_MAX` (1000, MINE) entries, no sheet is served and one warning is written (fail
closed). In that case the owner deletes old `b<build>_*` files by hand.

## Never fatal (C3)

In `playbook.payload()`, right after `film = _film_payload(slug, lst)`:

```python
try:
    from . import playbook_sheet as PS
    sheet = PS.sheet_payload(slug, film["chapters"], r)
except Exception:
    log.warning("playbook %s: cheat sheet skipped", slug, exc_info=True)
    sheet = None
if sheet is not None:
    film["cheatsheet"] = sheet
```

The JSON has no `cheatsheet` key when the film has no sheet, has only an incomplete build, or its sheet code raises
anything (an unreadable folder included). In those cases the JSON is byte-identical to the 2026-11-27 listing. The
fixture-key and counts pins stay green.

## Served block (`film["cheatsheet"]`)

`title`, `note`, `legend`, `honesty`, `build_id`, `columns`, `whole_text`, `tables[]`, `counts`.

- Each table has `key`, `side`, `heading`, `chapter_id`, `chapter_key` and `wide`, then its `rows[]`.
  `chapter_key` is the served chapter whose id equals the table's `chapter_id`; it is null when no chapter matches.
- Each row has `key`, `nn`, `sign`, `rule`, `page`, `rule_id`, `sketch`, `sketch_caption`, `example`, `example_text`
  and `no_example_text`.
- Each image has `src`, `width`, `height` and `alt`.
- `example_text` is built from `C.PLAYBOOK_SHEET_EXAMPLE_WORDS`, for example
  "AKAN · Tue 2026-11-24 · 5-min · 09:45–09:50 ET · vol 2.3x · the film's AKAN day". The vr is shown to 1 decimal and
  the source words come from `C.PLAYBOOK_SHEET_SOURCE_WORDS` (C5).

## Route

`GET|HEAD /chart-maps/replays/playbook/sheet/{film}/{name}` lives in `playbook_sheet_api.py`.

- It returns a picture only when the film is a served slug, the name fullmatches the pattern, and the name belongs to
  the served build. The realpath must sit under `<real videos>/playbook/<film>/cheatsheet/`, and the path must be a
  regular file (no symlink).
- Headers: `Content-Encoding: identity` (the GZipMiddleware trap), `Cache-Control: private, no-transform` (Cloudflare
  never caches it) and `X-Content-Type-Options: nosniff`.
- Primary owner only, through `require_primary_admin`. Anyone else gets a 404 and the engine never runs. No header gets
  a 401.
- `playbook_api.py` keeps its two routes and `api.py` its four.

## Publish (host; sheet only)

```bash
python3 /Users/ajay/clinet-test/eod-audits/research/2026-11-28_vpa_film/engine/publish_sheet.py --film-root /Users/ajay/clinet-test/eod-audits/research/2026-11-28_vpa_film --slug 2026-11-28_vpa_vap
```

`--slug` is the served slug, not the folder name. Never re-run the full `publish.py` for this film: without its
original `--slug/--title/--description` it would re-title every sidecar.

## Research build (outside the repo)

- The build script is `eod-audits/research/2026-11-28_vpa_film/cheatsheet/build_cheatsheet.py`, run through
  `cheatsheet/build.sh --slug 2026-11-28_vpa_vap`.
- It draws a sketch from made-up bars that the detector verifies.
- It finds a real example with `detect_vpa.detect(df, N_5M)` over 5-min bars built with the house `resample_ohlcv` from
  bars we already store: AKAN, plus 🎬 replay, 🏆 winner and multi-day runner days. Sessions are re-tagged by the film's
  own rule, so the 11-27 half day is handled.
- The picture stops at the firing bar.

## Readability (C1)

- Pictures are 1120×700 px. Every in-image letter is at least 48 px (= ceil(11 × 1120 / 260)), so text reads at
  11 CSS px or more anywhere the app shows a picture at 260 CSS px or wider.
- Captions and the legend are HTML, not part of the image.

## Two choices made to keep existing pins green

- `PLAYBOOK_SHEET_BANNED` is a compiled pattern (`re.compile(r"bounc", re.I)`), not the tuple `("bounc",)`. The
  2026-11-27 suite greps every `PLAYBOOK_*` string for the b-word, and a plain string would trip that pin.
- `PLAYBOOK_SHEET_TFS = (WC.FRAME_WORDS["5m"],)`, which equals `("5-min",)`. The 11-17 store pin forbids retyping a
  frame word in constants.py.

## The story on the left (2026-11-29)

Ajay, 2026-11-29, on a screenshot of the table's left column (sign · rule · page): "Can you add some write up on the
left here on what happening here with Sellers and Buyers? Like a narrative?"

- **Words.** Written once in the research folder, `cheatsheet/stories.json`: per side, per film sign (the exact
  `SIGN_RULE` keys), four fields: `sellers`, `buyers`, `read`, `next`. Our own plain words built from the film's
  narration; no book text. The build uses them verbatim and never rewords them.
- **Build.** `load_stories()` fails closed. Every table row must have all four fields as non-empty strings of at most
  `STORY_MAX` 240 chars with no b-word. A sign, side or field that is missing or extra stops the build. The story rides
  in each row's sketch and example sidecar (`row.story`) and in the side's `table_wide` manifest row. It is never drawn
  into a picture, and the wide-table PNG is unchanged.
- **Backend.** `playbook_sheet._story()` reads `row.story` from the row's SKETCH sidecar. When all four fields are clean
  (exactly the four `C.PLAYBOOK_SHEET_STORY_FIELDS`, each a printable non-blank string of at most
  `C.PLAYBOOK_SHEET_TEXT_MAX["story"]` = 240, no b-word), it serves the row's `story`. With no story, the row is served
  without the key, never as an error. A junk story (not a dict, a field missing or extra, a non-string, blank,
  oversized, a control character, the b-word) is dropped with one warning and the row is kept. A story never decides
  whether a build is complete and never makes a sidecar `skipped_bad`.
- **Frontend.** `PlaybookSheet.tsx` shows four short labelled lines under sign · page · rule: 🔴 Sellers, 🟢 Buyers,
  📖 What it means, 👀 Watch next. The labels live in `lib/playbookVideos.ts PBV_STORY_LINES`, and every other word is
  served (`pbvSheetStory`). The text is plain, with no links. It wraps at any width (min-width 0, white-space normal,
  overflow-wrap anywhere, no nowrap), and the picture tiers (540 / 680) are unchanged. A row with no story renders
  exactly as before. The lightbox is unchanged.
- **Old backend.** The live (pre-story) accept rule reads only the keys it names, so it served the story-carrying
  build `20261129T231317` with 30 images and 0 `skipped_bad` before this branch shipped. That was probed before
  publishing.
- **Not done.** The per-example one-liner (for example "Here: INDI 11-06 …") is not built. The served example line
  already carries ticker, date, ET time and volume ratio. A candle description ("narrow down bar …") would need words
  the sidecar does not carry.

Display only. Not a signal. UNMEASURED.

## Honesty

"sketch = drawing; example picked by our engine; not a signal; UNMEASURED". Every sidecar must carry this line word
for word, and the served block prints it. The pool is runner days chosen for what happened next (selection bias): every
example names its source, and nothing after the firing bar is drawn or read.

## HIS CALL (spec §7)

1. Audience is owner-only.
2. Window: 14 bars before the firing bar, none after.
3. Pick order for the real example.
4. 5-min only.
5. Placement and phone layout.
6. The title "📑 Cheat sheet".
7. The no-example wording and how far the search goes.
8. The film's detector numbers.
9. No live VPA tags.
