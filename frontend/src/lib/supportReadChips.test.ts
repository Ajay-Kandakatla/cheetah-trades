/* The two read chips of the supply head (2026-12-31): served words + the frame they were read on. */
import { describe, expect, it } from 'vitest';
import { entryChipText, frameWords, trendChipText } from './supportReadChips';

const daily = { timeframe_bar_label: 'daily', timeframe_label: 'The big picture' };

describe('trendChipText', () => {
  it('names the timeframe beside the served label', () => {
    expect(trendChipText({ ...daily, trend_read: { direction: 'bearish', label: 'leaning bearish' } })).toBe('▼ Daily trend: leaning bearish');
    expect(trendChipText({ timeframe_bar_label: '15-minute', trend_read: { direction: 'bullish', label: 'bullish' } })).toBe('▲ 15-minute trend: bullish');
  });

  it('NEGATIVE: unknown direction, missing label or no read prints nothing', () => {
    expect(trendChipText({ ...daily, trend_read: { direction: 'unknown', label: 'unknown' } })).toBe('');
    expect(trendChipText({ ...daily, trend_read: { direction: 'bearish' } })).toBe('');
    expect(trendChipText({ ...daily, trend_read: null })).toBe('');
    expect(trendChipText(null)).toBe('');
  });

  it('NEGATIVE: with no served bar size it falls back to the frame name, never a guessed timeframe', () => {
    expect(trendChipText({ timeframe_label: 'The big picture', trend_read: { direction: 'bearish', label: 'bearish' } })).toBe('▼ The big picture trend: bearish');
    expect(frameWords({})).toBe('this frame');
  });
});

describe('entryChipText', () => {
  it('prints the served verdict, its frame and the mood score', () => {
    expect(entryChipText({ ...daily, signal: { action: 'WAIT' }, mood: { score: -15.4, label: 'leaning bearish' } }))
      .toBe('Entry verdict (daily bars): ⏸ WAIT · mood -15.4');
    expect(entryChipText({ ...daily, signal: { action: 'BUY' }, mood: null })).toBe('Entry verdict (daily bars): 🟢 BUY');
  });

  it('NEGATIVE: no signal and no mood prints nothing; a missing action reads WAIT, never BUY', () => {
    expect(entryChipText({ ...daily })).toBe('');
    expect(entryChipText(undefined)).toBe('');
    expect(entryChipText({ ...daily, signal: {}, mood: { score: 30 } })).toBe('Entry verdict (daily bars): ⏸ WAIT · mood 30');
    expect(entryChipText({ ...daily, mood: { score: Number.NaN } })).toBe('Entry verdict (daily bars): ⏸ WAIT');
  });
});
