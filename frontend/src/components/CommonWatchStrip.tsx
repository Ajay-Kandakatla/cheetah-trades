/* 👀 Common Watch: one subview's top strip (2026-12-26, common_watch build contract §6, layout L2). At most one pick per strategy,
 * never forced.
 * In a filled slot the ticker opens its SEPA page and the rest is the button that goes to its card (no second chart). An empty slot says so with its served reason; a
 * source that was not read says what is wrong with it instead. The lists that never hold a slot share one muted line. */
import { SymbolLink } from './SymbolLink';
import { showCardTitle, WATCH_LIST_LABEL } from '../lib/cardLinks';
import { CW_WORDS, cwPx, cwSlot, type CwSource } from '../lib/commonWatch';

export function CommonWatchStrip({ sources, onGo }: { sources: CwSource[]; onGo: (source: string, symbol: string) => void }) {
  const slots = sources.filter((s) => s.top.can_hold);
  const lists = sources.filter((s) => !s.top.can_hold);
  return (
    <section className="cw-strip" aria-label="Top picks" data-testid="cw-strip">
      {slots.map((s) => {
        const { row: r, text } = cwSlot(s);
        const go = r ? `${showCardTitle(r.symbol)}: ${[r.setup_words, r.state_label].filter(Boolean).join(', ')}` : '';
        return r ? (
          <div key={s.key} className="cw-slot" data-testid={`cw-slot-${s.key}`} data-state={r.state}>
            <span className="cw-slot-name">{s.name}</span>
            <b className="cw-sym"><SymbolLink symbol={r.symbol} fromLabel={WATCH_LIST_LABEL} tap /></b>
            <button type="button" className="cw-slot-go" data-testid={`cw-go-${s.key}`} aria-label={go} title={go}
                    onClick={() => onGo(s.key, r.symbol)}>
              <span>{r.setup_words}</span>
              <span className="cw-state" data-state={r.state}>{r.state_label}</span>
              <span className="mono">{r.trigger_word} {cwPx(r.trigger)} · {r.stop_word} {cwPx(r.stop)}</span>
            </button>
          </div>
        ) : (
          <div key={s.key} className="cw-slot" data-testid={`cw-slot-${s.key}`} data-state="empty">
            <span className="cw-slot-name">{s.name}</span>
            <span className="cw-muted">{text}</span>
          </div>
        );
      })}
      {lists.length ? <p className="cw-muted cw-listonly" data-testid="cw-list-only">{CW_WORDS.listOnly}: {lists.map((s) => s.name).join(', ')}</p> : null}
    </section>
  );
}
