/* GoldenCrossBoardNote — the lines above the 📈 Golden Cross grid (2026-12-20).
 *
 * Ajay 2026-12-20: "Also can you give me a new page for Golden cross. Where
 * 50day MA crosses over 200 MA?" · "Show all, I pick" · "May be worth showing
 * MAC D to be over the zero line? to find the right uptrends?"
 * Ajay 2026-12-21: "In the golder cross just give am filter that says
 * reclaiming 200 MA" (spec gc_reclaim rev 2 §3.4).
 *
 * Top to bottom:
 *   1. the SERVED header (role="status" while warming; warming / error → this
 *      line only);
 *   2. the three controls — "MACD above zero" checkbox, "Reclaiming 200 MA"
 *      checkbox and the min-angle slider — whose labels are served, each drawn
 *      only when its label is; they sit in the house `.cm-controls` row
 *      (flex-wrap + gap, styles.css), so they never abut;
 *   3. the count line, ONLY while a filter is on (then always, even at 0
 *      hidden). The reclaim clauses appear only while its box is ticked.
 *      With all off nothing is hidden and the controls already show
 *      the state, so no line. `{total}` is the DRAWN tile count and the served
 *      words say "drawn", never the header's "listed";
 *   4. the ⓘ fold, closed, one served line per paragraph.
 *
 * This file types NO word and NO method number: every sentence, label and
 * template is served (golden_cross_tab.py); it fills `{hidden}` / `{total}` /
 * `{deg}` and nothing else. Absent or malformed block → renders nothing.
 */
import {
  GC_ANGLE_MAX, GC_ANGLE_MIN, fillGc, parseGcAngle,
  type CmGoldenCrossBoard, type GcPartition,
} from '../lib/goldenCross';

type Part = Pick<GcPartition<unknown>,
  'total' | 'hidden' | 'hiddenMacd' | 'hiddenReclaim' | 'hiddenAngle' | 'macdUnknown' | 'reclaimUnknown' | 'angleUnknown'>;

type Props = {
  board: CmGoldenCrossBoard | null | undefined;
  macdOnly: boolean;
  onMacdOnly: (v: boolean) => void;
  reclaimOnly: boolean;
  onReclaimOnly: (v: boolean) => void;
  minAngle: number;
  onMinAngle: (n: number) => void;
  onShowAll: () => void;
  part: Part | null;
};

const text = (v: unknown): string | null =>
  typeof v === 'string' && v.trim().length > 0 ? v : null;

const obj = (v: unknown): Record<string, unknown> | null =>
  v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : null;

export default function GoldenCrossBoardNote({
  board, macdOnly, onMacdOnly, reclaimOnly, onReclaimOnly, minAngle, onMinAngle, onShowAll, part,
}: Props) {
  const b = obj(board);
  if (!b) return null;
  const header = text(b.header);
  if (!header) return null;
  const state = b.state === 'warming' ? 'warming' : b.state === 'error' ? 'error' : 'ready';

  const headerLine = (
    <p className="cm-note" data-testid="cm-gc-header"
       role={state === 'warming' ? 'status' : undefined}>{header}</p>
  );
  if (state !== 'ready') {
    return <div data-testid="cm-gc-board" data-state={state}>{headerLine}</div>;
  }

  const macd = obj(b.macd) || {};
  const reclaim = obj(b.reclaim) || {};
  const angle = obj(b.angle) || {};
  const macdLabel = text(macd.label);
  const macdHidden = text(macd.hidden_text);
  const macdUnknownText = text(macd.unknown_text);
  const reclaimLabel = text(reclaim.label);
  const reclaimHidden = text(reclaim.hidden_text);
  const reclaimUnknownText = text(reclaim.unknown_text);
  const angleLabel = text(angle.label);
  const angleHiddenFmt = text(angle.hidden_fmt);
  const angleUnknownText = text(angle.unknown_text);
  const angleAll = text(angle.all_text);
  const hiddenFmt = text(b.hidden_fmt);
  const showAllText = text(b.show_all_text);
  const info = Array.isArray(b.info) ? b.info.filter((l): l is string => !!text(l)) : [];

  const angleOn = minAngle > 0;
  const filtering = macdOnly || reclaimOnly || angleOn;
  const sep = ' · ';

  const countParts: string[] = [];
  if (part && hiddenFmt) countParts.push(fillGc(hiddenFmt, { hidden: part.hidden, total: part.total }));
  if (part && macdOnly && macdHidden) countParts.push(`${part.hiddenMacd} ${macdHidden}`);
  if (part && reclaimOnly && reclaimHidden) countParts.push(`${part.hiddenReclaim} ${reclaimHidden}`);
  if (part && angleOn && angleHiddenFmt) countParts.push(`${part.hiddenAngle} ${fillGc(angleHiddenFmt, { deg: minAngle })}`);
  const tailParts: string[] = [];
  if (part && part.macdUnknown > 0 && macdUnknownText) tailParts.push(`${part.macdUnknown} ${macdUnknownText}`);
  if (part && reclaimOnly && part.reclaimUnknown > 0 && reclaimUnknownText) tailParts.push(`${part.reclaimUnknown} ${reclaimUnknownText}`);
  if (part && angleOn && part.angleUnknown > 0 && angleUnknownText) tailParts.push(`${part.angleUnknown} ${angleUnknownText}`);

  return (
    <div data-testid="cm-gc-board" data-state={state}>
      {headerLine}
      {macdLabel || reclaimLabel || angleLabel ? (
        <div className="cm-controls" data-testid="cm-gc-controls">
          {macdLabel ? (
            <label className="en-toggle">
              <input type="checkbox" data-testid="cm-gc-macd" checked={macdOnly}
                     onChange={(e) => onMacdOnly(e.target.checked)} />
              {macdLabel}
            </label>
          ) : null}
          {reclaimLabel ? (
            <label className="en-toggle">
              <input type="checkbox" data-testid="cm-gc-reclaim" checked={reclaimOnly}
                     onChange={(e) => onReclaimOnly(e.target.checked)} />
              {reclaimLabel}
            </label>
          ) : null}
          {angleLabel ? (
            <label>
              {angleLabel}{' '}
              <input type="range" data-testid="cm-gc-angle" min={GC_ANGLE_MIN} max={GC_ANGLE_MAX} step={1}
                     value={minAngle} style={{ verticalAlign: 'middle' }}
                     onChange={(e) => onMinAngle(parseGcAngle(e.target.value))} />{' '}
              <output data-testid="cm-gc-angle-value">{angleOn ? `${minAngle}°` : (angleAll ?? '')}</output>
            </label>
          ) : null}
        </div>
      ) : null}
      {filtering && part ? (
        <div className="cm-hidden-count" data-testid="cm-gc-hidden">
          {countParts.join(sep)}
          {showAllText ? (
            <>
              {countParts.length ? sep : ''}
              <button type="button" className="cm-hidden-count-btn" data-testid="cm-gc-show-all"
                      onClick={onShowAll}>{showAllText}</button>
            </>
          ) : null}
          {tailParts.length ? `${sep}${tailParts.join(sep)}` : ''}
        </div>
      ) : null}
      {info.length ? (
        <details data-testid="cm-gc-info">
          <summary>ⓘ</summary>
          {info.map((line, i) => <p key={i} className="cm-note">{line}</p>)}
        </details>
      ) : null}
    </div>
  );
}

export { GoldenCrossBoardNote };
