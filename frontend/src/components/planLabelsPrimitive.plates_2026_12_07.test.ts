/* ZoneChart's plan plates — a characterisation pin of the painter, written against the UNTOUCHED file and kept unchanged
 * after `drawPlanPlates` / `PLAN_PLATE_FONT` were pulled out of it (spec tvdefault rev 2 §3.5 (a), §4.2, [fixed: C2, C9]).
 *
 * Ajay 2026-12-07: "Can you default trading view on the top not the button on the chart itself the house button but on
 * the top. Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it"
 *
 * The TV-style chart's entry / trigger and stop tags now use this ONE painter; ZoneChart's pixels must not move. The op
 * list below is the exact canvas call sequence of the renderer for a fixed input — any change to the painter shows here. */
import { describe, expect, it, vi } from 'vitest';
import * as PL from './planLabelsPrimitive';
import { PlanLabelsPrimitive } from './planLabelsPrimitive';
import { layoutPlanLabels } from '../lib/labelLayout';
import type { PriceLineSpec } from '../lib/zoneChart';

type Op = [string, ...unknown[]];

/** The tvcPrimitives.test.ts recorder, plus what the plate painter calls (arc, arcTo, closePath, fill, globalAlpha) and
 *  the media coordinate space. measureText = 1 px per character, so plate widths are exact. */
function recorder(width = 400, height = 200) {
  const ops: Op[] = [];
  const ctx: any = {
    fillStyle: '', strokeStyle: '', lineWidth: 1, font: '', textBaseline: '', globalAlpha: 1,
    save: () => ops.push(['save']),
    restore: () => ops.push(['restore']),
    beginPath: () => ops.push(['beginPath']),
    closePath: () => ops.push(['closePath']),
    moveTo: (...a: number[]) => ops.push(['moveTo', ...a]),
    lineTo: (...a: number[]) => ops.push(['lineTo', ...a]),
    arc: (...a: number[]) => ops.push(['arc', ...a.slice(0, 3)]),
    arcTo: (...a: number[]) => ops.push(['arcTo', ...a]),
    stroke: () => ops.push(['stroke', ctx.strokeStyle, ctx.globalAlpha, ctx.lineWidth]),
    fill: () => ops.push(['fill', ctx.fillStyle, ctx.globalAlpha]),
    fillText: (t: string, ...a: number[]) => ops.push(['fillText', t, ...a, ctx.fillStyle, ctx.font, ctx.textBaseline]),
    measureText: (t: string) => ({ width: t.length }),
  };
  const use = vi.fn((cb: any) => cb({ context: ctx, mediaSize: { width, height } }));
  return { ops, ctx, target: { useMediaCoordinateSpace: use } as any, use };
}

const L = (kind: PriceLineSpec['kind'], price: number, title: string, color: string, priority: number): PriceLineSpec =>
  ({ kind, price, title, color, priority, dashed: false, bold: true });

/* Three plan lines; the stop and the buy are 2 px apart (a stub scale: price p → y = p), the target far away. */
const LINES: PriceLineSpec[] = [
  L('stop', 100, 'STOP $1.00', '#ef4444', 0),
  L('buy', 102, 'BUY $1.02', '#22c55e', 1),
  L('target', 40, 'TARGET $1.40', '#60a5fa', 2),
];

function attached(lines: PriceLineSpec[], toY: (p: number) => number | null = (p) => p) {
  const prim = new PlanLabelsPrimitive(lines);
  prim.attached({ series: { priceToCoordinate: toY }, chart: {}, requestUpdate: () => {} } as any);
  return prim;
}
const draw = (prim: PlanLabelsPrimitive, rec: ReturnType<typeof recorder>) => {
  for (const v of prim.paneViews()) v.renderer()!.draw(rec.target);
};

const FONT = '600 11px ui-monospace, SFMono-Regular, Menlo, monospace';
/* The pinned op list, recorded from the file BEFORE the extraction. */
const PINNED: Op[] = [
  ['save'],
  // TARGET $1.40 — on its own line (y 40), 12 chars + 2 × 6 pad = 24 wide, right edge at 400 − 6
  ['fill', '#60a5fa', 1],
  ['fillText', 'TARGET $1.40', 376, 40.5, '#0b1120', FONT, 'middle'],
  // STOP — displaced up (cluster of 100 / 102 → centres 91.5 / 110.5): elbow, dot, plate, text
  ['beginPath'], ['moveTo', 372, 91.5], ['lineTo', 365, 91.5], ['lineTo', 365, 100],
  ['stroke', '#ef4444', 0.85, 1],
  ['beginPath'], ['arc', 365, 100, 2], ['fill', '#ef4444', 1],
  ['fill', '#ef4444', 1],
  ['fillText', 'STOP $1.00', 378, 92, '#f8fafc', FONT, 'middle'],
  // BUY — displaced down
  ['beginPath'], ['moveTo', 373, 110.5], ['lineTo', 366, 110.5], ['lineTo', 366, 102],
  ['stroke', '#22c55e', 0.85, 1],
  ['beginPath'], ['arc', 366, 102, 2], ['fill', '#22c55e', 1],
  ['fill', '#22c55e', 1],
  ['fillText', 'BUY $1.02', 379, 111, '#f8fafc', FONT, 'middle'],
  ['restore'],
];
/* The roundRect path ops are kept in the recording but compared separately (they are long and mechanical). */
const PATH_OPS = new Set(['arcTo', 'closePath']);
const strip = (ops: Op[]) => {
  const out: Op[] = [];
  for (let i = 0; i < ops.length; i += 1) {
    const o = ops[i];
    if (PATH_OPS.has(o[0])) continue;
    // the beginPath + moveTo that open a roundRect are followed by arcTo — drop them with it
    if (o[0] === 'beginPath' && ops[i + 1]?.[0] === 'moveTo' && ops[i + 2]?.[0] === 'arcTo') { i += 1; continue; }
    out.push(o);
  }
  return out;
};

describe('PlanLabelsPrimitive — the plate painter, pinned', () => {
  it('three plan lines, two 2 px apart → the exact op list (plates, texts, the elbow + dot of each displaced plate)', () => {
    const rec = recorder();
    draw(attached(LINES), rec);
    expect(rec.use).toHaveBeenCalledTimes(1);
    expect(strip(rec.ops)).toEqual(PINNED);
    // each plate is a rounded rect: 4 arcTo + closePath, right-aligned 6 px from the edge, BOX_H tall
    const arcTos = rec.ops.filter((o) => o[0] === 'arcTo');
    expect(arcTos).toHaveLength(12);
    expect(rec.ops.filter((o) => o[0] === 'closePath')).toHaveLength(3);
    expect(arcTos[0]).toEqual(['arcTo', 394, 32, 394, 48, 3]);   // TARGET: left 370, top 32, w 24, h 16
  });

  it('NEGATIVE — a line the scale answers null for draws nothing (no plate, no text, no leader)', () => {
    const rec = recorder();
    draw(attached(LINES, (p) => (p === 40 ? null : p)), rec);
    expect(rec.ops.some((o) => o[0] === 'fillText' && o[1] === 'TARGET $1.40')).toBe(false);
    expect(rec.ops.filter((o) => o[0] === 'fillText')).toHaveLength(2);
    const all = recorder();
    draw(attached(LINES, () => null), all);
    expect(all.ops.filter((o) => o[0] !== 'save' && o[0] !== 'restore')).toEqual([]);
  });

  it('NEGATIVE — no series (never attached) → no canvas call at all', () => {
    const rec = recorder();
    draw(new PlanLabelsPrimitive(LINES), rec);
    expect(rec.use).not.toHaveBeenCalled();
    expect(rec.ops).toEqual([]);
  });

  /* Added after the extraction — never replacing the pins above. */
  it('drawPlanPlates(ctx, placed, W) called directly gives the same ops for the same placed labels', () => {
    const viaPrim = recorder();
    draw(attached(LINES), viaPrim);
    const direct = recorder();
    const placed = layoutPlanLabels(
      LINES.map((l) => ({ key: l.kind, text: l.title, color: l.color, y: l.price, priority: l.priority })), { height: 200 });
    direct.ctx.font = PL.PLAN_PLATE_FONT;
    direct.ctx.textBaseline = 'middle';
    PL.drawPlanPlates(direct.ctx, placed, 400);
    // the renderer wraps the painter in save / restore
    expect(['save', ...direct.ops.map((o) => o[0]), 'restore']).toEqual(viaPrim.ops.map((o) => o[0]));
    expect([['save'], ...direct.ops, ['restore']]).toEqual(viaPrim.ops);
  });

  it('PLAN_PLATE_FONT is the font the renderer sets', () => {
    const rec = recorder();
    draw(attached(LINES), rec);
    const texts = rec.ops.filter((o) => o[0] === 'fillText');
    expect(texts.length).toBeGreaterThan(0);
    for (const t of texts) expect(t[t.length - 2]).toBe(PL.PLAN_PLATE_FONT);
    expect(PL.PLAN_PLATE_FONT).toBe(FONT);
  });
});
