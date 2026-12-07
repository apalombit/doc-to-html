# The panel's remaining causes, worst page first, on dev first

**Status: closed 2026-11-23 with no panel run (Alessandro: "move on,
don't rerun"); issue #50, branch `causes` (cut from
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
| 3 | causes 2, 3, 4, 6, 7, 8, one at a time | each mended or recorded as not found or dropped — cause 2 reproduced on dev, its guard dropped for now; cause 3 mended, 2 of 2 dev pages better; cause 4 mended, 11 of 11 dev pages better at the end; cause 6 mended, 6 of 10 better, none worse; cause 7 mended, 1 of 2 better, 1 mixed; cause 8: c0074's torn footer mended, 5 of 12 better, none worse; c0334, c0034, c0527 not found on dev; c0547 found in part, not mended (outcomes below) — done 2026-11-23 |
| 4 | cause 5, sizes in prose | likewise — done 2026-11-23: a line on strokes alone left unmeasured, 2 of 12 dev pages better, none worse (outcome below) |
| 5 | **stop for his call** before any panel run; when he names it, `tools/batch.py M3-D2-L3 --arm d2 --pages l3` (about 25 minutes), judged by eye against `M2-D2-L3` | his call, 2026-11-23: no run, move on to the layout (spec 0028) |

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

## Outcome — cause 2, a grid read across items, 2026-11-23: dropped for now

**Reproduced on dev.** At today's code (with cause 1) the skeleton makes
**58 grids on 43 dev pages**; all were read by the reader in its table
mode (`Y0`) and each table set against its grid. Most are forms' fields
and read as a cell per field. **On 5 the reader wrote one row, a whole
item in each cell**: c0543's three price cards, c0285's two metric
cards, and the name and role blocks of c0347, c0350 and c0518. Drawn as
one table, the items lose their own looks: c0543's cards their white
and orange fills and their prices' size, c0285's `1,284` and `+9
points` drawn at the cells' size, c0347's `Dr Miriam Clegg` joined to
her title on one line. A grid across items is not always a loss:
c0191's three titled panels, read as one 8 × 8 table, are nearer the
page than their fragments (without it the Deductions panel falls under
Employee, 1.33 of the height).

**Tried: a grid read as one row of whole items keeps its fragments**
(`with_grids`, the guard refusing exactly those 5 on dev). By eye,
`tools/d2.py Y1 --previous Y0`:

| page | the table (before) | the fragments (after) | |
|---|---|---|---|
| c0285 | `1,284`, `+9 points` at the cells' size | set large in their cards | **better** |
| c0347 | `Dr Miriam Clegg Consultant` on one line; `ROUTINE REFERRAL Date:24 October` on one | the name bold over its title; `ROUTINE REFERRAL` in its frame, the date set right | **better** |
| c0350 | `For the Provider` bold | regular, as printed; `Mei Duarte` centred (minor) | **better** |
| c0543 | the three cards one plain table, their fills lost, `$19 /mo` at body size | the fills, the prices and the buttons back; but the headline drawn at the house size | mixed |
| c0518 | the signatures as plain text, no signature lines | the lines back; but `Kwame Hughes`'s signature a 6 px speck, a printed name's bold lost | **worse** |

**Dropped** (none worse is the bar): the guard is right about the
items, but the fragments it keeps are measured worse than the table
draws them, on two pages, and both faults are the measuring's:
- **c0543's headline**: `style.title_sizes` keeps a Title's size only up
  to `LARGEST_EM` (4.0 of the body). With the table, the page's body
  glyph made the headline 3.92; with the cards' many small lines it
  falls just under that, the headline measures above 4.0, and it is
  drawn at the house size. A measure moving when the page is regrouped:
  cause 6's kind.
- **c0518's signature**: a script line measured at 0.5 of the body.

**What would have to become true** for the guard to return: a Title
over `LARGEST_EM` by a measure that does not move with the grouping, and
a script line measured at its size. Re-try it when cause 6 or cause 5
moves either. As it was built, in `parser_first`, `with_grids` skipping
a grid where `_side_by_side(content, words)` holds (`words` its
fragments' words, pictures left out):

```python
def _side_by_side(content: str, blocks: Sequence[Counter[str]]) -> bool:
    rows = [re.split(r"<t[dh]\b", row)[1:] for row in re.split(r"<tr\b", content)[1:]]
    rows = [cells for cells in rows if cells]
    if len(rows) != 1 or len(rows[0]) < 2:
        return False
    return all(sum(1 for words in blocks if words and not words - _words(cell)) >= 2
               for cell in rows[0])
``` Whether it reaches the panel's
c0476 is unknown: c0476's grid is said to join three dishes, which
need not be one row.

## Outcome — cause 3, a code fence drawn as a heading, 2026-11-23

**Reproduced on dev.** c0575's heading ```` ```markdown ```` is the
reader's answer for a crop it saw no text in: an empty code block. On
the 231 dev pages the parser gives such a block 9 times. 5 are on a
picture's label (`header_image`, `footer_image`) and are drawn from
their pixels. 2 are code (`algorithm`, c0024). **2 are on a label of
text**: c0191's logo labelled `header`, c0366's bar chart labelled
`paragraph_title`, and both were drawn as the words ```` ```markdown ````.

**What shipped** (`adapter.regions_of`): a region of text whose content
is an empty code block is a picture (`header_image` for a `header`,
`footer_image` for a `footer`, else `image`), drawn from its pixels. It
reaches those 2 dev pages, both judged, `tools/d2.py Z1 --previous Z0`:

| page | before | after | |
|---|---|---|---|
| c0191 | the logo drawn as ```` ```markdown ```` in a dark box | the tree logo, as printed | **better** |
| c0366 | the chart drawn as ```` ```markdown ```` set huge across the page, over three answers | the chart in the sidebar, as printed | **better** |

D2's code only (`regions_of` is called by D2 alone; `render` takes only
`adapter.ENGINE`); `tests/test_adapter.py` has one more test, failing
without the rule. **Not known**: whether c0575's spread cards follow
from its fenced heading, or are a fault of their own; the panel run
will say.

## Outcome — cause 4, a row's outline drawn as one box, 2026-11-23

**On the panel**, read from c0129's IR: the payment card's fields are a
titled 2×2 grid, and a frame round one row of values is drawn as one box
round both, parting them from their labels. **Reproduced on dev**: the
page draws a box round each field, and `style.rectangles` also finds the
row's outline, a frame whose edges are its field boxes'. `_outline`
dropped an outline only when the boxes inside it each held two blocks or
more, and a field box holds one, so the outline stayed a container: one
box round the row's values, twice their height (c0153, c0218, c0249).

**What shipped, two parts.**

1. `skeleton._containers`: the outline test sees boxes that hold one
   block too. Such an outline is still cut as one unit, so no cut moves,
   but it is not drawn (`drawn=None`); each value keeps its own box from
   `parser_first.measure`. A first try widened `_outline` itself, which
   moved the cuts: c0249's ACTIVIDAD block was scrambled, so it went.
2. `render._inset`, D2's Zones only (`adapter.ENGINE`): a box's padding
   is the nearer side's on both sides. It was the left side's: c0153's
   money is set to the right of its box, so each box was padded 187 px
   on both sides and the row's two values wrapped one under the other.
   Ungated, it moved 1 of `s14-result/`'s 21; gated, the replay is 21 of
   21.

**Judged by eye.** Part 1 reaches 13 dev pages; 11 renders move
(c0221 and c0511 move in the skeleton only). All 11 judged, the order
drawn at random (`tools/d2.py V2 --previous V1`):

| page | before | after | |
|---|---|---|---|
| c0091 | the four B sections in one box | each in its own box, as printed | **better** |
| c0028 | the inspector's signature and date in one box | two boxes, as printed | **better** |
| c0218 | ALLERGIES, ISSUED, REPEATS in one tall box | a box each; the page 1.19 → 1.09 of its height | **better** |
| c0055 | FULL NAME, DATE OF BIRTH, NHS NUMBER in one box | a box each, ADDRESS and MOBILE sharing a row | **better** |
| c0249 | field rows in tall merged boxes; 1.32 of its height | a box per field, ACTIVIDAD in order; 1.06 | **better** |
| c0350 | merged field boxes; 1.17 of its height | a box per field; 1.06 | **better** |
| c0004 | TOTAL DUE $246.00 in one box with CHECK NO. 4471 | each in its own box | **better** |
| c0275 | PLACE and CHAIR cut off from their values | DATE, TIME, PLACE, CHAIR each beside its value | **better** |
| c0235 | COMMITTENTE and P.IVA STUDIO without a box | each in its box, as the other fields | **better** |
| c0181 | one box spanning each row of fields | a box per field | **better** |
| c0153 | C7 to C14 in merged boxes; 1.73 of its height | a box per field, but C9 to C12's money stacked, one value under the other | mixed |

Part 2 reaches 3 dev pages, judged (`tools/d2.py V3 --previous V3a`):

| page | before | after | |
|---|---|---|---|
| c0153 | C9 to C12's money stacked | `$3,400` beside `$5,125`, `$9,000` beside `$78,475`; 1.39 of its height | **better** |
| c0065 | `Part 2: Pass Fail` broken over four lines; Part 3's table squeezed | each on one line, the table wider | **better** |
| probe_email | the attachment chips' names inset far from the left | inset as printed | **better** |

So c0153 is better at the end of both. **Left on it**: the money is set
at the left of its box where the page sets it at the right, and C7/C8
and C13/C14 still sit in one box each, their rows drawn by the page as
one frame round two field boxes with no row of labels between.

## Outcome — cause 6, a line's box taking in its neighbour's, 2026-11-23

**On the panel**, read from c0121's IR: the net pay `$1,783.31` is a
Zone of its own under `Net pay, deposited to account ending 7741`. Its
line's box starts at 0.738, the Zone's top (0.748) less the crop's
`PAD_Y`, and so holds the foot of the line above. `looks._glyph` sizes a
box by the median of its printed lines, and the two gave 0.9 where the
value alone measures 1.6 (L5, where both lines were one Zone).
"Regrouped" was the occasion, not the cause: the box is cut from a crop
padded into the Zone above.

**Reproduced on dev.** Over the 231 dev pages built offline, 86 line
boxes lie partly in another Zone; 21 reach past their own Zone's top or
foot. c0424 is c0121's case three times: `1 120 × 980 × 420 mm` under
`HAUTEUR × LARGEUR × PROFONDEUR` and `52 dB(A) à 1 m` under `NIVEAU
SONORE`, each measured 0.81 and drawn small. The boxes come from
tesseract's words (`place`) as often as from the crop's ink (`_from_ink`).

**What shipped** (`parser_first.own_lines`, D2's alone, after
`locate`): a printed line lying wholly outside its Zone's box leaves the
Cell's box, which becomes the ink that is left. A printed line is a run
of the Zone's type parted at `MIN_ROW_GAP` blank rows, so an accent
stays with its letter. A line crossing the Zone's edge stays, and a box
with no line inside its Zone is left as it is. It cuts 16 boxes on 10
dev pages, and all 10 were judged (`tools/d2.py X1 --previous X0`):

| page | before | after | |
|---|---|---|---|
| c0424 | `1 120 × 980 × 420 mm` and `52 dB(A) à 1 m` small | at the other values' size, as printed | **better** |
| c0219 | the date of birth `09/02/1951 (75 y)` tiny | at the body's size, as printed | **better** |
| c0574 | `Book your first visit` a speck on its button | readable, as printed | **better** |
| c0600 | two `Book a place` at 0.78 | at the body's size, as printed | **better** |
| c0199 | `Approvals` and `Terms and conditions` in white chips on their blue bars | white on the bars, as printed | **better** |
| c0511 | `HOS-0048213` at 1.17 | at 1.78, nearer the page's | **better** |
| c0195 | `Mercado Sol Alimentos Ltda.` faintly red | grey | the same |
| c0011 | `Part time` black on its black bar | the same, larger | the same |
| c0208, c0374 | — | the render unchanged | the same |

6 better, 4 the same, none worse. `tests/test_parser_first.py` has
three cases (`TestOwnLines`), the first failing without the rule.
**Not known**: whether c0121's `64.5 hours` slid right follows from the
same box; the panel run will say.

## Outcome — cause 7, a total read as one cell across its table, 2026-11-23

**On the panel**, read from c0128's regions: the reader wrote the
receipt's total as `<td colspan="2">TOTAL(33items)54.44</td>`, one cell
across both columns, so the row held one measured Cell and the table's
one size per role (spec 0026, part two (b)) had nothing to set apart.
**Reproduced on dev**: over every dev table, a row of one cell across
the table, a label then an amount, in a table whose last column is
amounts: c0185's `Net total £39,857.00` and `VAT at 20% £7,971.40`
across a five-column schedule, drawn at its left as one line where the
page prints each amount in a column, and invoice_0001's `Total:
$385.00`, printed together at the right.

**What shipped, two parts.**

1. `adapter._amounts_apart` (D2's alone): such a row is two cells, the
   label across all but the last column and the amount in the last.
   Only where the last column holds an amount in at least half its rows
   (two at least), and the amount prints the column's decimals, one
   place at least, so a section row `Phase 2` stays one cell. No word
   is added or lost. It splits 3 rows on 2 dev pages.
2. `render._flush_right`, D2's Zones only (`adapter.ENGINE`): a row of
   a label and its amount only, the label measured flush against the
   next column with room before it, sets the label right. Split alone,
   invoice_0001's `Total:` went to the far left, parted from its
   amount. First built for any entry so set, it moved 18 dev pages, and
   c0139's IMPORTO column came out ragged; narrowed to a label beside
   an amount, c0439's `Weight` was still set right beside `Approx. 95
   g`; narrowed to an amount (`adapter.AMOUNT`), it moves
   invoice_0001 alone. The replay of `s14-result/` holds, 21 of 21.

**Judged by eye**, every page either part touches (`tools/d2.py Z2c
--previous Z0c`):

| page | before | after | |
|---|---|---|---|
| invoice_0001 | `Total: $385.00` at the left | `Total:` and `$385.00` together at the right under the prices, a column's gap between them | **better** |
| c0185 | `Net total £39,857.00` and `VAT at 20% £7,971.40` at the left, each one line | each amount in the amounts' column, its label still at the left, the table's width from it | mixed |

1 better, 1 mixed, none worse. **Left on c0185**: the page prints its
totals as a small table of their own at the right, and the reader
joined them to the schedule and lost the third, `Total payable
£47,828.40`; the reader's fault, not mended here. **Not known**: whether
c0128 now keeps its total's size; the panel run will say.

## Outcome — cause 8, one each, 2026-11-23

### c0074: a footer line's right part torn off

**On the panel**, read from c0074's skeleton: the footer prints three
parts on one line under the signature table, and the table's box runs a
few pixels into that line. With no gap across, the skeleton lifted the
table as a last resort and cut down, and `Form 8822 (Rev. 2-2021)`
became a lane of its own beside the whole table, drawn under it, off its
line. **Reproduced on dev**: c0075 (the same IRS form family), the
schedule's snapped box 0.04 of a line into `For Paperwork Reduction Act
Notice…`, and `Form 2441 (2025) Created 3/18/25` drawn high on the
right; c0197, its table 0.15 and 0.19 of a line into its two footer
parts, and `OPTIONAL FORM 347 (REV. 2/2012)` drawn below its line.

**What shipped** (`skeleton.SLIVER`, D2's alone): a block's box may run
a quarter of a line into the top of the block below, and the two still
stand one above the other, in the cut and in the check. Over the dev
pool, such overlaps run on with no empty band (86 pairs at 0–0.1 of a
line, 99 at 0.1–0.2, 105 at 0.2–0.3 …), so the constant is the least
that holds the two pages. A pinned case moved with it: rows that exactly
touch, label beside value, are now cut as rows of pairs, still never a
column of labels; the test now overlaps them by a third of a line to
keep testing the order's refusal.

**Judged by eye.** It moves 33 dev skeletons. c0075 and c0197, and 10
of the other 31 at random (`tools/d2.py S1 --previous S0`):

| page | before | after | |
|---|---|---|---|
| c0075 | `Form 2441 (2025) Created 3/18/25` in a lane at the right, mid-page; the form squeezed beside it | on the footer line at the right, as printed; the form full width | **better** |
| c0197 | `OPTIONAL FORM 347 (REV. 2/2012)` below its line, off the form | on the footer line at the right, as printed | **better** |
| c0021 | the `On the day` list stepped in a staircase | left-aligned, as printed | **better** |
| c0409 | the `Édition 2019` badge inside a green bar across the page | the badge alone, as printed | **better** |
| form_0007 | `5. DECLARATION`'s bar half width; the third tick a line low | the bar full width and the ticks on one line, as printed | **better** |
| c0045 | the header's note wrapped | the address wraps instead | the same |
| c0024, c0010, ticket_0020, c0360, c0157, c0221 | — | the render unchanged | the same |

5 better, 7 the same, none worse.

### c0334: a one-line banner title broken in two

**On the panel**, read from c0334's render: the banner's title, centred
in a frame shared with the subtitle, is drawn at 1.82em with the frame
padded by the title's inset on both sides (136 px), which leaves exactly
the printed width; the render's face is a little wider, and the title
wraps. A rule built for it (a frame whose Zones are all D2's and
centred takes no side padding) **reaches no dev page**: no dev page has
such a frame. **Not found on dev**; the rule was dropped unbuilt.

### c0034: a heading at 2.9 times the body

**On the panel**: `INSTRUCTIONS BY LINE`'s block is sized 2.89 by
`style.heading_sizes` (the Zone's padded crop) while its line measures
1.14 (`looks`), and `render._heading_size` takes the block's. Over the
209 dev blocks carrying both measures, the block's runs at most 1.57
times its line's (c0377, whose line is the low one), against 2.5 here.
**Not found on dev.** The opposite is on dev: c0199's `Ship to / bill
to` sized 0.62 by its block against its line's 1.12, c0265's
`EXAMINATION`, c0045's section titles; a size fault, cause 5's.

### c0527: a fill added behind a photo

**On the panel**: `furniture` found a dark fill over the photo's dark
pixels, reaching above the photo (0.283 against its top 0.342), and it
is drawn there. On dev, 120 fills lie over a figure on 44 pages, nearly
all wholly inside it, where they draw nothing; the four reaching past
their figure were opened: c0369's is the beige panel the page draws
behind its diagram, c0567's adds nothing. **Not found on dev.**

### c0547: a page 1.15 of its height

**On the panel**: no one cause. The title's two lines stand further
apart than printed, the blocks sit further apart, and the ✓ and ✗ marks
are lost. **Found in part on dev**: c0574's `A calmer way to care for
your garden` and c0511's `An Evening of Sibelius & Elgar`, two-line
display titles, are drawn with the body's leading (`body { font:16px/1.5
… }`, which every heading inherits) where the page sets them at about
1.2. **Not mended here**: the leading is every heading's, the vertical
spacing constants (`render.ABOVE_INK`, `BELOW_INK`) are measured under
it, and a measured leading needs a field the IR does not have. A piece
of its own, with the sizes of cause 5.

## Outcome — cause 5, sizes in prose, 2026-11-23

**On the panel**: c0334's `Mondays.`, a parser block of its own, at
0.6; c0196's paragraph at half size. **Reproduced on dev**: over every
dev page built offline, 80 prose lines on 32 pages measure 0.7 of their
page's prose or less. Most are type the page does print small (spaced
capital kickers and labels: c0407's `REPORTAGEM · INDÚSTRIA`, darkdeck's
metric labels). The rest are short tails of lines cut where the page
breaks them: c0548's `ailleurs.` at 0.6 and c0543's `account)` at 0.63,
`Mondays.`'s shape.

**Why**, measured on c0548: at that size an `l` is a stroke a pixel
wide and nine tall, and `type_mask` clears it as a rule. `ailleurs.`
kept only its x-height letters, and `looks._glyph`, which takes the
tallest letter standing on the baseline, measured those: 6 px against
its line's 10. `account)` stood on its `t`, which is short of the cap
height.

**What shipped** (`looks._strokes_only`, D2's lines only, through
`adapter.ENGINE`): a line whose only tall letters are `l`, `I`, `1` or
`t` (`looks.STROKES`) is not measured, as a line with no tall letter is
not, and is drawn at its Block's size. It leaves 286 lines unmeasured
on 103 dev pages; 100 renders move, mostly in the IR alone. c0548 and
c0543, and 10 at random (seed 270005), were judged (`tools/d2.py K1
--previous K0`):

| page | before | after | |
|---|---|---|---|
| c0548 | `ailleurs.` a bold speck at 0.6 on its own line | back in its sentence, at its size, as printed | **better** |
| c0085 | `MEMBERSHIP NO.` bold | regular grey, like `BOOKED BY` beside it, as printed | **better** |
| paper_0018 | `(1)` at 1.19 | at the body's size | the same |
| c0543, c0464, c0377, c0550, c0402, c0068, c0355, nonlatin_0014, c0424 | — | the render unchanged | the same |

2 better, 10 the same, none worse. The replay of `s14-result/` holds,
21 of 21. **Not reached**: `Mondays.` holds an `M`, which the rule
does not leave unmeasured; why it measures 0.6 is not known, and its
shape (a one-word block whose capital is not a stroke, measured low) is
not among the dev lines above. c0196's half-size paragraph is not found
on dev by this measure either.
