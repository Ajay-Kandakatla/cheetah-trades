/* The Antonacci tab's shared parts and their stylesheet (spec antonacci-dash rev 2 §9 WP-1, 2026-12-29). Negative cases marked N. */
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import SRC from './AntonacciParts.tsx?raw';
import { ANT_TONE_ICON, AntBar, AntPill, AntStatusCard } from './AntonacciParts';
import { cssProblems, cssTextProblems } from '../test/antonacciCss';
import type { AntTone } from '../lib/antonacciView';

afterEach(() => cleanup());
const TONES = Object.keys(ANT_TONE_ICON) as AntTone[];

describe('pill', () => {
  it('its text is exactly the words; the mark and the tone are attributes', () => {
    render(<AntPill text="Setup ready · watch only" tone="setup" dashed icon="▲" testid="p" />);
    const p = screen.getByTestId('p');
    expect(p.textContent).toBe('Setup ready · watch only');
    expect([p.dataset.antTone, p.dataset.icon, p.hasAttribute('data-dashed'), p.hasAttribute('data-solid')]).toEqual(['setup', '▲', true, false]);
  });
  it('N: colour is never the only signal: every tone has its own mark', () => {
    expect(new Set(TONES.map((t) => ANT_TONE_ICON[t])).size).toBe(6);
    for (const t of TONES) {
      const { container } = render(<AntPill text="x" tone={t} />);
      expect(container.querySelector('.ant-pill')!.getAttribute('data-icon')).toBe(ANT_TONE_ICON[t]);
    }
  });
});

describe('bar', () => {
  const S = { lo: 0, hi: 0.5 };
  const bar = (value: unknown, bench: unknown, scale: typeof S | null = S) => {
    cleanup();
    render(<AntBar value={value} bench={bench} scale={scale} what="12-1" />);
    return screen.getByRole('img');
  };
  it('says the two numbers and which is ahead', () => {
    expect(bar(0.5, 0.05).getAttribute('aria-label')).toBe('12-1 +50.0%, SPY +5.0%: ahead of SPY');
    expect(bar(0.01, 0.05).getAttribute('aria-label')).toBe('12-1 +1.0%, SPY +5.0%: behind SPY');
    expect(bar(0.05, 0.05).getAttribute('aria-label')).toBe('12-1 +5.0%, SPY +5.0%: level with SPY');
  });
  it('places the fill and the SPY mark by variables; N: never by an inline width', () => {
    const b = bar(0.5, 0.05);
    expect(['--ant-from', '--ant-to', '--ant-tick'].map((k) => b.style.getPropertyValue(k))).toEqual(['0%', '100%', '10%']);
    expect(b.children).toHaveLength(2);
    expect(b.outerHTML).not.toMatch(/[\s;"]width:/);
  });
  it('N: a missing number has no fill, no mark and says not known; it is never called behind', () => {
    for (const [v, s] of [[null, 0.05], [0.5, undefined], [NaN, 0.05], ['0.5', 0.05]] as const) {
      const b = bar(v, s);
      expect([b.dataset.lead, b.children.length, b.getAttribute('style')]).toEqual(['unknown', 0, null]);
      expect(b.getAttribute('aria-label')).toMatch(/n\/a.*: not known$/);
      expect(b.outerHTML).not.toMatch(/NaN|undefined|null/);
    }
  });
  it('N: no scale, no fill, and the words still stand', () => {
    const b = bar(0.5, 0.05, null);
    expect([b.dataset.lead, b.children.length]).toEqual(['ahead', 0]);
  });
});

describe('status card', () => {
  it('title, value on its own test id, and each line with its own tone', () => {
    render(<AntStatusCard testid="c" tone="warn" title="Absolute momentum" sub="SPY vs T-bill" value="SPY vs bill not known" valueTestid="v"
                          lines={[{ text: 'SPY 12-1 +6.0% · bill n/a' }, { text: 'Scan coverage: not served here', tone: 'none' }]} />);
    const c = screen.getByTestId('c');
    expect([c.tagName, c.dataset.antTone, screen.getByTestId('v').textContent]).toEqual(['DIV', 'warn', 'SPY vs bill not known']);
    const [a, b] = Array.from(c.querySelectorAll<HTMLElement>('.ant-status-line'));
    expect([a.dataset.antTone, a.dataset.icon, b.dataset.antTone, b.dataset.icon]).toEqual([undefined, undefined, 'none', ANT_TONE_ICON.none]);
    expect(c.querySelector('.ant-status-value')!.getAttribute('data-icon')).toBe(ANT_TONE_ICON.warn);
  });
});

describe('the source and the sheet', () => {
  it('N: no fetch, no store, no re-ranking, no banned word; only these imports', () => {
    const code = SRC.replace(/\/\*[\s\S]*?\*\//g, '');
    expect(code).not.toMatch(/fetch\(|useAntonacci|\/api\/|placeOrder|subscribe|pushKind|watchlist|gajjala|localStorage|\.sort\(/i);
    expect(SRC).not.toMatch(/bounce/i);
    expect(Array.from(code.matchAll(/(?:from|import) '([^']+)'/g)).map((m) => m[1])).toEqual(['react', '../lib/antonacci', '../lib/antonacciView', '../styles/antonacci.css']);
  });
  it('the sheet breaks no rule', () => { expect(cssProblems('antonacci.css')).toEqual([]); });
  const BAD: [string, string, RegExp][] = [
    ['a selector of another page', '.cm-tile { color: var(--ink); }', /not the tab's own/],
    ['one bad selector in a list', '.ant-pill, .sst-row { color: var(--ink); }', /"\.sst-row" is not/],
    ['a bad selector inside a media query', '@media (max-width: 720px) { td { color: var(--ink); } }', /"td" is not/],
    ['opacity', '.ant-key { opacity: 0.8; }', /no opacity/],
    ['an animation', '.ant-key { animation: x 1s; }', /nothing moves/],
    ['a transition', '.ant-key { transition: color 1s; }', /nothing moves/],
    ['keyframes', '@keyframes x { from { color: red; } }', /not allowed/],
    ['small type', '.ant-key { font-size: 0.72rem; }', /type under/],
    ['small type in px', '.ant-key { font-size: 11px; }', /type under/],
    ['small type in the shorthand', '.ant-key { font: 700 0.7rem/1.2 sans-serif; }', /type under/],
    ['nowrap on another part', '.ant-key { white-space: nowrap; }', /nowrap only/],
    ['nowrap on a lookalike', '.ant-number { white-space: nowrap; }', /nowrap only/],
    ['a raw hex', '.ant-key { color: #14b8a6; }', /hex colour/],
    ['a hex beside a var()', '.ant-key { background: color-mix(in srgb, var(--cm-teal, #14b8a6) 60%, #fff); }', /hex colour/],
    ['a fixed width', '.ant-key { min-width: 320px; }', /fixed width/],
    ['an unclosed rule', '.ant-key { color: var(--ink);', /not closed/],
    ['an empty sheet', '/* nothing */', /empty/],
  ];
  it.each(BAD)('N: the guard catches %s', (_, css, why) => { expect(cssTextProblems(css).join('\n')).toMatch(why); });
  it('N: the guard lets the allowed forms through', () => {
    expect(cssTextProblems('.ant-num, .ant-pill { white-space: nowrap; }\n[data-ant-tone="x"] { color: var(--cm-teal, #14b8a6); }\n:where(.ant-view) :where(*) { min-width: 0; }\n.ant-bar { width: 40px; font-size: 0.75rem; }')).toEqual([]);
  });
});
