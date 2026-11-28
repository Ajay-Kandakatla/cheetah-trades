/* GgwFramesMenu `extra` — 🚩 the card ⤢ (2026-11-28, spec gg5m rev 2 §3.4, WP engine §4). Ajay 2026-11-28: "Make the same
 * checkboxs in expand for other times but default view should be exact same as Watch list pretty much in all Gajjalas".
 * NEGATIVES: `extra` absent / empty / all-ticked → the HTML (closed AND open) is today's exactly (goldens captured from
 * the menu before this build), no `data-extra` anywhere; a click on an extra box never toggles; an `extra` tf that is
 * not an option is ignored. */
import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { GGC_FRAMES_WORDS, GGW_FRAMES_WORDS, ggwVolAvgTitle } from '../lib/ggwFrames';
import { GgwFramesMenu } from './GgwFramesMenu';

const OPTS = [{ tf: '1m', label: '1-min' }, { tf: '5m', label: '5-min' }, { tf: '15m', label: '15-min' }];
const T = GGW_FRAMES_WORDS.stretchTitle;

/* Today's DOM, captured from the unedited menu (testid ggc-sframes, stretchTitle, volAvg off). */
const head = (open: boolean, text: string) =>
  `<span class="ggw-frames" data-testid="ggc-sframes"><button type="button" class="ggw-btn ggw-frames-btn" aria-haspopup="true" aria-expanded="${open}" title="${T}" data-testid="ggc-sframes-btn">${text}</button>`;
const vol = () =>
  `<label class="ggw-frames-item ggw-frames-item--vol" title="${ggwVolAvgTitle()}"><input type="checkbox" data-testid="ggc-sframes-volavg">${GGW_FRAMES_WORDS.volAvg}</label>`;
const GOLD: Record<string, { closed: string; open: string }> = {
  '5m': {
    closed: `${head(false, '5-min ▾')}</span>`,
    open: `${head(true, '5-min ▾')}<span class="ggw-frames-menu" role="group" aria-label="${T}" data-testid="ggc-sframes-menu">`
      + `<label class="ggw-frames-item"><input type="checkbox" data-testid="ggc-sframes-1m">1-min</label>`
      + `<label class="ggw-frames-item"><input type="checkbox" disabled="" title="${GGW_FRAMES_WORDS.lastOn}" data-testid="ggc-sframes-5m" checked="">5-min</label>`
      + `<label class="ggw-frames-item"><input type="checkbox" data-testid="ggc-sframes-15m">15-min</label>`
      + `${vol()}</span></span>`,
  },
  '5m,1m': {
    closed: `${head(false, '1-min · 5-min ▾')}</span>`,
    open: `${head(true, '1-min · 5-min ▾')}<span class="ggw-frames-menu" role="group" aria-label="${T}" data-testid="ggc-sframes-menu">`
      + `<label class="ggw-frames-item"><input type="checkbox" data-testid="ggc-sframes-1m" checked="">1-min</label>`
      + `<label class="ggw-frames-item"><input type="checkbox" data-testid="ggc-sframes-5m" checked="">5-min</label>`
      + `<label class="ggw-frames-item"><input type="checkbox" data-testid="ggc-sframes-15m">15-min</label>`
      + `${vol()}</span></span>`,
  },
};

function mk(over: Partial<Parameters<typeof GgwFramesMenu>[0]> = {}) {
  const onToggle = vi.fn();
  const onVolAvg = vi.fn();
  const r = render(
    <GgwFramesMenu options={OPTS} on={['5m']} onToggle={onToggle} volAvg={false} onVolAvg={onVolAvg}
                   title={T} testid="ggc-sframes" {...over} />,
  );
  return { ...r, onToggle, onVolAvg };
}
const btn = () => screen.getByTestId('ggc-sframes-btn');
const box = (tf: string) => screen.getByTestId(`ggc-sframes-${tf}`) as HTMLInputElement;

describe('GgwFramesMenu extra — identity (today\'s DOM)', () => {
  afterEach(() => { vi.restoreAllMocks(); });
  const CASES: Array<[string, string[], Parameters<typeof GgwFramesMenu>[0]['extra']]> = [
    ['absent, 5m', ['5m'], undefined],
    ['absent, 5m+1m', ['5m', '1m'], undefined],
    ['empty tfs, 5m', ['5m'], { tfs: [], title: GGC_FRAMES_WORDS.ownOn }],
    ['empty tfs, 5m+1m', ['5m', '1m'], { tfs: [], title: GGC_FRAMES_WORDS.everyOn }],
    ['all already ticked, 5m', ['5m'], { tfs: ['5m'], title: GGC_FRAMES_WORDS.ownOn }],
    ['all already ticked, 5m+1m', ['5m', '1m'], { tfs: ['1m', '5m'], title: GGC_FRAMES_WORDS.everyOn }],
    ['only unserved tfs, 5m', ['5m'], { tfs: ['30m', '*'], title: GGC_FRAMES_WORDS.ownOn }],
  ];
  it.each(CASES)('NEGATIVE: %s → closed AND open HTML identical to today\'s, no data-extra', (_n, on, extra) => {
    const { container } = mk({ on, extra });
    const gold = GOLD[on.join(',')];
    expect(container.innerHTML).toBe(gold.closed);
    fireEvent.click(btn());
    expect(container.innerHTML).toBe(gold.open);
    expect(container.querySelector('[data-extra]')).toBeNull();
  });
});

describe('GgwFramesMenu extra — a frame drawn beyond the choice', () => {
  afterEach(() => { vi.restoreAllMocks(); });

  it('on 5m, extra 15m → "5-min · 15-min ▾"; 15-min ticked + disabled + its hover + data-extra; 5-min lone; 1-min free', () => {
    mk({ extra: { tfs: ['15m'], title: GGC_FRAMES_WORDS.ownOn } });
    expect(btn().textContent).toBe('5-min · 15-min ▾');
    fireEvent.click(btn());
    expect(box('15m').checked).toBe(true);
    expect(box('15m').disabled).toBe(true);
    expect(box('15m')).toHaveAttribute('title', GGC_FRAMES_WORDS.ownOn);
    expect(box('15m')).toHaveAttribute('data-extra', '1');
    expect(box('5m').checked).toBe(true);
    expect(box('5m').disabled).toBe(true);
    expect(box('5m')).toHaveAttribute('title', GGW_FRAMES_WORDS.lastOn);
    expect(box('5m')).not.toHaveAttribute('data-extra');
    expect(box('1m').checked).toBe(false);
    expect(box('1m').disabled).toBe(false);
    expect(box('1m')).not.toHaveAttribute('title');
    expect(box('1m')).not.toHaveAttribute('data-extra');
  });

  it('NEGATIVE: a click on the extra box calls onToggle 0 times; the free box still toggles', () => {
    const { onToggle } = mk({ extra: { tfs: ['15m'], title: GGC_FRAMES_WORDS.ownOn } });
    fireEvent.click(btn());
    fireEvent.click(box('15m'));
    fireEvent.click(box('5m'));
    expect(onToggle).toHaveBeenCalledTimes(0);
    fireEvent.click(box('1m'));
    expect(onToggle).toHaveBeenCalledTimes(1);
    expect(onToggle).toHaveBeenCalledWith('1m');
  });

  it('NEGATIVE: an extra tf that is not an option is ignored', () => {
    mk({ extra: { tfs: ['30m', '15m'], title: GGC_FRAMES_WORDS.ownOn } });
    expect(btn().textContent).toBe('5-min · 15-min ▾');
    fireEvent.click(btn());
    expect(screen.queryByTestId('ggc-sframes-30m')).toBeNull();
    expect(document.querySelectorAll('[data-extra]')).toHaveLength(1);
  });

  it('on 5m+1m, extra 15m → 5-min and 1-min enabled (not lone), 15-min disabled', () => {
    mk({ on: ['5m', '1m'], extra: { tfs: ['15m'], title: GGC_FRAMES_WORDS.everyOn } });
    expect(btn().textContent).toBe('1-min · 5-min · 15-min ▾');
    fireEvent.click(btn());
    expect(box('5m').disabled).toBe(false);
    expect(box('1m').disabled).toBe(false);
    expect(box('15m').disabled).toBe(true);
    expect(box('15m')).toHaveAttribute('title', GGC_FRAMES_WORDS.everyOn);
  });

  it('every-frame case: on 5m, extra 15m + 1m → all three ticked, the two extras disabled with the every hover', () => {
    mk({ extra: { tfs: ['15m', '1m'], title: GGC_FRAMES_WORDS.everyOn } });
    expect(btn().textContent).toBe('1-min · 5-min · 15-min ▾');
    fireEvent.click(btn());
    for (const tf of ['1m', '5m', '15m']) expect(box(tf).checked).toBe(true);
    for (const tf of ['1m', '15m']) {
      expect(box(tf).disabled).toBe(true);
      expect(box(tf)).toHaveAttribute('title', GGC_FRAMES_WORDS.everyOn);
    }
    expect(document.querySelectorAll('[data-extra="1"]')).toHaveLength(2);
  });

  /* 11-28 D1: the card's OWN frame (`tick`) — clickable, a click ticks it INTO the choice, never an untick */
  it('tick: on 5m, extra 15m with tick → 15-min ticked, ENABLED, its hover + data-extra; a click → onToggle("15m") once', () => {
    const { onToggle } = mk({ extra: { tfs: ['15m'], title: GGC_FRAMES_WORDS.ownOn, tick: true } });
    expect(btn().textContent).toBe('5-min · 15-min ▾');
    fireEvent.click(btn());
    expect(box('15m').checked).toBe(true);
    expect(box('15m').disabled).toBe(false);
    expect(box('15m')).toHaveAttribute('title', GGC_FRAMES_WORDS.ownOn);
    expect(box('15m')).toHaveAttribute('data-extra', '1');
    fireEvent.click(box('15m'));
    expect(onToggle).toHaveBeenCalledTimes(1);
    expect(onToggle).toHaveBeenCalledWith('15m');
  });

  it('NEGATIVE tick: the lone choice box stays disabled and calls nothing; tick: false behaves as absent (disabled, 0 calls)', () => {
    const a = mk({ extra: { tfs: ['15m'], title: GGC_FRAMES_WORDS.ownOn, tick: true } });
    fireEvent.click(btn());
    expect(box('5m').disabled).toBe(true);
    fireEvent.click(box('5m'));
    expect(a.onToggle).toHaveBeenCalledTimes(0);
    a.unmount();
    const b = mk({ extra: { tfs: ['15m'], title: GGC_FRAMES_WORDS.everyOn, tick: false } });
    fireEvent.click(btn());
    expect(box('15m').disabled).toBe(true);
    fireEvent.click(box('15m'));
    expect(b.onToggle).toHaveBeenCalledTimes(0);
  });

  it('NEGATIVE tick: a tick tf already in the choice is not an extra → never an untick path through it', () => {
    const { onToggle } = mk({ on: ['5m', '15m'], extra: { tfs: ['15m'], title: GGC_FRAMES_WORDS.ownOn, tick: true } });
    fireEvent.click(btn());
    expect(box('15m')).not.toHaveAttribute('data-extra');
    expect(document.querySelectorAll('[data-extra]')).toHaveLength(0);
    /* an ordinary box: the click is the Watch's own toggle */
    fireEvent.click(box('15m'));
    expect(onToggle).toHaveBeenCalledWith('15m');
  });
});
