/* Relative-volume columns — the structure the CSS relies on, and the snapshot writer for scripts/rvol-obs-layout-probe.mjs
 * (spec_rvol A3, 2026-12-30). jsdom lays nothing out; the probe does, in a real browser:
 *   RVOL_LAYOUT_SNAPSHOT=<prefix> npx vitest run src/components/RvolObs.layout.test.tsx
 * writes <prefix><board>.html (with the block) and <prefix><board>.plain.html (without it). Synthetic boards only. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import type { ReactElement } from 'react';
import BnfDipTab from './BnfDipTab';
import OversoldTab from './OversoldTab';
import { ExplosiveGrowth } from './ExplosiveGrowth';
import { GROWTH_SYMBOLS, allBlock, bnfBlock, bnfPayload, clone, growthBlock, growthPayload, oversoldPayload } from './__fixtures__/rvolObsBoards';

const SNAP: string = (globalThis as { process?: { env?: Record<string, string | undefined> } })
  .process?.env?.RVOL_LAYOUT_SNAPSHOT || '';

type Board = { key: string; path: string; el: ReactElement; body: (rvol?: unknown) => unknown; block: () => unknown };
const BOARDS: Board[] = [
  { key: 'bnf', path: '/chart-maps/bnf-dip', el: <BnfDipTab />, body: bnfPayload, block: bnfBlock },
  { key: 'oversold', path: '/chart-maps/oversold', el: <OversoldTab />, body: oversoldPayload, block: () => allBlock('oversold') },
  { key: 'growth', path: '/growth/board', el: <ExplosiveGrowth />, body: growthPayload, block: longLine },
];

/** The growth block with many crossed names, so the probe sees the line wrap. */
function longLine() {
  const b = growthBlock();
  b.crossed[0].groups[0].symbols.push(...GROWTH_SYMBOLS.filter((s) => s.startsWith('ZQ')));
  return b;
}

async function mount(b: Board, body: unknown) {
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => ({
    ok: true, status: 200, json: async () => clone(String(u).includes(b.path) ? body : {}),
  }) as unknown as Response));
  const r = render(<MemoryRouter initialEntries={['/chart-maps']}>{b.el}</MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('tbody tr')).not.toBeNull());
  await new Promise((res) => setTimeout(res, 20));
  return r;
}
async function write(file: string, html: string) {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  (mod?.default || mod).writeFileSync(file, html, 'utf8');
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('relative volume — layout structure', () => {
  for (const b of BOARDS) {
    it(`${b.key}: without the block nothing of ours is in the page`, async () => {
      const { container } = await mount(b, b.body());
      expect(container.innerHTML).not.toContain('rvo-');
      if (SNAP) await write(`${SNAP}${b.key}.plain.html`, container.innerHTML);
    });

    it(`${b.key}: with the block every table keeps its own sideways scroll box and full rows`, async () => {
      const { container } = await mount(b, b.body(b.block()));
      const tables = [...container.querySelectorAll('table')];
      expect(tables.length).toBeGreaterThan(0);
      for (const t of tables) {
        expect(t.parentElement!.className).toMatch(/bd-table-wrap|os-table-wrap|eg-scroll/);
        const n = t.querySelectorAll('thead th').length;
        for (const tr of t.querySelectorAll('tbody tr')) expect(tr.children).toHaveLength(n);
        expect(t.querySelectorAll('thead th.rvo-h')).toHaveLength(4);
      }
      for (const line of container.querySelectorAll('.rvo-line')) expect(line.closest('table')).toBeNull();
      if (SNAP) await write(`${SNAP}${b.key}.html`, container.innerHTML);
    });
  }
});
