import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GgPocPanel } from './GgPoc';
import { GgSubFoldContext } from './GgFold';
import { ggFoldSubKey, resetGgFold, GG_FOLD_LS } from '../lib/ggFold';
import { GG_POC_SUB } from '../lib/gajjala';
import type { GgPocBlock, GgPocCard } from '../lib/ggPoc';

/* 🎯 GgPocPanel — the POC tracker sub on 🚩 Gajjala's 5-min page (2026-11-28, spec sipoc §3.6 / §4.4, WP fe).
 * Ajay 2026-11-28: "Create a new tab for POC and track it please.. Just to check if POC is actually working out... Track
 * them on the SI tab stocks only.."
 * Every word is a SENTINEL ("served …"): the panel types no word and formats no number or date. The REAL PatternChart
 * draws the card (never mocked here). NEGATIVES: a null block → the served note only; NaN / number / empty strings print
 * nothing; a junk href is plain text; a card with no tile / no bars is skipped; one served day → no picker; a day entry
 * with a non-string key is skipped; a word cell with a null verdict carries no data-verdict; fault lines never fold;
 * no inline width / nowrap; no colour outside var( in the css; no b-word in the three new files. */

vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const stamp = (m: number) => `2026-11-24 ${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
const BARS = Array.from({ length: 30 }, (_, i) => ({
  t: stamp(9 * 60 + 35 + i * 5), o: 1.0, h: 1.12, l: 0.9, c: 1.0 + (i % 3) * 0.03, v: 10000 + i,
}));

const card = (sym: string, date: string, over: Partial<GgPocCard> = {}): GgPocCard => ({
  symbol: sym, href: `/sepa/${sym}`, date, next: '2026-11-24',
  head_text: `served head ${sym} ${date}`,
  chips: [
    { key: 'va', text: `served va chip ${sym}`, tone: 'muted' },
    { key: 'touch', text: `served touch chip ${sym}`, tone: 'good' },
    { key: 'result', text: `served result chip ${sym}`, tone: 'warn' },
  ],
  days: [{ label: `served day label 1 ${sym}`, text: `served day text 1 ${sym}` }],
  other_text: `served other ${sym}`, arm_text: `served card arm ${sym}`, live: false, live_text: null,
  tile: {
    symbol: sym, name: null, href: `/sepa/${sym}`, tf: '5m', bars: clone(BARS), bands: [], markers: [], stats: [], why: '',
    badges: [], curves: [], axis: null,
    lines: [
      { price: 1.05, label: `served POC label ${sym}`, tone: 'poc' },
      { price: 1.1, label: `served VAH label ${sym}`, tone: 'va' },
      { price: 0.95, label: `served VAL label ${sym}`, tone: 'va' },
    ],
  },
  ...over,
});

const BLOCK: GgPocBlock = {
  title: 'served title', ask_text: 'served his words', summary_text: 'served summary', asof_text: 'served as of',
  score_heads: [['what', 'served h what'], ['poc', 'served h poc'], ['mid_word', 'served h mid word'], ['shuf_word', 'served h shuf word']],
  score_rows: [
    { key: 'touch', cells: { what: 'served touch what', poc: 'served touch poc', mid_word: 'served touch mid word', shuf_word: 'served touch shuf word' },
      verdicts: { mid: 'too_small', shuf: 'separates' } },
    { key: 'held', cells: { what: 'served held what', poc: 'served held poc', mid_word: 'served held mid word', shuf_word: 'served held shuf word' },
      verdicts: { mid: null, shuf: null } },
    { key: 'arm', cells: { what: 'served arm what', poc: 'served arm poc', mid_word: 'served arm mid word', shuf_word: 'served arm shuf word' },
      verdicts: { mid: 'null', shuf: 'inverted' } },
  ],
  looks_text: 'served looks', held_text: 'served held text', window_text: 'served window', split_text: 'served split',
  arm_text: 'served arm text', stop_text: 'served stop', excluded_text: 'served excluded',
  state_heads: [['what', 'served sh what'], ['n', 'served sh n'], ['ret_oc', 'served sh ret']],
  state_rows: [{ key: 'above', cells: { what: 'served st above', n: 'served st n', ret_oc: 'served st ret' } }],
  heads: [['symbol', 'served th symbol'], ['va', 'served th va']],
  days: [{ date: '2026-11-21', label: 'served table day', rows: [{ symbol: 'TAAA', href: '/sepa/TAAA', cells: { va: 'served cell va' } }] }],
  card_days: [
    { key: '2026-11-25', label: 'served day C', n: 2, live: false, on: false },
    { key: '2026-11-24', label: 'served day B', n: 3, live: false, on: true },
    { key: '2026-11-21', label: 'served day A', n: 1, live: false, on: false },
  ],
  card_day: '2026-11-24',
  cards: [card('TAAA', '2026-11-21'), card('TBBB', '2026-11-21')],
  rest_text: 'served rest line', shown_text: 'served shown', rule_label: 'served rule label', rule_text: 'served rule text',
  honesty: 'served honesty', empty_text: null, fault_text: null, faults_text: null, n: 9, n_names: 4, n_days: 3,
};

const FOLD_KEY = ggFoldSubKey(GG_POC_SUB)!;
const draw = (block: unknown, { emptyNote = 'served note', onDay = vi.fn(), fold = true }: { emptyNote?: unknown; onDay?: (k: string) => void; fold?: boolean } = {}) =>
  render(
    <MemoryRouter>
      <GgSubFoldContext.Provider value={fold ? FOLD_KEY : null}>
        <GgPocPanel block={block as GgPocBlock} emptyNote={emptyNote as string} onDay={onDay} />
      </GgSubFoldContext.Provider>
    </MemoryRouter>,
  );

/** The panel's own text — the chart subtree (PatternChart's axis / gutter, not this file's) removed. */
function ownText(el: HTMLElement): string {
  const c = el.cloneNode(true) as HTMLElement;
  c.querySelectorAll('.cm-tile').forEach((n) => n.remove());
  return c.textContent || '';
}

/** jsdom does not toggle a <details> on a summary click: set `open` and fire the toggle event (the GgSiTrack.test way). */
function openUnits() {
  const el = screen.getByTestId('gg-poc-units') as HTMLDetailsElement;
  act(() => { el.open = true; fireEvent(el, new Event('toggle')); });
}

function servedStrings(x: unknown, out: string[] = []): string[] {
  if (typeof x === 'string') out.push(x);
  else if (Array.isArray(x)) x.forEach((v) => servedStrings(v, out));
  else if (x && typeof x === 'object') Object.values(x).forEach((v) => servedStrings(v, out));
  return out;
}

/** A Map-backed localStorage (the GgFold.test way — this jsdom build has none). */
function fakeStorage() {
  const map = new Map<string, string>();
  return {
    get length() { return map.size; },
    clear: () => map.clear(),
    key: (i: number) => [...map.keys()][i] ?? null,
    getItem: (k: string) => (map.has(k) ? map.get(k)! : null),
    setItem: (k: string, v: string) => { map.set(k, String(v)); },
    removeItem: (k: string) => { map.delete(k); },
  };
}

beforeEach(() => { vi.stubGlobal('localStorage', fakeStorage()); resetGgFold(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); resetGgFold(); });

describe('🎯 GgPocPanel — served strings only', () => {
  it('every printed string is served (sentinels stripped → only the ⓘ glyph is left)', () => {
    draw(clone(BLOCK));
    openUnits();
    let text = ownText(screen.getByTestId('gg-poc'));
    for (const s of servedStrings(BLOCK).sort((a, b) => b.length - a.length)) text = text.split(s).join('');
    expect(text.replace('ⓘ', '').trim()).toBe('');
  });

  it('NEGATIVE: a null / absent block → the served emptyNote line only; no note served → nothing', () => {
    const r = draw(null);
    expect(screen.getByTestId('gg-poc-note').textContent).toBe('served note');
    expect(screen.queryByTestId('gg-poc')).toBeNull();
    r.unmount();
    const r2 = draw(undefined, { emptyNote: null });
    expect(r2.container.textContent).toBe('');
    r2.unmount();
    const r3 = draw('junk', { emptyNote: NaN });
    expect(r3.container.textContent).toBe('');
  });

  it('NEGATIVE: a NaN, a number or an empty string in any text field prints nothing — never "NaN" / "undefined"', () => {
    const junk: any = clone(BLOCK);
    const fields = ['title', 'ask_text', 'summary_text', 'asof_text', 'looks_text', 'held_text', 'window_text', 'split_text',
      'arm_text', 'stop_text', 'excluded_text', 'rest_text', 'shown_text', 'rule_label', 'rule_text', 'honesty', 'empty_text',
      'fault_text', 'faults_text'];
    fields.forEach((f, i) => { junk[f] = [NaN, 7, '', '   ', undefined][i % 5]; });
    junk.cards[0].head_text = NaN;
    junk.cards[0].other_text = 42;
    junk.cards[0].chips[0].text = '';
    junk.score_rows[0].cells.poc = NaN;
    draw(junk);
    for (const t of ['gg-poc-title', 'gg-poc-ask', 'gg-poc-summary', 'gg-poc-asof', 'gg-poc-looks', 'gg-poc-held', 'gg-poc-window',
      'gg-poc-split', 'gg-poc-arm', 'gg-poc-stop', 'gg-poc-excluded', 'gg-poc-rest', 'gg-poc-shown', 'gg-poc-rule-label',
      'gg-poc-rule', 'gg-poc-honesty', 'gg-poc-empty', 'gg-poc-fault', 'gg-poc-faults']) {
      expect(screen.queryByTestId(t), t).toBeNull();
    }
    const txt = ownText(screen.getByTestId('gg-poc'));
    expect(txt).not.toMatch(/NaN|undefined|null/);
    expect(txt).not.toMatch(/\b(7|42)\b/);
    expect(within(screen.getByTestId('gg-poc-card-TAAA-2026-11-21')).queryByTestId('gg-poc-chip-va')).toBeNull();
  });

  it('a served href is a link; NEGATIVE a junk href (javascript:, //host, absent) is plain text', () => {
    const b: any = clone(BLOCK);
    b.cards[1].href = 'javascript:alert(1)';
    b.days[0].rows.push({ symbol: 'TJNK', href: '//evil.example', cells: {} });
    draw(b);
    const a = within(screen.getByTestId('gg-poc-card-TAAA-2026-11-21')).getByText('TAAA');
    expect(a.closest('a')?.getAttribute('href')).toBe('/sepa/TAAA');
    const j = within(screen.getByTestId('gg-poc-card-TBBB-2026-11-21')).getByText('TBBB');
    expect(j.closest('a')).toBeNull();
    openUnits();
    expect(within(screen.getByTestId('gg-poc-row-2026-11-21-TJNK')).getByText('TJNK').closest('a')).toBeNull();
    expect(within(screen.getByTestId('gg-poc-row-2026-11-21-TAAA')).getByText('TAAA').closest('a')).not.toBeNull();
  });

  it('NEGATIVE: a card with tile null, no tile, no bars or no symbol is SKIPPED — no chart, no crash', () => {
    const b: any = clone(BLOCK);
    b.cards = [
      card('TNUL', '2026-11-21', { tile: null }),
      { ...card('TNOT', '2026-11-21'), tile: undefined },
      card('TEMP', '2026-11-21'),
      card('TOK', '2026-11-21'),
      { ...card('XXXX', '2026-11-21'), symbol: null },
      'junk', null,
    ];
    b.cards[2].tile.bars = [];
    const { container } = draw(b);
    expect(screen.queryByTestId('gg-poc-card-TNUL-2026-11-21')).toBeNull();
    expect(screen.queryByTestId('gg-poc-card-TNOT-2026-11-21')).toBeNull();
    expect(screen.queryByTestId('gg-poc-card-TEMP-2026-11-21')).toBeNull();
    expect(screen.getByTestId('gg-poc-card-TOK-2026-11-21')).toBeTruthy();
    expect(container.querySelectorAll('.gg-poc-card')).toHaveLength(1);
    expect(container.querySelectorAll('.cm-tile')).toHaveLength(1);
  });

  it('NEGATIVE: no drawable card → no cards box; the rest line still prints', () => {
    const b: any = clone(BLOCK);
    b.cards = [card('TNUL', '2026-11-21', { tile: null })];
    draw(b);
    expect(screen.queryByTestId('gg-poc-cards')).toBeNull();
    expect(screen.getByTestId('gg-poc-rest').textContent).toBe('served rest line');
  });

  it('two cards of ONE symbol on two dates both render (key = symbol-date)', () => {
    const b: any = clone(BLOCK);
    b.cards = [card('TAAA', '2026-11-20'), card('TAAA', '2026-11-21')];
    const { container } = draw(b);
    expect(screen.getByTestId('gg-poc-card-TAAA-2026-11-20')).toBeTruthy();
    expect(screen.getByTestId('gg-poc-card-TAAA-2026-11-21')).toBeTruthy();
    expect(container.querySelectorAll('.cm-tile')).toHaveLength(2);
  });

  it('the served rest line prints ONCE, outside the fold, visible', () => {
    const { container } = draw(clone(BLOCK));
    const rest = screen.getAllByText('served rest line');
    expect(rest).toHaveLength(1);
    expect(rest[0].closest('[data-testid="gg-poc-body"]')).toBeNull();
    expect(rest[0]).toBeVisible();
    expect(container.textContent!.split('served rest line').length - 1).toBe(1);
  });
});

describe('🎯 the ⓘ fold', () => {
  it('closed by default: title / rule / honesty / held line hidden; the scoreboard, the picker and the cards visible', () => {
    draw(clone(BLOCK));
    for (const t of ['gg-poc-title', 'gg-poc-rule', 'gg-poc-honesty', 'gg-poc-held', 'gg-poc-looks', 'gg-poc-ask']) {
      const el = screen.getByTestId(t);
      expect(el.closest('[data-testid="gg-poc-body"]'), t).not.toBeNull();
      expect(el, t).not.toBeVisible();
    }
    expect(screen.getByTestId('gg-poc-score')).toBeVisible();
    expect(screen.getByTestId('gg-poc-daypick')).toBeVisible();
    expect(screen.getByTestId('gg-poc-cards')).toBeVisible();
    expect(screen.getByTestId('gg-poc-summary')).toBeVisible();
    expect(screen.getByTestId('gg-poc-asof')).toBeVisible();
  });

  it('the ⓘ opens it and the choice is remembered under gg-fold:sub:poc', () => {
    const r = draw(clone(BLOCK));
    const t = screen.getByTestId('gg-poc-toggle');
    expect(t).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(t);
    expect(t).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByTestId('gg-poc-honesty')).toBeVisible();
    expect(localStorage.getItem(`${GG_FOLD_LS}sub:poc`)).toBe('1');
    expect(FOLD_KEY).toBe('sub:poc');
    r.unmount();
    resetGgFold();
    draw(clone(BLOCK));
    expect(screen.getByTestId('gg-poc-honesty')).toBeVisible();
  });

  it('NEGATIVE: the fault / faults / empty lines print OUTSIDE the fold, visible while it is closed', () => {
    draw({ ...clone(BLOCK), fault_text: 'served fault', faults_text: 'served faults', empty_text: 'served empty' });
    for (const t of ['gg-poc-fault', 'gg-poc-faults', 'gg-poc-empty']) {
      const el = screen.getByTestId(t);
      expect(el.closest('[data-testid="gg-poc-body"]'), t).toBeNull();
      expect(el, t).toBeVisible();
    }
    expect(screen.getByTestId('gg-poc-fault').textContent).toBe('served fault');
  });

  it('the unit table is a nested closed <details>; its body mounts only while open', () => {
    draw(clone(BLOCK));
    fireEvent.click(screen.getByTestId('gg-poc-toggle'));
    const d = screen.getByTestId('gg-poc-units');
    expect(d.closest('[data-testid="gg-poc-body"]')).not.toBeNull();
    expect(d.hasAttribute('open')).toBe(false);
    expect(screen.queryByTestId('gg-poc-days')).toBeNull();
    openUnits();
    expect(screen.getByTestId('gg-poc-days')).toBeTruthy();
    expect(screen.getByTestId('gg-poc-row-2026-11-21-TAAA').textContent).toContain('served cell va');
  });

  it('the state table prints the served heads and cells inside the fold', () => {
    draw(clone(BLOCK));
    const st = screen.getByTestId('gg-poc-states');
    expect(st.closest('[data-testid="gg-poc-body"]')).not.toBeNull();
    expect(st.textContent).toContain('served sh ret');
    expect(st.textContent).toContain('served st ret');
  });
});

describe('🎯 the scoreboard', () => {
  it('served heads × served rows, in the served order', () => {
    draw(clone(BLOCK));
    const t = screen.getByTestId('gg-poc-score');
    expect([...t.querySelectorAll('th')].map((h) => h.textContent)).toEqual(BLOCK.score_heads!.map((h) => h[1]));
    expect([...t.querySelectorAll('tbody tr')].map((r) => r.getAttribute('data-testid')))
      .toEqual(['gg-poc-score-touch', 'gg-poc-score-held', 'gg-poc-score-arm']);
    expect(t.closest('.gg-tr-scroll')).not.toBeNull();
  });

  it('a word cell carries its served verdict as data-verdict; NEGATIVE a null verdict → no data-verdict; non-word cells never', () => {
    draw(clone(BLOCK));
    const cells = (k: string) => [...screen.getByTestId(`gg-poc-score-${k}`).querySelectorAll('td')];
    const [, , tm, ts] = cells('touch');
    expect(tm.getAttribute('data-verdict')).toBe('too_small');
    expect(ts.getAttribute('data-verdict')).toBe('separates');
    const [hw, hp, hm, hs] = cells('held');
    expect(hm.hasAttribute('data-verdict')).toBe(false);
    expect(hs.hasAttribute('data-verdict')).toBe(false);
    expect(hw.hasAttribute('data-verdict')).toBe(false);
    expect(hp.hasAttribute('data-verdict')).toBe(false);
    expect(cells('arm')[3].getAttribute('data-verdict')).toBe('inverted');
  });

  it('NEGATIVE: junk heads (not pairs of strings) are dropped; no heads → no table', () => {
    const b: any = clone(BLOCK);
    b.score_heads = [['what', 'served h what'], ['poc', 7], 'junk', null];
    const r = draw(b);
    expect([...screen.getByTestId('gg-poc-score').querySelectorAll('th')].map((h) => h.textContent)).toEqual(['served h what']);
    r.unmount();
    draw({ ...clone(BLOCK), score_heads: null });
    expect(screen.queryByTestId('gg-poc-score')).toBeNull();
  });
});

describe('🎯 the day picker [C2]', () => {
  it('three served days → three buttons with the served labels, aria-selected on the served `on`, house markup', () => {
    draw(clone(BLOCK));
    const pick = screen.getByTestId('gg-poc-daypick');
    expect(pick.className).toContain('cm-phase');
    expect(pick).toHaveAttribute('role', 'tablist');
    const btns = within(pick).getAllByRole('tab');
    expect(btns.map((b) => b.textContent)).toEqual(['served day C', 'served day B', 'served day A']);
    expect(btns.map((b) => b.getAttribute('aria-selected'))).toEqual(['false', 'true', 'false']);
    expect(btns.map((b) => b.className)).toEqual(['cm-phase-btn', 'cm-phase-btn cm-phase-on', 'cm-phase-btn']);
    expect(btns.map((b) => b.getAttribute('data-testid'))).toEqual(['gg-poc-day-2026-11-25', 'gg-poc-day-2026-11-24', 'gg-poc-day-2026-11-21']);
  });

  it('a click calls onDay with the served key', () => {
    const onDay = vi.fn();
    draw(clone(BLOCK), { onDay });
    fireEvent.click(screen.getByTestId('gg-poc-day-2026-11-21'));
    expect(onDay).toHaveBeenCalledTimes(1);
    expect(onDay).toHaveBeenCalledWith('2026-11-21');
  });

  it('NEGATIVE: one served day → no picker; none → no picker', () => {
    const r = draw({ ...clone(BLOCK), card_days: [BLOCK.card_days![1]] });
    expect(screen.queryByTestId('gg-poc-daypick')).toBeNull();
    r.unmount();
    draw({ ...clone(BLOCK), card_days: null });
    expect(screen.queryByTestId('gg-poc-daypick')).toBeNull();
  });

  it('NEGATIVE: an entry with a non-string key (or no label) is skipped; two left → a picker of two', () => {
    const b: any = clone(BLOCK);
    b.card_days = [{ key: 20261125, label: 'served numeric key', on: false }, { key: '2026-11-24', label: 'served day B', on: true },
      { key: null, label: 'served null key' }, { key: '2026-11-23', label: NaN }, 'junk', { key: '2026-11-21', label: 'served day A', on: false }];
    draw(b);
    const btns = within(screen.getByTestId('gg-poc-daypick')).getAllByRole('tab');
    expect(btns.map((x) => x.textContent)).toEqual(['served day B', 'served day A']);
    expect(screen.queryByText('served numeric key')).toBeNull();
  });

  it('NEGATIVE: the panel formats no date — a junk label prints exactly as served', () => {
    const b: any = clone(BLOCK);
    b.card_days[0].label = 'zz 99-99 junk ?';
    draw(b);
    expect(screen.getByTestId('gg-poc-day-2026-11-25').textContent).toBe('zz 99-99 junk ?');
  });

  it('the live flag is carried as a hook only (no word typed); aria-selected follows only `on === true`', () => {
    const b: any = clone(BLOCK);
    b.card_days[0] = { ...b.card_days[0], live: true, on: 'true' };
    draw(b);
    const live = screen.getByTestId('gg-poc-day-2026-11-25');
    expect(live).toHaveAttribute('data-live', 'true');
    expect(live).toHaveAttribute('aria-selected', 'false');
    expect(live.textContent).toBe('served day C');
  });
});

describe('🎯 a card — the REAL PatternChart', () => {
  it('three line elements, tones poc / va / va, each dashed; the gutter prints the three served labels', () => {
    const b: any = clone(BLOCK);
    b.cards = [card('TAAA', '2026-11-21')];
    draw(b);
    const c = screen.getByTestId('gg-poc-card-TAAA-2026-11-21');
    const lines = [...c.querySelectorAll('svg line[data-tone]')].filter((l) => ['poc', 'va'].includes(l.getAttribute('data-tone') || ''));
    expect(lines.map((l) => l.getAttribute('data-tone'))).toEqual(['poc', 'va', 'va']);
    for (const l of lines) expect(l.getAttribute('stroke-dasharray')).toBeTruthy();
    expect(lines[0].getAttribute('stroke')).toBe('var(--info, #38bdf8)');
    expect(lines[1].getAttribute('stroke')).toBe('var(--cm-slate, #64748b)');
    const gutter = [...c.querySelectorAll('svg text')].map((t) => t.textContent || '');
    for (const l of ['served POC label TAAA', 'served VAH label TAAA', 'served VAL label TAAA']) expect(gutter).toContain(l);
    // chartOnly: no SEPA link wrapper around the chart
    expect(c.querySelector('.cm-tile')!.closest('a')).toBeNull();
  });

  it('the head, the chips (tone class only when known), the day lines, the other and the hold lines print as served', () => {
    const b: any = clone(BLOCK);
    b.cards = [card('TAAA', '2026-11-21', { live: true, live_text: 'served live text' })];
    b.cards[0].chips.push({ key: 'odd', text: 'served odd chip', tone: 'neon' });
    draw(b);
    const c = screen.getByTestId('gg-poc-card-TAAA-2026-11-21');
    expect(c.className).toContain('gg-poc-live');
    expect(c.textContent).toContain('served head TAAA 2026-11-21');
    expect(c.textContent).toContain('served live text');
    expect(within(c).getByTestId('gg-poc-chip-touch').className).toBe('gg-poc-chip gg-poc-chip-good');
    expect(within(c).getByTestId('gg-poc-chip-odd').className).toBe('gg-poc-chip');
    expect(c.textContent).toContain('served day text 1 TAAA');
    expect(within(c).getByTestId('gg-poc-other-TAAA-2026-11-21').textContent).toBe('served other TAAA');
    expect(within(c).getByTestId('gg-poc-arm-TAAA-2026-11-21').textContent).toBe('served card arm TAAA');
  });
});

describe('🎯 phone (430 px), theme and source guards', () => {
  it('no inline width or nowrap anywhere in the panel (the chart subtree is PatternChart\'s)', () => {
    draw({ ...clone(BLOCK), fault_text: 'served fault', faults_text: 'served faults', empty_text: 'served empty' });
    openUnits();
    const panel = screen.getByTestId('gg-poc');
    const own = [panel, ...panel.querySelectorAll('*')].filter((el) => !el.closest('.cm-tile'));
    expect(own.length).toBeGreaterThan(20);
    for (const el of own) expect((el as HTMLElement).getAttribute('style') || '', el.tagName).not.toMatch(/width|nowrap/i);
    expect(panel.className).toBe('gg-poc');
  });

  it('the css: .gg-poc and every child min-width 0 + overflow-wrap anywhere; cards auto-fill to one column; no nowrap / fixed width', async () => {
    const css = await readSource('src/styles/ggPoc.css');
    const root = /\n\.gg-poc \{([^}]*)\}/.exec(css)!;
    expect(root[1]).toMatch(/min-width: 0/);
    expect(root[1]).toMatch(/overflow-wrap: anywhere/);
    const all = /\n\.gg-poc \* \{([^}]*)\}/.exec(css)!;
    expect(all[1]).toMatch(/min-width: 0/);
    expect(all[1]).toMatch(/overflow-wrap: anywhere/);
    expect(css).toMatch(/\.gg-poc-cards \{[^}]*grid-template-columns: repeat\(auto-fill, minmax\(min\(100%, 320px\), 1fr\)\)/);
    expect(css).not.toMatch(/nowrap/);
    expect(css.replace(/\/\*[\s\S]*?\*\//g, '')).not.toMatch(/(^|[\s;{])(min-)?width:\s*\d+(px|rem|em)/m);
  });

  it('NEGATIVE theme: no colour in ggPoc.css outside var(…)', async () => {
    let css = (await readSource('src/styles/ggPoc.css')).replace(/\/\*[\s\S]*?\*\//g, '');
    // strip every var(…) call, nested parentheses included
    let prev = '';
    while (prev !== css) { prev = css; css = css.replace(/var\((?:[^()]|\([^()]*\))*\)/g, 'VAR'); }
    expect(css).not.toMatch(/#[0-9a-f]{3,8}\b/i);
    expect(css).not.toMatch(/\b(rgba?|hsla?)\(/i);
    expect(css).not.toMatch(/:\s*(white|black|red|green|blue|gray|grey|orange|yellow|purple|pink|transparent)\b/i);
    // the guard itself trips on a planted colour
    expect('color: #fff;').toMatch(/#[0-9a-f]{3,8}\b/i);
  });

  it('NEGATIVE: the b-word is absent from the three new files', async () => {
    const b = new RegExp('boun', 'i');
    for (const f of ['src/lib/ggPoc.ts', 'src/components/GgPoc.tsx', 'src/styles/ggPoc.css']) {
      expect(await readSource(f), f).not.toMatch(b);
    }
  });

  it('NEGATIVE: GgPoc.tsx formats no number or date (no toFixed / toLocale / Intl / new Date / toISOString)', async () => {
    const src = (await readSource('src/components/GgPoc.tsx')).replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
    expect(src).not.toMatch(/toFixed|toLocale|Intl\.|new Date|toISOString|toPrecision|Math\.round/);
  });
});
