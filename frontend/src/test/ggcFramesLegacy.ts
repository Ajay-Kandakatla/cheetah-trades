/* 🚩 2026-11-28 (spec gg5m rev 2 §3.5, WP engine) — the one-line legacy seam for the 🚩 / 🧪 card BOARD tests written
 * before the cards' 5-min default (Ajay 2026-11-28: "I want 5 mins only charts here too like Watch.."). Legacy mode =
 * every served frame on the Mode B tiles and in the card ⤢, average-volume line on. The three card readers return the
 * lib's OWN "every served frame" token — no frame list is typed here, so a frame the server adds later is drawn, never
 * filtered; the own-frame rule adds nothing under it. The Watch's readers and the Watch's seam are untouched. A legacy
 * board test adds ONE line (the bare `vi.mock`, never an alias — an aliased call is not hoisted):
 *   vi.mock('../lib/ggwFrames', async (orig) => (await import('../test/ggcFramesLegacy')).ggcFramesLegacy(orig));
 * Never imported by non-test code; never a global setup. */
export async function ggcFramesLegacy(orig: () => Promise<unknown>) {
  const m = (await orig()) as Record<string, unknown>;
  const every = () => [m.GGW_FRAMES_EVERY as string];           // the lib's own token — no frame list typed here
  return { ...m, readGgcFrames: every, readGgcStretchFrames: every, readGgcVolAvg: () => true };
}
