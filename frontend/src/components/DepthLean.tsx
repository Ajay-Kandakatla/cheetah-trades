/* 📖 DepthLean — the "Book lean" block inside the order book ladder, under the Spread / Imbalance row (2026-12-08, spec
 * booklean rev 2 §3.5, WP fe-lean).
 *
 * Ajay 2026-12-08 ~14:50 ET: "reg the order flow can you implement a bullish vs bearish signal realtime sec on sec
 * calculation based on ask vs spread."
 *
 * 🔴 OUTSIDE Gajjala's playbook (rule T2 "I don't use level2 at all"). DISPLAY ONLY: never an alert, gate, push, sort,
 * size or verdict. UNMEASURED. Nothing stored.
 *
 * Two fixed-height lines, always in the DOM so the bid rows never move when the words change: label + tag + the served
 * side words; the served sizes line. Then the 60-slot strip = the spread over the last minute (top = the ask, bottom =
 * the bid, centre line = the mid); a bar runs from the mid to where the fair price sat. Up bar = a served `buy` mark,
 * down bar = `sell`, a grey centre tick = `even`, a shaded slot = a served reason for no reading, an empty slot =
 * nothing sampled. The block's title is the served sentence. The root carries `data-lean` and the class `depth-lean`
 * only, so the ladder's own row attribute is never on or inside this block. The FE types no word here. */
import { depthLeanBar, depthLeanWhy, type DepthBookLean } from '../lib/depthLean';

export function DepthLean({ lean }: { lean: DepthBookLean }) {
  const now = lean.now;
  return (
    <div className="depth-lean" data-testid="depth-lean" data-lean={now.side ?? 'none'} title={now.title ?? undefined}>
      <p className="depth-lean-head" data-testid="depth-lean-head">
        {lean.label ? <span className="depth-lean-label" data-testid="depth-lean-label">{lean.label}</span> : null}
        {lean.tag ? <span className="depth-lean-tag" data-testid="depth-lean-tag">{lean.tag}</span> : null}
        <span className="depth-lean-text" data-testid="depth-lean-text">{now.text ?? ''}</span>
      </p>
      <p className="depth-lean-detail" data-testid="depth-lean-detail">{now.detail ?? ''}</p>
      <div className="depth-lean-strip" data-testid="depth-lean-strip" role="img" aria-label={now.title ?? lean.label ?? undefined}
           style={{ gridTemplateColumns: `repeat(${lean.cells.length}, minmax(0, 1fr))` }}>
        {lean.cells.map((c, i) => {
          const bar = depthLeanBar(c);
          const why = depthLeanWhy(c, lean.whys);
          let child: JSX.Element | null = null;
          if (bar.kind === 'up') child = <i className="depth-lean-bar" style={{ bottom: '50%', height: `${bar.pct}%` }} />;
          else if (bar.kind === 'down') child = <i className="depth-lean-bar" style={{ top: '50%', height: `${bar.pct}%` }} />;
          else if (bar.kind === 'even') child = <i className="depth-lean-bar" />;
          return (
            <span key={i} className="depth-lean-slot" data-testid="depth-lean-slot" data-mark={c.mark} data-kind={bar.kind}
                  title={why ?? undefined}>
              {child}
            </span>
          );
        })}
      </div>
    </div>
  );
}
