import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { LukShortResearch } from './LukShortResearch';
import { LukTrackRecord } from './LukTrackRecord';
import { LUK_SR_PATH } from '../lib/lukShortResearch';
import type { LukTrackRecord as LukTr } from '../lib/luk';
import src from './LukShortResearch.tsx?raw';

/* 🔬 The short research fold on 🏁 ↓ (2026-12-27, spec luk_short §3.9 / §4 E). Invented names and numbers.
 * NEGATIVES: no served key → the page is the same DOM and asks nothing; closed → no GET; junk → nothing drawn; a
 * difference never without its closed-only words; Why / Chart never navigate; no FE subtraction across the blocks. */

const LINK = { path: LUK_SR_PATH, label: '🔬 Short research' };
const ID = '2026-12-23|ZZQA|pullback_short|aplus';
const cells = (mean: string) => ({ n_text: '4', mean_text: mean, marked_text: '-0.41R', cost_text: '-0.62R', stop_text: '2' });
const table = (exit: string) => ({
  blocks: [
    { title: 'As the ledger graded it', rows: [{ key: 'today', label: 'Current rule', ...cells('-1.11R') },
      { key: 'context', label: 'Fits the context', ...cells('-1.02R') }, { key: 'any_volume', label: 'Fits, any volume', ...cells('-1.07R') },
      { key: 'rejected', label: 'Rejected', ...cells('-1.27R') }] },
    { title: 'Same bars, replayed', rows: [{ key: 'base_replay', label: 'Current rule, replayed', ...cells('-1.31R') }, { key: 'exit', label: 'Exit only', ...cells(exit) }] },
  ],
  diffs: [
    { key: 'diff_exit', label: 'Exit only', text: '+0.21R over 4, with open', few_text: 'too few days: 2 of 10', range_text: null, closed_text: 'closed only: +0.33R over 3, 1 still open left out', more_text: '+0.11R after assumed costs, spread not included' },
    { key: 'diff_context', label: 'Context', text: '+9.99R over 1', range_text: null, closed_text: null, more_text: '+8.88R after' },
  ],
  note: 'after assumed costs, spread not included',
});
const PAYLOAD = {
  title: '🔬 Short research', sample_text: 'Illustration: 4 shorts, 2 days, 1 week. Not proof.',
  holdout_text: 'Exit: forward from 12-28, 0 so far · Context: not counting yet, the recorder is off',
  variants: [{ key: 'base_replay', label: 'Current rule, replayed', primary: false }, { key: 'third_low', label: '⅓ at the prior low', primary: false },
    { key: 'weakness_3', label: 'Into weakness, 3-day limit', primary: true }],
  variant_default: 'weakness_3',
  tables: { third_low: { illustration: table('-0.77R') }, weakness_3: { illustration: table('-0.55R'), holdout: table('+0.05R') } },
  by_rule: [{ label: '$100M a day', failed_text: 'failed 3', unknown_text: 'not known 0', only_text: 'only this 2' }],
  rows: [{ id: ID, symbol: 'ZZQA', date_text: 'Wed 12-23', verdict: 'rejected', verdict_text: 'Rejected: $100M a day', basis_text: 'rebuilt later',
    fill_text: 'filled 50.00 at 09:47', exits: { base_replay: { text: '-1.00R', tone: 'loss', flags_text: null },
      third_low: { text: 'still open', tone: 'open', flags_text: null },
      weakness_3: { text: '+2.90R', tone: 'win', flags_text: 'same bar: counted as the stop' } },
    why: [{ label: '$100M a day', ok: false, value: '$12M', need: '$100M', src_text: 'IDEA LUK, RULE MINE · UNMEASURED', as_of: '2026-12-22' },
      { label: 'Earnings', ok: null, value: 'not on file', need: null, src_text: null, as_of: null },
      { label: '5 sessions vs QQQ', ok: false, value: '-2%', need: null, src_text: null, as_of: null, required: false },
      { label: 'Against its sector', ok: null, value: 'x', need: 'shown only', src_text: null, as_of: null, required: false }] }],
  screen: [{ symbol: 'ZZQB', verdict_text: 'Screen only, not an entry' }],
  grid: { weakness_3: [{ spread_text: 'spread 0.25%', mean_text: '-0.80R' }], third_low: [{ spread_text: 'spread 0.25%', mean_text: '-0.99R' }] },
  parity_text: 'replay and ledger differ on 1', counts_text: "1 can't be seen", rules: ['Room: 3R · MINE · UNMEASURED'], fault: false,
};
const bar = (t: string, c: number) => ({ t, o: c, h: c + 0.4, l: c - 0.4, c, v: 100 });
const CLAIM = {
  id: ID, note: '5-minute bars', sessions: [],
  tile: { symbol: 'ZZQA', href: '/sepa/ZZQA', curves: [], bars: [bar('2026-12-23 09:50', 50), bar('2026-12-23 09:55', 49), bar('2026-12-23 10:00', 48)],
    lines: [{ price: 50, label: 'SHORT 50.00', tone: 'buy' }, { price: 50.3, label: 'STOP 50.30', tone: 'stop' }],
    markers: [{ date: '2026-12-23 09:50', kind: 'sell', label: 'short' }] },
  legs: { weakness_3: [{ bar_t: '2026-12-23 10:00', label: 'cover', text: 'all at 48.00, gap' }], third_low: [{ bar_t: '2026-12-23 09:55', label: 'third', text: 'a third at 49.00' }] },
};
let answers: { page: unknown; claim: unknown; ok: boolean };
let spy: ReturnType<typeof vi.fn>;
const Where = () => <i data-testid="where">{useLocation().pathname}</i>;
const mount = (link: unknown = LINK, span: string | null = '5d') =>
  render(<MemoryRouter initialEntries={['/chart-maps?tab=luk&sub=track_record&side=short']}><LukShortResearch link={link} span={span} /><Where /></MemoryRouter>);
const open = async () => { fireEvent.click(screen.getByTestId('luk-sr-title')); await waitFor(() => expect(screen.queryByTestId('luk-sr-loading')).toBeNull()); };

beforeEach(() => {
  answers = { page: PAYLOAD, claim: CLAIM, ok: true };
  spy = vi.fn(async (u: string) => ({ ok: answers.ok, status: answers.ok ? 200 : 404, json: async () => (String(u).includes('claim=') ? answers.claim : answers.page) }));
  vi.stubGlobal('fetch', spy);
});
afterEach(() => { vi.unstubAllGlobals(); });

describe('the entry point on 🏁', () => {
  const TR = { title: 'T', sides: [{ key: 'long', label: '↑ Long', n: 1 }, { key: 'short', label: '↓ Shorts', n: 4 }], side: 'short', side_note: 'NOTE',
    span: '5d', spans: [{ key: '5d', label: '5d' }], days: [], heads: [], views: null, empty_text: 'none' } as unknown as LukTr;
  const tr = (t: LukTr) => render(<MemoryRouter><LukTrackRecord track={t} /></MemoryRouter>);
  it('NEGATIVE: no served key (or null, or junk) → the same DOM as today and no fetch', () => {
    const a = tr(TR); const plain = a.container.innerHTML; a.unmount();
    expect(plain).not.toContain('luk-sr');
    for (const v of [null, undefined, {}, { path: '/x', label: 'y' }]) {
      const b = tr({ ...TR, short_research: v } as unknown as LukTr);
      expect(b.container.innerHTML).toBe(plain);
      b.unmount();
    }
    expect(spy).not.toHaveBeenCalled();
  });
  it('the served key draws one closed line right under the side note, before the spans; still no fetch', () => {
    tr({ ...TR, short_research: LINK });
    expect(screen.getByTestId('luk-tr-side-note').nextElementSibling).toBe(screen.getByTestId('luk-sr'));
    expect(screen.getByTestId('luk-sr').nextElementSibling).toBe(screen.getByTestId('luk-tr-spans'));
    expect(screen.getByTestId('luk-sr').textContent).toBe('🔬 Short research');
    expect(spy).not.toHaveBeenCalled();
  });
});

describe('the fold', () => {
  it('asks once, on open, with the span; closing and opening again asks nothing more', async () => {
    mount();
    expect(spy).not.toHaveBeenCalled();
    await open();
    expect(spy).toHaveBeenCalledTimes(1);
    expect(String(spy.mock.calls[0][0])).toMatch(/\/chart-maps\/luk\/short-research\?span=5d$/);
    fireEvent.click(screen.getByTestId('luk-sr-title'));
    expect(screen.queryByTestId('luk-sr-body')).toBeNull();
    await open();
    expect(spy).toHaveBeenCalledTimes(1);
  });
  it('a failed GET says so, and opening again asks again', async () => {
    answers.ok = false;
    mount();
    await open();
    expect(screen.getByTestId('luk-sr-err')).toBeInTheDocument();
    answers.ok = true;
    fireEvent.click(screen.getByTestId('luk-sr-title'));
    await open();
    expect(screen.getByTestId('luk-sr-sample')).toHaveTextContent(PAYLOAD.sample_text);
    expect(spy).toHaveBeenCalledTimes(2);
  });
  it('prints the served fault words and nothing else', async () => {
    answers.page = { fault: true, fault_text: 'could not be read just now' };
    mount();
    await open();
    expect(screen.getByTestId('luk-sr-body').textContent).toBe('could not be read just now');
  });
  it('NEGATIVE: a junk payload renders nothing inside', async () => {
    for (const junk of [null, [], 'x', {}, { variants: 'x', rows: [3] }]) {
      answers.page = junk;
      const { unmount } = mount();
      await open();
      expect(screen.getByTestId('luk-sr-body').childElementCount).toBe(0);
      unmount();
    }
  });
});

describe('the two blocks', () => {
  const illus = () => within(screen.getByTestId('luk-sr-table-illustration'));
  it('keep their titles and their own numbers; NEGATIVE: no number the payload did not carry', async () => {
    mount();
    await open();
    expect(illus().getAllByTestId('luk-sr-block-illustration').map((b) => b.querySelector('h5')!.textContent))
      .toEqual(['As the ledger graded it', 'Same bars, replayed']);
    const served = JSON.stringify(PAYLOAD);
    for (const m of (screen.getByTestId('luk-sr-body').textContent || '').match(/[+-]\d+\.\d\dR/g) || []) expect(served).toContain(m);
  });
  it('"Fits, any volume" sits right after "Fits the context", in the ledger block only; NEGATIVE: not served → not drawn', async () => {
    answers.page = JSON.parse(JSON.stringify(PAYLOAD).split('any_volume').join(''));
    const { unmount } = mount();
    await open();
    expect(illus().getByTestId('luk-sr-cell-illustration-context')).toBeInTheDocument();
    expect(illus().queryByText('Fits, any volume')).toBeNull();
    unmount();
    answers.page = PAYLOAD;
    mount();
    await open();
    const line = illus().getByTestId('luk-sr-cell-illustration-any_volume');
    expect(line).toHaveTextContent('Fits, any volume');
    expect(line).toHaveTextContent('-1.07R');
    expect(line.previousElementSibling).toBe(illus().getByTestId('luk-sr-cell-illustration-context'));
    expect(illus().getAllByTestId('luk-sr-block-illustration')[1].textContent).not.toContain('any volume');
  });
  it('a difference shows with its closed-only words and the count left out; too few days instead of a range; never bold', async () => {
    mount();
    await open();
    const d = illus().getByTestId('luk-sr-diff-illustration-diff_exit');
    expect(d.textContent).toBe('Exit only: too few days: 2 of 10 · +0.21R over 4, with open closed only: +0.33R over 3, 1 still open left out');
    expect(d.querySelector('b, strong')).toBeNull();
  });
  it('NEGATIVE: a difference with no closed-only words is not shown', async () => {
    mount();
    await open();
    expect(screen.queryByTestId('luk-sr-diff-illustration-diff_context')).toBeNull();
    expect(screen.getByTestId('luk-sr-body').textContent).not.toMatch(/\+9\.99R|\+8\.88R/);
  });
  it('the rest of a difference sits under ⓘ, named by its set; NEGATIVE: not on the line, and nothing served → no line', async () => {
    mount();
    await open();
    const info = within(screen.getByTestId('luk-sr-info'));
    expect(info.getByTestId('luk-sr-more-illustration-diff_exit').textContent).toBe('Exit only, illustration: +0.11R after assumed costs, spread not included');
    expect(info.getByTestId('luk-sr-more-holdout-diff_exit')).toHaveTextContent('Exit only, forward: ');
    expect(screen.getByTestId('luk-sr-table-illustration')).not.toHaveTextContent('+0.11R');
    fireEvent.click(screen.getByTestId('luk-sr-variant-third_low'));
    expect(info.queryByTestId('luk-sr-more-holdout-diff_exit')).toBeNull();
  });
  it('the forward set is its own fold under its own words, never in the first table', async () => {
    mount();
    await open();
    const h = screen.getByTestId('luk-sr-holdout') as HTMLDetailsElement;
    expect(h.open).toBe(false);
    expect(h).toHaveTextContent('the recorder is off');
    expect(within(h).getByTestId('luk-sr-cell-holdout-exit')).toHaveTextContent('+0.05R');
    expect(illus().queryByText('+0.05R')).toBeNull();
  });
  it('a chip switches the table, the claim and the spreads; no GET; NEGATIVE: the address does not move', async () => {
    mount();
    await open();
    expect(screen.getByTestId('luk-sr-variant-weakness_3')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId(`luk-sr-r-${ID}`)).toHaveTextContent('-1.00R → +2.90R');
    expect(screen.getByTestId('luk-sr-grid')).toHaveTextContent('-0.80R');
    fireEvent.click(screen.getByTestId('luk-sr-variant-third_low'));
    expect(screen.getByTestId('luk-sr-cell-illustration-exit')).toHaveTextContent('-0.77R');
    expect(screen.getByTestId(`luk-sr-r-${ID}`)).toHaveTextContent('-1.00R → still open');
    expect(screen.getByTestId('luk-sr-grid')).toHaveTextContent('-0.99R');
    expect(screen.getByTestId('luk-sr-holdout-text')).toBeInTheDocument();
    expect(screen.queryByTestId('luk-sr-holdout')).toBeNull();
    expect(spy).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByTestId('luk-sr-variant-base_replay'));
    expect(screen.getByTestId(`luk-sr-r-${ID}`).textContent).toBe('-1.00R');
    expect(screen.getByTestId('where')).toHaveTextContent('/chart-maps');
  });
});

describe('a claim', () => {
  it('the ticker opens its SEPA page', async () => {
    mount();
    await open();
    const a = within(screen.getByTestId(`luk-sr-claim-${ID}`)).getByRole('link', { name: 'ZZQA' });
    expect(a.getAttribute('href')).toMatch(/^\/sepa\/ZZQA(\?|$)/);
    fireEvent.click(a);
    expect(screen.getByTestId('where')).toHaveTextContent('/sepa/ZZQA');
  });
  it('Why opens the served reasons; NEGATIVE: it asks nothing and never navigates', async () => {
    mount();
    await open();
    const b = screen.getByRole('button', { name: 'Why ZZQA' });
    fireEvent.click(b);
    const w = screen.getByTestId(`luk-sr-why-${ID}`);
    for (const s of ['Rejected: $100M a day', 'rebuilt later', 'same bar: counted as the stop', '✗ $100M a day — $12M ($100M)', 'IDEA LUK, RULE MINE', '· Earnings']) {
      expect(w).toHaveTextContent(s);
    }
    expect((w.textContent || '').match(/shown only/g)).toHaveLength(1);
    expect(b.closest('a')).toBeNull();
    expect(screen.getByTestId('where').textContent).toBe('/chart-maps');
    expect(spy).toHaveBeenCalledTimes(1);
    fireEvent.click(b);
    expect(screen.queryByTestId(`luk-sr-why-${ID}`)).toBeNull();
  });
  it('Why leads with the needed rule that failed, then not known, then passed; the rest and the sources are folded', async () => {
    const why = [{ label: 'Leader', ok: true, value: 'v', src_text: 'SRC-A', as_of: '2026-12-22', required: true },
      { label: 'Sign', ok: false, value: 'none', need: 'shown only', src_text: 'SRC-B', required: false },
      { label: 'Earnings', ok: null, required: true }, { label: 'Volume', ok: false, value: '$2M', need: '$100M', required: true },
      { label: 'Good sign', ok: true, need: 'any', required: false }];
    answers.page = { ...PAYLOAD, rows: [{ ...PAYLOAD.rows[0], why }] };
    mount();
    await open();
    fireEvent.click(screen.getByRole('button', { name: 'Why ZZQA' }));
    const needed = screen.getByTestId(`luk-sr-needed-${ID}`);
    expect(Array.from(needed.children).map((c) => [c.textContent, c.className]))
      .toEqual([['✗ Volume — $2M ($100M)', 'luk-miss'], ['· Earnings', 'luk-unjudged'], ['✓ Leader — v', 'luk-ok']]);
    const more = screen.getByTestId(`luk-sr-more-${ID}`) as HTMLDetailsElement;
    expect(more.open).toBe(false);
    expect(Array.from(more.querySelectorAll('li')).map((c) => c.textContent)).toEqual(['Sign — none SRC-B', 'Good sign (any)', 'Leader: SRC-A · 2026-12-22']);
    // NEGATIVE: a row nobody asked is never red or green, and has no cross or tick
    expect(more.querySelector('.luk-miss, .luk-ok')).toBeNull();
    expect(more.textContent).not.toMatch(/[✗✓]/);
  });
  it('NEGATIVE: nothing shown only and no source → no inner fold', async () => {
    answers.page = { ...PAYLOAD, rows: [{ ...PAYLOAD.rows[0], why: [{ label: 'Volume', ok: false }] }] };
    mount();
    await open();
    fireEvent.click(screen.getByRole('button', { name: 'Why ZZQA' }));
    expect(screen.queryByTestId(`luk-sr-more-${ID}`)).toBeNull();
  });
  it('Chart asks for that one claim and marks the exits of the picked variant only; it never navigates', async () => {
    mount();
    await open();
    fireEvent.click(screen.getByRole('button', { name: 'Chart ZZQA' }));
    const c = await screen.findByTestId(`luk-sr-chart-${ID}`);
    expect(String(spy.mock.calls[1][0])).toContain(`${LUK_SR_PATH}?claim=${encodeURIComponent(ID)}`);
    expect(c.querySelector('svg')).not.toBeNull();
    expect(c.querySelector('a')).toBeNull();
    expect(c.querySelector('path.pc-vol-sma')).toBeNull();
    expect(c).toHaveTextContent('cover');
    expect(c).toHaveTextContent('all at 48.00, gap');
    expect(c).not.toHaveTextContent('third');
    fireEvent.click(screen.getByTestId('luk-sr-variant-third_low'));
    expect(c).toHaveTextContent('a third at 49.00');
    expect(c).not.toHaveTextContent('cover');
    expect(spy).toHaveBeenCalledTimes(2);
    expect(screen.getByTestId('where').textContent).toBe('/chart-maps');
  });
  it('NEGATIVE: junk or another claim answers → "No chart on file.", no svg', async () => {
    for (const j of [null, {}, { ...CLAIM, id: 'other' }]) {
      answers.claim = j;
      const { unmount } = mount();
      await open();
      fireEvent.click(screen.getByRole('button', { name: 'Chart ZZQA' }));
      expect(await screen.findByTestId(`luk-sr-nochart-${ID}`)).toBeInTheDocument();
      expect(screen.queryByTestId(`luk-sr-chart-${ID}`)).toBeNull();
      unmount();
    }
  });
  it('a screen name is one line under ⓘ: the ticker and its words; NEGATIVE: no Why, no Chart', async () => {
    mount();
    await open();
    const s = screen.getByTestId('luk-sr-screen');
    expect(screen.getByTestId('luk-sr-info')).toContainElement(s);
    expect(s).toHaveTextContent('ZZQB Screen only, not an entry');
    expect(within(s).getByRole('link').getAttribute('href')).toMatch(/^\/sepa\/ZZQB/);
    expect(within(s).queryByRole('button')).toBeNull();
  });
});

describe('📱 430 px and the words', () => {
  async function css(): Promise<string> {
    const fs = await import(/* @vite-ignore */ 'node:fs' as string);
    return fs.readFileSync(`${(globalThis as any).process.cwd()}/src/styles/luk.css`, 'utf8');
  }
  it('every table sits in the scroll box, the chips in the wrapping row, a claim is two lines', async () => {
    const { container } = mount();
    await open();
    const tables = Array.from(container.querySelectorAll('table'));
    expect(tables.length).toBe(4);
    for (const t of tables) expect(t.parentElement!.className).toBe('gg-tr-scroll');
    expect(screen.getByTestId('luk-sr-variants').className).toMatch(/\bluk-chip-row\b/);
    expect(Array.from(screen.getByTestId(`luk-sr-claim-${ID}`).children).map((c) => c.className)).toEqual(['luk-sr-l1', 'luk-sr-l2']);
    for (const el of Array.from(container.querySelectorAll('[style]'))) expect(el.getAttribute('style')).not.toMatch(/width|nowrap|overflow/);
  });
  it('the fold never exceeds its column; the long verdict is the one part of a claim line that shrinks', async () => {
    const s = await css();
    expect(s).toMatch(/\.luk-sr, \.luk-sr-body \{ min-width: 0; max-width: 100%; \}/);
    expect(s).toMatch(/\.luk-sr-l1 > \.luk-sr-verdict \{[^}]*min-width: 0;[^}]*text-overflow: ellipsis/);
    expect(s).toMatch(/\.luk-sr-r \{[^}]*min-width: 0;[^}]*overflow-wrap: anywhere/);
  });
  it('the comparison table drops the global 1400 px width and breaks between words, so its six columns fit a phone', async () => {
    const fs = await import(/* @vite-ignore */ 'node:fs' as string);
    const house = fs.readFileSync(`${(globalThis as any).process.cwd()}/src/styles.css`, 'utf8');
    expect(house).toMatch(/table \{[^}]*min-width: 1400px/);
    const s = await css();
    expect(s).toMatch(/\n\.luk-sr-table \{ min-width: 0; \}/);
    const rule = /\n([^\n]*\.luk-sr-table td:first-child) \{([^}]*)\}/.exec(s)!;
    for (const x of ['th', 'td', 'td:first-child']) expect(rule[1].split(', ')).toContain(`.gg-tr-scroll .luk-sr-table ${x}`);
    expect(rule[2]).toMatch(/white-space: normal; overflow-wrap: normal; word-break: normal;/);
    const { container } = mount();
    await open();
    for (const t of Array.from(container.querySelectorAll('table'))) expect(t).toHaveClass('luk-sr-table');
  });
  it('NEGATIVE: the component does no arithmetic on a served number and says neither banned word', () => {
    expect(src).not.toMatch(/toFixed|parseFloat|Math\.|Number\(/);
    expect(src).not.toMatch(/bounc|\bedge\b/i);
    expect(src).not.toMatch(/dangerouslySetInnerHTML/);
  });
});
