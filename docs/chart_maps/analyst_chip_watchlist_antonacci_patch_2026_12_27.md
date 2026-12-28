# 🔭 Analyst chip on 👀 Watch List and 📈 Antonacci: the patch to apply later (2026-12-27)

**The chip does NOT show on 👀 Watch List or 📈 Antonacci today.** Neither tab is on this branch. This branch holds only the row chip,
`frontend/src/components/AnalystTargetRowChip.tsx`, and its test. Nothing mounts it yet. The chips appear only after the tabs' own PRs
are on main AND the patch below is applied.

🔴 Outside Gajjala's playbook. Research only: no gate, sort, alert, push, lane or order. No backend change, no new request type.

## What it waits for

| tab | where | PR | commit |
|---|---|---|---|
| 👀 Watch List | `/chart-maps?tab=gajjala_watch` | #37, then #39 (stacks on #37) | 3c599044, ed574628 |
| 📈 Antonacci | `/sepa?view=antonacci` | #34 (inside #37 and #35), #35 | 3e3cfa00, 6a20761a |

It also needs the analyst chip itself on main (PR #40).

## Where the chip goes

Lines are at ed574628 (PR #39), before the patch; #35's own lines in brackets.

| file (`frontend/src/components/`) | place | add |
|---|---|---|
| `CommonWatchCard.tsx` | card head, after `<Setup r={r} />` :53 | `<AnalystTargetRowChip row={r} />` |
| same | `CommonWatchRow`, after `<Sym r={r} />` :103, outside the chart button | same |
| `AntonacciTop10.tsx` | table, after `<Tag …/>` :159 [:173] | `<AnalystTargetRowChip row={r} cell />` |
| same | phone rows, after `<Tag …/>` :190 [:204] | `<AnalystTargetRowChip row={r} />` |
| `AntonacciCard.tsx` | after `{cardTitleRest(card)}` :159 [:158] | `<AnalystTargetRowChip row={card} />` |
| `AntonacciTab.tsx`, `FoldRow` | after `<SstSymbolLink>` :49 [:49] | `<AnalystTargetRowChip row={r} />` |
| `AntonacciTop10.test.tsx` | :281 [:306], the pinned import list | `'./AnalystTargetRowChip'` right after `'react'` |

Not on: funds and industry ETFs (no analyst target exists), the A to Z reference table (it is rendered while closed, so it would ask for
every name), the Watch List strip and its history rows.

## The patch

Made against ed574628. Save the block as a file and run `git apply --check <file>`, then `git apply <file>`, from the repo root.

```diff
--- a/frontend/src/components/AntonacciCard.tsx
+++ b/frontend/src/components/AntonacciCard.tsx
@@ -21,2 +21,3 @@
 import { PatternChart } from './PatternChart';
+import { AnalystTargetRowChip } from './AnalystTargetRowChip';
 import { SstSymbolLink } from './BrokenTrendSection';
@@ -158,3 +159,3 @@
         <div data-line="1" style={ANT_FIT}>
-          <SstSymbolLink symbol={card.symbol} />{cardTitleRest(card)}
+          <SstSymbolLink symbol={card.symbol} />{cardTitleRest(card)}<AnalystTargetRowChip row={card} />
           {(card.also || []).map((a) => (
--- a/frontend/src/components/AntonacciTab.tsx
+++ b/frontend/src/components/AntonacciTab.tsx
@@ -21,2 +21,3 @@
  */
+import { AnalystTargetRowChip } from './AnalystTargetRowChip';
 import { AntonacciCard } from './AntonacciCard';
@@ -48,3 +49,3 @@
     <li data-testid={`ant-${kind}-${r.symbol}`} style={{ ...ANT_FIT, fontSize: '0.78rem', padding: '0.15rem 0' }}>
-      <SstSymbolLink symbol={r.symbol} />
+      <SstSymbolLink symbol={r.symbol} /><AnalystTargetRowChip row={r} />
       <span className="mono"> · {r.rule ?? 'no setup'} · pivot {px(r.pivot)} · stop {px(r.stop)} · {r.state_if_clear === 'buy_ready' ? 'Buy-ready' : 'Ready'} if clear</span>
--- a/frontend/src/components/AntonacciTop10.test.tsx
+++ b/frontend/src/components/AntonacciTop10.test.tsx
@@ -280,3 +280,3 @@
     const imports = Array.from(code.matchAll(/from '([^']+)'/g)).map((m) => m[1]);
-    expect(imports).toEqual(['react', './BrokenTrendSection', './SymbolLink', '../lib/antonacci']);
+    expect(imports).toEqual(['react', './AnalystTargetRowChip', './BrokenTrendSection', './SymbolLink', '../lib/antonacci']);
   });
--- a/frontend/src/components/AntonacciTop10.tsx
+++ b/frontend/src/components/AntonacciTop10.tsx
@@ -21,2 +21,3 @@
 import { Fragment, useEffect, useState, type ReactNode } from 'react';
+import { AnalystTargetRowChip } from './AnalystTargetRowChip';
 import { SstSymbolLink } from './BrokenTrendSection';
@@ -158,3 +159,3 @@
                 <td className="mono" style={cell}><OpenButton row={r} open={open === r.symbol} onToggle={() => toggle(r.symbol)} /></td>
-                <td style={cell}><Ticker row={r} /><Tag text={tagWords(r, market)} /></td>
+                <td style={cell}><Ticker row={r} /><Tag text={tagWords(r, market)} /><AnalystTargetRowChip row={r} cell /></td>
                 <td style={cell}>{words(r.group) ?? '—'}</td>
@@ -189,3 +190,3 @@
               <OpenButton row={r} open={open === r.symbol} onToggle={() => toggle(r.symbol)} />
-              <Ticker row={r} /><Tag text={tagWords(r, market)} />
+              <Ticker row={r} /><Tag text={tagWords(r, market)} /><AnalystTargetRowChip row={r} />
               <span style={{ marginLeft: 6, fontSize: '0.76rem', opacity: 0.8 }}>{words(r.group) ?? '—'}</span>
--- a/frontend/src/components/CommonWatchCard.tsx
+++ b/frontend/src/components/CommonWatchCard.tsx
@@ -4,2 +4,3 @@
 import { memo, useId, useState } from 'react';
+import { AnalystTargetRowChip } from './AnalystTargetRowChip';
 import { CommonWatchChart } from './CommonWatchChart';
@@ -53,2 +54,3 @@
         <Setup r={r} />
+        <AnalystTargetRowChip row={r} />
         {r.is_top ? <span className="cw-chip">{CW_WORDS.topPick}</span> : null}
@@ -103,2 +105,3 @@
         <Sym r={r} />
+        <AnalystTargetRowChip row={r} />
         {opens ? (
```

**If a hunk does not apply:**
- `AntonacciTop10.test.tsx` on #35 alone: its pinned list has no `'./SymbolLink'`. Whatever the list holds, put `'./AnalystTargetRowChip'`
  right after `'react'`.
- `CommonWatchCard.tsx` on #37 without #39: the row line there is one button with the ticker inside. The chip is a link and must not go
  inside a button, so wait for #39.

## What it does on screen

- Nothing on file: the short grey text (`🔭 no data`), meaning unknown. It is not a low rating and never the warning colour.
- Loading or a failed read: nothing, not even a space. A row with no symbol: nothing, and nothing is asked.
- A tap opens the ticker's Analysis tab and does not open the row.
- One request for up to 200 names, never one per row. The closed "Blocked only by the market" fold draws its rows while closed, so
  its names join that request when the page opens.
- No double chip: every chart on these tabs is drawn `chartOnly`, which prints no chips. No outer-chip list needs an entry.

## Checked, and what is still owed

Checked 2026-12-27 on a scratch copy of ed574628 with this patch and this branch's chip files: `tsc` clean; the 25 test files that name
Watch List or Antonacci pass (801 tests); a throwaway test found one chip per card, row and fold row, and none inside a button or
another link. That is not the merged code: #40 and those branches conflict in other files.

Owed when the patch lands:
1. Run those tests again on the merged code, and compare the four row shapes typed in `AnalystTargetRowChip.test.tsx` with the real types.
2. Look at both tabs at 430 px.
3. Add a contract that the four files mount the row chip.
4. Remove "NOT MOUNTED YET" from the header of `AnalystTargetRowChip.tsx`, and the owed line in `analyst_targets_tab_2026_12_27.md`.
