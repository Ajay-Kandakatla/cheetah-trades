/* 📑 VPA cheat sheet — the row's story on the left (2026-11-29). Ajay 2026-11-29, verbatim, on a screenshot of the
 * table's left column (sign · rule · page): "Can you add some write up on the left here on what happening here with
 * Sellers and Buyers? Like a narrative?". The words are SERVED (research stories.json → sidecar → backend `story`); the
 * FE types only the four labels. NEGATIVES: absent / junk story → the row renders exactly as before; markup in a served
 * word stays text; the CSS never sets nowrap and the story block wraps at 430 px. */
import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import fixture from './__fixtures__/playbook_cheatsheet_2026_11_29.json';
import { PlaybookSheetTable } from './PlaybookSheet';
import { PBV_STORY_LINES, pbvSheet, pbvSheetStory, type PbvSheet } from '../lib/playbookVideos';

const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v));
const RAW: any = (fixture as any).ready_with_sheet.films[0].cheatsheet;
const LABELS = ['🔴 Sellers', '🟢 Buyers', '📖 What it means', '👀 Watch next'];
const FIELDS = ['sellers', 'buyers', 'read', 'next'];

function sheetOf(raw: any): PbvSheet {
  const s = pbvSheet(clone(raw));
  if (!s) throw new Error('fixture sheet did not survive pbvSheet');
  return s;
}
function mountTable(raw: any, side = 0) {
  const sheet = sheetOf(raw);
  return render(<PlaybookSheetTable sheet={sheet} table={sheet.tables[side]} onOpen={() => undefined} whole={false} />);
}
const row = (c: HTMLElement, key: string) => c.querySelector(`[data-testid="pbv-sheet-row-${key}"]`) as HTMLElement;

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const noComments = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/[^\n]*/g, '$1');

describe('lib pbvSheetStory', () => {
  it('the four labels in order; served words verbatim', () => {
    expect(PBV_STORY_LINES.map(([, l]) => l)).toEqual(LABELS);
    expect(PBV_STORY_LINES.map(([k]) => k)).toEqual(FIELDS);
    const r = RAW.tables[0].rows[1];
    expect(pbvSheetStory(r)).toEqual(FIELDS.map((k, i) => ({ key: k, label: LABELS[i], text: r.story[k] })));
  });
  it('NEGATIVE: absent / null / string / array story → no lines', () => {
    for (const story of [undefined, null, 'Sellers sold', ['a', 'b'], 7, true]) {
      expect(pbvSheetStory({ key: 'x', story })).toEqual([]);
    }
    expect(pbvSheetStory(null)).toEqual([]);
    expect(pbvSheetStory('row')).toEqual([]);
  });
  it('NEGATIVE: a non-string or blank field is skipped, never invented', () => {
    const lines = pbvSheetStory({ key: 'x', story: { sellers: 'S.', buyers: 3, read: '   ', next: { a: 1 } } });
    expect(lines).toEqual([{ key: 'sellers', label: '🔴 Sellers', text: 'S.' }]);
  });
});

describe('PlaybookSheet — the story in the left cell', () => {
  it('a storied row shows four labelled lines with the served words, inside the text cell under the rule', () => {
    const { container } = mountTable(RAW);
    const r2 = row(container, 'selling_02');
    const story = r2.querySelector('[data-testid="pbv-sheet-story-selling_02"]') as HTMLElement;
    expect(story).not.toBeNull();
    expect(story.parentElement!.className).toBe('pbv-sheet-text');
    expect(story.previousElementSibling!.className).toBe('pbv-sheet-rule');
    const lines = Array.from(story.querySelectorAll('.pbv-sheet-sline')) as HTMLElement[];
    expect(lines).toHaveLength(4);
    const served = RAW.tables[0].rows[1].story;
    lines.forEach((ln, i) => {
      expect(ln.getAttribute('data-testid')).toBe(`pbv-sheet-story-selling_02-${FIELDS[i]}`);
      expect(ln.querySelector('.pbv-sheet-slabel')!.textContent).toBe(LABELS[i]);
      expect(ln.querySelector('.pbv-sheet-stext')!.textContent).toBe(served[FIELDS[i]]);
      expect(ln.textContent).toBe(`${LABELS[i]} ${served[FIELDS[i]]}`);
    });
    expect(story.querySelector('a')).toBeNull();
    const b1 = row(mountTable(RAW, 1).container, 'buying_01');
    expect(b1.querySelector('.pbv-sheet-sline--sellers .pbv-sheet-stext')!.textContent).toBe(RAW.tables[1].rows[0].story.sellers);
  });
  it('NEGATIVE: a row without a story renders exactly as before (no story node at all)', () => {
    const { container } = mountTable(RAW);
    expect(row(container, 'selling_01').querySelector('.pbv-sheet-story, .pbv-sheet-sline')).toBeNull();
    const told = mountTable(RAW).container;
    const bare = clone(RAW);
    delete bare.tables[0].rows[1].story;
    const before = row(mountTable(bare).container, 'selling_02').outerHTML;
    const withStory = row(told, 'selling_02');
    withStory.querySelector('[data-testid="pbv-sheet-story-selling_02"]')!.remove();
    expect(withStory.outerHTML).toBe(before);
  });
  it('NEGATIVE: a junk story (string / array / all blank) renders exactly as no story', () => {
    const bare = clone(RAW);
    delete bare.tables[0].rows[1].story;
    const before = row(mountTable(bare).container, 'selling_02').outerHTML;
    for (const junk of ['Sellers sold', ['a'], { sellers: ' ', buyers: '', read: 1, next: null }]) {
      const j = clone(RAW);
      j.tables[0].rows[1].story = junk;
      expect(row(mountTable(j).container, 'selling_02').outerHTML).toBe(before);
    }
  });
  it('NEGATIVE: markup inside a served word stays plain text (no element, no link)', () => {
    const j = clone(RAW);
    j.tables[0].rows[1].story.read = '<a href="https://x.test">click</a> <b>bold</b>';
    const r2 = row(mountTable(j).container, 'selling_02');
    const ln = r2.querySelector('.pbv-sheet-sline--read .pbv-sheet-stext') as HTMLElement;
    expect(ln.textContent).toBe('<a href="https://x.test">click</a> <b>bold</b>');
    expect(ln.children).toHaveLength(0);
    expect(r2.querySelector('a, b')).toBeNull();
  });
});

describe('📱 the story wraps at 430 px (source guards — jsdom has no layout)', () => {
  type Rule = { sel: string[]; body: string };
  const rules = (src: string): Rule[] => {
    const s = src.replace(/\/\*[\s\S]*?\*\//g, '');
    const out: Rule[] = [];
    let i = 0;
    while (i < s.length) {
      const open = s.indexOf('{', i);
      if (open < 0) break;
      const sel = s.slice(i, open).trim();
      let depth = 1;
      let j = open + 1;
      while (j < s.length && depth > 0) { if (s[j] === '{') depth++; else if (s[j] === '}') depth--; j++; }
      if (!sel.startsWith('@')) out.push({ sel: sel.split(',').map((x) => x.trim()), body: s.slice(open + 1, j - 1) });
      i = j;
    }
    return out;
  };
  const decls = (src: string, sel: string) => rules(src).filter((r) => r.sel.includes(sel)).map((r) => r.body).join(';');
  const wraps = (d: string) => /white-space:\s*normal/.test(d) && /overflow-wrap:\s*anywhere/.test(d) && /min-width:\s*0/.test(d);
  const css = () => readSource('src/styles/playbookVideos.css');
  const STORY = ['.pbv-sheet-story', '.pbv-sheet-sline', '.pbv-sheet-slabel', '.pbv-sheet-stext'];

  it('every story class wraps (min-width 0, white-space normal, overflow-wrap anywhere); the block is full width and capped', async () => {
    const src = await css();
    for (const sel of STORY) expect([sel, wraps(decls(src, sel))]).toEqual([sel, true]);
    expect(decls(src, '.pbv-sheet-story')).toMatch(/flex:\s*1 1 100%/);
    expect(decls(src, '.pbv-sheet-story')).toMatch(/max-width:\s*100%/);
    expect(src).not.toMatch(/nowrap/);
    for (const sel of STORY) expect(decls(src, sel)).not.toMatch(/(^|[;\s])(min-)?width:\s*\d+(\.\d+)?(px|rem)/);
  });
  it('NEGATIVE: a nowrap / fixed-width / unwrapped story copy fails the checks', async () => {
    const src = await css();
    expect(wraps(decls(`${src.replace(/, \.pbv-sheet-story, \.pbv-sheet-sline, \.pbv-sheet-slabel, \.pbv-sheet-stext \{/, ' {')}`, '.pbv-sheet-sline'))).toBe(false);
    expect(wraps(decls('.pbv-sheet-sline { min-width: 0; white-space: nowrap; overflow-wrap: anywhere; }', '.pbv-sheet-sline'))).toBe(false);
    expect('.pbv-sheet-story { width: 520px; }').toMatch(/(^|[;\s{])(min-)?width:\s*\d+(\.\d+)?(px|rem)/);
  });
  it('the picture tiers are untouched: 540 / 680 once each and the 680 template verbatim', async () => {
    const src = await css();
    expect(src.match(/@container \(min-width: 540px\)/g)).toHaveLength(1);
    expect(src.match(/@container \(min-width: 680px\)/g)).toHaveLength(1);
    expect(src).toMatch(/@container \(min-width: 680px\) \{[^}]*minmax\(7rem, 0\.9fr\) minmax\(0, 2fr\) minmax\(0, 2fr\)/);
  });
});

describe('served, never typed', () => {
  it('PlaybookSheet.tsx types no Sellers / Buyers text and no story sentence; the lib types only the four labels', async () => {
    const comp = noComments(await readSource('src/components/PlaybookSheet.tsx'));
    const lib = noComments(await readSource('src/lib/playbookVideos.ts'));
    expect(comp).not.toMatch(/Watch next|What it means/);
    expect(comp).not.toMatch(/Sellers|Buyers/);
    expect(comp).toContain('pbvSheetStory(row)');
    for (const l of LABELS) expect(lib.split(`'${l}'`).length - 1).toBe(1);
    const stripped = LABELS.reduce((s, l) => s.split(`'${l}'`).join(''), lib);
    expect(stripped).not.toMatch(/Sellers|Buyers/);
    const words = RAW.tables.flatMap((t: any) => t.rows).filter((r: any) => r.story)
      .flatMap((r: any) => FIELDS.map((k) => r.story[k] as string));
    expect(words.length).toBe(8);
    for (const w of words) {
      expect(comp.includes(w)).toBe(false);
      expect(lib.includes(w)).toBe(false);
    }
    expect('a Sellers line').toMatch(/Sellers|Buyers/);                         // NEGATIVE: the matcher catches it
  });
});
