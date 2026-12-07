/* 🌙 2026-12-06 (SPEC overnight §3.4, WP fe-watch-night) — GgwNightChip prints the served overnight chip. Ajay: "Over
 * night trading is enabled in US from tonight.." · "I am talking about Gajjala's watch list". Text verbatim, hover = the
 * served title, data-state served. NEGATIVES: no block → nothing; a scale chip shows no %; no client arithmetic (a
 * served text that disagrees with the served price / pct is printed as served). */
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/react';
import chipSrc from './GgwNightChip.tsx?raw';
import { GgwNightChip } from './GgwNightChip';
import type { GgwRow } from '../lib/gajjalaWatch';

afterEach(() => cleanup());
const row = (night?: GgwRow['night']): GgwRow => ({
  symbol: 'JEM', state: 'ok', text: null, from_session: null, as_of_et: null, stale: false, frames: [], rang: [],
  auto: null, aplus: null, tags: null, broker_text: null, added_at: null, late_text: null, float: null,
  ...(night !== undefined ? { night } : {}),
} as unknown as GgwRow);

describe('🌙 GgwNightChip', () => {
  it('ok: the served text, title and state', () => {
    const a = render(<GgwNightChip row={row({ state: 'ok', text: '🌙 1.86 +63.2%', title: 'served title', price: 1.86,
      pct: 63.2, as_of_et: '22:29' })} />);
    const c = a.getByTestId('ggw-night-JEM');
    expect(c.textContent).toBe('🌙 1.86 +63.2%');
    expect(c.getAttribute('title')).toBe('served title');
    expect(c.getAttribute('data-state')).toBe('ok');
    expect(c.className).toBe('ggw-chip ggw-night');
  });
  it('NEGATIVE: state "scale" → the served 🔀 text, no %', () => {
    const a = render(<GgwNightChip row={row({ state: 'scale', text: '🌙 1.67 🔀', title: 's', price: 1.67, pct: null,
      as_of_et: null })} />);
    const c = a.getByTestId('ggw-night-JEM');
    expect(c.textContent).toBe('🌙 1.67 🔀');
    expect(c.textContent).not.toContain('%');
    expect(c.getAttribute('data-state')).toBe('scale');
  });
  it('NEGATIVE: no client arithmetic — the served text wins over the served numbers', () => {
    const a = render(<GgwNightChip row={row({ state: 'stale', text: 'served words', title: '', price: 9.99, pct: 12.5,
      as_of_et: null })} />);
    const c = a.getByTestId('ggw-night-JEM');
    expect(c.textContent).toBe('served words');
    expect(c.hasAttribute('title')).toBe(false);
    expect(chipSrc).not.toMatch(/toFixed|\.price|\.pct|[-+*/]\s*100/);
  });
  it('NEGATIVE: no block (absent or null) → nothing', () => {
    expect(render(<GgwNightChip row={row()} />).container.innerHTML).toBe('');
    cleanup();
    expect(render(<GgwNightChip row={row(null)} />).container.innerHTML).toBe('');
  });
});
