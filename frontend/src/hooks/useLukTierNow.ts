/* useLukTierNow: the current price beside each 🥇 Luk tier row (Ajay via Dot 2026-12-30). All rules live in lib/lukTierNow.ts.
 *
 * It adds no stream, no symbol registration and no poll. Live frames are heard only on the stream the page already opened:
 * while the bus has none, nothing is attached. Stored facts come from the tier-boxes answer and, on the Luk page, from the
 * board's own answer (the context). With no board above it (the Watch List) it may OWE one ask, made due only by a stream
 * re-open, a return to a visible tab, a new session or an answer dropped for being too long on its way; no event, no ask. */
import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { busReadyState, onBusOpen, subscribe } from '../lib/eventBus';
import { linkState } from '../lib/indexHeader';
import { LUK_TIER_BOXES_PATH, type LtbRow } from '../lib/lukTierBoxes';
import { countsLine, mergeNow, parseNow, takeFrame, viewOf, type Held, type NowBlock, type NowLink, type NowView } from '../lib/lukTierNow';

const CLOCK_MS = 30_000;                                        // = useIndexHeader's CLOCK_MS (pinned by the test)
const PAINT_MS = 1000;                                          // frames are coalesced to one repaint a second

/** `at` = Date.now() when that answer LANDED, so a remount never makes an old block young. `asked` = Date.now() when its
 *  request went out: the served clock is right only for an answer that was not held up, by a sleeping device for one. */
export type NowStamped = { raw: unknown; at: number; asked?: number };
export const LukTierNowContext = createContext<NowStamped | undefined>(undefined);

type Snap = { block: NowBlock | null; views: ReadonlyMap<string, NowView>; counts: string | null };
const NOTHING: Snap = { block: null, views: new Map(), counts: null };

const visible = () => document.visibilityState !== 'hidden';

/** One mounted reader. It is started and stopped with the component and holds every listener and timer. */
class Reader {
  private snap = NOTHING;
  private block: NowBlock | null = null;
  private clock: { server_ms: number; offset: number } | null = null;
  private rows: readonly LtbRow[] = [];
  private symbols = new Set<string>();
  private held = new Map<string, Held>();
  private conn = 0;
  private everOpen = false;
  private asks = false;
  private mountedAt = 0;
  private askedAt: number | null = null;
  private dueAt: number | null = null;
  private reaskSec: number | null = null;                       // the served `reask_sec`, also of an answer that was dropped
  private rolled: string | null = null;                         // the session whose end already made an ask due
  private life: { asking: boolean } | null = null;              // null = not mounted; a new object per mount
  private offs: Array<() => void> = [];
  private busOffs: Array<() => void> = [];
  private paintTimer: ReturnType<typeof setTimeout> | null = null;

  constructor(private readonly show: (s: Snap) => void) {}

  start() {
    this.life = { asking: false };
    this.mountedAt = Date.now();
    this.begin();
  }

  stop() {
    this.life = null;
    [...this.offs, ...this.busOffs].forEach((off) => off());
    this.offs = [];
    this.busOffs = [];
    if (this.paintTimer !== null) clearTimeout(this.paintTimer);
    this.paintTimer = null;
    this.dueAt = null;
    this.held.clear();                                          // a re-open could pass unheard from here on
  }

  setAsks(on: boolean) {
    this.asks = on;
    if (!on) this.dueAt = null;
  }

  setRows(rows: readonly LtbRow[]) {
    this.rows = rows;
    this.symbols = new Set(rows.map((r) => r.symbol));
    this.publish();
  }

  take(answer: NowStamped | null | undefined) {
    const next = parseNow(answer?.raw);
    if (!answer || !next) return;
    this.reaskSec = next.reask_sec;
    if (answer.asked !== undefined && answer.at - answer.asked > next.stream_sec * 1000) {
      this.begin();                                             // too long on its way: it would set the clock back
      this.owe();
      this.ask();
      return;
    }
    if (!this.clock || next.server_ms >= this.clock.server_ms) {
      this.clock = { server_ms: next.server_ms, offset: next.server_ms - answer.at };
    }
    this.block = mergeNow(this.block, next);
    this.begin();
    this.publish();
  }

  /** The boxes' one GET goes out as they mount, so an unstamped answer of theirs was asked for at the mount. */
  takeOwn(own: NowStamped | null) {
    this.take(own && { ...own, asked: own.asked ?? this.mountedAt });
  }

  /** Nothing is attached and no timer runs until a served block has landed. */
  private begin() {
    if (!this.life || this.reaskSec === null || this.offs.length) return;
    const timer = setInterval(() => this.tick(), CLOCK_MS);
    const onVisible = () => {
      this.publish();
      if (!visible()) return;
      this.owe();
      this.ask();
    };
    const onPageShow = () => { this.publish(); this.ask(); };
    document.addEventListener('visibilitychange', onVisible);
    window.addEventListener('pageshow', onPageShow);
    this.offs = [
      () => clearInterval(timer),
      () => document.removeEventListener('visibilitychange', onVisible),
      () => window.removeEventListener('pageshow', onPageShow),
    ];
    this.listen();
  }

  /** `subscribe` opens the stream when there is none, so it is only called once somebody else has. */
  private listen() {
    if (this.busOffs.length || busReadyState() === null) return;
    this.busOffs = [
      subscribe('quote.update', (evt) => this.onFrame(evt.payload)),
      onBusOpen((opens) => {
        this.conn += 1;
        this.publish();                                         // every held print is of an older connection now
        if (opens > 1) { this.owe(); this.ask(); }
      }),
    ];
  }

  private onFrame(payload: unknown) {
    const raw = (payload as { symbol?: unknown } | null)?.symbol;
    const sym = typeof raw === 'string' ? raw.toUpperCase() : '';
    if (!this.symbols.has(sym)) return;
    const was = this.held.get(sym);
    const next = takeFrame(was, payload, this.conn);
    if (!next || next === was) return;
    this.held.set(sym, next);
    if (this.paintTimer === null) this.paintTimer = setTimeout(() => { this.paintTimer = null; this.publish(); }, PAINT_MS);
  }

  private tick() {
    this.listen();
    this.publish();
    const b = this.block;
    if (b && b.next_session_ms !== null && this.now() >= b.next_session_ms && this.rolled !== b.session) {
      this.rolled = b.session;
      this.owe();
    }
    this.ask();
  }

  private now() { return Date.now() + (this.clock?.offset ?? 0); }

  private link(): NowLink {
    const ready = busReadyState();
    if (ready === 1) this.everOpen = true;
    return { state: linkState(ready, this.everOpen), conn: this.conn };
  }

  /** One ask due, not before `reask_sec` after the last one. What is already owed is not owed twice. */
  private owe() {
    if (!this.asks || this.reaskSec === null || this.dueAt !== null) return;
    this.dueAt = Math.max(Date.now(), (this.askedAt ?? this.mountedAt) + this.reaskSec * 1000);
  }

  private ask() {
    const life = this.life;
    if (!life || life.asking || !this.asks || this.dueAt === null || Date.now() < this.dueAt || !visible()) return;
    this.dueAt = null;                                          // cleared before the ask: a failure is not asked again
    const asked = Date.now();
    this.askedAt = asked;
    life.asking = true;
    fetch(`${API}${LUK_TIER_BOXES_PATH}?part=now`, { credentials: 'include', cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => { if (this.life === life) this.take({ raw: (j as { now?: unknown } | null)?.now, at: Date.now(), asked }); })
      .catch(() => undefined)                                   // what is held stays, and ages
      .finally(() => { life.asking = false; });
  }

  /** A view that says the same keeps its object, and a repaint that changes nothing renders nothing. */
  private publish() {
    const b = this.block;
    if (!this.life || !b) return;
    const link = this.link();
    const now = this.now();
    const views = new Map<string, NowView>();
    let moved = b !== this.snap.block;
    for (const r of this.rows) {
      const was = this.snap.views.get(r.symbol);
      const next = viewOf(r, b.names[r.symbol], this.held.get(r.symbol), b, link, now);
      const same = was !== undefined && JSON.stringify(was) === JSON.stringify(next);
      views.set(r.symbol, same ? was : next);
      moved = moved || !same;
    }
    if (!moved && views.size === this.snap.views.size) return;
    this.snap = { block: b, views, counts: countsLine(views.values()) || null };
    this.show(this.snap);
  }
}

/** `own` = the caller's tier-boxes answer. `block` is null, and nothing is attached, until a served block lands. */
export function useLukTierNow(own: NowStamped | null, rows: readonly LtbRow[]): Snap {
  const board = useContext(LukTierNowContext);
  const [snap, setSnap] = useState<Snap>(NOTHING);
  const ref = useRef<Reader | null>(null);
  if (ref.current === null) ref.current = new Reader(setSnap);
  const reader = ref.current;
  useEffect(() => { reader.start(); return () => reader.stop(); }, [reader]);
  useEffect(() => { reader.setAsks(board === undefined); reader.take(board); }, [reader, board]);
  useEffect(() => { reader.setRows(rows); }, [reader, rows]);
  useEffect(() => { reader.takeOwn(own); }, [reader, own]);
  return snap;
}
