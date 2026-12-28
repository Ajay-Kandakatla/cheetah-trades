/* 🆕 New potentials strip — ONE horizontally scrolling chip row above everything on 👀 Gajjala's Watch (2026-11-30,
 * SPEC loudmac REV 2 §3.5, WP-2). Ajay: "I might be missing them focused on my list already".
 *
 * Every word is served (backend newpot.py): the lead glyph, each chip's `{emoji} {label}` and `text`, the ✓ label and
 * its hover. The symbol opens its SEPA page
 * (2026-12-26); a tap on the rest of the chip focuses the name's tile when the board serves it, else opens its 🚩 card (`url`). ✓ hides
 * the chip (the board keeps the hide key and POSTs). No explanation sentence here — the rule lives in the ⓘ fold. */
import { ggwNewPotSeated, ggwNewPotShown, type GgwNewPot, type GgwNewPotItem } from '../lib/ggwNewPot';
import { showCardTitle } from '../lib/cardLinks';
import { SymbolLink } from './SymbolLink';
import '../styles/ggwNewPot.css';

type Props = {
  block: GgwNewPot | null | undefined;
  rows: ReadonlyArray<{ symbol: string }>;
  hidden: ReadonlySet<string>;
  onFocus: (sym: string) => void;
  onOpen: (url: string) => void;
  onSeen: (item: GgwNewPotItem) => void;
};

export default function GgwNewPotStrip({ block, rows, hidden, onFocus, onOpen, onSeen }: Props) {
  if (!block) return null;
  if (block.state === 'unreadable') {
    return block.text ? <span className="ggw-line ggw-warn" data-testid="ggw-newpot-unreadable">{block.text}</span> : null;
  }
  const shown = ggwNewPotShown(block, hidden);
  if (!shown.length) return null;
  return (
    <div className="ggw-newpot" data-testid="ggw-newpot" role="list">
      {block.lead ? <span className="ggw-newpot-lead" aria-hidden="true">{block.lead}</span> : null}
      {shown.map((it) => {
        const seated = ggwNewPotSeated(rows, it.symbol);
        const cls = `ggw-newpot-chip${it.aplus_rang === true ? ' ggw-newpot-chip--aplus' : ''}${
          it.broke_et && it.aplus_rang !== true ? ' ggw-newpot-chip--broke' : ''}`;
        const setup = [it.emoji, it.label].filter(Boolean).join(' ');
        return (
          <span key={`${it.symbol}|${it.broke_et ?? ''}`} className={cls} role="listitem"
                data-testid={`ggw-newpot-chip-${it.symbol}`}>
            <span className="ggw-newpot-body">
            <b className="ggw-newpot-sym"><SymbolLink symbol={it.symbol} tap /></b>
            <button type="button" className="ggw-newpot-main" title={showCardTitle(it.symbol)}
                    aria-label={`${it.symbol} ${it.label ?? ''} — ${it.text}`}
                    onClick={() => { if (seated) onFocus(seated.symbol); else if (it.url) onOpen(it.url); }}>
              {setup ? <span className="ggw-newpot-setup">{setup}</span> : null}
              <span className="ggw-newpot-text">{it.text}</span>
            </button>
            </span>
            {block.seen_label ? (
              <button type="button" className="ggw-newpot-seen" aria-label={`Seen ${it.symbol}`}
                      title={block.seen_title ?? undefined} data-testid={`ggw-newpot-seen-${it.symbol}`}
                      onClick={() => onSeen(it)}>
                {block.seen_label}
              </button>
            ) : null}
          </span>
        );
      })}
    </div>
  );
}
