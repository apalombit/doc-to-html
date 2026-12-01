# A cell in the lines the page prints it in

**Status: shipped 2026-12-01.** Alessandro, after spec 0031 shipped, on
its next item, a label and its value the parser joins into one cell: "go
for it, keep simple and general - test over random 10". Branch `layout`,
arm D2, dev pages only. Baseline `T31-3`, spec 0031's last run.

**Read first**: [`0031-tables-as-printed.md`](0031-tables-as-printed.md)
§2 and §5, and `linebreaks.py`, the same rule for a paragraph's lines
(spec 0024, part two, direction 3).

---

## 1. The fault

A printed cell often stacks two lines: a small label over its value, a
name over an address, a day's number over its event. The parser returns
such a cell in one of two shapes:

| the parser returns | example | drawn |
|---|---|---|
| the line break kept | c0052 `D1 ROUTING NUMBER⏎0 8 3 0 0 0 1 1 4` | right: the value a line under the label (`Cell.below`), placed, measured and drawn on its own |
| the line break dropped | c0052 `A1 FIRST NAME AND MIDDLE INITIALCorinne M.` | wrong: label and value run on in one line at one size |

Where it drops the break, the cell is drawn at its label's size, placed
on the label alone (c0052's A1–A9, c0065's `1 APPLICANT LAST NAME
HOLLOWAY`), or at one size measured over both lines (c0065's `2 FIRST
NAME, M.I. DESMOND R.`, big and bold). Where it keeps the break, the two
lines are set in different type in 104 of 143 cells (`T31-3`, size,
weight, caps or face). The criteria call it a major: "label-over-value
flattened".

**How many** (`T31-3`'s output, counted 2026-11-30): 153 table cells on
29 pages keep the break. 115 cells on 32 pages show a dropped one as
glued text, `INITIALCorinne`; about two in three of a random 40 are real
joins. A join with a space (c0065's fourteen fields) does not show in
the text.

## 2. The rule

**A cell breaks where the page breaks it.** `locate` reads the page with
tesseract, line by line. Where a table cell's words stand on two printed
lines or more, its text is cut there, and each line after the first is a
`Cell.below` with its own box: the shape the parser gives when it keeps
the break, which every pass after `locate` handles already.

A wrapped cell is cut too: the criteria set every line where printed,
paragraphs included.

## 3. The steps

1. **Find a cell as a stack of lines** (`locate`): a run of words on one
   line matching the start of the cell, then a run on each line straight
   under it, starting within the first line's width; the stack matched as
   a whole cell is (`MIN_SIMILARITY`, the same digits). For a cell no
   run placed, and for one placed on a run three letters or more shorter
   than its text — its label alone. It replaces spec 0031's
   `_from_parts`, two lines with one read exactly.
2. **Cut a cell at its printed lines** (`locate`): a table cell placed on
   words standing on two printed lines or more, by a stack or by one run
   that wraps, is cut by its letters matched to tesseract's in order —
   so a glued `INITIALCorinne` is cut too.

Judged by eye against `T31-3` on 10 random pages of those it moves, and
the repairs that judging called for confirmed on a second random 10.

## 4. Rules

- Local models only; the vault stays closed.
- No panel page in a test or to tune anything.
- The replay of `s14-result/` stays 21 of 21: parsed pages only
  (`locate(…, parts=True)`, `_SLOTS`).
- Simple and general, with no page-specific rule.

## 5. Progress — 2026-11-30

### Built

- **Step 1, the stack** (`locate._from_stack`), with four repairs the
  judging called for:
  - **Linear.** Each line under the first is one run: the longest of the
    ends that continue the cell best (`TIE`). Every end was tried on every
    line at first, and c0072's long W-9 cells, over lines of short words,
    ran 15 hours on one page. Now 184 s, the slowest of the dev pages.
  - **No run over a column gap** (`WORD_GAP`, three letters). c0075's
    `(c) Check here if the` took the next column's `(d) Qualified` for
    its `qualifying`.
  - **Any Zone's unplaced line**, as spec 0031's `_from_parts` did.
    Tables only had lost c0532's `Pier 9 Hall, Seattle`, its size and
    weight with it.
  - **A label another cell holds may open the stack**, on its first line
    only. c0532's `VENUE` is read into the line of labels and into the
    venue both. A held word on a line under the first rules the stack out
    (c0328's `Mrs P.`, inside a neighbour's box drawn too wide).
- **Step 2, the cut** (`locate._in_lines`), as planned.
- **A closing stop is no size** (`looks._two_sizes`). A part read off
  one glyph is not set apart: c0065's `DESMOND R.` and c0052's `Corinne
  M.` drew ` R.` and ` M.` at a quarter of the size. Also mends c0167's
  `Tamsin R.` and c0553's `en 24 h.`, both drawn clipped in `T31-3`.
- **`tools/d2.py --timeout`** (default 600 s). A page that runs past it
  is stopped and named, and the run fails at its end. Each page is printed
  as it finishes.

**Tried and dropped: step 3, each line held to one line.** It moved
nothing visible on the first ten. It set c0075's header lines at 0.7 of
an already small size, in a column the browser drew narrower than
printed.

### By eye, against `T31-3`

First ten, random over the pages the first run moved (seed 32), after
the repairs:

| page | | the element |
|---|---|---|
| c0052 | better | A1–A4, A6, A8: label over value, as printed |
| c0065 | better | the header grid's twelve fields label over value, the values bold, where two were big run-on lines |
| c0011 | better | household, person, interviewer and date of completion label over value |
| c0095 | better | the left column's fields label over value; the values grey, not black |
| c0177 | better | the IBAN on its own line |
| c0075 | mixed | the headers break where printed, and the lines after the first are drawn smaller (0.73 against 0.86), a pixel apart at 7 px type, where the page sets one size |
| c0028, c0134, c0191, c0299 | same | moved by the hold alone, which was dropped |

Second ten, random over the rest (seed 33):

| page | | the element |
|---|---|---|
| c0442 | better | most days' number over its event, bold and red as printed |
| c0221 | better | the general data grid label over value; section 3 at its printed height |
| probe_payslip | better | gross pay, deductions and net pay label over value, the values bold |
| c0197 | better | `15. DELIVER TO F.O.B. POINT ON / OR BEFORE (Date)` and `QUANTITY / ORDERED / (c)` broken as printed |
| c0489 | better | `Stonecrop Marsh / Lake Erie` |
| c0141 | better | the footer line broken as printed |
| c0167 | better | `Tamsin R.` whole |
| c0553 | better | `en 24 h.` whole |
| c0227 | worse, slightly | `2 comprimés … 4 fois / par jour`: its first line wraps again in a column drawn narrower than printed, `fois` alone |
| c0532 | same | worse until repaired (step 1's third repair) |

Pages the repairs moved, against the run before: c0360 (the opening
paragraph black and indented, not blue) and c0402 (`12.4 Real and
nominal` red) better. c0317, c0394, c0404 and c0407 the same. c0522
slightly worse: the conditions paragraph indented, with a gap, where
the page prints neither. c0328 as `T31-3`.

## 6. Outcome — `T31-3` to `T32-4`

- 32 of 231 dev pages move; 107 table cells drawn in their printed lines.
- Over twenty random pages: **14 better, 1 mixed, 1 slightly worse, 4
  the same**. Of the pages the repairs moved, 2 better, 1 slightly worse.
- The replay of `s14-result/` is 21 of 21.

**Left**:
- A cell the parser joins with a space and tesseract reads on one line
  with its neighbour's words: c0052's `A5 CITY`, `A7 DATE OF BIRTH`,
  `A9 DAYTIME TELEPHONE`; c0065's `3 DATE OF BIRTH`.
- A cut line drawn at its own size, a pixel apart from its first line's
  at small type (c0075).
- A cut line wrapping again in a column drawn narrower than printed
  (c0227).
- c0522's indent.

**Shipped — Alessandro, 2026-12-01: "Go on".**
