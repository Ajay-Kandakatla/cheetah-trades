/* The 🧭 strip's phone view drops a first month label that would sit on the next one (2026-12-28). OPT-IN: every other
 * chart prints exactly what `timeTicks` returns, at the same x as before. */
import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PatternChart } from '../components/PatternChart';
import { dropCrowdedFirstTick, tickLabelX, timeTicks, type CmBar, type CmTile } from './chartMaps';

const days = (from: string, n: number): CmBar[] => {
  const out: CmBar[] = [];
  for (let d = Date.parse(`${from}T00:00:00Z`); out.length < n; d += 86_400_000) {
    const wd = new Date(d).getUTCDay();
    if (wd !== 0 && wd !== 6) out.push({ t: new Date(d).toISOString().slice(0, 10), o: 10, h: 11, l: 9, c: 10, v: 1 } as CmBar);
  }
  return out;
};
const LATE = days('2025-12-24', 252);

describe('dropCrowdedFirstTick', () => {
  it('drops the partial first month when the next label would overlap it', () => {
    const ticks = timeTicks(LATE);
    expect(ticks.slice(0, 2).map((t) => t.label)).toEqual(["Dec '25", "Feb '26"]);
    expect(dropCrowdedFirstTick(ticks, LATE, (i) => i * 1.4)).toEqual(ticks.slice(1));
  });
  it('the label that now opens the axis carries its year', () => {
    const bars = days('2025-08-27', 252);
    const ticks = timeTicks(bars);
    expect(ticks.slice(0, 2).map((t) => t.label)).toEqual(["Aug '25", 'Oct']);
    const got = dropCrowdedFirstTick(ticks, bars, (i) => i * 1.0);
    expect(got[0]).toEqual({ i: ticks[1].i, label: "Oct '25" });
    expect(got.slice(1)).toEqual(ticks.slice(2));
  });
  it('NEGATIVE: ticks that do not crowd, one tick, none, or intraday bars → the same array', () => {
    const ticks = timeTicks(LATE);
    expect(dropCrowdedFirstTick(ticks, LATE, (i) => i * 3)).toBe(ticks);
    // exactly touching is not an overlap
    const touch = [{ i: 0, label: 'Jan' }, { i: 1, label: 'Feb' }];
    expect(dropCrowdedFirstTick(touch, LATE, (i) => 100 + i * 13.2 + 1e-9)).toBe(touch);
    expect(dropCrowdedFirstTick(ticks.slice(0, 1), LATE, (i) => i).map((t) => t.label)).toEqual(["Dec '25"]);
    expect(dropCrowdedFirstTick([], [], (i) => i)).toEqual([]);
    const intraday = [{ ...LATE[0], t: '2026-12-28 09:35' }];
    const two = [{ i: 0, label: 'Dec 28' }, { i: 1, label: 'open' }];
    expect(dropCrowdedFirstTick(two, intraday, (i) => i)).toBe(two);
  });
});

describe('PatternChart', () => {
  const tile = { symbol: 'AAA', bars: LATE, bands: [], lines: [], markers: [], stats: [], why: '' } as unknown as CmTile;
  const texts = (props: Record<string, unknown>) => {
    const { container, unmount } = render(<MemoryRouter><PatternChart tile={tile} viewW={430} height={280} {...props} /></MemoryRouter>);
    const got = [...container.querySelectorAll('text[font-size="8.5"][text-anchor="middle"]')].map((t) => [t.textContent, Number(t.getAttribute('x'))]);
    const html = container.innerHTML.replace(/_r_\w+_|:r\w+:/g, 'ID');
    unmount();
    return { got, html };
  };
  it('NEGATIVE: without the prop every tick is printed, crowded or not, and false is byte-identical to absent', () => {
    const plain = texts({});
    expect(plain.got.map((g) => g[0])).toEqual(timeTicks(LATE).map((t) => t.label));
    expect(plain.got[0][1]).toBeCloseTo(tickLabelX(0, "Dec '25"), 6);
    expect(tickLabelX(0, "Dec '25")).toBeCloseTo(7 * 2.2, 9);
    expect(tickLabelX(200, "Dec '25")).toBe(200);
    expect(texts({ dropCrowdedTick: false }).html).toBe(plain.html);
  });
  it('with it, only the first label goes', () => {
    expect(texts({ dropCrowdedTick: true }).got).toEqual(texts({}).got.slice(1));
  });
  it('only the index strip asks for it, and only for its phone view', async () => {
    const NODE = 'node:fs';                                     // no node types in this project, as in the other source checks
    const fs: any = await import(/* @vite-ignore */ NODE);
    const files = (fs.readdirSync('src', { recursive: true }) as string[]).filter((f) => /\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f));
    expect(files.length).toBeGreaterThan(100);
    const users = files.filter((f) => /dropCrowdedTick/.test(fs.readFileSync(`src/${f}`, 'utf8')));
    expect(users.sort()).toEqual(['components/IndexZones.tsx', 'components/PatternChart.tsx']);
    expect(fs.readFileSync('src/components/IndexZones.tsx', 'utf8').match(/dropCrowdedTick\S*/g)).toEqual(['dropCrowdedTick={onPhone}']);
  });
});
