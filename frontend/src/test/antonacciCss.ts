/* Source guards for the Antonacci tab's stylesheets (spec antonacci-dash rev 2 §6 WP-1 step 5). vitest loads no CSS and a
 * `.css?raw` import is empty, so the sheet is read from disk. These sheets are bundled with the tab's charts, which the
 * Watch List draws too: a selector that is not the tab's own would restyle that page. */
const fsMod: any = await import(/* @vite-ignore */ ('node:' + 'fs')); // eslint-disable-line @typescript-eslint/no-explicit-any
const fs = fsMod.default ?? fsMod;
const ROOT: string = (globalThis as any).process?.cwd?.() || '.'; // eslint-disable-line @typescript-eslint/no-explicit-any

const OWN = /^(\.ant-|\[data-ant-tone|:where\(\.ant-view\))/;
const NOWRAP_OK = /^\.ant-(num|pill)(?![\w-])/;
const MIN_REM = 0.75;
const MAX_PX = 40;
const ROOT_PX = 16;

/** Split on `sep` outside brackets and quotes. */
function split(s: string, sep: string): string[] {
  const out: string[] = [];
  let depth = 0; let quote = ''; let cur = '';
  for (const ch of s) {
    if (quote) { if (ch === quote) quote = ''; } else if (ch === '"' || ch === "'") quote = ch;
    else if (ch === '(' || ch === '[') depth += 1;
    else if (ch === ')' || ch === ']') depth -= 1;
    if (ch === sep && !depth && !quote) { out.push(cur); cur = ''; } else cur += ch;
  }
  return [...out, cur].map((x) => x.trim()).filter(Boolean);
}
/** The value with every `var(...)` taken out, its fallback included. */
function noVars(v: string): string {
  let out = '';
  for (let i = 0; i < v.length; i++) {
    if (!v.startsWith('var(', i)) { out += v[i]; continue; }
    let depth = 0;
    for (i += 3; i < v.length; i++) { if (v[i] === '(') depth += 1; else if (v[i] === ')' && --depth === 0) break; }
  }
  return out;
}

function ruleProblems(sel: string, body: string): string[] {
  const out: string[] = [];
  const sels = split(sel, ',');
  for (const s of sels) if (!OWN.test(s)) out.push(`selector "${s}" is not the tab's own`);
  for (const d of split(body, ';')) {
    const at = d.indexOf(':');
    const prop = d.slice(0, at).trim().toLowerCase();
    const val = d.slice(at + 1).trim();
    const say = (why: string) => out.push(`${sel} { ${d} }: ${why}`);
    if (prop === 'opacity') say('no opacity');
    if (/^(-webkit-)?(animation|transition)/.test(prop)) say('nothing moves');
    if (prop === 'white-space' && /nowrap/.test(val) && !sels.every((s) => NOWRAP_OK.test(s))) say('nowrap only on .ant-num and .ant-pill');
    if (/#[0-9a-f]{3,8}\b/i.test(noVars(val))) say('a hex colour outside a var() fallback');
    if (/^(min-)?(width|inline-size)$/.test(prop) && [...val.matchAll(/([\d.]+)px/g)].some((m) => Number(m[1]) > MAX_PX)) say(`a fixed width over ${MAX_PX}px`);
    if (prop === 'font-size' || prop === 'font') {
      const m = /(?:^|[\s(,])([\d.]+)(px|rem|em|%)/.exec(val);
      if (m && Number(m[1]) * (m[2] === 'px' ? 1 / ROOT_PX : m[2] === '%' ? 0.01 : 1) < MIN_REM) say(`type under ${MIN_REM}rem`);
      if (/\b(xx-small|x-small|small|smaller)\b/.test(val)) say(`type under ${MIN_REM}rem`);
    }
  }
  return out;
}

export function cssTextProblems(css: string): string[] {
  const src = css.replace(/\/\*[\s\S]*?\*\//g, '');
  if (!src.trim()) return ['the sheet is empty'];
  const out: string[] = [];
  const walk = (s: string) => {
    let i = 0;
    while (i < s.length) {
      const open = s.indexOf('{', i);
      if (open < 0) { if (s.slice(i).trim()) out.push(`not a rule: ${s.slice(i).trim().slice(0, 40)}`); return; }
      const head = s.slice(i, open).trim();
      let depth = 1; let j = open + 1;
      for (; j < s.length && depth; j++) { if (s[j] === '{') depth += 1; else if (s[j] === '}') depth -= 1; }
      if (depth) { out.push(`"${head}" is not closed`); return; }
      const body = s.slice(open + 1, j - 1);
      if (/^@(media|supports)\b/.test(head)) walk(body);
      else if (head.startsWith('@')) out.push(`${head}: not allowed here`);
      else out.push(...ruleProblems(head, body));
      i = j;
    }
  };
  walk(src);
  return out;
}

/** What is wrong in `src/styles/<file>`; [] = nothing. */
export function cssProblems(file: string): string[] {
  return cssTextProblems(fs.readFileSync(`${ROOT}/src/styles/${file}`, 'utf8'));
}
