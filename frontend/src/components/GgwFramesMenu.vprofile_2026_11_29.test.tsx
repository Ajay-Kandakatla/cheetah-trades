/* 📊 GgwFramesMenu — the opt-in "📊 Volume profile" checkbox (2026-11-29, spec vprofile rev 2 §3.5 / §4 WP fe).
 * Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day
 * market open to current please? Like the one on Trading view".
 * NEGATIVE: absent prop (the 🚩 cards, GgCardView) → no `-vprofile` input and the menu markup equals today's (the
 * present-prop markup minus its one new label, byte for byte). Present → the box reflects `on`, a click calls `onToggle`,
 * the label / hover are GGW_VPROFILE_WORDS. */
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { GGW_FRAMES_WORDS } from '../lib/ggwFrames';
import { GGW_VPROFILE_WORDS } from '../lib/ggwVProfile';
import { GgwFramesMenu } from './GgwFramesMenu';

const OPTS = [{ tf: '1m', label: '1-min' }, { tf: '5m', label: '5-min' }, { tf: '15m', label: '15-min' }];
function mk(vprofile?: { on: boolean; onToggle: () => void }, testid = 'ggw-frames') {
  const onToggle = vi.fn();
  const onVolAvg = vi.fn();
  const r = render(
    <GgwFramesMenu options={OPTS} on={['5m']} onToggle={onToggle} volAvg={false} onVolAvg={onVolAvg}
                   title={GGW_FRAMES_WORDS.boardTitle} testid={testid} {...(vprofile ? { vprofile } : {})} />,
  );
  fireEvent.click(screen.getByTestId(`${testid}-btn`));
  return { ...r, onToggle, onVolAvg };
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('📊 GgwFramesMenu vprofile', () => {
  it('NEGATIVE absent prop → no -vprofile input; the markup equals the present-prop markup minus its one new label', () => {
    const absent = mk();
    expect(screen.queryByTestId('ggw-frames-vprofile')).toBeNull();
    const labels = Array.from(absent.container.querySelectorAll('label')).map((l) => l.textContent);
    expect(labels).toEqual(['1-min', '5-min', '15-min', GGW_FRAMES_WORDS.volAvg]);
    const before = absent.container.innerHTML;
    cleanup();
    const present = mk({ on: true, onToggle: vi.fn() });
    const vp = present.container.querySelector('.ggw-frames-item--vp')!;
    expect(vp).not.toBeNull();
    vp.remove();
    expect(present.container.innerHTML).toBe(before);
  });
  it('present → the box reflects on, a click calls onToggle, label / hover are GGW_VPROFILE_WORDS; it is the LAST item', () => {
    const onToggle = vi.fn();
    const { container } = mk({ on: true, onToggle });
    const box = screen.getByTestId('ggw-frames-vprofile') as HTMLInputElement;
    expect(box.checked).toBe(true);
    expect(box.type).toBe('checkbox');
    const label = box.closest('label')!;
    expect(label.textContent).toBe(GGW_VPROFILE_WORDS.label);
    expect(label.getAttribute('title')).toBe(GGW_VPROFILE_WORDS.title);
    const items = Array.from(container.querySelectorAll('.ggw-frames-menu > label'));
    expect(items[items.length - 1]).toBe(label);
    expect(items[items.length - 2].className).toContain('ggw-frames-item--vol');
    fireEvent.click(box);
    expect(onToggle).toHaveBeenCalledTimes(1);
  });
  it('off → unticked; the ⤢ testid prefix carries it too (ggw-sframes-vprofile); a tick touches no frame toggle', () => {
    const onToggle = vi.fn();
    const r = mk({ on: false, onToggle }, 'ggw-sframes');
    const box = screen.getByTestId('ggw-sframes-vprofile') as HTMLInputElement;
    expect(box.checked).toBe(false);
    fireEvent.click(box);
    expect(onToggle).toHaveBeenCalledTimes(1);
    expect(r.onToggle).not.toHaveBeenCalled();
    expect(r.onVolAvg).not.toHaveBeenCalled();
  });
});
