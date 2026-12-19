/* 🆕 NewStage2Line (2026-12-18) — the rule's two numbers are in the visible
 * text (no hover-only `title`), `show N more` appears only when the widen
 * adds rows, the ℹ️ pill is the served section, and nothing renders while
 * the page is loading. Fetch stubbed as in RulesInfo.test.tsx. */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { NewStage2Line } from './NewStage2Line';
import { _resetRulesInfoCache } from '../hooks/useRulesInfo';
import type { NewStage2Counts } from '../lib/stageTurn';

const FIXTURE = {
  sections: {
    sepa_new_stage2: {
      title: 'New Stage 2', emoji: '🆕',
      picks: ['served rule line one', 'served rule line two'],
      stops: ['no stop of its own'], alerts: [], note: 'Owner settings.',
    },
  },
};

function stubFetch(body: unknown = FIXTURE, ok = true) {
  const fn = vi.fn(async (_url?: string) => ({ ok, status: ok ? 200 : 503, json: async () => body }));
  vi.stubGlobal('fetch', fn);
  return fn;
}

const mem = () => {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
    clear: () => m.clear(),
    key: () => null,
    get length() { return m.size; },
  };
};

beforeEach(() => {
  _resetRulesInfoCache();
  vi.stubGlobal('localStorage', mem());
});
afterEach(() => vi.unstubAllGlobals());

const RULE = { window_sessions: 7, min_sessions_out: 4 };
const C: NewStage2Counts = { inList: 12, hidByChip: 240, hidByOthers: 5, widenAdds: 3 };

describe('NewStage2Line', () => {
  it('the numbers are in textContent and the line has NO title attribute [C1]', async () => {
    const fn = stubFetch();
    render(<NewStage2Line state="ok" counts={C} rule={RULE} onWiden={() => {}} />);
    const line = screen.getByTestId('new-stage2-line');
    expect(line.textContent).toContain('no more than 7 sessions back');
    expect(line.textContent).toContain('at least 4 sessions out');
    expect(line.textContent).toContain('12 new Stage 2 in this list');
    expect(line).not.toHaveAttribute('title');
    expect(screen.getByTestId('new-stage2-text')).not.toHaveAttribute('title');
    await waitFor(() => expect(fn).toHaveBeenCalled());
    await screen.findByTestId('rules-info-pill');
  });

  it('the ℹ️ pill shows the served sepa_new_stage2 section; a tap opens its lines', async () => {
    stubFetch();
    render(<NewStage2Line state="ok" counts={C} rule={RULE} />);
    const pill = await screen.findByTestId('rules-info-pill');
    expect(screen.queryByText('served rule line one')).toBeNull();
    fireEvent.click(pill);
    expect(screen.getByText('served rule line one')).toBeInTheDocument();
    expect(screen.getByText('served rule line two')).toBeInTheDocument();
  });

  it('show 3 more — ok + widenAdds > 0 + onWiden; one click calls it once', async () => {
    stubFetch();
    const onWiden = vi.fn();
    render(<NewStage2Line state="ok" counts={C} rule={RULE} onWiden={onWiden} />);
    const btn = screen.getByTestId('new-stage2-widen');
    expect(btn).toHaveTextContent('show 3 more');
    fireEvent.click(btn);
    expect(onWiden).toHaveBeenCalledTimes(1);
    await screen.findByTestId('rules-info-pill');
  });

  it('NEG [C4]: hidByOthers 9 but widenAdds 0 → no button', async () => {
    stubFetch();
    render(<NewStage2Line state="ok" counts={{ ...C, hidByOthers: 9, widenAdds: 0 }} rule={RULE} onWiden={() => {}} />);
    expect(screen.queryByTestId('new-stage2-widen')).toBeNull();
    await screen.findByTestId('rules-info-pill');
  });

  it('NEG: no button without onWiden, with counts null, or in a non-ok state', async () => {
    stubFetch();
    const { rerender } = render(<NewStage2Line state="ok" counts={C} rule={RULE} />);
    expect(screen.queryByTestId('new-stage2-widen')).toBeNull();
    rerender(<NewStage2Line state="ok" counts={null} rule={RULE} onWiden={() => {}} />);
    expect(screen.queryByTestId('new-stage2-widen')).toBeNull();
    expect(screen.getByTestId('new-stage2-text')).toHaveTextContent('🆕 New Stage 2 only');
    for (const s of ['scan_predates', 'list_stale', 'past_date'] as const) {
      rerender(<NewStage2Line state={s} counts={C} rule={RULE} onWiden={() => {}} />);
      expect(screen.queryByTestId('new-stage2-widen')).toBeNull();
      expect(screen.getByTestId('new-stage2-line')).toBeInTheDocument();
    }
    await screen.findByTestId('rules-info-pill');
  });

  it("NEG [C7]: 'loading' renders nothing", () => {
    stubFetch();
    const { container } = render(<NewStage2Line state="loading" counts={C} rule={RULE} onWiden={() => {}} />);
    expect(container.innerHTML).toBe('');
  });

  it('NEG: rules fetch fails → no pill, the line and its numbers still render', async () => {
    const fn = stubFetch({}, false);
    render(<NewStage2Line state="ok" counts={C} rule={RULE} />);
    await waitFor(() => expect(fn).toHaveBeenCalled());
    await waitFor(() => Promise.resolve());
    expect(screen.queryByTestId('rules-info-pill')).toBeNull();
    expect(screen.getByTestId('new-stage2-line').textContent).toContain('no more than 7 sessions back');
  });

  it('NEG: a served payload without the section → no pill', async () => {
    const fn = stubFetch({ sections: { sepa_bounce: FIXTURE.sections.sepa_new_stage2 } });
    render(<NewStage2Line state="ok" counts={C} rule={RULE} />);
    await waitFor(() => expect(fn).toHaveBeenCalled());
    await waitFor(() => Promise.resolve());
    expect(screen.queryByTestId('rules-info-pill')).toBeNull();
  });
});
