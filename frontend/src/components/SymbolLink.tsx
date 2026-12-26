/* The ticker itself is the link to its SEPA detail page (2026-12-26, ticker links spec §3.4). Ajay: "Whenever I see a ticker I
 * need it to go to our details or ticker on SEPA please IN all these tabs." What a tap on the symbol did before moves to the
 * rest of its line, or to one small `SymbolGo` beside it. TickerLink is the one engine: a real <a>, so Cmd, Ctrl and middle
 * click are the browser's, and `?from=` / `from_q` bring him back to the tab he left. A string that is not a ticker, or a
 * component drawn outside a router, prints as plain text. */
import { createContext, useContext, type ReactNode } from 'react';
import { Link, useInRouterContext, useLocation, type LinkProps } from 'react-router-dom';
import { splitAtSymbol } from './AlertItems';
import { TickerLink } from './TickerLink';
import { sepaLinkTitle, showCardTitle } from '../lib/cardLinks';
import { ggrcOpenTitle } from '../lib/ggRunChart';
import { NAV_SOURCES, sourceKeyAt, withSource } from '../lib/navSource';
import { isTickerSymbol } from '../lib/tickerSymbol';
import '../styles/symbolLink.css';

const cls = (...names: (string | false | undefined)[]): string => names.filter(Boolean).join(' ');

/** The page's own name for "← Back to …", for symbols drawn by a component several pages share (a strategy's chart on the
 *  Watch List). A `fromLabel` prop wins; no provider = the source page's label. */
export const SymbolFromLabel = createContext<string | undefined>(undefined);

/** One symbol. Put it INSIDE the element that styles the symbol: it adds no weight, size or colour of its own. */
export function SymbolLink({ symbol, fromLabel, className, title, testid, tap, children }: {
  symbol: string; fromLabel?: string; className?: string; title?: string; testid?: string; tap?: boolean; children?: ReactNode;
}): JSX.Element {
  const routed = useInRouterContext();
  const pageLabel = useContext(SymbolFromLabel);
  if (!routed || !isTickerSymbol(symbol)) return <>{children ?? symbol}</>;
  return (
    <TickerLink ticker={symbol} showWatchlist={false} showPrice={false} stop fromLabel={fromLabel ?? pageLabel} title={title} testid={testid}
                ariaLabel={sepaLinkTitle(symbol)} className={cls('sym-link', tap && 'sym-link--tap', className)}>
      {children ?? symbol}
    </TickerLink>
  );
}

/** Drop-in for `<Link to={href}>` on a served address `ggHref` has passed: a `/sepa/…` one also carries where he came from.
 *  Any other address, or a page with no source key, draws exactly the `<Link>` it replaces. */
export function ServedLink({ href, fromLabel, ...rest }: { href: string; fromLabel?: string } & Omit<LinkProps, 'to' | 'state'>): JSX.Element {
  const { pathname, search } = useLocation();
  if (!href.startsWith('/sepa/')) return <Link {...rest} to={href} />;
  const key = sourceKeyAt(pathname, search) ?? '';
  return (
    <Link {...rest} to={withSource(href, key, search)}
          state={{ from: pathname + search, label: fromLabel ?? NAV_SOURCES[key]?.label }} />
  );
}

/** The small control that keeps what a tap on the symbol used to do. Its visible word is drawn by the stylesheet, so no
 *  row's text changes; its name says the ticker. */
export function SymbolGo({ symbol, kind, to, state, onClick, title, testid, className, ...aria }: {
  symbol: string; kind: 'card' | 'chart' | 'show'; to?: string; state?: unknown; onClick?: () => void; title?: string;
  testid?: string; className?: string; 'aria-pressed'?: boolean; 'aria-expanded'?: boolean;
}): JSX.Element | null {
  const routed = useInRouterContext();
  const name = kind === 'chart' ? ggrcOpenTitle(symbol) : showCardTitle(symbol);
  const same = {
    ...aria, className: cls('sym-go', className), 'data-word': kind, 'data-testid': testid, 'aria-label': name, title: title ?? name,
  };
  if (to == null) return <button type="button" {...same} onClick={(e) => { e.stopPropagation(); onClick?.(); }} />;
  if (!routed) return null;
  return <Link {...same} to={to} state={state} onClick={(e) => { e.stopPropagation(); onClick?.(); }} />;
}

/** A served line that names one symbol: only the symbol opens SEPA. With `card`, what follows it keeps the line's old link. */
export function SymbolText({ symbol, text, card, fromLabel, linkTestid }: {
  symbol: string; text: string; card?: { to: string; state?: unknown; className?: string; testid?: string };
  fromLabel?: string; linkTestid?: string;
}): JSX.Element {
  const routed = useInRouterContext();
  const old = (words: string, name?: string): JSX.Element => (
    card && routed
      ? <Link to={card.to} state={card.state} className={card.className} data-testid={card.testid} aria-label={name}>{words}</Link>
      : <>{words}</>
  );
  const parts = isTickerSymbol(symbol) ? splitAtSymbol(text, symbol) : null;
  if (!parts) return old(text);
  const [before, sym, after] = parts;
  return (
    <>
      {before}
      <SymbolLink symbol={sym} fromLabel={fromLabel} testid={linkTestid} />
      {card && !after.trim()
        ? <SymbolGo symbol={sym} kind="card" to={card.to} state={card.state} className={card.className} testid={card.testid} />
        : old(after, `${showCardTitle(sym)}: ${after}`)}
    </>
  );
}
