/* 📊 GgwVpRefreshFoot — the "📊 Volume profile" button at the BOTTOM of every 👀 Watch card (2026-12-01, spec vpbtn
 * §3.8, WP fe). Ajay 2026-12-01: "The new build you are doing can you make it on demand to re calculate for newly added
 * Stock from Zeonddo live.. So I can refresh it if the volume profile is stale like the rules button give me a volume
 * profile button. at the bottom".
 *
 * One line: the button (the 📊 toggle's own label), the profile's DATA END `MM-DD HH:MM` (C6 — the block's `to_et`, not
 * the tap time; ⚠️ on a served stale block; hover = the served title) and at most ONE message line (a served sentence,
 * or the FE's request-failed chrome). A note / failure prints only while the block it was made against is the one drawn.
 * One tap = ONE POST (hooks/useGgwVProfile.useGgwVpRefresh). Nothing else on the face (STANDING declutter).
 * Display only, 🔴 outside Gajjala's playbook, UNMEASURED. */
import { GGW_VP_REFRESH, GGW_VPROFILE_WORDS, ggwVpEndText, ggwVpRefreshTitle, type GgwVProfile } from '../lib/ggwVProfile';
import type { GgwVpRefreshState } from '../hooks/useGgwVProfile';
import '../styles/ggwVpRefresh.css';

export function GgwVpRefreshFoot({ sym, prof, state, onRefresh }: {
  sym: string; prof: GgwVProfile | null; state: GgwVpRefreshState | null;
  onRefresh: (sym: string, asOf: string | null) => void;
}) {
  const busy = state?.phase === 'busy';
  const title = ggwVpRefreshTitle(sym);
  const asOf = prof?.to_et ?? null;
  const msg = state && state.phase !== 'busy' && state.asOf === asOf ? state : null;
  return (
    <div className="ggw-vp-foot" data-testid={`ggw-vp-foot-${sym}`}>
      <button type="button" className="ggw-btn ggw-vp-btn" data-testid={`ggw-vp-btn-${sym}`} title={title}
              aria-label={title} aria-busy={busy || undefined} disabled={busy} onClick={() => onRefresh(sym, asOf)}>
        {busy ? GGW_VP_REFRESH.busy : GGW_VPROFILE_WORDS.label}
      </button>
      <span className={`ggw-vp-asof${prof?.stale ? ' ggw-warn' : ''}`} data-testid={`ggw-vp-asof-${sym}`}
            title={prof?.title || undefined}>
        {prof ? `${prof.stale ? '⚠️ ' : ''}${ggwVpEndText(prof)}` : GGW_VP_REFRESH.none}
      </span>
      {msg ? (
        <span className={`ggw-line ggw-vp-msg${msg.phase === 'failed' ? ' ggw-warn' : ''}`} data-testid={`ggw-vp-msg-${sym}`}
              title={msg.text}>
          {msg.text}
        </span>
      ) : null}
    </div>
  );
}
