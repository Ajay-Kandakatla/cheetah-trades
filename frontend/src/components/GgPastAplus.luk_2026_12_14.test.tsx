import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter, Link } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ggHref } from '../lib/gajjala';
import { withSource } from '../lib/navSource';

/* 🅰️ 2026-12-14 (spec lukaplus §3.4 / §4 fe-page) — the past-A+ page's own two pieces when another A+ system's names are
 * on the page: the panel's two served source lines; the list split by the served `section` into today's fold and one fold
 * per served other system, each with its served fault / partial lines, served summary, open only on the boolean true; the
 * served source chip right after the symbol; a both-name's served `other_text` in its own span, its `text` untouched.
 * Payloads are hand-built from the frozen keys (no quote, no word of the build is typed here — every string is a stand-in).
 * NEGATIVES: no served `others` and no served `src_text` → today's DOM node for node (a copy of today's two renderers is
 * the reference, incl. the 12-13 real fixture); `open` "true" / 1 / null stays closed; an unknown / absent section stays in
 * today's fold; `others` not an array / an entry without a key / junk → nothing printed; the fault line prints with no row
 * at all; the last-resort payload (one fault entry, no `src_text` anywhere) draws the fault line and today's DOM otherwise;
 * `partial_text` / `other_text` print only as served strings; a both name is drawn once; the source types no system word,
 * no tag and no b-word. UNMEASURED. */

vi.mock('./GgWatchButton', () => ({
  GgWatchButton: ({ symbol }: any) => <button type="button" data-testid={`ggw-card-btn-${symbol}`}>w</button>,
}));

import { GgPastAplusPanel, GgPastAplusState, ggPastAplusOthers } from './GgPastAplus';
import { GgSfChip } from './GgSfChip';
import { GgWatchButton } from './GgWatchButton';

async function readSource(rel: string): Promise<string | null> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  const p = `${root}/${rel}`;
  return fs.existsSync(p) ? fs.readFileSync(p, 'utf8') : null;
}
const code = (src: string) => src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/[^\n]*/g, '$1');
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

/* ---- today's two renderers, copied verbatim from GgPastAplus.tsx as of 2026-12-13 — the node-for-node reference ---- */
function sT(v: unknown): v is string { return typeof v === 'string' && v.trim() !== ''; }
function TLine({ v, testid, cls = 'gg-dv-line gg-muted' }: { v: unknown; testid: string; cls?: string }) {
  if (!sT(v)) return null;
  return <p className={cls} data-testid={testid}>{v}</p>;
}
function todayRows(block: any): any[] {
  const rows = block && typeof block === 'object' && Array.isArray(block.quiet) ? block.quiet : [];
  return rows.filter((r: any) => !!r && typeof r === 'object' && sT(r.symbol));
}
function TodayPanel({ block }: { block: any }) {
  if (!block || typeof block !== 'object') return null;
  return (
    <section className="gg-dv" data-testid="gg-pa">
      {sT(block.title) ? <h3 className="gg-dv-title" data-testid="gg-pa-title">{block.title}</h3> : null}
      <TLine v={block.window_text} testid="gg-pa-window" />
      <TLine v={block.day_text} testid="gg-pa-day" />
      <TLine v={block.counts_text} testid="gg-pa-counts" />
      <TLine v={block.order_note} testid="gg-pa-order" />
      <TLine v={block.shown_text} testid="gg-pa-shown" />
      <TLine v={block.notes_fault_text} testid="gg-pa-notes-fault" cls="gg-dv-line cm-note" />
      <TLine v={block.ptag_note} testid="gg-pa-ptag-note" />
      {sT(block.rule_text) ? (
        <details className="gg-dv-rule" data-testid="gg-pa-rule">
          <summary>{sT(block.rule_label) ? block.rule_label : 'ⓘ'}</summary>
          <p className="gg-dv-line" data-testid="gg-pa-rule-text">{block.rule_text}</p>
        </details>
      ) : null}
    </section>
  );
}
function TodayState({ block, search = '', back = '/chart-maps' }: { block: any; search?: string; back?: string }) {
  if (!block || typeof block !== 'object') return null;
  const rows = todayRows(block);
  if (!rows.length) return null;
  return (
    <details className="gg-potall gg-pa-quiet" data-testid="gg-pa-quiet" open={block.quiet_open === true}>
      <summary className="gg-dv-tr-summary" data-testid="gg-pa-quiet-summary">
        {sT(block.quiet_summary) ? block.quiet_summary : '…'}
      </summary>
      <ul className="gg-potall-rows" data-testid="gg-pa-rows">
        {rows.map((r: any, i: number) => {
          const sym = r.symbol as string;
          const href = ggHref(r.href);
          return (
            <li key={`${sym}-${i}`} className="gg-potall-row" data-testid={`gg-pa-row-${sym}`}
                data-why={sT(r.why) ? r.why : undefined}>
              {href ? (
                <Link to={withSource(href, 'chart-maps', search)} state={{ from: back, label: 'Chart Maps' }}
                      data-testid={`gg-pa-link-${sym}`}><strong>{sym}</strong></Link>
              ) : <strong data-testid={`gg-pa-plain-${sym}`}>{sym}</strong>}
              {sT(r.text) ? <span className="gg-potall-text" data-testid={`gg-pa-text-${sym}`}>{r.text}</span> : null}
              {sT(r.ptag_text) ? (
                <span className="gg-potall-text gg-muted" data-testid={`gg-pa-ptag-${sym}`}>{r.ptag_text}</span>
              ) : null}
              <GgSfChip row={r} testid={`gg-sf-pa-${sym}`} />
              <GgWatchButton symbol={sym} />
            </li>
          );
        })}
      </ul>
    </details>
  );
}
/* ------------------------------------------------------------------------------------------------------------------- */

const html = (el: JSX.Element) => {
  const { container, unmount } = render(<MemoryRouter>{el}</MemoryRouter>);
  const h = container.innerHTML;
  unmount();
  return h;
};
const renderIn = (el: JSX.Element) => render(<MemoryRouter>{el}</MemoryRouter>);
const ids = (root: ParentNode, prefix: string) => [...root.querySelectorAll(`[data-testid^="${prefix}"]`)]
  .map((e) => e.getAttribute('data-testid'));
const follows = (a: Element, b: Element) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
afterEach(() => cleanup());

/* today's page (no other system) */
const TODAY: any = {
  title: 'T served', window_text: 'W served', day_text: 'D served', counts_text: 'C served', order_note: 'O served',
  rule_label: 'R label', rule_text: 'R text', shown_text: 'S served', notes_fault_text: null, ptag_note: 'P note served',
  empty_text: null, quiet_summary: 'Q served', quiet_open: false,
  quiet: [
    { symbol: 'AXG', href: '/sepa/AXG?tab=supply', text: 'AXG words', ptag_text: 'AXG p words', why: 'no_chart', sf_text: 'sf', sf_title: 'sf t' },
    { symbol: 'LAES', href: 'https://evil.example/x', text: 'LAES words', ptag_text: null, why: 'over_limit' },
  ],
};

/* the page with one other system ("k1") — every word a served stand-in */
const WITH: any = {
  ...clone(TODAY),
  src_counts_text: 'served src counts', src_note: 'served src note', n_gg: 3,
  quiet: [
    { symbol: 'AXG', href: '/sepa/AXG?tab=supply', text: 'AXG words', ptag_text: 'AXG p words', why: 'no_chart',
      section: 'gg', src_text: 'tagA', src_title: 'AXG src title', other_text: null },
    { symbol: 'BOTH', href: '/sepa/BOTH?tab=supply', text: 'BOTH gg words', ptag_text: 'BOTH p words', why: 'no_chart',
      section: 'gg', src_text: 'tagA tagB', src_title: 'BOTH src title', other_text: 'BOTH other pill served',
      sf_text: 'sf', sf_title: 'sf t' },
    { symbol: 'ONE', href: '/sepa/ONE?tab=supply', text: 'ONE served pill', ptag_text: null, why: 'no_chart',
      section: 'k1', src_text: 'tagB', src_title: 'ONE src title', other_text: null },
    { symbol: 'TWO', href: null, text: 'TWO served pill', ptag_text: null, why: 'over_limit',
      section: 'k1', src_text: 'tagB', src_title: 'TWO src title', other_text: null },
  ],
  others: [
    { key: 'k1', tag: 'tagB', name: 'nameB', state: 'ok', n: 3, n_only: 2, n_both: 1, n_cards: 0, n_rows: 2, n_over: 1,
      summary: 'served k1 summary', open: false, fault_text: null, empty_text: null, partial_text: null },
  ],
};

describe('🅰️ panel — the two served source lines', () => {
  it('src_counts_text then src_note, right after the counts and before the order note', () => {
    renderIn(<GgPastAplusPanel block={WITH} />);
    const order = ['gg-pa-counts', 'gg-pa-src-counts', 'gg-pa-src-note', 'gg-pa-order'].map((id) => screen.getByTestId(id));
    expect(order.map((e) => e.textContent)).toEqual(['C served', 'served src counts', 'served src note', 'O served']);
    for (let i = 1; i < order.length; i += 1) expect(follows(order[i - 1], order[i])).toBe(true);
    expect(screen.getByTestId('gg-pa-src-counts').className).toBe('gg-dv-line gg-muted');
  });

  it('NEGATIVE: NaN / number / "" / null / object source lines print nothing — and the panel is then today\'s, node for node', () => {
    for (const v of [Number.NaN, 4, '', '  ', null, undefined, {}, ['x']]) {
      const b = { ...clone(TODAY), src_counts_text: v, src_note: v };
      expect(html(<GgPastAplusPanel block={b} />)).toBe(html(<TodayPanel block={TODAY} />));
    }
  });
});

describe('🅰️ state — the split by the served section', () => {
  it('today\'s fold holds the gg rows; the other system\'s fold holds its rows, AFTER today\'s fold, with its served summary', () => {
    renderIn(<GgPastAplusState block={WITH} />);
    const gg = screen.getByTestId('gg-pa-quiet');
    const k1 = screen.getByTestId('gg-pa-other-k1') as HTMLDetailsElement;
    expect(ids(gg, 'gg-pa-row-')).toEqual(['gg-pa-row-AXG', 'gg-pa-row-BOTH']);
    expect(ids(k1, 'gg-pa-row-')).toEqual(['gg-pa-row-ONE', 'gg-pa-row-TWO']);
    expect(follows(gg, k1)).toBe(true);
    expect(k1.tagName).toBe('DETAILS');
    expect(k1.className).toBe('gg-potall gg-pa-quiet');
    expect(k1.open).toBe(false);
    expect(screen.getByTestId('gg-pa-other-summary-k1').textContent).toBe('served k1 summary');
    expect(screen.getByTestId('gg-pa-other-rows-k1').tagName).toBe('UL');
    expect(screen.getByTestId('gg-pa-quiet-summary').textContent).toBe('Q served');
    expect(document.querySelectorAll('[data-testid="gg-pa-quiet"]')).toHaveLength(1);
  });

  it('each row: symbol, then the served source chip, the served text, the other pill, the premarket span, 🎓, Watch — in that order', () => {
    renderIn(<GgPastAplusState block={WITH} />);
    const li = screen.getByTestId('gg-pa-row-BOTH');
    const kids = [...li.children].map((e) => e.getAttribute('data-testid'));
    expect(kids).toEqual(['gg-pa-link-BOTH', 'gg-src-pa-BOTH', 'gg-pa-text-BOTH', 'gg-pa-other-text-BOTH', 'gg-pa-ptag-BOTH',
      'gg-sf-pa-BOTH', 'ggw-card-btn-BOTH']);
    const chip = screen.getByTestId('gg-src-pa-BOTH');
    expect(chip.textContent).toBe('tagA tagB');
    expect(chip.getAttribute('title')).toBe('BOTH src title');
    const one = [...screen.getByTestId('gg-pa-row-ONE').children].map((e) => e.getAttribute('data-testid'));
    expect(one).toEqual(['gg-pa-link-ONE', 'gg-src-pa-ONE', 'gg-pa-text-ONE', 'ggw-card-btn-ONE']);
    expect(screen.getByTestId('gg-src-pa-TWO').textContent).toBe('tagB');
    expect(screen.getByTestId('gg-pa-plain-TWO').textContent).toBe('TWO');
  });

  it('a both-name row prints the served other_text in its OWN span; its served text is untouched; it is drawn once', () => {
    renderIn(<GgPastAplusState block={WITH} />);
    expect(screen.getByTestId('gg-pa-text-BOTH').textContent).toBe('BOTH gg words');
    const o = screen.getByTestId('gg-pa-other-text-BOTH');
    expect(o.textContent).toBe('BOTH other pill served');
    expect(o.className).toBe('gg-potall-text gg-muted');
    expect(document.querySelectorAll('[data-testid="gg-pa-row-BOTH"]')).toHaveLength(1);
    expect(screen.getByTestId('gg-pa-quiet').contains(o)).toBe(true);
  });

  it('the other fold opens on the boolean true only', () => {
    renderIn(<GgPastAplusState block={{ ...WITH, others: [{ ...WITH.others[0], open: true }] }} />);
    expect((screen.getByTestId('gg-pa-other-k1') as HTMLDetailsElement).open).toBe(true);
    expect((screen.getByTestId('gg-pa-quiet') as HTMLDetailsElement).open).toBe(false);
  });

  it('NEGATIVE: open "true" / 1 / null / undefined / "yes" / {} → the other fold stays closed', () => {
    for (const v of ['true', 1, null, undefined, 'yes', {}]) {
      renderIn(<GgPastAplusState block={{ ...WITH, others: [{ ...WITH.others[0], open: v }] }} />);
      expect((screen.getByTestId('gg-pa-other-k1') as HTMLDetailsElement).open).toBe(false);
      cleanup();
    }
  });

  it('two systems: one fold each, in the served order; a row only in its own system\'s fold', () => {
    const b = clone(WITH);
    b.quiet.push({ symbol: 'THR', href: '/sepa/THR', text: 'THR pill', section: 'k2', src_text: 'tagC' });
    b.others = [...b.others, { key: 'k2', state: 'ok', summary: 'served k2 summary' }];
    renderIn(<GgPastAplusState block={b} />);
    const k1 = screen.getByTestId('gg-pa-other-k1');
    const k2 = screen.getByTestId('gg-pa-other-k2');
    expect(follows(k1, k2)).toBe(true);
    expect(ids(k2, 'gg-pa-row-')).toEqual(['gg-pa-row-THR']);
    expect(ids(k1, 'gg-pa-row-')).toEqual(['gg-pa-row-ONE', 'gg-pa-row-TWO']);
    b.others = [b.others[1], b.others[0]];
    cleanup();
    renderIn(<GgPastAplusState block={b} />);
    expect(follows(screen.getByTestId('gg-pa-other-k2'), screen.getByTestId('gg-pa-other-k1'))).toBe(true);
  });

  it('only other rows (no gg row): no today fold, the other fold alone', () => {
    const b = { ...clone(WITH), quiet: WITH.quiet.filter((r: any) => r.section === 'k1') };
    renderIn(<GgPastAplusState block={b} />);
    expect(screen.queryByTestId('gg-pa-quiet')).toBeNull();
    expect(ids(screen.getByTestId('gg-pa-other-k1'), 'gg-pa-row-')).toEqual(['gg-pa-row-ONE', 'gg-pa-row-TWO']);
  });

  it('NEGATIVE: no served summary on the other fold → the structural fallback, never "null"', () => {
    renderIn(<GgPastAplusState block={{ ...WITH, others: [{ ...WITH.others[0], summary: null }] }} />);
    expect(screen.getByTestId('gg-pa-other-summary-k1').textContent).toBe('…');
  });

  it('NEGATIVE: a row with an unknown / absent / junk section stays in today\'s fold', () => {
    const b = clone(WITH);
    b.quiet = [
      { symbol: 'U1', text: 'u1', section: 'nope' }, { symbol: 'U2', text: 'u2' }, { symbol: 'U3', text: 'u3', section: null },
      { symbol: 'U4', text: 'u4', section: 7 }, { symbol: 'U5', text: 'u5', section: '' }, { symbol: 'U6', text: 'u6', section: 'K1' },
      { symbol: 'IN', text: 'in', section: 'k1' },
    ];
    renderIn(<GgPastAplusState block={b} />);
    expect(ids(screen.getByTestId('gg-pa-quiet'), 'gg-pa-row-')).toEqual(['U1', 'U2', 'U3', 'U4', 'U5', 'U6'].map((s) => `gg-pa-row-${s}`));
    expect(ids(screen.getByTestId('gg-pa-other-k1'), 'gg-pa-row-')).toEqual(['gg-pa-row-IN']);
  });
});

describe('🅰️ state — the served fault and partial lines', () => {
  const FAULT = { key: 'k1', tag: 'tagB', name: 'nameB', state: 'fault', fault_text: 'served k1 fault', summary: null, open: null };

  it('a fault entry → ONE fault line on the note classes, drawn even when the page has no row at all', () => {
    for (const quiet of [[], null, undefined, [null, { symbol: '' }]]) {
      const { container } = renderIn(<GgPastAplusState block={{ ...clone(TODAY), quiet, others: [FAULT] }} />);
      const f = screen.getByTestId('gg-pa-other-fault-k1');
      expect(f.tagName).toBe('P');
      expect(f.className).toBe('gg-dv-line cm-note');
      expect(f.textContent).toBe('served k1 fault');
      expect(screen.queryByTestId('gg-pa-quiet')).toBeNull();
      expect(screen.queryByTestId('gg-pa-other-k1')).toBeNull();
      expect(container.textContent).toBe('served k1 fault');
      cleanup();
    }
  });

  it('the fault line sits after today\'s fold', () => {
    renderIn(<GgPastAplusState block={{ ...clone(TODAY), others: [FAULT] }} />);
    expect(follows(screen.getByTestId('gg-pa-quiet'), screen.getByTestId('gg-pa-other-fault-k1'))).toBe(true);
  });

  it('NEGATIVE: a fault_text on an "ok" entry, or a non-string fault_text on a fault entry → no fault line', () => {
    for (const o of [{ ...FAULT, state: 'ok' }, { ...FAULT, state: 'FAULT' }, { ...FAULT, state: null },
      { ...FAULT, fault_text: null }, { ...FAULT, fault_text: 5 }, { ...FAULT, fault_text: Number.NaN }, { ...FAULT, fault_text: ' ' }]) {
      const { container } = renderIn(<GgPastAplusState block={{ ...clone(TODAY), quiet: [], others: [o] }} />);
      expect(container.innerHTML).toBe('');
      cleanup();
    }
  });

  it('a served partial_text → ONE partial line before that system\'s fold', () => {
    renderIn(<GgPastAplusState block={{ ...WITH, others: [{ ...WITH.others[0], partial_text: 'served partial' }] }} />);
    const p = screen.getByTestId('gg-pa-other-partial-k1');
    expect(p.textContent).toBe('served partial');
    expect(p.className).toBe('gg-dv-line cm-note');
    expect(follows(p, screen.getByTestId('gg-pa-other-k1'))).toBe(true);
    expect(follows(screen.getByTestId('gg-pa-quiet'), p)).toBe(true);
  });

  it('NEGATIVE: partial_text a number / NaN / null / "" / object → no line, never "NaN" / "null"', () => {
    for (const v of [3, Number.NaN, null, undefined, '', '  ', {}, ['x']]) {
      const { container } = renderIn(<GgPastAplusState block={{ ...WITH, others: [{ ...WITH.others[0], partial_text: v }] }} />);
      expect(screen.queryByTestId('gg-pa-other-partial-k1')).toBeNull();
      expect(container.textContent).not.toMatch(/NaN|null|undefined/);
      cleanup();
    }
  });

  it('the LAST-RESORT payload (one fault entry, no src_text anywhere) → the fault line, and today\'s DOM otherwise', () => {
    const f3 = { ...clone(TODAY), others: [{ key: 'other', tag: '', name: 'n', state: 'fault', fault_text: 'served down line',
      n: 0, n_only: 0, n_both: 0, n_cards: 0, n_rows: 0, n_over: 0, summary: null, open: false, empty_text: null, partial_text: null }] };
    const { container } = renderIn(<GgPastAplusState block={f3} />);
    expect(screen.getByTestId('gg-pa-other-fault-other').textContent).toBe('served down line');
    expect(screen.queryAllByTestId(/^gg-src-/)).toHaveLength(0);
    const want = html(<TodayState block={TODAY} />);
    expect(container.innerHTML).toBe(`${want}<p class="gg-dv-line cm-note" data-testid="gg-pa-other-fault-other">served down line</p>`);
    cleanup();
    expect(html(<GgPastAplusPanel block={f3} />)).toBe(html(<TodayPanel block={TODAY} />));
  });
});

describe('🅰️ NEGATIVE — no served others, no served src_text → today\'s DOM node for node', () => {
  it('the hand block: state and panel equal today\'s renderers', () => {
    expect(html(<GgPastAplusState block={TODAY} />)).toBe(html(<TodayState block={TODAY} />));
    expect(html(<GgPastAplusPanel block={TODAY} />)).toBe(html(<TodayPanel block={TODAY} />));
    const open = { ...clone(TODAY), quiet_open: true, quiet_summary: null };
    expect(html(<GgPastAplusState block={open} />)).toBe(html(<TodayState block={open} />));
  });

  it('the 12-13 real fixture block: state and panel equal today\'s renderers', async () => {
    const raw = await readSource('src/components/__fixtures__/gajjala_past_aplus_2026_12_13.json');
    expect(raw).not.toBeNull();
    const pa = JSON.parse(raw as string).past_aplus;
    expect(Array.isArray(pa.quiet) && pa.quiet.length > 0).toBe(true);
    expect(html(<GgPastAplusState block={pa} />)).toBe(html(<TodayState block={pa} />));
    expect(html(<GgPastAplusPanel block={pa} />)).toBe(html(<TodayPanel block={pa} />));
  });

  it('others not an array / entries without a served key / junk → nothing new printed; their rows stay in today\'s fold', () => {
    const q = [...clone(TODAY.quiet), { symbol: 'K', text: 'k', section: 'k1' }];
    const base = { ...clone(TODAY), quiet: q };
    const want = html(<TodayState block={base} />);
    for (const others of ['x', 5, Number.NaN, {}, { key: 'k1' }, null, true,
      [null, 3, 'k1', Number.NaN, ['k1'], { key: '' }, { key: '  ' }, { key: 7 }, { key: null }, { key: Number.NaN },
        { state: 'fault', fault_text: 'keyless fault' }, { key: { k: 1 }, state: 'fault', fault_text: 'objkey fault' }]]) {
      expect(html(<GgPastAplusState block={{ ...base, others } as any} />)).toBe(want);
    }
    expect(ggPastAplusOthers({ others: 'x' } as any)).toEqual([]);
    expect(ggPastAplusOthers(null)).toEqual([]);
  });

  it('an "ok" entry with no row, no partial, no fault → nothing for it (no empty fold, no empty line)', () => {
    const b = { ...clone(TODAY), others: [{ key: 'k1', state: 'ok', summary: 'served but no rows', open: true, empty_text: 'served empty' }] };
    expect(html(<GgPastAplusState block={b} />)).toBe(html(<TodayState block={TODAY} />));
  });

  it('NEGATIVE: other_text a number / null / NaN / "" / object → no span; src_text junk → no chip; never "NaN" / "null"', () => {
    const q = [0, 1, 2, 3, 4, 5].map((i) => ({ symbol: `S${i}`, text: `s${i}`,
      other_text: [3, null, Number.NaN, '', {}, ['x']][i], src_text: [3, null, Number.NaN, '', {}, ['x']][i] }));
    const b = { ...clone(TODAY), quiet: q };
    const { container } = renderIn(<GgPastAplusState block={b} />);
    expect(screen.queryAllByTestId(/^gg-pa-other-text-/)).toHaveLength(0);
    expect(screen.queryAllByTestId(/^gg-src-pa-/)).toHaveLength(0);
    expect(container.textContent).not.toMatch(/NaN|null|undefined|object/);
    cleanup();
    expect(html(<GgPastAplusState block={b} />)).toBe(html(<TodayState block={b} />));
  });

  it('a repeated served key keeps its first entry — no row is drawn twice', () => {
    const b = { ...clone(WITH), others: [WITH.others[0], { ...WITH.others[0], summary: 'second' }] };
    renderIn(<GgPastAplusState block={b} />);
    expect(document.querySelectorAll('[data-testid="gg-pa-other-k1"]')).toHaveLength(1);
    expect(screen.getByTestId('gg-pa-other-summary-k1').textContent).toBe('served k1 summary');
    for (const s of ['AXG', 'BOTH', 'ONE', 'TWO']) expect(document.querySelectorAll(`[data-testid="gg-pa-row-${s}"]`)).toHaveLength(1);
  });
});

describe('🅰️ source guards', () => {
  it('GgPastAplus.tsx types no system word and no tag outside comments, no premarket glyph at all, never the b-word', async () => {
    const src = (await readSource('src/components/GgPastAplus.tsx')) as string;
    const c = code(src);
    expect(c).not.toMatch(/luk/i);
    expect(c).not.toMatch(/Gajjala/);
    expect(c).not.toMatch(/\u{1F6A9}|\u{1F947}/u);
    expect(src).not.toContain('\u{1F17F}');
    expect(src.toLowerCase()).not.toContain('bounce');
    expect(src).not.toMatch(/style=\{\{/);
    expect(src).not.toMatch(/import[^;]*GgTapeTags/);
  });

  it('GgPastAplus.tsx reads the served keys by name, and the fold / line testids the spec names', async () => {
    const c = code((await readSource('src/components/GgPastAplus.tsx')) as string);
    for (const k of ['src_counts_text', 'src_note', 'other_text', 'partial_text', 'fault_text', '.section', '.open === true']) {
      expect(c).toContain(k);
    }
    for (const t of ['gg-pa-src-counts', 'gg-pa-src-note', 'gg-pa-other-fault-${key}', 'gg-pa-other-partial-${key}',
      'gg-pa-other-${key}', 'gg-pa-other-summary-${key}', 'gg-pa-other-rows-${key}', 'gg-pa-other-text-${sym}', 'gg-src-pa-${sym}']) {
      expect(c).toContain(t);
    }
  });
});
