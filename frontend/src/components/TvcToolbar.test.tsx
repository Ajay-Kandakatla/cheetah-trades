/* ⇄ TvcToolbar — one row: ⇄ House · all · frame · ƒ Indicators · ✎ · the stamp tag (2026-12-06, spec tvchart rev 2
 * §3.5 / §4 WP fe-chart). Ajay 2026-12-06: "Give me a toggle for traderview.. I will add the indicators manually." */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import TvcToolbar, { tvcStaleRowText, type TvcToolbarProps } from './TvcToolbar';
import { TVC_STAMP, TVC_WORDS } from '../lib/tvcBars';
import { TVC_IND_KINDS, TVC_IND_MAX, TVC_IND_START, tvcNewInd, type TvcInd } from '../lib/tvcIndicators';

const FRAMES = [{ key: '1m', label: '1m' }, { key: '5m', label: '5m' }, { key: '15m', label: '15m' },
  { key: '1h', label: '1h' }, { key: '1D', label: '1D' }] as const;

function props(o: Partial<TvcToolbarProps> = {}): TvcToolbarProps {
  return {
    tf: '5m', frames: FRAMES as any, onTf: vi.fn(), all: false, onAll: vi.fn(), onHouse: vi.fn(),
    inds: { list: [...TVC_IND_START], add: vi.fn(), edit: vi.fn(), remove: vi.fn() }, subHidden: false,
    tool: 'cursor', onTool: vi.fn(), selected: null, onDeleteSelected: vi.fn(), drawCount: 0, staleCount: 0, onClear: vi.fn(),
    ...o,
  };
}

describe('TvcToolbar', () => {
  it('the five served frames, in a menu on <body>; a pick calls onTf', () => {
    const p = props();
    const { container } = render(<TvcToolbar {...p} />);
    expect(screen.getByTestId('tvc-tf').textContent).toBe('5m ▾');
    fireEvent.click(screen.getByTestId('tvc-tf'));
    const m = screen.getByTestId('tvc-menu-tf');
    expect(m.parentElement).toBe(document.body);
    expect(container.contains(m)).toBe(false);
    expect(within(m).getAllByRole('menuitemradio').map((b) => b.textContent)).toEqual(['1m', '5m', '15m', '1h', '1D']);
    fireEvent.click(within(m).getByTestId('tvc-tf-1h'));
    expect(p.onTf).toHaveBeenCalledWith('1h');
    expect(screen.queryByTestId('tvc-menu-tf')).toBeNull();
  });

  it('NEGATIVE — a payload with no frames → the frame button shows the current frame only, no crash', () => {
    render(<TvcToolbar {...props({ frames: undefined, tf: '15m' })} />);
    expect(screen.getByTestId('tvc-tf').textContent).toBe('15m ▾');
    fireEvent.click(screen.getByTestId('tvc-tf'));
    expect(within(screen.getByTestId('tvc-menu-tf')).getAllByRole('menuitemradio')).toHaveLength(1);
  });

  it('the stamp tag and its title', () => {
    render(<TvcToolbar {...props()} />);
    const tag = screen.getByTestId('tvc-stamp');
    expect(tag.textContent).toBe(TVC_STAMP === 'end' ? TVC_WORDS.stampEnd : TVC_WORDS.stampStart);
    expect(tag.getAttribute('title')).toBe(TVC_WORDS.stampTitle);
  });

  it('[C15] the all switch calls setAll, carries aria-pressed and the allTitle (the card marks stay on the House chart)', () => {
    const p = props({ all: true });
    render(<TvcToolbar {...p} />);
    const b = screen.getByTestId('tvc-all');
    expect(b.getAttribute('aria-pressed')).toBe('true');
    expect(b.getAttribute('title')).toBe(TVC_WORDS.allTitle);
    expect(TVC_WORDS.allTitle).toMatch(/House chart/);
    fireEvent.click(b);
    expect(p.onAll).toHaveBeenCalledWith(false);
  });

  it('⇄ House calls onHouse', () => {
    const p = props();
    render(<TvcToolbar {...p} />);
    fireEvent.click(screen.getByTestId('tvc-house'));
    expect(p.onHouse).toHaveBeenCalledTimes(1);
  });

  it('Add: one button per kind, disabled exactly when tvcNewInd would be null', () => {
    const list: TvcInd[] = [...TVC_IND_START, { id: 'rsi-1', kind: 'rsi', on: true, color: '#ffffff', len: 14 }];
    const p = props({ inds: { list, add: vi.fn(), edit: vi.fn(), remove: vi.fn() } });
    render(<TvcToolbar {...p} />);
    fireEvent.click(screen.getByTestId('tvc-ind'));
    const m = screen.getByTestId('tvc-menu-ind');
    expect(m.parentElement).toBe(document.body);
    for (const k of TVC_IND_KINDS) {
      const b = within(m).getByTestId(`tvc-add-${k.kind}`) as HTMLButtonElement;
      expect(b.disabled, k.kind).toBe(tvcNewInd(k.kind, list) === null);
    }
    expect((within(m).getByTestId('tvc-add-rsi') as HTMLButtonElement).disabled).toBe(true);
    expect((within(m).getByTestId('tvc-add-vol') as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(within(m).getByTestId('tvc-add-ema'));
    expect(p.inds.add).toHaveBeenCalledWith('ema');
  });

  it('NEGATIVE — at TVC_IND_MAX every Add is disabled', () => {
    const list: TvcInd[] = Array.from({ length: TVC_IND_MAX }, (_, i) => ({ id: `ema-${i + 1}`, kind: 'ema', on: true, color: '#ffffff', len: 9 }));
    render(<TvcToolbar {...props({ inds: { list, add: vi.fn(), edit: vi.fn(), remove: vi.fn() } })} />);
    fireEvent.click(screen.getByTestId('tvc-ind'));
    for (const k of TVC_IND_KINDS) expect((screen.getByTestId(`tvc-add-${k.kind}`) as HTMLButtonElement).disabled).toBe(true);
  });

  it('[C10] subHidden → a • on the button, the words in its title, and on the RSI / MACD rows only', () => {
    const list: TvcInd[] = [...TVC_IND_START, { id: 'rsi-1', kind: 'rsi', on: true, color: '#ffffff', len: 14 },
      { id: 'macd-1', kind: 'macd', on: true, color: '#ffffff', fast: 12, slow: 26, signal: 9 },
      { id: 'ema-1', kind: 'ema', on: true, color: '#ffffff', len: 9 }];
    render(<TvcToolbar {...props({ subHidden: true, inds: { list, add: vi.fn(), edit: vi.fn(), remove: vi.fn() } })} />);
    const btn = screen.getByTestId('tvc-ind');
    expect(btn.textContent).toBe('ƒ Indicators •');
    expect(btn.getAttribute('title')).toBe(TVC_WORDS.subHidden);
    fireEvent.click(btn);
    expect(screen.getByTestId('tvc-ind-hidden-rsi-1').textContent).toBe(TVC_WORDS.subHidden);
    expect(screen.getByTestId('tvc-ind-hidden-macd-1')).toBeTruthy();
    expect(screen.queryByTestId('tvc-ind-hidden-ema-1')).toBeNull();
  });

  it('NEGATIVE — subHidden false → no •, no title, no row words', () => {
    const list: TvcInd[] = [{ id: 'rsi-1', kind: 'rsi', on: true, color: '#ffffff', len: 14 }];
    render(<TvcToolbar {...props({ inds: { list, add: vi.fn(), edit: vi.fn(), remove: vi.fn() } })} />);
    expect(screen.getByTestId('tvc-ind').textContent).toBe('ƒ Indicators');
    expect(screen.getByTestId('tvc-ind').getAttribute('title')).toBeNull();
    fireEvent.click(screen.getByTestId('tvc-ind'));
    expect(screen.queryByTestId('tvc-ind-hidden-rsi-1')).toBeNull();
  });

  it('a row edits on / length / colour and removes', () => {
    const list: TvcInd[] = [{ id: 'ema-1', kind: 'ema', on: true, color: '#facc15', len: 9 }];
    const p = props({ inds: { list, add: vi.fn(), edit: vi.fn(), remove: vi.fn() } });
    render(<TvcToolbar {...p} />);
    fireEvent.click(screen.getByTestId('tvc-ind'));
    fireEvent.click(screen.getByTestId('tvc-ind-on-ema-1'));
    expect(p.inds.edit).toHaveBeenCalledWith('ema-1', { on: false });
    fireEvent.change(screen.getByTestId('tvc-ind-len-ema-1'), { target: { value: '21' } });
    expect(p.inds.edit).toHaveBeenCalledWith('ema-1', { len: 21 });
    fireEvent.change(screen.getByTestId('tvc-ind-color-ema-1'), { target: { value: '#00ff00' } });
    expect(p.inds.edit).toHaveBeenCalledWith('ema-1', { color: '#00ff00' });
    fireEvent.click(screen.getByTestId('tvc-ind-x-ema-1'));
    expect(p.inds.remove).toHaveBeenCalledWith('ema-1');
  });

  it('NEGATIVE — a cleared length field commits nothing', () => {
    const list: TvcInd[] = [{ id: 'ema-1', kind: 'ema', on: true, color: '#facc15', len: 9 }];
    const p = props({ inds: { list, add: vi.fn(), edit: vi.fn(), remove: vi.fn() } });
    render(<TvcToolbar {...p} />);
    fireEvent.click(screen.getByTestId('tvc-ind'));
    fireEvent.change(screen.getByTestId('tvc-ind-len-ema-1'), { target: { value: '' } });
    expect(p.inds.edit).not.toHaveBeenCalled();
  });

  it('menus close on Escape (capture, stopped — a document listener sees nothing), a pointerdown outside, and their button', () => {
    render(<div><TvcToolbar {...props()} /><span data-testid="outside">x</span></div>);
    const spy = vi.fn();
    document.addEventListener('keydown', spy);
    fireEvent.click(screen.getByTestId('tvc-ind'));
    fireEvent.keyDown(screen.getByTestId('tvc-menu-ind'), { key: 'Escape' });
    expect(screen.queryByTestId('tvc-menu-ind')).toBeNull();
    expect(spy).not.toHaveBeenCalled();
    document.removeEventListener('keydown', spy);
    fireEvent.click(screen.getByTestId('tvc-ind'));
    fireEvent.pointerDown(screen.getByTestId('outside'));
    expect(screen.queryByTestId('tvc-menu-ind')).toBeNull();
    fireEvent.click(screen.getByTestId('tvc-draw'));
    expect(screen.getByTestId('tvc-menu-draw')).toBeTruthy();
    fireEvent.click(screen.getByTestId('tvc-draw'));
    expect(screen.queryByTestId('tvc-menu-draw')).toBeNull();
  });

  it('draw menu: tools, Delete selected (disabled with none), Clear two-step', () => {
    const p = props({ drawCount: 3 });
    render(<TvcToolbar {...p} />);
    fireEvent.click(screen.getByTestId('tvc-draw'));
    expect((screen.getByTestId('tvc-del') as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByTestId('tvc-tool-trend'));
    expect(p.onTool).toHaveBeenCalledWith('trend');
    fireEvent.click(screen.getByTestId('tvc-draw'));
    fireEvent.click(screen.getByTestId('tvc-clear'));
    expect(p.onClear).not.toHaveBeenCalled();
    expect(screen.getByTestId('tvc-clear').textContent).toBe('Clear 3?');
    fireEvent.click(screen.getByTestId('tvc-clear'));
    expect(p.onClear).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE — closing the draw menu forgets a half-done Clear', () => {
    render(<TvcToolbar {...props({ drawCount: 2 })} />);
    fireEvent.click(screen.getByTestId('tvc-draw'));
    fireEvent.click(screen.getByTestId('tvc-clear'));
    fireEvent.click(screen.getByTestId('tvc-draw'));
    fireEvent.click(screen.getByTestId('tvc-draw'));
    expect(screen.getByTestId('tvc-clear').textContent).toBe('Clear all (2)');
  });

  it('[C1] the stale row only when staleCount > 0', () => {
    const p = props({ staleCount: 2 });
    const r = render(<TvcToolbar {...p} />);
    fireEvent.click(screen.getByTestId('tvc-draw'));
    expect(screen.getByTestId('tvc-stale').textContent).toContain(tvcStaleRowText(2));
    fireEvent.click(screen.getByTestId('tvc-stale-clear'));
    expect(p.onClear).toHaveBeenCalledTimes(1);
    r.unmount();
    render(<TvcToolbar {...props({ staleCount: 0, drawCount: 2 })} />);
    fireEvent.click(screen.getByTestId('tvc-draw'));
    expect(screen.queryByTestId('tvc-stale')).toBeNull();
  });
});
