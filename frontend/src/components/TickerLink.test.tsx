/* TickerLink — the href it actually builds.
 *
 * Ajay 2026-08-17: "Take me to the setup tab cirect from chart maps and demand
 * zone page" + the URL he pasted, /sepa/MOS?tab=setup&from=chart-maps.
 * (2026-09-03: the page default is now Supply / Demand and those callers stopped
 * asking for setup — tab="setup" below is just an arbitrary explicit tab; the
 * component itself never picks a default, see lib/sepaTabs.ts.)
 *
 * Why these are href assertions and not click assertions: the whole point of
 * this component is that the destination lives in a REAL anchor, so Cmd-click,
 * middle-click and "copy link address" all produce the same page a plain click
 * does. A test that only drove onClick would pass while the three of those
 * silently dropped the tab.
 */
import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { TickerLink } from './TickerLink';

vi.mock('./WatchlistButton', () => ({ WatchlistButton: () => null }));
vi.mock('./TickerPrice', () => ({ TickerPrice: () => null }));

const href = (ui: React.ReactElement) => {
  render(<MemoryRouter>{ui}</MemoryRouter>);
  return screen.getByRole('link').getAttribute('href') || '';
};

describe('TickerLink href', () => {
  it('lands on the setup tab and remembers the source page', () => {
    expect(href(<TickerLink ticker="MOS" tab="setup" fromKey="supply-demand" />))
      .toBe('/sepa/MOS?tab=setup&from=supply-demand');
  });

  it('still produces a bare ticker link when neither is asked for', () => {
    // Every pre-existing callsite passes neither — none of them may gain a `?`.
    expect(href(<TickerLink ticker="NVDA" />)).toBe('/sepa/NVDA');
  });

  it('carries the tab even with no source key', () => {
    expect(href(<TickerLink ticker="NVDA" tab="setup" />)).toBe('/sepa/NVDA?tab=setup');
  });

  it('encodes a symbol that would otherwise break the path', () => {
    expect(href(<TickerLink ticker="BRK.B" tab="setup" />))
      .toBe('/sepa/BRK.B?tab=setup');
  });

  // --- negatives ---

  it('drops an unregistered source key rather than writing a dead param', () => {
    // Same rule as withSource: ?from= is only ever written for a key the
    // destination can resolve, so a read of that param is always trustworthy.
    expect(href(<TickerLink ticker="NVDA" tab="setup" fromKey="evil" />))
      .toBe('/sepa/NVDA?tab=setup');
  });

  it('does not write an empty tab param', () => {
    expect(href(<TickerLink ticker="NVDA" tab="" />)).toBe('/sepa/NVDA');
  });

  it('keeps the router state fallback alongside the query params', () => {
    // Belt and braces: state carries a human label the URL registry does not
    // know ("Back in Demand"), and it is what the back button prefers.
    render(
      <MemoryRouter>
        <TickerLink ticker="MOS" tab="setup" fromKey="supply-demand"
                    fromLabel="Back in Demand" />
      </MemoryRouter>,
    );
    expect(screen.getByRole('link')).toHaveAttribute(
      'href', '/sepa/MOS?tab=setup&from=supply-demand');
  });
});

// ── derived ?from= (Ajay 2026-08-24: "back button from supply demand doesnt
//    take me to same page ... it goes to sepa always") ───────────────────────
// A link opened in a fresh tab has no router state and no history, so the
// destination's back button can only read ?from=. It used to be opt-in per
// callsite and most Supply & Demand links forgot it; now it derives from the
// page the link is rendered on.
const hrefAt = (path: string, ui: React.ReactElement) => {
  render(<MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>);
  return screen.getByRole('link').getAttribute('href') || '';
};

describe('TickerLink derived source', () => {
  it('a link rendered on Supply & Demand carries ?from= without being asked', () => {
    expect(hrefAt('/supply-demand', <TickerLink ticker="CR" />))
      .toBe('/sepa/CR?from=supply-demand');
  });

  it('the derived key never overrides an explicit one', () => {
    expect(hrefAt('/supply-demand', <TickerLink ticker="CR" fromKey="chart-maps" />))
      .toBe('/sepa/CR?from=chart-maps');
  });

  it('an unregistered page still produces a bare link', () => {
    // Every page outside the registry keeps its old behaviour exactly.
    expect(hrefAt('/portfolio', <TickerLink ticker="CR" />)).toBe('/sepa/CR');
  });

  it('tab and derived source ride together', () => {
    expect(hrefAt('/demand-zones', <TickerLink ticker="CR" tab="setup" />))
      .toBe('/sepa/CR?tab=setup&from=demand-zones');
  });
});


/* openTickerWithModifier's optional `tab` (2026-09-25) — the Catalysts cards
 * and rows that cannot be an <a> land on Supply & Demand through it. */
import { openTickerWithModifier } from './TickerLink';

describe('openTickerWithModifier tab', () => {
  const loc = { pathname: '/chart-maps', search: '?tab=catalysts&sub=frenzy' };
  const parse = (u: string) => new URL(u, 'http://x');

  it('a plain click navigates to the asked tab and keeps the source + its sub-tab', () => {
    const nav = vi.fn();
    openTickerWithModifier({ button: 0 } as never, nav, loc, 'EOSE', 'Catalysts', 'supply');
    const u = parse(nav.mock.calls[0][0]);
    expect(u.pathname).toBe('/sepa/EOSE');
    expect(u.searchParams.get('tab')).toBe('supply');
    expect(u.searchParams.get('from')).toBe('chart-maps');
    expect(u.searchParams.get('from_q')).toBe('tab=catalysts&sub=frenzy');
    expect(nav.mock.calls[0][1].state.label).toBe('Catalysts');
  });

  it('⌘-click opens the same tab in a new window and does not navigate here', () => {
    const nav = vi.fn();
    const open = vi.spyOn(window, 'open').mockImplementation(() => null);
    openTickerWithModifier({ metaKey: true, button: 0 } as never, nav, loc, 'EOSE', 'Catalysts', 'supply');
    expect(nav).not.toHaveBeenCalled();
    expect(parse(open.mock.calls[0][0] as string).searchParams.get('tab')).toBe('supply');
    open.mockRestore();
  });

  it('NEGATIVE — no tab asked → no tab param (every older caller is unchanged)', () => {
    const nav = vi.fn();
    openTickerWithModifier(undefined, nav, loc, 'EOSE', 'Catalysts');
    const u = parse(nav.mock.calls[0][0]);
    expect(u.searchParams.has('tab')).toBe(false);
    expect(u.searchParams.get('from')).toBe('chart-maps');
  });

  it('NEGATIVE — an unregistered page still gets the tab, just no source', () => {
    const nav = vi.fn();
    openTickerWithModifier(undefined, nav, { pathname: '/nowhere', search: '' }, 'EOSE', undefined, 'supply');
    expect(nav.mock.calls[0][0]).toBe('/sepa/EOSE?tab=supply');
  });
});

/* The three props and the label the ticker links added (2026-12-26, spec §3.3). */
import { cleanup, fireEvent } from '@testing-library/react';
import { Route, Routes, useLocation } from 'react-router-dom';

describe('TickerLink: testid, ariaLabel, stop and the source label', () => {
  const Detail = () => { const l = useLocation(); return <p data-testid="detail">{JSON.stringify(l.state)}</p>; };
  const mount = (ui: React.ReactElement, at = '/chart-maps?tab=patterns') => {
    const row = vi.fn(), key = vi.fn();
    render(
      <MemoryRouter initialEntries={[at]}>
        <Routes>
          <Route path="/sepa/:t" element={<Detail />} />
          <Route path="*" element={<div onClick={row} onKeyDown={key}>{ui}</div>} />
        </Routes>
      </MemoryRouter>);
    return { row, key, a: screen.getByRole('link') };
  };

  it('writes the id and the name; without them neither attribute exists', () => {
    const { a } = mount(<TickerLink ticker="CR" showWatchlist={false} testid="x" ariaLabel="Open CR" />);
    expect([a.dataset.testid, a.getAttribute('aria-label')]).toEqual(['x', 'Open CR']);
    cleanup();
    const plain = mount(<TickerLink ticker="CR" showWatchlist={false} />).a;
    expect([plain.hasAttribute('data-testid'), plain.hasAttribute('aria-label')]).toEqual([false, false]);
  });
  it('stop keeps the click, modified or not, and Enter from the row; it still opens the page', () => {
    const { row, key, a } = mount(<TickerLink ticker="CR" showWatchlist={false} stop />);
    fireEvent.click(a, { metaKey: true });
    fireEvent.keyDown(a, { key: 'Enter' });
    expect(key).not.toHaveBeenCalled();
    fireEvent.keyDown(a, { key: 'Escape' });
    expect(key).toHaveBeenCalledTimes(1);                       // Escape still closes what is around it
    fireEvent.click(a);
    expect(row).not.toHaveBeenCalled();
    expect(screen.getByTestId('detail')).toBeTruthy();
  });
  it('NEGATIVE: without stop the row still hears the click, as before', () => {
    const { row, a } = mount(<TickerLink ticker="CR" showWatchlist={false} />);
    fireEvent.click(a);
    expect(row).toHaveBeenCalledTimes(1);
  });
  it('the way back is named after the page, never "undefined"; a given label wins; an unknown page has none', () => {
    const label = (ui: React.ReactElement, at?: string) => {
      fireEvent.click(mount(ui, at).a);
      const s = JSON.parse(screen.getByTestId('detail').textContent!);
      cleanup();
      return s;
    };
    expect(label(<TickerLink ticker="CR" showWatchlist={false} />)).toEqual({ from: '/chart-maps?tab=patterns', label: 'Chart Maps' });
    expect(label(<TickerLink ticker="CR" showWatchlist={false} fromLabel="Patterns" />).label).toBe('Patterns');
    expect(label(<TickerLink ticker="CR" showWatchlist={false} />, '/portfolio').label).toBeUndefined();
  });
  it('a SEPA view is a source: the address alone brings him back to it', () => {
    expect(hrefAt('/sepa?view=antonacci', <TickerLink ticker="CR" />)).toBe('/sepa/CR?from=sepa-antonacci&from_q=view%3Dantonacci');
    cleanup();
    expect(hrefAt('/sepa', <TickerLink ticker="CR" />)).toBe('/sepa/CR');
  });
});
