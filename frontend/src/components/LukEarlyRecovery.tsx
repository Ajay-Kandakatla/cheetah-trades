import { useEffect, useState } from 'react';
import { API } from '../lib/apiBase';
import { PatternChart } from './PatternChart';
import { SymbolLink } from './SymbolLink';
import type { CmTile } from '../lib/chartMaps';

type Event={kind:string; level:number; pivot_day:string; known_day:string; sweep_day:string; sweep_low:number; reclaim_day:string; reclaim_close:number;reclaim_spread_pct:number;held_close_sessions:number;next_close_day:string|null;next_close:number|null};
type Row={symbol:string; sector:string|null; sector_tier:string|null; beta:number|null; high_beta_categories:string[]|null;
  as_of:string; close:number; phase:string; ema:{span:number;value:number;slope_pct:number}[];
  spread_pct:number; tight_pct:number; tight_day:string; prior_spread_pct:number; prior_spread_day:string; events:Event[]};
type Payload={state:string;reason?:string;as_of?:string;reference_day?:string;rotation_as_of?:string;total?:number;read?:number;
  unknown?:number;beta_rated?:number;matched?:number;total_matches?:number;rules?:Record<string,number>;coverage?:Record<string,number>;rows?:Row[]};
const PAGE=40;
const fmt=(x:number)=>x.toFixed(2);
async function get<T>(q:string):Promise<T>{
  const r=await fetch(API+'/chart-maps/luk/early-recovery?'+q,{credentials:'include',cache:'no-store'});
  if(!r.ok)throw Error('Recovery cache unavailable ('+r.status+')');
  return r.json();
}
function Chart({r}:{r:Row}){
  const [chart,setChart]=useState<Pick<CmTile,'bars'|'curves'>|null>(null);
  const [error,setError]=useState('');
  useEffect(()=>{let active=true;get<{as_of?:string;chart:Pick<CmTile,'bars'|'curves'>|null}>('symbol='+encodeURIComponent(r.symbol))
    .then(x=>{if(active){if(x.as_of!==r.as_of){setError('Chart date changed. Refresh saved results.');return;}setChart(x.chart);if(!x.chart)setError('No current cached chart.')}})
    .catch(e=>{if(active)setError(String(e))});return()=>{active=false}},[r.symbol,r.as_of]);
  return error?<p role="alert">{error}</p>:chart?<PatternChart chartOnly height={350} tile={{...chart,symbol:r.symbol,
    href:'/sepa/'+encodeURIComponent(r.symbol),bands:[],lines:r.events.filter(e=>e.kind==='pivot').map(e=>({price:e.level,label:'Reclaimed '+fmt(e.level)+' (known '+e.known_day+')',tone:'neutral'})),markers:r.events.filter(e=>e.kind==='pivot').flatMap(e=>[{date:e.sweep_day,label:'Sweep',price:e.sweep_low},{date:e.reclaim_day,label:'Reclaim',price:e.reclaim_close}]),stats:[],why:"Daily recovery observation"}}/>:<p>Reading saved daily chart…</p>;
}
function Card({r}:{r:Row}){
  const [open,setOpen]=useState(false);
  return <article style={{border:'1px solid var(--border,#293141)',padding:12,marginBottom:10}}>
    <h3><SymbolLink symbol={r.symbol}/> · {r.phase.replace('_',' ')}</h3>
    <p>{r.sector??'Sector unknown'} · {r.sector_tier??'Tier unknown'} · β {r.beta==null?'unknown':fmt(r.beta)}
      {' · '}{r.high_beta_categories==null?'High beta unknown':r.high_beta_categories.length?'High beta ('+r.high_beta_categories.join(', ')+')':'Outside reconstructed high-beta union'}</p>
    <p>Closed {r.as_of} · ${fmt(r.close)} · spread {fmt(r.prior_spread_pct)}% ({r.prior_spread_day}) → {fmt(r.tight_pct)}% ({r.tight_day}) → {fmt(r.spread_pct)}%</p>
    <p>{r.ema.map(e=>'EMA'+e.span+' $'+fmt(e.value)+' (5-session slope '+fmt(e.slope_pct)+'%)').join(' · ')}</p>
    <ul>{r.events.map(e=><li key={e.kind+e.pivot_day+e.sweep_day}>{e.kind} ${fmt(e.level)} known {e.known_day} (level {e.pivot_day}); swept {e.sweep_day} to ${fmt(e.sweep_low)}; closed reclaim {e.reclaim_day} at ${fmt(e.reclaim_close)} · spread {fmt(e.reclaim_spread_pct)}% at reclaim · {e.held_close_sessions} later closes held{e.next_close_day&&e.next_close!=null?' (next '+e.next_close_day+' $'+fmt(e.next_close)+')':''}</li>)}</ul>
    <button onClick={()=>setOpen(x=>!x)} aria-expanded={open}>{open?'Hide':'Show'} daily chart (up to one year)</button>
    {open&&<Chart r={r}/>}
  </article>;
}
export function LukEarlyRecovery(){
  const [scope,setScope]=useState<'preferred'|'all'>('preferred');
  const [onlyBeta,setOnlyBeta]=useState(false);
  const [page,setPage]=useState(0);const [result,setResult]=useState<Payload|null>(null);
  const [error,setError]=useState('');const [refresh,setRefresh]=useState(0);
  useEffect(()=>{let active=true,timer:number|undefined;setResult(null);setError('');
    const read=async()=>{try{const r=await get<Payload>('scope='+scope+'&high_beta='+(onlyBeta?'true':'false')+'&offset='+page*PAGE+'&limit='+PAGE);
      if(!active)return;setResult(r);if(r.state==='warming')timer=window.setTimeout(read,10000);
    }catch(e){if(active)setError(String(e))}};read();return()=>{active=false;if(timer)clearTimeout(timer)};
  },[scope,onlyBeta,page,refresh]);
  return <section aria-label="Luk early recovery"><h2>Early recovery · daily research</h2>
    <p>Recent known-level undercut and close reclaim, followed by rising, compressed 9/21/50 EMAs or early expansion. No strict EMA stack required. Unmeasured; not a Luk A+, trade or alert.</p>
    <div><button aria-pressed={scope==='preferred'} onClick={()=>{setScope('preferred');setPage(0)}}>Leading / mediocre</button>
      <button aria-pressed={scope==='all'} onClick={()=>{setScope('all');setPage(0)}}>All sectors (including unknown)</button>
      <label><input type="checkbox" checked={onlyBeta} onChange={e=>{setOnlyBeta(e.target.checked);setPage(0)}}/> High beta only</label> <button onClick={()=>setRefresh(n=>n+1)}>Refresh saved results</button></div>
    {error&&<p role="alert">{error}</p>}
    {!result&&!error&&<p>Loading saved results…</p>}
    {result?.state==='warming'&&<p role="status">Reading active-stock saved daily bars; no new market-data scan. This may take minutes.</p>}
    {result?.state==='unavailable'&&<p role="alert">{result.reason??'Saved data unavailable'}</p>}
    {result?.state==='off'&&<p>Early recovery is unavailable.</p>}
    {result?.state==='ready'&&<>
      <p>Closed through {result.as_of} · active-stock reference {result.reference_day} · sector snapshot {result.rotation_as_of??'unknown'} · {result.read}/{result.total} evaluated · {result.unknown} unknown · {result.beta_rated} beta rated · {result.matched} of {result.total_matches} matches (scope only filters display).</p>
      <details><summary>Research parameters and coverage</summary><pre>{JSON.stringify({rules:result.rules,coverage:result.coverage},null,2)}</pre></details>
      <p>Beta from cached SPY and market-wide rated stocks, not a trade/size authorization. Charts use cached completed daily bars.</p>
      {result.rows?.map(r=><Card key={r.symbol} r={r}/>)}
      {!result.rows?.length&&<p>No matching research candidates in this display scope. Check all sectors and coverage.</p>}
      <button disabled={page===0} onClick={()=>setPage(v=>v-1)}>Previous</button> Page {page+1} <button disabled={(page+1)*PAGE>=(result.matched??0)} onClick={()=>setPage(v=>v+1)}>Next</button>
    </>}
  </section>
}
