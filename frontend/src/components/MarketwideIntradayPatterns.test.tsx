import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MarketwideIntradayPatterns } from './MarketwideIntradayPatterns';
vi.mock('./PatternChart', () => ({ PatternChart: () => <div data-testid="pattern-chart" /> }));

afterEach(() => vi.unstubAllGlobals());

describe('independent marketwide screener', () => {
  it('shows all three scans, coverage, and a chart on demand; no scan on open', async () => {
    const paths: string[] = [];
    const row = { symbol: 'LARGE', status: 'ready', frame: '5m', bar_as_of: '2026-12-30 15:55',
      price: 30, trigger: 31, stop: 29, risk_pct: 6.45, volume: 1000, cycles: null, criteria: [] };
    vi.stubGlobal('fetch', vi.fn(async (u: string, opts?: RequestInit) => {
      paths.push(String(opts?.method || 'GET') + ' ' + u);
      return { ok: true, json: async () => u.includes('/chart/') ? { '5m': { bars: [], curves: [] } } :
        { run_id: 'a'.repeat(32), status: 'partial', total: 5500, done: 5500, coverage: { read: 5498, failed: 2 },
          counts: { horizontal_fade: 1 }, matched: 1, results: [row] } };
    }));
    render(<MarketwideIntradayPatterns />);
    await screen.findByText('LARGE');
    expect(screen.getByText(/5500 \/ 5500 attempted/)).toBeTruthy();
    expect(screen.getByText(/Failed: 2/)).toBeTruthy();
    expect(paths.every(p => p.startsWith('GET'))).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Chart LARGE' }));
    await screen.findByTestId('pattern-chart');
    fireEvent.click(screen.getByRole('button', { name: /Reversal Squeeze/ }));
    await waitFor(() => expect(paths.some(p => p.includes('setup=reversal_squeeze'))).toBe(true));
    fireEvent.click(screen.getByRole('button', { name: 'Scan all stocks' }));
    await waitFor(() => expect(paths.some(p => p.startsWith('POST') && p.includes('/scan'))).toBe(true));
  });
  it('shows explicit no-scan state instead of claiming zero matches', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => ({ status: 'not_run', results: [], matched: 0 }) })));
    render(<MarketwideIntradayPatterns />);
    expect(await screen.findByText(/No scan yet/)).toBeTruthy();
  });
});
