/* 🧾 tabSearch's News border rule (2026-12-04, News FUD spec §3.7): `view` / `run` are the News tab's own params, and
 * `view` is also 🚩 🏁's toggle (GG_VIEW_PARAM). Dropped crossing into or out of news; kept on a click on news itself.
 * Negative cases marked N. */
import { describe, expect, it } from 'vitest';
import { tabSearch } from './chartMaps';

const q = (from: string, t: Parameters<typeof tabSearch>[1]) => new URLSearchParams(tabSearch(new URLSearchParams(from), t));

describe('tabSearch — the News border', () => {
  it('news (view=fud&run) → gajjala drops both', () => {
    const p = q('tab=news&view=fud&run=2026-12-03&symbol=NVDA', 'gajjala');
    expect(p.get('tab')).toBe('gajjala');
    expect(p.has('view')).toBe(false);
    expect(p.has('run')).toBe(false);
    expect(p.get('symbol')).toBe('NVDA');
  });

  it('gajjala (view=timeline) → news drops view', () => {
    const p = q('tab=gajjala&view=timeline', 'news');
    expect(p.get('tab')).toBe('news');
    expect(p.has('view')).toBe(false);
  });

  it('news → news keeps both', () => {
    const p = q('tab=news&view=fud&run=2026-12-03', 'news');
    expect(p.get('view')).toBe('fud');
    expect(p.get('run')).toBe('2026-12-03');
  });

  it('N: zones → vcp keeps view and run (the rule is only at the News border)', () => {
    const p = q('tab=zones&view=x&run=y', 'vcp');
    expect(p.get('view')).toBe('x');
    expect(p.get('run')).toBe('y');
  });

  it('N: the input params are never mutated', () => {
    const prev = new URLSearchParams('tab=news&view=fud&run=2026-12-03');
    tabSearch(prev, 'hot_sectors');
    expect(prev.toString()).toBe('tab=news&view=fud&run=2026-12-03');
  });
});
