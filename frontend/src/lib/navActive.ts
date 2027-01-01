/* navActive — which menu entry is "here" (2026-12-31, LUK-MODIFIED spec §3).
 *
 * The Scanners menu now holds entries that open ONE VIEW of a page (`/day-trading?view=intraday-patterns`,
 * `/chart-maps?tab=luk_modified`). A path alone cannot tell the page from its view, so the generic entry and the view's
 * entry would both light up. Two rules:
 *   - an entry with a query is active when the path is the same and every param it names has the same value;
 *   - an entry without one is active by path prefix, as before, unless an entry of the same menu with a query on the
 *     SAME path is the active one. */
import type { MenuItem } from '../hooks/useMyMenu';

type Loc = { pathname: string; search: string };

/** An entry that names one view of a page. */
export const isViewEntry = (to: string): boolean => to.includes('?');

function viewActive(to: string, loc: Loc): boolean {
  const [path, query = ''] = to.split('?');
  if (path !== loc.pathname) return false;
  const have = new URLSearchParams(loc.search);
  return [...new URLSearchParams(query)].every(([k, v]) => have.get(k) === v);
}

/** Is `to` the entry the user is on? `menu` = every entry the user has, in any section. */
export function navItemActive(to: string, loc: Loc, menu: ReadonlyArray<Pick<MenuItem, 'to'>>): boolean {
  if (isViewEntry(to)) return viewActive(to, loc);
  if (!loc.pathname.startsWith(to)) return false;
  return !menu.some((m) => isViewEntry(m.to) && m.to.split('?')[0] === to && viewActive(m.to, loc));
}
