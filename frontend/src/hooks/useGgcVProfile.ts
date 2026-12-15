/* useGgcVProfile — 📊🅰️ the cards' OWN volume-profile tick (2026-12-15, spec aplusvp rev 2 §3.3, WP fe-wire). Ajay,
 * verbatim: "Can I get volume profile in past A+ too please default on on all the charts". useGgwVProfile's shape on the
 * cards' own key (lib/gajjalaCardView GGC_VPROFILE_KEY, default ON) — never the 👀 Watch's key, so a Watch tick stored
 * off never blanks the 🅰️ page [C4]. Display only. */
import { useCallback, useState } from 'react';
import { readGgcVProfile, saveGgcVProfile } from '../lib/gajjalaCardView';

/** The 📊 toggle: starts at readGgcVProfile(); a toggle stores the new choice (this browser only). */
export function useGgcVProfile(): { on: boolean; toggle: () => void } {
  const [on, setOn] = useState<boolean>(() => readGgcVProfile());
  const toggle = useCallback(() => {
    setOn((o) => {
      const next = !o;
      saveGgcVProfile(next);
      return next;
    });
  }, []);
  return { on, toggle };
}
