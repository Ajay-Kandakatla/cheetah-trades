/* 👀 Watch List: the order book on this page (2026-12-29, watch_mine spec rev 2 §3.4). Ajay 2026-12-29: "expandable Charts with
 * Order book". 🔴 Outside Gajjala's playbook, his pick. Display only. OFF (lib/cwRich CW_BOOK_ON): no provider, so no button, no
 * request and no stream; it returns with the shared expanded chart.
 *
 * The one page file that reads a depth module. One book for the whole page, owned by a BOX and not by a symbol: the same name in
 * his list and on a card is one panel, in the box he tapped, and the box closes it when it leaves the page. Nothing is asked
 * until 📖 is tapped. Two contexts: the buttons read a value that changes on a tap or on a new heat column; the ladder, which
 * changes on every tick, is read by the open panel alone, so no chart redraws with it. */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { DEPTH_HEAT_LS, type DepthCol } from '../lib/depthBook';
import { useDepthBook } from '../hooks/useDepthBook';
import { DepthBookButton, DepthBookPanel } from './DepthBookSlot';
import { CW_BOOK_ON } from '../lib/cwRich';

type Open = { box: string; sym: string; last: number | null };
type CtlValue = {
  off: boolean; openBox: string | null; cols: ReadonlyArray<DepthCol>;
  toggle: (box: string, sym: string, last: number | null) => void; close: (box: string) => void;
};
type LiveValue = Pick<ReturnType<typeof useDepthBook>, 'book' | 'notice' | 'phase'> & { heatOn: boolean; onHeat: (on: boolean) => void };
const Ctl = createContext<CtlValue | null>(null);
const Live = createContext<LiveValue | null>(null);

const NO_COLS: ReadonlyArray<DepthCol> = [];
/* the ⤢ view's own rule and key: one heat choice in this browser */
const readHeat = (): boolean => { try { return localStorage.getItem(DEPTH_HEAT_LS) !== '0'; } catch { return true; } };
const saveHeat = (on: boolean): void => {
  try { localStorage.setItem(DEPTH_HEAT_LS, on ? '1' : '0'); } catch { /* blocked storage: the choice holds for the visit */ }
};

function BookHost({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState<Open | null>(null);
  const [off, setOff] = useState(false);
  const [heatOn, setHeatOn] = useState(readHeat);
  const { book, notice, phase, cols: served } = useDepthBook(off ? null : open?.sym ?? null, open?.last ?? null);
  if (phase === 'forbidden' && !off) { setOff(true); setOpen(null); }      // the server said no: off for the rest of the visit
  const toggle = useCallback((box: string, sym: string, last: number | null) => setOpen((o) => (
    o?.box === box ? null : { box, sym, last: typeof last === 'number' && Number.isFinite(last) ? last : null })), []);
  const close = useCallback((box: string) => setOpen((o) => (o?.box === box ? null : o)), []);
  const onHeat = useCallback((on: boolean) => { saveHeat(on); setHeatOn(on); }, []);
  const openBox = open?.box ?? null;
  const cols = heatOn ? served : NO_COLS;
  const ctl = useMemo(() => ({ off, openBox, cols, toggle, close }), [off, openBox, cols, toggle, close]);
  const live = useMemo(() => ({ book, notice, phase, heatOn, onHeat }), [book, notice, phase, heatOn, onHeat]);
  return <Ctl.Provider value={ctl}><Live.Provider value={live}>{children}</Live.Provider></Ctl.Provider>;
}

export function CwBookProvider({ children }: { children: ReactNode }): JSX.Element {
  return CW_BOOK_ON ? <BookHost>{children}</BookHost> : <>{children}</>;
}

/** One box's 📖 button. Null = no book on this page (switched off, no provider, or the server said no). `last` = the last price
 *  on that box's chart when it may be trusted, sent once with the tap. */
export function useCwBook(box: string, symbol: string, last: number | null):
  { button: ReactNode; open: boolean; heat?: { cols: ReadonlyArray<DepthCol> } } | null {
  const ctl = useContext(Ctl);
  const close = ctl?.close;
  useEffect(() => () => close?.(box), [close, box, symbol]);  // a box that leaves, or changes its name, stops its own stream
  const cols = ctl?.cols;
  const heat = useMemo(() => (cols?.length ? { cols } : undefined), [cols]);
  if (!ctl || ctl.off) return null;
  const open = ctl.openBox === box;
  return {
    open, ...(open && heat ? { heat } : {}),
    button: <DepthBookButton sym={symbol} open={open} onToggle={() => ctl.toggle(box, symbol, last)} />,
  };
}

function OpenBook({ symbol, last, onClose }: { symbol: string; last: number | null; onClose: () => void }) {
  const live = useContext(Live);
  return live && (
    <DepthBookPanel sym={symbol} book={live.book} notice={live.notice} phase={live.phase} last={last} heatOn={live.heatOn}
                    onHeat={live.onHeat} onClose={onClose} />
  );
}

/** The ladder, under the box that holds the open book. */
export function CwBookPanel({ box, symbol, last }: { box: string; symbol: string; last: number | null }): JSX.Element | null {
  const ctl = useContext(Ctl);
  if (!ctl || ctl.openBox !== box) return null;
  return <div className="ggw-dark ggw-book-host"><OpenBook symbol={symbol} last={last} onClose={() => ctl.close(box)} /></div>;
}
