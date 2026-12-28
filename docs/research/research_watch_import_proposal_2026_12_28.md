# 🔬 Research Watch List: how the private seed would get in (2026-12-28)

**PROPOSAL. NOT BUILT. Nothing is scheduled or writing. It needs Ajay's explicit yes.** The list itself:
`docs/chart_maps/research_watch_list_2026_12_28.md`.

## The seed

A private file outside git, readable by its owner only: `~/.cheetah/research_watch/seed_2026_12_28.json`. It names tickers, so it is never
committed, and no ticker is named here. It holds groups, tickers, ranks, reasons, notes, two flags of the source scan's day, the scan's
id, and the counts of our own check. No vendor number.

| group kind | pins | where they come from |
|---|---|---|
| cohort (2 groups) | 54 | the SEPA scan of 2026-12-26: price, ADR and sales check of that day |
| named watches (1 group) | 9 | the discussion of Dec 28 |
| themes (6 groups) | 15 | the themes Ajay gave |

9 groups, 78 pins, 77 names: one name is in two groups. The cohort was worked out again from the archived scan and equalled the list Dot
sent, name by name. The containers cannot see that folder, so the file goes in through standard input.

`backend/research_watch/seed.py` is built and pure: `check` names every problem of a seed, `docs` makes the documents, `plan` compares them
with what is stored. Nothing in it opens a file or a store.

## Needed first

- The pull request merged and deployed by him.
- HIS CALL #2 (import at all) and #7 to #9 (three listing questions) answered.
- `seed.check` on the real file answers no problem.

It does **not** need `WRITES_ON`, and does not change it. That constant opens the tab's own editing; the import would have its own lock,
`--apply`. Its one write function would live in `store.py`, still the only module that writes, and open the database behind that lock.
So importing alone gives a list he can read and not edit.

## Steps

1. **Dry run, the default.** Read the seed from standard input, read both collections, print the plan: to add, same, differs, restorable,
   archived by the owner, groups to add, and a hash of the plan. It writes nothing.
2. **Apply.** He starts it, once, with `--apply --plan <hash>`. A list that changed since the dry run gives another hash and is refused.
3. **What it may do.** Insert by `_id` only where nothing is stored (`$setOnInsert`), marked `import:seed_2026_12_28`, and bring back
   `restorable` pins. A second run adds nothing. It never changes an active pin, never brings back one he archived, never touches another
   collection.
4. **Check.** 9 groups, 78 pins, 77 names; the tab and the dry run agree; a second dry run says 0 to add.
5. **Undo.** `--undo import:seed_2026_12_28` archives the import's active pins that hold no change by the owner, so whatever he touched
   stays. Each gets a history entry by `import-undo:seed_2026_12_28`. Nothing is deleted.
   **The nine groups stay, empty.** The undo touches pins only, and no act of this list archives, renames or removes a group.

**A corrected import after an undo works, any number of times.** An archived pin whose last change is by that undo is `restorable`: it comes
back with the new seed's rank, flags, reason and notes, its first added date, and the day it came back. A pin he archived ends with an
entry by `owner`, so it stays archived. The server sets that word; nobody types it.

## Dates that matter

- **About 2027-02-09** the source scan is deleted (the archive keeps 45 days). After that the seed file is the only record: back it up.
- **The next refresh of the analyst targets** overwrites the copies behind the "20% or more under target" flag. The flag in the seed is
  the only record of that day; it is a dated note, not a live value.

## What stays unknown

- The ETF class on the day of the scan: it was not archived. Today's class was used, and it took out one fund.
- Whether these names do better than others: not measured, and this list is not a test of it.

## After it, separately reviewed

Dot's reading: `docs/chart_maps/research_watch_mcp_patch_2026_12_28.md`.
