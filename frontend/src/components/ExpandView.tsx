/* ⤢ ExpandView — the shared expanded chart (2026-12-29, spec shared-expand rev 2 §3.5, package E).
 *
 * Ajay 2026-12-29 (relayed): "Reuse the currently working Gajjala ⤢ expanded view as the single shared component ... rather
 * than designing another chart". So this file draws nothing of its own: it mounts Gajjala's GgwStretch with the opt-in `view`
 * (lib/tvcView) and hands it the stored bars, the served volume profile, the zones and the owner's 📖 book. The TV-style
 * chart is forced here (the House chart has no indicator menu and no MACD); the saved TV | House pick is neither read nor
 * written, nor is `tvc.tf`: the frame lives in lib/expandView only.
 *
 * Lazy: loaded by ExpandViewHost when a ⤢ is tapped, unmounted on close. `stored` (shipped) asks no price feed; `live`
 * (HIS CALL 1, off) is Gajjala's own card view. Display only, UNMEASURED: nothing here rings, gates, sorts or trades. */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useExpandData } from '../hooks/useExpandData';
import { useGgcVProfile } from '../hooks/useGgcVProfile';
import { GgwVpCtx, type GgwVpCtxValue } from '../hooks/useGgwVProfile';
import { depthLastPrice } from '../lib/depthBook';
import { EXPAND_LIVE_NOTE, EXPAND_TFS, EXPAND_WORDS, expandLiveFill } from '../lib/expandData';
import { EXPAND_READS, setExpandTf, type ExpandOpen } from '../lib/expandView';
import type { GgTile } from '../lib/gajjala';
import { GGC_VP_NONE } from '../lib/gajjalaCardView';
import type { GgwRow } from '../lib/gajjalaWatch';
import type { TvcNote } from '../lib/tvcBars';
import { TvcScopeContext, type TvcScopeValue } from '../lib/tvcStore';
import type { TvcOverlay, TvcView } from '../lib/tvcView';
import { readExpandZones, saveExpandZones } from '../lib/tvcZones';
import { useDepthBookSlot } from './DepthBookSlot';
import { ExpandGuide } from './ExpandGuide';
import { GgwStretch, usePhone } from './GajjalaWatchTile';
import { GgCardView } from './GgCardView';

const SCOPE: TvcScopeValue = { on: true, watch: false, owner: true, force: true };
/** While open the body carries this class: styles/expandView.css sizes THIS view on a phone and leaves Gajjala's ⤢ alone. */
export const EXPAND_BODY_CLASS = 'expand-view-on';

type Props = { open: ExpandOpen; onClose: () => void };

function useZones(): { on: boolean; toggle: () => void } {
  const [on, setOn] = useState<boolean>(readExpandZones);
  const toggle = useCallback(() => setOn((v) => { saveExpandZones(!v); return !v; }), []);
  return { on, toggle };
}

const openNotes = (open: ExpandOpen): TvcNote[] => (open.note ? [{ kind: 'opened_on', text: open.note }] : []);

/** The window's own boxes, in reading order: the dialog, then the menus and the guide it opens on <body>. */
const TRAP_BOXES = '.ggw-stretch, .tvc-menu, .expand-guide';
const TRAP_STOPS = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** Tab stays inside the view: past the last control it goes to the first, and back; a lost focus comes home. Capture phase,
 *  because an open menu keeps its keys to itself. Only Tab is looked at, and only a step that would leave is taken over. */
function useFocusTrap(): void {
  useEffect(() => {
    const onTab = (e: KeyboardEvent) => {
      if (e.key !== 'Tab' || e.defaultPrevented) return;
      const stops = Array.from(document.querySelectorAll(TRAP_BOXES)).flatMap((box) => [
        ...(box.matches(TRAP_STOPS) ? [box] : []), ...Array.from(box.querySelectorAll(TRAP_STOPS)),
      ].map((el) => ({ el: el as HTMLElement, box }))).filter(({ el }) => (typeof el.checkVisibility === 'function' ? el.checkVisibility() : true));
      if (!stops.length) return;
      const i = stops.findIndex((s) => s.el === document.activeElement);
      const j = i < 0 ? (e.shiftKey ? stops.length - 1 : 0) : i + (e.shiftKey ? -1 : 1);
      const to = stops[(j + stops.length) % stops.length];
      if (i >= 0 && j >= 0 && j < stops.length && to.box === stops[i].box) return;     // the browser's own step stays inside
      e.preventDefault();
      to.el.focus();
    };
    document.addEventListener('keydown', onTab, true);
    return () => document.removeEventListener('keydown', onTab, true);
  }, []);
}

function StoredView({ open, onClose }: Props): JSX.Element {
  const { symbol, tf } = open;
  const data = useExpandData(symbol);
  const vp = useGgcVProfile();
  const zones = useZones();
  const phone = usePhone();
  const bk = useDepthBookSlot(true, { release: true });

  const cur = data.byTf[EXPAND_TFS.find((k) => k === tf) ?? '1D'];
  const row = useMemo<GgwRow>(
    () => ({ symbol, state: 'ok', text: null, ...cur.head, frames: data.frames, rang: [] }), [symbol, cur, data]);
  const vpCtx = useMemo<GgwVpCtxValue>(
    () => ({ on: vp.on, by: data.profile ? { [symbol]: data.profile } : GGC_VP_NONE }), [vp.on, data, symbol]);
  const overlays: TvcOverlay[] = [
    { key: 'vp', label: data.noProfile ? EXPAND_WORDS.vpNone : EXPAND_WORDS.vp, on: vp.on, onToggle: vp.toggle, title: data.noProfile ?? undefined },
    { key: 'zones', label: EXPAND_WORDS.zones, on: zones.on, onToggle: zones.toggle },
  ];
  /* 2026-12-30 ("May be give me live please"): nothing stored for this minute frame, or the hour frame he picked on a
   * live one → no `stored` key, so the chart reads the owner's live bars route. Every other frame stays stored. */
  const live = tf === '1h' ? expandLiveFill(data.byTf['5m'].stored, '5m', symbol) : expandLiveFill(cur.stored, tf, symbol);
  const base = { setTf: setExpandTf, daily: data.daily, zonesOn: zones.on, overlays };
  const view: TvcView = live
    ? { ...base, tf, notes: [...openNotes(open), { kind: 'live_read', text: EXPAND_LIVE_NOTE }] }
    : { ...base, tf: cur.stored.p.tf, stored: cur.stored, notes: openNotes(open) };
  const drawn = vp.on && cur.stored.p.state === 'ok' ? data.profile?.title : null;
  return (
    <GgwVpCtx.Provider value={vpCtx}>
      <GgwStretch kind="card" row={row} phone={phone} removeLabel={null} onClose={onClose} onStep={null}
                  book={bk.slotOf(symbol, depthLastPrice({ ...row, frames: data.today }))} view={view} guide={<ExpandGuide profileTitle={drawn} />} />
    </GgwVpCtx.Provider>
  );
}

/** HIS CALL 1, off: Gajjala's own card view on a bare card. No board batch carries variant "", so no live tail. */
function LiveView({ open, onClose }: Props): JSX.Element {
  const { symbol, tf } = open;
  const vp = useGgcVProfile();
  const zones = useZones();
  const card = useMemo(
    () => ({ symbol, bars: [], lines: [], bands: [], markers: [], href: '', stats: [], why: '' }) as unknown as GgTile, [symbol]);
  const view: TvcView = {
    tf, setTf: setExpandTf, daily: null, zonesOn: zones.on, notes: openNotes(open),
    overlays: [
      { key: 'vp', label: EXPAND_WORDS.vp, on: vp.on, onToggle: vp.toggle },
      { key: 'zones', label: EXPAND_WORDS.zones, on: zones.on, onToggle: zones.toggle },
    ],
  };
  return (
    <GgCardView card={card} at={symbol} variant="" boardSeq={0} onClose={onClose} onStep={null} book vp={vp} view={view}
                guide={<ExpandGuide />} />
  );
}

export default function ExpandView(p: Props): JSX.Element {
  useFocusTrap();
  useEffect(() => {
    document.body.classList.add(EXPAND_BODY_CLASS);
    return () => document.body.classList.remove(EXPAND_BODY_CLASS);
  }, []);
  return (
    <TvcScopeContext.Provider value={SCOPE}>
      {EXPAND_READS === 'live' ? <LiveView {...p} /> : <StoredView {...p} />}
    </TvcScopeContext.Provider>
  );
}
