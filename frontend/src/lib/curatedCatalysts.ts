/* 📌 curatedCatalysts — dated, sourced catalyst CONTEXT for a ticker (2026-12-31).
 *
 * Ajay 2026-12-31: "Catalyst panel should show dated sourced company and sector catalysts separately, distinguish confirmed
 * event from proposal/rumor, no auto bullish override. ... Existing Pounce tool news coverage limited, missing news must not
 * mean no catalyst."
 *
 * A hand-curated, user-editable list. Every row was read at its source on `readOn`; nothing here is fetched or inferred.
 * DISPLAY ONLY: no score, gate, threshold, alert, scan, chip tone or order reads this file. A row never says "bullish" or
 * "bearish" — it says what happened, how firm it is, and where it was read. An absent row means "not on file", never "none".
 *
 * To add a row: read the primary source, copy its date and URL, pick the status by what the SOURCE says (signed / completed =
 * confirmed; letter of intent, request, plan = proposal; unattributed "reportedly" = rumor), set `readOn` to today. */

/** confirmed = the source states it happened or was signed · proposal = stated intent, not final · rumor = unattributed. */
export type CatalystStatus = 'confirmed' | 'proposal' | 'rumor';
export type CatalystScope = 'company' | 'sector';

export type CuratedCatalyst = {
  id: string;
  scope: CatalystScope;
  /** Uppercase tickers the row applies to. A sector row lists the names its source names. */
  tickers: string[];
  /** Sector rows only: the sector's plain name. */
  sector?: string;
  /** The event's day as the source dates it (YYYY-MM-DD). */
  date: string;
  status: CatalystStatus;
  title: string;
  /** Facts from the source, with its own conditions. No opinion words. */
  detail: string;
  source: { name: string; url: string; published: string };
  /** The day the source was read (YYYY-MM-DD). */
  readOn: string;
};

export const CATALYST_STATUS_LABEL: Record<CatalystStatus, string> = {
  confirmed: '✅ Confirmed event',
  proposal: '📝 Proposal · not final',
  rumor: '💬 Rumor · unconfirmed',
};

export const CATALYST_SCOPE_LABEL: Record<CatalystScope, string> = { company: 'Company', sector: 'Sector' };

/** The one empty wording. Never "no catalyst": our coverage is limited, so a blank is not evidence of absence. */
export const CATALYST_EMPTY_TEXT = 'no catalyst on file (coverage is limited)';

export const CATALYST_FOLD_NOTE =
  'Hand-curated from the sources linked on each row; the date read is printed. Display only: it moves no score, gate, chip '
  + 'tone or alert, and it is never a buy or sell read. News coverage here is limited, so a missing row does not mean there '
  + 'is no catalyst. Confirmed = the source says it happened or was signed. Proposal = stated intent, not final. Rumor = no '
  + 'named source.';

const CRML_VELTA = 'https://www.criticalmetalscorp.com/critical-metals-corp-announces-velta-titanium-acquisition-and-subsequently-executes-a-letter-of-intent-for-its-proposed-divestment-involving-us31-5-million-cash-and-purchaser-equity/';

export const CURATED_CATALYSTS: CuratedCatalyst[] = [
  {
    id: 'crml-velta-acquisition-2026-12-21', scope: 'company', tickers: ['CRML'], date: '2026-12-21', status: 'confirmed',
    title: 'Binding agreement to acquire Velta (titanium)',
    detail: 'Binding agreement signed; closing not yet reported. Consideration 7,785,000 CRML shares (6,228,000 at closing, '
      + '1,557,000 after a post-closing restructuring) plus a US$13 million pre-closing loan to Velta. Dilution term: an '
      + 'UNCAPPED number of make-whole shares if the 20-day VWAP is under $5.00 on the post-closing test date.',
    source: { name: 'Critical Metals Corp press release', url: CRML_VELTA, published: '2026-12-21' },
    readOn: '2026-12-31',
  },
  {
    id: 'crml-velta-divestment-loi-2026-12-21', scope: 'company', tickers: ['CRML'], date: '2026-12-21', status: 'proposal',
    title: 'Non-binding LOI to divest Velta',
    detail: 'Non-binding letter of intent with an unnamed private holding company: US$31.5 million gross cash plus a 33% '
      + 'interest in the purchaser. Subject to definitive agreements, due diligence, approvals, and the acquisition closing '
      + 'first.',
    source: { name: 'Critical Metals Corp press release', url: CRML_VELTA, published: '2026-12-21' },
    readOn: '2026-12-31',
  },
  {
    id: 'crml-tanbreez-pilot-plant-2026-12-04', scope: 'company', tickers: ['CRML'], date: '2026-12-04', status: 'confirmed',
    title: 'Tanbreez pilot plant mechanically complete; laboratory operational',
    detail: 'Mechanical construction and installation of the pilot plant completed; laboratory in Qaqortoq fully '
      + 'operational. Pre-production concentrate for offtake partners is a TARGET for Q1 2027, subject to commissioning '
      + 'approvals from the Government of Greenland.',
    source: {
      name: 'Critical Metals Corp press release',
      url: 'https://www.criticalmetalscorp.com/critical-metals-corp-nasdaq-crml-completes-mechanical-construction-and-installation-of-tanbreez-pilot-plant-and-brings-laboratory-into-full-operation-in-greenland/',
      published: '2026-12-04',
    },
    readOn: '2026-12-31',
  },
  {
    id: 'crml-tanbreez-100pct-2026-11-05', scope: 'company', tickers: ['CRML'], date: '2026-11-05', status: 'confirmed',
    title: 'Owns 100% of Tanbreez after the European Lithium merger',
    detail: 'Acquisition of European Lithium completed November 5, 2026; the company states it now owns 100% of the Tanbreez '
      + 'project (92.5% before the merger). 90,539,994 new shares were issued for the merger; 194,219,631 shares outstanding.',
    source: {
      name: 'Critical Metals Corp press release',
      url: 'https://www.criticalmetalscorp.com/critical-metals-corp-nasdaq-crml-delivers-2026-objectives-100-of-tanbreez-us264-5-million-in-cash-and-194-2-million-shares-outstanding-sets-2027-roadmap/',
      published: '2026-11-11',
    },
    readOn: '2026-12-31',
  },
  {
    id: 'ree-thailand-myanmar-mines-2026-12-29', scope: 'sector', sector: 'Rare earths',
    tickers: ['CRML', 'MP', 'USAR', 'UUUU'], date: '2026-12-29', status: 'proposal',
    title: 'Thailand asked Myanmar to suspend mines tied to river pollution',
    detail: 'Thailand handed Myanmar a report naming 33 mining sites and proposed suspending operations. No suspension was '
      + 'agreed and no shutdown is confirmed; the two sides discussed joint water testing.',
    source: {
      name: 'Reuters, carried by Kitco',
      url: 'https://www.kitco.com/news/off-the-wire/2026-12-29/thailand-hands-myanmar-report-33-sites-tied-river-pollution',
      published: '2026-12-29',
    },
    readOn: '2026-12-31',
  },
  {
    id: 'ree-china-export-curb-talk-2026-12-30', scope: 'sector', sector: 'Rare earths',
    tickers: ['CRML', 'MP', 'USAR', 'UUUU'], date: '2026-12-30', status: 'rumor',
    title: 'Talk of broader China rare-earth export curbs',
    detail: 'An unattributed "reportedly" in one article: Beijing is said to be weighing broader export restrictions. The '
      + 'same article says China has not announced such a move. No official restriction.',
    source: {
      name: 'Stocktwits news (no original source named)',
      url: 'https://stocktwits.com/news-articles/markets/equity/usar-mp-crml-uuuu-2026-losses-thailand-myanmar-mine-suspensions-china-export-curbs/cNdyAoYRaQb',
      published: '2026-12-30',
    },
    readOn: '2026-12-31',
  },
];

export type CatalystSet = { company: CuratedCatalyst[]; sector: CuratedCatalyst[] };

const newestFirst = (a: CuratedCatalyst, b: CuratedCatalyst) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0);

/** The rows on file for a ticker, company and sector apart, newest first. Unknown / empty symbol → two empty lists. */
export function catalystsFor(symbol: string | null | undefined, rows: CuratedCatalyst[] = CURATED_CATALYSTS): CatalystSet {
  const sym = typeof symbol === 'string' ? symbol.trim().toUpperCase() : '';
  const mine = sym ? rows.filter((r) => r.tickers.includes(sym)) : [];
  return {
    company: mine.filter((r) => r.scope === 'company').sort(newestFirst),
    sector: mine.filter((r) => r.scope === 'sector').sort(newestFirst),
  };
}

/** The header chip's words. Counts only, with how many are NOT confirmed: never a direction, never a tone. */
export function catalystChipText(set: CatalystSet): string {
  const n = set.company.length + set.sector.length;
  if (!n) return `📌 ${CATALYST_EMPTY_TEXT}`;
  const soft = [...set.company, ...set.sector].filter((r) => r.status !== 'confirmed').length;
  return `📌 Catalysts on file: ${set.company.length} company · ${set.sector.length} sector`
    + (soft ? ` · ${soft} not confirmed` : '');
}
