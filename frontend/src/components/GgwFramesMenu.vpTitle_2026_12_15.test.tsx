/* 📊🅰️ GgwFramesMenu — the 📊 checkbox's optional hover `title` (2026-12-15, spec aplusvp rev 2 §3.3 / §4 WP fe-wire).
 * Ajay, verbatim: "Can I get volume profile in past A+ too please default on on all the charts".
 * `vprofile.title` given (the 🅰️ Past A+ board and its ⤢) → the label's hover is it; the label stays GGW_VPROFILE_WORDS.label.
 * NEGATIVE: `title` absent (the 👀 Watch) → GGW_VPROFILE_WORDS.title and the SAME markup as before (the 11-29 menu test
 * stays untouched). */
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { GGW_FRAMES_WORDS } from '../lib/ggwFrames';
import { GGW_VPROFILE_WORDS } from '../lib/ggwVProfile';
import { ggcVProfileTitle } from '../lib/gajjalaCardView';
import { GgwFramesMenu } from './GgwFramesMenu';

const OPTS = [{ tf: '1m', label: '1-min' }, { tf: '5m', label: '5-min' }, { tf: '15m', label: '15-min' }];
function mk(vprofile?: { on: boolean; onToggle: () => void; title?: string }, testid = 'ggc-frames') {
  const r = render(
    <GgwFramesMenu options={OPTS} on={['5m']} onToggle={vi.fn()} volAvg={false} onVolAvg={vi.fn()}
                   title={GGW_FRAMES_WORDS.boardTitle} testid={testid} {...(vprofile ? { vprofile } : {})} />,
  );
  fireEvent.click(screen.getByTestId(`${testid}-btn`));
  return r;
}
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('📊🅰️ GgwFramesMenu vprofile.title', () => {
  it('title given → the label\'s hover is it; the label text is the Watch\'s label; a click calls onToggle', () => {
    const onToggle = vi.fn();
    mk({ on: true, onToggle, title: ggcVProfileTitle() });
    const box = screen.getByTestId('ggc-frames-vprofile') as HTMLInputElement;
    expect(box.checked).toBe(true);
    const label = box.closest('label')!;
    expect(label.getAttribute('title')).toBe(ggcVProfileTitle());
    expect(label.textContent).toBe(GGW_VPROFILE_WORDS.label);
    fireEvent.click(box);
    expect(onToggle).toHaveBeenCalledTimes(1);
  });
  it('NEGATIVE title absent → GGW_VPROFILE_WORDS.title', () => {
    mk({ on: false, onToggle: vi.fn() }, 'ggw-frames');
    const label = (screen.getByTestId('ggw-frames-vprofile') as HTMLInputElement).closest('label')!;
    expect(label.getAttribute('title')).toBe(GGW_VPROFILE_WORDS.title);
  });
  it('NEGATIVE title absent → markup equals the title-given markup with only the hover swapped', () => {
    const absent = mk({ on: true, onToggle: vi.fn() }).container.innerHTML;
    cleanup();
    const given = mk({ on: true, onToggle: vi.fn(), title: 'X' }).container.innerHTML;
    expect(given.replace('title="X"', `title="${GGW_VPROFILE_WORDS.title}"`)).toBe(absent);
  });
  it('NEGATIVE no vprofile prop → no -vprofile input', () => {
    mk();
    expect(screen.queryByTestId('ggc-frames-vprofile')).toBeNull();
  });
});
