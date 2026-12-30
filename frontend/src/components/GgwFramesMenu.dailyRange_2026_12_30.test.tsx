/* The ATR9 / ADR9 row of the ▾ frames menu (2026-12-30, spec atr9-adr9 §3.6). */
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GgwFramesMenu } from './GgwFramesMenu';
import { dailyRangeStore } from '../hooks/useDailyRange';

beforeEach(() => {
  const m = new Map<string, string>();
  vi.stubGlobal('localStorage', { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); } });
  dailyRangeStore.resetForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const onToggle = vi.fn();
const menu = (x: any = {}) => (
  <GgwFramesMenu options={[{ tf: '5m', label: '5-min' }]} on={['5m']} onToggle={onToggle} volAvg={false} onVolAvg={() => {}}
                 title="Frames" testid="m" pbLines={{ on: true, onToggle: () => {}, label: 'pb', title: 'pb' }} {...x} />);
const opened = (x?: any) => { const r = render(menu(x)); fireEvent.click(screen.getByTestId('m-btn')); return r.container; };

describe('GgwFramesMenu dailyRange', () => {
  it('NEGATIVE: absent or false → the same menu as before', () => {
    const plain = opened().innerHTML;
    cleanup();
    expect(opened({ dailyRange: false }).innerHTML).toBe(plain);
    expect(plain).not.toContain('ATR9');
  });

  it('one checkbox, last, in a label; a tick moves the one switch and the menu stays open', () => {
    opened({ dailyRange: true });
    const box = screen.getByTestId('m-dailyrange') as HTMLInputElement;
    expect(box.closest('label')!.textContent).toBe('ATR9 / ADR9 (daily, 9 sessions)');
    expect(screen.getByTestId('m-menu').lastElementChild).toBe(box.closest('label'));
    expect(box.checked).toBe(true);
    fireEvent.click(box);
    expect(dailyRangeStore.get()).toBe(false);
    expect((screen.getByTestId('m-dailyrange') as HTMLInputElement).checked).toBe(false);
    expect(onToggle).not.toHaveBeenCalled();
  });

  it('Escape closes the menu and never reaches the expanded view under it', () => {
    const under = vi.fn();
    document.addEventListener('keydown', under);
    opened({ dailyRange: true });
    fireEvent.keyDown(screen.getByTestId('m-dailyrange'), { key: 'Escape' });
    expect(screen.queryByTestId('m-menu')).toBeNull();
    expect(under).not.toHaveBeenCalled();
    document.removeEventListener('keydown', under);
  });
});
