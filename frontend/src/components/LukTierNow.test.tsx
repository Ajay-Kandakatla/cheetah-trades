import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeAll, describe, expect, it } from 'vitest';
import { LukTierNow } from './LukTierNow';
import type { NowState, NowView } from '../lib/lukTierNow';

/* 🥇 The price of today under a tier-box row (2026-12-30). SYNTHETIC views. The component draws the view's words and adds none.
 * NEGATIVES: no "Now" of its own; a price above the trigger adds no triggered / confirmed word; no link; nothing drawn for a
 * line the view does not have; no green or red, no text under 12px, no fixed width. */

const VIEW = (more: Partial<NowView> = {}): NowView => ({
  state: 'dated', price_text: '5-minute close at 10:05 ET: $181.20', ext_text: null, vwap_text: 'RTH VWAP $180.90 to 10:05 ET, from 5-minute bars',
  sides_head: 'At 10:05 ET:', sides: [
    { key: 'ema50', side: 'above', near: false, text: 'above the 50 EMA (12-29) +27.6%' },
    { key: 'vwap', side: 'below', near: false, text: 'below the RTH VWAP of 10:05 ET −0.2%' },
  ], plan_text: null, note: null, ...more,
});
const WORDS: Array<[NowState, string]> = [
  ['fresh', 'Now $181.20 at 10:05 ET · live stream'],
  ['dated', '5-minute close at 10:05 ET: $181.20'],
  ['unchanged', 'No price change seen since 10:05 ET: $181.20 · live stream'],
  ['stale', 'Stale, 42 min old · 5-minute close at 10:05 ET: $181.20 · not read since 10:06 ET'],
  ['ended', 'Session over · 5-minute close at 16:00 ET: $181.20'],
  ['not_yet', 'No regular-session 5-minute close yet'],
  ['no_print', 'No regular-session print up to 10:06 ET'],
  ['not_read', 'Not read since 04:06 ET'],
  ['unavailable', 'Current price unavailable: the stored read failed'],
];
const PLAN = "Luk's stored pullback levels, 12-30 09:37 ET: trigger $14.33 · stop $14.17";
const draw = (v: NowView) => render(<LukTierNow v={v} id="AAA" />).container;
afterEach(cleanup);

describe('LukTierNow', () => {
  it.each(WORDS)('%s draws its words and its state', (state, price_text) => {
    draw(VIEW({ state, price_text }));
    expect(screen.getByTestId('ltn-AAA').getAttribute('data-state')).toBe(state);
    expect(screen.getByTestId('ltn-price-AAA').textContent).toBe(price_text);
  });

  it('the after-hours price is its own dated line under the session line', () => {
    draw(VIEW({ state: 'ended', price_text: 'Session over · 5-minute close at 16:00 ET: $181.20',
      ext_text: 'After hours 12-30: $182.10 at 17:32 ET · last cached trade' }));
    const price = screen.getByTestId('ltn-price-AAA');
    const ext = screen.getByTestId('ltn-ext-AAA');
    expect(price.textContent).not.toContain('182.10');
    expect(ext.textContent).toBe('After hours 12-30: $182.10 at 17:32 ET · last cached trade');
    expect(price.nextElementSibling).toBe(ext);
  });

  it("the price's own time stands right above the sides, and the VWAP side keeps its own time", () => {
    draw(VIEW({ sides_head: 'At 10:08 ET:' }));
    const list = screen.getByTestId('ltn-sides-AAA');
    expect(list.previousElementSibling).toBe(screen.getByTestId('ltn-head-AAA'));
    expect(screen.getByTestId('ltn-head-AAA').textContent).toBe('At 10:08 ET:');
    expect([...list.children].map((li) => [li.getAttribute('data-side'), li.textContent])).toEqual([
      ['above', 'above the 50 EMA (12-29) +27.6%'], ['below', 'below the RTH VWAP of 10:05 ET −0.2%'],
    ]);
  });

  it('the plan line prints the stored trigger and stop', () => {
    draw(VIEW({ plan_text: PLAN }));
    expect(screen.getByTestId('ltn-plan-AAA').textContent).toBe(PLAN);
  });

  it('NEGATIVE: a line the view does not have is not drawn', () => {
    draw(VIEW({ sides_head: null, sides: [] }));
    for (const k of ['ext', 'head', 'sides', 'plan', 'note']) expect(screen.queryByTestId(`ltn-${k}-AAA`), k).toBeNull();
    cleanup();
    draw(VIEW({ note: 'Split today: the daily averages are not compared' }));
    expect(screen.getByTestId('ltn-note-AAA')).toHaveTextContent('Split today');
  });

  it('NEGATIVE: it adds no word of its own in any state: the drawn text is the view text and nothing else', () => {
    for (const [state, price_text] of WORDS) {
      const v = VIEW({ state, price_text, plan_text: PLAN });
      const text = draw(v).textContent!;
      expect(text, state).toBe([v.price_text, v.vwap_text, v.sides_head, ...v.sides.map((s) => s.text), v.plan_text].join(''));
      expect(/\bnow\b/i.test(text), state).toBe(state === 'fresh');
      cleanup();
    }
  });

  it('NEGATIVE: a price above the trigger adds no triggered or confirmed word, and there is no link', () => {
    const c = draw(VIEW({ plan_text: PLAN, sides: [{ key: 'trigger', side: 'above', near: false, text: 'above the trigger +1.2%' }] }));
    expect(c.textContent).not.toMatch(/triggered|confirmed|entry|sell|target|A\+|b[o]unce/i);
    expect(c.querySelectorAll('a, button')).toHaveLength(0);
  });
});

describe('layout (source)', () => {
  const FS = 'node:fs';
  let css = '';
  beforeAll(async () => { css = (await import(/* @vite-ignore */ FS)).readFileSync('src/styles/lukTierNow.css', 'utf8').replace(/\/\*[\s\S]*?\*\//g, ''); });
  it('a full-width block that wraps, with no text under 12px and no fixed width', () => {
    expect(css).toMatch(/\.ltn \{[^}]*grid-column: 1 \/ -1;[^}]*min-width: 0;/);
    expect(css).toMatch(/\.ltn-line \{[^}]*overflow-wrap: anywhere/);
    expect(css).toMatch(/\.ltn-sides \{[^}]*flex-wrap: wrap/);
    const sizes = [...css.matchAll(/font-size: ([\d.]+)([a-z%]+)/g)];
    expect(sizes.length).toBeGreaterThan(0);
    for (const [, n, unit] of sizes) { expect(unit).toBe('px'); expect(Number(n)).toBeGreaterThanOrEqual(12); }
    expect(css).not.toMatch(/(^|[^-])\bwidth:|min-width: [1-9]|nowrap|overflow-x/);
  });
  it('the warn colour is for stale and not_read only; no green, no red', () => {
    const warn = css.split('}').filter((r) => r.includes('--warn'));
    expect(warn).toHaveLength(1);
    expect([...warn[0].matchAll(/data-state="(\w+)"/g)].map((m) => m[1])).toEqual(['stale', 'not_read']);
    expect(css).not.toMatch(/--positive|--negative|green|red\b|#[0-9a-f]{3,8}\b|rgba?\(/i);
  });
});
