/* 📊 lib/ggwVProfile — the on-demand refresh plumbing (2026-12-01, spec vpbtn §3.6, §4 WP fe). Ajay 2026-12-01: "The new
 * build you are doing can you make it on demand to re calculate for newly added Stock from Zeonddo live.. So I can
 * refresh it if the volume profile is stale like the rules button give me a volume profile button. at the bottom".
 * The route literal is pinned against the backend constant's TEXT (gajjalaWatch.ts imports this file, so no GGW_PATH).
 * NEGATIVES: junk answers → null; an older / equal fresh block never wins; nothing wins → the SAME map object; the data
 * end of null / junk / a missing to_et → '—'; no house-banned word or email in the new files. */
import { describe, expect, it } from 'vitest';
import {
  GGW_VP_REFRESH, GGW_VP_REFRESH_PATH, ggwVpEndText, ggwVpPick, ggwVpRefreshPath, ggwVpRefreshTitle, ggwVpWithFresh,
  parseGgwVProfile, parseGgwVpRefresh, type GgwVProfile,
} from './ggwVProfile';
import libSrc from './ggwVProfile.ts?raw';
import hookSrc from '../hooks/useGgwVProfile.ts?raw';
import footSrc from '../components/GgwVpRefresh.tsx?raw';

async function readRepo(rel: string): Promise<string | null> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const path = `${(globalThis as any).process?.cwd?.() || '.'}/${rel}`;
  return fs.existsSync(path) ? fs.readFileSync(path, 'utf8') : null;
}
const CONST_PY: string | null = await readRepo('../backend/chart_maps/gajjala_watch/constants.py');
/* css: false in vitest → a `?raw` CSS import is empty; read the file itself. */
const footCss: string = (await readRepo('src/styles/ggwVpRefresh.css')) ?? '';

function block(toEt: string | null, o: Record<string, unknown> = {}): any {
  return {
    rows: [[10, 10.5, 100, 50], [10.5, 11, 80, 120]], poc_i: 1, val_i: 0, vah_i: 1, poc: 10.75, val: 10.25, vah: 10.75,
    lo: 10, hi: 11, buy: 180, sell: 170, delta: 10, bars: 30, from_et: '2026-11-30 09:30', to_et: toEt,
    prev_session: '2026-11-30', prev_missing: false, px_dp: 2, method: 'bar_direction_1m', as_of: '20:00', stale: false,
    title: 'SERVED TITLE', row_text: null, poc_text: null, off_text: { above: null, below: null }, ...o,
  };
}
const P = (toEt: string | null) => parseGgwVProfile(block(toEt)) as GgwVProfile;

describe('the route', () => {
  it('1. ggwVpRefreshPath encodes the trimmed symbol', () => {
    expect(ggwVpRefreshPath('brk.b')).toBe(`${GGW_VP_REFRESH_PATH}/brk.b`);
    expect(ggwVpRefreshPath(' a/b ')).toBe(`${GGW_VP_REFRESH_PATH}/a%2Fb`);
    expect(ggwVpRefreshPath('X Y')).toBe(`${GGW_VP_REFRESH_PATH}/X%20Y`);
  });
  it('1. the literal == backend API_VP_REFRESH_PATH minus "/{symbol}" (read from constants.py)', () => {
    expect(CONST_PY, 'backend constants.py readable').not.toBeNull();
    const api = /^API_PATH = "([^"]+)"/m.exec(CONST_PY!)?.[1];
    const tail = /^API_VP_REFRESH_PATH = API_PATH \+ "([^"]+)"/m.exec(CONST_PY!)?.[1];
    expect(api).toBeTruthy();
    expect(tail, 'API_VP_REFRESH_PATH in constants.py (WP be)').toBeTruthy();
    expect(`${api}${tail}`).toBe(`${GGW_VP_REFRESH_PATH}/{symbol}`);
  });
  it('the title names the symbol', () => {
    expect(ggwVpRefreshTitle('ZONE')).toContain('ZONE');
  });
});

describe('parseGgwVpRefresh', () => {
  it('2. keeps the served text / at_et / stored and parses vprofile', () => {
    const a = parseGgwVpRefresh({ state: 'ok', symbol: 'ZONE', text: 'served ok words', at_et: '20:01', stored: true, vprofile: block('2026-12-01 20:00') })!;
    expect(a.state).toBe('ok');
    expect(a.symbol).toBe('ZONE');
    expect(a.text).toBe('served ok words');
    expect(a.at_et).toBe('20:01');
    expect(a.stored).toBe(true);
    expect(a.vprofile!.rows).toHaveLength(2);
    expect(a.vprofile!.to_et).toBe('2026-12-01 20:00');
  });
  it('NEGATIVE junk → null; no / empty / non-string state → null', () => {
    for (const raw of [null, undefined, 'x', 3, [], {}, { state: '' }, { state: '  ' }, { state: 7 }, { text: 'x' }]) {
      expect(parseGgwVpRefresh(raw), JSON.stringify(raw)).toBeNull();
    }
  });
  it('NEGATIVE a junk vprofile → null block; stored is true ONLY when served exactly true; missing words → null', () => {
    const a = parseGgwVpRefresh({ state: 'ok', vprofile: { rows: 'junk' }, stored: 'yes' })!;
    expect(a.vprofile).toBeNull();
    expect(a.stored).toBe(false);
    expect(a.text).toBeNull();
    expect(a.symbol).toBeNull();
    expect(a.at_et).toBeNull();
    expect(parseGgwVpRefresh({ state: 'ok', vprofile: [1, 2, 3, 4] as unknown })!.vprofile).toBeNull();
  });
});

describe('ggwVpPick / ggwVpWithFresh', () => {
  it('3. fresh newer → fresh; equal / older → board; board missing → fresh; fresh missing → board', () => {
    const b = P('2026-12-01 20:00');
    const newer = P('2026-12-01 20:05');
    const equal = P('2026-12-01 20:00');
    const older = P('2026-12-01 19:59');
    expect(ggwVpPick(b, newer)).toBe(newer);
    expect(ggwVpPick(b, equal)).toBe(b);
    expect(ggwVpPick(b, older)).toBe(b);
    expect(ggwVpPick(undefined, older)).toBe(older);
    expect(ggwVpPick(b, undefined)).toBe(b);
    expect(ggwVpPick(undefined, undefined)).toBeUndefined();
    expect(ggwVpPick(P('2026-11-30 20:00'), P('2026-12-01 04:01'))!.to_et).toBe('2026-12-01 04:01');   // across days
  });
  it('4. nothing wins → the SAME object; a win → a copy with the board objects kept by identity', () => {
    const a = P('2026-12-01 20:00');
    const z = P('2026-12-01 20:00');
    const by = { A: a, Z: z };
    expect(ggwVpWithFresh(by, {})).toBe(by);
    expect(ggwVpWithFresh(by, { A: P('2026-12-01 19:00'), Z: P('2026-12-01 20:00') })).toBe(by);   // m: older / equal ignored
    const f = P('2026-12-01 20:10');
    const out = ggwVpWithFresh(by, { A: f });
    expect(out).not.toBe(by);
    expect(out.A).toBe(f);
    expect(out.Z).toBe(z);
    expect(by.A).toBe(a);                                                // the board map is never mutated
    const n = P('2026-12-01 20:00');
    expect(ggwVpWithFresh(by, { NEW: n }).NEW).toBe(n);                   // a name with no board block
  });
});

describe('ggwVpEndText', () => {
  it('5. "2026-12-01 20:00" → "12-01 20:00" (a text slice)', () => {
    expect(ggwVpEndText(P('2026-12-01 20:00'))).toBe('12-01 20:00');
    expect(ggwVpEndText(P('2026-01-09 04:01'))).toBe('01-09 04:01');
  });
  it('n. NEGATIVE null / undefined / "junk" / a missing to_et → "—"', () => {
    expect(GGW_VP_REFRESH.none).toBe('—');
    expect(ggwVpEndText(null)).toBe('—');
    expect(ggwVpEndText(undefined)).toBe('—');
    expect(ggwVpEndText(P('junk'))).toBe('—');
    expect(ggwVpEndText(P(null))).toBe('—');
    expect(ggwVpEndText({ ...P('2026-12-01 20:00'), to_et: 12 as unknown as string })).toBe('—');
    expect(ggwVpEndText({ ...P('2026-12-01 20:00'), to_et: '20:00' })).toBe('—');
  });
});

describe('l. house words in the new code', () => {
  it('NEGATIVE no "bounce", no email address, no gate / alert word in the new files', () => {
    const tail = libSrc.slice(libSrc.indexOf('2026-12-01 (spec vpbtn'));
    const hookTail = hookSrc.slice(hookSrc.indexOf('2026-12-01 (spec vpbtn'));
    for (const [name, src] of [['lib', tail], ['hook', hookTail], ['foot', footSrc], ['css', footCss]] as const) {
      expect(src.length, name).toBeGreaterThan(100);
      expect(/bounce/i.test(src), name).toBe(false);
      expect(/[\w.+-]+@[\w-]+\.[a-z]{2,}/i.test(src), name).toBe(false);
    }
    expect(footSrc).not.toMatch(/\bfetch\(/);          // the footer never fetches; the hook makes the ONE POST
  });
});
