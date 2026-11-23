# The panel's remaining causes, worst page first, on dev first

**Status: open, 2026-11-23, issue #50, branch `causes` (cut from
`milestone`).** Decided by Alessandro on 2026-11-22 (round 14: "Ok close
here and move on"): spec 0026's "What is left on the panel", the worst
page first, each cause reproduced and mended on dev pages first. Arm
D2 only; **the vault is not for now**.

**Read first**, in order: `CLAUDE.md`'s READ THIS FIRST;
[`../status.md`](../status.md); [`../glm-ocr.md`](../glm-ocr.md);
[`0026-milestone-panel.md`](0026-milestone-panel.md)'s "Outcome — the
spec" and "Outcome — part two (a)"; [`0025-page-skeleton.md`](0025-page-skeleton.md)'s
§3a (how the skeleton cuts); [`../agents/review-criteria.md`](../agents/review-criteria.md);
then this spec.

---

## 1. The causes, in order

Spec 0026's "What is left on the panel", in its order, its numbers
kept. **Sizes in prose (5) go last**, after structure and words: a
paragraph drawn smaller, its words all in, is minor (Alessandro, round
14, on c0196).

| # | cause | stage | panel | on dev |
|---|---|---|---|---|
| 1 | a grid of cards the page draws no box round: the parser reads it column by column, the cut down wins over the gaps across between its rows, the lanes hold cards and lifted blocks | ③a, the order rule | c0456 | c0384 |
| 2 | a grid part across several cards, its table read joining them | ③a, 3c | c0476 | not yet looked for |
| 3 | cards spread, one tall with a code fence as its heading | not read from the IR | c0575 | — |
| 4 | a payment card in three boxes, its labels parted from their values; its boxes are found, the fault is lower | not read from the IR | c0129 | — |
| 6 | a box regrouped, measured differently: the net pay at 0.9 where L5 measured 1.6 | ④ | c0121 | c0198 (spec 0025's fault 1) |
| 7 | the reader returns a table row as one cell (`TOTAL(33items)54.44`), so (b) has one cell to keep | the parser's reader | c0128 | — |
| 8 | one each: a footer's right part torn off (c0074); a one-line banner title broken (c0334); a heading at 2.9 times (c0034); a fill added behind a photo (c0527); a page 1.15 of its height (c0547) | ③, ④, ⑤ | five pages | — |
| 5 | sizes in prose: a parser block of its own measured small (`Mondays.` 0.6); a paragraph drawn at half size. **Minor** | ④ | c0334, c0196 | spec 0025's left fault 2 (c0246, c0439, c0407) |

## 2. How each cause is worked

As spec 0026's part two:
- **reproduced on dev pages first**, or recorded as not found; a
  pool of dev pages that show it, **5 drawn at random** (seed
  recorded), 5 more if unclear, then decide;
- drawn offline from the recorded regions, `tools/d2.py --regions
  L5-D2-dev --grids`, no conversion; the panel pages are never drawn,
  read or used to tune;
- **harm drawn from the pages the rule touches**, and **none worse**;
- a direction that does not work is dropped;
- tests minimal: the changed files' tests, the replay of `s14-result/`
  when shared code moves, `mypy src/`;
- one commit a cause, its outcome written here.

## 3. Steps

| step | what | done when |
|---|---|---|
| 0 | this spec, issue #50, branch `causes` | done 2026-11-23 |
| 1 | **prove first**: `tools/replay_run.py tests/frozen/s14-result` 21 of 21, `mypy src/` | both hold — done 2026-11-23: 21 of 21 byte-identical, 0 asked differently; `mypy src/` clean |
| 2 | **cause 1**, measured first, offline over the dev pool's regions: the parts where a gap across runs through every column while the order goes down a column, and how many of them are two columns of running text; then decide whether the order may lose to such a gap | the two numbers here; the rule judged by eye, none worse — done 2026-11-23: 144 parts on 96 pages, 20 of them running text; the order loses only to rows of items; 6 pages touched, 5 better, none worse (outcome below) |
| 3 | causes 2, 3, 4, 6, 7, 8, one at a time | each mended or recorded as not found or dropped |
| 4 | cause 5, sizes in prose | likewise |
| 5 | **stop for his call** before any panel run; when he names it, `tools/batch.py M3-D2-L3 --arm d2 --pages l3` (about 25 minutes), judged by eye against `M2-D2-L3` | his call |

## 4. Rules

- **Local models only.** Never pass `unseal=True`.
- **No panel page is used in a test or to tune anything**, c0001 and
  c0002 above all. A fault seen on a panel page is reproduced on a dev
  page first.
- **Today's pipeline stays as it is**: every change is D2's alone; the
  replay of `s14-result/` stays 21 of 21.
- **The parser's weights, prompts and settings untouched**
  (`glm-ocr.md` §5).
- **One conversion at a time, nothing beside it**; every Chrome job
  finished before a model call. Never edit `src/` while a batch runs.
- **Run nothing he has not asked for.** No panel run until he names it.
- **Judge by eye** (`review-criteria.md`); a number is a pointer to a
  page.

---
## Outcome — cause 1, rows of items read column by column, 2026-11-23

**Measured first**, offline over the 231 dev pages' recorded regions
(`L5-D2-dev`), no model: each page's skeleton with the cutter
instrumented at every part where it took a cut down.

- **144 parts on 96 pages** have a gap across that runs through every
  column while the parser's order goes down a column: the cut down sets
  fewer pairs against the order than any cut across, so it wins. 40 of
  them end as grids (a form's fields read column by column, which 3c
  reads as a table), 85 as columns, 19 merged into a parent or kept
  flat by the check.
- **20 of them, on 15 pages, are two columns or more of running text**
  (half a column's words or more in `text` blocks of twelve words or
  more, not list items): newsletter_0008, paper_0018, c0407, c0317,
  c0398 among them.
- Reading the 144: most are not grids of items at all. A row of
  headings over their columns (`SECTION A | B | C`, `TO BEGIN | MAIN
  COURSES`), labels over their values (`SCADENZA` over its date), a
  sidebar beside a main column. **So the order may not lose to every
  such gap**: cut across, a heading or a label would be torn from what
  it heads, and running text cut into rows.

**Decided: the order loses only where the part is rows of items.**
`skeleton._Cutter._rows_of_items`: where the cut taken would be down,
the part is cut at every gap across within `ITEM_GAP` (half a line) of
the widest and at every gutter, and the gap across wins when the cells
are each an item:
- every cell holds two blocks or more (never a lone heading, label or
  value), and one holds more than a field's `GRID_CELL` (cells all of a
  field's size are a form's grid, as before: c0493's dates under their
  labels);
- every gap across inside a cell is half a line narrower than the
  narrowest gap between rows: the page sets its items apart wider than
  anything inside one, and a paragraph gap two columns share by chance
  is no wider than the others;
- each row's cells start within half a line of each other.

The rows it makes are marked (`Part.items`) and **never a grid**: the
first build let `_grids` read a row of items line by line as a table
(c0585's two cards, c0187's two tables, c0548's three questions) and
called c0429's four titled tables one grid. Both were caught on the
trees before anything was drawn.

**Its reach: 6 of 231 dev pages**, none of the 20 running-text parts,
none on the 24 `arr.two_columns` pages. The pool that shows the fault
is the reach itself, fewer than two draws, so all six were judged:
`tools/d2.py X1 --pages … --regions L5-D2-dev --grids --previous X0`.

| page | before | after | |
|---|---|---|---|
| c0384 | questions 3 and 4 started 25 px apart | on one line, as printed | **better** |
| c0585 | `03 STUDIO` 40 px above `04 CAMPUS` | on one line, as printed | **better** |
| c0263 | the third row's `ACTIONS` and `CHANGE REQUESTS` 30 px above `NEXT TWO WEEKS` | the row on one line, as printed | **better** |
| c0187 | `YEAR TO DATE` 12 px below `TIME OFF` | on one line, as printed | **better** |
| c0548 | the three plan cards at three heights; the three questions under them at three tops | the cards one height, the questions on one line, as printed | **better** |
| c0439 | | pixel for pixel the same | same |

**5 better, 1 the same, none worse.** D2's code only (`skeleton.py` is
called by D2 alone); `tests/test_skeleton.py` has four more tests (rows
of items cut into rows; two columns of paragraphs sharing one gap stay
columns; a row of items no grid; a field grid under a heading still a
grid), each failing without its rule. c0456 itself is a panel page and
is not drawn: the panel run will say whether it is reached.

