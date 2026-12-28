/* Business-risk facts and news claims (2026-12-27, follow-up spec §3.5): served words, day, source and what was read.
 * NEGATIVES: a missing block or sentence is "unknown", never "none"; no fact carries a tone; a claim without a verdict is
 * never listed as confirmed; only a web address becomes a link. */
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import type { AttFud, AttRiskLegend } from '../lib/analystTargetsTab';
import { AttNews, AttRiskFacts } from './AnalystTargetRisk';

afterEach(cleanup);
const LEGEND: AttRiskLegend = {
  note: 'Dated facts this app already stores, not a verdict (served).',
  facts: [
    { key: 'target_cuts', label: 'Target cuts', source: 'Yahoo broker actions', read: 'the action list' },
    { key: 'share_filings', label: 'SEC filings that can add shares', source: 'SEC filing list', read: 'form and date only; the documents were not read' },
    { key: 'debt', label: 'Debt', source: 'Yahoo figures', read: null },
    { key: 'legal', label: 'Litigation, going concern, delisting notices', source: null, read: null }],
};
const RISK = {
  line: 'On record: 2 target cuts. Unknown: debt. Not checked: litigation, going concern, delisting notices.',
  facts: [
    { key: 'target_cuts', state: 'on_record', text: '2 single-firm cuts (served)', as_of: '2026-12-03' },
    { key: 'share_filings', state: 'none_on_record', text: 'none in the SEC list from 2026-09-13 to 2026-12-25 (served)', as_of: '2026-12-25' },
    { key: 'debt', state: 'unknown', text: 'unknown: not on file (served)', as_of: null },
    { key: 'legal', state: 'not_checked', text: 'not checked by this app: unknown (served)', as_of: null }],
};

describe('AttRiskFacts', () => {
  const li = (c: HTMLElement, k: string) => c.querySelector(`[data-fact="${k}"]`)!;

  it('the summary line, every fact with its label, words, day, source and what was read, and the closing note', () => {
    const { container } = render(<AttRiskFacts risk={RISK} legend={LEGEND} />);
    const d = container.querySelector('details')!;
    expect(d.open).toBe(false);
    expect(d.querySelector('summary')!.textContent).toBe(`Business-risk facts on record: ${RISK.line}`);
    expect(li(container, 'target_cuts').textContent)
      .toBe('Target cuts: 2 single-firm cuts (served)2026-12-03 · Yahoo broker actions · the action list');
    expect(li(container, 'share_filings').textContent).toContain('form and date only; the documents were not read');
    expect(li(container, 'debt').textContent).toBe('Debt: unknown: not on file (served)Yahoo figures');
    expect(Array.from(container.querySelectorAll('[data-fact]')).map((e) => e.getAttribute('data-state')))
      .toEqual(['on_record', 'none_on_record', 'unknown', 'not_checked']);
    expect(container.querySelector('[data-risk-note]')!.textContent).toBe(LEGEND.note);
  });

  it('open on request; bare drops the title a table header already prints', () => {
    const { container } = render(<AttRiskFacts risk={RISK} legend={LEGEND} open bare />);
    expect(container.querySelector('details')!.open).toBe(true);
    expect(container.querySelector('summary')!.textContent).toBe(RISK.line);
  });

  it('NEG: nothing served is "unknown", never "none"; no key is printed; nothing unprintable', () => {
    for (const risk of [{}, { line: null, facts: null }, { line: ' ', facts: [null, { key: 'debt', state: 'none_on_record' }, { key: 'odd_key' }] }] as any[]) {
      const { container } = render(<AttRiskFacts risk={risk} legend={null} />);
      expect(container.querySelector('summary')!.textContent).toBe('Business-risk facts on record: unknown');
      for (const x of Array.from(container.querySelectorAll('li'))) expect(x.textContent).toBe('unknown');
      expect(container.textContent).not.toMatch(/none|odd_key|NaN|undefined|null/);
      cleanup();
    }
  });

  it('NEG: no fact carries a tone, whatever its state', () => {
    const { container } = render(<AttRiskFacts risk={RISK} legend={LEGEND} open />);
    expect(container.innerHTML).not.toMatch(/data-tone|att-tone|att-flag|att-error|att-notice|✓|✗/);
  });
});

const claim = (over: Record<string, unknown> = {}) => ({
  title: 'Dilutive issuance', direction: 'hit', mechanism: 'New shares are sold.', label_text: 'label: real', verdict_text: 'confirmed by the report',
  standing: 'confirmed', links: [{ host: 'www.sec.gov', url: 'https://www.sec.gov/x' }, { host: 'reuters.com', url: 'https://reuters.com/y' }], links_more: 9,
  links_text: 'Links in the report for this claim; the report did not open every one.', ...over,
});
const FUD = {
  state: 'named', run_id: '2026-12-21', date: '2026-12-21', written: '2026-12-21 21:42 ET', claims_more: 2, older_reports: 1, confirmed: 1,
  text: 'named in the news report of 2026-12-21 (served)',
  claims: [claim(), claim({ title: 'Rumour', standing: 'unverified', verdict_text: 'the report could not verify it', links: [], links_more: 0, links_text: 'no link stored' }),
    claim({ title: 'Old story', standing: 'overstated', verdict_text: 'real event, overstated' })],
};
const news = (fud: unknown, bare = false) => render(<MemoryRouter><AttNews fud={fud as AttFud} bare={bare} /></MemoryRouter>).container;

describe('AttNews', () => {
  it('the title, the served words, the report day and time with its link, and the two lists apart', () => {
    const c = news(FUD);
    expect(c.textContent).toContain('News claims on file (yours only)');
    expect(c.textContent).toContain(FUD.text);
    const report = within(c).getByText('report of 2026-12-21, written 2026-12-21 21:42 ET');
    expect(report.getAttribute('href')).toBe('/chart-maps?tab=news&view=fud&run=2026-12-21');
    const kind = (k: string) => c.querySelector(`[data-claims="${k}"]`)!;
    expect(kind('confirmed').querySelector('p')!.textContent).toBe('Confirmed by the report');
    expect(kind('other').querySelector('p')!.textContent).toBe('Not confirmed, or overstated');
    expect(Array.from(kind('confirmed').querySelectorAll('.att-claim')).map((x) => x.textContent)).toEqual(['Dilutive issuance · hit']);
    expect(Array.from(kind('other').querySelectorAll('.att-claim')).map((x) => x.textContent)).toEqual(['Rumour · hit', 'Old story · hit']);
    for (const s of ['New shares are sold.', 'confirmed by the report · label: real', '+9 more in the report', 'no link stored', '+2 more in the report', 'older reports that name it: 1']) {
      expect(c.textContent, s).toContain(s);
    }
    expect(c.textContent).not.toMatch(/fud/i);
  });

  it('source links: the host as text, opened apart with rel', () => {
    const links = Array.from(news(FUD).querySelectorAll('[data-claims="confirmed"] a'));
    expect(links.map((a) => [a.textContent, a.getAttribute('href'), a.getAttribute('target'), a.getAttribute('rel')])).toEqual([
      ['www.sec.gov', 'https://www.sec.gov/x', '_blank', 'noopener noreferrer'], ['reuters.com', 'https://reuters.com/y', '_blank', 'noopener noreferrer']]);
  });

  it('NEG: a url that is not a web address is text, not a link, and no url is read out of the words', () => {
    const c = news({ ...FUD, claims: [claim({ mechanism: 'see https://in.text/z', links: [{ host: 'bad', url: 'javascript:alert(1)' }, { host: 'worse', url: 'data:text/html,x' }, { url: 'https://no.host' }, null] })] });
    expect(c.querySelectorAll('[data-claims] a')).toHaveLength(0);
    expect(c.innerHTML).not.toMatch(/javascript:|data:text/);
    expect(c.textContent).toContain('bad');
  });

  it('NEG: a missing, unknown or odd standing is never listed as confirmed; a missing verdict says so', () => {
    const c = news({ ...FUD, claims: [undefined, 'no_verdict', 'other', 7].map((standing, i) => claim({ title: `C${i}`, standing, verdict_text: null })) });
    expect(c.querySelector('[data-claims="confirmed"]')).toBeNull();
    expect(c.querySelectorAll('[data-claims="other"] li')).toHaveLength(4);
    expect(c.textContent).toContain('verdict unknown');
  });

  it('not named, and a bare block: words only, no link, nothing unprintable; no writing time is said', () => {
    const c = news({ state: 'not_named', run_id: null, claims: [], text: 'no stored news report names it. That is not proof of no bad news' }, true);
    expect(c.textContent).toBe('no stored news report names it. That is not proof of no bad news');
    expect(c.querySelector('a')).toBeNull();
    cleanup();
    expect(news({}).textContent).toBe('News claims on file (yours only)news report status unknown');
    cleanup();
    expect(news({ ...FUD, written: null }).textContent).toContain('report of 2026-12-21, writing time not on file');
  });
});
