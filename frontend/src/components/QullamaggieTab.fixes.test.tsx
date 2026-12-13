/* 🇸🇪 Qullamaggie tab review fixes (2026-12-13). Ajay 2026-12-13: "I need his setup with scanners and watch list and
 * find stocks like he does and find other pages where his strategies are mentioned".
 * Base payload = the backend's served fixture (tests/fixtures/qulla_served_2026_12_13.json, written by served()).
 * 1. The list and 5-day headers read the floors the counts were TAKEN under (`built_under`, per key over
 *    `thresholds`), so a deployed $20M / 6% flip never relabels counts taken at $10M / 5%.
 * 2. No EP doc → the served `ep_empty` reason, never an empty line.
 * NEGATIVES: an absent / non-object built_under falls back to `thresholds`; the EP header keeps `thresholds` (the EP doc
 * is built by its own 09:20 pass); a served EP never shows the absent reason. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import QullamaggieTab from './QullamaggieTab';
import type { QlPayload } from '../lib/qullamaggie';

async function served(): Promise<QlPayload> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return JSON.parse(fs.readFileSync(`${root}/../backend/tests/fixtures/qulla_served_2026_12_13.json`, 'utf8'));
}

function stub(body: unknown) {
  const f = vi.fn(async () => ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body)) }) as unknown as Response);
  vi.stubGlobal('fetch', f);
  return f;
}
async function mount() {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=qullamaggie']}><QullamaggieTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.ql-board:not([data-state="loading"])')).not.toBeNull());
  return r;
}
const pick = (r: ReturnType<typeof render>, key: string) => { fireEvent.click(r.getByTestId(`ql-sec-${key}`)); };

/* The flip: the doc was built at $10M / 5%, today's QR says $20M / 6%. */
async function flipped(): Promise<QlPayload> {
  const p = await served();
  p.thresholds = { ...p.thresholds!, DVOL_MIN: 20_000_000, ADR_MIN_PCT: 6, BASE_DVOL_MIN: 3_000_000 };
  p.built_under = { ...p.built_under!, DVOL_MIN: 10_000_000, ADR_MIN_PCT: 5, BASE_DVOL_MIN: 1_500_000 };
  p.lists![0].filtered = { price: 1, unknown: 0, dollar_vol: 70, adr: 35 };
  p.p5!.gainers!.filtered = { price: 1, unknown: 0, shares: 2, dollar_vol: 40, adr: 3 };
  return p;
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('🇸🇪 headers read the floors the counts were taken under', () => {
  it('the served fixture still renders (the backend contract, incl. ep_empty)', async () => {
    const p = await served();
    expect(p).toHaveProperty('ep_empty');
    stub(p);
    const r = await mount();
    pick(r, 'g1');
    expect(r.getByTestId('ql-list-head-g1').textContent).toContain('under $10.0M $vol');
  });
  it('a list header prints built_under ($10M / 5%), not today’s thresholds ($20M / 6%)', async () => {
    stub(await flipped());
    const r = await mount();
    pick(r, 'g1');
    const h = r.getByTestId('ql-list-head-g1').textContent!;
    expect(h).toContain('70 under $10.0M $vol');
    expect(h).toContain('35 under 5% ADR');
    expect(h).not.toContain('$20.0M');
    expect(h).not.toContain('6% ADR');
  });
  it('the 5-day header prints built_under too', async () => {
    stub(await flipped());
    const r = await mount();
    pick(r, 'p5_up');
    const h = r.getByTestId('ql-p5-head-p5_up').textContent!;
    expect(h).toContain('$1.5M');
    expect(h).not.toContain('$3.0M');
  });
  it('NEGATIVE: built_under null → the header falls back to thresholds', async () => {
    const p = await flipped();
    p.built_under = null;
    stub(p);
    const r = await mount();
    pick(r, 'g1');
    const h = r.getByTestId('ql-list-head-g1').textContent!;
    expect(h).toContain('70 under $20.0M $vol');
    expect(h).toContain('35 under 6% ADR');
  });
  it('NEGATIVE: a built_under missing a key falls back to thresholds for that key only', async () => {
    const p = await flipped();
    delete (p.built_under as Record<string, unknown>).ADR_MIN_PCT;
    stub(p);
    const r = await mount();
    pick(r, 'g1');
    const h = r.getByTestId('ql-list-head-g1').textContent!;
    expect(h).toContain('70 under $10.0M $vol');
    expect(h).toContain('35 under 6% ADR');
  });
  it('NEGATIVE: the EP header keeps today’s thresholds (the EP doc is built by its own premarket pass)', async () => {
    const p = await flipped();
    p.thresholds = { ...p.thresholds!, EP_GAP_MIN_PCT: 12 };
    p.built_under = { ...p.built_under!, EP_GAP_MIN_PCT: 10 };
    stub(p);
    const r = await mount();
    pick(r, 'ep');
    expect(r.getByTestId('ql-ep-head').textContent).toContain('12%');
  });
});

describe('🇸🇪 no EP doc → the served reason', () => {
  it('ep null → the ep_empty line is printed', async () => {
    const p = await served();
    p.ep = null;
    p.ep_empty = 'No premarket EP pass yet for 2026-12-14.';
    stub(p);
    const r = await mount();
    pick(r, 'ep');
    expect(r.getByTestId('ql-empty-ep').textContent).toBe('No premarket EP pass yet for 2026-12-14.');
    expect(r.queryByTestId('ql-table-ep')).toBeNull();
  });
  it('NEGATIVE: ep null and no ep_empty → an empty line, never "null" / "undefined"', async () => {
    const p = await served();
    p.ep = null;
    p.ep_empty = null;
    stub(p);
    const r = await mount();
    pick(r, 'ep');
    expect(r.getByTestId('ql-empty-ep').textContent).toBe('');
    expect(r.container.textContent).not.toMatch(/undefined|null/);
  });
  it('NEGATIVE: a served EP never prints the absent reason', async () => {
    const p = await served();
    expect(p.ep).not.toBeNull();
    p.ep_empty = 'No premarket EP pass yet for 2026-12-14.';
    stub(p);
    const r = await mount();
    pick(r, 'ep');
    expect(r.container.textContent).not.toContain('No premarket EP pass');
    expect(r.queryByTestId('ql-table-ep')).not.toBeNull();
  });
});
