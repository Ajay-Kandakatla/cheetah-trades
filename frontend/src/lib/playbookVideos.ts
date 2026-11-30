/* 📚 Playbook learning — the playbook videos' FE plumbing (2026-11-27, playbookvid spec §3.5, WP fe-core).
 *
 * Ajay 2026-11-27 ~02:15 ET, verbatim: "I loved the video can you move them under our replay tab with a PLaybook
 * learning and also add it to the playbook tab too with videos".
 *
 * The narrated setups film (his teaching charts) is published by a host script into videos/playbook/<film>/ and listed
 * by ONE owner-only GET (GET /chart-maps/replays/playbook, backend chart_maps/replays/playbook_api.py); its `<video>`
 * reads the owner-only playbook video route with Range requests. This module holds the route, the URL param, the two
 * mounts' settings, the payload TYPES (spec §3.4), the text / src guards and the URL helpers. Every word about a chapter
 * is SERVED; the FE types the two section titles, PBV_FETCH_FAILED, the ▶ glyph and three aria-labels. A study film:
 * hand-picked teaching charts, descriptive, UNMEASURED, not a signal. */
import { API } from './apiBase';

/** The listing route (== backend chart_maps/replays/constants.PLAYBOOK_API_PATH — contract-pinned). */
export const PBV_PATH = '/chart-maps/replays/playbook';
/** The URL param: `playbook=1` open · `playbook=0` closed · absent = the mount's default. */
export const PBV_PARAM = 'playbook';

export type PbvWhere = 'replays' | 'playbook';
/** The two mounts. 🎬 Replays: closed + lazy at the top of the board. 🚩 📓 Playbook: open, quiet (nothing at all until a
 *  film is listed). `replays.title` == backend constants.PLAYBOOK_TITLE (contract-pinned). */
export const PBV_WHERE: Record<PbvWhere, { title: string; defaultOpen: boolean; quiet: boolean }> = {
  replays: { title: '📚 Playbook learning', defaultOpen: false, quiet: false },
  playbook: { title: '🎬 Videos', defaultOpen: true, quiet: true },
};
/** The one FE sentence: the GET itself failed, so nothing was served. */
export const PBV_FETCH_FAILED = 'Could not load the playbook videos.';

// ── payload types (backend playbook.payload, spec §3.4) — every field optional but key / src ─────────────────────────

export type PbvVariant = {
  key: string; src: string; label?: string; file?: string; duration_s?: number; length_text?: string; bytes?: number;
  size_text?: string; height?: number | null; quality_text?: string | null;
};
export type PbvMarker = { start_s: number; text: string };
export type PbvChapter = {
  key: string; nn?: number; nn_text?: string; id?: string; title?: string; subtitle?: string | null;
  variants?: PbvVariant[];
};
export type PbvFull = {
  key: string; title?: string; subtitle?: string | null; variants?: PbvVariant[]; markers?: PbvMarker[];
};
export type PbvFilm = {
  slug: string; title?: string; description?: string | null; summary_text?: string; chapters?: PbvChapter[];
  full?: PbvFull | null; cheatsheet?: unknown;
};
export type PbvOption = { key: string; label: string };
export type PbvCounts = { films?: number; chapters?: number; videos?: number; skipped_bad?: number; no_sidecar?: number };
export type PbvPayload = {
  state: string; title?: string; tab?: string; text?: string | null; note?: string; variant_options?: PbvOption[];
  counts?: PbvCounts; films?: PbvFilm[];
};

// ── guards (pure) ───────────────────────────────────────────────────────────────────────────────────────────────────

const isObj = (x: unknown): x is Record<string, unknown> => !!x && typeof x === 'object' && !Array.isArray(x);

/** A served text: a string prints as itself; anything else prints nothing. */
export function pbvText(x: unknown): string {
  return typeof x === 'string' ? x : '';
}

/** The `<video>` src: API + the served `src`, ONLY when it is on the playbook video route. Anything else → ''. */
export function pbvSrc(v: { src?: unknown } | null | undefined): string {
  const src = v ? v.src : undefined;
  if (typeof src !== 'string' || !src.startsWith(`${PBV_PATH}/video/`)) return '';
  return `${API}${src}`;
}

/** The served variants that can play: a string key AND a playable src. Served order kept; junk → []. */
export function pbvVariants(x: unknown): PbvVariant[] {
  if (!Array.isArray(x)) return [];
  return x.filter((v): v is PbvVariant => isObj(v) && typeof v.key === 'string' && v.key.length > 0 && pbvSrc(v) !== '');
}

/** The variant that WILL play: the wanted key, else the first playable, else null. */
export function pbvPick(variants: unknown, want: string): PbvVariant | null {
  const vs = pbvVariants(variants);
  return vs.find((v) => v.key === want) || vs[0] || null;
}

/** The size a mount starts on: the phone copy under the house phone breakpoint (useIsMobile), else the 1080p copy. */
export function pbvDefaultVariant(isMobile: boolean): 'phone' | 'desktop' {
  return isMobile ? 'phone' : 'desktop';
}

/** The served size switch options: a string key + a string label each; junk → []. */
export function pbvOptions(x: unknown): PbvOption[] {
  if (!Array.isArray(x)) return [];
  return x.filter((o): o is PbvOption => isObj(o) && typeof o.key === 'string' && o.key.length > 0
    && typeof o.label === 'string' && o.label.length > 0);
}

/** The served chapter markers of the full film: a finite start_s >= 0 and a non-empty text; junk → []. */
export function pbvMarkers(x: unknown): PbvMarker[] {
  if (!Array.isArray(x)) return [];
  return x.filter((m): m is PbvMarker => isObj(m) && typeof m.start_s === 'number' && Number.isFinite(m.start_s)
    && m.start_s >= 0 && typeof m.text === 'string' && m.text.length > 0);
}

/** A served row (chapter or full) with a string key; junk → null. */
function pbvRow<T extends { key: string }>(x: unknown): T | null {
  return isObj(x) && typeof x.key === 'string' && x.key.length > 0 ? (x as unknown as T) : null;
}

/** The served films that hold at least one PLAYABLE row (a chapter or the full film), in served order. Each film keeps
 *  its served rows (junk rows dropped; a row with no playable variant stays, as text with no ▶). A film with a
 *  non-string slug is dropped. Junk → []. */
export function pbvFilms(x: unknown): PbvFilm[] {
  if (!Array.isArray(x)) return [];
  const out: PbvFilm[] = [];
  for (const f of x) {
    if (!isObj(f) || typeof f.slug !== 'string' || !f.slug) continue;
    const chapters = (Array.isArray(f.chapters) ? f.chapters : []).map((c) => pbvRow<PbvChapter>(c))
      .filter((c): c is PbvChapter => c !== null);
    const full = pbvRow<PbvFull>(f.full);
    const playable = chapters.some((c) => pbvVariants(c.variants).length > 0)
      || (full !== null && pbvVariants(full.variants).length > 0);
    if (playable) out.push({ ...(f as unknown as PbvFilm), chapters, full });
  }
  return out;
}

/** The section-wide key of one row: `${slug}/${key}`. */
export function pbvRowKey(slug: unknown, key: unknown): string {
  return `${pbvText(slug)}/${pbvText(key)}`;
}

/** Open or closed: `playbook=1` open, `playbook=0` closed, anything else → the mount's default. */
export function pbvOpen(params: URLSearchParams, defaultOpen: boolean): boolean {
  const v = params.get(PBV_PARAM);
  if (v === '1') return true;
  if (v === '0') return false;
  return defaultOpen;
}

/** The next URL params when the section opens / closes: a COPY of `prev`; the param is deleted when the new state equals
 *  the mount's default, else `1` / `0`. Every other param (`tab`, `date`, `winners`, `reel`, `sub`) rides along. Pure. */
export function pbvToggleParams(prev: URLSearchParams, open: boolean, defaultOpen: boolean): URLSearchParams {
  const next = new URLSearchParams(prev);
  if (open === defaultOpen) next.delete(PBV_PARAM);
  else next.set(PBV_PARAM, open ? '1' : '0');
  return next;
}

// ── 📑 the VPA cheat sheet beside the videos (2026-11-29, vpasheet spec §3.4, WP-fe) ──────────────────────────────────
/* Ajay 2026-11-29, verbatim: "Also Can you create a cheat sheet off sell off and Buying and put the images on next to the
 * videos here? like I wanna see the candles adn volume here in the excamples. Same for Selling off too" · "So on thie
 * table I wanna see what the Candle is like and volume is like".
 * A film MAY carry `cheatsheet` (backend playbook_sheet.sheet_payload, served only when a complete build is listed): two
 * tables (selling, buying), one row per sign with a sketch picture and a real-example picture from the owner-only sheet
 * PNG route. Every word is served; these helpers only guard the shape and the picture srcs. Display only, UNMEASURED. */

/** The sheet picture route prefix (== backend constants.PLAYBOOK_SHEET_PATH up to {film} — contract-pinned). */
export const PBV_SHEET_PREFIX = `${PBV_PATH}/sheet/`;
/** `<film slug>/<file>.png` — the slug as PLAYBOOK_SLUG_RE, the file as PLAYBOOK_SHEET_FILE_RE; no query, no hash, no `..`. */
const SHEET_TAIL_RE = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}\/[a-z0-9][a-z0-9_]{0,99}\.png$/;

export type PbvSheetImage = { src: string; width?: number; height?: number; alt?: string };
/** The row's narrative (2026-11-29): served words only (backend playbook_sheet `story`, absent when not clean). */
export type PbvSheetStory = { sellers?: string; buyers?: string; read?: string; next?: string };
export type PbvSheetRow = {
  key: string; nn?: number; sign?: string; rule?: string; page?: string; rule_id?: string;
  sketch: PbvSheetImage; sketch_caption?: string | null; example?: PbvSheetImage | null; example_text?: string | null;
  no_example_text?: string | null; story?: PbvSheetStory | null;
};
export type PbvSheetTable = {
  key: string; side?: string; heading?: string; chapter_id?: string; chapter_key?: string | null;
  rows: PbvSheetRow[]; wide?: PbvSheetImage | null;
};
export type PbvSheet = {
  title?: string; note?: string; legend?: string; honesty?: string; columns?: PbvOption[];
  whole_text?: string; tables: PbvSheetTable[]; counts?: Record<string, number>;
};
/** What the lightbox shows: the tapped picture (API-prefixed src), its served alt and the row's words. */
export type PbvBox = { src: string; alt: string; caption: string };

/** A sheet picture's src: API + the served `src`, ONLY on the sheet route with a clean `<slug>/<file>.png` tail. Else ''. */
export function pbvSheetSrc(img: unknown): string {
  const src = isObj(img) ? img.src : undefined;
  if (typeof src !== 'string' || !src.startsWith(PBV_SHEET_PREFIX)) return '';
  if (!SHEET_TAIL_RE.test(src.slice(PBV_SHEET_PREFIX.length))) return '';
  return `${API}${src}`;
}

/** One served row: a string key AND a showable sketch. A bad example → example null AND its example_text dropped (never
 *  a caption without its picture). Junk → null. */
function pbvSheetRow(x: unknown): PbvSheetRow | null {
  if (!isObj(x) || typeof x.key !== 'string' || !x.key || !pbvSheetSrc(x.sketch)) return null;
  const row = x as unknown as PbvSheetRow;
  if (pbvSheetSrc(x.example)) return { ...row };
  return { ...row, example: null, example_text: null };
}

/** The served cheat sheet, junk-proof: each table needs a string key and at least one surviving row (served order kept);
 *  a wide picture with a bad src → null. Null when no table survives (or the input is not a sheet). */
export function pbvSheet(x: unknown): PbvSheet | null {
  if (!isObj(x) || !Array.isArray(x.tables)) return null;
  const tables: PbvSheetTable[] = [];
  for (const t of x.tables) {
    if (!isObj(t) || typeof t.key !== 'string' || !t.key) continue;
    const rows = (Array.isArray(t.rows) ? t.rows : []).map(pbvSheetRow).filter((r): r is PbvSheetRow => r !== null);
    if (!rows.length) continue;
    tables.push({ ...(t as unknown as PbvSheetTable), rows, wide: pbvSheetSrc(t.wide) ? (t.wide as PbvSheetImage) : null });
  }
  if (!tables.length) return null;
  return { ...(x as unknown as PbvSheet), columns: pbvOptions(x.columns), tables };
}

/** The table that sits beside a chapter's video: the one whose served chapter_key IS that chapter's row key. Else null. */
export function pbvSheetFor(sheet: PbvSheet | null, chapterKey: unknown): PbvSheetTable | null {
  if (!sheet || typeof chapterKey !== 'string' || !chapterKey) return null;
  return sheet.tables.find((t) => t.chapter_key === chapterKey) || null;
}

/** The tapped picture of a row for the lightbox, captioned `sign · rule · page — sketch caption | example line` (missing
 *  parts skipped). No showable picture of that kind → null. */
export function pbvSheetBox(row: PbvSheetRow, which: 'sketch' | 'example'): PbvBox | null {
  const img = which === 'sketch' ? row.sketch : row.example;
  const src = pbvSheetSrc(img);
  if (!src) return null;
  const head = [row.sign, row.rule, row.page].map(pbvText).filter((s) => s.length > 0).join(' · ');
  const tail = pbvText(which === 'sketch' ? row.sketch_caption : row.example_text);
  return { src, alt: pbvText(img?.alt), caption: [head, tail].filter((s) => s.length > 0).join(' — ') };
}

/** The side's whole-table picture for the lightbox (captioned with the served heading), or null. */
export function pbvSheetWhole(t: PbvSheetTable): PbvBox | null {
  const src = pbvSheetSrc(t.wide);
  if (!src) return null;
  return { src, alt: pbvText(t.wide?.alt), caption: pbvText(t.heading) };
}

// ── 📑 the row's story on the left (2026-11-29) ───────────────────────────────────────────────────────────────────────
/* Ajay 2026-11-29, verbatim: "Can you add some write up on the left here on what happening here with Sellers and Buyers?
 * Like a narrative?". The words are SERVED (research cheatsheet/stories.json → each row's sidecar → backend `story`); the
 * FE types only these four labels (contract-pinned). Display only, UNMEASURED. */
export type PbvStoryField = keyof PbvSheetStory;
export const PBV_STORY_LINES: ReadonlyArray<readonly [PbvStoryField, string]> = [
  ['sellers', '🔴 Sellers'], ['buyers', '🟢 Buyers'], ['read', '📖 What it means'], ['next', '👀 Watch next'],
];
export type PbvStoryLine = { key: PbvStoryField; label: string; text: string };

/** The row's story as labelled lines in the fixed order, one per served non-blank string field; junk / absent → []. */
export function pbvSheetStory(row: unknown): PbvStoryLine[] {
  const st = isObj(row) ? row.story : undefined;
  if (!isObj(st)) return [];
  const out: PbvStoryLine[] = [];
  for (const [key, label] of PBV_STORY_LINES) {
    const v = st[key];
    const text = typeof v === 'string' && v.trim() ? v : '';
    if (text) out.push({ key, label, text });
  }
  return out;
}
