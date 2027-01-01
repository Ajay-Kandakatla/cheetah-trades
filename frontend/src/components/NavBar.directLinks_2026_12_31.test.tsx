/* The two direct Scanners entries, desktop and phone (2026-12-31, LUK-MODIFIED spec §3): LUK-MODIFIED opens its Chart Maps
 * tab, Intraday Patterns opens the market-wide screener, and the page's own entry is not lit at the same time. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const LM = '/chart-maps?tab=luk_modified';
const IP = '/day-trading?view=intraday-patterns';
const FULL = {
  primary: [{ to: '/chart-maps', label: 'Chart Maps', feature: 'chart-maps' }],
  scanners: [{ to: '/sepa', label: 'SEPA', feature: 'sepa' }, { to: LM, label: 'LUK-MODIFIED', feature: 'chart-maps' },
    { to: IP, label: 'Intraday Patterns', feature: 'day-trading' }],
  misc: [{ to: '/day-trading', label: 'Day Trading', feature: 'day-trading' }], profile: [], admin: [], is_owner: false, is_admin: false,
};
let menu: typeof FULL = FULL;
let phone = false;
vi.mock('../hooks/useMyMenu', () => ({ useMyMenu: () => ({ loaded: true, menu }) }));
for (const [mod, name] of [['./MarketGaugeBadge', 'MarketGaugeBadge'], ['./HeaderIndexQuotes', 'HeaderIndexQuotes'], ['./OllamaIcon', 'OllamaIcon'],
  ['./ScanHealthChip', 'ScanHealthChip'], ['./MarketPostureBanner', 'MarketPostureBanner'], ['./GlobalSearch', 'GlobalSearch'],
  ['./NotificationBell', 'NotificationBell'], ['./ThemeToggle', 'ThemeToggle']]) vi.doMock(mod, () => ({ [name]: () => null }));

function Where() { const l = useLocation(); return <output data-testid="where">{l.pathname + l.search}</output>; }
async function nav(path: string) {
  const { NavBar } = await import('./NavBar');
  const r = render(<MemoryRouter initialEntries={[path]}><NavBar /><Where /></MemoryRouter>);
  await act(async () => {});
  return r;
}
const openScanners = () => fireEvent.click(phone ? screen.getByLabelText('Open menu') : screen.getByRole('button', { name: /Scanners/ }));
const lit = (c: HTMLElement) => [...c.querySelectorAll('a.is-active')].map((a) => a.textContent!.replace('✨', ''));   // the new-feature dot is not part of the name

beforeEach(() => {
  menu = FULL;
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => ({}) })));
  vi.stubGlobal('matchMedia', (m: string) => ({ matches: phone, media: m, addEventListener() {}, removeEventListener() {} }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe.each([['desktop', false], ['phone', true]] as const)('%s', (_n, isPhone) => {
  beforeEach(() => { phone = isPhone; Object.defineProperty(window, 'innerWidth', { configurable: true, value: isPhone ? 430 : 1280 }); });

  it('both entries are links with the exact addresses', async () => {
    await nav('/sepa'); openScanners();
    expect(document.querySelector(`a[href="${LM}"]`)).toHaveTextContent('LUK-MODIFIED');
    expect(document.querySelector(`a[href="${IP}"]`)).toHaveTextContent('Intraday Patterns');
  });
  it('on the intraday view only Intraday Patterns is lit, never Day Trading', async () => {
    const { container } = await nav(IP); openScanners();
    expect(lit(container)).toEqual(['Intraday Patterns']);
    expect(document.querySelector(`a[href="${IP}"]`)).toHaveAttribute('aria-current', 'page');
  });
  it('on the LUK-MODIFIED tab only LUK-MODIFIED is lit; on another tab only Chart Maps', async () => {
    const a = await nav(LM); openScanners();
    expect(lit(a.container)).toEqual(['LUK-MODIFIED']);
    cleanup();
    const b = await nav('/chart-maps?tab=zones'); openScanners();
    expect(lit(b.container)).toEqual(['Chart Maps']);
    expect(document.querySelector(`a[href="${LM}"]`)).not.toHaveAttribute('aria-current', 'page');
  });
  it('a click that changes only the query goes there and closes the menu', async () => {
    await nav('/chart-maps?tab=zones'); openScanners();
    await act(async () => { fireEvent.click(document.querySelector(`a[href="${LM}"]`)!); });
    expect(screen.getByTestId('where')).toHaveTextContent(LM);
    expect(document.querySelector(`a[href="${LM}"]`)).toBeNull();
  });
  it('NEGATIVE: a menu without them draws neither', async () => {
    menu = { ...FULL, scanners: FULL.scanners.slice(0, 1) };
    await nav('/sepa'); openScanners();
    expect(screen.queryByText('LUK-MODIFIED')).toBeNull();
    expect(screen.queryByText('Intraday Patterns')).toBeNull();
  });
});

describe('desktop buttons', () => {
  beforeEach(() => { phone = false; Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1280 }); });
  it('the intraday view lights Scanners, not Tools; the generic page the other way round', async () => {
    const on = (c: HTMLElement) => [...c.querySelectorAll('.cm-nav__more-btn.is-active')].map((b) => b.textContent?.replace(/\W+/g, ''));
    expect(on((await nav(IP)).container)).toEqual(['Scanners']);
    cleanup();
    expect(on((await nav('/day-trading')).container)).toEqual(['Tools']);
  });
  it('the Tools menu marks Day Trading as not current on the intraday view', async () => {
    await nav(IP);
    fireEvent.click(screen.getByRole('button', { name: /Tools/ }));
    const dt = within(screen.getByRole('menu')).getByText('Day Trading').closest('a')!;
    expect(dt).not.toHaveClass('is-active');
    expect(dt).toHaveAttribute('aria-current', 'false');
  });
});
