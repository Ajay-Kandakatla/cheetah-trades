/* What an ATR9 / ADR9 line shows on the page (its one or two rows, without the ⓘ) and what its closed fold holds (2026-12-30). */
export const drFace = (el: Element): string[] => [...el.querySelectorAll('.dr-row')]
  .map((r) => [...r.querySelectorAll('.dr-part')].map((p) => p.textContent).join(''));
export const drFold = (el: Element): string[] => [...el.querySelectorAll('.dr-fold p:not(.dr-also)')].map((p) => p.textContent ?? '');
/** The hand table's values and ratios (test/fixtures/daily_range.json `ok`, high 13.10, low 12.60). */
export const DR_VALUES = 'ATR9 $0.772 · ADR9 $0.644 (5.70% of prior close)';
export const DR_RATIOS = 'today DTR/ATR9 0.91× · range/ADR9 0.78×';
export const DR_TAIL = '9 sessions (daily), last session 12-16';
const IS = /^(ATR9: |ADR9: |DTR\/ATR9 \d+\.\d\d× = |Range\/ADR9 \d+\.\d\d× = )/;
/** Everything it says, rows first, without the fold's fixed "what is this number" sentences. Switched off → its button. */
export const drText = (el: Element): string => {
  const face = drFace(el);
  return face.length ? [...face, ...drFold(el).filter((t) => !IS.test(t))].join(' | ') : el.textContent ?? '';
};
export const drOk = (clock: string, ratios = DR_RATIOS): string => `${DR_VALUES} | ${ratios} | ${DR_TAIL} | Range read ${clock}`;
export const DR_NOT_READ = `${DR_VALUES} | ${DR_TAIL} | today's range is not read on this chart`;
export const DR_NO_RANGE = `${DR_VALUES} | no range yet today | ${DR_TAIL}`;
export const DR_DOWN = 'No ATR9/ADR9: daily bars not read | ATR9/ADR9 unavailable: daily bars could not be read';
