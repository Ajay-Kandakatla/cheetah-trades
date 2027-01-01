/* 📌 curatedCatalysts (2026-12-31): company and sector apart, dated, sourced, marked; an empty list is "not on file". */
import { describe, expect, it } from 'vitest';
import {
  CATALYST_EMPTY_TEXT, CATALYST_STATUS_LABEL, CURATED_CATALYSTS, catalystChipText, catalystsFor, type CuratedCatalyst,
} from './curatedCatalysts';

const DAY = /^\d{4}-\d{2}-\d{2}$/;

describe('the list', () => {
  it('every row is dated, sourced with an https link, and carries the day it was read', () => {
    const ids = new Set<string>();
    for (const r of CURATED_CATALYSTS) {
      expect(ids.has(r.id), r.id).toBe(false);
      ids.add(r.id);
      expect(r.date, r.id).toMatch(DAY);
      expect(r.readOn, r.id).toMatch(DAY);
      expect(r.source.published, r.id).toMatch(DAY);
      expect(r.source.url, r.id).toMatch(/^https:\/\//);
      expect(r.source.name.trim().length, r.id).toBeGreaterThan(3);
      expect(r.readOn >= r.source.published, r.id).toBe(true);
      expect(r.tickers.length, r.id).toBeGreaterThan(0);
      for (const t of r.tickers) expect(t, r.id).toMatch(/^[A-Z.]+$/);
      expect(['confirmed', 'proposal', 'rumor'], r.id).toContain(r.status);
      expect(r.scope === 'sector' ? !!r.sector : !r.sector, r.id).toBe(true);
    }
  });

  it('NEGATIVE: no row calls a direction — a catalyst is never a bullish or bearish read', () => {
    for (const r of CURATED_CATALYSTS) {
      expect(`${r.title} ${r.detail}`.toLowerCase(), r.id).not.toMatch(/bullish|bearish|\bbuy\b|\bsell\b|upside|downside/);
    }
  });

  it('NEGATIVE: a rumor names that it has no source; a proposal says it is not final', () => {
    for (const r of CURATED_CATALYSTS) {
      if (r.status === 'rumor') expect(r.detail.toLowerCase(), r.id).toMatch(/unattributed|no official|not announced/);
      if (r.status === 'proposal') expect(r.detail.toLowerCase(), r.id).toMatch(/non-binding|proposed|no .*confirmed|subject to/);
    }
  });
});

describe('CRML', () => {
  const set = catalystsFor('crml');
  const by = (id: string) => [...set.company, ...set.sector].find((r) => r.id === id)!;

  it('company and sector rows are apart and newest first', () => {
    expect(set.company.map((r) => r.date)).toEqual(['2026-12-21', '2026-12-21', '2026-12-04', '2026-11-05']);
    expect(set.sector.map((r) => r.date)).toEqual(['2026-12-30', '2026-12-29']);
    expect(set.company.every((r) => r.scope === 'company') && set.sector.every((r) => r.scope === 'sector')).toBe(true);
  });

  it('the Velta acquisition is confirmed (binding) with its dilution term; the divestment LOI is only a proposal', () => {
    const a = by('crml-velta-acquisition-2026-12-21');
    expect(a.status).toBe('confirmed');
    expect(a.detail).toContain('7,785,000');
    expect(a.detail).toContain('US$13 million');
    expect(a.detail).toMatch(/UNCAPPED.*20-day VWAP is under \$5\.00/);
    const d = by('crml-velta-divestment-loi-2026-12-21');
    expect(d.status).toBe('proposal');
    expect(d.detail).toMatch(/Non-binding.*US\$31\.5 million gross cash.*33%/);
  });

  it('the pilot plant is confirmed; the Q1 concentrate is a target subject to approvals', () => {
    const p = by('crml-tanbreez-pilot-plant-2026-12-04');
    expect(p.status).toBe('confirmed');
    expect(p.detail).toMatch(/TARGET for Q1 2027, subject to/);
  });

  it('NEGATIVE: the Myanmar item is a proposal with no shutdown; the China item is a rumor with no restriction', () => {
    const t = by('ree-thailand-myanmar-mines-2026-12-29');
    expect(t.status).toBe('proposal');
    expect(t.detail).toMatch(/no shutdown is confirmed/);
    const c = by('ree-china-export-curb-talk-2026-12-30');
    expect(c.status).toBe('rumor');
    expect(c.detail).toMatch(/No official restriction/);
  });
});

describe('no data', () => {
  it('NEGATIVE: an unknown, empty or missing symbol has two empty lists and the coverage-limited words', () => {
    for (const s of ['ZZZZ', '', '   ', null, undefined]) {
      const set = catalystsFor(s);
      expect(set).toEqual({ company: [], sector: [] });
      expect(catalystChipText(set)).toBe('📌 no catalyst on file (coverage is limited)');
    }
    expect(CATALYST_EMPTY_TEXT).toContain('coverage is limited');
    expect(CATALYST_EMPTY_TEXT).not.toMatch(/^no catalyst$/i);
  });

  it('a sector-only name counts its sector rows and still has no company row', () => {
    const set = catalystsFor('MP');
    expect(set.company).toEqual([]);
    expect(catalystChipText(set)).toBe('📌 Catalysts on file: 0 company · 2 sector · 2 not confirmed');
  });
});

describe('the chip words', () => {
  it('counts only, and says how many are not confirmed', () => {
    expect(catalystChipText(catalystsFor('CRML'))).toBe('📌 Catalysts on file: 4 company · 2 sector · 3 not confirmed');
  });

  it('NEGATIVE: all-confirmed rows add no "not confirmed" and never a direction word', () => {
    const row: CuratedCatalyst = { ...CURATED_CATALYSTS[0], id: 'x', tickers: ['AAA'], status: 'confirmed' };
    const text = catalystChipText(catalystsFor('AAA', [row]));
    expect(text).toBe('📌 Catalysts on file: 1 company · 0 sector');
    expect(Object.values(CATALYST_STATUS_LABEL).join(' ').toLowerCase()).not.toMatch(/bullish|bearish/);
  });
});
