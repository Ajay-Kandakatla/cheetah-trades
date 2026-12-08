/* DepthLean — 📖 the served Book lean block under the Spread / Imbalance row (2026-12-08, spec booklean rev 2 §3.5 /
 * §4.2, WP fe-lean).
 * Ajay 2026-12-08 ~14:50 ET: "reg the order flow can you implement a bullish vs bearish signal realtime sec on sec
 * calculation based on ask vs spread." 🔴 OUTSIDE Gajjala; DISPLAY ONLY; UNMEASURED.
 * NEGATIVES: no data-side on or inside the block (C6); a null title → no title attribute; label / tag null → not
 * printed; an all-gap strip → 60 empty slots and no bar; all words null → textContent '' (the FE types no word, digit
 * or percent sign); the two lines stay in the DOM with null words (C7); up bars only on buy, down only on sell. */
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { parseDepthLean, type DepthBookLean } from '../lib/depthLean';
import { DepthLean } from './DepthLean';

const WHYS = {
  crossed: 'bid is above ask (crossed book)', locked: 'bid equals ask (locked book)',
  one_side: 'no bid or no ask showing', no_size: 'no size on the best bid or ask', gap: 'nothing sampled this second',
};
const TITLE = '🟢 buyers lean · best bid 500 vs best ask 200 only · fair price 10.0143, 71% of the way from the bid to the ask · 15:15:50 ET';

function raw(over: Record<string, unknown> = {}, nowOver: Record<string, unknown> = {}) {
  const lean: (number | null)[] = Array.from({ length: 60 }, () => null);
  const mark: string[] = Array.from({ length: 60 }, () => 'gap');
  const put = (i: number, m: string, v: number | null) => { mark[i] = m; lean[i] = v; };
  put(50, 'sell', 0.2857); put(51, 'one_side', null); put(52, 'no_size', null); put(53, 'crossed', null);
  put(54, 'locked', null); put(55, 'buy', 0.72); put(56, 'sell', 0.28); put(57, 'even', 0.5); put(58, 'buy', 0.7143);
  put(59, 'buy', 0.7143);
  return {
    label: 'Book lean', tag: 'UNMEASURED', step_s: 1, span_s: 60,
    now: {
      t: 1796760950, as_of_et: '15:15:50 ET', bid: 10.0, ask: 10.02, bid_size: 500.0, ask_size: 200.0,
      micro: 10.014286, lean: 0.7143, side: 'buy', why: null, pct: 71, text: '🟢 buyers lean',
      detail: 'best bid 500 vs best ask 200 only', title: TITLE, ...nowOver,
    },
    lean, mark, whys: { ...WHYS }, what: 'served what', honesty: 'served honesty', ...over,
  };
}
const mk = (over: Record<string, unknown> = {}, nowOver: Record<string, unknown> = {}): DepthBookLean => parseDepthLean(raw(over, nowOver))!;
const slots = (c: HTMLElement) => Array.from(c.querySelectorAll<HTMLElement>('.depth-lean-slot'));

describe('DepthLean', () => {
  it('60 slots; the served label, tag UNMEASURED, side words and sizes line printed as served', () => {
    const { container } = render(<DepthLean lean={mk()} />);
    expect(slots(container)).toHaveLength(60);
    expect(container.querySelector('.depth-lean-label')!.textContent).toBe('Book lean');
    expect(screen.getByTestId('depth-lean-tag').textContent).toBe('UNMEASURED');
    expect(screen.getByTestId('depth-lean-text').textContent).toBe('🟢 buyers lean');
    expect(screen.getByTestId('depth-lean-detail').textContent).toBe('best bid 500 vs best ask 200 only');
    expect(screen.getByTestId('depth-lean-strip').style.gridTemplateColumns).toBe('repeat(60, minmax(0, 1fr))');
  });

  it("C6: root data-lean from now.side ('none' when null), className exactly depth-lean; NEGATIVE no data-side anywhere", () => {
    const a = render(<DepthLean lean={mk()} />);
    const root = screen.getByTestId('depth-lean');
    expect(root.getAttribute('data-lean')).toBe('buy');
    expect(root.className).toBe('depth-lean');
    expect(root.hasAttribute('data-side')).toBe(false);
    expect(root.querySelectorAll('[data-side]')).toHaveLength(0);
    a.unmount();
    for (const side of ['sell', 'even'] as const) {
      const r = render(<DepthLean lean={mk({}, { side })} />);
      expect(screen.getByTestId('depth-lean').getAttribute('data-lean')).toBe(side);
      r.unmount();
    }
    render(<DepthLean lean={mk({}, { side: null, why: 'locked' })} />);
    const blank = screen.getByTestId('depth-lean');
    expect(blank.getAttribute('data-lean')).toBe('none');
    expect(blank.querySelectorAll('[data-side]')).toHaveLength(0);
  });

  it('root title = the served now.title; NEGATIVE null → no title attribute', () => {
    const a = render(<DepthLean lean={mk()} />);
    expect(screen.getByTestId('depth-lean').getAttribute('title')).toBe(TITLE);
    expect(screen.getByTestId('depth-lean-strip').getAttribute('aria-label')).toBe(TITLE);
    a.unmount();
    render(<DepthLean lean={mk({}, { title: null })} />);
    expect(screen.getByTestId('depth-lean').hasAttribute('title')).toBe(false);
  });

  it('up bars only on buy marks, down bars only on sell marks; counts equal the served mark counts', () => {
    const lean = mk();
    const { container } = render(<DepthLean lean={lean} />);
    const s = slots(container);
    const buys = lean.cells.filter((c) => c.mark === 'buy').length;
    const sells = lean.cells.filter((c) => c.mark === 'sell').length;
    expect(s.filter((x) => x.dataset.kind === 'up')).toHaveLength(buys);
    expect(s.filter((x) => x.dataset.kind === 'down')).toHaveLength(sells);
    for (const x of s) {
      if (x.dataset.kind === 'up') expect(x.dataset.mark).toBe('buy');
      if (x.dataset.kind === 'down') expect(x.dataset.mark).toBe('sell');
      if (x.dataset.mark === 'buy') expect(x.querySelector<HTMLElement>('i.depth-lean-bar')!.style.bottom).toBe('50%');
      if (x.dataset.mark === 'sell') expect(x.querySelector<HTMLElement>('i.depth-lean-bar')!.style.top).toBe('50%');
    }
  });

  it('C8: bar style bottom 50% / height 22% for buy 0.72; top 50% / height 22% for sell 0.28; 21.43% for 0.7143', () => {
    const { container } = render(<DepthLean lean={mk()} />);
    const s = slots(container);
    const up = s[55].querySelector<HTMLElement>('i.depth-lean-bar')!;
    expect(up.style.bottom).toBe('50%');
    expect(up.style.height).toBe('22%');
    expect(up.style.top).toBe('');
    const down = s[56].querySelector<HTMLElement>('i.depth-lean-bar')!;
    expect(down.style.top).toBe('50%');
    expect(down.style.height).toBe('22%');
    expect(down.style.bottom).toBe('');
    expect(s[58].querySelector<HTMLElement>('i.depth-lean-bar')!.style.height).toBe('21.43%');
  });

  it('even draws the centre tick: a bar child with no inline height', () => {
    const { container } = render(<DepthLean lean={mk()} />);
    const even = slots(container)[57];
    expect(even.dataset.kind).toBe('even');
    const tick = even.querySelector<HTMLElement>('i.depth-lean-bar')!;
    expect(tick).not.toBeNull();
    expect(tick.style.height).toBe('');
    expect(even.hasAttribute('title')).toBe(false);
  });

  it('a blank slot: data-kind blank, NO child, title = the served reason; gap: no child, title = the served gap words', () => {
    const { container } = render(<DepthLean lean={mk()} />);
    const s = slots(container);
    for (const [i, k] of [[51, 'one_side'], [52, 'no_size'], [53, 'crossed'], [54, 'locked']] as const) {
      expect(s[i].dataset.kind).toBe('blank');
      expect(s[i].dataset.mark).toBe(k);
      expect(s[i].children).toHaveLength(0);
      expect(s[i].getAttribute('title')).toBe(WHYS[k]);
    }
    expect(s[0].dataset.kind).toBe('gap');
    expect(s[0].children).toHaveLength(0);
    expect(s[0].getAttribute('title')).toBe(WHYS.gap);
    expect(s[55].hasAttribute('title')).toBe(false);
  });

  it('NEGATIVE: a reason the served map lacks → no slot title', () => {
    const { container } = render(<DepthLean lean={mk({ whys: { gap: 'g' } })} />);
    expect(slots(container)[54].hasAttribute('title')).toBe(false);
  });

  it('C7: the head <p>, the text <span> and the detail <p> stay in the DOM with null words (empty strings)', () => {
    render(<DepthLean lean={mk({}, { text: null, detail: null })} />);
    const head = screen.getByTestId('depth-lean-head');
    const text = screen.getByTestId('depth-lean-text');
    const detail = screen.getByTestId('depth-lean-detail');
    expect(head.tagName).toBe('P');
    expect(text.tagName).toBe('SPAN');
    expect(detail.tagName).toBe('P');
    expect(head.contains(text)).toBe(true);
    expect(text.textContent).toBe('');
    expect(detail.textContent).toBe('');
    expect(screen.getByTestId('depth-lean-strip')).toBeInTheDocument();
  });

  it('NEGATIVE: label / tag null → not printed', () => {
    const { container } = render(<DepthLean lean={mk({ label: null, tag: null })} />);
    expect(container.querySelector('.depth-lean-label')).toBeNull();
    expect(screen.queryByTestId('depth-lean-tag')).toBeNull();
    expect(screen.getByTestId('depth-lean-text').textContent).toBe('🟢 buyers lean');
  });

  it('NEGATIVE: an all-gap strip → 60 empty slots, no bar', () => {
    const lean = mk({ lean: Array(60).fill(null), mark: Array(60).fill('gap') }, { side: null, why: 'gap' });
    const { container } = render(<DepthLean lean={lean} />);
    const s = slots(container);
    expect(s).toHaveLength(60);
    expect(s.every((x) => x.children.length === 0 && x.dataset.kind === 'gap')).toBe(true);
    expect(container.querySelectorAll('i.depth-lean-bar')).toHaveLength(0);
  });

  it("NEGATIVE: label, tag, text and detail all null → the block's textContent is '' (no typed word, digit or %)", () => {
    const { container } = render(<DepthLean lean={mk({ label: null, tag: null }, { text: null, detail: null })} />);
    expect(container.querySelector('.depth-lean')!.textContent).toBe('');
  });

  it('NEGATIVE: the lean bar class never reads as a ladder size bar', () => {
    const { container } = render(<DepthLean lean={mk()} />);
    expect(container.querySelectorAll('i.depth-bar')).toHaveLength(0);
    expect(container.querySelectorAll('i.depth-lean-bar').length).toBeGreaterThan(0);
  });
});
