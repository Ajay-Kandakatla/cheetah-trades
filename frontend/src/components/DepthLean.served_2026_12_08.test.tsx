/* 📖 Book lean — the REAL served payloads through the parser and the ladder (2026-12-08, spec booklean rev 2 §4.3 step 4,
 * WP pins-docs-e2e).
 *
 * Ajay 2026-12-08 ~14:50 ET: "reg the order flow can you implement a bullish vs bearish signal realtime sec on sec
 * calculation based on ask vs spread."
 * 🔴 OUTSIDE Gajjala's playbook (rule T2 "I don't use level2 at all"). DISPLAY ONLY. UNMEASURED. Nothing stored.
 *
 * Fixture: __fixtures__/book_lean_served_2026_12_08.json = two book payloads written by the REAL backend manager
 * (`backend/tests/test_depth_lean_pins_2026_12_08.py --write`, never by hand; pin L8 keeps it equal to the code):
 * `valued_end` after one scripted minute (buy · still second · sell · even · locked · crossed · one_side · buy · a
 * two-second hole · buy) and `blank_end` right after the locked second.
 * NEGATIVES: the fixture's banner is FAKE FEED; no data-side inside the lean block; a blank slot draws no bar. */
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { parseDepthBook } from '../lib/depthBook';
import { DepthLadder } from './DepthLadder';
import SERVED from './__fixtures__/book_lean_served_2026_12_08.json';

type Served = { book_lean: { lean: (number | null)[]; mark: string[]; tag: string; label: string;
  whys: Record<string, string>; now: { text: string; detail: string; title: string; side: string | null } } };
const VALUED = SERVED.valued_end as unknown as Served & Record<string, unknown>;
const BLANK = SERVED.blank_end as unknown as Served & Record<string, unknown>;
const BLANK_MARKS = ['locked', 'crossed', 'one_side', 'no_size'];

function draw(raw: Record<string, unknown>) {
  const book = parseDepthBook(raw);
  expect(book).not.toBeNull();
  expect(book!.book_lean).not.toBeNull();
  return render(<DepthLadder book={book!} last={null} phone={false} />);
}
const slots = (c: HTMLElement) => Array.from(c.querySelectorAll<HTMLElement>('.depth-lean-slot'));
const count = (marks: string[], m: string) => marks.filter((x) => x === m).length;

describe('DepthLean — the served fixture (valued_end)', () => {
  it('60 slots; label, tag, text and detail are the served strings', () => {
    const { container } = draw(VALUED);
    expect(slots(container)).toHaveLength(60);
    const bl = VALUED.book_lean;
    expect(screen.getByTestId('depth-lean-label').textContent).toBe(bl.label);
    expect(screen.getByTestId('depth-lean-tag').textContent).toBe(bl.tag);
    expect(bl.tag).toBe('UNMEASURED');
    expect(screen.getByTestId('depth-lean-text').textContent).toBe(bl.now.text);
    expect(screen.getByTestId('depth-lean-detail').textContent).toBe(bl.now.detail);
    const root = screen.getByTestId('depth-lean');
    expect(root.getAttribute('title')).toBe(bl.now.title);
    expect(root.getAttribute('data-lean')).toBe('buy');
    expect(root.className).toBe('depth-lean');
  });

  it('up / down bar counts equal the served buy / sell mark counts; even draws the centre tick', () => {
    const { container } = draw(VALUED);
    const marks = VALUED.book_lean.mark;
    const s = slots(container);
    const up = s.filter((el) => el.dataset.kind === 'up' && el.querySelector('i.depth-lean-bar'));
    const down = s.filter((el) => el.dataset.kind === 'down' && el.querySelector('i.depth-lean-bar'));
    const even = s.filter((el) => el.dataset.kind === 'even' && el.querySelector('i.depth-lean-bar'));
    expect(count(marks, 'buy')).toBeGreaterThan(0);
    expect(count(marks, 'sell')).toBeGreaterThan(0);
    expect(up).toHaveLength(count(marks, 'buy'));
    expect(down).toHaveLength(count(marks, 'sell'));
    expect(even).toHaveLength(count(marks, 'even'));
    s.forEach((el, i) => expect(el.dataset.mark).toBe(marks[i]));
    for (const el of up) expect((el.querySelector('i') as HTMLElement).style.bottom).toBe('50%');
    for (const el of down) expect((el.querySelector('i') as HTMLElement).style.top).toBe('50%');
    for (const el of even) expect((el.querySelector('i') as HTMLElement).style.height).toBe('');
  });

  it('the still second: two adjacent buy slots draw the same bar height', () => {
    const { container } = draw(VALUED);
    const marks = VALUED.book_lean.mark;
    const s = slots(container);
    const i = marks.findIndex((m, k) => m === 'buy' && marks[k + 1] === 'buy');
    expect(i).toBeGreaterThanOrEqual(0);
    const h = (el: HTMLElement) => (el.querySelector('i') as HTMLElement).style.height;
    expect(h(s[i])).not.toBe('');
    expect(h(s[i])).toBe(h(s[i + 1]));
  });

  it('every locked / crossed / one_side slot is shaded with NO bar and the served why as its title', () => {
    const { container } = draw(VALUED);
    const { mark, whys } = VALUED.book_lean;
    const s = slots(container);
    let n = 0;
    mark.forEach((m, i) => {
      if (!BLANK_MARKS.includes(m)) return;
      n += 1;
      expect(s[i].dataset.kind).toBe('blank');
      expect(s[i].children).toHaveLength(0);
      expect(s[i].getAttribute('title')).toBe(whys[m]);
    });
    expect(n).toBe(3);
  });

  it('the gap slots are empty (no bar, kind gap)', () => {
    const { container } = draw(VALUED);
    const s = slots(container);
    const gaps = VALUED.book_lean.mark.map((m, i) => (m === 'gap' ? i : -1)).filter((i) => i >= 0);
    expect(gaps.length).toBeGreaterThan(2);
    for (const i of gaps) {
      expect(s[i].dataset.kind).toBe('gap');
      expect(s[i].children).toHaveLength(0);
    }
  });

  it('the ladder order holds depth-lean between mid and the first bid', () => {
    const { container } = draw(VALUED);
    const kids = Array.from(container.querySelector('.depth-ladder')!.children);
    const seq = kids.map((k) => (k.classList.contains('depth-mid') ? 'mid' : k.getAttribute('data-side') ?? k.className));
    const mid = seq.indexOf('mid');
    expect(mid).toBeGreaterThan(0);
    expect(seq[mid + 1]).toBe('depth-lean');
    expect(seq[mid + 2]).toBe('bid');
    expect(seq.slice(0, mid).filter((x) => x === 'bid')).toHaveLength(0);
  });

  it('NEGATIVE: the fixture is the fake feed, and nothing inside the lean block carries data-side', () => {
    expect(VALUED.banner).toBe('FAKE FEED');
    expect(BLANK.banner).toBe('FAKE FEED');
    const { container } = draw(VALUED);
    const root = container.querySelector('.depth-lean')!;
    expect(root.hasAttribute('data-side')).toBe(false);
    expect(root.querySelectorAll('[data-side]')).toHaveLength(0);
  });
});

describe('DepthLean — the served fixture (blank_end, right after the locked second)', () => {
  it('text is the no-reading words, detail the served locked words, data-lean none, the newest slot blank', () => {
    const { container } = draw(BLANK);
    const bl = BLANK.book_lean;
    expect(screen.getByTestId('depth-lean-text').textContent).toBe('⚪ no reading');
    expect(bl.now.text).toBe('⚪ no reading');
    expect(screen.getByTestId('depth-lean-detail').textContent).toBe(bl.whys.locked);
    expect(bl.now.detail).toBe(bl.whys.locked);
    expect(screen.getByTestId('depth-lean').getAttribute('data-lean')).toBe('none');
    const s = slots(container);
    expect(s).toHaveLength(60);
    const last = s[59];
    expect(last.dataset.mark).toBe('locked');
    expect(last.dataset.kind).toBe('blank');
    expect(last.children).toHaveLength(0);
    expect(last.getAttribute('title')).toBe(bl.whys.locked);
  });

  it('NEGATIVE: the blank headline types no percent and the FE adds no word of its own', () => {
    draw(BLANK);
    const root = screen.getByTestId('depth-lean');
    const bl = BLANK.book_lean;
    expect(root.textContent).toBe(`${bl.label}${bl.tag}${bl.now.text}${bl.now.detail}`);
    expect(root.textContent).not.toContain('%');
  });
});
