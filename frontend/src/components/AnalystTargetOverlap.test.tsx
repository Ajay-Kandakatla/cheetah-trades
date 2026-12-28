/* The 📏 High ADR overlap pieces (2026-12-27, follow-up spec §3.4 / §4): each limit as the server judged it, and the form.
 * NEGATIVES: an unknown limit and the split record never print ✓, whatever is served; a value on the wrong side of a limit
 * changes nothing here; only changed limits are sent. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render } from '@testing-library/react';
import type { AttAsk, AttOverlap, AttOverlapHead, AttParams } from '../lib/analystTargetsTab';
import { AttLegs, OverlapControls } from './AnalystTargetOverlap';

afterEach(cleanup);
const leg = (key: string, state: string, text: string | null, over: Record<string, unknown> = {}) => ({
  key, label: key, state, value: 1, text, source: `${key} source`, as_of: '2026-12-20', why: null, ...over });
const OV: AttOverlap = {
  group: 'unknown',
  legs: [
    leg('score', 'pass', '100/100, limit exactly 100'),
    leg('adr', 'unknown', '6.64% on the High ADR tab · 5.17% from our stored bars', { why: 'the two ADR figures fall on different sides of the limit' }),
    leg('price', 'pass', '$4.53', { as_of: '2026-12-24T13:50:00-05:00' }),
    leg('cap', 'fail', '$2.6B, read 2026-11-09 (48 days ago), not today’s'),
    leg('target', 'pass', '27.9% of the mean target $16.25; currency not on file'),
    leg('basis', 'none_found', 'no split on record from 2026-09-22 to 2026-12-27; not proven'),
  ],
  action: { day: '2026-08-02', age_days: 147, firm: 'Needham', old: true, text: 'latest single-firm action 2026-08-02, Needham (147 days), over 90 days old' },
  missing: ['ADR'],
};
const at = (c: HTMLElement, k: string) => c.querySelector(`[data-leg="${k}"]`)!;
const mark = (c: HTMLElement, k: string) => at(c, k).querySelector('.att-leg-mark')!.textContent;

describe('AttLegs', () => {
  it('each limit: mark, spoken word, label, value, source and whole day; the reason of an undecided one', () => {
    const { container: c } = render(<AttLegs overlap={OV} />);
    expect(['score', 'adr', 'price', 'cap', 'target', 'basis'].map((k) => mark(c, k))).toEqual(['✓', '?', '✓', '✗', '✓', '○']);
    expect(at(c, 'score').textContent).toBe('✓pass: score: 100/100, limit exactly 100score source · 2026-12-20');
    expect(at(c, 'adr').textContent).toContain('the two ADR figures fall on different sides of the limit');
    expect(at(c, 'price').textContent).toContain('price source · 2026-12-24');
    expect(at(c, 'price').querySelector('small')!.getAttribute('title')).toBe('2026-12-24T13:50:00-05:00');
    expect(at(c, 'basis').querySelector('.sr-only')!.textContent).toBe('no split on record, not proven: ');
    expect(c.querySelector('[data-missing]')!.textContent).toBe('Missing: ADR');
  });

  it('the action line sits under the target limit only, flagged when old and plain when not', () => {
    const { container: c, rerender } = render(<AttLegs overlap={OV} />);
    expect(at(c, 'target').querySelector('[data-action-old]')!.textContent).toBe(OV.action!.text);
    expect(c.querySelectorAll('[data-action-old]')).toHaveLength(1);
    rerender(<AttLegs overlap={{ ...OV, action: { ...OV.action, old: false, text: 'latest single-firm action 2026-12-20, Needham (7 days)' } }} />);
    expect(at(c, 'target').textContent).toContain('2026-12-20, Needham (7 days)');
    expect(c.querySelector('[data-action-old]')).toBeNull();
    rerender(<AttLegs overlap={{ ...OV, action: null }} />);
    expect(at(c, 'target').textContent).toContain('latest single-firm action unknown');
  });

  it('NEG: the split record never prints ✓ or ✗, and an unknown or odd state of any limit never prints ✓', () => {
    for (const state of ['pass', 'fail', 'ok', 'unknown', '', null] as any[]) {
      const { container: c } = render(<AttLegs overlap={{ legs: [leg('basis', state, 'words')] }} />);
      expect(mark(c, 'basis')).toBe('?');
      cleanup();
    }
    for (const state of ['unknown', 'none_found', 'PASS', null, true] as any[]) {
      const { container: c } = render(<AttLegs overlap={{ legs: [leg('cap', state, 'words')] }} />);
      expect(c.innerHTML).not.toMatch(/✓|✗|○/);
      cleanup();
    }
  });

  it('NEG: the served state decides, not the value; no block and bare legs read unknown, nothing unprintable', () => {
    const { container: c } = render(<AttLegs overlap={{ legs: [leg('cap', 'pass', null, { value: 9e12 }), leg('price', 'fail', null, { value: 0.01 })] }} />);
    expect([mark(c, 'cap'), mark(c, 'price')]).toEqual(['✓', '✗']);
    cleanup();
    expect(render(<AttLegs />).container.textContent).toBe('limits unknown');
    cleanup();
    const b = render(<AttLegs overlap={{ legs: [{ key: 'score' }, null as any] }} />).container;
    expect(b.textContent).toBe('?unknown: unknownno day on file');
    expect(b.innerHTML).not.toMatch(/NaN|undefined|null/);
  });
});

const HEAD: AttOverlapHead = {
  honesty: 'A research filter on stored numbers (served).', line: '1 name meets the five limits, split basis not proven (served)',
  target_field: 'mean', ignored: [],
  limits: [['score', 'ov_score', 'Sales Confidence', 71], ['adr', 'ov_adr', 'ADR', 7], ['price', 'ov_price', 'price', 13], ['cap', 'ov_cap', 'market cap', 3e9],
    ['ratio', 'ov_ratio', 'price against target', 0.4]].map(([key, param, label, n]) => ({ key, param, label, value: n, default: n, text: `${label} limit (served)` }) as any),
};
const form = (head: AttOverlapHead = HEAD, params: AttParams = {}) => {
  const sent = vi.fn<(c: AttAsk) => void>();
  const r = render(<OverlapControls head={head} params={params} onChange={sent} />);
  const clean = (i = 0) => Object.fromEntries(Object.entries(sent.mock.calls[i][0]).filter(([, v]) => v !== undefined));
  const type = (label: string, value: string) => fireEvent.change(r.getByLabelText(label), { target: { value } });
  return { ...r, sent, clean, type };
};

describe('OverlapControls', () => {
  it('the served sentences, a closed form, five number inputs with the served values, and mean / median', () => {
    const r = form();
    expect(r.getByTestId('att-overlap-line').textContent).toBe(HEAD.line);
    expect(r.getByTestId('att-overlap-honesty').textContent).toBe(HEAD.honesty);
    expect((r.getByTestId('att-limits') as HTMLDetailsElement).open).toBe(false);
    const inputs = Array.from(r.container.querySelectorAll('input'));
    expect(inputs.map((i) => [i.type, i.value])).toEqual([['number', '71'], ['number', '7'], ['number', '13'], ['number', '3000000000'], ['number', '0.4']]);
    expect(Array.from(r.container.querySelectorAll('option')).map((o) => o.textContent)).toEqual(['mean', 'median']);
    expect(r.queryByTestId('att-overlap-ignored')).toBeNull();
  });

  it('Apply sends only the limits he changed', () => {
    const r = form();
    r.type('ADR', '8');
    r.type('Target used', 'median');
    fireEvent.click(r.getByText('Apply'));
    expect(r.sent).toHaveBeenCalledTimes(1);
    expect(r.clean()).toEqual({ ov_adr: '8', ov_target: 'median' });
  });

  it('a limit changed earlier is kept, one put back to its default or blanked is dropped', () => {
    const head = { ...HEAD, limits: HEAD.limits.map((l) => (l.key === 'adr' ? { ...l, value: 8 } : l.key === 'price' ? { ...l, value: 9 } : l)) };
    const r = form(head, { ov_adr: '8', ov_price: '9' });
    r.type('price', '13.0');
    r.type('market cap', '');
    fireEvent.click(r.getByText('Apply'));
    expect(r.clean()).toEqual({ ov_adr: '8' });
    expect('ov_price' in r.sent.mock.calls[0][0] && 'ov_cap' in r.sent.mock.calls[0][0]).toBe(true);
  });

  it('Back to the defaults sends none, and names every limit so an earlier one is dropped', () => {
    const r = form(HEAD, { ov_adr: '8', ov_target: 'median' });
    fireEvent.click(r.getByText('Back to the defaults'));
    expect(r.clean()).toEqual({});
    expect(Object.keys(r.sent.mock.calls[0][0]).sort()).toEqual(['ov_adr', 'ov_cap', 'ov_price', 'ov_ratio', 'ov_score', 'ov_target']);
  });

  it('a new answer refills the form', () => {
    const r = form();
    r.type('ADR', '9');
    r.rerender(<OverlapControls head={{ ...HEAD, target_field: 'median', limits: HEAD.limits.map((l) => (l.key === 'adr' ? { ...l, value: 12 } : l)) }} params={{}} onChange={() => {}} />);
    expect((r.getByLabelText('ADR') as HTMLInputElement).value).toBe('12');
    expect((r.getByLabelText('Target used') as HTMLSelectElement).value).toBe('median');
  });

  it('a limit that was not used is named in the served words', () => {
    expect(form({ ...HEAD, ignored: ['market cap limit', 'mean or median choice'] }).getByTestId('att-overlap-ignored').textContent)
      .toBe('not used: market cap limit, mean or median choice');
  });
});
