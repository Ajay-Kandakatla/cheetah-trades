/* ⇄ TV-style chart — the toolbar (2026-12-06, spec tvchart rev 2 §3.5, package fe-chart).
 *
 * Ajay 2026-12-06: "Give me a toggle for traderview.. I will add the indicators manually."
 * Ajay 2026-12-07: "Can you default trading view on the top not the button on the chart itself the house button but on
 * the top. Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it" — so the House /
 * all buttons left this row (spec tvdefault rev 2 §3.6): the ONE TV | House switch sits in the board head, and a card
 * whose chart fails gets its own "House chart" button in the chart's message box.
 *
 * One row that never widens the card (it scrolls sideways inside itself):
 *   [5m ▾] [ƒ Indicators] [✎ ▾] · right: the stamp tag.
 * Menus are portals on <body> (a fitted tile clips), fixed to their button, above ⤢; they close on their button, a
 * pointerdown outside, or Escape — caught on `document` in the CAPTURE phase and stopped, so it never closes ⤢; keys
 * typed in a menu field never reach ⤢'s ◀ ▶ handler. Every rule is the lib's; this file is wiring. Display only.
 *
 * ⤢ 2026-12-29 (spec shared-expand rev 2 §3.6): with the shared view's `view`, the ƒ menu starts with its overlays (volume
 * profile, supply / demand) as checkboxes. Absent → today's DOM. */
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { DailyRangeCheck } from './DailyRange';   // 2026-12-30 (spec atr9-adr9 §3.6): never a TvcIndKind
import { GGRC_Z } from '../lib/ggRunChart';
import { TVC_STAMP, TVC_WORDS, type TvcTf } from '../lib/tvcBars';
import {
  TVC_IND_KINDS, tvcNewInd,
  type TvcInd, type TvcIndKind,
} from '../lib/tvcIndicators';
import { tvcServedOf, tvcViewIndLabel, type TvcServed, type TvcView } from '../lib/tvcView';

export type TvcTool = 'cursor' | 'hline' | 'trend';

export type TvcToolbarProps = {
  /** 📊 2026-12-15: a slot drawn after ✎ ▾, before the stamp — the 👀 Watch card's 📊 Volume profile button, moved up
   *  here so it costs the chart no height (Ajay 12-15: "I wanna see all of them in a small view"). Absent → today's DOM. */
  extra?: ReactNode;
  tf: TvcTf;
  frames?: ReadonlyArray<{ key: TvcTf; label: string }> | null;
  onTf: (tf: TvcTf) => void;
  inds: {
    list: TvcInd[]; add: (k: TvcIndKind) => void; edit: (id: string, patch: Partial<TvcInd>) => void;
    remove: (id: string) => void;
  };
  /** `tvcPaneLayout(…).hidden` — an RSI / MACD pane was asked for and the box is too small to draw it. */
  subHidden: boolean;
  tool: TvcTool;
  onTool: (t: TvcTool) => void;
  selected: string | null;
  onDeleteSelected: () => void;
  drawCount: number;
  /** Stored lines drawn on another share count (`tvcDrawStale`) — not drawn; 0 when they are shown. */
  staleCount: number;
  onClear: () => void;
  /** 2026-12-18 (spec big winners §3.7): a LOCKED preset — no frame button, no indicator button (✎ and the stamp stay).
   *  Absent → today's DOM. */
  locked?: boolean;
  /** ⤢ 2026-12-29: the shared expanded view — its overlays lead the ƒ menu. Absent → today's DOM. */
  view?: TvcView;
};

/** The stale-drawings row of the draw menu — about the chart's own lines, not a stock. */
export const tvcStaleRowText = (n: number) => `${n} drawing${n === 1 ? '' : 's'} from before the split — not drawn`;

type MenuId = 'tf' | 'ind' | 'draw' | null;

/** A body portal fixed under its button; Escape (capture, stopped) / pointerdown outside / the button close it. */
function Menu({ anchor, onClose, testid, children }: {
  anchor: HTMLElement | null; onClose: () => void; testid: string; children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement | null>(null);
  const [pos, setPos] = useState<{ top: number; left: number }>({ top: 0, left: 0 });
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useLayoutEffect(() => {
    if (!anchor) return;
    const r = anchor.getBoundingClientRect();
    setPos({ top: r.bottom + 2, left: r.left });
  }, [anchor]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      e.stopPropagation();
      e.preventDefault();
      closeRef.current();
    };
    const onDown = (e: Event) => {
      const t = e.target;
      if (!(t instanceof Node)) return;
      if (ref.current?.contains(t) || anchor?.contains(t)) return;
      closeRef.current();
    };
    document.addEventListener('keydown', onKey, true);
    document.addEventListener('pointerdown', onDown, true);
    return () => {
      document.removeEventListener('keydown', onKey, true);
      document.removeEventListener('pointerdown', onDown, true);
    };
  }, [anchor]);

  return createPortal(
    <div ref={ref} className="tvc-menu" role="menu" data-testid={testid}
         style={{ position: 'fixed', top: pos.top, left: pos.left, zIndex: GGRC_Z }}
         onKeyDown={(e) => e.stopPropagation()}>
      {children}
    </div>,
    document.body,
  );
}

/** A number field that commits only a finite value (the lib clamps / ignores the rest) and can be cleared while typing. */
function NumField({ value, onCommit, label, testid, step }: {
  value: number | undefined; onCommit: (n: number) => void; label: string; testid: string; step?: number;
}) {
  const [draft, setDraft] = useState(value == null ? '' : String(value));
  const focused = useRef(false);
  useEffect(() => { if (!focused.current) setDraft(value == null ? '' : String(value)); }, [value]);
  return (
    <label className="tvc-num">
      <span>{label}</span>
      <input type="number" inputMode="decimal" step={step ?? 1} value={draft} data-testid={testid}
             onFocus={() => { focused.current = true; }}
             onBlur={() => { focused.current = false; setDraft(value == null ? '' : String(value)); }}
             onChange={(e) => {
               setDraft(e.target.value);
               const n = Number(e.target.value);
               if (e.target.value.trim() !== '' && Number.isFinite(n)) onCommit(n);
             }} />
    </label>
  );
}

function IndRow({ i, inds, subHidden, served }: {
  i: TvcInd; inds: TvcToolbarProps['inds']; subHidden: boolean; served: TvcServed | null;
}) {
  const edit = (patch: Partial<TvcInd>) => inds.edit(i.id, patch);
  const sub = i.kind === 'rsi' || i.kind === 'macd';
  const label = tvcViewIndLabel(i, served);
  return (
    <div className="tvc-ind-row" data-testid={`tvc-ind-${i.id}`} data-kind={i.kind}>
      <input type="checkbox" checked={i.on} aria-label={label} data-testid={`tvc-ind-on-${i.id}`}
             onChange={(e) => edit({ on: e.target.checked })} />
      <span className="tvc-ind-label">{label}</span>
      {(i.kind === 'ema' || i.kind === 'sma' || i.kind === 'bb' || i.kind === 'rsi') && (
        <NumField label="len" value={i.len} testid={`tvc-ind-len-${i.id}`} onCommit={(n) => edit({ len: n })} />
      )}
      {i.kind === 'bb' && (
        <NumField label="×" value={i.mult} step={0.1} testid={`tvc-ind-mult-${i.id}`} onCommit={(n) => edit({ mult: n })} />
      )}
      {i.kind === 'macd' && (
        <>
          <NumField label="fast" value={i.fast} testid={`tvc-ind-fast-${i.id}`} onCommit={(n) => edit({ fast: n })} />
          <NumField label="slow" value={i.slow} testid={`tvc-ind-slow-${i.id}`} onCommit={(n) => edit({ slow: n })} />
          <NumField label="signal" value={i.signal} testid={`tvc-ind-signal-${i.id}`} onCommit={(n) => edit({ signal: n })} />
        </>
      )}
      <input type="color" value={i.color} aria-label="colour" data-testid={`tvc-ind-color-${i.id}`}
             onChange={(e) => edit({ color: e.target.value })} />
      <button type="button" className="tvc-x" aria-label="remove" data-testid={`tvc-ind-x-${i.id}`}
              onClick={() => inds.remove(i.id)}>✕</button>
      {sub && subHidden && <span className="tvc-subhidden" data-testid={`tvc-ind-hidden-${i.id}`}>{TVC_WORDS.subHidden}</span>}
    </div>
  );
}

export default function TvcToolbar(p: TvcToolbarProps): JSX.Element {
  const [menu, setMenu] = useState<MenuId>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const tfBtn = useRef<HTMLButtonElement | null>(null);
  const indBtn = useRef<HTMLButtonElement | null>(null);
  const drawBtn = useRef<HTMLButtonElement | null>(null);

  useEffect(() => { if (menu !== 'draw') setConfirmClear(false); }, [menu]);

  const toggle = (m: Exclude<MenuId, null>) => setMenu((cur) => (cur === m ? null : m));
  const close = () => setMenu(null);
  const frames = p.frames && p.frames.length ? p.frames : [{ key: p.tf, label: p.tf }];
  const tfLabel = frames.find((f) => f.key === p.tf)?.label ?? p.tf;
  const overlays = p.view?.overlays ?? [];
  const served = tvcServedOf(p.view);

  return (
    <div className="tvc-toolbar" data-testid="tvc-toolbar">
      {!p.locked && (
        <button type="button" className="tvc-btn" data-testid="tvc-tf" ref={tfBtn} aria-expanded={menu === 'tf'}
                onClick={() => toggle('tf')}>{tfLabel} ▾</button>
      )}
      {!p.locked && (
        <button type="button" className="tvc-btn" data-testid="tvc-ind" ref={indBtn} aria-expanded={menu === 'ind'}
                title={p.subHidden ? TVC_WORDS.subHidden : undefined}
                onClick={() => toggle('ind')}>ƒ Indicators{p.subHidden ? ' •' : ''}</button>
      )}
      <button type="button" className="tvc-btn" data-testid="tvc-draw" ref={drawBtn} aria-expanded={menu === 'draw'}
              aria-pressed={p.tool !== 'cursor'} onClick={() => toggle('draw')}>✎ ▾</button>
      {p.extra ?? null}
      <span className="tvc-stamp" data-testid="tvc-stamp" title={TVC_WORDS.stampTitle}>
        {TVC_STAMP === 'end' ? TVC_WORDS.stampEnd : TVC_WORDS.stampStart}
      </span>

      {menu === 'tf' && !p.locked && (
        <Menu anchor={tfBtn.current} onClose={close} testid="tvc-menu-tf">
          {frames.map((f) => (
            <button key={f.key} type="button" className="tvc-item" role="menuitemradio" aria-checked={f.key === p.tf}
                    data-testid={`tvc-tf-${f.key}`}
                    onClick={() => { close(); if (f.key !== p.tf) p.onTf(f.key); }}>{f.label}</button>
          ))}
        </Menu>
      )}

      {menu === 'ind' && !p.locked && (
        <Menu anchor={indBtn.current} onClose={close} testid="tvc-menu-ind">
          {overlays.map((o) => (
            <label key={o.key} className="tvc-ind-row" title={o.title} data-testid={`tvc-ov-${o.key}`}>
              <input type="checkbox" checked={o.on} data-testid={`tvc-ov-on-${o.key}`} onChange={() => o.onToggle()} />
              <span className="tvc-ind-label">{o.label}</span>
            </label>
          ))}
          {p.inds.list.map((i) => <IndRow key={i.id} i={i} inds={p.inds} subHidden={p.subHidden} served={served} />)}
          <div className="tvc-add">
            <span>Add:</span>
            {TVC_IND_KINDS.map((k) => (
              <button key={k.kind} type="button" className="tvc-item" data-testid={`tvc-add-${k.kind}`}
                      disabled={tvcNewInd(k.kind, p.inds.list) === null}
                      onClick={() => p.inds.add(k.kind)}>{k.label}</button>
            ))}
          </div>
          <DailyRangeCheck className="tvc-ind-row" testid="tvc-daily-range" />
        </Menu>
      )}

      {menu === 'draw' && (
        <Menu anchor={drawBtn.current} onClose={close} testid="tvc-menu-draw">
          <button type="button" className="tvc-item" data-testid="tvc-tool-hline" aria-pressed={p.tool === 'hline'}
                  onClick={() => { close(); p.onTool('hline'); }}>Horizontal line</button>
          <button type="button" className="tvc-item" data-testid="tvc-tool-trend" aria-pressed={p.tool === 'trend'}
                  onClick={() => { close(); p.onTool('trend'); }}>Trend line</button>
          <button type="button" className="tvc-item" data-testid="tvc-del" disabled={!p.selected}
                  onClick={() => { close(); p.onDeleteSelected(); }}>Delete selected</button>
          <button type="button" className="tvc-item" data-testid="tvc-clear" disabled={p.drawCount + p.staleCount === 0}
                  onClick={() => {
                    if (!confirmClear) { setConfirmClear(true); return; }
                    setConfirmClear(false);
                    close();
                    p.onClear();
                  }}>{confirmClear ? `Clear ${p.drawCount + p.staleCount}?` : `Clear all (${p.drawCount})`}</button>
          {p.staleCount > 0 && (
            <div className="tvc-stale" data-testid="tvc-stale">
              <span>{tvcStaleRowText(p.staleCount)}</span>
              <button type="button" className="tvc-item" data-testid="tvc-stale-clear"
                      onClick={() => { close(); p.onClear(); }}>Clear</button>
            </div>
          )}
        </Menu>
      )}
    </div>
  );
}
