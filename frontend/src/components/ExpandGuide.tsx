/* ⓘ ExpandGuide — one small button on the ⤢ chart, closed at first, that opens what each line means (2026-12-29, spec
 * shared-expand rev 2 §3.8, package B).
 *
 * Closed by default follows Ajay's "no explanations on landing" rule. The panel is a portal on <body> above ⤢ (GGRC_Z,
 * the TvcToolbar menu pattern): Escape is caught on `document` in the CAPTURE phase and stopped, so it closes the guide
 * alone and never ⤢; a pointerdown outside or the button closes it too. When an armed drawing tool took the same
 * Escape first (defaultPrevented) the guide stays. No fetch, no storage. */
import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { GGRC_Z } from '../lib/ggRunChart';
import { EXPAND_GUIDE_BUTTON, EXPAND_GUIDE_TITLE, expandGuideLines, expandProfileLines } from '../lib/expandGuide';
import '../styles/expandGuide.css';

const EDGE = 8;          // px kept free at every screen edge

function Panel({ anchor, id, house, profileTitle, onClose }: {
  anchor: HTMLElement | null; id: string; house: boolean; profileTitle?: string | null; onClose: () => void;
}) {
  const ref = useRef<HTMLDivElement | null>(null);
  const [pos, setPos] = useState<{ top: number; left: number }>({ top: EDGE, left: EDGE });
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useLayoutEffect(() => {
    const place = () => {
      const box = ref.current?.getBoundingClientRect();
      const a = anchor?.getBoundingClientRect();
      if (!box || !a) return;
      const inside = (want: number, size: number, screen: number) => Math.max(EDGE, Math.min(want, screen - size - EDGE));
      setPos({ top: inside(a.bottom + 2, box.height, window.innerHeight), left: inside(a.left, box.width, window.innerWidth) });
    };
    place();
    window.addEventListener('resize', place);
    return () => window.removeEventListener('resize', place);
  }, [anchor]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return;
      e.stopImmediatePropagation();
      e.preventDefault();
      if (ref.current?.contains(document.activeElement)) anchor?.focus();
      closeRef.current();
    };
    const onDown = (e: Event) => {
      const t = e.target;
      if (!(t instanceof Node) || ref.current?.contains(t) || anchor?.contains(t)) return;
      closeRef.current();
    };
    document.addEventListener('keydown', onKey, true);
    document.addEventListener('pointerdown', onDown, true);
    return () => {
      document.removeEventListener('keydown', onKey, true);
      document.removeEventListener('pointerdown', onDown, true);
    };
  }, [anchor]);

  const served = expandProfileLines(profileTitle);
  return createPortal(
    <div ref={ref} id={id} className="expand-guide" role="region" aria-label={EXPAND_GUIDE_TITLE} tabIndex={0}
         data-testid="expand-guide" style={{ position: 'fixed', top: pos.top, left: pos.left, zIndex: GGRC_Z }}
         onKeyDown={(e) => e.stopPropagation()} onClick={(e) => e.stopPropagation()}>
      {expandGuideLines(house).map((l) => (
        <div key={l.key} className="expand-guide-item">
          <p data-testid={`expand-guide-${l.key}`}><b>{l.head}</b>{` ${l.text}`}</p>
          {l.key === 'estimate' && served.length ? (
            <div className="expand-guide-served" data-testid="expand-guide-served">
              {served.map((t, i) => <p key={i}>{t}</p>)}
            </div>
          ) : null}
        </div>
      ))}
    </div>,
    document.body,
  );
}

/** `profileTitle` = the drawn profile's served `title` (absent when none is drawn). `house` = this ⤢ is drawn with the
 *  House chart. */
export function ExpandGuide({ profileTitle, house = false }: { profileTitle?: string | null; house?: boolean }): JSX.Element {
  const btn = useRef<HTMLButtonElement | null>(null);
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <>
      <button ref={btn} type="button" className="ggw-btn expand-guide-btn" data-testid="expand-guide-btn"
              title={EXPAND_GUIDE_TITLE} aria-expanded={open} aria-controls={open ? id : undefined}
              onClick={() => setOpen((v) => !v)}>
        {EXPAND_GUIDE_BUTTON}
      </button>
      {open ? <Panel anchor={btn.current} id={id} house={house} profileTitle={profileTitle} onClose={() => setOpen(false)} /> : null}
    </>
  );
}
