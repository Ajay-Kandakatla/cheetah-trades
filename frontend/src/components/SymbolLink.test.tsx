/* The shared pieces of the ticker links (2026-12-26, spec §3.4). Ajay: "Whenever I see a ticker I need it to go to our details
 * or ticker on SEPA please IN all these tabs." */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, createEvent, fireEvent, render, screen } from '@testing-library/react';
import { Link, MemoryRouter, useLocation } from 'react-router-dom';
import { ServedLink, SymbolGo, SymbolLink, SymbolText } from './SymbolLink';

const HOME = '/chart-maps?tab=gajjala&sub=si';
const FROM = 'from=chart-maps&from_q=tab%3Dgajjala%26sub%3Dsi';
let at: { path: string; state: unknown };
function Where() { const l = useLocation(); at = { path: l.pathname + l.search, state: l.state }; return null; }
let row: ReturnType<typeof vi.fn>;
const draw = (ui: React.ReactElement, home = HOME) => render(
  <MemoryRouter initialEntries={[home]}><Where /><div data-testid="row" onClick={row}>{ui}</div></MemoryRouter>);
const box = () => screen.getByTestId('row');
/** A click with the browser's own part taken out: jsdom cannot open a tab. True = left to the browser. */
const leftToBrowser = (el: Element, init: MouseEventInit) => {
  const ev = createEvent.click(el, init);
  fireEvent(el, ev);
  return !ev.defaultPrevented;
};
beforeEach(() => { row = vi.fn(); vi.spyOn(console, 'error').mockImplementation(() => {}); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('SymbolLink', () => {
  it('a plain click opens the ticker with where he came from; the row does not hear it', () => {
    draw(<b><SymbolLink symbol="AAAA" fromLabel="Watch List" testid="sym-link-AAAA" /></b>);
    const a = screen.getByTestId('sym-link-AAAA');
    expect([a.textContent, a.getAttribute('href'), a.getAttribute('aria-label')]).toEqual(['AAAA', `/sepa/AAAA?${FROM}`, 'Open AAAA on the SEPA page']);
    expect(a.parentElement!.tagName).toBe('B');
    fireEvent.click(a);
    expect(at).toEqual({ path: `/sepa/AAAA?${FROM}`, state: { from: HOME, label: 'Watch List' } });
    expect(row).not.toHaveBeenCalled();
  });
  it.each([['Cmd', { metaKey: true }], ['Ctrl', { ctrlKey: true }], ['Shift', { shiftKey: true }], ['middle', { button: 1 }]])(
    '%s click is the browser\'s: this page stays, the row does not hear it', (_n, init) => {
      draw(<SymbolLink symbol="AAAA" />);
      expect(leftToBrowser(screen.getByRole('link'), init)).toBe(true);
      expect(at.path).toBe(HOME);
      expect(row).not.toHaveBeenCalled();
    });
  it('no star and no price; the 40 px class only when asked', () => {
    draw(<><SymbolLink symbol="AAAA" /><SymbolLink symbol="BBBB" tap /></>);
    expect(box().querySelector('button, .tk-wrap')).toBeNull();
    expect(screen.getAllByRole('link').map((a) => a.classList.contains('sym-link--tap'))).toEqual([false, true]);
  });
  it.each(['', '^VIX', 'O:SPY251219C00500000', '//evil.example', 'https://evil.example', 'QQQ·50', 'tiers', 'SPX'])(
    'NEGATIVE: %j prints as it is, with no link', (s) => {
      draw(<SymbolLink symbol={s} />);
      expect(box().innerHTML).toBe(s);
    });
  it('NEGATIVE: outside a router it is text, not a crash', () => {
    const { container } = render(<SymbolLink symbol="AAAA">AAAA!</SymbolLink>);
    expect(container.innerHTML).toBe('AAAA!');
  });
});

describe('ServedLink', () => {
  it('a served SEPA address keeps its own query and gains the source', () => {
    draw(<ServedLink href="/sepa/AAAA?tab=supply&tf=5m" className="k">AAAA</ServedLink>);
    const a = screen.getByRole('link');
    expect(a.getAttribute('href')).toBe(`/sepa/AAAA?tab=supply&tf=5m&${FROM}`);
    expect(a.className).toBe('k');
    fireEvent.click(a);
    expect(at.state).toEqual({ from: HOME, label: 'Chart Maps' });
  });
  it.each([['a card address', '/chart-maps?tab=gajjala&focus=AAAA', HOME], ['a page with no source key', '/sepa/AAAA?tab=supply', '/portfolio']])(
    'NEGATIVE: %s draws exactly the <Link> it replaces', (_n, href, home) => {
      draw(<ServedLink href={href} data-testid="x">AAAA</ServedLink>, home);
      const mine = box().innerHTML;
      cleanup();
      draw(<Link to={href} data-testid="x">AAAA</Link>, home);
      expect(mine).toBe(box().innerHTML);
    });
  it('NEGATIVE: a lookalike path gets no source', () => {
    draw(<ServedLink href="/sepa-x/AAAA">AAAA</ServedLink>);
    expect(screen.getByRole('link').getAttribute('href')).toBe('/sepa-x/AAAA');
  });
});

describe('SymbolGo', () => {
  it('a button: does the old job, names the ticker, adds no text, and the row does not hear it', () => {
    const go = vi.fn();
    draw(<SymbolGo symbol="AAAA" kind="show" onClick={go} testid="g" aria-pressed className="k" />);
    const b = screen.getByRole('button', { name: 'Show the AAAA card', pressed: true });
    expect([b.textContent, b.dataset.word, b.className, b.getAttribute('type')]).toEqual(['', 'show', 'sym-go k', 'button']);
    fireEvent.click(b);
    expect(go).toHaveBeenCalledTimes(1);
    expect(row).not.toHaveBeenCalled();
    expect(at.path).toBe(HOME);
  });
  it('a link: goes where the old link went, with its state', () => {
    draw(<SymbolGo symbol="AAAA" kind="card" to="/chart-maps?tab=luk&focus=AAAA" state={{ x: 1 }} />);
    fireEvent.click(screen.getByRole('link', { name: 'Show the AAAA card' }));
    expect(at).toEqual({ path: '/chart-maps?tab=luk&focus=AAAA', state: { x: 1 } });
    expect(row).not.toHaveBeenCalled();
  });
  it('the chart one is named like the run chart it opens', () => {
    draw(<SymbolGo symbol="AAAA" kind="chart" onClick={() => {}} />);
    expect(screen.getByRole('button').getAttribute('aria-label')).toBe('AAAA — the last sessions on one chart');
  });
});

describe('SymbolText', () => {
  const card = { to: '/chart-maps?tab=gajjala&focus=AAAA', className: 'c', testid: 'card' };
  it('only the symbol opens SEPA; the rest keeps the card link; the line reads the same', () => {
    draw(<SymbolText symbol="AAAA" text="🅰️ AAAA · trigger 4.20" card={card} />);
    expect(box().textContent).toBe('🅰️ AAAA · trigger 4.20');
    const [sym, rest] = screen.getAllByRole('link');
    expect([sym.textContent, sym.getAttribute('href')]).toEqual(['AAAA', `/sepa/AAAA?${FROM}`]);
    expect([rest.textContent, rest.getAttribute('href'), rest.className]).toEqual([' · trigger 4.20', card.to, 'c']);
    expect(rest.getAttribute('aria-label')).toContain('Show the AAAA card');
    expect(box().querySelector('a a')).toBeNull();
  });
  it('nothing after the symbol: the small control keeps the card', () => {
    draw(<SymbolText symbol="AAAA" text="AAAA" card={card} />);
    expect([screen.getByTestId('card').getAttribute('href'), screen.getByTestId('card').className]).toEqual([card.to, 'sym-go c']);
  });
  it('no card: only the symbol is a link', () => {
    draw(<SymbolText symbol="ON" text="ONTO then ON at 5" />);
    expect(screen.getAllByRole('link').map((a) => a.textContent)).toEqual(['ON']);
    expect(box().textContent).toBe('ONTO then ON at 5');
  });
  it.each([['not in the line', 'BBBB', 'AAAA · x'], ['not a ticker', 'QQQ·50', 'QQQ·50 up'], ['blank', '', 'words']])(
    'NEGATIVE: %s: the whole line as it was, never a SEPA link', (_n, symbol, text) => {
      draw(<SymbolText symbol={symbol} text={text} card={card} />);
      const a = screen.getByRole('link');
      expect([a.textContent, a.getAttribute('href')]).toEqual([text, card.to]);
      cleanup();
      draw(<SymbolText symbol={symbol} text={text} />);
      expect(box().innerHTML).toBe(text);
    });
  it('NEGATIVE: outside a router the line is text, with or without a card', () => {
    const { container } = render(<><SymbolText symbol="AAAA" text="AAAA 1" card={card} /><SymbolText symbol="AAAA" text="AAAA" card={card} /></>);
    expect(container.innerHTML).toBe('AAAA 1AAAA');
  });
});
