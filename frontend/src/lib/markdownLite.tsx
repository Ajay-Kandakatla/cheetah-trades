/* markdownLite — the tiny markdown renderer the in-app chats share.
 *
 * Extracted from ChatWidget (2026-09-14) so the private Ollama page could
 * render the same subset without a second copy or a markdown dependency.
 * Supports: paragraphs, headings (## / ###), bullet lists (- / *), bold (**),
 * italics (*), inline code (`), fenced code (```), and bare URLs. Anything
 * fancier (tables, images, footnotes) renders as plain text — on purpose.
 *
 * 2026-12-04 — opt-in `rich` mode for the 🧾 News FUD check reports (SPEC
 * news-fud §3.3). Without `rich` the output is unchanged (pinned by a literal in
 * markdownLite.test.tsx). With `rich`: headings to ######, rules, tables in a
 * scroll box, ordered and nested lists with continuation lines, bold, https-only
 * links through `safeHref` (new tab, noopener noreferrer), bare https URLs shown
 * as their hostname. NO italics (the reports hold snake_case words such as
 * today_pm_x). Every character of the input reaches the DOM as a React text
 * node; nothing is parsed as HTML. A non-string `text` renders empty. */
import '../styles/markdownLite.css';

type Props = { text: string; rich?: boolean };

export function MarkdownLite({ text, rich = false }: Props) {
  if (rich) return <RichMarkdown text={text} />;
  return renderLegacy(text);
}

/* ── the legacy renderer — same DOM as before 2026-12-04 (styles hoisted, values unchanged) ── */
function renderLegacy(text: string) {
  const lines = text.split('\n');
  const out: JSX.Element[] = [];
  let i = 0;
  let inCode = false;
  let codeBuf: string[] = [];

  const renderInline = (s: string, key: string) => {
    // Code spans
    const parts = s.split(/(`[^`]+`)/g);
    return parts.map((p, idx) => {
      if (p.startsWith('`') && p.endsWith('`')) {
        return <code key={`${key}-c${idx}`} style={CODE_STYLE}>{p.slice(1, -1)}</code>;
      }
      // Bold then italics
      const withBold = p.split(/(\*\*[^*]+\*\*)/g).map((b, bi) => {
        if (b.startsWith('**') && b.endsWith('**')) {
          return <strong key={`${key}-b${idx}-${bi}`}>{b.slice(2, -2)}</strong>;
        }
        return <span key={`${key}-s${idx}-${bi}`}>{b}</span>;
      });
      return <span key={`${key}-p${idx}`}>{withBold}</span>;
    });
  };

  while (i < lines.length) {
    const ln = lines[i];
    // Fenced code block
    if (ln.startsWith('```')) {
      if (!inCode) {
        inCode = true;
        codeBuf = [];
        i++; continue;
      } else {
        out.push(<pre key={`pre-${i}`} style={PRE_STYLE}>{codeBuf.join('\n')}</pre>);
        inCode = false;
        i++; continue;
      }
    }
    if (inCode) {
      codeBuf.push(ln);
      i++; continue;
    }
    // Headings
    if (ln.startsWith('### ')) {
      out.push(<h4 key={`h-${i}`} style={H4_STYLE}>{renderInline(ln.slice(4), `h-${i}`)}</h4>);
      i++; continue;
    }
    if (ln.startsWith('## ')) {
      out.push(<h3 key={`h-${i}`} style={H3_STYLE}>{renderInline(ln.slice(3), `h-${i}`)}</h3>);
      i++; continue;
    }
    // Bullet list — consume consecutive bullets into one <ul>
    if (/^[-*]\s+/.test(ln)) {
      const items: string[] = [];
      while (i < lines.length && /^[-*]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^[-*]\s+/, ''));
        i++;
      }
      out.push(
        <ul key={`ul-${i}`} style={UL_STYLE}>
          {items.map((it, ix) => (
            <li key={ix} style={LI_STYLE}>{renderInline(it, `ul-${i}-${ix}`)}</li>
          ))}
        </ul>,
      );
      continue;
    }
    // Blank line = paragraph break
    if (!ln.trim()) {
      out.push(<div key={`gap-${i}`} style={GAP_STYLE} />);
      i++; continue;
    }
    // Default paragraph
    out.push(<p key={`p-${i}`} style={P_STYLE}>{renderInline(ln, `p-${i}`)}</p>);
    i++;
  }
  return <>{out}</>;
}

/* Inline styles shared by both modes (the legacy values, unchanged). */
const CODE_STYLE = {
  background: 'rgba(255,255,255,0.08)',
  padding: '1px 4px', borderRadius: 3,
  fontFamily: 'ui-monospace, monospace', fontSize: '0.86em',
} as const;
const PRE_STYLE = {
  background: 'rgba(0,0,0,0.35)',
  border: '1px solid rgba(255,255,255,0.08)',
  borderRadius: 4,
  padding: '0.5rem 0.7rem',
  margin: '0.3rem 0',
  overflowX: 'auto',
  fontFamily: 'ui-monospace, monospace',
  fontSize: '0.78rem',
  lineHeight: 1.45,
  color: '#cfcfd4',
} as const;
const H3_STYLE = { margin: '0.5rem 0 0.2rem', fontSize: '1rem' } as const;
const H4_STYLE = { margin: '0.5rem 0 0.2rem', fontSize: '0.94rem' } as const;
const UL_STYLE = { margin: '0.2rem 0 0.3rem 1rem', padding: 0 } as const;
const LI_STYLE = { marginBottom: 1, lineHeight: 1.45 } as const;
const GAP_STYLE = { height: 4 } as const;
const P_STYLE = { margin: '0.15rem 0', lineHeight: 1.5 } as const;

/* ── safeHref — the one link rule ──
 * string only; trimmed; no control character or whitespace inside; parses as a
 * URL; https only; a hostname; no username / password. Returns url.href or null. */
// eslint-disable-next-line no-control-regex
const UNSAFE_CHAR_RE = /[\u0000-\u001F\u007F-\u009F\s]/;

export function safeHref(raw: unknown): string | null {
  if (typeof raw !== 'string') return null;
  const s = raw.trim();
  if (!s || UNSAFE_CHAR_RE.test(s)) return null;
  let url: URL;
  try {
    url = new URL(s);
  } catch {
    return null;
  }
  if (url.protocol !== 'https:') return null;
  if (!url.hostname) return null;
  if (url.username || url.password) return null;
  return url.href;
}

/* ── rich inline ── */
const INLINE_RE = /(\*\*[^*]+\*\*)|(\[[^\]\n]+\]\([^)\s]+\))|(https:\/\/[^\s<>"'`|]+)/;
const LINK_RE = /^\[([^\]\n]+)\]\(([^)\s]+)\)$/;
const TRAIL_PUNCT = '.,;:!?';

function count(s: string, ch: string): number {
  let n = 0;
  for (const c of s) if (c === ch) n++;
  return n;
}

/* Split a bare URL into the link part and the trailing text left outside it. */
function trimBareUrl(raw: string): [string, string] {
  let url = raw;
  for (;;) {
    const last = url.slice(-1);
    if (!last) break;
    if (TRAIL_PUNCT.includes(last)) { url = url.slice(0, -1); continue; }
    if (last === ')' && count(url, ')') > count(url, '(')) { url = url.slice(0, -1); continue; }
    if (last === ']' && count(url, ']') > count(url, '[')) { url = url.slice(0, -1); continue; }
    break;
  }
  return [url, raw.slice(url.length)];
}

function Anchor({ href, title, children }: { href: string; title?: string; children: string }) {
  return (
    <a className="mdl-link" href={href} title={title} target="_blank" rel="noopener noreferrer">{children}</a>
  );
}

/* Bold, links and bare URLs inside one run of text. A bold's inside holds no "*",
 * so the recursion only ever meets links and bare URLs there. */
function richRun(s: string, key: string): (JSX.Element | string)[] {
  const out: (JSX.Element | string)[] = [];
  let last = 0;
  let n = 0;
  const re = new RegExp(INLINE_RE.source, 'g');
  let m: RegExpExecArray | null;
  while ((m = re.exec(s)) !== null) {
    const tok = m[0];
    const k = `${key}-t${n++}`;
    if (m.index > last) out.push(s.slice(last, m.index));
    if (m[1]) {
      out.push(<strong key={k}>{richRun(tok.slice(2, -2), k)}</strong>);
    } else if (m[2]) {
      const lm = LINK_RE.exec(tok);
      const label = lm ? lm[1] : tok;
      const safe = lm ? safeHref(lm[2]) : null;
      out.push(safe ? <Anchor key={k} href={safe}>{label}</Anchor> : label);
    } else {
      const [urlPart, rest] = trimBareUrl(tok);
      const safe = safeHref(urlPart);
      if (safe) {
        let host = new URL(safe).hostname;
        if (host.startsWith('www.')) host = host.slice(4);
        out.push(<Anchor key={k} href={safe} title={safe}>{`${host} ↗`}</Anchor>);
      } else {
        out.push(urlPart);
      }
      if (rest) out.push(rest);
    }
    last = m.index + tok.length;
  }
  if (last < s.length) out.push(s.slice(last));
  return out;
}

function richInline(s: string, key: string): JSX.Element[] {
  const parts = s.split(/(`[^`]+`)/g);
  return parts.map((p, idx) => {
    if (p.startsWith('`') && p.endsWith('`') && p.length >= 2) {
      return <code key={`${key}-c${idx}`} style={CODE_STYLE}>{p.slice(1, -1)}</code>;
    }
    return <span key={`${key}-p${idx}`}>{richRun(p, `${key}-p${idx}`)}</span>;
  });
}

/* ── rich blocks ── */
const HEADING_RE = /^(#{1,6})\s+(.*)$/;
const RULE_RE = /^\s*(-{3,}|\*{3,}|_{3,})\s*$/;
const TABLE_SEP_RE = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/;
const BULLET_RE = /^(\s*)[-*]\s+(.*)$/;
const ORDERED_RE = /^(\s*)(\d+)[.)]\s+(.*)$/;

/* Split a table row on unescaped pipes ("\|" = a literal pipe), drop the outer pipes, trim. */
function splitRow(line: string): string[] {
  const cells: string[] = [];
  let cur = '';
  for (let j = 0; j < line.length; j++) {
    const c = line[j];
    if (c === '\\' && line[j + 1] === '|') { cur += '|'; j++; continue; }
    if (c === '|') { cells.push(cur); cur = ''; continue; }
    cur += c;
  }
  cells.push(cur);
  const t = line.trim();
  if (t.startsWith('|')) cells.shift();
  if (t.endsWith('|') && !t.endsWith('\\|') && cells.length > 0) cells.pop();
  return cells.map((x) => x.trim());
}

type ListItem = { indent: number; text: string; body: ({ cont: string } | { list: ListNode })[]; list: ListNode };
type ListNode = { kind: 'ul' | 'ol'; start: number; indent: number; items: ListItem[] };

type Item = { indent: number; kind: 'ul' | 'ol'; num: number; text: string };
function parseItem(ln: string): Item | null {
  const b = BULLET_RE.exec(ln);
  if (b) return { indent: b[1].length, kind: 'ul', num: 1, text: b[2] };
  const o = ORDERED_RE.exec(ln);
  if (o) return { indent: o[1].length, kind: 'ol', num: Number(o[2]), text: o[3] };
  return null;
}

function leadingSpaces(ln: string): number {
  return ln.length - ln.replace(/^\s+/, '').length;
}

/* Consume one list block starting at lines[start]; returns the root lists and the next index. */
function parseList(lines: string[], start: number): { roots: ListNode[]; next: number } {
  const roots: ListNode[] = [];
  const stack: ListNode[] = [];
  const all: ListItem[] = [];
  let i = start;
  while (i < lines.length) {
    const ln = lines[i];
    if (!ln.trim()) break;
    const it = parseItem(ln);
    if (it) {
      while (stack.length && stack[stack.length - 1].indent > it.indent) stack.pop();
      let top = stack[stack.length - 1];
      if (top && top.indent === it.indent && top.kind !== it.kind) {
        // a different kind at the same depth: a new sibling list
        stack.pop();
        const parent = stack[stack.length - 1];
        const node: ListNode = { kind: it.kind, start: it.num, indent: it.indent, items: [] };
        if (parent) parent.items[parent.items.length - 1].body.push({ list: node });
        else roots.push(node);
        stack.push(node);
        top = node;
      } else if (!top) {
        top = { kind: it.kind, start: it.num, indent: it.indent, items: [] };
        roots.push(top);
        stack.push(top);
      } else if (top.indent < it.indent) {
        const node: ListNode = { kind: it.kind, start: it.num, indent: it.indent, items: [] };
        top.items[top.items.length - 1].body.push({ list: node });
        stack.push(node);
        top = node;
      }
      const item: ListItem = { indent: it.indent, text: it.text, body: [], list: top };
      top.items.push(item);
      all.push(item);
      i++;
      continue;
    }
    const ci = leadingSpaces(ln);
    if (ci < 2 || all.length === 0) break;
    // continuation: the nearest earlier item whose marker indent is smaller, else the last item
    let owner = all[all.length - 1];
    for (let j = all.length - 1; j >= 0; j--) {
      if (all[j].indent < ci) { owner = all[j]; break; }
    }
    owner.body.push({ cont: ln.trim() });
    // later items at a deeper indent open a new child list after this line
    const at = stack.indexOf(owner.list);
    if (at >= 0) stack.length = at + 1;
    i++;
  }
  return { roots, next: i };
}

function renderList(node: ListNode, key: string): JSX.Element {
  const items = node.items.map((it, ix) => {
    const k = `${key}-${ix}`;
    return (
      <li key={k} className="mdl-li">
        {richInline(it.text, k)}
        {it.body.map((b, bx) => ('cont' in b
          ? <span key={`${k}-c${bx}`} className="mdl-cont">{richInline(b.cont, `${k}-c${bx}`)}</span>
          : renderList(b.list, `${k}-l${bx}`)))}
      </li>
    );
  });
  if (node.kind === 'ol') {
    const start = Number.isSafeInteger(node.start) ? node.start : undefined;
    return <ol key={key} className="mdl-ol" start={start}>{items}</ol>;
  }
  return <ul key={key} className="mdl-ul">{items}</ul>;
}

function RichMarkdown({ text }: { text: unknown }) {
  if (typeof text !== 'string') return <div className="mdl-rich" />;
  const lines = text.split('\n');
  const out: JSX.Element[] = [];
  let i = 0;
  let inCode = false;
  let codeBuf: string[] = [];

  while (i < lines.length) {
    const ln = lines[i];
    // 1. fenced code — as the legacy mode
    if (ln.startsWith('```')) {
      if (!inCode) {
        inCode = true;
        codeBuf = [];
      } else {
        out.push(<pre key={`pre-${i}`} style={PRE_STYLE}>{codeBuf.join('\n')}</pre>);
        inCode = false;
      }
      i++; continue;
    }
    if (inCode) {
      codeBuf.push(ln);
      i++; continue;
    }
    // 2. heading
    const h = HEADING_RE.exec(ln);
    if (h) {
      const lvl = h[1].length;
      const body = richInline(h[2], `h-${i}`);
      if (lvl <= 2) out.push(<h3 key={`h-${i}`} style={H3_STYLE}>{body}</h3>);
      else if (lvl === 3) out.push(<h4 key={`h-${i}`} style={H4_STYLE}>{body}</h4>);
      else if (lvl === 4) out.push(<h5 key={`h-${i}`} className="mdl-h5">{body}</h5>);
      else out.push(<h6 key={`h-${i}`} className="mdl-h6">{body}</h6>);
      i++; continue;
    }
    // 3. rule
    if (RULE_RE.test(ln)) {
      out.push(<hr key={`hr-${i}`} className="mdl-hr" />);
      i++; continue;
    }
    // 4. table — a pipe line whose next line is a separator
    if (ln.startsWith('|') && i + 1 < lines.length && TABLE_SEP_RE.test(lines[i + 1])) {
      const head = splitRow(ln);
      const rows: string[][] = [];
      let j = i + 2;
      while (j < lines.length && lines[j].startsWith('|')) {
        const cells = splitRow(lines[j]);
        while (cells.length < head.length) cells.push('');
        rows.push(cells);
        j++;
      }
      const k = `t-${i}`;
      out.push(
        <div key={k} className="mdl-table-wrap">
          <table className="mdl-table">
            <thead>
              <tr>{head.map((c, cx) => <th key={cx}>{richInline(c, `${k}-h${cx}`)}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((r, rx) => (
                <tr key={rx}>{r.map((c, cx) => <td key={cx}>{richInline(c, `${k}-${rx}-${cx}`)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      i = j; continue;
    }
    // 5. list
    if (parseItem(ln)) {
      const { roots, next } = parseList(lines, i);
      roots.forEach((r, rx) => out.push(renderList(r, `l-${i}-${rx}`)));
      i = next; continue;
    }
    // 6. blank line
    if (!ln.trim()) {
      out.push(<div key={`gap-${i}`} style={GAP_STYLE} />);
      i++; continue;
    }
    // 7. paragraph
    out.push(<p key={`p-${i}`} style={P_STYLE}>{richInline(ln, `p-${i}`)}</p>);
    i++;
  }
  return <div className="mdl-rich">{out}</div>;
}
