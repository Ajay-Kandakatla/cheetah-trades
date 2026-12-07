// ⇄ 2026-12-07 — Ajay: "Text is overlapping in few places like this". A TV-style chart in a 🚩 card must keep the house
// frame's floor (--ggc-frame-min) so a row of TV cards never collapses the chart onto the card's words.
import { beforeAll, describe, expect, it } from 'vitest';

let css = '';
let fitBlock = '';
beforeAll(async () => {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  css = fs.readFileSync(`${root}/src/styles/gajjala.css`, 'utf8');
  fitBlock = css.slice(css.indexOf('.ggw-grid.ggw-grid--fit.gg-cardgrid'), css.indexOf('/* 🚫 2026-11-25'));
});

describe('⇄ TV chart floor in the 🚩 card grid', () => {
  it('the TV chart area (stage) carries the house frame floor; the host grows to toolbar + readout + stage', () => {
    expect(fitBlock).toMatch(/\.gg-cardgrid\.ggw-grid--fit \.tvc-host \.tvc-stage \{[^}]*min-height: var\(--ggc-frame-min\)/);
    expect(fitBlock).toMatch(/\.gg-cardgrid\.ggw-grid--fit \.tvc-wrap > \.tvc-host \{[^}]*min-height: min-content/);
  });
  it('the TV charts box grows to its content, never flex-basis 0 with no floor', () => {
    expect(fitBlock).toMatch(/\.gg-cardgrid\.ggw-grid--fit \.ggw-charts\.tvc-wrap \{[^}]*flex: 1 1 auto;[^}]*min-height: min-content/);
  });
  it('NEGATIVE: the floor sits inside the desktop fit block, not loose (phone keeps the fixed --tvc-h height)', () => {
    const loose = css.replace(fitBlock, '');
    expect(loose).not.toMatch(/\.gg-cardgrid\.ggw-grid--fit \.tvc-wrap > \.tvc-host/);
  });
});
