/* 📑 VPA cheat sheet — the pure helpers in lib/playbookVideos (2026-11-29, vpasheet spec §3.4, WP-fe). Ajay 2026-11-29,
 * verbatim: "So on thie table I wanna see what the Candle is like and volume is like". The sheet srcs reach an <img>, so
 * the guard is strict: only the owner-only sheet PNG route with a clean `<slug>/<file>.png` tail. NEGATIVES throughout. */
import { describe, expect, it } from 'vitest';
import fixture from '../components/__fixtures__/playbook_cheatsheet_2026_11_29.json';
import { API } from './apiBase';
import {
  PBV_PATH, PBV_SHEET_PREFIX, pbvFilms, pbvSheet, pbvSheetBox, pbvSheetFor, pbvSheetSrc, pbvSheetWhole, pbvSrc,
  type PbvSheetRow,
} from './playbookVideos';

const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v));
const READY: any = (fixture as any).ready_with_sheet;
const JUNK: any = (fixture as any).junk_sheet;
const SHEET: any = READY.films[0].cheatsheet;
const SLUG = '2026-11-28_vpa_vap';
const GOOD = `${PBV_PATH}/sheet/${SLUG}/b20261129t151500_selling_01_sketch.png`;

describe('PBV_SHEET_PREFIX', () => {
  it('is the playbook route + /sheet/ (== constants.PLAYBOOK_SHEET_PATH prefix)', () => {
    expect(PBV_SHEET_PREFIX).toBe('/chart-maps/replays/playbook/sheet/');
  });
});

describe('pbvSheetSrc', () => {
  it('the served shape → API + src', () => {
    expect(pbvSheetSrc({ src: GOOD })).toBe(`${API}${GOOD}`);
    expect(pbvSheetSrc(SHEET.tables[0].wide)).toBe(`${API}${SHEET.tables[0].wide.src}`);
  });
  it('NEGATIVE: empty, non-string, protocol-relative, absolute, the video route, `..`, upper case, .jpg, ?query, #hash → ""', () => {
    const bad: unknown[] = [
      undefined, null, 'x', 5, {}, { src: '' }, { src: 5 }, { src: null }, { src: ['a'] },
      { src: '//evil/x.png' }, { src: 'https://x/y.png' }, { src: `https://evil${GOOD}` }, { src: '/evil.png' },
      { src: `${PBV_PATH}/video/${SLUG}/03_vpa_03_selling.mp4` }, { src: `${PBV_PATH}/sheet/a/../b.png` },
      { src: `${PBV_PATH}/sheet/../b.png` }, { src: `${PBV_PATH}/sheet/${SLUG}/B20261129_x.png` },
      { src: `${PBV_PATH}/sheet/${SLUG}/b2026_x.jpg` }, { src: `${PBV_PATH}/sheet/${SLUG}/b2026_x.PNG` },
      { src: `${GOOD}?v=1` }, { src: `${GOOD}#x` }, { src: `${PBV_PATH}/sheet/${SLUG}/a/b.png` },
      { src: `${PBV_PATH}/sheet/${SLUG}/` }, { src: `${PBV_PATH}/sheet/` }, { src: `${PBV_PATH}/sheet/_x/b.png` },
      { src: `${PBV_PATH}/sheet/${SLUG}/b-x.png` }, { src: ` ${GOOD}` }, { src: `${GOOD}\n` },
    ];
    for (const b of bad) expect([b, pbvSheetSrc(b)]).toEqual([b, '']);
  });
  it('NEGATIVE: the video guard is untouched — a sheet src never plays, a video src never shows as a picture', () => {
    expect(pbvSrc({ src: GOOD })).toBe('');
    expect(pbvSheetSrc({ src: `${PBV_PATH}/video/${SLUG}/x.mp4` })).toBe('');
  });
});

describe('pbvSheet', () => {
  it('the served sheet survives whole, served order kept', () => {
    const s = pbvSheet(clone(SHEET));
    expect(s).not.toBeNull();
    expect(s!.tables.map((t) => t.key)).toEqual(['selling', 'buying']);
    expect(s!.tables[0].rows.map((r) => r.key)).toEqual(['selling_01', 'selling_02']);
    expect(s!.tables[1].rows.map((r) => r.key)).toEqual(['buying_01', 'buying_02']);
    expect(s!.columns).toEqual(SHEET.columns);
    expect(s!.title).toBe('📑 Cheat sheet');
    expect(s!.tables[0].rows[0].example_text).toBe(SHEET.tables[0].rows[0].example_text);
    expect(s!.tables[0].rows[1].no_example_text).toBe('no clean real example found in the bars searched');
    expect(s!.tables[0].wide).toEqual(SHEET.tables[0].wide);
  });
  it('NEGATIVE: junk rows / tables dropped; a bad example → null AND its example_text dropped; a bad wide → null', () => {
    const s = pbvSheet(clone(JUNK.films[0].cheatsheet));
    expect(s).not.toBeNull();
    expect(s!.tables.map((t) => t.key)).toEqual(['selling']);              // buying had only junk; junk table + no_rows dropped
    const rows = s!.tables[0].rows;
    expect(rows.map((r) => r.key)).toEqual(['selling_bad_example', 'selling_01']);
    expect(rows[0].example).toBeNull();
    expect(rows[0].example_text).toBeNull();                               // never a caption without its picture
    expect(rows[0].sign).toBe('Top climax');
    expect(rows[1].example).not.toBeNull();
    expect(s!.tables[0].wide).toBeNull();
    expect(s!.columns).toEqual([]);
  });
  it('NEGATIVE: not a sheet / tables not an array / nothing survives → null', () => {
    for (const x of [undefined, null, 5, 'x', [], {}, { tables: null }, { tables: {} }, JUNK.films[1].cheatsheet,
      { tables: [] }, { tables: [{ key: 'selling', rows: [] }] }, { tables: [{ rows: SHEET.tables[0].rows }] },
      { tables: [{ key: 'selling', rows: [{ key: 'r', sketch: { src: '/evil.png' } }] }] }]) {
      expect([x, pbvSheet(x)]).toEqual([x, null]);
    }
  });
  it('the 📚 film list keeps the served cheatsheet on its film (pbvFilms passes it through)', () => {
    const films = pbvFilms(clone(READY.films));
    expect(films.map((f) => f.slug)).toEqual([SLUG, '2026-11-27_gg_film']);
    expect(pbvSheet(films[0].cheatsheet)).not.toBeNull();
    expect(pbvSheet(films[1].cheatsheet)).toBeNull();                      // NEGATIVE: no sheet served → null
  });
});

describe('pbvSheetFor', () => {
  const s = pbvSheet(clone(SHEET));
  it('matches the served chapter_key exactly', () => {
    expect(pbvSheetFor(s, '03_vpa_03_selling')!.key).toBe('selling');
    expect(pbvSheetFor(s, '04_vpa_04_buying')!.key).toBe('buying');
  });
  it('NEGATIVE: no sheet, a non-string, another key, a near-miss → null', () => {
    expect(pbvSheetFor(null, '03_vpa_03_selling')).toBeNull();
    for (const k of [undefined, null, 3, '', 'full', '00_vpa_00_intro', '03_vpa_03_sellin', '03_VPA_03_SELLING', 'vpa_03_selling']) {
      expect([k, pbvSheetFor(s, k)]).toEqual([k, null]);
    }
  });
});

describe('pbvSheetBox / pbvSheetWhole', () => {
  const s = pbvSheet(clone(SHEET))!;
  const withEx = s.tables[0].rows[0];
  const noEx = s.tables[0].rows[1];
  it("'sketch' → that sketch, caption sign · rule · page — sketch caption", () => {
    expect(pbvSheetBox(withEx, 'sketch')).toEqual({
      src: `${API}${withEx.sketch.src}`, alt: 'sketch (a drawing): Top climax',
      caption: 'Top climax · 2+ stars at 2x+ vol in 10 bars, after a rise · p.63-65 — two shooting stars on heavy volume at the same high',
    });
  });
  it("'example' → that example, caption sign · rule · page — example line", () => {
    const b = pbvSheetBox(withEx, 'example')!;
    expect(b.src).toBe(`${API}${withEx.example!.src}`);
    expect(b.alt).toBe(withEx.example!.alt);
    expect(b.caption).toBe(`Top climax · 2+ stars at 2x+ vol in 10 bars, after a rise · p.63-65 — ${withEx.example_text}`);
  });
  it("missing parts are skipped (no dangling separators)", () => {
    const r: PbvSheetRow = { key: 'k', sketch: { src: GOOD }, sign: 'Hammer', sketch_caption: null };
    expect(pbvSheetBox(r, 'sketch')).toEqual({ src: `${API}${GOOD}`, alt: '', caption: 'Hammer' });
    const r2: PbvSheetRow = { key: 'k', sketch: { src: GOOD }, sketch_caption: 'just the caption' };
    expect(pbvSheetBox(r2, 'sketch')!.caption).toBe('just the caption');
  });
  it("NEGATIVE: 'example' on a row without one → null; a row whose picture src is off-route → null", () => {
    expect(pbvSheetBox(noEx, 'example')).toBeNull();
    expect(pbvSheetBox({ key: 'k', sketch: { src: '/evil.png' } }, 'sketch')).toBeNull();
    expect(pbvSheetBox({ key: 'k', sketch: { src: GOOD }, example: { src: 'https://x/y.png' } }, 'example')).toBeNull();
  });
  it('pbvSheetWhole → the wide picture captioned with the heading — NEGATIVE: none / off-route → null', () => {
    expect(pbvSheetWhole(s.tables[0])).toEqual({
      src: `${API}${SHEET.tables[0].wide.src}`, alt: 'Selling signs: our rule, her page — whole table',
      caption: 'Selling signs: our rule, her page',
    });
    expect(pbvSheetWhole({ ...s.tables[0], wide: null })).toBeNull();
    expect(pbvSheetWhole({ ...s.tables[0], wide: { src: '/chart-maps/replays/playbook/sheet/a/b.PNG' } })).toBeNull();
  });
});
