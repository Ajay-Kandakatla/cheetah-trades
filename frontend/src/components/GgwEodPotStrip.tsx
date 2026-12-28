/* 🌙 EOD potentials strip — ONE sideways-scrolling row of cards in the empty space RIGHT of the 🆕 strip on 👀 Gajjala's
 * Watch (2026-12-02, SPEC eodpot REV 2 §3.5, WP fe-ui). Ajay 2026-12-02: "Can you add a tag or make the potentials to watch
 * list EOD automatically.. Use this space".
 *
 * Every word is served (backend chart_maps/gajjala_watch/eodpot.py → the Watch GET's `eodpot`): the lead glyph and its
 * hover, each card's `{emoji} {label}` and `text`. The symbol opens its SEPA page (2026-12-26); a tap on
 * the rest of the card focuses the name's tile when the board serves it, else opens its 🧠 card (`url`). A MARK only: NO ✓, NO hide, NO POST — the 🌆 end-of-session seats do the adding. No
 * explanation sentence here — the rule lives in the ⓘ fold. Display only — UNMEASURED. */
import { ggwEodPotShown, ggwEodPotVisible, type GgwEodPot } from '../lib/ggwEodPot';
import { ggwNewPotSeated } from '../lib/ggwNewPot';
import { showCardTitle } from '../lib/cardLinks';
import { SymbolLink } from './SymbolLink';
import '../styles/ggwEodPot.css';

type Props = {
  block: GgwEodPot | null | undefined;
  rows: ReadonlyArray<{ symbol: string }>;
  onFocus: (sym: string) => void;
  onOpen: (url: string) => void;
};

export default function GgwEodPotStrip({ block, rows, onFocus, onOpen }: Props) {
  if (!ggwEodPotVisible(block)) return null;
  const shown = ggwEodPotShown(block);
  return (
    <div className="ggw-eodpot" data-testid="ggw-eodpot" role="list">
      {block?.lead ? (
        <span className="ggw-eodpot-lead" title={block.title ?? undefined} aria-label={block.title ?? undefined}>
          {block.lead}
        </span>
      ) : null}
      {shown.map((it) => {
        const seated = ggwNewPotSeated(rows, it.symbol);
        const setup = [it.emoji, it.label].filter(Boolean).join(' ');
        return (
          <span key={it.symbol} className="ggw-eodpot-card" role="listitem"
                data-testid={`ggw-eodpot-card-${it.symbol}`} data-live={it.live ? 'true' : 'false'}>
            <b className="ggw-eodpot-sym"><SymbolLink symbol={it.symbol} tap /></b>
            <button type="button" className="ggw-eodpot-go" data-testid={`ggw-eodpot-go-${it.symbol}`}
                    title={showCardTitle(it.symbol)} aria-label={`${showCardTitle(it.symbol)}: ${[setup, it.text].filter(Boolean).join(' ')}`}
                    onClick={() => { if (seated) onFocus(seated.symbol); else if (it.url) onOpen(it.url); }}>
              {setup ? <span className="ggw-eodpot-setup">{setup}</span> : null}
              <span className="ggw-eodpot-text">{it.text}</span>
            </button>
          </span>
        );
      })}
    </div>
  );
}
