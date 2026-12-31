import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import { publishCachedUser } from '../hooks/userCache';
import { LukSectorUndercuts } from './LukSectorUndercuts';
import type { CurrentUser } from '../hooks/useUser';
const row={symbol:'SNOW',sector:'Technology',sector_tier:'mediocre',beta:1.9,high_beta_categories:['b15'],
  as_of:'2026-12-30',close:306.89,phase:'early_expansion',ema:[{span:9,value:297.82,slope_pct:3.15},{span:21,value:292.76,slope_pct:1.85},{span:50,value:295.57,slope_pct:.42}],
  spread_pct:1.65,tight_pct:1.38,tight_day:'2026-12-29',prior_spread_pct:4.72,prior_spread_day:'2026-12-15',
  events:[{kind:'pivot',level:263.84,pivot_day:'2026-11-17',known_day:'2026-11-19',sweep_day:'2026-12-11',sweep_low:262.36,reclaim_day:'2026-12-11',reclaim_close:265,reclaim_spread_pct:5.15,held_close_sessions:12,next_close_day:'2026-12-14',next_close:278.1}]};
const body={state:'ready',as_of:'2026-12-30',reference_day:'2026-12-31',rotation_as_of:'2026-12-30',total:100,read:80,unknown:20,beta_rated:70,matched:1,total_matches:2,rows:[row]};
afterEach(()=>{publishCachedUser(null);vi.unstubAllGlobals()});
it('opens dedicated Luk Undercut route and renders evidence; optional high-beta filter stays separate',async()=>{
  publishCachedUser({is_primary_admin:true} as CurrentUser);
  const f=vi.fn(async()=>({ok:true,json:async()=>body}));vi.stubGlobal('fetch',f);
  render(<MemoryRouter initialEntries={['/chart-maps?tab=luk&sub=undercut&uc_read=early_recovery']}><LukSectorUndercuts scope="long"/></MemoryRouter>);
  await screen.findByText('Early recovery · daily research');
  await screen.findByText(/High beta \(b15\)/);
  expect(screen.getByText(/known 2026-11-19/)).toBeInTheDocument();
  expect(screen.getByText(/not a Luk A\+/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('checkbox',{name:'High beta only'}));
  await waitFor(()=>expect(f.mock.calls.some(c=>String((c as unknown[])[0]).includes('high_beta=true'))).toBe(true));
  expect(f.mock.calls.every(c=>String((c as unknown[])[0]).includes('/chart-maps/luk/early-recovery'))).toBe(true);
});
