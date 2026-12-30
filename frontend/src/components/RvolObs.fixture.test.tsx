/* The SERVED relative-volume blocks through the real cells (spec_rvol A3, 2026-12-30): the payload the backend pins
 * (backend/tests/fixtures/rvol_obs_served_2026_12_30.json = {"bnf_dip", "oversold", "growth"}, written by A2's tests).
 * This file pins that the backend's keys are the frozen keys of §3.4 and that every served read reaches the page. No skip: a
 * missing fixture FAILS. RVOL_REAL_PAYLOAD=<file> runs it on a dump of the same shape from a real build. */
import { afterEach, beforeAll, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { RvolCells, RvolCrossedLine, RvolFoldLines, RvolHeadCells, RvolNote } from './RvolObsCells';
import { haDollars } from './HighAdrTab';
import { rvolBlock } from '../lib/rvolObs';
import EX from './__fixtures__/rvol_obs_example.json';

const REAL: string = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env?.RVOL_REAL_PAYLOAD || '';
type Json = Record<string, any>;
let served: Json;

/* A dump may hold the whole payloads ({rows, rvol}) or the bare blocks. */
const blockOf = (v: Json): Json => (v?.rvol ?? v) as Json;
const BOARDS = ['bnf_dip', 'oversold', 'growth'];

beforeAll(async () => {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  const file = REAL || `${root}/../backend/tests/fixtures/rvol_obs_served_2026_12_30.json`;
  if (!fs.existsSync(file)) throw new Error(`relative-volume served payload not found: ${file}`);
  served = JSON.parse(fs.readFileSync(file, 'utf8'));
});
afterEach(cleanup);

const seen = (el: Element) => {
  const c = el.cloneNode(true) as Element;
  c.querySelectorAll('.sr-only').forEach((x) => x.remove());
  return c.textContent || '';
};

describe('the served relative-volume blocks', () => {
  it('carry exactly the frozen keys, on every board and every read', () => {
    for (const b of BOARDS) {
      const block = blockOf(served[b]);
      expect(block.status, b).toBe('ready');
      expect(Object.keys(block).sort(), b).toEqual(Object.keys(EX.block).sort());
      expect(Object.keys(block.columns).sort()).toEqual(Object.keys(EX.block.columns).sort());
      for (const [s, r] of Object.entries(block.reads as Json)) {
        expect(Object.keys(r as Json).sort(), `${b} ${s}`).toEqual(Object.keys(EX.block.reads.AAA).sort());
      }
      const rows = served[b]?.rows;
      if (Array.isArray(rows)) expect(new Set(Object.keys(block.reads))).toEqual(new Set(rows.map((x: Json) => x.symbol)));
    }
  });

  it('every read reaches its four cells: numbers, mark, reason, base; nothing prints as a hole', () => {
    for (const b of BOARDS) {
      const raw = blockOf(served[b]);
      const block = rvolBlock(raw)!;
      const syms = Object.keys(raw.reads);
      expect(syms.length).toBeGreaterThan(0);
      const r = render(<table><thead><tr><RvolHeadCells block={block} /></tr></thead><tbody>
        {syms.map((s) => <tr key={s}><RvolCells block={block} symbol={s} /></tr>)}</tbody></table>);
      expect([...r.container.querySelectorAll('th')].map((t) => t.textContent)).toEqual(
        [raw.columns.rvol, raw.columns.turnover, raw.columns.context, raw.columns.base]);
      for (const s of syms) {
        const x = raw.reads[s];
        const vol = seen(r.getByTestId(`rvo-vol-${s}`));
        if (x.state === 'ok') {
          expect(vol).toContain(`${x.rvol.toFixed(2)}×`);
          expect(vol.startsWith(x.prior_rvol === null ? 'unavailable' : `${x.prior_rvol.toFixed(2)}×`)).toBe(true);
          if (x.mark_text) expect(vol).toContain(x.mark_text);
          expect(vol.includes('not final')).toBe(Boolean(x.mark_text && x.asof_text));
        } else {
          /* a partial bar's text gets the date of its own written_at (2026-12-30); every other text is as served */
          expect(vol).toBe(x.reason === 'partial_bar' ? x.text.replace('bar saved ', `bar saved ${x.written_at.slice(5, 10)} `) : x.text);
        }
        expect(seen(r.getByTestId(`rvo-turnover-${s}`))).toBe(haDollars(x.dollar_turnover));
        expect(seen(r.getByTestId(`rvo-context-${s}`))).toBe(x.context_text);
        expect(seen(r.getByTestId(`rvo-base-${s}`))).toBe(x.minute_text);
      }
      expect(r.container.textContent).not.toMatch(/NaN|undefined|null|Infinity/);
      cleanup();
    }
  });

  it('every crossed name is linked once in its section line; the notes and fold lines are the served ones', () => {
    for (const b of BOARDS) {
      const raw = blockOf(served[b]);
      const block = rvolBlock(raw)!;
      for (const s of raw.crossed as Json[]) {
        const names = (s.groups as Json[]).flatMap((g) => g.symbols as string[]);
        const r = render(<MemoryRouter><RvolCrossedLine block={block} section={s.section} shown={names} fromLabel="x" /></MemoryRouter>);
        expect([...r.container.querySelectorAll('a')].map((a) => a.textContent)).toEqual(names);
        for (const n of names) expect(raw.reads[n].crossed).toBe(true);
        cleanup();
      }
      const n = render(<><RvolNote block={block} fault={null} /><RvolFoldLines block={block} /></>);
      expect([...n.container.querySelectorAll('p')].map((p) => p.textContent)).toEqual(
        [raw.settle_text, raw.intraday.text, ...raw.lines].filter(Boolean));
      expect(n.container.textContent).not.toMatch(new RegExp(['b' + 'ounc', 'rebound', 'poised', 'predict', 'institutional'].join('|'), 'i'));
      cleanup();
    }
  });
});
