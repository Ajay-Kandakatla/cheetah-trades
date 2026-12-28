/* ResearchWatchEdit — the add form and the "⋯" menu of the 🔬 Research Watch List tab (2026-12-28, spec §3.2 / §4).
 *
 * Drawn only while the server says saving is on. One tap sends one act; nothing is optimistic: the server's own words are
 * printed, then the tab reads its open lists again. A refused act keeps what he typed. A pin is archived, never deleted.
 * A filled-in link only fills the form; nothing is sent before he taps Add. The limits are served; none is typed here. */
import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import {
  RW_NO_ANSWER, type RwAnswer, type RwBody, type RwKeyLabel, type RwLimits, type RwLink, type RwRow,
} from '../lib/researchWatch';

export type RwPost = (body: RwBody) => Promise<RwAnswer>;

/** The served words of the last act. Focus moves here, so they are read out and seen. */
function Said({ text }: { text: string | null }) {
  const ref = useRef<HTMLParagraphElement>(null);
  useEffect(() => { if (text) ref.current?.focus(); }, [text]);
  return text ? <p ref={ref} tabIndex={-1} role="status" className="rw-said" data-testid="rw-said">{text}</p> : null;
}

/** One request at a time, and the words it came back with. */
function useSend(post: RwPost) {
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState<string | null>(null);
  const out = useRef(false);
  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  const run = async (work: (send: RwPost) => Promise<string | null>) => {
    if (out.current) return;
    out.current = true;
    setBusy(true);
    setSaid(null);
    let text: string | null;
    try { text = await work(post); } catch { text = RW_NO_ANSWER.text; }
    out.current = false;
    if (!live.current) return;
    setBusy(false);
    setSaid(text);
  };
  return { busy, said, run, live };
}

type Mode = 'review' | 'reason' | 'archive' | 'repin';
const MODES: Record<Mode, { open: string; field: string; send: string; needed: boolean }> = {
  review: { open: 'Reviewed', field: 'Review note (optional)', send: 'Save review', needed: false },
  reason: { open: 'Edit reason', field: 'Reason', send: 'Save reason', needed: true },
  archive: { open: 'Archive', field: 'Archive note (optional)', send: 'Yes, archive', needed: false },
  repin: { open: 'Re-pin', field: 'Reason', send: 'Re-pin', needed: true },
};
const FOR_STATUS: Record<'active' | 'archived', Mode[]> = { active: ['review', 'reason', 'archive'], archived: ['repin'] };

/** One pin's closed "⋯" menu. `onAfter` runs once the server's words are on screen. */
export function RwPinMenu({ row, limits, groupLabel, onPost, onAfter }: {
  row: RwRow; limits: RwLimits; groupLabel: string; onPost: RwPost; onAfter: (a: RwAnswer, row: RwRow) => void;
}) {
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<Mode | null>(null);
  const [text, setText] = useState('');
  const { busy, said, run, live } = useSend(onPost);
  const field = useRef<HTMLTextAreaElement>(null);
  const more = useRef<HTMLButtonElement>(null);
  const id = useId();
  useEffect(() => { if (mode) field.current?.focus(); }, [mode]);
  const status = row.pin.status;
  if (!status) return null;

  const pick = (m: Mode) => { setMode(m); setText(MODES[m].needed ? row.pin.reason ?? '' : ''); };
  const close = () => { setMode(null); setOpen(false); };
  const cancel = () => { close(); more.current?.focus(); };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!mode) return;
    const at = { symbol: row.symbol, group: row.group };
    const typed = text.trim();
    if (MODES[mode].needed && !typed) return;
    const body: RwBody = mode === 'repin' ? { act: 'add', ...at, reason: typed }
      : mode === 'reason' ? { act: 'reason', ...at, reason: typed }
        : { act: mode, ...at, ...(typed ? { note: typed } : {}) };
    void run(async (send) => {
      const a = await send(body);
      if (a.done && live.current) close();
      onAfter(a, row);
      return a.text;
    });
  };
  const m = mode ? MODES[mode] : null;
  const max = (m?.needed ? limits.reason_max : limits.note_max) ?? undefined;

  return (
    <div className="rw-menu" data-testid={`rw-menu-${row.symbol}`}>
      <button ref={more} type="button" className="att-btn" aria-expanded={open} aria-label={`More for ${row.symbol}`}
              disabled={busy} onClick={() => (open ? close() : setOpen(true))}>⋯</button>
      {open && !m ? (
        <span className="att-chips" role="group" aria-label={`Change the pin of ${row.symbol}`}>
          {FOR_STATUS[status].map((k) => (
            <button key={k} type="button" className="att-btn" onClick={() => pick(k)}>{MODES[k].open}</button>
          ))}
        </span>
      ) : null}
      {open && m ? (
        <form className="rw-form" onSubmit={submit} aria-label={`${m.open}: ${row.symbol}`}>
          {mode === 'archive' ? <p>Archive {row.symbol} in {groupLabel}?</p> : null}
          <span className="rw-field">
            <label htmlFor={`${id}-text`}>{m.field}</label>
            <textarea id={`${id}-text`} ref={field} rows={2} required={m.needed} maxLength={max} value={text}
                      onChange={(e) => setText(e.target.value)} />
          </span>
          <span className="att-chips">
            <button type="submit" className="att-btn" disabled={busy}>{m.send}</button>
            <button type="button" className="att-btn" disabled={busy} onClick={cancel}>Cancel</button>
          </span>
        </form>
      ) : null}
      <Said text={said} />
    </div>
  );
}

/* No group key can start with a sign, so this never collides with one. */
const NEW_THEME = '+new';

/** Ticker, group, reason. A new theme is made first, then the pin, each its own act with its own served words. */
export function RwAddForm({ groups, limits, link, onPost, onAfter, onClose }: {
  groups: RwKeyLabel[]; limits: RwLimits; link: RwLink | null; onPost: RwPost;
  /** Once, after the last act. `pinned` = the pin was saved and the form can go. */
  onAfter: (r: { text: string; pinned: boolean; reread: boolean }) => void;
  onClose: () => void;
}) {
  const [symbol, setSymbol] = useState(link?.symbol ?? '');
  const [group, setGroup] = useState(() => (link && groups.some((g) => g.key === link.group) ? link.group : ''));
  const [theme, setTheme] = useState('');
  const [reason, setReason] = useState(link?.reason ?? '');
  /* A theme made by this form, offered before the next read lists it. */
  const [made, setMade] = useState<RwKeyLabel | null>(null);
  const { busy, said, run, live } = useSend(onPost);
  const first = useRef<HTMLInputElement>(null);
  const id = useId();
  /* He tapped Add: start at the ticker. A link opens the tab, so it takes no focus. */
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (!link) first.current?.focus(); }, []);

  const options = made && !groups.some((g) => g.key === made.key) ? [...groups, made] : groups;
  const strange = link?.group && !options.some((g) => g.key === link.group) ? link.group : null;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const pin = { symbol: symbol.trim(), reason: reason.trim() };
    const label = theme.trim();
    if (!pin.symbol || !pin.reason || !group || (group === NEW_THEME && !label)) return;
    void run(async (send) => {
      const words: string[] = [];
      let key = group;
      if (group === NEW_THEME) {
        const g = await send({ act: 'add_group', label });
        words.push(g.text);
        const there = (g.state === 'added' || g.state === 'already') && g.group !== null;
        if (!there) {
          onAfter({ text: g.text, pinned: false, reread: g.reread });
          return g.text;
        }
        key = g.group!;
        if (live.current) { setMade({ key, label }); setGroup(key); setTheme(''); }
      }
      const a = await send({ act: 'add', symbol: pin.symbol, group: key, reason: pin.reason });
      words.push(a.text);
      const text = words.join(' ');
      onAfter({ text, pinned: a.done, reread: a.reread || words.length > 1 });
      return text;
    });
  };

  return (
    <form className="rw-form rw-add" onSubmit={submit} aria-label="Add a pin" data-testid="rw-add-form">
      <span className="rw-field">
        <label htmlFor={`${id}-symbol`}>Ticker</label>
        <input id={`${id}-symbol`} ref={first} type="text" className="rw-caps" required value={symbol} autoCapitalize="characters"
               autoComplete="off" spellCheck={false} maxLength={limits.label_max ?? undefined} onChange={(e) => setSymbol(e.target.value)} />
      </span>
      <span className="rw-field">
        <label htmlFor={`${id}-group`}>Group</label>
        <select id={`${id}-group`} required value={group} onChange={(e) => setGroup(e.target.value)}>
          <option value="">Pick a group</option>
          {options.map((g) => <option key={g.key} value={g.key}>{g.label}</option>)}
          <option value={NEW_THEME}>New theme…</option>
        </select>
        {strange ? <small className="att-muted" data-testid="rw-strange-group">The link names a group that is not here: {strange}</small> : null}
      </span>
      {group === NEW_THEME ? (
        <span className="rw-field">
          <label htmlFor={`${id}-theme`}>Theme name</label>
          <input id={`${id}-theme`} type="text" required value={theme} autoComplete="off" maxLength={limits.label_max ?? undefined}
                 onChange={(e) => setTheme(e.target.value)} />
        </span>
      ) : null}
      <span className="rw-field rw-wide">
        <label htmlFor={`${id}-reason`}>Reason</label>
        <textarea id={`${id}-reason`} rows={2} required value={reason} maxLength={limits.reason_max ?? undefined}
                  onChange={(e) => setReason(e.target.value)} />
      </span>
      <span className="att-chips">
        <button type="submit" className="att-btn" disabled={busy}>Add</button>
        <button type="button" className="att-btn" disabled={busy} onClick={onClose}>Close</button>
      </span>
      <Said text={said} />
    </form>
  );
}
