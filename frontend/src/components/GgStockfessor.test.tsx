import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import fx from './__fixtures__/stockfessor_board_synthetic_2026_12_13.json';
import {
  GG_SF_BLOCK_KEYS, GG_SF_QUIET_KEYS, GG_SF_READ_STATES, GG_SF_TRACK_KEYS, GG_SF_TRACK_ROW_KEYS, GG_STOCKFESSOR_SUB, GG_SUBS,
  parseGgSub, type GgStockfessorBlock,
} from '../lib/gajjala';
import { GgStockfessorPanel, GgStockfessorState, ggSfQuietRows, ggSfTrackRows } from './GgStockfessor';

/* 🎓 2026-12-13 (spec stockfessor rev 5 §3.6 / §3.8, WP-6 sf-fe-tab) — Ajay 2026-12-13 (HIS Q1 "Own nightly list"): his
 * day-2 continuation on any previous-session runner of our own nightly list.
 *
 * The panel and the read-state line on their own, from the SYNTHETIC fixture (test data shaped by the frozen §3.6 keys —
 * never a served payload). Pinned: every served string printed as handed; ONLY the title outside a fold; every fold closed
 * by default; the 🏁 table and the quiet list render from the block; each read_state prints its own served line.
 * NEGATIVES: no "%" in the 🏁 table (a row's extra keys are never read); a null block → nothing (the board's gg-empty
 * prints the fault words); unread / no_list never say "No runner" even with an empty_text served beside them; an unknown
 * read_state prints nothing new; junk values print nothing; no "bounce". Shadow. UNMEASURED. */

const F: any = fx;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const OK: GgStockfessorBlock = F.block;

function mount(block: unknown) {
  return render(<MemoryRouter><GgStockfessorPanel block={block as GgStockfessorBlock} /></MemoryRouter>);
}
const inClosedFold = (el: Element) => {
  const d = el.closest('details');
  return !!d && !(d as HTMLDetailsElement).open;
};

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

describe('🎓 the frozen keys + the off-strip sub', () => {
  it('the fixture carries exactly the §3.6 keys (block, quiet, track, track rows); read states == the frozen tuple', () => {
    expect([...GG_SF_BLOCK_KEYS]).toEqual(F.block_keys);
    expect(Object.keys(OK)).toEqual([...GG_SF_BLOCK_KEYS]);
    for (const r of OK.quiet!) expect(Object.keys(r)).toEqual([...GG_SF_QUIET_KEYS]);
    expect(Object.keys(OK.track!)).toEqual([...GG_SF_TRACK_KEYS]);
    for (const r of OK.track!.rows!) expect(Object.keys(r)).toEqual([...GG_SF_TRACK_ROW_KEYS]);
    expect([...GG_SF_READ_STATES]).toEqual(['ok', 'unread', 'fault', 'off', 'no_list']);
    for (const [, b] of Object.entries(F.read_states)) expect(Object.keys(b as object).sort()).toEqual([...GG_SF_BLOCK_KEYS].sort());
  });

  it('NEGATIVE: the sub is OFF the 🚩 strip — ?sub=stockfessor resolves to the default sub', () => {
    expect(GG_STOCKFESSOR_SUB).toBe('stockfessor');
    expect(GG_SUBS.map((s) => s.key)).not.toContain('stockfessor');
    expect(parseGgSub('stockfessor')).not.toBe('stockfessor');
  });
});

describe('🎓 GgStockfessorPanel — the served words, the title alone on the landing', () => {
  it('every served string printed as handed', () => {
    mount(OK);
    expect(screen.getByTestId('gg-sf-title').textContent).toBe(OK.title);
    expect(screen.getByTestId('gg-sf-info-summary').textContent).toBe(OK.rule_label);
    for (const [id, v] of [['gg-sf-day', OK.day_text], ['gg-sf-counts', OK.counts_text], ['gg-sf-rule-text', OK.rule_text],
      ['gg-sf-sources', OK.sources_text], ['gg-sf-honesty', OK.honesty_text]] as const) {
      expect(screen.getByTestId(id).textContent).toBe(v);
    }
    const tr = OK.track!;
    expect(screen.getByTestId('gg-sf-track-head').textContent).toBe(tr.head_text);
    expect(screen.getByTestId('gg-sf-track-summary').textContent).toBe(tr.summary_text);
    expect(screen.getByTestId('gg-sf-track-span').textContent).toBe(tr.span_text);
    expect(screen.getByTestId('gg-sf-track-rule').textContent).toBe(tr.rule_text);
    tr.rows!.forEach((r, i) => {
      for (const k of GG_SF_TRACK_ROW_KEYS) expect(screen.getByTestId(`gg-sf-track-${k}-${i}`).textContent).toBe(r[k]);
    });
    expect(screen.getByTestId('gg-sf-quiet-summary').textContent).toBe(OK.quiet_summary);
    for (const q of OK.quiet!) {
      const row = screen.getByTestId(`gg-sf-row-${q.symbol}`);
      expect(row.textContent).toBe(`${q.symbol}${q.text}`);
      expect(row.getAttribute('data-why')).toBe(q.why);
    }
    expect(screen.getByTestId('gg-sf-link-NXL').getAttribute('href')).toContain('/sepa/NXL');
    expect(screen.getByTestId('gg-sf-plain-BDIS').textContent).toBe('BDIS');   // no served href → plain symbol
  });

  it('ONLY the title is outside a fold; every fold is CLOSED by default', () => {
    const { container } = mount(OK);
    const title = screen.getByTestId('gg-sf-title');
    expect(title.closest('details')).toBeNull();
    const folds = [...container.querySelectorAll('details')];
    expect(folds.map((d) => d.getAttribute('data-testid'))).toEqual(['gg-sf-info', 'gg-sf-track', 'gg-sf-quiet']);
    for (const d of folds) expect((d as HTMLDetailsElement).open).toBe(false);
    for (const el of container.querySelectorAll('[data-testid^="gg-sf-"]')) {
      const id = el.getAttribute('data-testid')!;
      if (id === 'gg-sf-title' || id === 'gg-sf-read') continue;
      if (el.tagName === 'DETAILS' || el.tagName === 'SUMMARY') continue;
      expect(inClosedFold(el), id).toBe(true);
    }
    expect(screen.queryByTestId('gg-sf-read')).toBeNull();   // ok with runners → no read-state line
  });

  it('NEGATIVE: no "%" in the rendered 🏁 table — a row\'s extra keys (a pct, an r) are never read', () => {
    const b = clone(OK) as any;
    b.track.rows[0].pct = 12.5;
    b.track.rows[0].r = '1.6R · +12.5%';
    b.track.rows[1].best_pct = '+30%';
    mount(b);
    const table = screen.getByTestId('gg-sf-track-table');
    expect(table.textContent).not.toContain('%');
    expect(table.textContent).not.toContain('12.5');
    expect(screen.getByTestId('gg-sf-track').textContent).not.toContain('%');
  });

  it('an empty 🏁 → its served empty_text inside the closed fold, no table', () => {
    const b = clone(OK) as any;
    b.track.rows = [];
    mount(b);
    expect(screen.queryByTestId('gg-sf-track-table')).toBeNull();
    const e = screen.getByTestId('gg-sf-track-empty');
    expect(e.textContent).toBe(b.track.empty_text);
    expect(inClosedFold(e)).toBe(true);
  });

  it('NEGATIVE: a null / absent / non-object block draws nothing', () => {
    for (const v of [null, undefined, 'x', 5, []]) {
      const { container, unmount } = mount(v);
      expect(container.innerHTML).toBe('');
      unmount();
    }
    const { container } = render(<GgStockfessorState block={null} />);
    expect(container.innerHTML).toBe('');
  });

  it('NEGATIVE: junk values print nothing — numbers, "", null, a quiet row without a symbol, a non-object row', () => {
    const b = clone(OK) as any;
    b.title = 5; b.day_text = ''; b.counts_text = null; b.rule_label = NaN; b.honesty_text = '   ';
    b.quiet = [{ symbol: '', text: 'no symbol' }, 'junk', null, { symbol: 'OKAY', href: null, text: 7, why: null }];
    b.track = { head_text: null, rows: [null, 'junk', { date: 3, symbol: 'YSXT' }] };
    const { container } = mount(b);
    expect(screen.queryByTestId('gg-sf-title')).toBeNull();
    expect(screen.queryByTestId('gg-sf-day')).toBeNull();
    expect(screen.queryByTestId('gg-sf-counts')).toBeNull();
    expect(screen.queryByTestId('gg-sf-honesty')).toBeNull();
    expect(screen.getByTestId('gg-sf-info-summary').textContent).toBe('ⓘ');
    expect(ggSfQuietRows(b).map((r) => r.symbol)).toEqual(['OKAY']);
    expect(screen.getByTestId('gg-sf-row-OKAY').textContent).toBe('OKAY');
    expect(ggSfTrackRows(b.track)).toHaveLength(1);
    expect(screen.getByTestId('gg-sf-track-date-0').textContent).toBe('');
    expect(screen.getByTestId('gg-sf-track-symbol-0').textContent).toBe('YSXT');
    for (const bad of ['NaN', 'undefined', 'null', '[object Object]']) expect(container.textContent).not.toContain(bad);
  });
});

describe('🎓 GgStockfessorState — the ONE served read-state line', () => {
  const WANT: Record<string, string> = {
    ok_empty: 'empty_text', unread: 'unread_text', fault: 'fault_text', off: 'off_text', no_list: 'no_list_text',
  };
  for (const [k, key] of Object.entries(WANT)) {
    it(`read_state ${k} → its served ${key}, under the title, outside the folds`, () => {
      const b = F.read_states[k];
      mount(b);
      const line = screen.getByTestId('gg-sf-read');
      expect(line.textContent).toBe(b[key]);
      expect(line.closest('details')).toBeNull();
      expect(screen.getByTestId('gg-sf-title').compareDocumentPosition(line) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    });
  }

  it('NEGATIVE: unread / no_list never show "No runner" — even with an empty_text served beside them', () => {
    for (const k of ['unread', 'no_list', 'fault', 'off']) {
      const b = { ...clone(F.read_states[k]), empty_text: F.read_states.ok_empty.empty_text };
      const { container, unmount } = mount(b);
      expect(container.textContent).not.toContain('No runner');
      unmount();
    }
  });

  it('NEGATIVE: an unknown read_state prints nothing new (no guessed line, no "No runner")', () => {
    for (const rs of ['later', '', null, 3]) {
      const b = { ...clone(F.read_states.ok_empty), read_state: rs };
      const { container, unmount } = mount(b);
      expect(screen.queryByTestId('gg-sf-read')).toBeNull();
      expect(container.textContent).not.toContain('No runner');
      unmount();
    }
  });

  it('NEGATIVE: a read state whose served text is missing prints nothing', () => {
    mount({ ...clone(F.read_states.unread), unread_text: null });
    expect(screen.queryByTestId('gg-sf-read')).toBeNull();
  });
});

describe('🎓 words', () => {
  it('NEGATIVE: no "bounce" in any rendered block nor in the component source', async () => {
    for (const b of [OK, ...Object.values(F.read_states)]) {
      const { container, unmount } = mount(b);
      expect(container.textContent!.toLowerCase()).not.toContain('bounce');
      unmount();
    }
    expect((await readSource('src/components/GgStockfessor.tsx')).toLowerCase()).not.toContain('bounce');
  });
});
