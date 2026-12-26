/* 👀 The gate at the Watch route (2026-12-26, common_watch build contract §6). It decides between Common Watch and today's
 * 👀 Gajjala's Watch, which the page hands in as `legacy` and which is mounted only when it is drawn. `legacyHead` is the old
 * board's own description line: it goes where that board goes, so it never shows above the 👀 Watch List or while loading.
 *
 *   no answer yet                          one line
 *   off / owner only / junk / error / slow the old board alone, exactly as before
 *   on + ?view=gg                          the old board, under a link back
 *   on + ?focus=SYM on a Gajjala card      Common Watch, scrolled to it
 *   on + ?focus=SYM on none of his cards   the old board on SYM (an A+ tap never lands on nothing), under a link back
 *   on                                     Common Watch
 *
 * What ?focus= opens is decided once per name, on the first answer that can tell: a name leaving the list later never
 * swaps the board under him. */
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CommonWatchBoard } from './CommonWatchBoard';
import { useCommonWatch } from '../hooks/useCommonWatch';
import { GGW_FOCUS_PARAM } from '../lib/gajjalaWatch';
import { CW_HOME, CW_VIEW_GG, CW_VIEW_PARAM, CW_WORDS, cwFocusId } from '../lib/commonWatch';

export function CommonWatchGate({ legacy, legacyHead = null }: { legacy: ReactNode; legacyHead?: ReactNode }) {
  const [params] = useSearchParams();
  const gg = params.get(CW_VIEW_PARAM) === CW_VIEW_GG;
  const focus = (params.get(GGW_FOCUS_PARAM) || '').trim().toUpperCase() || null;
  const decided = useRef<{ focus: string; here: boolean } | null>(null);
  const [live, setLive] = useState(true);
  const { phase, data, failed } = useCommonWatch(live);
  if (data && focus && decided.current?.focus !== focus) decided.current = { focus, here: cwFocusId(data, focus) != null };
  if (!focus) decided.current = null;                  // the same tap later is decided again
  const old = gg || (!!focus && !decided.current?.here);
  /* the old board has its own reads: this page asks nothing while it is on screen */
  useEffect(() => setLive(phase !== 'on' || !old), [phase, old]);
  if (phase === 'off') return <>{legacyHead}{legacy}</>;
  if (phase !== 'on') return <p className="cw-loading" data-testid="cw-loading">{CW_WORDS.loading}</p>;
  if (old) {
    return (
      <>
        <p className="cw-back"><Link to={CW_HOME} data-testid="cw-back">{CW_WORDS.back}</Link></p>
        {legacyHead}
        {legacy}
      </>
    );
  }
  return <CommonWatchBoard data={data} failed={failed} focus={focus} />;
}

export default CommonWatchGate;
