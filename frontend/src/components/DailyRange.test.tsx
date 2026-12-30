/* The ATR9 / ADR9 line, readout and switch (2026-12-30, spec atr9-adr9 §4 WP-2). Synthetic only. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import golden from '../test/fixtures/daily_range.json';
import { DR_STRIP_PX, parseDailyRange, type DayRange } from '../lib/dailyRange';
import { TVC_SUB_MIN_BOX_PX } from '../lib/tvcIndicators';
import { DR_RATIOS, DR_TAIL, DR_VALUES, drFace, drFold } from '../test/drFace';
import { DAILY_RANGE_KEY, dailyRangeStore } from '../hooks/useDailyRange';
import { DailyRangeCheck, DailyRangeLine, DailyRangeReadout, DailyRangeRow, DailyRangeScope, DailyRangeSwitch } from './DailyRange';

const G = golden as unknown as Record<string, unknown>;
const OK = parseDailyRange(G.ok)!;
const DOWN = parseDailyRange(G.store_down)!;
const DAY: DayRange = { hi: 13.1, lo: 12.6, last: 12.9, from: '09:30', to: '14:05' };

let kept: Map<string, string>;
let refuse = false;
beforeEach(() => {
  kept = new Map();
  refuse = false;
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => { if (refuse) throw new Error('blocked'); return kept.get(k) ?? null; },
    setItem: (k: string, v: string) => { if (refuse) throw new Error('blocked'); kept.set(k, v); },
    removeItem: (k: string) => { kept.delete(k); }, clear: () => kept.clear(), key: () => null, length: 0,
  });
  dailyRangeStore.resetForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const line = (x: any = {}) => <DailyRangeLine block={OK} day={DAY} symbol="AAA" {...x} />;
const everything = (block: any) => (
  <DailyRangeScope block={block} frames={[]}>
    <DailyRangeReadout /><DailyRangeRow /><DailyRangeCheck className="c" testid="chk" />
  </DailyRangeScope>);

describe('no served block', () => {
  it('NEGATIVE: nothing at all, from any piece', () => {
    for (const b of [null, undefined]) {
      expect(render(everything(b)).container.innerHTML).toBe('');
      cleanup();
    }
    expect(render(<><DailyRangeReadout /><DailyRangeRow /><DailyRangeCheck className="c" testid="chk" /></>).container.innerHTML).toBe('');
    cleanup();
    expect(render(line({ block: null, toggle: true })).container.innerHTML).toBe('');
  });
});

describe('the line', () => {
  it('two rows, then a closed fold with every other word; the fold opens by its own row', () => {
    const card = vi.fn();
    render(<div onClick={card}>{line()}</div>);
    const el = screen.getByTestId('daily-range-AAA');
    expect(el.getAttribute('role')).toBe('group');
    expect(el.getAttribute('aria-label')).toBe('ATR9 and ADR9, 9 daily sessions');
    expect(drFace(el)).toEqual([DR_VALUES, DR_RATIOS]);
    const box = el.querySelector('details')!;
    expect(box.open).toBe(false);
    expect(drFold(el).slice(0, 2)).toEqual([DR_TAIL, 'Range read to 14:05 ET']);
    expect(box.querySelector('summary')).toBe(el.querySelectorAll('.dr-row')[1]);
    fireEvent.click(screen.getByLabelText('more on ATR9 and ADR9'));
    expect(box.open).toBe(true);
    expect((el.querySelector('.dr-fold') as HTMLElement).tabIndex).toBe(0);   // arrow keys can scroll it
    expect(card).not.toHaveBeenCalled();
    expect(el.querySelector('.dr-warn, button')).toBeNull();
  });

  it('a chart that reads no range has one row', () => {
    render(line({ carries: false }));
    expect(drFace(screen.getByTestId('daily-range-AAA'))).toEqual([DR_VALUES]);
  });

  it('store down is one amber row; a note turns the mark amber', () => {
    render(line({ block: DOWN }));
    const el = screen.getByTestId('daily-range-AAA');
    expect(drFace(el)).toEqual(['No ATR9/ADR9: daily bars not read']);
    expect(el.querySelector('.dr-part')!.className).toContain('dr-warn');
    expect(drFold(el)).toEqual(['ATR9/ADR9 unavailable: daily bars could not be read']);
    cleanup();
    render(line({ block: parseDailyRange(G.behind_unchecked) }));
    expect(screen.getByLabelText('more on ATR9 and ADR9, with a warning').className).toContain('dr-warn');
  });

  it('off: gone; with `toggle` its button is in the fold, stays alone when off, and keeps the keyboard', () => {
    render(line({ toggle: true }));
    const b = screen.getByTestId('daily-range-toggle-AAA');
    expect(b.closest('.dr-fold')).not.toBeNull();
    expect(b.getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(b);
    expect(screen.getByTestId('daily-range-AAA').textContent).toBe('ATR9 / ADR9');
    expect(screen.getByTestId('daily-range-toggle-AAA').getAttribute('aria-pressed')).toBe('false');
    expect(document.activeElement).toBe(screen.getByTestId('daily-range-toggle-AAA'));
    expect(kept.get(DAILY_RANGE_KEY)).toBe('0');
    cleanup();
    expect(render(line()).container.innerHTML).toBe('');
    expect(render(line({ block: DOWN })).container.innerHTML).toBe('');
    cleanup();
    render(line({ toggle: true }));
    expect(document.activeElement).toBe(document.body);
    fireEvent.click(screen.getByTestId('daily-range-toggle-AAA'));
    expect(drFace(screen.getByTestId('daily-range-AAA'))[0]).toBe(DR_VALUES);
  });
});

describe('the pill of a board', () => {
  it('NEGATIVE: no block served on the page → no DOM; one served block brings it, off included; it leaves with the last one', () => {
    const page = (block: any) => <><DailyRangeSwitch />{line({ block })}</>;
    const r = render(page(null));
    expect(r.container.innerHTML).toBe('');
    r.rerender(page(OK));
    fireEvent.click(screen.getByTestId('daily-range-switch'));
    expect(screen.queryByTestId('daily-range-AAA')).toBeNull();
    expect(screen.getByTestId('daily-range-switch').getAttribute('aria-pressed')).toBe('false');
    r.rerender(page(null));
    expect(r.container.innerHTML).toBe('');
  });
});

describe('the one switch', () => {
  it('on from the start; one tap moves every piece; it writes its own key and no other', () => {
    kept.set('cm.emaOverlay.v1', '{"gg":[9]}');
    kept.set('tvc.indicators', '[1]');
    kept.set('tvc.tf', '"5m"');
    const before = [...kept];
    render(<>{everything(OK)}<DailyRangeSwitch />{line()}</>);
    const box = screen.getByTestId('chk') as HTMLInputElement;
    expect(box.checked).toBe(true);
    expect(box.closest('label')!.textContent).toBe('ATR9 / ADR9 (daily, 9 sessions)');
    expect(screen.getByTestId('daily-range-readout')).toBeTruthy();
    fireEvent.click(screen.getByTestId('daily-range-switch'));
    expect((screen.getByTestId('chk') as HTMLInputElement).checked).toBe(false);
    expect(screen.queryByTestId('daily-range-readout')).toBeNull();
    expect(screen.queryByTestId('daily-range-AAA')).toBeNull();
    expect([...kept].filter(([k]) => k !== DAILY_RANGE_KEY)).toEqual(before);
    fireEvent.click(box);
    expect(screen.getByTestId('daily-range-readout')).toBeTruthy();
  });

  it('an OFF survives a reload; junk and an empty store read on', () => {
    kept.set(DAILY_RANGE_KEY, '0');
    expect(render(line()).container.innerHTML).toBe('');
    cleanup();
    for (const v of ['1', 'x', '', 'false', '{}']) {
      kept.set(DAILY_RANGE_KEY, v);
      expect(dailyRangeStore.get(), v).toBe(true);
    }
  });

  it('NEGATIVE: a blocked store keeps the choice for this visit and never throws', () => {
    refuse = true;
    render(line({ toggle: true }));
    fireEvent.click(screen.getByTestId('daily-range-toggle-AAA'));
    expect(screen.getByTestId('daily-range-AAA').textContent).toBe('ATR9 / ADR9');
    expect(dailyRangeStore.get()).toBe(false);
  });

  it('another tab\'s choice arrives by the storage event', () => {
    render(line());
    kept.set(DAILY_RANGE_KEY, '0');
    act(() => { window.dispatchEvent(new StorageEvent('storage', { key: DAILY_RANGE_KEY })); });
    expect(screen.queryByTestId('daily-range-AAA')).toBeNull();
  });
});

describe('styles', () => {
  it('no text under 12px, no green or red, rows never wrap, and 40px targets on a phone', async () => {
    const fs: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const css: string = (fs.default || fs).readFileSync(`${(globalThis as any).process.cwd()}/src/styles/dailyRange.css`, 'utf8');
    const sizes = [...css.matchAll(/font-size:\s*([\d.]+)(\w+)/g)].map((m) => [Number(m[1]), m[2]]);
    expect(sizes.length).toBeGreaterThan(0);
    for (const [n, unit] of sizes) { expect(unit).toBe('px'); expect(n).toBeGreaterThanOrEqual(12); }
    expect(css).not.toMatch(/--(positive|negative|up|down)|#22c55e|#ef4444|\b(green|red)\b(?!\.)(?=\s*;)/i);
    expect(css).toMatch(/\.dr-row \{ white-space: nowrap; \}/);
    expect(css).not.toMatch(/position: absolute; bottom/);
    /* an open fold is capped and scrolls: half of a fitted tile, the chart's own height on the TV readout */
    expect(css).toMatch(/\.ggw-grid--fit \.ggw-tile > \.dr-line:has\(> \.dr-more\[open\]\) \{[^}]*max-height: 50%; overflow-y: auto;/);
    /* the TV strip: the chart starts under it, over the engine's own layers, and the fold never past the chart */
    expect(css).toMatch(/\.tvc-stage:has\(\.dr-readout\) > \.tvc-canvas \{ top: var\(--dr-h\); \}/);
    expect(css).toMatch(/\.tvc-stage:has\(\.dr-readout\) > \.tvc-readout \{[^}]*z-index: 4;/);
    expect(css).toMatch(/\.dr-readout summary, \.dr-readout \.dr-fold \{ pointer-events: auto; \}/);
    expect(css).toMatch(/\.dr-i \{[^}]*pointer-events: none;/);
    expect(css).toMatch(/\.dr-readout \.dr-fold \{[^}]*max-height: calc\(100cqh - var\(--dr-h\)\); overflow-y: auto;/);
    /* where the strip would cost the RSI / MACD rows: no height taken, one px number shared with lib/dailyRange */
    expect(css).toMatch(/\.tvc-chart\[data-dr-over\] \.tvc-stage > \.tvc-canvas \{ top: 0; \}/);
    expect(css).toContain(`.tvc-canvas, .tvc-readout { --dr-h: ${DR_STRIP_PX}px; }`);
    const two = Number(/\.tvc-stage > \* \{ --dr-h: (\d+)px; \}/.exec(css)![1]);
    const oneUpTo = Number(/@container dr-stage \(min-width: 560px\) or \(max-height: (\d+)px\)/.exec(css)![1]);
    expect(oneUpTo - two).toBeGreaterThanOrEqual(TVC_SUB_MIN_BOX_PX);
    expect(css).toMatch(/\.dr-more > summary::after \{[^}]*inset: -12px 0;/);
    expect(css).toMatch(/max-width: 640px\) \{\s*\.dr-toggle \{ min-width: 40px; min-height: 40px; \}/);
  });
});
