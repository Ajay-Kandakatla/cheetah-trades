/* 🔬 Luk short research — the pure half (2026-12-27, spec luk_short §3.9, package E).
 *
 * The 🏁 ↓ Shorts block serves ONE link (`track_record.short_research`) only while the backend display flag is on and
 * the reader is the owner; absent → nothing is drawn and nothing is asked. The link's route is read-only: the page
 * payload (GET path?span=) and one claim's chart (GET path?claim=). This module parses both and picks what is drawn.
 * Every sentence and every number is SERVED; nothing here computes an R, a mean or a difference. UNMEASURED. */
import type { CmBar, CmMarker, CmTile } from './chartMaps';
import { LUK_BASE, LUK_SPAN_PARAM, lukChartTile, lukText, type LukTile } from './luk';

/** The one route (backend chart_maps/api.py) — a served path outside it is refused. */
export const LUK_SR_PATH = `${LUK_BASE}/short-research`;
export const LUK_SR_CLAIM_PARAM = 'claim';
/** The partner of every replayed exit (== backend short_research/params.EXIT_BASE). */
export const LUK_SR_BASE = 'base_replay';
/** The two sets, never pooled (backend compare `part`). */
export const LUK_SR_PARTS = ['illustration', 'holdout'] as const;
export type LukSrPart = typeof LUK_SR_PARTS[number];

export type LukSrLink = { path: string; label: string };
export type LukSrVariant = { key: string; label: string; primary: boolean };
export type LukSrCellRow = {
  key: string; label: string; n_text: string | null; mean_text: string | null; marked_text: string | null;
  cost_text: string | null; stop_text: string | null;
};
export type LukSrDiff = {
  key: string; label: string; text: string; few_text: string | null; range_text: string | null; closed_text: string;
  /** what the line leaves for the ⓘ fold: costs, what cannot be seen. */
  more_text: string | null;
};
export type LukSrTable = { blocks: Array<{ title: string; rows: LukSrCellRow[] }>; diffs: LukSrDiff[]; note: string | null };
export type LukSrRule = {
  label: string; failed_text: string | null; unknown_text: string | null; only_text: string | null;
};
export type LukSrExit = { text: string; tone: string | null; flags_text: string | null };
export type LukSrWhy = {
  label: string; ok: boolean | null; value: string | null; need: string | null; src_text: string | null; as_of: string | null;
  /** false = printed for reading, not one of the rules the verdict asks. */
  required: boolean;
};
export type LukSrRow = {
  id: string; symbol: string; date_text: string | null; verdict: string | null; verdict_text: string | null;
  basis_text: string | null; fill_text: string | null; exits: Record<string, LukSrExit>; why: LukSrWhy[];
};
export type LukSrPayload = {
  sample_text: string | null; holdout_text: string | null; variants: LukSrVariant[]; variant_default: string | null;
  tables: Record<string, Partial<Record<LukSrPart, LukSrTable>>>;
  by_rule: LukSrRule[]; rows: LukSrRow[]; screen: Array<{ symbol: string; verdict_text: string | null }>;
  grid: Record<string, Array<{ spread_text: string; mean_text: string }>>;
  parity_text: string | null; counts_text: string | null; rules: string[];
  fault: boolean; fault_text: string | null;
};
export type LukSrLeg = { text: string | null; bar_t: string | null; label: string | null };
export type LukSrClaim = { id: string; tile: CmTile; legs: Record<string, LukSrLeg[]>; note: string | null };

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const objs = (v: unknown): Record<string, unknown>[] => (Array.isArray(v) ? v.filter(isObj) : []);
const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const own = <T,>(o: Record<string, T>, k: string | null): T | null =>
  (k != null && Object.prototype.hasOwnProperty.call(o, k) ? o[k] : null);
/** A served cell: a non-blank string, or a finite number printed as it came. */
const cell = (v: unknown): string | null => (finite(v) ? String(v) : lukText(v));

/** The served link, or null: a path that is this route (its own query allowed) and a label. */
export function parseLukSrLink(v: unknown): LukSrLink | null {
  if (!isObj(v)) return null;
  const path = lukText(v.path);
  const label = lukText(v.label);
  if (!path || !label || path.split('?')[0] !== LUK_SR_PATH) return null;
  return { path, label };
}

/** The GET of the page (`span`) or of one claim (`claim`), on the served path; a blank value rides nothing. */
export function lukSrUrl(path: string, q: { span?: string | null; claim?: string | null }): string {
  const [base, qs] = path.split('?');
  const p = new URLSearchParams(qs ?? '');
  const span = lukText(q.span);
  const claim = lukText(q.claim);
  if (span) p.set(LUK_SPAN_PARAM, span);
  if (claim) p.set(LUK_SR_CLAIM_PARAM, claim);
  const s = p.toString();
  return s ? `${base}?${s}` : base;
}

/** One table. A difference with no closed-only line is dropped whole: it is never shown alone. */
function parseTable(v: unknown): LukSrTable | null {
  if (!isObj(v)) return null;
  const blocks = objs(v.blocks).filter((b) => lukText(b.title)).map((b) => ({
    title: b.title as string,
    rows: objs(b.rows).filter((r) => lukText(r.key) && lukText(r.label)).map((r) => ({
      key: r.key as string, label: r.label as string, n_text: cell(r.n_text), mean_text: cell(r.mean_text),
      marked_text: cell(r.marked_text), cost_text: cell(r.cost_text), stop_text: cell(r.stop_text),
    })),
  })).filter((b) => b.rows.length);
  const diffs = objs(v.diffs).filter((d) => lukText(d.key) && lukText(d.label) && lukText(d.text) && lukText(d.closed_text))
    .map((d) => ({
      key: d.key as string, label: d.label as string, text: d.text as string, few_text: lukText(d.few_text),
      range_text: lukText(d.range_text), closed_text: d.closed_text as string, more_text: lukText(d.more_text),
    }));
  if (!blocks.length) return null;
  return { blocks, diffs, note: lukText(v.note) };
}

function parseExits(v: unknown): Record<string, LukSrExit> {
  const out: Record<string, LukSrExit> = {};
  if (isObj(v)) {
    for (const [k, x] of Object.entries(v)) {
      if (isObj(x) && cell(x.text)) out[k] = { text: cell(x.text)!, tone: lukText(x.tone), flags_text: lukText(x.flags_text) };
    }
  }
  return out;
}

function parseWhy(v: unknown): LukSrWhy[] {
  return objs(v).filter((w) => lukText(w.label)).map((w) => ({
    label: w.label as string, ok: typeof w.ok === 'boolean' ? w.ok : null, value: cell(w.value), need: cell(w.need),
    src_text: lukText(w.src_text), as_of: lukText(w.as_of), required: w.required !== false,
  }));
}

/** The page payload, or null for junk (nothing to draw). A served fault keeps only its words. */
export function parseLukSr(v: unknown): LukSrPayload | null {
  if (!isObj(v)) return null;
  const fault = v.fault === true;
  const variants = objs(v.variants).filter((x) => lukText(x.key) && lukText(x.label))
    .map((x) => ({ key: x.key as string, label: x.label as string, primary: x.primary === true }));
  const tables: LukSrPayload['tables'] = {};
  if (isObj(v.tables)) {
    for (const [k, t] of Object.entries(v.tables)) {
      if (!isObj(t)) continue;
      const one: Partial<Record<LukSrPart, LukSrTable>> = {};
      for (const part of LUK_SR_PARTS) {
        const p = parseTable(t[part]);
        if (p) one[part] = p;
      }
      tables[k] = one;
    }
  }
  const grid: LukSrPayload['grid'] = {};
  if (isObj(v.grid)) {
    for (const [k, g] of Object.entries(v.grid)) {
      grid[k] = objs(g).filter((x) => cell(x.spread_text) && cell(x.mean_text))
        .map((x) => ({ spread_text: cell(x.spread_text)!, mean_text: cell(x.mean_text)! }));
    }
  }
  const seen = new Set<string>();
  const rows = objs(v.rows).filter((r) => {
    const id = lukText(r.id);
    if (!id || !lukText(r.symbol) || seen.has(id)) return false;
    seen.add(id);
    return true;
  }).map((r) => ({
    id: r.id as string, symbol: r.symbol as string, date_text: lukText(r.date_text), verdict: lukText(r.verdict),
    verdict_text: lukText(r.verdict_text), basis_text: lukText(r.basis_text), fill_text: lukText(r.fill_text),
    exits: parseExits(r.exits), why: parseWhy(r.why),
  }));
  if (!fault && !variants.length) return null;
  return {
    sample_text: lukText(v.sample_text), holdout_text: lukText(v.holdout_text), variants,
    variant_default: lukText(v.variant_default), tables,
    by_rule: objs(v.by_rule).filter((r) => lukText(r.label)).map((r) => ({
      label: r.label as string, failed_text: cell(r.failed_text), unknown_text: cell(r.unknown_text), only_text: cell(r.only_text),
    })),
    rows,
    screen: objs(v.screen).filter((s) => lukText(s.symbol))
      .map((s) => ({ symbol: s.symbol as string, verdict_text: lukText(s.verdict_text) })),
    grid, parity_text: lukText(v.parity_text), counts_text: lukText(v.counts_text),
    rules: (Array.isArray(v.rules) ? v.rules : []).map(ruleText).filter((x): x is string => !!x),
    fault, fault_text: lukText(v.fault_text),
  };
}

/** One served rule: a sentence, or its label / text / source words in the served order. */
function ruleText(r: unknown): string | null {
  if (!isObj(r)) return lukText(r);
  const parts = [r.label, r.text, r.src_text].map(lukText).filter((x): x is string => !!x);
  return parts.length ? parts.join(' · ') : null;
}

/** The variant on screen: the picked one, else the served default, else the primary, else the first — always a served key. */
export function lukSrVariant(p: LukSrPayload, picked: string | null): string | null {
  const has = (k: string | null) => k != null && p.variants.some((v) => v.key === k);
  if (has(picked)) return picked;
  if (has(p.variant_default)) return p.variant_default;
  return (p.variants.find((v) => v.primary) ?? p.variants[0])?.key ?? null;
}

export function lukSrTable(p: LukSrPayload, variant: string | null, part: LukSrPart): LukSrTable | null {
  return own(p.tables, variant)?.[part] ?? null;
}

export function lukSrGrid(p: LukSrPayload, variant: string | null): LukSrPayload['grid'][string] {
  return own(p.grid, variant) ?? [];
}

export function lukSrExit(r: LukSrRow, variant: string | null): LukSrExit | null {
  return own(r.exits, variant);
}

/** The reasons in reading order: the needed rules that failed, then those not known, then those that passed; and apart
 *  from them the rows printed for reading only. The served order is kept inside each group. */
export function lukSrWhyParts(why: LukSrWhy[]): { needed: LukSrWhy[]; shown: LukSrWhy[] } {
  const needed = why.filter((w) => w.required);
  return {
    needed: [false, null, true].flatMap((ok) => needed.filter((w) => w.ok === ok)),
    shown: why.filter((w) => !w.required),
  };
}

/** One claim's chart payload, or null (junk, no symbol, no drawable bar). */
export function parseLukSrClaim(v: unknown): LukSrClaim | null {
  if (!isObj(v) || !isObj(v.tile)) return null;
  const id = lukText(v.id);
  const symbol = lukText(v.tile.symbol);
  if (!id || !symbol) return null;
  const bars = objs(v.tile.bars).filter((b) => lukText(b.t) && [b.o, b.h, b.l, b.c].every(finite)) as unknown as CmBar[];
  if (!bars.length) return null;
  const lines = objs(v.tile.lines).filter((l) => finite(l.price) && lukText(l.label) && lukText(l.tone));
  const markers = objs(v.tile.markers).filter((m) => lukText(m.date));
  const curves = objs(v.tile.curves).filter((c) => Array.isArray(c.values));
  const tile = lukChartTile({
    symbol, href: lukText(v.tile.href), bars, curves, lines, markers,
  } as unknown as LukTile);
  const legs: Record<string, LukSrLeg[]> = {};
  if (isObj(v.legs)) {
    for (const [k, list] of Object.entries(v.legs)) {
      legs[k] = objs(list).map((l) => ({ text: lukText(l.text), bar_t: lukText(l.bar_t), label: lukText(l.label) }));
    }
  }
  return { id, tile, legs, note: lukText(v.note) };
}

/** The tile with the exit marks of ONE variant: a leg is marked only on a bar whose stamp it names. */
export function lukSrClaimTile(c: LukSrClaim, variant: string | null): CmTile {
  const marks: CmMarker[] = (own(c.legs, variant) ?? [])
    .filter((l) => l.bar_t && l.label && c.tile.bars.some((b) => b.t === l.bar_t))
    .map((l) => ({ date: l.bar_t!, label: l.label!, kind: 'buy' }));
  return marks.length ? { ...c.tile, markers: [...c.tile.markers, ...marks] } : c.tile;
}
