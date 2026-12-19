/* NewStage2Line — the line under the SEPA filter bar while 🆕 New Stage 2 is
 * on (Ajay 2026-12-18: "I wanna see recent turned ones").
 *
 * The two rule numbers are in the VISIBLE text (served `stage_turn_rule`,
 * never typed here) — no `title` attribute, so nothing lives only in a hover.
 * `show N more` appears only when the widen would actually add rows. The
 * ℹ️ Rules pill is the NON-compact one: its panel drops to its own full-width
 * row inside this wrapping line, so it cannot run off a phone screen; it
 * renders nothing when the rules fetch fails — the numbers are in the text
 * regardless. Renders nothing while the page is still loading. */
import { RulesInfo } from './RulesInfo';
import {
  newStage2LineText, type NewStage2Counts, type NewStage2State, type StageTurnRule,
} from '../lib/stageTurn';

export function NewStage2Line({ state, counts, rule, onWiden }: {
  state: NewStage2State; counts: NewStage2Counts | null; rule: StageTurnRule | null; onWiden?: () => void;
}) {
  if (state === 'loading') return null;
  const showWiden = state === 'ok' && counts != null && counts.widenAdds > 0 && onWiden != null;
  return (
    <div
      className="mono"
      data-testid="new-stage2-line"
      style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.4rem', fontSize: '0.72rem', margin: '0.2rem 0 0.6rem' }}
    >
      <span data-testid="new-stage2-text" style={{ opacity: 0.75 }}>{newStage2LineText(state, counts, rule)}</span>
      {showWiden && (
        <button type="button" className="sepa-chip" data-testid="new-stage2-widen" onClick={() => onWiden!()}>
          show {counts!.widenAdds} more
        </button>
      )}
      <RulesInfo section="sepa_new_stage2" />
    </div>
  );
}

export default NewStage2Line;
