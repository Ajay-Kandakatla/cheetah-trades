/* 🔬 The add form and the "⋯" menu (2026-12-28, spec §5 R4): one act per tap, the served words, focus and limits.
 * Tickers are made up. Negatives: nothing is sent before the tap, a refused act keeps what he typed, no way to delete. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { rwAnswer, rwRow, type RwAnswer, type RwBody, type RwLink } from '../lib/researchWatch';
import { RwAddForm, RwPinMenu } from './ResearchWatchEdit';

afterEach(cleanup);
const LIMITS = { reason_max: 40, note_max: 30, label_max: 20 };
const GROUPS = [{ key: 'sensors', label: 'Sensors' }, { key: 'named', label: 'Named watches' }];
const says = (state: string, group: string | null = 'sensors') => rwAnswer({ state, text: `${state} (served)`, symbol: 'ZZAA', group });
const flush = () => act(async () => { for (let i = 0; i < 10; i += 1) await Promise.resolve(); });
const click = async (el: HTMLElement) => { fireEvent.click(el); await flush(); };
const type = (el: HTMLElement, value: string) => fireEvent.change(el, { target: { value } });

function menu(answer: RwAnswer | Promise<RwAnswer> = says('reviewed'), status: string | null = 'active') {
  const onPost = vi.fn(async (_: RwBody) => answer);
  const onAfter = vi.fn();
  const row = rwRow({ symbol: 'ZZAA', group: 'sensors', pin: { status, reason: 'old reason' } })!;
  return { ...render(<RwPinMenu row={row} limits={LIMITS} groupLabel="Sensors" onPost={onPost} onAfter={onAfter} />), onPost, onAfter };
}
async function choose(r: ReturnType<typeof menu>, name: string) {
  await click(r.getByRole('button', { name: 'More for ZZAA' }));
  await click(r.getByRole('button', { name }));
}

describe('the "⋯" menu', () => {
  it('is closed at first; an active pin has three acts, an archived one only re-pin', async () => {
    const r = menu();
    const more = r.getByRole('button', { name: 'More for ZZAA' });
    expect(more.getAttribute('aria-expanded')).toBe('false');
    expect(r.getAllByRole('button')).toHaveLength(1);
    await click(more);
    expect(more.getAttribute('aria-expanded')).toBe('true');
    expect(r.getAllByRole('button').map((b) => b.textContent)).toEqual(['⋯', 'Reviewed', 'Edit reason', 'Archive']);
    cleanup();
    const a = menu(undefined, 'archived');
    await click(a.getByRole('button', { name: 'More for ZZAA' }));
    expect(a.getAllByRole('button').map((b) => b.textContent)).toEqual(['⋯', 'Re-pin']);
  });

  it('NEG: no menu when the answer did not say whether the pin is active', () => {
    expect(menu(undefined, null).container.innerHTML).toBe('');
  });

  it('a review with and without a note', async () => {
    const r = menu();
    await choose(r, 'Reviewed');
    const field = r.getByLabelText('Review note (optional)') as HTMLTextAreaElement;
    expect(document.activeElement).toBe(field);
    expect(field.maxLength).toBe(LIMITS.note_max);
    await click(r.getByRole('button', { name: 'Save review' }));
    expect(r.onPost.mock.calls).toEqual([[{ act: 'review', symbol: 'ZZAA', group: 'sensors' }]]);
    await choose(r, 'Reviewed');
    type(r.getByLabelText('Review note (optional)'), '  still quiet ');
    await click(r.getByRole('button', { name: 'Save review' }));
    expect(r.onPost.mock.calls[1]).toEqual([{ act: 'review', symbol: 'ZZAA', group: 'sensors', note: 'still quiet' }]);
  });

  it('a saved act closes the form, prints the served words and takes the focus there', async () => {
    const r = menu(says('saved'));
    await choose(r, 'Edit reason');
    const field = r.getByLabelText('Reason') as HTMLTextAreaElement;
    expect([field.value, field.maxLength, field.required]).toEqual(['old reason', LIMITS.reason_max, true]);
    type(field, 'new reason');
    await click(r.getByRole('button', { name: 'Save reason' }));
    expect(r.onPost.mock.calls).toEqual([[{ act: 'reason', symbol: 'ZZAA', group: 'sensors', reason: 'new reason' }]]);
    expect(r.queryByRole('form')).toBeNull();
    expect(r.getByRole('status').textContent).toBe('saved (served)');
    expect(document.activeElement).toBe(r.getByRole('status'));
    expect(r.onAfter).toHaveBeenCalledTimes(1);
  });

  it('NEG: a refused act prints the served words and keeps what he typed', async () => {
    const r = menu(says('is_archived'));
    await choose(r, 'Edit reason');
    type(r.getByLabelText('Reason'), 'typed words');
    await click(r.getByRole('button', { name: 'Save reason' }));
    expect(r.getByRole('status').textContent).toBe('is_archived (served)');
    expect((r.getByLabelText('Reason') as HTMLTextAreaElement).value).toBe('typed words');
  });

  it('archive asks once more before it sends; Cancel sends nothing and returns the focus', async () => {
    const r = menu(says('archived'));
    await choose(r, 'Archive');
    expect(r.onPost).not.toHaveBeenCalled();
    expect(r.container.textContent).toContain('Archive ZZAA in Sensors?');
    await click(r.getByRole('button', { name: 'Cancel' }));
    expect(r.onPost).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(r.getByRole('button', { name: 'More for ZZAA' }));
    await choose(r, 'Archive');
    await click(r.getByRole('button', { name: 'Yes, archive' }));
    expect(r.onPost.mock.calls).toEqual([[{ act: 'archive', symbol: 'ZZAA', group: 'sensors' }]]);
  });

  it('re-pin is an add with a reason; a blank reason sends nothing', async () => {
    const r = menu(says('repinned'), 'archived');
    await choose(r, 'Re-pin');
    type(r.getByLabelText('Reason'), '   ');
    fireEvent.submit(r.getByRole('form'));
    await flush();
    expect(r.onPost).not.toHaveBeenCalled();
    type(r.getByLabelText('Reason'), 'back again');
    await click(r.getByRole('button', { name: 'Re-pin' }));
    expect(r.onPost.mock.calls).toEqual([[{ act: 'add', symbol: 'ZZAA', group: 'sensors', reason: 'back again' }]]);
  });

  it('NEG: two taps while one is out send one act', async () => {
    let free: (a: RwAnswer) => void = () => {};
    const r = menu(new Promise<RwAnswer>((ok) => { free = ok; }));
    await choose(r, 'Reviewed');
    const form = r.getByRole('form');
    fireEvent.submit(form); fireEvent.submit(form);
    await flush();
    expect(r.onPost).toHaveBeenCalledTimes(1);
    expect((r.getByRole('button', { name: 'Save review' }) as HTMLButtonElement).disabled).toBe(true);
    free(says('reviewed'));
    await flush();
    expect(r.getByRole('status').textContent).toBe('reviewed (served)');
  });
});

function form(link: RwLink | null = null, answers: RwAnswer[] = [says('added')]) {
  const left = [...answers];
  const onPost = vi.fn(async (_: RwBody) => left.shift()!);
  const onAfter = vi.fn();
  const onClose = vi.fn();
  return { ...render(<RwAddForm groups={GROUPS} limits={LIMITS} link={link} onPost={onPost} onAfter={onAfter} onClose={onClose} />), onPost, onAfter, onClose };
}
const add = (r: ReturnType<typeof form>) => click(r.getByRole('button', { name: 'Add' }));
const value = (r: ReturnType<typeof form>, label: string) => (r.getByLabelText(label) as HTMLInputElement).value;

describe('the add form', () => {
  it('has a labelled field for each part, with the served limits, and starts at the ticker', () => {
    const r = form();
    expect(document.activeElement).toBe(r.getByLabelText('Ticker'));
    expect((r.getByLabelText('Reason') as HTMLTextAreaElement).maxLength).toBe(LIMITS.reason_max);
    expect(Array.from((r.getByLabelText('Group') as HTMLSelectElement).options).map((o) => o.textContent)).toEqual(['Pick a group', 'Sensors', 'Named watches', 'New theme…']);
  });

  it('sends one add', async () => {
    const r = form();
    type(r.getByLabelText('Ticker'), ' zzaa ');
    type(r.getByLabelText('Group'), 'named');
    type(r.getByLabelText('Reason'), 'looks quiet');
    await add(r);
    expect(r.onPost.mock.calls).toEqual([[{ act: 'add', symbol: 'zzaa', group: 'named', reason: 'looks quiet' }]]);
    expect(r.onAfter.mock.calls).toEqual([[{ text: 'added (served)', pinned: true, reread: true }]]);
  });

  it('NEG: a missing part sends nothing', async () => {
    const r = form();
    fireEvent.submit(r.getByTestId('rw-add-form'));
    type(r.getByLabelText('Ticker'), 'ZZAA');
    type(r.getByLabelText('Reason'), 'why');
    fireEvent.submit(r.getByTestId('rw-add-form'));
    type(r.getByLabelText('Group'), '+new');
    fireEvent.submit(r.getByTestId('rw-add-form'));
    await flush();
    expect(r.onPost).not.toHaveBeenCalled();
  });

  it('NEG: a link fills the form and sends nothing; a group that is not here is named, not picked', async () => {
    const r = form({ symbol: 'ZZBB', group: 'sensors', reason: '<b>from a link</b>' });
    await flush();
    expect([value(r, 'Ticker'), value(r, 'Group'), value(r, 'Reason')]).toEqual(['ZZBB', 'sensors', '<b>from a link</b>']);
    expect(r.onPost).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(document.body);
    expect(r.queryByTestId('rw-strange-group')).toBeNull();
    cleanup();
    const s = form({ symbol: 'ZZBB', group: 'gone_group', reason: '' });
    expect(value(s, 'Group')).toBe('');
    expect(s.getByTestId('rw-strange-group').textContent).toContain('gone_group');
  });

  it('a new theme is made first, then the pin goes into the key the server named', async () => {
    const r = form(null, [says('added', 'new_theme'), says('added', 'new_theme')]);
    type(r.getByLabelText('Ticker'), 'ZZAA');
    type(r.getByLabelText('Reason'), 'why');
    type(r.getByLabelText('Group'), '+new');
    type(r.getByLabelText('Theme name'), 'New Theme');
    await add(r);
    expect(r.onPost.mock.calls).toEqual([[{ act: 'add_group', label: 'New Theme' }], [{ act: 'add', symbol: 'ZZAA', group: 'new_theme', reason: 'why' }]]);
    expect(r.onAfter).toHaveBeenCalledTimes(1);
  });

  it('NEG: a refused theme stops there; a refused pin keeps the form, on the theme just made', async () => {
    const r = form(null, [says('full', null)]);
    const fill = (x: typeof r) => {
      type(x.getByLabelText('Ticker'), 'ZZAA'); type(x.getByLabelText('Reason'), 'why');
      type(x.getByLabelText('Group'), '+new'); type(x.getByLabelText('Theme name'), 'New Theme');
    };
    fill(r);
    await add(r);
    expect(r.onPost).toHaveBeenCalledTimes(1);
    expect(r.getByRole('status').textContent).toBe('full (served)');
    expect(r.onAfter.mock.calls[0][0].pinned).toBe(false);
    cleanup();
    const s = form(null, [says('added', 'new_theme'), says('bad_symbol', null), says('added', 'new_theme')]);
    fill(s);
    await add(s);
    expect(s.getByRole('status').textContent).toBe('added (served) bad_symbol (served)');
    expect([value(s, 'Ticker'), value(s, 'Group'), value(s, 'Reason')]).toEqual(['ZZAA', 'new_theme', 'why']);
    await add(s);
    expect(s.onPost.mock.calls.map((c) => c[0].act)).toEqual(['add_group', 'add', 'add']);
  });

  it('Close sends nothing', async () => {
    const r = form();
    await click(r.getByRole('button', { name: 'Close' }));
    expect(r.onClose).toHaveBeenCalledTimes(1);
    expect(r.onPost).not.toHaveBeenCalled();
  });
});
