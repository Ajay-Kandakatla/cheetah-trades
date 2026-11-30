/* 📑 VPA cheat sheet beside the Playbook videos (2026-11-29, vpasheet spec §3.4, WP-fe).
 *
 * Ajay 2026-11-29, verbatim: "Also Can you create a cheat sheet off sell off and Buying and put the images on next to the
 * videos here? like I wanna see the candles adn volume here in the excamples. Same for Selling off too" · "So on thie
 * table I wanna see what the Candle is like and volume is like".
 *
 * The film's table as HTML (crisp text from the served rows): one row per sign = a text cell (sign, page, our rule), the
 * SKETCH picture (our drawing of the candle and the volume bar) and the REAL EXAMPLE picture (5-min bars we already
 * store, picked by the film's own engine), each with its served caption as HTML text under it (C1). The row lays out by
 * the table's own width (container tiers in playbookVideos.css) so every picture shows at >= 260 CSS px. Tapping a
 * picture opens THAT picture big in a lightbox (Esc / ✕ / backdrop close it; focus goes to ✕ and comes back). No links,
 * no video, never presses play. FE-typed: the ✕ glyph and two aria-labels ("close", "cheat sheet picture"); every other
 * word is served. Display only — not a signal. UNMEASURED.
 *
 * 2026-11-29, Ajay: "Can you add some write up on the left here on what happening here with Sellers and Buyers? Like a
 * narrative?" — under sign · page · rule the text cell shows the row's served `story` as four labelled lines (the labels
 * live in lib PBV_STORY_LINES; the words are served). No story → the row renders exactly as before. */
import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import {
  pbvSheetBox, pbvSheetSrc, pbvSheetStory, pbvSheetWhole, pbvText,
  type PbvBox, type PbvSheet, type PbvSheetImage, type PbvSheetRow, type PbvSheetTable,
} from '../lib/playbookVideos';

/** A served pixel size: a positive finite integer, else undefined (the img then sizes from its file). */
const px = (x: unknown): number | undefined => (typeof x === 'number' && Number.isInteger(x) && x > 0 ? x : undefined);

function Pic({ img, which, caption, row, onOpen }: {
  img: PbvSheetImage | null | undefined; which: 'sketch' | 'example'; caption: unknown; row: PbvSheetRow;
  onOpen: (b: PbvBox) => void;
}) {
  const src = pbvSheetSrc(img);
  if (!src || !img) return null;
  const alt = pbvText(img.alt);
  const cap = pbvText(caption);
  return (
    <figure className={`pbv-sheet-fig pbv-sheet-fig--${which}`} data-testid={`pbv-sheet-fig-${row.key}-${which}`}>
      <button
        type="button" className="pbv-sheet-cellbtn" aria-label={alt || undefined}
        data-testid={`pbv-sheet-open-${row.key}-${which}`}
        onClick={() => { const b = pbvSheetBox(row, which); if (b) onOpen(b); }}
      >
        <img
          className="pbv-sheet-img" loading="lazy" decoding="async" width={px(img.width)} height={px(img.height)}
          alt={alt} src={src}
        />
      </button>
      {cap ? <figcaption className="pbv-sheet-cap">{cap}</figcaption> : null}
    </figure>
  );
}

/** One side's table (selling or buying). `whole` adds the 🖼 whole-table button (the 📑 Cheat sheet entry, not the stage). */
export function PlaybookSheetTable({ sheet, table, onOpen, whole }: {
  sheet: PbvSheet; table: PbvSheetTable; onOpen: (b: PbvBox) => void; whole: boolean;
}) {
  const side = pbvText(table.side);
  const heading = pbvText(table.heading);
  const legend = pbvText(sheet.legend);
  const columns = sheet.columns || [];
  const wholeBox = whole ? pbvSheetWhole(table) : null;
  const wholeText = pbvText(sheet.whole_text);
  return (
    <div className={side ? `pbv-sheet pbv-sheet--${side}` : 'pbv-sheet'} data-testid={`pbv-sheet-${table.key}`}>
      {heading ? <p className="pbv-sheet-head">{heading}</p> : null}
      {legend ? <p className="pbv-sheet-legend" data-testid={`pbv-sheet-legend-${table.key}`}>{legend}</p> : null}
      {wholeBox && wholeText ? (
        <button
          type="button" className="pbv-sheet-whole" data-testid={`pbv-sheet-whole-${table.key}`}
          onClick={() => onOpen(wholeBox)}
        >{wholeText}</button>
      ) : null}
      {columns.length ? (
        <div className="pbv-sheet-th" aria-hidden="true">
          {columns.map((c) => <span key={c.key} className={`pbv-sheet-thc pbv-sheet-thc--${c.key}`}>{c.label}</span>)}
        </div>
      ) : null}
      {table.rows.map((row) => {
        const noex = pbvText(row.no_example_text);
        const hasEx = pbvSheetSrc(row.example) !== '';
        const story = pbvSheetStory(row);
        return (
          <div key={row.key} className="pbv-sheet-tr" data-testid={`pbv-sheet-row-${row.key}`}>
            <div className="pbv-sheet-text">
              {pbvText(row.sign) ? <span className="pbv-sheet-sign">{pbvText(row.sign)}</span> : null}
              {pbvText(row.page) ? <span className="pbv-sheet-page">{pbvText(row.page)}</span> : null}
              {pbvText(row.rule) ? <span className="pbv-sheet-rule">{pbvText(row.rule)}</span> : null}
              {story.length ? (
                <div className="pbv-sheet-story" data-testid={`pbv-sheet-story-${row.key}`}>
                  {story.map((l) => (
                    <p key={l.key} className={`pbv-sheet-sline pbv-sheet-sline--${l.key}`} data-testid={`pbv-sheet-story-${row.key}-${l.key}`}>
                      <span className="pbv-sheet-slabel">{l.label}</span>{' '}
                      <span className="pbv-sheet-stext">{l.text}</span>
                    </p>
                  ))}
                </div>
              ) : null}
            </div>
            <Pic img={row.sketch} which="sketch" caption={row.sketch_caption} row={row} onOpen={onOpen} />
            {hasEx ? (
              <Pic img={row.example} which="example" caption={row.example_text} row={row} onOpen={onOpen} />
            ) : noex ? (
              <p className="pbv-sheet-noex" data-testid={`pbv-sheet-noex-${row.key}`}>{noex}</p>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

/** The tapped picture, big. Nothing at all while closed. */
export function PlaybookSheetLightbox({ box, onClose }: { box: PbvBox | null; onClose: () => void }) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!box) return undefined;
    const opener = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onCloseRef.current(); };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      if (opener && opener.isConnected && typeof opener.focus === 'function') opener.focus();
    };
  }, [box]);

  if (!box) return null;
  return createPortal(
    <div
      className="pbv-lightbox" role="dialog" aria-modal="true" aria-label="cheat sheet picture" data-testid="pbv-lightbox"
      onClick={() => onClose()}
    >
      <div className="pbv-lightbox-body" data-testid="pbv-lightbox-body" onClick={(e) => e.stopPropagation()}>
        <button
          ref={closeRef} type="button" className="pbv-lightbox-close" aria-label="close" data-testid="pbv-lightbox-close"
          onClick={() => onClose()}
        >✕</button>
        <img className="pbv-lightbox-img" loading="lazy" decoding="async" src={box.src} alt={box.alt} data-testid="pbv-lightbox-img" />
        {box.caption ? <p className="pbv-lightbox-cap" data-testid="pbv-lightbox-cap">{box.caption}</p> : null}
      </div>
    </div>,
    document.body,
  );
}
