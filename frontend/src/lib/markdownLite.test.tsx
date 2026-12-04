/* markdownLite — legacy pin + rich mode (2026-12-04, SPEC news-fud §3.3, WP fe-markdown).
 * Ajay 2026-12-04: "Push this to our app and share the link with me on the app.. I wanna check it out the new time
 * to time on the app". The 🧾 News FUD check reports render through the app's ONE markdown renderer in an opt-in
 * `rich` mode. The legacy literal below was captured from the UNEDITED file before the rich mode was written.
 * REAL excerpts are copied verbatim from eod-audits/news/*.md (file:line in each test name).
 * NEGATIVES: no rich element without `rich`; no anchor for any non-https / userinfo / relative target; HTML is text;
 * odd inputs never throw. */
import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { MarkdownLite, safeHref } from './markdownLite';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

const rich = (text: unknown) => render(<MarkdownLite rich text={text as string} />).container;
const plain = (text: string) => render(<MarkdownLite text={text} />).container;

const LEGACY_TEXT = [
  'A plain paragraph with **bold** and `code span` inside.',
  '## Second heading',
  '### Third heading',
  '- bullet one',
  '* bullet **two**',
  '',
  '```',
  'const x = 1;',
  '```',
  '| a | b |',
  '|---|---|',
  '| 1 | 2 |',
  'See [x](https://a.b) and https://www.cisa.gov/a?b=1 now.',
  '#### h',
  '1. x',
  '---',
].join('\n');

// container.innerHTML of LEGACY_TEXT, captured from the file BEFORE the 2026-12-04 edit.
const LEGACY_HTML = `<p style="margin: 0.15rem 0px; line-height: 1.5;"><span><span>A plain paragraph with </span><strong>bold</strong><span> and </span></span><code style="background: rgba(255, 255, 255, 0.08); padding: 1px 4px; border-radius: 3px; font-family: ui-monospace, monospace; font-size: 0.86em;">code span</code><span><span> inside.</span></span></p><h3 style="margin: 0.5rem 0px 0.2rem; font-size: 1rem;"><span><span>Second heading</span></span></h3><h4 style="margin: 0.5rem 0px 0.2rem; font-size: 0.94rem;"><span><span>Third heading</span></span></h4><ul style="margin: 0.2rem 0px 0.3rem 1rem; padding: 0px;"><li style="margin-bottom: 1px; line-height: 1.45;"><span><span>bullet one</span></span></li><li style="margin-bottom: 1px; line-height: 1.45;"><span><span>bullet </span><strong>two</strong><span></span></span></li></ul><div style="height: 4px;"></div><pre style="background: rgba(0, 0, 0, 0.35); border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 4px; padding: 0.5rem 0.7rem; margin: 0.3rem 0px; overflow-x: auto; font-family: ui-monospace, monospace; font-size: 0.78rem; line-height: 1.45; color: rgb(207, 207, 212);">const x = 1;</pre><p style="margin: 0.15rem 0px; line-height: 1.5;"><span><span>| a | b |</span></span></p><p style="margin: 0.15rem 0px; line-height: 1.5;"><span><span>|---|---|</span></span></p><p style="margin: 0.15rem 0px; line-height: 1.5;"><span><span>| 1 | 2 |</span></span></p><p style="margin: 0.15rem 0px; line-height: 1.5;"><span><span>See [x](https://a.b) and https://www.cisa.gov/a?b=1 now.</span></span></p><p style="margin: 0.15rem 0px; line-height: 1.5;"><span><span>#### h</span></span></p><p style="margin: 0.15rem 0px; line-height: 1.5;"><span><span>1. x</span></span></p><p style="margin: 0.15rem 0px; line-height: 1.5;"><span><span>---</span></span></p>`;

// 2026-12-03.md:49-53 — the evidence table
const EVIDENCE_TABLE = "| Source | What it says | Date | Link | Opened? |\n|---|---|---|---|---|\n| ONCD / NSA / CISA joint statement (cisa.gov) | \"American SI companies have disclosed discoveries that impact the security of some cryptography currently in use\" · \"do not present an immediate and widespread threat\" · \"expeditiously upgrade our digital infrastructure\" · cites EO 14412. Names no company, algorithm, coin, qubit or quantum computer. | Released 2026-12-02, no time on page | https://www.cisa.gov/news-events/news/joint-statement-recent-advances-cryptographic-and-cybersecurity-capabilities | Yes |\n| NSA press release 4662430 | Per press: \"immediately accelerate\" PQC for National Security Systems; \"a significant threat to cryptographic systems protecting sensitive information\"; prioritize CNSA 2.0; \"Adversaries are already collecting encrypted information to decrypt once the capabilities become available.\" | 2026-12-02 | https://www.nsa.gov/Press-Room/Press-Releases-Statements/Press-Release-View/Article/4662430/nsa-advises-immediate-transition-to-post-quantum-cryptography-to-protect-nation/ | No (HTTP 403) |\n| Eight-company statement: Amazon, Anthropic, Apple, Cloudflare, Google, Microsoft, OpenAI, Oracle (openai.com) | Backs NIST PQC and urges migration \"as soon as possible\". Does not say what was found. No RSA, elliptic curves, Bitcoin, crypto or AI. | 2026-12-02 | https://openai.com/index/joint-statement-post-quantum-cryptography/ | Yes |";
// 2026-12-03.md:98-103 — ordered list with "Source:" continuation lines
const OL_CONT = "1. The primary text describes no break. It says \"do not present an immediate and widespread threat\" and names no algorithm, coin or qubit count.\n   Source: cisa.gov joint statement, 2026-12-02 (opened).\n2. The hardware is far short of what an attack needs. Google's ECDLP-256 estimate is \"fewer than 500,000 physical qubits\", and Willow has 105, a gap of about 4,762x (MINE: 500,000 / 105).\n   Sources: Google Research 2026-03-31; Google Willow blog 2024-12-09.\n3. On the advisory day itself, the tape barely moved. On 12-02 MSTR closed -1.7% (83.97 vs 85.39) on 0.58x its 20-day volume, and BTC-USD closed -1.3% on 0.69x.\n   Source: Yahoo chart endpoint https://query1.finance.yahoo.com/v8/finance/chart/MSTR?range=1mo&interval=1d, fetched 2026-12-03 13:34 ET; % and relative volume MINE. The run (Massive 5-min bars, vol.json) has MSTR 12-02 at -1.66% on 0.60x its 20-session RTH average; the 0.58x is Yahoo's full-day volume basis.";
// 2026-12-03.md:148-153 — nested bullets
const NESTED = "- **Toward MOSTLY_FUD:** if the NSA release, once it can be opened, does not contain \"immediately accelerate\" or \"significant threat\". Also if the cisa.gov page is withdrawn, or edited to remove the \"impact the security of some cryptography\" line.\n- **The \"nothing says Bitcoin or ECC is broken\" part would flip on any of these:**\n  - a primary source (NSA, CISA or NIST release, or the discovering company's paper on arXiv or IACR ePrint) naming ECDSA, secp256k1 or elliptic curves as broken\n  - a demonstrated key recovery on a real 256-bit curve\n  - a disclosed attack that needs far fewer resources than Google's ~1,200 logical / under 500,000 physical qubits\n  - Bitcoin developers announcing an emergency soft fork or a coin freeze";
// 2026-12-04.md:8-13 — bullets nested under an ordered item
const OL_UL = "1. **Real:** Moody's cut Nike to A3 / Prime-2 (c8, MOSTLY_REAL: Reuters 2026-12-03 21:34 ET and CNBC 21:48 ET quote Moody's; Moody's own release was not opened, 403). The crypto sell-off and record ETF exits are real (c2: BTC two-year low ~$50,861 per Reuters 2026-12-03; -$715.61M ETF outflow on 12-03 per SoSoValue via Bloomingbit). The NSA post-quantum advisory (c5), the quantum and cyber rally (c6) and the Bitcoin developers' pushback (c7) are also real.\n2. **FUD or overstated:**\n   - \"Bitcoin's secp256k1 is broken\": no primary source names secp256k1 or Bitcoin (c5).\n   - OpenAI's ~20% Q4 miss (c1, MIXED) is one WSJ scoop that Reuters \"could not immediately verify\". The \"$750B of compute in question\" and \"IPO pushed to 2027\" lines are unsupported (c1).\n   - The \"18-month Blackwell ban\" is in no bill text (c4, MIXED).\n   - The short report's LTV figures are Bear Cave estimates, and no big press carried it (c3).";
// 2026-12-03_evening.md:1094-1098 — a continuation after nested items
const CAVEATS = "- **The rising / declining word rule is MINE**, not a house threshold:\n  - rising if the 12-02 last-hour ratio and today's 09:30–17:30 ratio (premarket if that is null) are both above 1;\n  - declining if both are below 1;\n  - otherwise mixed (a null input counts as mixed).\n  The section 3 \"before\" word is also MINE.";
// 2026-12-03_evening.md:3 — a relative link
const REL_LINK = "Ask: \"Any other new FUD news\" (stories new since the 13:25 ET report, [../2026-12-03.md](../2026-12-03.md)).";
// 2026-12-03.md:159 — two bold spans
const BOLD_LINE = "**Label: MOSTLY_FUD** · **Verdict: REAL_EVENT_OVERSTATED**";

const EVIL_LINKS = [
  '[x](javascript:alert(1))',
  '[x](JaVaScRiPt:alert(1))',
  '[x](data:text/html,<b>)',
  '[x](vbscript:x)',
  '[x](http://a.b)',
  '[x](//evil.com)',
  '[x](https://user:pw@evil.com)',
  'http://a.b',
  'javascript:alert(1)',
];

describe('legacy mode (rich absent) — DOM-identical to the pre-edit renderer', () => {
  it('innerHTML equals the literal captured before the edit', () => {
    expect(plain(LEGACY_TEXT).innerHTML).toBe(LEGACY_HTML);
  });
  it('rich={false} is the same as absent', () => {
    expect(render(<MarkdownLite text={LEGACY_TEXT} rich={false} />).container.innerHTML).toBe(LEGACY_HTML);
  });
  it('N: a table, a link, a bare URL, ####, 1. and --- make no rich element', () => {
    const c = plain(LEGACY_TEXT);
    for (const sel of ['table', 'a', 'h5', 'ol', 'hr', '.mdl-rich']) expect(c.querySelector(sel)).toBeNull();
  });
  it('the same text in rich mode does make them', () => {
    const c = rich(LEGACY_TEXT);
    expect(c.querySelector('.mdl-rich')).not.toBeNull();
    for (const sel of ['table', 'a', 'h5', 'ol', 'hr', 'h3', 'h4', 'ul', 'pre', 'code', 'strong']) {
      expect(c.querySelector(sel), sel).not.toBeNull();
    }
  });
});

describe('rich mode — real report excerpts', () => {
  it('evidence table 2026-12-03.md:49-53: 5 header cells, 3 body rows, the bare URL cell is an anchor', () => {
    const c = rich(EVIDENCE_TABLE);
    const wrap = c.querySelector('.mdl-table-wrap');
    expect(wrap).not.toBeNull();
    const table = wrap!.querySelector('table.mdl-table')!;
    expect(table.querySelectorAll('thead th')).toHaveLength(5);
    expect(table.querySelectorAll('tbody tr')).toHaveLength(3);
    expect(c.querySelectorAll('table')).toHaveLength(1);
    const a = table.querySelector('tbody tr:first-child td:nth-child(4) a')!;
    expect(a.getAttribute('href')).toBe('https://www.cisa.gov/news-events/news/joint-statement-recent-advances-cryptographic-and-cybersecurity-capabilities');
    expect(a.textContent).toBe('cisa.gov ↗');
    expect(table.querySelectorAll('a')).toHaveLength(3);
    expect(table.querySelector('tbody tr:nth-child(2) td:nth-child(5)')!.textContent).toBe('No (HTTP 403)');
  });

  it('ordered list with continuations 2026-12-03.md:98-103: one <ol>, 3 <li>, each "Source" line inside its item', () => {
    const c = rich(OL_CONT);
    expect(c.querySelectorAll('ol')).toHaveLength(1);
    const lis = c.querySelectorAll('ol > li');
    expect(lis).toHaveLength(3);
    lis.forEach((li) => {
      const cont = li.querySelector(':scope > .mdl-cont');
      expect(cont).not.toBeNull();
      expect(cont!.textContent).toMatch(/^Sources?:/);
    });
    expect(c.querySelector('ol')!.getAttribute('start')).toBe('1');
    expect(c.querySelectorAll('p')).toHaveLength(0);
    // the comma after the Yahoo URL stays outside the anchor
    const a = lis[2].querySelector('a')!;
    expect(a.getAttribute('href')).toBe('https://query1.finance.yahoo.com/v8/finance/chart/MSTR?range=1mo&interval=1d');
    expect(lis[2].textContent).toContain('query1.finance.yahoo.com ↗, fetched 2026-12-03 13:34 ET');
  });

  it('nested bullets 2026-12-03.md:148-153: 2 items, the second holds a list of 4', () => {
    const c = rich(NESTED);
    const root = c.querySelector('.mdl-rich > ul')!;
    expect(root.querySelectorAll(':scope > li')).toHaveLength(2);
    const child = root.querySelector(':scope > li:nth-child(2) > ul')!;
    expect(child.querySelectorAll(':scope > li')).toHaveLength(4);
    expect(root.querySelector(':scope > li:first-child ul')).toBeNull();
    expect(c.querySelectorAll('strong')).toHaveLength(2);
  });

  it('bullets under an ordered item 2026-12-04.md:8-13: one <ol> with 2 <li>; item 2 holds one <ul> with 4 <li>', () => {
    const c = rich(OL_UL);
    expect(c.querySelectorAll('ol')).toHaveLength(1);
    const lis = c.querySelectorAll('ol > li');
    expect(lis).toHaveLength(2);
    expect(lis[0].querySelector('ul')).toBeNull();
    const uls = lis[1].querySelectorAll(':scope > ul');
    expect(uls).toHaveLength(1);
    expect(uls[0].querySelectorAll(':scope > li')).toHaveLength(4);
    expect(c.querySelectorAll('.mdl-rich > ul')).toHaveLength(0);
  });

  it('caveats 2026-12-03_evening.md:1094-1098: the continuation after nested items joins the outer item', () => {
    const c = rich(CAVEATS);
    const root = c.querySelector('.mdl-rich > ul')!;
    const outer = root.querySelectorAll(':scope > li');
    expect(outer).toHaveLength(1);
    const nested = outer[0].querySelector(':scope > ul')!;
    expect(nested.querySelectorAll(':scope > li')).toHaveLength(3);
    const cont = outer[0].querySelector(':scope > .mdl-cont')!;
    expect(cont.textContent).toBe('The section 3 "before" word is also MINE.');
    // N: not inside the nested list, and after it
    expect(nested.querySelector('.mdl-cont')).toBeNull();
    expect(nested.compareDocumentPosition(cont) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('two bold spans 2026-12-03.md:159', () => {
    const c = rich(BOLD_LINE);
    const s = c.querySelectorAll('strong');
    expect(s).toHaveLength(2);
    expect(s[0].textContent).toBe('Label: MOSTLY_FUD');
    expect(s[1].textContent).toBe('Verdict: REAL_EVENT_OVERSTATED');
  });

  it('relative link 2026-12-03_evening.md:3: the label prints, N: no anchor, target not printed', () => {
    const c = rich(REL_LINK);
    expect(c.querySelector('a')).toBeNull();
    expect(c.textContent).toBe('Ask: "Any other new FUD news" (stories new since the 13:25 ET report, ../2026-12-03.md).');
  });

  it('snake_case is not italic: text identical, N: no <em>', () => {
    const s = 'today_pm_x=2.58, today_so_far_x=2.71';
    const c = rich(s);
    expect(c.querySelector('em')).toBeNull();
    expect(c.textContent).toBe(s);
    expect(rich('a *b* c _d_ e').querySelector('em, i')).toBeNull();
  });

  it('headings: #/## → h3, ### → h4, #### → h5.mdl-h5, #####/###### → h6', () => {
    const c = rich('# a\n## b\n### c\n#### d\n##### e\n###### f\n####### g');
    expect(c.querySelectorAll('h3')).toHaveLength(2);
    expect(c.querySelectorAll('h4')).toHaveLength(1);
    expect(c.querySelector('h5.mdl-h5')!.textContent).toBe('d');
    expect(c.querySelectorAll('h6')).toHaveLength(2);
    expect(c.querySelector('p')!.textContent).toBe('####### g');
  });

  it('rules: ---, ***, ___ → hr; N: -- and a bullet are not', () => {
    const c = rich('---\n***\n  ___  \n--\n- x');
    expect(c.querySelectorAll('hr.mdl-hr')).toHaveLength(3);
    expect(c.querySelectorAll('ul > li')).toHaveLength(1);
  });

  it('ordered list keeps its first number (start) and accepts "1)"', () => {
    const c = rich('3. three\n4) four');
    const ol = c.querySelector('ol')!;
    expect(ol.getAttribute('start')).toBe('3');
    expect(ol.querySelectorAll('li')).toHaveLength(2);
  });

  it('escaped pipe is a literal pipe; short rows padded, extra cells kept', () => {
    const c = rich('| a | b | c |\n|---|:---:|---:|\n| x \\| y | 2 |\n| 1 | 2 | 3 | 4 |');
    const rows = c.querySelectorAll('tbody tr');
    expect(rows[0].querySelectorAll('td')).toHaveLength(3);
    expect(rows[0].querySelector('td')!.textContent).toBe('x | y');
    expect(rows[1].querySelectorAll('td')).toHaveLength(4);
  });
});

describe('rich mode — anchors', () => {
  it('href is the https URL, target _blank, rel noopener noreferrer, class mdl-link', () => {
    const c = rich('See [CISA](https://www.cisa.gov/a?b=1#c) today.');
    const a = c.querySelector('a')!;
    expect(a.getAttribute('href')).toBe('https://www.cisa.gov/a?b=1#c');
    expect(a.getAttribute('target')).toBe('_blank');
    expect(a.getAttribute('rel')).toBe('noopener noreferrer');
    expect(a.className).toBe('mdl-link');
    expect(a.textContent).toBe('CISA');
    expect(c.textContent).toBe('See CISA today.');
  });

  it('a bare URL shows its hostname without www. + ↗, full URL in title', () => {
    const a = rich('at https://www.reuters.com/markets/x-2026-12-03/ now').querySelector('a')!;
    expect(a.textContent).toBe('reuters.com ↗');
    expect(a.getAttribute('title')).toBe('https://www.reuters.com/markets/x-2026-12-03/');
    expect(a.getAttribute('rel')).toBe('noopener noreferrer');
    expect(a.getAttribute('target')).toBe('_blank');
  });

  it.each([',', ';', ')', '.', ':', '!', '?'])('trailing "%s" stays outside the anchor', (p) => {
    const text = p === ')' ? '(see https://a.example.com/x)' : `see https://a.example.com/x${p} next`;
    const c = rich(text);
    const a = c.querySelector('a')!;
    expect(a.getAttribute('href')).toBe('https://a.example.com/x');
    expect(c.textContent).toBe(text.replace('https://a.example.com/x', 'a.example.com ↗'));
  });

  it('a balanced ")" inside the URL is kept', () => {
    const a = rich('https://en.wikipedia.org/wiki/A_(b)').querySelector('a')!;
    expect(a.getAttribute('href')).toBe('https://en.wikipedia.org/wiki/A_(b)');
  });

  it('a link inside bold is still an anchor inside <strong>', () => {
    const c = rich('**see https://nist.gov/x**');
    expect(c.querySelector('strong > a')!.getAttribute('href')).toBe('https://nist.gov/x');
  });
});

describe('N — security: zero anchors', () => {
  it.each(EVIL_LINKS)('%s → no <a>', (s) => {
    for (const text of [s, `- ${s}`, `| h |\n|---|\n| ${s} |`, `**${s}**`]) {
      const c = rich(text);
      expect(c.querySelector('a'), text).toBeNull();
    }
  });
  it('a markdown link to a bad target prints the LABEL, not the target', () => {
    const c = rich('[click me](javascript:alert(1))');
    expect(c.textContent).not.toContain('javascript');
    expect(c.textContent).toContain('click me');
  });
  it('N: no element carries a javascript: or data: attribute anywhere', () => {
    const c = rich(EVIL_LINKS.join('\n'));
    c.querySelectorAll('*').forEach((el) => {
      for (const at of Array.from(el.attributes)) expect(at.value.toLowerCase()).not.toMatch(/javascript:|data:|vbscript:/);
    });
  });
});

describe('N — HTML is text', () => {
  const PAYLOADS = ['<script>alert(1)</script>', '<img src=x onerror=alert(1)>', '<iframe src=x>'];
  it.each(PAYLOADS)('%s in a paragraph, a list item, a table cell and a link label', (h) => {
    const texts = [
      `before ${h} after`,
      `- ${h}`,
      `1. ${h}`,
      `| a |\n|---|\n| ${h} |`,
      `[${h}](https://a.example.com)`,
      `## ${h}`,
    ];
    for (const t of texts) {
      const c = rich(t);
      expect(c.querySelector('script, img, iframe'), t).toBeNull();
      expect(c.textContent, t).toContain(h);
    }
  });
});

describe('safeHref', () => {
  it('accepts an https URL and returns url.href', () => {
    expect(safeHref('https://www.cisa.gov/a?b=1#c')).toBe('https://www.cisa.gov/a?b=1#c');
    expect(safeHref('https://A.Example.com')).toBe('https://a.example.com/');
  });
  it('trims surrounding whitespace (accepted)', () => {
    expect(safeHref(' https://a.b')).toBe('https://a.b/');
    expect(safeHref('https://a.b\n')).toBe('https://a.b/');
  });
  it.each([
    'javascript:alert(1)', 'JaVaScRiPt:alert(1)', 'data:text/html,<b>', 'vbscript:x', 'http://a.b', '//evil.com',
    'https://user:pw@evil.com', 'https://user@evil.com', 'https://:pw@evil.com', '', '   ', 'https://',
    'https://a.b/x\ny', 'https://a.b/x y', 'https://a.b/\tx', 'https://a.b/\u0000', 'ftp://a.b', '../2026-12-03.md',
    'mailto:a@b.c',
  ])('N: %j → null', (s) => {
    expect(safeHref(s)).toBeNull();
  });
  it.each([null, undefined, 42, {}, [], true])('N: non-string %j → null', (v) => {
    expect(safeHref(v as unknown)).toBeNull();
  });
});

describe('N — odd input never throws', () => {
  it('a pipe line with no separator is an ordinary paragraph', () => {
    const c = rich('| a | b |\n| c | d |');
    expect(c.querySelector('table')).toBeNull();
    expect(c.querySelectorAll('p')).toHaveLength(2);
  });
  it('a ragged table renders without throwing', () => {
    const c = rich('| a | b | c |\n|---|---|---|\n| 1 |\n|\n| 1 | 2 | 3 | 4 | 5 |\n||||');
    expect(c.querySelectorAll('tbody tr')).toHaveLength(4);
    expect(c.querySelectorAll('tbody tr')[0].querySelectorAll('td')).toHaveLength(3);
  });
  it('a 40 KB input renders without throwing', () => {
    const block = `${EVIDENCE_TABLE}\n\n${OL_UL}\n\n${CAVEATS}\n${BOLD_LINE}\n`;
    let big = '';
    while (big.length < 40_000) big += block;
    expect(() => rich(big)).not.toThrow();
    expect(rich(big).querySelectorAll('table').length).toBeGreaterThan(5);
  });
  it('odd list shapes and an unclosed fence do not throw', () => {
    for (const t of ['    - deep first\n- shallow\n  cont\n      - deeper\n1. x\n- y\n   cont', '```\nnever closed', '-\n- \n1.', '  orphan indented']) {
      expect(() => rich(t)).not.toThrow();
    }
  });
  it.each([null, undefined, 7, {}])('text %j in rich mode renders an empty .mdl-rich', (v) => {
    const c = rich(v);
    const box = c.querySelector('.mdl-rich');
    expect(box).not.toBeNull();
    expect(box!.childNodes).toHaveLength(0);
  });
});

describe('source guards', () => {
  it('markdownLite.tsx: no raw-HTML injection, keeps rel="noopener noreferrer", imports its css', async () => {
    const src = await readSource('src/lib/markdownLite.tsx');
    expect(src).not.toContain('dangerouslySetInnerHTML');
    expect(src).not.toContain('innerHTML');
    expect(src).toContain('rel="noopener noreferrer"');
    expect(src).toContain("import '../styles/markdownLite.css'");
  });
  it('markdownLite.css: the scroll box and the wrap rule', async () => {
    const css = await readSource('src/styles/markdownLite.css');
    expect(css).toContain('overflow-x: auto');
    expect(css).toContain('overflow-wrap: anywhere');
    expect(css).toMatch(/\.mdl-cont\s*\{\s*display:\s*block;/);
  });
});
