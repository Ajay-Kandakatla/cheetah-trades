/* 📐 SEPA Short Term — the Rules / Playbook panel (spec v2.1 §4). Every rule and number is served; every UNMEASURED
 * number says so. Negative cases marked N. */
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import FX from './__fixtures__/sst_2026_12_24.json';
import { SstRulesPanel } from './SstRulesPanel';
import { parseRules, unmeasuredParams } from '../lib/sepaShortTerm';

const RULES = parseRules(JSON.parse(JSON.stringify(FX.rules)))!;
afterEach(cleanup);

describe('Rules / Playbook panel', () => {
  it('closed by default, shows the ruleset version and sha', () => {
    render(<SstRulesPanel rules={RULES} error={false} />);
    const t = screen.getByTestId('sst-rules-toggle');
    expect(t.getAttribute('aria-expanded')).toBe('false');
    expect(t.textContent).toContain(RULES.ruleset_version);
    expect(t.textContent).toContain(RULES.rules_sha.slice(0, 12));
    expect(screen.queryByTestId('sst-rule-SST-PP')).toBeNull();
  });
  it('every UNMEASURED number says so in words', () => {
    render(<SstRulesPanel rules={RULES} error={false} />);
    fireEvent.click(screen.getByTestId('sst-rules-toggle'));
    const u = unmeasuredParams(RULES);
    expect(u.length).toBeGreaterThan(10);
    for (const [rid, k] of u) {
      expect(screen.getByTestId(`sst-param-${rid}-${k}`).textContent).toContain('UNMEASURED — printed in no source');
    }
  });
  it('N: a BOOK or HOUSE number is never worded UNMEASURED; BOOK shows its page', () => {
    render(<SstRulesPanel rules={RULES} error={false} />);
    fireEvent.click(screen.getByTestId('sst-rules-toggle'));
    const stop = screen.getByTestId('sst-param-SST-F6-stop_max_pct');
    expect(stop.getAttribute('data-label')).toBe('BOOK');
    expect(stop.textContent).not.toContain('UNMEASURED');
    expect(stop.textContent).toMatch(/tlsw p\.\d+/);
    expect(screen.getByTestId('sst-param-SST-F2-buy_max_ext_pct').textContent).toContain('HOUSE');
  });
  it('every served rule is listed with its id@version and its own text', () => {
    render(<SstRulesPanel rules={RULES} error={false} />);
    fireEvent.click(screen.getByTestId('sst-rules-toggle'));
    for (const r of RULES.rules) {
      const el = screen.getByTestId(`sst-rule-${r.id}`);
      expect(el.textContent).toContain(`${r.id}@${r.version}`);
      expect(el.textContent).toContain(r.text);
    }
    expect(screen.getByTestId('sst-rule-SST-BT').textContent).toMatch(/our experimental metric, not a Minervini rule/);
  });
  it('N: a failed rules read is an error, not an empty ruleset', () => {
    render(<SstRulesPanel rules={null} error />);
    fireEvent.click(screen.getByTestId('sst-rules-toggle'));
    expect(screen.getByRole('alert').textContent).toMatch(/error, not an empty ruleset/);
  });
});
