/* 🥇 Luk tier boxes (Ajay via Dot 2026-12-28): Leading / Mediocre / Lagging by sector. Display only. The tier is the
 * server's (`chart_maps.luk.tiers.tier_of`, the daily close against the 50 and 150 EMA); nothing here computes one.
 * Every field is read defensively: an answer that is not this payload parses to null and nothing is drawn. */
import { parseEmaReads, type EmaReads } from './emaFourReads';
import { LUK_BASE } from './luk';

export const LUK_TIER_BOXES_PATH = `${LUK_BASE}/tier-boxes`;
export const LTB_TIERS = ['lead', 'mediocre', 'lag'] as const;
export type LtbTier = (typeof LTB_TIERS)[number];
export const LTB_TIER_WORD: Record<LtbTier, string> = { lead: 'Leading', mediocre: 'Mediocre', lag: 'Lagging' };
export const LTB_LIST_WORD: Record<string, string> = { premarket: 'Pre-market', leader: 'Leader', potent: 'Potent' };
export const LTB_DIR_WORD: Record<string, string> = { up: 'moved up', down: 'moved down', same: 'unchanged' };
export const LTB_DIR_MARK: Record<string, string> = { up: '↑', down: '↓', same: '=' };

export interface LtbRow {
  symbol: string; tier: LtbTier | null; close: number | null; ema50: number | null; ema150: number | null;
  vs50_pct: number | null; vs150_pct: number | null; boundary: string | null; as_of: string | null; lists: string[];
  sector: string | null; industry: string | null; theme: string | null; prior_tier: LtbTier | null;
  prior_as_of: string | null; direction: string | null; split_checked: boolean; reason: string | null;
  reason_text: string | null; reads: EmaReads | null;
}
export interface LtbSector {
  sector: string; etf: string | null; etf_tier: LtbTier | null; etf_tier_text: string | null; etf_as_of: string | null;
  etf_reason_text: string | null; mismatch: boolean; n: number; names: LtbRow[]; etf_reads: EmaReads | null;
}
export interface LtbBox { tier: LtbTier; label: string; text: string | null; n: number; sectors: LtbSector[] }
export interface LtbPayload {
  state: 'ok' | 'unavailable'; title: string; as_of: string | null; rule_text: string | null; timing_note: string | null;
  order_note: string | null; focus_n: number; source_text: string | null; roster_text: string | null;
  coverage_text: string | null; boxes: LtbBox[]; not_placed: LtbRow[]; fault_text: string | null;
}

const obj = (x: unknown): Record<string, unknown> | null => (x && typeof x === 'object' && !Array.isArray(x) ? (x as Record<string, unknown>) : null);
const str = (x: unknown): string | null => (typeof x === 'string' && x.trim() ? x : null);
const num = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) ? x : null);
const arr = (x: unknown): unknown[] => (Array.isArray(x) ? x : []);
const tier = (x: unknown): LtbTier | null => ((LTB_TIERS as readonly unknown[]).includes(x) ? (x as LtbTier) : null);

function row(x: unknown): LtbRow | null {
  const o = obj(x);
  const symbol = o ? str(o.symbol) : null;
  if (!o || !symbol) return null;
  return {
    symbol, tier: tier(o.tier), close: num(o.close), ema50: num(o.ema50), ema150: num(o.ema150), vs50_pct: num(o.vs50_pct),
    vs150_pct: num(o.vs150_pct), boundary: str(o.boundary), as_of: str(o.as_of),
    lists: arr(o.lists).filter((l): l is string => typeof l === 'string'), sector: str(o.sector), industry: str(o.industry),
    theme: str(o.theme), prior_tier: tier(o.prior_tier), prior_as_of: str(o.prior_as_of), direction: str(o.direction),
    split_checked: o.split_checked === true, reason: str(o.reason), reason_text: str(o.reason_text),
    reads: parseEmaReads(o.reads),
  };
}

function sector(x: unknown, box: LtbTier): LtbSector | null {
  const o = obj(x);
  const name = o ? str(o.sector) : null;
  if (!o || !name) return null;
  /* a row whose own tier is not this box's is never drawn in it, whatever the list says */
  const names = arr(o.names).map(row).filter((r): r is LtbRow => !!r && r.tier === box);
  if (!names.length) return null;
  return {
    sector: name, etf: str(o.etf), etf_tier: tier(o.etf_tier), etf_tier_text: str(o.etf_tier_text), etf_as_of: str(o.etf_as_of),
    etf_reason_text: str(o.etf_reason_text), mismatch: o.mismatch === true, n: names.length, names, etf_reads: parseEmaReads(o.etf_reads),
  };
}

/** The served payload, or null for off / anything that is not it. */
export function parseTierBoxes(x: unknown): LtbPayload | null {
  const o = obj(x);
  if (!o || (o.state !== 'ok' && o.state !== 'unavailable')) return null;
  const boxes: LtbBox[] = LTB_TIERS.map((t) => {
    const b = arr(o.boxes).map(obj).find((c) => c?.tier === t) ?? null;
    const sectors = arr(b?.sectors).map((s) => sector(s, t)).filter((s): s is LtbSector => !!s);
    return { tier: t, label: LTB_TIER_WORD[t], text: str(b?.text), n: sectors.reduce((a, s) => a + s.n, 0), sectors };
  });
  const focus = num(o.focus_n);
  return {
    state: o.state, title: str(o.title) ?? 'Luk tiers by sector', as_of: str(o.as_of), rule_text: str(o.rule_text),
    timing_note: str(o.timing_note), order_note: str(o.order_note), focus_n: focus && focus > 0 ? Math.floor(focus) : 5,
    source_text: str(obj(o.source)?.text), roster_text: str(obj(o.roster)?.text), coverage_text: str(obj(o.coverage)?.text),
    boxes, not_placed: arr(o.not_placed).map(row).filter((r): r is LtbRow => !!r && r.tier === null),
    fault_text: str(o.fault_text),
  };
}

export const ltbPx = (v: number | null): string => (v === null ? '—' : `$${v.toFixed(2)}`);
export const ltbPct = (v: number | null): string => (v === null ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(1)}%`);
export const ltbDay = (iso: string | null): string => (iso && /^\d{4}-\d{2}-\d{2}/.test(iso) ? iso.slice(5, 10) : '—');
/** The row's daily close with the date of its own bar: "Close 12-29 $179.83". It is history, never the current price. */
export const ltbClose = (r: LtbRow): string => `Close ${ltbDay(r.as_of)} ${ltbPx(r.close)}`;
/** What the sector ETF's tier is: a daily read, with the date of its close. No dated bar → null. */
export const ltbEtfDaily = (s: LtbSector): string | null => (s.etf && s.etf_as_of ? `daily, close of ${ltbDay(s.etf_as_of)}` : null);
/** Every row of the answer, placed first, then the not-placed ones. */
export const ltbRows = (p: LtbPayload): LtbRow[] => [...p.boxes.flatMap((b) => b.sectors.flatMap((s) => s.names)), ...p.not_placed];
/** A stored prior tier in words: "was Mediocre 12-22 ↑ moved up", or the short "same as 12-22" when it did not change.
 *  Nothing stored → null. */
export function ltbPrior(r: LtbRow): string | null {
  if (!r.prior_tier) return null;
  if (r.direction === 'same') return `same as ${ltbDay(r.prior_as_of)}`;
  const d = r.direction && LTB_DIR_WORD[r.direction] ? ` ${LTB_DIR_MARK[r.direction]} ${LTB_DIR_WORD[r.direction]}` : '';
  return `was ${LTB_TIER_WORD[r.prior_tier]} ${ltbDay(r.prior_as_of)}${d}`;
}
/** The sector ETF's own tier, said in words: it never moves a stock's box. */
export function ltbEtfLine(s: LtbSector): string | null {
  if (!s.etf) return s.etf_reason_text;
  if (!s.etf_tier) return `${s.etf}: tier unknown${s.etf_reason_text ? ` (${s.etf_reason_text})` : ''}`;
  return `${s.etf}: ${LTB_TIER_WORD[s.etf_tier]}${s.mismatch ? ' · differs from this box' : ''}`;
}
