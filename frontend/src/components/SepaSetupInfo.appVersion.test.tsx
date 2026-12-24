/* 📐 2026-12-24 (spec sepa_short_term v2.1 §4): the live cheat tabs and High Tight Flag keep what they do, and say
 * "This is the app's version. The book's is in SEPA Short Term". Negative cases marked N. */
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { SepaSetupInfoPanel } from './SepaSetupInfoPanel';
import { SepaSetupInfoBanner } from './SepaSetupInfoBanner';
import { APP_VERSION_NOTE } from '../lib/sepaShortTerm';
import type { SepaTab } from './SepaSetupTabs';

afterEach(cleanup);
const ON: SepaTab[] = ['low_cheat', 'mid_cheat', 'high_cheat', 'high_tight_flag'];
const OFF: SepaTab[] = ['vcp', 'bull_flag', 'peg', 'episodic_pivot', 'post_earnings_drift'];

describe('app-version note on the live setup tabs', () => {
  it('the three cheat tabs and High Tight Flag carry the note in the panel and the banner', () => {
    expect(APP_VERSION_NOTE).toBe("This is the app's version. The book's is in SEPA Short Term.");
    for (const t of ON) {
      render(<><SepaSetupInfoPanel activeTab={t} /><SepaSetupInfoBanner activeTab={t} /></>);
      expect(screen.getAllByTestId('setup-app-version-note').map((e) => e.textContent)).toEqual([APP_VERSION_NOTE, APP_VERSION_NOTE]);
      cleanup();
    }
  });
  it('N: other tabs carry no note, and each tab keeps its own entry rule', () => {
    for (const t of OFF) {
      render(<><SepaSetupInfoPanel activeTab={t} /><SepaSetupInfoBanner activeTab={t} /></>);
      expect(screen.queryByTestId('setup-app-version-note')).toBeNull();
      cleanup();
    }
    render(<SepaSetupInfoPanel activeTab="low_cheat" />);
    expect(screen.getByText('Buy 0.5% above current close when price is in the lower third of the handle range')).toBeTruthy();
  });
});
