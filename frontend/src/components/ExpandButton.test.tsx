/* ⤢ ExpandButton (2026-12-29, spec shared-expand rev 2 §3.3, §6.2 B). NEGATIVES: not the owner / unknown / not a ticker →
 * nothing drawn; the click and the Enter key never reach the card; 100 buttons ask nothing. */
import { act, fireEvent, render, renderHook, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CurrentUser } from '../hooks/useUser';
import { publishCachedUser } from '../hooks/userCache';
import { closeExpandView, useExpandOpen } from '../lib/expandView';
import { ExpandButton } from './ExpandButton';

const owner = { is_primary_admin: true } as unknown as CurrentUser;
let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  closeExpandView();
  fetchMock = vi.fn();
  vi.stubGlobal('fetch', fetchMock);
  publishCachedUser(owner);
});
afterEach(() => { act(() => { closeExpandView(); publishCachedUser(null); }); vi.unstubAllGlobals(); });

describe('ExpandButton', () => {
  it('opens its own ticker on its own frame, passes itself as opener, and the card stays put', () => {
    const cardClick = vi.fn();
    const open = renderHook(() => useExpandOpen());
    render(<a href="/sepa/NVDA" onClick={cardClick}><ExpandButton symbol="nvda" tf="5m_today" from="SEPA card" className="sepa-btn" /></a>);
    const btn = screen.getByTestId('expand-btn-NVDA');
    expect(btn.textContent).toBe('⤢');
    expect(btn.className).toBe('expand-btn sepa-btn');
    expect(btn.getAttribute('type')).toBe('button');
    expect(btn.title).toBe('Open NVDA in the full chart');
    expect(btn.getAttribute('aria-label')).toBe('Open NVDA in the full chart');
    const notPrevented = fireEvent.click(btn);
    expect(notPrevented).toBe(false);
    expect(cardClick).not.toHaveBeenCalled();
    expect(open.result.current).toEqual({ symbol: 'NVDA', tf: '5m', from: 'SEPA card', note: null, opener: btn });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('Enter / Space stay on the button; NEGATIVE: Escape and the arrows still reach the page', () => {
    const onKey = vi.fn();
    render(<div onKeyDown={onKey}><ExpandButton symbol="NVDA" from="x" /></div>);
    const btn = screen.getByTestId('expand-btn-NVDA');
    fireEvent.keyDown(btn, { key: 'Enter' });
    fireEvent.keyDown(btn, { key: ' ' });
    expect(onKey).not.toHaveBeenCalled();
    fireEvent.keyDown(btn, { key: 'Escape' });
    fireEvent.keyDown(btn, { key: 'ArrowLeft' });
    expect(onKey).toHaveBeenCalledTimes(2);
  });

  it('appears when /auth/me lands; NEGATIVE: nothing while unknown or for another user', () => {
    publishCachedUser(null);
    const { container } = render(<ExpandButton symbol="NVDA" from="x" />);
    expect(container.innerHTML).toBe('');
    act(() => publishCachedUser({ is_primary_admin: false } as unknown as CurrentUser));
    expect(container.innerHTML).toBe('');
    act(() => publishCachedUser(owner));
    expect(screen.getByTestId('expand-btn-NVDA')).toBeInTheDocument();
  });

  it('NEGATIVE: an index, a future, an empty or junk symbol draws nothing', () => {
    for (const s of ['^GSPC', 'ES=F', '', '   ', null, undefined]) {
      const r = render(<ExpandButton symbol={s as string} from="x" />);
      expect(r.container.innerHTML).toBe('');
      r.unmount();
    }
  });

  it('100 buttons → 0 requests', () => {
    render(<>{Array.from({ length: 100 }, (_, i) => <ExpandButton key={i} symbol={`A${i}`} from="x" />)}</>);
    expect(screen.getAllByRole('button')).toHaveLength(100);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
