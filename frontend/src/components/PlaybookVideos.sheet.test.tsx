/* 📑 VPA cheat sheet beside the Playbook videos — the section with a served cheatsheet (2026-11-29, vpasheet spec §3.4,
 * WP-fe). Ajay 2026-11-29, verbatim: "Also Can you create a cheat sheet off sell off and Buying and put the images on
 * next to the videos here? like I wanna see the candles adn volume here in the excamples. Same for Selling off too" ·
 * "So on thie table I wanna see what the Candle is like and volume is like". The 📚 fixture (no sheet) must render
 * exactly today's markup; the sheet fixture adds the stage, the 📑 Cheat sheet row and the lightbox. NEGATIVES throughout. */
import { act, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import plain from './__fixtures__/playbook_videos_2026_11_27.json';
import fixture from './__fixtures__/playbook_cheatsheet_2026_11_29.json';
import { PlaybookVideos } from './PlaybookVideos';
import { API } from '../lib/apiBase';
import { PBV_SHEET_PREFIX } from '../lib/playbookVideos';

vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: null, loading: false }) }));

const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v));
const PLAIN: any = (plain as any).ready;
const READY: any = (fixture as any).ready_with_sheet;
const JUNK: any = (fixture as any).junk_sheet;
const SHEET: any = READY.films[0].cheatsheet;
const SLUG = '2026-11-28_vpa_vap';
const GG = '2026-11-27_gg_film';
const PIC = `${API}${PBV_SHEET_PREFIX}`;

function stub(body: unknown) {
  const f = vi.fn(() => Promise.resolve({ ok: true, status: 200, json: async () => clone(body) }));
  vi.stubGlobal('fetch', f);
  return f;
}
function media() {
  vi.stubGlobal('matchMedia', (q: string) => ({
    matches: false, media: q, onchange: null, addEventListener: () => undefined, removeEventListener: () => undefined,
    addListener: () => undefined, removeListener: () => undefined, dispatchEvent: () => true,
  }));
}
async function mount(body: unknown) {
  media();
  const f = stub(body);
  const r = render(
    <MemoryRouter initialEntries={['/chart-maps?tab=replays&playbook=1']}>
      <PlaybookVideos where="replays" />
    </MemoryRouter>,
  );
  await waitFor(() => expect(r.getByTestId('pbv-section').getAttribute('data-state')).toBe('ready'));
  return { ...r, f };
}
const click = async (el: Element) => { await act(async () => { fireEvent.click(el); }); };
const key = async (k: string) => { await act(async () => { fireEvent.keyDown(document, { key: k }); }); };
const q = (sel: string) => document.querySelector(sel) as HTMLElement | null;
const qa = (sel: string) => Array.from(document.querySelectorAll(sel)) as HTMLElement[];
const tid = (id: string) => q(`[data-testid="${id}"]`);

let playSpy: any;
beforeEach(() => { playSpy = vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(() => Promise.resolve()); });
afterEach(() => { vi.unstubAllGlobals(); playSpy.mockRestore(); });

describe('📚 fixture (no cheatsheet) — exactly today', () => {
  it('NEGATIVE: no stage, no sheet element, no lightbox; the player is a direct child of its row; ONE video', async () => {
    const { container } = await mount(PLAIN);
    expect(container.querySelector('[class*="pbv-sheet"]')).toBeNull();
    expect(q('.pbv-lightbox')).toBeNull();
    await click(tid(`pbv-play-${GG}-01_bull_flag`)!);
    expect(container.querySelector('.pbv-stage')).toBeNull();
    expect(container.querySelector('[class*="pbv-sheet"]')).toBeNull();
    const player = container.querySelector('.pbv-player')!;
    expect(player.parentElement!.getAttribute('data-testid')).toBe(`pbv-row-${GG}-01_bull_flag`);
    expect(container.querySelectorAll('video')).toHaveLength(1);
    expect(q('[data-testid="pbv-lightbox"]')).toBeNull();
  });
});

describe('ready_with_sheet — the table beside the playing chapter', () => {
  it('▶ chapter 03 → the stage holds the video AND the selling table with the served words and lazy pictures', async () => {
    const { container } = await mount(READY);
    expect(container.querySelector('.pbv-stage')).toBeNull();                   // NEGATIVE: nothing before ▶
    await click(tid(`pbv-play-${SLUG}-03_vpa_03_selling`)!);
    const stage = tid('pbv-stage')!;
    expect(stage).not.toBeNull();
    expect(stage.parentElement!.getAttribute('data-testid')).toBe(`pbv-row-${SLUG}-03_vpa_03_selling`);
    expect(stage.querySelectorAll('video')).toHaveLength(1);
    expect(container.querySelectorAll('video')).toHaveLength(1);
    expect(stage.querySelector('.pbv-player > video')).not.toBeNull();
    const t = stage.querySelector('[data-testid="pbv-sheet-selling"]') as HTMLElement;
    expect(t).not.toBeNull();
    expect(t.className).toBe('pbv-sheet pbv-sheet--selling');
    expect(stage.querySelector('[data-testid="pbv-sheet-buying"]')).toBeNull();
    expect(t.querySelector('.pbv-sheet-head')!.textContent).toBe('Selling signs: our rule, her page');
    expect(t.querySelector('.pbv-sheet-legend')!.textContent).toBe(SHEET.legend);
    expect(Array.from(t.querySelectorAll('.pbv-sheet-th span')).map((s) => s.textContent)).toEqual(SHEET.columns.map((c: any) => c.label));
    const rows = Array.from(t.querySelectorAll('.pbv-sheet-tr')) as HTMLElement[];
    expect(rows.map((r) => r.getAttribute('data-testid'))).toEqual(['pbv-sheet-row-selling_01', 'pbv-sheet-row-selling_02']);
    const r1 = rows[0];
    const s1 = SHEET.tables[0].rows[0];
    expect(r1.querySelector('.pbv-sheet-sign')!.textContent).toBe('Top climax');
    expect(r1.querySelector('.pbv-sheet-rule')!.textContent).toBe('2+ stars at 2x+ vol in 10 bars, after a rise');
    expect(r1.querySelector('.pbv-sheet-page')!.textContent).toBe('p.63-65');
    const imgs = Array.from(r1.querySelectorAll('img'));
    expect(imgs).toHaveLength(2);
    expect(imgs.map((i) => i.getAttribute('src'))).toEqual([`${API}${s1.sketch.src}`, `${API}${s1.example.src}`]);
    expect(imgs.map((i) => i.getAttribute('alt'))).toEqual([s1.sketch.alt, s1.example.alt]);
    for (const i of imgs) {
      expect(i.getAttribute('loading')).toBe('lazy');
      expect(i.getAttribute('width')).toBe('1120');
      expect(i.getAttribute('height')).toBe('700');
    }
    const caps = Array.from(r1.querySelectorAll('figcaption')).map((c) => c.textContent);
    expect(caps).toEqual([s1.sketch_caption, s1.example_text]);                  // the caption is HTML text, not only in the image
    expect(r1.querySelector('.pbv-sheet-fig--sketch figcaption')!.textContent).toBe('two shooting stars on heavy volume at the same high');
    expect(r1.querySelector('.pbv-sheet-fig--example figcaption')!.textContent).toContain('AKAN · Tue 2026-11-24 · 5-min');
    expect(t.querySelector('.pbv-sheet-whole')).toBeNull();                      // NEGATIVE: no whole-table button beside the video
  });
  it('the row with no example prints the served words and ONE picture', async () => {
    await mount(READY);
    await click(tid(`pbv-play-${SLUG}-03_vpa_03_selling`)!);
    const r2 = tid('pbv-sheet-row-selling_02')!;
    expect(r2.querySelectorAll('img')).toHaveLength(1);
    expect(r2.querySelector('.pbv-sheet-noex')!.textContent).toBe('no clean real example found in the bars searched');
    expect(r2.querySelectorAll('figure')).toHaveLength(1);
    expect(r2.querySelector('.pbv-sheet-fig--example')).toBeNull();
  });
  it('▶ chapter 04 → the buying table (and the selling one is gone with the 03 player)', async () => {
    const { container } = await mount(READY);
    await click(tid(`pbv-play-${SLUG}-03_vpa_03_selling`)!);
    await click(tid(`pbv-play-${SLUG}-04_vpa_04_buying`)!);
    const stage = tid('pbv-stage')!;
    expect(stage.parentElement!.getAttribute('data-testid')).toBe(`pbv-row-${SLUG}-04_vpa_04_buying`);
    expect(stage.querySelector('[data-testid="pbv-sheet-buying"]')).not.toBeNull();
    expect(container.querySelector('[data-testid="pbv-sheet-selling"]')).toBeNull();
    expect(qa('.pbv-stage')).toHaveLength(1);
    expect(container.querySelectorAll('video')).toHaveLength(1);
    expect(stage.textContent).toContain('Bottom climax');
    expect(stage.textContent).toContain('🏆 winner day');
  });
  it('NEGATIVE: ▶ the full film / a chapter without a table / another film → no stage, the player sits in its row', async () => {
    const { container } = await mount(READY);
    for (const k of [`${SLUG}-full`, `${SLUG}-00_vpa_00_intro`, `${GG}-00_intro`]) {
      await click(tid(`pbv-play-${k}`)!);
      expect(container.querySelector('.pbv-stage')).toBeNull();
      expect(container.querySelector('.pbv-player')!.parentElement!.getAttribute('data-testid')).toBe(`pbv-row-${k}`);
      expect(container.querySelectorAll('video')).toHaveLength(1);
    }
    expect(container.querySelector('[data-testid^="pbv-sheet-entry-"]')!.getAttribute('data-testid')).toBe(`pbv-sheet-entry-${SLUG}`);
    expect(container.querySelector(`[data-testid="pbv-sheet-entry-${GG}"]`)).toBeNull();   // the GG film serves no sheet
  });
});

describe('📑 Cheat sheet row', () => {
  it('the toggle (aria-expanded) shows the note + both tables + 🖼 whole table; closing removes them', async () => {
    const { container } = await mount(READY);
    const entry = tid(`pbv-sheet-entry-${SLUG}`)!;
    const tg = tid(`pbv-sheet-toggle-${SLUG}`)!;
    expect(tg.textContent).toBe('📑 Cheat sheet');
    expect(tg.getAttribute('aria-expanded')).toBe('false');
    expect(entry.querySelector('.pbv-sheet')).toBeNull();                        // NEGATIVE: closed → no table
    await click(tg);
    expect(tg.getAttribute('aria-expanded')).toBe('true');
    expect(tid(`pbv-sheet-note-${SLUG}`)!.textContent).toBe(SHEET.note);
    expect(Array.from(entry.querySelectorAll('.pbv-sheet')).map((e) => e.getAttribute('data-testid'))).toEqual(['pbv-sheet-selling', 'pbv-sheet-buying']);
    const wholes = Array.from(entry.querySelectorAll('.pbv-sheet-whole'));
    expect(wholes.map((w) => w.textContent)).toEqual(['🖼 whole table', '🖼 whole table']);
    expect(entry.querySelectorAll('.pbv-sheet-tr')).toHaveLength(4);
    expect(container.querySelectorAll('video')).toHaveLength(0);                 // NEGATIVE: the sheet never mounts a video
    await click(tg);
    expect(tg.getAttribute('aria-expanded')).toBe('false');
    expect(entry.querySelector('.pbv-sheet')).toBeNull();
    expect(tid(`pbv-sheet-note-${SLUG}`)).toBeNull();
  });
  it('the 📑 row sits after the full-film row of its film', async () => {
    await mount(READY);
    const film = tid(`pbv-film-${SLUG}`)!;
    const kids = Array.from(film.querySelectorAll(':scope > .pbv-row')).map((r) => r.getAttribute('data-testid'));
    expect(kids.slice(-2)).toEqual([`pbv-row-${SLUG}-full`, `pbv-sheet-entry-${SLUG}`]);
  });
});

describe('lightbox — the tapped picture, big', () => {
  it('a sketch opens THAT sketch (dialog, aria-modal, caption); focus goes to ✕; Esc closes and focus returns', async () => {
    await mount(READY);
    await click(tid(`pbv-play-${SLUG}-03_vpa_03_selling`)!);
    expect(tid('pbv-lightbox')).toBeNull();
    const opener = tid('pbv-sheet-open-selling_01-sketch')!;
    opener.focus();
    await click(opener);
    const lb = tid('pbv-lightbox')!;
    expect(lb.getAttribute('role')).toBe('dialog');
    expect(lb.getAttribute('aria-modal')).toBe('true');
    expect(lb.getAttribute('aria-label')).toBe('cheat sheet picture');
    expect(lb.parentElement).toBe(document.body);                                // portal
    const s1 = SHEET.tables[0].rows[0];
    expect(tid('pbv-lightbox-img')!.getAttribute('src')).toBe(`${API}${s1.sketch.src}`);
    expect(tid('pbv-lightbox-img')!.getAttribute('alt')).toBe(s1.sketch.alt);
    expect(tid('pbv-lightbox-cap')!.textContent).toBe(`Top climax · ${s1.rule} · p.63-65 — ${s1.sketch_caption}`);
    expect(document.activeElement).toBe(tid('pbv-lightbox-close'));
    expect(tid('pbv-lightbox-close')!.getAttribute('aria-label')).toBe('close');
    await key('Escape');
    expect(tid('pbv-lightbox')).toBeNull();
    expect(document.activeElement).toBe(opener);
  });
  it('the example opens the example; ✕ closes', async () => {
    await mount(READY);
    await click(tid(`pbv-play-${SLUG}-03_vpa_03_selling`)!);
    await click(tid('pbv-sheet-open-selling_01-example')!);
    const s1 = SHEET.tables[0].rows[0];
    expect(tid('pbv-lightbox-img')!.getAttribute('src')).toBe(`${API}${s1.example.src}`);
    expect(tid('pbv-lightbox-cap')!.textContent).toBe(`Top climax · ${s1.rule} · p.63-65 — ${s1.example_text}`);
    await click(tid('pbv-lightbox-close')!);
    expect(tid('pbv-lightbox')).toBeNull();
  });
  it('backdrop closes; NEGATIVE: a click inside the body, a non-Escape key, or Esc while closed does nothing', async () => {
    await mount(READY);
    await key('Escape');                                                          // NEGATIVE: closed → nothing, no crash
    expect(tid('pbv-lightbox')).toBeNull();
    await click(tid(`pbv-play-${SLUG}-04_vpa_04_buying`)!);
    await click(tid('pbv-sheet-open-buying_02-sketch')!);
    await click(tid('pbv-lightbox-body')!);
    expect(tid('pbv-lightbox')).not.toBeNull();
    await click(tid('pbv-lightbox-img')!);
    expect(tid('pbv-lightbox')).not.toBeNull();
    await key('Enter');
    expect(tid('pbv-lightbox')).not.toBeNull();
    await click(tid('pbv-lightbox')!);
    expect(tid('pbv-lightbox')).toBeNull();
    expect(tid('pbv-stage')).not.toBeNull();                                     // the video keeps playing under it
  });
  it('🖼 whole table opens the wide picture', async () => {
    await mount(READY);
    await click(tid(`pbv-sheet-toggle-${SLUG}`)!);
    await click(tid('pbv-sheet-whole-buying')!);
    expect(tid('pbv-lightbox-img')!.getAttribute('src')).toBe(`${API}${SHEET.tables[1].wide.src}`);
    expect(tid('pbv-lightbox-cap')!.textContent).toBe('Buying signs: our rule, her page');
  });
  it('closing the section (toggle) closes the lightbox and the sheet', async () => {
    const r = await mount(READY);
    await click(tid(`pbv-sheet-toggle-${SLUG}`)!);
    await click(tid('pbv-sheet-open-selling_01-sketch')!);
    expect(tid('pbv-lightbox')).not.toBeNull();
    await click(r.getByTestId('pbv-toggle'));
    expect(tid('pbv-lightbox')).toBeNull();
    expect(q('.pbv-sheet')).toBeNull();
  });
});

describe('junk_sheet', () => {
  it('NEGATIVE: no crash; no off-route src ever reaches an <img>; junk rows / tables / wide never render', async () => {
    const { container } = await mount(JUNK);
    await click(tid(`pbv-play-${SLUG}-03_vpa_03_selling`)!);
    await click(tid(`pbv-sheet-toggle-${SLUG}`)!);
    const imgs = qa('img');
    expect(imgs.length).toBeGreaterThan(0);
    for (const i of imgs) expect([i.getAttribute('src'), (i.getAttribute('src') || '').startsWith(PIC)]).toEqual([i.getAttribute('src'), true]);
    for (const k of ['junk_abs', 'junk_root', 'junk_video', 'junk_dots', 'junk_query', 'only_junk']) {
      expect(container.querySelector(`[data-testid="pbv-sheet-row-${k}"]`)).toBeNull();
    }
    const bad = container.querySelector('[data-testid="pbv-sheet-row-selling_bad_example"]') as HTMLElement;
    expect(bad.querySelectorAll('img')).toHaveLength(1);                         // the bad example dropped …
    expect(bad.textContent).not.toContain('AKAN · Tue');                         // … and its line with it
    expect(container.querySelector('[data-testid="pbv-sheet-buying"]')).toBeNull();
    expect(container.querySelector('.pbv-sheet-whole')).toBeNull();              // bad wide src → no button
    expect(container.querySelector('.pbv-sheet-th')).toBeNull();                 // junk columns → no header row
    expect(container.querySelector(`[data-testid="pbv-sheet-entry-${GG}"]`)).toBeNull();   // tables not an array → no sheet
    await click(tid(`pbv-play-${SLUG}-04_vpa_04_buying`)!);
    expect(container.querySelector('.pbv-stage')).toBeNull();                    // buying only had junk → no table, no stage
    expect(container.querySelectorAll('video')).toHaveLength(1);
  });
});
