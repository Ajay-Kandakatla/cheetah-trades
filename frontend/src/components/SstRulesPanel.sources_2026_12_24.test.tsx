/* 📐 SEPA Short Term — the Rules / Playbook panel keeps the video stamps and links (fix 2026-12-24 evening: the panel
 * read `at`, the rules module serves start / end / url / basis). Negative cases marked N. */
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import FX from './__fixtures__/sst_2026_12_24.json';
import { SstRulesPanel } from './SstRulesPanel';
import { parseRules } from '../lib/sepaShortTerm';

const RULES = parseRules(JSON.parse(JSON.stringify(FX.rules)))!;
afterEach(cleanup);
const open = () => { render(<SstRulesPanel rules={RULES} error={false} />); fireEvent.click(screen.getByTestId('sst-rules-toggle')); };

describe('Rules / Playbook — sources', () => {
  it('a video source prints its stamp and links to the clip start, the caption basis as its title', () => {
    open();
    const pp = screen.getByTestId('sst-rule-SST-PP');
    expect(pp.textContent).toContain('video_minervini 4:40–5:01');
    const a = within(pp).getAllByTestId('sst-source-link').find((x) => x.textContent?.includes('4:40'))!;
    expect(a.getAttribute('href')).toBe('https://www.youtube.com/watch?v=8x5KrPGtkNc&t=280s');
    expect(a.getAttribute('target')).toBe('_blank');
    expect(a.getAttribute('rel')).toBe('noopener noreferrer');
    expect(a.getAttribute('title')).toMatch(/auto-captions/);
  });
  it('a param sourced to a video keeps its link too', () => {
    open();
    const p = screen.getByTestId('sst-param-SST-S5W-below_ma50_max_pct');
    expect(p.textContent).toContain('3:58–4:15');
    expect(within(p).getByTestId('sst-source-link').getAttribute('href')).toMatch(/&t=238s$/);
  });
  it('N: a book page is text, never a link', () => {
    open();
    const stop = screen.getByTestId('sst-param-SST-F6-stop_max_pct');
    expect(stop.textContent).toMatch(/tlsw p\.\d+/);
    expect(within(stop).queryByTestId('sst-source-link')).toBeNull();
  });
  it('N: every link in the panel goes to a served http(s) URL', () => {
    open();
    const served = new Set((FX.rules.rules as any[]).flatMap((r) => [...(r.sources ?? []), ...Object.values(r.params ?? {}).map((p: any) => p.source)])
      .filter((s: any) => s?.url).map((s: any) => s.url));
    for (const a of screen.getAllByTestId('sst-source-link')) {
      const href = a.getAttribute('href') ?? '';
      expect(href).toMatch(/^https:\/\//);
      expect(served.has(href.replace(/[?&]t=\d+s$/, ''))).toBe(true);
    }
  });
});
