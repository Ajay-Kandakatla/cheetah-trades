// ✨ 📖 IBKR order book on the ⤢ chart (Ajay 2026-11-29). Placed directly above the 🧹 no-house-controls entry, his
// words verbatim in curly quotes, plain words, owner-only, read-only, FAKE FEED until his account is live, display only;
// NEGATIVES below. Pinned by scripts/contracts.mjs ("📖 IBKR order book (2026-11-29)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'orderflow-ibkr-order-book-2026-11-29';
const HIS = ['Do we have any live order book to render something like this', '2', "Let's do IBKR with API please"];
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 📖 IBKR order book', () => {
  it('is listed once, dated, routed to 🚩 Gajjala, directly above the 🧹 no-house-controls entry, past every index pin', () => {
    expect(at).toBeGreaterThan(102);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-29');
    expect(f.route).toBe('/chart-maps?tab=gajjala');
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-tabs-no-house-controls-2026-11-28');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
  });
  it('quotes him verbatim in curly quotes, in order', () => {
    const pos = HIS.map((h) => f.label.indexOf(`“${h}”`));
    for (const p of pos) expect(p).toBeGreaterThanOrEqual(0);
    expect([...pos].sort((a, b) => a - b)).toEqual(pos);
  });
  it('says what it is in plain words: owner only, the three ⤢ surfaces, IB Gateway, read-only, 3 stocks, FAKE FEED, lit only', () => {
    for (const w of ['for you only', '⤢', '📖 Book', "🚩 Gajjala's", '👀 Watch', '🧪 Audited', 'price ladder',
      'depth heatmap', 'Interactive Brokers', 'IB Gateway on this Mac', 'never places an order', 'Up to 3 stocks',
      '◀ ▶', 'FAKE FEED', 'NASDAQ TotalView', 'Display only', 'UNMEASURED', 'Outside Gajjala']) {
      expect(f.label, w).toContain(w);
    }
  });
  it('NEGATIVE: no straight double quote, never the b-word, signal or edge; never claims an alert / push / trade', () => {
    expect(f.label).not.toContain('"');
    const l = f.label.toLowerCase();
    expect(l).not.toMatch(/\bbounc/);
    expect(l).not.toMatch(/\bsignals?\b/);
    expect(l).not.toMatch(/\bedges?\b/);
    expect(l).not.toMatch(/\bpush(es)? you\b|\balerts? you\b/);
    expect(l).not.toMatch(/\bbuy (it|now)\b|\bplaces? orders? for you\b/);
  });
  it('NEGATIVE: an unknown id is not listed', () => {
    expect(NEW_FEATURES.findIndex((x) => x.id === `${ID}-x`)).toBe(-1);
  });
});
