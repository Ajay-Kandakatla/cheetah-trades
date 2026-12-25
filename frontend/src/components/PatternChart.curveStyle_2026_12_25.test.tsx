/* PatternChart opt-in curve looks (Antonacci charts, 2026-12-25; his list: a SHADED Keltner band, a DASHED Donchian-20
 * upper, a STEPPED ratcheting stop). CmCurve.fillTo / dash / step. Byte identity without them is the snapshot test next
 * to this one. Negative cases marked N. */
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PatternChart } from './PatternChart';
import { CURVE_FILL_OPACITY, toneColor, type CmCurve, type CmTile } from '../lib/chartMaps';

afterEach(() => cleanup());

const N = 12;
const bars = Array.from({ length: N }, (_, i) => ({
  t: `2026-11-${String(i + 2).padStart(2, '0')}`, o: 10 + i * 0.1, h: 10.6 + i * 0.1, l: 9.6 + i * 0.1, c: 10.2 + i * 0.1, v: 1000 + i,
}));
const tile = (curves: CmCurve[]): CmTile => ({ symbol: 'T', href: '', bars, bands: [], lines: [], markers: [], stats: [], why: '', curves });
const svgOf = (curves: CmCurve[]) => {
  const { container } = render(<MemoryRouter><PatternChart tile={tile(curves)} chartOnly /></MemoryRouter>);
  return container.querySelector('svg.cm-svg')!;
};
const pts = (el: Element) => (el.getAttribute('points') || '').trim().split(/\s+/).map((p) => p.split(',').map(Number));
const up = bars.map((b) => b.h + 0.5);
const lo = bars.map((b) => b.l - 0.5);

describe('fillTo: the area between two series, shaded', () => {
  it('one polygon over the run where both are numbers, in the curve\'s tone, under the lines', () => {
    const svg = svgOf([{ tone: 'keltner', label: 'KC up', values: up, fillTo: lo }, { tone: 'keltner', label: 'KC lo', values: lo }]);
    const f = svg.querySelectorAll('polygon.pc-curve-fill');
    expect(f.length).toBe(1);
    expect(f[0].getAttribute('fill')).toBe(toneColor('keltner'));
    expect(Number(f[0].getAttribute('opacity'))).toBe(CURVE_FILL_OPACITY);
    expect(pts(f[0])).toHaveLength(2 * N);
    /* drawn before (under) every curve line */
    const all = Array.from(svg.querySelectorAll('polygon.pc-curve-fill, polyline'));
    expect(all.indexOf(f[0])).toBeLessThan(all.findIndex((x) => x.tagName.toLowerCase() === 'polyline'));
  });
  it('N: a null in EITHER series splits the shade; never shaded through', () => {
    const lo2 = lo.map((v, i) => (i === 5 ? null : v));
    const up2 = up.map((v, i) => (i === 9 ? null : v));
    const f = svgOf([{ tone: 'keltner', label: 'KC up', values: up2, fillTo: lo2 }]).querySelectorAll('polygon.pc-curve-fill');
    expect(Array.from(f).map((x) => pts(x).length)).toEqual([2 * 5, 2 * 3, 2 * 2]);
  });
  it('N: no fillTo, no shade', () => {
    expect(svgOf([{ tone: 'keltner', label: 'KC up', values: up }]).querySelector('polygon.pc-curve-fill')).toBeNull();
  });
});

describe('dash', () => {
  it('the served dash on that curve only', () => {
    const svg = svgOf([{ tone: 'fib', label: 'DC20 hi', values: up, dash: '5,3' }, { tone: 'sma50', label: 'EMA20', values: lo }]);
    const ls = Array.from(svg.querySelectorAll('polyline'));
    expect(ls.find((p) => p.getAttribute('stroke') === toneColor('fib'))!.getAttribute('stroke-dasharray')).toBe('5,3');
    expect(ls.find((p) => p.getAttribute('stroke') === toneColor('sma50'))!.getAttribute('stroke-dasharray')).toBeNull();
  });
  it('N: the old "mid" rule still dashes a mid line with no dash set; a set dash wins over it', () => {
    const svg = svgOf([{ tone: 'keltner', label: 'KC mid', values: up }, { tone: 'fib', label: 'x mid', values: lo, dash: '2,2' }]);
    const ls = Array.from(svg.querySelectorAll('polyline'));
    expect(ls.find((p) => p.getAttribute('stroke') === toneColor('keltner'))!.getAttribute('stroke-dasharray')).toBe('5,4');
    expect(ls.find((p) => p.getAttribute('stroke') === toneColor('fib'))!.getAttribute('stroke-dasharray')).toBe('2,2');
  });
});

describe('step: a level held flat across each bar, risers at slot edges', () => {
  const stop = [null, null, 9, 9, 9.4, 9.4, 9.8, null, null, 10.1, 10.1, null];
  it('two points per bar, every flat segment level, every riser vertical; one polyline per run', () => {
    const svg = svgOf([{ tone: 'stop', label: 'stop', values: stop, step: true }]);
    const ls = Array.from(svg.querySelectorAll('polyline.pc-curve-step'));
    expect(ls.map((l) => pts(l).length)).toEqual([2 * 5, 2 * 2]);
    for (const l of ls) {
      const p = pts(l);
      for (let k = 0; k + 1 < p.length; k += 1) {
        if (k % 2 === 0) expect(p[k][1]).toBe(p[k + 1][1]);          // flat across the bar
        else expect(p[k][0]).toBeCloseTo(p[k + 1][0], 6);            // riser at the slot edge: same x
      }
    }
    const y = (v: number) => pts(ls[0]).find((_, k) => k === stop.slice(2, 7).indexOf(v) * 2)![1];
    expect(y(9)).toBeGreaterThan(y(9.8));                              // a higher stop sits higher on the chart
  });
  it('N: a one-bar run still draws its flat segment (a plain curve would drop it)', () => {
    const one = bars.map((_, i) => (i === 4 ? 9.5 : null));
    expect(svgOf([{ tone: 'stop', label: 'stop', values: one, step: true }]).querySelectorAll('polyline.pc-curve-step')).toHaveLength(1);
    expect(svgOf([{ tone: 'stop', label: 'stop', values: one }]).querySelectorAll('polyline')).toHaveLength(0);
  });
  it('N: without step the same series slopes point to point, no step class', () => {
    const svg = svgOf([{ tone: 'stop', label: 'stop', values: stop }]);
    expect(svg.querySelector('polyline.pc-curve-step')).toBeNull();
    expect(Array.from(svg.querySelectorAll('polyline')).map((l) => pts(l).length)).toEqual([5, 2]);
  });
});
