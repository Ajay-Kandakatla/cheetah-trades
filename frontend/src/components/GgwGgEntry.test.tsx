/* 🎯 GG's own entry on the 👀 Watch card — the chip, its row, the ⋯ fold, the ⤢ view and the chart lines (2026-12-02,
 * spec ggentry rev 2 §3.6 / §4.4, WP fe-face). Ajay 2026-12-02: "Like stem for example looks really good  to enter but
 * pull back is what GG rules say.. Show me GG based entry atleast  So I stay away".
 * Fixtures reach the types from `unknown` through parseGgw (no typed literal names a chart tone); every word is a
 * stand-in for a served one. NEGATIVES N1–N9 of §4.4 (N10 = the existing Watch suites, run unmodified). */
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import autoFixture from './__fixtures__/gajjala_watch_board_auto_2026_11_17.json';
import liveFixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import { GgwStretch, Tile } from './GajjalaWatchTile';
import { GgwDrawer, GgwProvLine } from './GajjalaWatchCompact';
import { GgwGgEntryChip, GgwGgEntryLine, GgwGgEntryRows } from './GgwGgEntry';
import { _resetShortInterestCache } from '../hooks/useShortInterest';
import { _resetBounceRoomCache } from '../hooks/useBounceRoom';
import { _resetGrowthTagsCache } from '../hooks/useGrowthTags';
import { parseGgw, parseRowOrg, type GgwBoard, type GgwRow } from '../lib/gajjalaWatch';
import { ggwLiveFrame, type GgwLiveSym } from '../lib/ggwLive';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

/* XXII's stored bars span 174.74 … 176.67 → both GG lines sit inside the chart's domain. */
const BLOCK = {
  state: 'broke', tone: 'warn', side: 'over',
  text: 'served-face-word', title: 'served-face-title',
  rows: ['served-row-1', 'served-row-2', 'served-as-of'], note: 'served-note', as_of: '10:40', stale: false,
  items: [{ setup: 'reversal_squeeze', label: 'served-label', glyph: '🎾', state: 'partial', state_text: 'served-state',
    broke: true, entry: false, pullback: false, drawn: true, trigger: 176, trigger_text: '176.00', stop: 175, stop_text: '175.00',
    plan: 'served-plan' }],
};
const LINES = [
  { price: 176, label: 'served-trigger-label', tone: 'gg_level', text: '176.00', src: 'gg', setup: 'reversal_squeeze', kind: 'trigger' },
  { price: 175, label: 'served-stop-label', tone: 'stop', text: '175.00', src: 'gg', setup: 'reversal_squeeze', kind: 'stop' },
];

/** XXII from the served fixture, with (or without) the served block and lines, parsed from `unknown`. */
function xxii(opts: { block?: unknown; lines?: boolean } = {}): GgwRow {
  const raw = clone(autoFixture) as any;
  const r = raw.rows.find((x: any) => x.symbol === 'XXII');
  if ('block' in opts) r.gg_entry = clone(opts.block);
  if (opts.lines) for (const f of r.frames) f.tile.lines = clone(LINES);
  return (parseGgw(raw) as GgwBoard).rows.find((x) => x.symbol === 'XXII')!;
}
const withOrg = (row: GgwRow, org?: unknown): GgwRow => ({ ...row, ...(org === undefined ? {} : { org: parseRowOrg(org) }) });
const ORG_WHEN = { group: 'auto', when: { bucket: 'premarket', verb: 'added', at_et: '07:12', date: '2026-11-20', text: 'served-when-chip', title: 'served-when-title' } };

function mount(row: GgwRow, extra: Record<string, unknown> = {}) {
  return render(
    <Tile row={row} phone={false} fit={false} removeLabel="served-remove" focused={false} busy={false}
          onRemove={() => {}} onStretch={() => {}} tags={{ room: null, study: null }} siNote {...extra} />,
    { wrapper: MemoryRouter },
  ).container;
}
const q = (c: ParentNode, id: string) => c.querySelector(`[data-testid="${id}"]`) as HTMLElement | null;
const all = (c: ParentNode, id: string) => Array.from(c.querySelectorAll(`[data-testid="${id}"]`)) as HTMLElement[];

beforeEach(() => {
  _resetShortInterestCache();
  _resetBounceRoomCache();
  _resetGrowthTagsCache();
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 404, json: async () => ({}) }) as unknown as Response));
  vi.stubGlobal('matchMedia', (m: string) => ({ matches: false, media: m, addEventListener: () => {}, removeEventListener: () => {} }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('🎯 the chip prints the served block', () => {
  it('text, data-tone, data-state and title = the served full sentence', () => {
    const c = mount(xxii({ block: BLOCK }));
    const chip = q(c, 'ggw-ggentry-XXII')!;
    expect(chip.textContent).toBe('served-face-word');
    expect(chip.getAttribute('data-tone')).toBe('warn');
    expect(chip.getAttribute('data-state')).toBe('broke');
    expect(chip.getAttribute('title')).toBe('served-face-title');
    expect(chip.classList.contains('ggw-chip')).toBe(true);
    expect(chip.classList.contains('ggw-ggentry')).toBe(true);
  });
  it('no served title → the hover is the same served text', () => {
    const c = mount(xxii({ block: { ...BLOCK, title: null } }));
    expect(q(c, 'ggw-ggentry-XXII')!.getAttribute('title')).toBe('served-face-word');
  });
});

describe('🎯 mounts — ONLY inside a .ggw-prov row (N7a)', () => {
  it('compact: the chip is the LAST child of the time line, after the served when chip', () => {
    const c = mount(withOrg(xxii({ block: BLOCK }), ORG_WHEN), { compact: true });
    const prov = q(c, 'ggw-prov-XXII')!;
    expect(Array.from(prov.children).map((e) => e.getAttribute('data-testid'))).toEqual(['ggw-when-XXII', 'ggw-ggentry-XXII']);
    expect(prov.lastElementChild).toBe(q(c, 'ggw-ggentry-XXII'));
    expect(all(c, 'ggw-ggentry-XXII')).toHaveLength(1);
    expect(q(c, 'ggw-ggentry-line-XXII')).toBeNull();
  });
  it('compact: the time line renders for the chip alone (no when / 📅 / 🏆 served)', () => {
    const c = mount(xxii({ block: BLOCK }), { compact: true });
    const prov = q(c, 'ggw-prov-XXII')!;
    expect(prov).not.toBeNull();
    expect(Array.from(prov.children).map((e) => e.getAttribute('data-testid'))).toEqual(['ggw-ggentry-XXII']);
  });
  it('non-compact: its own .ggw-prov row right after the head', () => {
    const c = mount(xxii({ block: BLOCK }));
    const line = q(c, 'ggw-ggentry-line-XXII')!;
    expect(line.classList.contains('ggw-prov')).toBe(true);
    expect(line.previousElementSibling!.classList.contains('ggw-tile-head')).toBe(true);
    expect(Array.from(line.children)).toEqual([q(c, 'ggw-ggentry-XXII')]);
    expect(all(c, 'ggw-ggentry-XXII')).toHaveLength(1);
  });
  it('N7a: in both modes the chip\'s parent is .ggw-prov and the chip is never inside .ggw-tile-head', () => {
    for (const extra of [{}, { compact: true }]) {
      const c = mount(withOrg(xxii({ block: BLOCK }), ORG_WHEN), extra);
      const chip = q(c, 'ggw-ggentry-XXII')!;
      expect(chip.parentElement!.classList.contains('ggw-prov')).toBe(true);
      expect(chip.closest('.ggw-tile-head')).toBeNull();
      expect(c.querySelector('.ggw-tile-head .ggw-ggentry')).toBeNull();
      cleanup();
    }
  });
});

describe('🎯 the ⋯ fold: one line per served row, then the note', () => {
  it('compact drawer: rows in order, then the note, right after the 🧘 rows', () => {
    const c = mount(xxii({ block: BLOCK }), { compact: true });
    const drawer = q(c, 'ggw-drawer-XXII')!;
    expect(all(drawer, 'ggw-ggentry-row').map((e) => e.textContent)).toEqual(['served-row-1', 'served-row-2', 'served-as-of']);
    const note = q(drawer, 'ggw-ggentry-note')!;
    expect(note.textContent).toBe('served-note');
    expect(note.previousElementSibling).toBe(all(drawer, 'ggw-ggentry-row')[2]);
    fireEvent.click(q(c, 'ggw-drawer-btn-XXII')!);
    expect(drawer.hasAttribute('hidden')).toBe(false);
  });
  it('the rows follow the 🧘 GG-like row when one is served', () => {
    const raw = clone(autoFixture) as any;
    const r = raw.rows.find((x: any) => x.symbol === 'XXII');
    r.gg_entry = clone(BLOCK);
    r.tags = {
      on_board: true, stages: null, float: null, broker_text: null, trader_text: null, promo_text: null,
      setups: [{ setup: 'reversal_squeeze', label: 'served-label', state: 'armed', state_label: null, gg_like: {
        verdict: 'not', tone: 'no', chip: 'served-like-chip', title: 'served-like-title',
        reason: { code: 'near_high', label: 'served-reason' }, keep: false,
        checks: [{ key: 'near_high', ok: false, info: false, mark: 'x', label: 'served-like-row', value: 'v', need: 'n' }],
        info: null, source: 'read', source_text: null } }],
    };
    const row = (parseGgw(raw) as GgwBoard).rows.find((x) => x.symbol === 'XXII')!;
    const { container } = render(<GgwDrawer row={row} open />);
    const like = container.querySelector('.ggw-gglike');
    expect(like).not.toBeNull();
    expect(like!.nextElementSibling!.getAttribute('data-testid')).toBe('ggw-ggentry-row');
    expect(all(container, 'ggw-ggentry-row')).toHaveLength(3);
  });
  it('NEGATIVE: no note served → the rows alone; no rows served → the note alone', () => {
    let c = render(<GgwGgEntryRows row={xxii({ block: { ...BLOCK, note: null } })} />).container;
    expect(all(c, 'ggw-ggentry-row')).toHaveLength(3);
    expect(q(c, 'ggw-ggentry-note')).toBeNull();
    cleanup();
    c = render(<GgwGgEntryRows row={xxii({ block: { ...BLOCK, rows: [] } })} />).container;
    expect(all(c, 'ggw-ggentry-row')).toHaveLength(0);
    expect(q(c, 'ggw-ggentry-note')!.textContent).toBe('served-note');
  });
});

describe('🎯 the chart lines are drawn on every frame (served, untouched)', () => {
  it('the board tile draws the served GG lines on all three frames', () => {
    const c = mount(xxii({ block: BLOCK, lines: true }));
    expect(c.querySelectorAll('svg line[data-tone="gg_level"]')).toHaveLength(3);
    expect(c.querySelectorAll('svg line[data-tone="stop"]')).toHaveLength(3);
  });
  it('⤢ GgwStretch shows the same chip, the full sentence on hover, the same lines and the fold', () => {
    const row = xxii({ block: BLOCK, lines: true });
    const r = render(<GgwStretch row={row} phone={false} removeLabel={null} onClose={() => {}} onStep={null} compact />,
      { wrapper: MemoryRouter });
    const root = document.querySelector('[data-testid="ggw-stretch"]')!;
    const chip = q(root, 'ggw-ggentry-XXII')!;
    expect(chip.textContent).toBe('served-face-word');
    expect(chip.getAttribute('title')).toBe('served-face-title');
    expect(chip.parentElement!.classList.contains('ggw-prov')).toBe(true);
    expect(root.querySelectorAll('svg line[data-tone="gg_level"]')).toHaveLength(3);
    expect(all(root, 'ggw-ggentry-row')).toHaveLength(3);
    r.unmount();
  });
  it('⤢ GgwStretch without compact: the chip in its own .ggw-prov row', () => {
    const r = render(<GgwStretch row={xxii({ block: BLOCK, lines: true })} phone={false} removeLabel={null} onClose={() => {}} onStep={null} />,
      { wrapper: MemoryRouter });
    const root = document.querySelector('[data-testid="ggw-stretch"]')!;
    expect(q(root, 'ggw-ggentry-line-XXII')!.classList.contains('ggw-prov')).toBe(true);
    expect(root.querySelectorAll('svg line[data-tone="gg_level"]')).toHaveLength(3);
    r.unmount();
  });
});

describe('🎯 NEGATIVE N1 / N2: no served block → nothing new', () => {
  it('N1: a row without the key → no chip, no added .ggw-prov row, no fold rows; markup = a served-null row\'s', () => {
    const plain = xxii();
    expect('gg_entry' in plain).toBe(false);
    const a = mount(plain).innerHTML;
    cleanup();
    const b = mount(xxii({ block: null })).innerHTML;
    cleanup();
    expect(b).toBe(a);
    expect(a).not.toContain('ggw-prov');
    expect(a).not.toContain('ggw-ggentry');
    const c = mount(plain, { compact: true });
    expect(q(c, 'ggw-prov-XXII')).toBeNull();
    expect(c.querySelector('.ggw-ggentry, [data-testid="ggw-ggentry-row"], [data-testid="ggw-ggentry-note"]')).toBeNull();
  });
  it('N1: GgwProvLine still returns null when nothing is served', () => {
    for (const row of [xxii(), xxii({ block: null }), xxii({ block: {} })]) {
      const { container } = render(<GgwProvLine row={row} />);
      expect(container.innerHTML).toBe('');
      cleanup();
    }
  });
  it('N1: the compact time line without a block keeps today\'s children exactly', () => {
    const c = mount(withOrg(xxii(), ORG_WHEN), { compact: true });
    expect(Array.from(q(c, 'ggw-prov-XXII')!.children).map((e) => e.getAttribute('data-testid'))).toEqual(['ggw-when-XXII']);
  });
  it('N2: gg_entry null / {} / text "" / text 5 → nothing rendered by any piece', () => {
    for (const block of [null, {}, { text: '' }, { text: 5 }]) {
      const row = xxii({ block });
      expect(row.gg_entry, JSON.stringify(block)).toBeNull();
      for (const el of [<GgwGgEntryChip row={row} />, <GgwGgEntryLine row={row} />, <GgwGgEntryRows row={row} />, <GgwProvLine row={row} />]) {
        const { container } = render(el);
        expect(container.innerHTML).toBe('');
        cleanup();
      }
      const c = mount(row, { compact: true });
      expect(c.querySelector('.ggw-ggentry')).toBeNull();
      expect(q(c, 'ggw-ggentry-note')).toBeNull();
      cleanup();
    }
  });
});

/** The source minus its comments (block and line), so a quoted ask in a comment is not read as code. */
function code(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\{\/\*[\s\S]*?\*\/\}/g, '').replace(/(^|[^:])\/\/.*$/gm, '$1');
}
/** Every string literal and JSX text run of a code text, minus class names, test ids and import paths. */
function domStrings(src: string): string[] {
  const c = code(src);
  const lits = Array.from(c.matchAll(/'([^'\\\n]*)'|"([^"\\\n]*)"|`([^`]*)`/g)).map((m) => m[1] ?? m[2] ?? m[3] ?? '');
  const jsxText = Array.from(c.matchAll(/>([^<>{}]+)</g)).map((m) => m[1].trim()).filter(Boolean);
  return [...lits, ...jsxText].filter((s) => !/^(ggw-[\w-]*( ggw-[\w-]*)*|\.\.?\/[\w/.]+|ggw-[\w-]*-\$\{[^}]*\})$/.test(s));
}
const BANNED = /trigger|entry |pull|over|under|stop|stay|wait/i;

describe('🎯 NEGATIVE N4 / N5: the component types no word and does no price maths', () => {
  it('N4: no DOM-reaching string in GgwGgEntry.tsx / ggwGgEntry.ts holds a stock word', async () => {
    for (const f of ['src/components/GgwGgEntry.tsx', 'src/lib/ggwGgEntry.ts']) {
      for (const s of domStrings(await readSource(f))) expect(BANNED.test(s), `${f}: ${s}`).toBe(false);
    }
  });
  it('N4: the scanner itself catches a typed word (mutation guard)', () => {
    expect(domStrings("const x = <span>{'wait for it'}</span>;").some((s) => BANNED.test(s))).toBe(true);
    expect(domStrings('const x = <span>under the stop</span>;').some((s) => BANNED.test(s))).toBe(true);
    expect(domStrings('const x = <span className="ggw-chip ggw-ggentry">{e.text}</span>;').some((s) => BANNED.test(s))).toBe(false);
  });
  it('N5: neither file holds toFixed, Math., a division or a multiplication', async () => {
    for (const f of ['src/components/GgwGgEntry.tsx', 'src/lib/ggwGgEntry.ts']) {
      const c = code(await readSource(f));
      for (const bad of ['toFixed', 'Math.', ' / ', ' * ']) expect(c.includes(bad), `${f}: ${bad}`).toBe(false);
    }
  });
});

describe('🎯 NEGATIVE N6: a live tail update keeps the served lines', () => {
  /* The 11-15 fixture's session is 2026-11-13 (EST): 04:00 ET = 09:00 UTC — the test stands in for the served start_epoch. */
  const START = Date.UTC(2026, 10, 13, 9, 0, 0) / 1000;
  const FM: Record<string, number> = { '1m': 1, '3m': 3, '5m': 5 };
  function omh(): GgwRow {
    const raw = clone(liveFixture) as any;
    const r = raw.rows[0];
    for (const f of r.frames) {
      Object.assign(f.axis, { start_epoch: START, frame_min: FM[f.tf], from_et: '04:00' });
      f.tile.lines = [
        { price: 4.05, label: 'served-trigger-label', tone: 'gg_level', text: '4.05', src: 'gg', setup: 'reversal_squeeze', kind: 'trigger' },
        { price: 3.95, label: 'served-stop-label', tone: 'stop', text: '3.95', src: 'gg', setup: 'reversal_squeeze', kind: 'stop' },
      ];
    }
    r.gg_entry = clone(BLOCK);
    return (parseGgw(raw) as GgwBoard).rows[0];
  }
  it('ggwLiveFrame appends the forming bar and keeps tile.lines (same entries)', () => {
    const f = omh().frames.find((x) => x.tf === '1m')!;
    const nextBucket = f.axis!.x[f.axis!.x.length - 1] + 1;
    const out = ggwLiveFrame(f, [{ bucket: nextBucket, o: 4.01, h: 4.02, l: 4.0, c: 4.01, v: 500, as_of: START + nextBucket * 60 + 5 }]);
    expect(out).not.toBe(f);
    expect(out.tile.bars.length).toBe(f.tile.bars.length + 1);
    expect(out.tile.lines).toEqual(f.tile.lines);
    expect((out.tile.lines as any[]).map((l) => l.tone)).toEqual(['gg_level', 'stop']);
  });
  it('the Tile with a live tick still draws the GG line on the 1-min chart, and after a second tick', () => {
    const row = omh();
    const f1 = row.frames.find((x) => x.tf === '1m')!;
    const k = f1.axis!.x[f1.axis!.x.length - 1] + 1;
    const tick = (n: number): GgwLiveSym => ({ last_epoch: START + k * 60 + n,
      by: { '1m': [{ bucket: k, o: 4.01, h: 4.02 + n * 0.001, l: 4.0, c: 4.01, v: 500 + n, as_of: START + k * 60 + n }] } });
    const r = render(
      <Tile row={row} phone={false} fit={false} removeLabel="served-remove" focused={false} busy={false}
            onRemove={() => {}} live={tick(1)} />, { wrapper: MemoryRouter });
    const one = () => q(r.container, 'ggw-frame-OMH-1m')!;
    expect(one().querySelectorAll('svg line[data-tone="gg_level"]')).toHaveLength(1);
    act(() => {
      r.rerender(
        <Tile row={row} phone={false} fit={false} removeLabel="served-remove" focused={false} busy={false}
              onRemove={() => {}} live={tick(2)} />);
    });
    expect(one().querySelectorAll('svg line[data-tone="gg_level"]')).toHaveLength(1);
    expect(one().querySelectorAll('svg line[data-tone="stop"]')).toHaveLength(1);
    expect(q(r.container, 'ggw-ggentry-OMH')!.textContent).toBe('served-face-word');
  });
});

/** The declarations of the FIRST rule whose selector is exactly `sel` (comments stripped), else null. */
function ruleBody(css: string, sel: string): string | null {
  const c = css.replace(/\/\*[\s\S]*?\*\//g, '');
  const esc = sel.replace(/[.*+?^${}()|[\]\\>]/g, '\\$&').replace(/ /g, '\\s+');
  const m = c.match(new RegExp(`(^|[}\\s])${esc}\\s*\\{([^}]*)\\}`));
  return m ? m[2] : null;
}

describe('🎯 NEGATIVE N7 / N8: ONE line in the fitted grid, wraps elsewhere', () => {
  it('N7b: gajjalaWatch.css still makes every .ggw-prov child one line with an ellipsis in the fitted grid', async () => {
    const css = await readSource('src/styles/gajjalaWatch.css');
    const body = ruleBody(css, '.ggw-grid--fit .ggw-prov > *');
    expect(body).not.toBeNull();
    expect(body).toMatch(/white-space:\s*nowrap/);
    expect(body).toMatch(/overflow:\s*hidden/);
    expect(body).toMatch(/text-overflow:\s*ellipsis/);
  });
  it('N7b: ggwGgEntry.css holds the give-way rule inside @media (min-width: 641px)', async () => {
    const css = (await readSource('src/styles/ggwGgEntry.css')).replace(/\/\*[\s\S]*?\*\//g, '');
    const m = css.match(/@media\s*\(min-width:\s*641px\)\s*\{([\s\S]*?)\}\s*\}/);
    expect(m).not.toBeNull();
    expect(m![1]).toMatch(/\.ggw-grid--fit\s+\.ggw-prov\s*>\s*\.ggw-ggentry\s*\{\s*flex:\s*0 100 auto;\s*/);
    /* and that rule lives ONLY there */
    expect(css.replace(m![0], '')).not.toMatch(/\.ggw-prov\s*>\s*\.ggw-ggentry/);
  });
  it('N7c: ggwGgEntry.css sets NO white-space, height or min-height (it must not undo the one-line rule)', async () => {
    const css = (await readSource('src/styles/ggwGgEntry.css')).replace(/\/\*[\s\S]*?\*\//g, '');
    expect(css).not.toMatch(/(^|[;{\s])(white-space|height|min-height)\s*:/);
  });
  it('N7d: the full sentence is still reachable — title = the served text, the fold rows rendered', () => {
    const block = { ...BLOCK, title: 'served-full-sentence-that-a-fitted-grid-cuts' };
    const c = mount(xxii({ block }), { compact: true, fit: true });
    expect(q(c, 'ggw-ggentry-XXII')!.getAttribute('title')).toBe('served-full-sentence-that-a-fitted-grid-cuts');
    expect(all(c, 'ggw-ggentry-row')).toHaveLength(3);
  });
  it('N8: min-width 0 on the chip and the note, no fixed width anywhere in ggwGgEntry.css', async () => {
    const css = (await readSource('src/styles/ggwGgEntry.css')).replace(/\/\*[\s\S]*?\*\//g, '');
    expect(ruleBody(css, '.ggw-ggentry')).toMatch(/min-width:\s*0/);
    expect(ruleBody(css, '.ggw-ggentry-note')).toMatch(/min-width:\s*0/);
    expect(css).not.toMatch(/(^|[;{\s])width\s*:/);
    expect(css).not.toMatch(/(^|[;{\s])(min-width|max-width)\s*:\s*[\d.]+(px|rem|em|ch|vw)/);
    expect(css).not.toMatch(/nowrap/);
  });
  it('the component imports its own stylesheet; gajjalaWatch.css is not where the chip is styled', async () => {
    expect(await readSource('src/components/GgwGgEntry.tsx')).toContain("import '../styles/ggwGgEntry.css';");
    expect(await readSource('src/styles/gajjalaWatch.css')).not.toContain('ggw-ggentry');
  });
});

describe('🎯 NEGATIVE N9: Frame still calls useGgwVpTile( exactly once', () => {
  it('one call in GajjalaWatchTile.tsx', async () => {
    const src = await readSource('src/components/GajjalaWatchTile.tsx');
    expect(src.split('useGgwVpTile(').length - 1).toBe(1);
  });
  it('the Tile swaps ONLY the compact-else branch of the time line', async () => {
    const src = await readSource('src/components/GajjalaWatchTile.tsx');
    expect(src).toContain('{compact ? <GgwProvLine row={row} /> : <GgwGgEntryLine row={row} />}');
    expect(src.split('GgwGgEntryLine').length - 1).toBe(2);   /* the import + the one mount */
  });
});
