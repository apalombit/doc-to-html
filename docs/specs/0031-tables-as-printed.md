# Tables as the page sets them: every cell placed, every row at its height

**Status: shipped 2026-11-30.** Alessandro, after spec 0030 shipped:
"write spec 0031 for the tables issues reported and implement general
solutions for them right away focusing on clean general solution for
Tables whose cells the parser didn't place". Branch `layout`, arm D2,
dev pages only. Baseline `P30-3`, spec 0030's last run.

**Read first**: [`0030-room-the-page-gives.md`](0030-room-the-page-gives.md)
§2 and §8, [`0028-whole-layout.md`](0028-whole-layout.md) §10.

---

## 1. What the reported faults turned out to be

Spec 0030's measurement put 16% of the dev pages' overflow in "tables
whose cells the parser did not place". **That label was too wide.** The
category was every part holding *one* line or cell with no box, whose
overflow therefore could not be split by cause. Measured on `P30-3`:

- **96.5% of table cells are placed**: 6,429 of 6,665 written cells.
- The 236 that are not sit on 39 pages, and half of them on six: c0439
  29, c0442 29, c0424 17, c0008 16, c0198 16, c0052 10.

So the tables were measured afresh, with the height budget off: each
table's drawn extent from its first line to its last against its
printed one, and each cell's drawn lines against its printed lines.

| | tables | drawn more lines than printed | off its printed extent |
|---|---|---|---|
| columns the page's (`_column_shares`) | 170 | 24 tables, 56 lines | 1,800 px |
| columns left to the browser | 86 | 20 tables, 178 lines | 2,600 px |

## 2. The causes, and what was tried

**Columns.** The 86 tables without the page's widths fail its guards:
a column placed in fewer than two rows (38), or two columns whose cells
cross (43).
- **Tried and dropped: the page's columns for every table.** Each edge
  between two columns where the fewest placed cells cross it, spanning
  cells and blank columns counted, the edges spread evenly over blank
  columns, and a guard at the gap in how many cells cross (none from
  0.40 to 0.65 of a table's cells). It drew 68 more tables at measured
  widths, and on balance worse: 234 → 281 lines more than printed, the
  tables off their printed extent by 4,411 → 5,196 px. Even the clean
  ones, with no cell crossing, were 6 worse and 4 better. A column
  known only from its header is not known (c0065, c0008), and the
  crossings are mostly `locate` giving one cell another's box (c0166's
  two `12.99`, each at the other's place). **The guards are right.**
- **Kept: a cell's lines below are its column's ink.** c0253's
  `PATIENT` over `Kayla Jackson`: the column was cut at the label's right
  edge, and the name wrapped.

**Rows.** `_row_pitches` gave a row its printed height only where it and
the next row were both placed. A row of unplaced cells was drawn at its
words' height, and so was the placed row above it. c0442's calendar,
five of its weeks unplaced, drew the month 272 px short.

**Placing.** Why a cell is not placed, from the sample of the 236:
- **its lines are not consecutive in tesseract's reading**: tesseract
  reads a row of cells line by line across the row. c0442's `2` over
  `Bank clearing day` is read as `2 3 4 5 6 7 8`, then `bank clearing
  day council meeting 18:30 …`, so the cell's words are never one run;
- **a single character**, `£`, `0`, `9`: too short to place alone;
- **its parts read into one string by the parser**: c0052's `A7 DATE OF
  BIRTH03/19/1988`, the field number, label and value in three places.

## 3. The steps

1. **Rows**: a written row none of whose cells were placed takes an
   even share of the room between the placed rows round it.
2. **Columns**: a cell's lines below are its column's ink.
3. **Placing**: a cell not found as one run of words is found line by
   line, each line under the one before it.

Each is judged by eye against `P30-3`, on the pages it moves.

## 4. Rules

- Local models only; the vault stays closed.
- No panel page in a test or to tune anything.
- The replay of `s14-result/` stays 21 of 21: a change to shared code
  (`locate`) is switched on for parsed pages only.
- Simple and general, with no page-specific rule.

## 5. Progress

### Steps 1 and 2, rows and columns — built 2026-11-29, run `T31`

**What they do** (`render._row_pitches`, `render._column_shares`):
- **Step 1**: the rows between two placed rows share the distance
  between their tops evenly. Only where every row between is written,
  and the share is no more than the tallest row the table shows between
  two placed rows:
  - a blank row is thinner than a written one. Shared evenly,
    receipt_0010's dashed rules each ran a few pixels long, and its
    lines sat 10–15 px low;
  - a gap can hold what is drawn beside the table. c0369's legend row,
    beside its picture, took the picture's height.
- **Step 2**: a cell's lines below count in its column's left and right.

**Measured**, every table of the dev pages, height budget off, against
`P30-3`: off their printed extent by 4,411 → 4,045 px; lines more than
printed 234 → 232. Twenty pages change.

**By eye**, the pages that moved most:

| page | | the element |
|---|---|---|
| c0442 | better | the calendar's weeks at about their printed height, where they were squashed into a third of it; the header row drawn as tall as a week |
| c0253 | better | `Grant Holloway, MD` on one line, the patient grid at its printed columns |
| c0134 | better | `DATE PACKED 14 January 2027` in two lines as printed, not four |
| sample_semantic_0005 | better | Introduction and TL;DR beside one another nearer their printed widths |
| c0028 | same | |
| c0095 | same | the form's rows a few pixels nearer their printed height |
| c0292 | same | |
| c0424 | same | |

### Step 3, placing — built 2026-11-29, run `T31-3`

**What it does** (`locate._from_parts`, on parsed pages only:
`locate(…, parts=True)` from `parser_first`): a Cell no run of words
matched is cut in two at every point. Where one part is exactly a run
of words on one line, the other is looked for on the line straight under
it (or over it), among the runs that start within the first part's
width, matched as a whole Cell is (`MIN_SIMILARITY`, the same digits).
The Cell takes the two runs' box where one place is best; none where
two are as good, or where a word is inside a box already placed.

**Measured**, the dev pages against `P30-3`: table cells unplaced 236 →
191, on seven pages (c0442 29 → 11, c0065 9 → 0, c0221 6 → 1, c0011
6 → 1, c0052 10 → 5, c0075 9 → 7, c0095 6 → 5), and one prose line on
c0532. At the page's height 224, the same; named 14, the same.

**By eye**, the eight pages it moves: **4 better, 1 mixed, 3 the same,
none worse.**

| page | | the element |
|---|---|---|
| c0442 | better | the calendar a grid of weeks at about their printed height, its seven columns equal, each day's words at its cell's top |
| c0052 | better | the return's field rows at their printed height |
| c0221 | better | the report's section grid in regular type, as printed, where values were big and bold |
| c0011 | better | the survey's header fields under its title, as printed |
| c0065 | mixed | the score sheet's rows at their height; two header cells drawn big and bold, their label and value measured as one |
| c0532 | same | `Pier 9 Hall, Seattle` big and bold as printed, its `VENUE` label with it |
| c0075 | same | |
| c0095 | same | |

**Left unplaced**: a cell in three lines (c0442's `7`, `Footpath working
party`, `09:00`); a footnote mark the reader wrote as a digit (`Bank
clearing1day`, its `¹` read `1`); a single character (`£`, `0`).

## 6. Outcome — 2026-11-29, `P30-3` to `T31-3`

| | `P30-3` | `T31-3` |
|---|---|---|
| table cells placed | 6,429 of 6,665 | 6,474 |
| tables off their printed extent, budget off | 4,411 px | 3,930 px |
| at the page's height | 224 | 224 |
| named by the check | 14 | 14 |

Lines drawn past the printed, per cell: c0065's header grid 0 → 6, its
cells drawn big and bold (the mixed page); the rest within a line or
two either way. c0442's count, 5 → 23, is the measure's: it takes a
table's median cell for one line, and every cell of the calendar is
printed in two.

By eye over the three steps: **9 pages better, 1 mixed, none worse**
(c0442, c0253, c0134, sample_semantic_0005, c0052, c0221, c0011 better;
c0065 mixed).

**Tried and dropped**: the page's columns for every table (§2).

**Left**:
- a cell in three lines or more, a footnote mark read as a digit, a
  single character (step 3's list);
- a table whose rows the reader put in the wrong columns: c0079's
  checklist, its description alone in the first column though printed
  across three, so its columns stay the browser's;
- a table drawn wider than printed (c0360's `Precio hora nocturna`);
- `locate` giving two cells of one text each other's box (c0166's
  `12.99`), which a column's measure survives but a cell's looks do not.

**Shipped — Alessandro, 2026-11-30: "ok ship it".**
