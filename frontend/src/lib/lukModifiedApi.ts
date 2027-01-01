/* lukModifiedApi — the one fetch of the LUK-MODIFIED tab and the chart memory (2026-12-31, spec §3). */
import { API } from './apiBase';
import { LKM_PATH, LkmChartQueue, type LkmChartAnswer } from './lukModified';

/** One request. A refusal keeps the server's own sentence when it sent one. */
export async function lkmRequest<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(API + LKM_PATH + path, { credentials: 'include', cache: 'no-store', ...options });
  if (!res.ok) {
    if (res.status === 403) throw new Error('Owner only.');
    const said = await Promise.resolve().then(() => res.json()).then((b) => b?.detail, () => null);
    throw new Error(typeof said === 'string' && said ? said : `Request failed (${res.status}).`);
  }
  return await res.json() as T;
}

/** Charts already read, and the ones on the way. Live keys start with the run id, study keys with `study|`. */
let charts = new LkmChartQueue<LkmChartAnswer>();
export const lkmCharts = (): LkmChartQueue<LkmChartAnswer> => charts;
export function __resetLkmCharts(): void { charts = new LkmChartQueue<LkmChartAnswer>(); }
