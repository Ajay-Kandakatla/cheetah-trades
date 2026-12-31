/* The three requests of the Intraday Patterns screener (2026-12-31), all on the scan's own stored results. The two reads
 * are Mongo reads; ipScan is the manual full-market sweep and runs only from its button. */
import { API } from './apiBase';
import type { IpCharts, IpResult, IpSetup } from './intradayPatterns';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(API + path, { credentials: 'include', cache: 'no-store', ...options });
  if (!res.ok) throw new Error('Screener request failed (' + res.status + ')');
  return await res.json() as T;
}

export const ipResults = (setup: IpSetup, offset: number, limit: number): Promise<IpResult> =>
  request<IpResult>(`/patterns/intraday/results?setup=${setup}&offset=${offset}&limit=${limit}`);

export const ipChart = (symbol: string, runId: string, signal?: AbortSignal): Promise<IpCharts> =>
  request<IpCharts>(`/patterns/intraday/chart/${encodeURIComponent(symbol)}?run_id=${encodeURIComponent(runId)}`, { signal });

export const ipScan = (): Promise<unknown> => request('/patterns/intraday/scan', { method: 'POST' });
