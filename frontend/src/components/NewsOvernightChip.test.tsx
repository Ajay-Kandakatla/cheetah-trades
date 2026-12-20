/* 📰 NewsOvernightChip — the served text and title verbatim, a <button> that navigates and stops the event
 * (spec news_track §4 fe-chip 3, 7). Negative cases marked N. The block is the §3.1 example, typed here. */
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { Link, MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { NewsOvernightChip } from './NewsOvernightChip';

const TITLE = 'Overnight news · session 2026-12-21 · Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET\n1 headline: 1 good, 0 bad, 0 unknown → bullish (score +1.00)\nUNMEASURED on this app\'s data — a label, not a forecast.\nTrack record: no session scored before the open has settled yet.\nDisplay only — gates nothing. Tap for the headlines.';
const BLOCK = {
  side: 'bullish', n: 1, score: 1.0, yes: 1, no: 0, unknown: 0,
  session: '2026-12-21', badge: 'UNMEASURED', measured: false,
  text: '📰 🟢 bullish · n 1 · UNMEASURED', title: TITLE,
  href: '/chart-maps?tab=news&view=overnight&session=2026-12-21',
};

function Loc() {
  const l = useLocation();
  return <p data-testid="loc">{l.pathname + l.search}</p>;
}

/** The chip inside a router <Link> parent with its own onClick spy — the tile root's shape. */
function mount(block: unknown, parentClick = vi.fn()) {
  render(
    <MemoryRouter initialEntries={['/start']}>
      <Routes>
        <Route path="*" element={(
          <>
            <Link to="/sepa/AAPL" onClick={parentClick} data-testid="parent">
              <NewsOvernightChip block={block} />
            </Link>
            <Loc />
          </>
        )} />
      </Routes>
    </MemoryRouter>,
  );
  return parentClick;
}

describe('NewsOvernightChip', () => {
  afterEach(() => cleanup());

  it('prints the served text and the five-line title verbatim, on a <button> with data-side', () => {
    mount(BLOCK);
    const el = screen.getByTestId('noc-chip');
    expect(el.tagName).toBe('BUTTON');
    expect(el.getAttribute('type')).toBe('button');
    expect(el.textContent).toBe(BLOCK.text);
    expect(el.getAttribute('title')).toBe(TITLE);
    expect(el.getAttribute('title')!.split('\n')).toHaveLength(5);
    expect(el.getAttribute('data-side')).toBe('bullish');
    expect(el.className).toBe('cm-badge cm-badge-muted noc-chip noc-chip--bullish');
  });

  it('carries the wrapper class it is given', () => {
    render(<MemoryRouter><NewsOvernightChip block={{ ...BLOCK, side: 'bearish' }} className="sepa-tag" /></MemoryRouter>);
    expect(screen.getByTestId('noc-chip').className).toBe('sepa-tag sepa-tag-muted noc-chip noc-chip--bearish');
  });

  it('a click navigates to the served href and reaches neither the parent link nor its onClick', () => {
    const spy = mount(BLOCK);
    expect(screen.getByTestId('loc').textContent).toBe('/start');
    fireEvent.click(screen.getByTestId('noc-chip'));
    expect(screen.getByTestId('loc').textContent).toBe(BLOCK.href);
    expect(spy).not.toHaveBeenCalled();
  });

  it('N: a parent onClick on a plain div is not reached either', () => {
    const spy = vi.fn();
    render(<MemoryRouter><div onClick={spy}><NewsOvernightChip block={BLOCK} /></div></MemoryRouter>);
    fireEvent.click(screen.getByTestId('noc-chip'));
    expect(spy).not.toHaveBeenCalled();
  });

  it('N: null / undefined / {} / [] / "x" → renders nothing', () => {
    for (const b of [null, undefined, {}, [], 'x', [BLOCK], { ...BLOCK, side: 'up' }, { ...BLOCK, text: '' }]) {
      const { container } = render(<MemoryRouter><NewsOvernightChip block={b} /></MemoryRouter>);
      expect(container.innerHTML).toBe('');
      cleanup();
    }
  });

  it('N: href null (or a hostile href) → the click navigates nowhere and still does not reach the parent', () => {
    for (const href of [null, 'https://x', 'javascript:alert(1)', '//evil', '/sepa']) {
      const spy = mount({ ...BLOCK, href });
      fireEvent.click(screen.getByTestId('noc-chip'));
      expect(screen.getByTestId('loc').textContent).toBe('/start');
      expect(spy).not.toHaveBeenCalled();
      cleanup();
    }
  });
});

/* tsc-safe source read (the BnfDipTab.test precedent): no node types in the app tsconfig; vitest runs from frontend/. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

describe('source guards (fe-chip 7)', () => {
  const FILES = [
    'src/lib/newsOvernightChip.ts', 'src/hooks/useNewsOvernightChips.ts', 'src/components/NewsOvernightChip.tsx',
    'src/styles/newsOvernightChip.css',
  ];

  it('N: no e-mail address, no dangerouslySetInnerHTML, no "b-ounce" in the new files', async () => {
    for (const f of FILES) {
      const src = await readSource(f);
      expect(src, f).not.toMatch(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/);
      expect(src, f).not.toContain('dangerouslySetInnerHTML');
      expect(src.toLowerCase(), f).not.toContain('b' + 'ounce');
    }
  });

  it('N: no anchor and no <Link in the chip component; no import from hooks/useUser anywhere new', async () => {
    const chip = await readSource('src/components/NewsOvernightChip.tsx');
    expect(chip).not.toMatch(/<a[\s>]/);
    expect(chip).not.toContain('<Link');
    expect(chip).not.toMatch(/import\s*\{[^}]*\bLink\b[^}]*\}\s*from/);
    for (const f of FILES) expect(await readSource(f), f).not.toMatch(/from\s+['"][./]*hooks\/useUser['"]|from\s+['"]\.\/useUser['"]/);
    expect(await readSource('src/hooks/useNewsOvernightChips.ts')).toContain("from './userCache'");
  });

  it('the hook types no interval: it reads the served refresh_sec only', async () => {
    expect(await readSource('src/hooks/useNewsOvernightChips.ts')).not.toMatch(/\b1800\b|\b1_?800_?000\b/);
    expect(await readSource('src/lib/newsOvernightChip.ts')).toContain('rs * 1000');
  });

  it('the mounts: one JSX line each, after the 🩳 / promo chips', async () => {
    const pc = await readSource('src/components/PatternChart.tsx');
    const si = pc.indexOf("<ShortInterestChip symbol={tile.symbol} />");
    const noc = pc.indexOf('<NewsOvernightChip block={tile.news_overnight} />');
    expect(si).toBeGreaterThan(0);
    expect(noc).toBeGreaterThan(si);
    expect(pc.split('<NewsOvernightChip').length - 1).toBe(1);
    const card = await readSource('src/components/SepaCandidateCard.tsx');
    const promo = card.indexOf('<PromoOriginChip symbol={row.symbol} />');
    const sym = card.indexOf('<NewsOvernightSymbolChip symbol={row.symbol} />');
    expect(promo).toBeGreaterThan(0);
    expect(sym).toBeGreaterThan(promo);
    expect(card.split('<NewsOvernightSymbolChip').length - 1).toBe(1);
  });
});
