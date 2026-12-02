/* 📍 GgwFramesMenu — the opt-in pullback-lines checkbox (2026-12-02, spec pblines rev 5 §3.4 / §4.5, WP fe-ui).
 * Ajay 2026-12-02: "...add good potential entry lines on these watch lists.. Like after pull backs like now line vs
 * Better entries based on the AMD or ICT type of logic please".
 * The checkbox sits right after 📊 with the SERVED label and hover; a click calls onToggle; `checked` follows `on`.
 * NEGATIVES: without the prop the open menu's DOM is today's exactly (the vprofile-only menu byte for byte, and the
 * prop-less menu byte for byte); no `-pblines` box; the label is never a typed word (any served string is printed). */
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { GGW_FRAMES_WORDS } from '../lib/ggwFrames';
import { GGW_VPROFILE_WORDS } from '../lib/ggwVProfile';
import { GgwFramesMenu } from './GgwFramesMenu';

const OPTS = [{ tf: '1m', label: '1-min' }, { tf: '5m', label: '5-min' }, { tf: '15m', label: '15-min' }];
/* stand-ins for the served pb_toggle words (the FE types none) */
const LABEL = 'served-pb-label 📍';
const TITLE = 'served-pb-title: display only';

type P = Partial<Parameters<typeof GgwFramesMenu>[0]>;
function mk(over: P = {}, testid = 'ggw-frames') {
  const r = render(
    <GgwFramesMenu options={OPTS} on={['5m']} onToggle={() => {}} volAvg={false} onVolAvg={() => {}}
                   title={GGW_FRAMES_WORDS.boardTitle} testid={testid} {...over} />,
  );
  fireEvent.click(screen.getByTestId(`${testid}-btn`));
  return r;
}
const menuHtml = () => screen.getByTestId('ggw-frames-menu').outerHTML;

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('📍 the pbLines checkbox', () => {
  it('sits right after 📊 with the SERVED label and hover; checked follows `on`; a click calls onToggle once', () => {
    const onToggle = vi.fn();
    mk({ vprofile: { on: true, onToggle: () => {} }, pbLines: { on: true, onToggle, label: LABEL, title: TITLE } });
    const items = Array.from(screen.getByTestId('ggw-frames-menu').querySelectorAll('label.ggw-frames-item'));
    expect(items.map((l) => l.textContent)).toEqual(
      ['1-min', '5-min', '15-min', GGW_FRAMES_WORDS.volAvg, GGW_VPROFILE_WORDS.label, LABEL]);
    const pb = items[5];
    expect(pb).toHaveClass('ggw-frames-item', 'ggw-frames-item--pb');
    expect(pb).toHaveAttribute('title', TITLE);
    expect(pb.previousElementSibling).toHaveClass('ggw-frames-item--vp');
    expect(pb.nextElementSibling).toBeNull();
    const box = screen.getByTestId('ggw-frames-pblines') as HTMLInputElement;
    expect(box.type).toBe('checkbox');
    expect(box.checked).toBe(true);
    expect(box.disabled).toBe(false);
    fireEvent.click(box);
    expect(onToggle).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('ggw-frames-menu')).toBeInTheDocument();   // stays open
  });

  it('off → unchecked; the ⤢ testid carries its own id', () => {
    mk({ pbLines: { on: false, onToggle: () => {}, label: LABEL, title: TITLE } }, 'ggw-sframes');
    const box = screen.getByTestId('ggw-sframes-pblines') as HTMLInputElement;
    expect(box.checked).toBe(false);
    expect(screen.queryByTestId('ggw-frames-pblines')).toBeNull();
  });

  it('without 📊 the 📍 item follows the average-volume item', () => {
    mk({ pbLines: { on: true, onToggle: () => {}, label: LABEL, title: TITLE } });
    const items = Array.from(screen.getByTestId('ggw-frames-menu').querySelectorAll('label.ggw-frames-item'));
    expect(items.map((l) => l.textContent)).toEqual(['1-min', '5-min', '15-min', GGW_FRAMES_WORDS.volAvg, LABEL]);
  });
});

describe('📍 NEGATIVE: prop absent → today\'s DOM exactly', () => {
  it('no prop, and pbLines={undefined}, give the same open menu HTML as today; no -pblines box anywhere', () => {
    const vp = { on: true, onToggle: () => {} };
    mk({ vprofile: vp });
    const today = menuHtml();
    cleanup();
    mk({ vprofile: vp, pbLines: undefined });
    expect(menuHtml()).toBe(today);
    expect(screen.queryByTestId('ggw-frames-pblines')).toBeNull();
    expect(document.querySelector('.ggw-frames-item--pb')).toBeNull();
    cleanup();
    mk({ vprofile: vp, pbLines: { on: true, onToggle: () => {}, label: LABEL, title: TITLE } });
    /* the only difference with the prop is the one appended item */
    const withPb = screen.getByTestId('ggw-frames-menu').cloneNode(true) as HTMLElement;
    withPb.querySelector('.ggw-frames-item--pb')!.remove();
    expect(withPb.outerHTML).toBe(today);
  });

  it('the bare menu (no vprofile, no pbLines) keeps its four items', () => {
    mk();
    expect(screen.getByTestId('ggw-frames-menu').querySelectorAll('label.ggw-frames-item')).toHaveLength(4);
    expect(screen.queryByTestId('ggw-frames-pblines')).toBeNull();
  });
});
