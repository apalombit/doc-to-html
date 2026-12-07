# The whole page's layout first, measured against the page's own HTML

**Status: open, 2026-11-23, branch `layout` (cut from `causes`).**
Decided by Alessandro on 2026-11-23 ("focus on layout improvement
directions, not local bold changes"): score our layout against each
dev page's own HTML, then mend the faults that change the whole page,
the ones that can be seen. Arm D2 only, dev pages only; **the vault is
not for now**, and no panel run without his word.

**Read first**: `CLAUDE.md`'s READ THIS FIRST; [`../status.md`](../status.md);
[`0025-page-skeleton.md`](0025-page-skeleton.md) §3a and §4 (the
skeleton and its yardstick); [`../agents/review-criteria.md`](../agents/review-criteria.md).

---

## 1. The measure: the skeleton against the page's own tree

Every dev page is HTML, so its true layout is in its source: the boxes
it draws (frames, fills) and the children it sets side by side (lanes).
`tools/skeleton_check.py`'s tree, read in Chrome, scored against the
skeleton's parts as spec 0025 §4 defines it (a source part of two
blocks or more is found when one skeleton part holds exactly its
blocks), over **all 231 dev pages**, 2026-11-23, today's code
(`debug/runs/LAYOUT-dev/skeleton/`, the sheets beside each page's JSON):

| | source parts | pages |
|---|---|---|
| found | 863 of 1265 (68%) | |
| torn: a skeleton part crosses it | 227 | 71 |
| not grouped: inside a bigger part, never one of its own | 175 | 91 |
| any miss | | 118 of 231 |

The commonest misses, by pages: two blocks side by side cut line by
line across both (36: c0024's title beside its barcode), a side-by-side
row not kept as one part (35), a grid read the other way, columns where
the page sets rows (27: c0020's information rows).

**A miss is not a fault one can see**: c0020's columns of rows draw the
same picture as the page's rows of columns. So the 118 pages were drawn
with today's code (`debug/runs/LAYOUT-dev/`, grids read) and the worst
opened: the render's height against the page's, and the largest missed
box.

## 2. What changes the whole page, by eye

On the 11 worst opened, four faults move the whole page:

| # | fault | pages | where |
|---|---|---|---|
| 1 | columns drawn in steps: the second under the first, shifted right | c0317, c0541, ticket_0020 | ③a lifts a block into a lane; ⑤ |
| 2 | a full-height sidebar starting low, or in pieces | c0516, cv_0013, c0493 | ⑤ the lane's inset; ③a cuts across an unfound fill |
| 3 | cards losing their shape: an inner box outside its card, rows apart, one card scattered | c0587, c0427, c0595 | ⑤ one frame a Zone (c0587); ③a a card cut down by the parser's order across a rule the page draws (c0427, mended by §5); c0595 mended by §3 |
| 4 | a label-and-value grid inside a box broken: bars, a word a line, values under the wrong label | c0045, c0493 | mended by §6: a box's strip behind every field; one grid cut by the order; a reading adding a line |

Alessandro: 1 and 2 first.

## 3. Outcome — columns in steps and a sidebar starting low, 2026-11-23

**Two causes, each its own fix, D2's alone.**

- **A lane padded twice** (`render._framed_whole`). c0516's sidebar is
  one frame round its photo and its lines, its fill the frame's. The
  lane holding it was also inset from that fill, down to its first
  line of type, the name under the photo: the frame started 159 px
  down the page and ended 259 px past its foot. A lane drawn whole in
  one frame now takes no inset of its own.
- **A lifted block setting a lane's edge** (`adapter._Laid.left`,
  `skeleton.Part.lifted`). c0317's closing line, under both columns,
  is read by the parser before the right column's last two lines; the
  skeleton lifts it into the right lane, whose box then began at the
  page's margin. The split was taken there, every Zone fell in one
  lane, and the columns were drawn one under the other. A lane's edge
  is now where its own blocks begin, a lifted block left out.

Each reaches 5 dev pages (renders with and without it, all 231 pages,
no model). By eye, against today's code, all 10:

| page | before | after | |
|---|---|---|---|
| c0516 | the sidebar starts under `Profile`, the page 1.58 tall | from the top, 1.12 | **better** |
| cv_0013 | the sidebar starts under `Experience`'s first lines | from the top | **better** |
| c0091 | `Before you begin` starts a third down | beside `B. Your household`, as printed | **better** |
| c0595 | the card rows pushed down under a gap | under the title, 1.53 → 1.31 | **better** |
| c0568 | the six cards set low, rows apart | closer to the page's | **better** |
| c0317 | `Clauses` full width, `Calendrier` under it, 1.50 tall | side by side, 1.10 | **better** |
| c0541 | the key under the chart, 1.45 tall | beside it, 1.02 | **better** |
| probe_labreport | the report's ID on a row of its own above the patient panel | beside the title, as printed | **better** |
| c0072 | the form a narrow column cut off at the page's right edge | whole on the page, still too narrow | **better** |
| c0347 | `Hand X-rays requested` centred; the closing paragraph set in | the first at the right column's left, as printed; the closing paragraph flush left but half its width | mixed |

9 better, 1 mixed, none worse. **Left**: a block printed under both
columns is drawn in one lane (c0347's closing paragraph, c0317's
closing line); c0493's sidebar, a fill the containers do not find, is
cut across at a gap and drawn in pieces.

`tests/test_boxes.py`, `test_a_lane_drawn_whole_in_its_frame_is_inset_by_the_frame_alone`,
and `tests/test_skeleton.py`, `TestALiftedBlockSetsNoLaneEdge`, each
fail without their fix. Today's pipeline: the replay of `s14-result/`
21 of 21.

## 4. Outcome — a box inside a box, 2026-11-24

Alessandro: "implement in a way that fixes and generalises in principle
better, even if not perfect on a single page."

**The IR could not say a box sits inside a box.** A Zone had one
frame. c0587's Readers and Billing fields sit in a box inside each
plan's card; the fields' box was their frame, the render closed the
card above them and drew their box under it. And where a box held a
`columns` Region, the outer box was every Zone's frame and any box
inside it was not drawn at all (c0511's stub fields).

- **Every box round a Zone, kept** (`adapter._Laid.frames`,
  `Zone.within`): the innermost is the Zone's frame, the rest the boxes
  round it, outermost first. The lock that kept the outer box and
  dropped the inner one is gone.
- **Drawn nested** (`render._framed`, `_gathered`): boxes are gathered
  innermost first, so a box inside a card is one row of the card. The
  card's padding reaches the inner box's edge, and its fill is the one
  its own Zones stand on.
- **A line only where the page draws one** (`parser_first.outlined`,
  `Zone.outlined`). Once the lock went, c0093's black LR-24 box became
  its Zone's own box, and every own box was drawn with the house's grey
  border. A box whose edge is neither its fill nor the ground outside it
  is outlined; a painted box keeps its inset and loses only the line.

All 231 dev pages drawn before and after, no model: 11 moved, each
opened.

| page | before | after | |
|---|---|---|---|
| c0587 | the Readers / Billing boxes of the first two cards under their cards | inside them, as printed | **better** |
| c0511 | the stub's Section … Price paid fields as rules on the strip | in a box on the strip, as the page boxes them (one box, not four) | **better** |
| c0219 | the header strip in two teal pieces | one strip, as printed; taller than the page's | **better** |
| c0148, c0317, c0378, c0396, c0514, c0543, c0568 | a grey line round a box the page only paints | painted, no line | better, small |
| c0093 | — | the same | same |

None worse. **Left**: the box finder reads c0587's two field boxes as one
(one box with both fields); a shared box the page only paints is still
drawn with the house's line (`.frame`); c0427's card, cut down across
the rule the page draws over its fields, is cause 2 of class 3, not
mended.

## 5. Outcome — no cut through a line the page draws, 2026-11-24

Alessandro: "go on with c0427 … think about setup to be general and
robust as possible, don't assume specific document fix."

**The skeleton read the page's boxes, gaps and the parser's order, and
never its lines.** c0427's cards each draw a rule between the
description and the CODE, SIZE and FINISH under it. The parser read the
Secateurs card CODE, description, SIZE, title, FINISH, picture: a cut
down set nothing against that order and won, and the card was drawn as
a column of words beside a column of its picture and FINISH.

- **A cut never runs through a drawn line** (`skeleton._Cutter._through_a_line`).
  A line crossing the cut's gap, running along units on both sides,
  through none of them, and parting one side's units at least (some
  before it, some after), joins what the cut would part. A cut down
  meets a line across, a cut across a line down. A drawn box is one
  unit at its level: a line through it parts nothing there.
- **A box's edges are no line** (`skeleton._loose`): the line finder
  traces boxes' sides too, and they are already the containers' signal.
- **A line is only where its ink runs** (`furniture.runs`). The finder
  joins pieces of one line up to two glyphs apart, for a resampled
  page's tilt; two lines either side of a gutter are joined the same
  way (c0275's two column underlines, c0096's two cards' item rules,
  each found as one line across the page). Each solid line is split
  where its colour breaks against what lies beside it.
- **A line the crop's edge cuts is not the Zone's** (`style._own_lines`).
  Once c0063's heading was cut as the page sets it, its title was
  measured on the foot of the line above, a 4-pixel sliver in the crop's
  padding, and lost its size. A first line wholly in the padding above
  the Zone's box, running on above the crop, is dropped. The rule
  reaches today's pipeline; its replay is unchanged.

Tried and dropped on the way: the line test on the blocks inside a
drawn box (c0096's two checklist cards cut across, a word a line); the
lines as the finder joins them (c0275's BUSINESS heading drawn at the
page's right edge); the cut-line rule on any first line touching the
crop (c0004's whole Zone, one band, dropped).

All 231 dev pages drawn before and after, no model: 28 moved, each
opened.

| page | before | after | |
|---|---|---|---|
| c0427 | the Secateurs card a column of words beside its picture and FINISH; the Dutch hoe card's price apart; the first row twice as tall | every card as printed: picture top right, the fields in one row under the rule | **better** |
| catalogue_0015 | prices and `each` scattered down tall cards, the Cast iron card in pieces | each card's price, unit and stock in one row under its rule; height 1.13 | **better** |
| c0230 | the RX number under the substitution bar, the signature far below `Dr. Mahoney` | the number under its barcode, the signature beside `Dr. Mahoney` | **better** |
| c0530 | `Card No. 0417` in a tall box beside the signature | in the foot row beside `Admits …`, as printed | **better** |
| c0063 | the barcode alone, its number and date under the subtitle | the heading's two columns as printed, the divider between, the title at 2em | **better** |
| c0587 | Reader's READERS and BILLING apart, BILLING far right | side by side with a divider | better, small |
| paper_0018 | the footnote and the closing line in a row under both columns | the footnote at the left column's foot, the closing line under the table | better, small |
| c0021, c0020, c0312, c0461, c0199, c0072, c0008 | a title or heading at the house size, or a tenth of its own | at its printed size (MOVE-IN CHECKLIST 3.3em; `4. Standard of work.` as `3.`; `Ship to / bill to` as `Vendor`) | **better** |
| c0166, c0285, c0571 | the masthead or prices at the house size | at their size; c0285's title wraps in our wider face, c0166's `TRADE & HOME` large with it | better, small |
| c0075 | the heading read in rows | in the page's three columns, `Attach to …` centred; the divider beside `Attachment` gone | mixed |
| c0378 | the four card titles at one house size | three at their own, the fourth smaller than its peers | mixed |
| c0012, c0157, c0044, c0045, c0065, c0071, c0236, c0328, c0511 | — | a few pixels | same |

17 better, 2 mixed, none worse. **Left**: c0063's and c0075's short
dividers between header columns are not drawn; card titles of one
role still measured one by one (c0378).

`tests/test_skeleton.py` `TestNoCutThroughADrawnLine`,
`tests/test_furniture.py` `TestALinesOwnInk` and `tests/test_style.py`
`TestALineTheCropsEdgeCuts` each fail without their fix. Today's
pipeline: the replay of `s14-result/` 21 of 21.

## 6. Outcome — a grid of fields, and the strip over it, 2026-11-24

Alessandro: "go for it [class 4] … keep the fix general rather than
specific to the seen example."

**Class 4 had three causes, none of them the grid's alone.**

- **A box's top strip behind every Zone in the box** (`furnish._over_top`).
  c0045's sections each open on a teal strip; every Zone sharing the
  section's box took the strip as its own band: a teal bar behind each
  field, and the strip's width in the field's extent, which pressed the
  field beside it to a word a line (`Seguro / subsistema`). The strip
  now lies behind the frame's top row alone, each Zone of it its own
  width, and not behind a Zone under the strip where another Zone of
  the box stands on it (c0011's diary table opens on the PART B strip;
  the line under it took the strip, a black bar).
- **One grid of fields cut into pieces by the parser's order**
  (`skeleton._lattice`). c0493's six dates under their labels, three a
  row, were cut into a row of labels, a row of dates, and a third part
  cut down, its first column apart from a grid of the other two; placed
  side by side, that grid lost its rows, and JUSQU'AU's date stood a row
  below it. A run of parts whose blocks fall on shared rows (tops within
  half a line, no block into the row under it) and shared columns (lefts
  likewise, no cell into the next in its row) is one grid. It opens and
  closes on a row of two cells, most of its rows hold two, and every
  part of the run holds one: a heading over the fields, a line under
  them, a drawn box or a row of cards is never one of them.
- **A reading that sets a cell on a line the page does not print**
  (`parser_first.with_grids`, `_printed_lines`). c0045's two printed
  lines of fields were read as three rows of two, `Profissão` alone
  under `Médica de família`. A table of more rows than its blocks print
  lines keeps the blocks. Of the 41 recorded readings it refuses
  c0045's alone.

Tried and dropped on the way: the grid rule without its last clause
(a grid opens and closes on a full row, most rows full). It drew c0493,
c0045, c0071 and c0231 better, and c0305, c0335, c0347 and c0522 worse:
a letterhead's two lines level with each other made a grid of the
letter under it (c0305's recipient block flush left, c0335's title and
`(a)`/`(b)` lines off their column), and a lane's last paragraph was
drawn across the page (c0522's `INFORME`). With the clause, c0071's
section A and B fields and c0124's `Ora` beside `Data` go back to how
they were: each ends on a line of one column.

All 231 dev pages drawn before and after, no model: 24 moved, each
opened.

| page | before | after | |
|---|---|---|---|
| c0045 | a teal bar behind every field; `Seguro` a word a line; `Profissão` on a line of its own; the checklist a word a line; 1.48 tall | the four sections as printed: fields in rows of three, each under its column; 1.08 | **better** |
| c0493 | `JUSQU'AU`'s date a row below, `PRÉLÈVEMENT LE` and its date pushed right | the six dates under their labels, three a row | **better** |
| c0231 | `CONSULTANT`, `GP`, `ALLERGIES` stacked, their values on later lines | the five labels in one row, their values under them | **better** |
| c0011 | black bars over `Part time` / `Student`, `Mode codes`, the diary's line | each line readable on the page's ground | **better** |
| c0096, c0199, c0219, c0299, nonlatin_0014 | a bar behind a box's first item, list line or caption | on the box's ground, as printed | **better** |
| c0141, c0177, c0191, c0203, c0208, c0255, c0424, c0458, c0464, c0487, c0492, c0518, c0587, probe_contract, probe_flyer | — | a few pixels | same |

9 better, none worse. **Left**: c0011's `11. List every journey` drawn
under its table, not over it; c0493's fields each on a white box of its
own; c0045's `Queixa principal` read as a heading.

`tests/test_boxes.py` `test_3b_a_frames_strip_lies_behind_its_top_row_alone`,
`test_3b_a_frames_top_row_takes_its_strip_each_its_own_width` and
`test_3b_not_a_zone_under_the_strip_where_another_stands_on_it`;
`tests/test_skeleton.py` `TestAGridOfFieldsIsOneGrid` and
`test_a_table_of_more_rows_than_the_page_prints_lines_keeps_the_fragments`
each fail without their rule. Today's pipeline: the replay of
`s14-result/` 21 of 21.

## 7. Outcome — a block under both columns, 2026-11-25

Alessandro: §3's left item, kept general.

**A block lifted into a lane with nothing beside it** (`skeleton._beside`).
A block that crosses the gutter between two columns may be lifted to
one side, the side its neighbour in the parser's order stands on; that
is for a figure wider than its column, the other column running beside
it. c0347's closing paragraph, the width of both columns under them,
and c0317's closing line were read before the right column's last
lines, so every cut across set a block against the order and the lift
won: each was drawn in a lane at half its width. A block is now lifted
only where a block of the far column runs beside it; one nothing
beside it on the far side lies in a band of its own, and the cut
across sets it apart, even against the order. Of the 13 lifts on dev,
8 on 7 pages had nothing beside them, and exactly those 7 moved.

All 231 dev pages drawn before and after, no model; each moved page
opened:

| page | before | after | |
|---|---|---|---|
| c0347 | `I would value your opinion…` in the left lane, four lines | the width of the page, two lines, as printed | **better** |
| c0317 | `Je vous prie d'agréer…` in the left lane, two lines; `8, quai Saint-Antoine` set in | one line under both columns; the address under the e-mail, as printed | **better** |
| c0541 | the figure's caption in the chart's lane, four lines | the width of the page, three lines, as printed; 1.00 tall | **better** |
| c0020 | `Voci non verificate…` in the left lane, two lines; the two signatures in steps | the width of the page; the signatures side by side | **better** |
| c0230 | the `Substitution permitted…` strip half the width, two lines | the width of the page, one line | **better** |
| c0377 | step 2's text above its title `Diseñar la prueba` | its title above its text, as printed; its numeral now at the right, as step 1's was already | **better**, small |
| c0012 | — | `Reason for change` a row of its own in box 7; the same to the eye | same |

6 better, none worse. **Left**: c0377's step numerals drawn at the
right, not beside their steps; c0020's `Esito e firme` strip half the
width.

`tests/test_skeleton.py`
`test_a_block_under_both_columns_is_a_row_under_them_whatever_the_order`
fails without the rule; `test_a_figure_wider_than_its_column_beside_the_other_is_lifted`
keeps the lift where it belongs.

## 8. Outcome — a line down between two parts, 2026-11-25

Alessandro: §5's left item, the short dividers, kept general.

**A line the page draws down the gap between two side-by-side parts is
drawn between them.** Measured first: of the lines down the dev pages
that no rule drew, 51 on 25 pages stood between two Zones, short ones
between the parts of a heading or a row of fields, long ones between
two columns. Three causes, D2's alone (`furnish.parsed`): on today's
pipeline the rules moved newsletter_0008, paper_0018 and ticket_0020,
and today's pipeline stays as it is.

- **A lane's divider only near its split** (`furnish._in_gutter`). A
  line down a `columns` Region was its lanes' divider only within 3
  hundredths of the page of the split, which is where the right lane's
  type begins. c0366's and c0486's stand 3 and 5 hundredths left of it,
  in the gutter, and were drawn nowhere. A line in the gutter, every
  Zone beside it ending left of it in the lanes before and starting
  right of it in the lanes after, is the divider.
- **A line between two Zones of one row drawn nowhere**
  (`furnish._after_a_gutter`, `Anchors.dividers`). A line down a
  Zone's left was its side bar only within 2.5 ems of its type. c0075's
  heading draws two lines between its three columns, c0049's two in its
  frame, the title centred between them. A line in the gutter of a row,
  through no Zone, the rows it parts running along half of it, is drawn
  before each first Zone right of it, as its left border padded to its
  type; a Zone set centred is centred between two. The Zone runs its
  row's height, its start given as padding (`render._band`), so the
  line runs as the page draws it, and on through the next row where it
  runs down two (c0075's).
- **A column's line ending with the shorter column** (`render._columns`).
  A lane's border ran its own height: c0486's line stopped where the
  right column's type does. A lane whose line the page draws to the
  row's foot runs the row's height.

**Two lines facing across a narrow empty strip are two boxes' sides**
(`furnish._twinned`), not a line between two parts: c0153's C7 and C8
boxes, 18 pixels apart, found as one frame round the row; each inner
side drawn as a divider pressed C8's value under C7's in a tall box.

Tried and dropped on the way: the line drawn on each row's Zone alone
(c0075's two lines each in two pieces, the rows' gap between them); a
lane stretched to its row's foot whatever the line's length (c0063's
line beside the charges ran on down beside the signatures).

All 231 dev pages drawn before and after, no model: 22 moved, each
opened.

| page | before | after | |
|---|---|---|---|
| c0075 | the heading's three columns with no line between | both lines, each down both rows; the title centred between them | **better** |
| c0366 | the themes column and the questions with no line between | the line, down the whole page | **better** |
| c0486 | no line between the columns | the line, down both columns | **better** |
| c0404 | three columns, no line between | both lines | **better** |
| c0377 | the abstract column beside the article, no line | the line, down the page | **better** |
| c0487 | 2.1 and 2.2 side by side, no line | the line between | **better** |
| c0093, c0429 | no line between the heading's title and its year, or its name and address | the line, the heading's height | better, small |
| c0049 | the heading's three columns, no line | both lines down the frame; the first column a line longer, our face wider than the page's | mixed |
| newsletter_0008, c0419, c0063, c0068, c0008, c0221, c0402, paper_0018 | a column's line ending with the shorter column | to the row's foot, as printed | better, small |
| c0009, c0181, c0320, c0427, c0506 | — | the same pixels | same |

None worse. **Left**: a column narrowed to the line the page draws
wraps a line more where our face is wider than the page's (c0049's
first column, c0075's `Department of the Treasury`); c0063's heading
frame; the line under c0075's `Name(s) shown on return`, one row down.

`tests/test_furniture.py`
`test_a_rule_down_the_gutter_far_from_the_split_is_the_lanes`,
`test_a_rule_down_a_rows_gutter_is_drawn_before_the_zone_after_it`,
`test_two_rules_facing_across_an_empty_strip_are_boxes_sides`,
`test_a_page_the_parser_did_not_read_keeps_its_rules_as_they_were`,
`test_a_column_rule_to_the_rows_foot_runs_the_rows_height` and
`test_a_rows_divider_is_the_zones_left_border_down_the_rows_height`
each fail without their rule. Today's pipeline: the replay of
`s14-result/` 21 of 21.

## 9. Outcome — one size per role across Titles, and a face as wide as the page's, 2026-11-26

Alessandro: §8's left items, the card titles first (c0378), then the
wider face, each kept general.

**A page's Titles of one role are drawn at one size**
(`parser_first.title_roles`). c0378's four card titles, one size on the
page, measured 1.20, 1.17, 1.11 and 0.89. Two causes:

- **A picture beside a Zone was measured as its type**
  (`parser_first.without_pictures`). A Zone is measured on its crop,
  padded so the last glyph is whole; beside a picture the pad takes in
  the picture's edge. The fourth card's picture ran 17 columns down
  beside its text and joined its four lines into one band, measured
  0.89; on the first card the same edge stood left of the text, which
  was read as centred, its title as set right. 50 dev pages have a text
  Zone whose crop takes in a picture. Every picture's box is painted in
  the ground round it before the type is measured, each other Zone's own
  box put back; the rules and each Zone's chrome are measured on the
  page as it is.
- **Which letters a line holds moves its measure by a pixel**. Titles
  of one look (ink within `COLOUR_APART`, capitals, bar and weight
  alike) whose sizes lie within `SIZE_STEP` of each other are one role
  and drawn at their median. A Title further than that is set apart by
  the page and keeps its size: c0378's pull quote, 1.33 over cards at
  1.11 to 1.19. Measured first: 57 dev pages print Titles of one look
  measured within the noise of each other.

Painting the pictures out uncovered a fault in the looks
(`looks._around`): heavy capitals set tight in their box cover more of
it than their ground, so the box's commonest colour was the letters'
and the line was drawn on a chip of its own letters' colour. c0571's
`BLAZE` and `STUDIO`, whose boxes had taken in the icon beside them
until then; and already on today's dev pages c0177's `Fattura`, c0218's
`HARBOUR SURGERY`, c0407's `VOLTARAM A TER FUMO`, c0419's `AGENDA` and
`JE M'INSCRIS`. A ground is one piece round the letters; a colour in
pieces is the letters, and the ground is then the box edge's.

**A parsed page's sans is drawn in Helvetica Neue below 18 pixels, the
system face above** (`render.PARSED_SANS`, `DISPLAY_PX`). Measured
first: each dev page's located lines, set again at their measured size
from each face's advances read off headless Chrome. The system face is
drawn in its text cut below about 20 pixels, a tenth wider than its
display cut; set in it, the median line of the 159 sans pages came out
6% wider than the page's, more than 5% wider on 86 pages and more than
10% on 23, so a line the page fills to its column's edge broke in two.
Set in Helvetica Neue, 0.99 at the median, 27 pages and 5. At display
sizes the order turns (0.48 em a letter against 0.50 at 24px), and in
Helvetica Neue a headline the page prints narrow broke a line more on
four pages (c0419's condensed one, c0345's light one), so type drawn at
18 pixels or more keeps the system face.

All 231 dev pages drawn before and after each step, no model. The
pictures and the Titles: 99 moved, 74 drawn differently, each opened
on the band that changed; the chip guard: 7 moved, each opened; the
face: 163 moved, every block's line count read off headless Chrome
before and after, a random 12 and the extremes opened.

| page | before | after | |
|---|---|---|---|
| c0378 | the card titles at four sizes; the first card's text centred, its title set right; the article's lines broken a word early | one size; the first card set left; the lines as printed | **better** |
| c0427 | `Kneeling pad` small and regular among bold product names; `Bulb planter`'s text justified | as its peers; set left | **better** |
| c0236, c0439, c0504 | a subtitle drawn at headline size; a banner's title small; `Diego Lockhart` a small line set right | each at its printed size, the name a headline beside the photo | **better** |
| c0141, c0152, c0493 | an address on a yellow highlight; a QR code and a clock read as tick boxes, `☒` printed | as printed | **better** |
| c0177 | four field boxes drawn as one; `Fattura` white on a black chip | four boxes; `Fattura` as printed | **better** |
| c0392 | step 5's numeral alone above a gap | 5 to 8 beside their text | **better** |
| c0571, c0218, c0407, c0419 | a title on a chip of its own letters' colour | as printed | **better** |
| c0075, c0085, c0544, c0253, c0194, c0345 | lines broken where the page does not break them: a table's dates and names, a form's instructions, a tip line | one line each, as printed | **better** |
| c0093, c0486, c0377, c0124, c0133, c0391, c0543 | section heads at two sizes; a barcode's number black; a caption centred | one size; grey; set left | better, small |
| c0493 | list items at three sizes | four of five at one size; a field label (`PRÉLÈVEMENT LE`) now breaks | mixed |
| c0039 | `☐ 20.` | the box gone; the page's mark there is cut off | unclear |
| the rest opened | — | — | same |

Over the 163 pages the face moved, 122 blocks break a line fewer and
none more. None worse. **Left**: c0063's six section heads still at two
sizes, the measure parting them 0.7 against 1.0; a page set in a
condensed face (c0419, c0443, c0166) or narrow serif (Charter,
Palatino, against Georgia) still sets wider than ours; c0049's header
column, which the page sets a pixel smaller than its body, wraps a line
more; c0378's cards set their picture above their text.

`tests/test_parser_first.py` `TestTitleRoles` and `TestWithoutPictures`,
`tests/test_looks.py` `TestAGroundIsOnePiece`, `tests/test_type.py`
`TestTheParsedPagesSans`, each failing without its rule. Today's
pipeline: the replay of `s14-result/` 21 of 21.

## 10. Outcome — the page's size first, top-down, 2026-11-27

Alessandro, after the whole-panel run M3-D2-panel (200 pages, 80 drawn a
tenth or more taller than the page): "it seems an issue that should not
happen at all in general as we control all conversion steps", and "this
property should be top bottom: we set this up at high level in document
first then work our way down in boxes and text which should comply with
this constraint".

**Why pages came out tall.** Measured first, on M3-D2-panel's 80 tall
pages, each block matched to the source's by its words and the drift
down the page split by cause: type set longer than printed (more lines,
larger type, wider leading) made 4% of what they added; the rest was
space the render drew round it. The render read the page top-down — the
skeleton — and set widths from it, but built heights bottom-up: each row
drawn, then a gap added under it, each gap from its own rule, nothing
tying a row back to where the page sets it. The rules added space four
ways: the house 1.75rem under the last row of every stack, at every
level, and wherever no gap was measured (removing it alone, offline: 80
tall pages to 39, 11 short to 18 — it had stood in for gaps nobody
measured); space measured from the wrong box (c0040's answer boxes
padded 464 px from their section's frame); parts the page sets side by
side wrapped one under another; and a part read into a lane it does not
fit.

**What changed: `render` alone, on a parsed page alone (`_SLOTS`).** The
page's size is the frame each level is drawn in, and each level below
takes its share of it, as widths already did:

| level | rule | first page |
|---|---|---|
| stack | every row holds its slot on the page, at least the page's distance from its top to the next row's, with no margin (`_Row.markup`); a row that draws a box keeps the box's own size and the gap as a margin (`_Row._draws`); rows the page sets one inside another hold the box they take together, drawn one after another in it (`_nested`); a stack ends at its lowest row (`_reach_of`) | c0153, cv_0013, c0071, c0369, c0532 |
| container | a frame's or a fill's place covers what it holds (`_gathered`, `_filled`) | c0008's section 1 |
| row of parts | never wraps (`SLOTTED_CSS`), no width reserved (`_reserved`); a unit lying within another across (`WITHIN`) is stacked under it (`_beside_rows`) | c0008's table |
| lane | a Zone reaching across a lane's split by more than `ACROSS` is no lane's, and drawn as its own row (`_crosses`) | c0072's form |
| box | measured only from a frame of its own (`_own_frame`); padded from all its content, its own box where some was not placed (`_reach`) | c0040, c0274 |
| table | its columns the page's widths where the page shows each in two rows (`_column_shares`); its rows at least the page's heights where they run down the page in order (`_row_pitches`) | c0274, c0112 |

Each threshold was set from the dev pages' distribution, in the empty
band: of 976 pairs of Zones in one Band, 961 share no width, four (a
mark beside its text) share 0.49 to 0.91 of the narrower's, eleven all
of it; of 300 Zones reaching past a lane's split, 293 by under 0.01 of
the page, one by 0.012, six by 0.1 or more.

**Measured: all 231 dev pages drawn before and after, no model**
(`tools/d2.py`, regions of `L5-D2-dev`), each render's height in
headless Chrome against its picture's:

| | before | after |
|---|---|---|
| a tenth or more taller than the page | 76 | 36 |
| a tenth or more shorter | 7 | 0 |
| within 5% of the page | 90 | 147 |
| median distance from the page's height | 7.4% | 2.8% |
| wider than the page | 5 | 1 |

147 pages came closer by more than 2%, 14 went further. Keeping a drawn
box at its own size (`_draws`) costs some of it — the median was 2.2%
without it, a box using its gap below — and is kept: a frame's border
across the page's gap does not look like the page.

**By eye**, each page opened beside its source and the render before:

| page | before | after | |
|---|---|---|---|
| c0072 | the whole W-9 form in the middle third of the page, 2.36 of its height | across the page, 1.34 | **better** |
| c0008 | both tables pressed or wrapped beside a line inside their box; a gap above section 1 and above the footer | full width; the line after its table; 1.43 to 1.13 | **better** |
| c0274 | a table's paragraph in a sliver, padded 647 px from the right | in the page's column widths; 1.36 to 1.00 | **better** |
| c0023, c0486, c0208, c0236 | cards, sidebar headings, sections and header facts packed tighter or starting low | at the page's heights | **better** |
| c0141 | a receipt's item rows tighter than printed, the total band 30 px high | rows at the printed height, the band in place | **better** |
| probe_flyer | everything 0.80 of the page, the headline drawn small | the rows in place; a band left empty where the headline should stand at its size | better: the page's size, the fault where it is |
| c0369 | a card's text pressed beside its picture | the text across the card, its picture under it in the card's room; 0.92 to 1.01 | mixed |
| c0532, c0553, c0492, c0384, c0265, c0112 | — | headlines and prices drawn smaller or wider than printed, as before; their rows now keep the page's places, so a hole or a lower foot shows where | same |
| probe_quiz, c0133, c0317, c0218, c0429, c0071 | — | — | same |
| c0600 | its third card's panel below the cards | deeper; the slip's empty rows drawn short, their room left under the table | **worse**, small |

**What is left** is content too big for its place, each showing where it
is: a Zone's inner layout drawn another way (ticket_0020's four fields in
a row drawn as a list, 1.80; c0553's prices over three lines), type set
wider or larger than printed (c0265's and c0384's headlines in the house
display face), and the parser's regions one inside another (c0008's line
inside its table). Left from the plan he agreed: the check, each Zone's
drawn top against its top on the page, naming the first where they
part, so these surface by name, not as a page too tall.

`tests/test_top_down.py`, each failing without its rule; the render's
and D2's tests, 359. Today's pipeline: the replay of `s14-result/` 21
of 21 byte for byte.

## 11. Outcome — every line as printed, 2026-11-29

Alessandro, on §10's result: "anything we can do to improve further
since is still too tall in some cases?", then "go — keep implementation
simple and stable without page specific assumptions to work more
generally even if not optimal for each fix".

**Why pages were still tall.** Measured on §10's 36 dev pages still a
tenth or more taller than the page, each Zone's drawn height against
its height on the page: 41% of what they added is text drawn on more
lines than printed, on 26 of the 36. Of the 83 blocks drawn in more
lines than printed (words matched to the source's), 48 are in type
drawn more than 5% wider than printed, word for word (a face wider than
the page's, or a size measured too large: c0072's headings 1.57 times),
and 31 at the printed width with no room to spare, their box ending at
their ink. Spacing between lines is not it: over 550 blocks of three or
more lines, drawn 0.97 of the page's at the median. Two faults besides:
c0066's page began 145 px down, a border round its form taken for the
page's, its letterhead above it; and §10's row that never wraps let a
part set flush right, as wide as its one-line content, squeeze the part
beside it — c0409's chip to nothing, c0545's label to a word a line.
Every picture on the 231 pages was measured: c0409's the only one.

**What changed: `render` and `furnish`, on a parsed page alone.**

| rule | where | first page |
|---|---|---|
| a block whose every entry is one printed line is marked with how many lines the page prints it in, and on `load` its type comes down `FIT_STEP` at a time until it takes no more, or is left as it was at `FIT_FLOOR` | `_lines`, `_one_line`, `FIT_JS` | c0574's card values |
| in a row with a part set flush right, each part beside it is at least as wide as the page prints it | `_band` | c0409, c0545 |
| a frame as large as the page is the page's only if it holds every Zone | `furnish._frame` | c0066 |

The fit is measured in the page, in the browser, rather than from a
table of each face's letter widths the render would add up: a table
would have to repeat every rule that sets a face, a weight, a size or a
spacing, and the browser already knows. The checks read sizes from
headless Chrome, so they read the fitted type. A part set right kept its
lane at first; on c0065 and c0208 the lane, as wide as the right-set
header's ink, broke `DL-217` at its hyphen, so the floor went to the
parts beside it instead.

Each threshold from the dev pages: `FIT_FLOOR` 0.7 — drawn with no
floor, 219 of the 231 blocks fitted came to rest at 0.7 or more, and
the thin tail below mixed a size measured wrong (c0571's `MOST LOVED`,
28 px over 9 px of ink) with a count the page does not hold (c0409's
three-line title as one entry); `ONE_LINE` 1.6 — of 5,664 placed
entries, a line's box stands 0.7 to 1.3 of its size, fewest at 1.6, and
from 1.7 the entries holding two or more printed lines (c0545's
headline 1.8, c0409's title 2.8). An entry with no box (c0522's
conditions, a paragraph as one entry) or standing taller holds its
block to no count.

**Measured: all 231 dev pages drawn before (§10's) and after**, each
render's height in headless Chrome against its picture's:

| | before | after |
|---|---|---|
| a tenth or more taller than the page | 36 | 28 |
| a tenth or more shorter | 0 | 0 |
| within 5% of the page | 147 | 157 |
| median distance from the page's height | 2.8% | 2.2% |

28 pages closer by more than 2%, none further. The type is fitted on 74
pages, 126 blocks, at 0.92 of its size at the median.

**By eye**, each beside its source and the render before:

| page | before | after | |
|---|---|---|---|
| c0574 | `Every Saturday`, `$45 per visit`, `Two gardeners`, `Lawn and watering` each on two lines | one line each, as printed; 1.14 to 1.05 | **better**; `Two gardeners` a size under its peers |
| c0066 | the page 145 px down under a border round the whole of it | from the top, as printed; 1.19 to 1.05 | **better** |
| c0409 | the `Édition 2019` chip squeezed to nothing | the chip beside the title | **better** |
| c0545 | its label a word a line; the chips broken on two lines | the label in its three lines, each chip on one | **better** |
| c0068 | the college's address and the chapter line broken | as printed; 1.19 to 1.11 | **better** |
| c0290 | `Any other business` on four lines, the next meeting's date on two | three and one, as printed; 1.14 to 1.06 | **better** |
| c0366 | paragraphs breaking a short line inside | each in its printed lines; 1.15 to 1.05 | better; one paragraph a size under its neighbours |
| newsletter_0008 | a paragraph a line longer | as printed | better, small |
| c0065, c0208, c0407 | — | — | same |

**What is left.** A table's cells are not held — a cell carries no
count of its printed lines (c0079, c0072, c0075's rows still wrap); an
entry the parser gives unplaced or as two lines holds its block to
nothing; a block needing more than `FIT_FLOOR` is left (c0384's headline
at 0.65, c0072's large blocks, both sized wrong); each block is fitted
alone, so one may come out a size under its peers (c0574, c0366); and
ticket_0020's fields drawn as a list, 1.76, is structure, not size.

`tests/test_top_down.py` `TestARightSetPartLeavesTheOthersTheirWidth`,
`TestEveryLineAsPrinted` (one in headless Chrome: a line printed once,
drawn on two without the fit and on one with it), and
`tests/test_furniture.py`'s page frame with a Zone outside, each failing
without its rule; the render's and D2's tests, 262. Today's pipeline:
the replay of `s14-result/` 21 of 21 byte for byte.
