# The page's shapes, as the page draws them

**Status: shipped 2026-12-06 (`4166104`): step 0, step 1 and step 2's
first half, the paper; the margins and step 3 set aside (§10). Since
2026-12-07, Alessandro: these are the standard conversion workflow
(`CLAUDE.md`'s first section).** Planned 2026-12-06. It comes from the review of `E2E-2`, the
first end-to-end conversion of all 231 dev pages, run at `b97acbf`, with 30
pages opened by eye. The review found four groups of fault. Alessandro chose
the first: everything the page *draws* rather than prints. He asked for "a
general set of improvements", "general and robust".

Branch `layout`, arm D2, dev pages only. Baseline `E2E-2`. The issue is
opened when the work starts.

---

## 1. The fault

Bands, fills, frames, boxes and badges, and the page's own ground, are
drawn missing, as another shape, or where the page has none. This happens
on 15 of the 30 pages opened:

| what | pages |
|---|---|
| a band or fill missing | c0514's bottom strip, c0442's grey weekend columns, c0429's green title bar, c0208's card ground, c0009's shaded label column |
| a band or fill drawn as another shape | c0191's full-width header drawn as three dark boxes; c0574's round button drawn as a bar across the page; probe_datasheet's band pulled in from the page's edges |
| a badge or label drawn plain | c0131's transaction badges, sample_css_0004's badge, c0072's black `Part I` and `Part II` labels |
| a frame where the page has none | c0398's and c0009's frames drawn round their headings too; c0208, c0220 |
| a form's boxes and lines | c0072's digit boxes; c0487's signature box and dotted lines; c0071's boxes drawn as underlines |
| the page's margins or ground | probe_datasheet's and c0487's text set to the edge; c0514's frame drawn without its margin; c0191's white paper drawn grey |

The checks run over all 231 pages; their counts are pointers, not counts
of faults. They find a fault of this kind on 65 pages:

| check | pages |
|---|---|
| ground changed | 21 |
| frame missing | 21 |
| fill drawn another shape | 18 |
| chip drawn plain | 13 |
| frame colour lost | 9 |

The checks cannot see three of the kinds above:

- a frame drawn where the page has none;
- a shape holding no words;
- the margins.

## 2. Where they are made

These nine pages were traced from their IR and the code:

| page | fault | found on the pixels? | where it goes wrong |
|---|---|---|---|
| c0574 | round button drawn across the page | yes, a third of the page wide | It is drawn as its Zone's fill (`style.chrome`), and that Zone fills its row. |
| c0398 | the table's frame drawn round its heading too | yes, round the table only | It is drawn as the Zone's border: a frame covering most of a Zone becomes its border (`furnish._frame`, `FILLS`). The heading is in that Zone. |
| c0009 | the same on four form tables; the shaded label column lost | yes, both the frames and the fills | The frames go wrong as on c0398. Nothing draws a fill that runs down a table's column: `render._filled` draws only a fill that holds whole rows. |
| probe_datasheet | band pulled in; text flush to the page's edges | yes, edge to edge | The band is drawn as its Zones' frame, inside the page's padding. The margins come from every shape's box (`render._content`), so the band leaves none. |
| c0514 | frame drawn without its margin | yes | The same cause: the header band reaches both edges. |
| c0514 | bottom strip missing | no | At 14 px it is thicker than a rule (`THICKEST`, 0.75 glyph) and thinner than a fill (`FILL`, 3 glyphs). Lost in `furniture._fills`. |
| c0442 | grey weekend columns lost | no | The grey is about 10 levels off white, under `GROUND_SAME` (36). Lost in `furniture._fills`. |
| c0072 | black `Part I` labels lost | no | A small solid in the type's colour is taken for a heavy letter (`LETTER`). Lost in `furniture._fills`. |
| c0191 | white paper drawn grey, each Zone a white box; header drawn as three boxes | the ground is measured wrong, and the band is lost because of it | See below. |

**c0191 in detail.** The page is a white paper on a light grey desk.
`style.measure` takes the page's ground from the picture's edge, which is
the desk. `furniture.find` takes it from the whole picture, which is the
paper. Measured against the paper, the desk is off-ground. So the desk and
the dark header band touching it form one area the size of the page, and
that area is dropped as being the page itself.

The traces point to two causes, and both are general.

**Found, then drawn through a Zone.** `furniture.find` records each shape
once, on the whole page, with its own box. Drawing then goes through the
parser's grouping (`furnish`, `style.chrome`):

- a fill is drawn as a Zone's fill;
- a frame as a Zone's border;
- a band as a Zone's top;
- a page frame as `.doc`'s border.

Where a shape's box is not a Zone's box, the shape takes the Zone's shape
instead. It comes out wider, narrower, split, or round the heading too, or
it is not drawn at all. `furnish.Anchors` already holds eighteen kinds of
anchor, one per case, and each new page brings another case.

**Not found.** Four kinds of shape fall through `furniture.find`'s
thresholds:

- the page as a paper on a desk;
- a faint fill;
- a bar between a rule and a fill in thickness;
- a small solid label in the type's colour.

## 3. The principle

**Every shape the page draws is drawn once, where and as large as the page
draws it, whatever the text's grouping.**

The text and its shapes become two layers. The text is laid out as now:
semantic HTML in its flow, with its slots and its columns. The shapes are
drawn under it, each from its own record, and placed by the lines it holds.

Three things follow from that alone:

- a shape is never reshaped by the Zone that holds its words;
- nothing is drawn that the pixels did not find, so no frame is invented;
- a shape holding no words, such as a strip or an empty box, is drawn like
  any other.

## 4. The steps

Each step is one mechanism. They run in this order, and each one ships on
its own.

### Step 0 — measure what is painted under a word

The checks read a word's ground through its parent elements
(`projection.paintedUnder`, `groundOf`). A shape drawn under the text is not
a parent, so every word on it would read as sitting on the page's ground.

**The projection reads the paint at the word's centre instead**, from the
elements under that point (`document.elementsFromPoint`). The same function
serves both sides, source and render.

Two proofs come before any shape moves:

- `S35-0`, drawn again from `E2E-2`'s regions at `b97acbf`, matches
  `E2E-2` byte for byte. If it does not, `S35-0` becomes the baseline.
- `E2E-2` is measured again with the new projection. Every count that
  changes must be on a page whose HTML paints something under a word that
  is not the word's parent. Each such page is opened.

### Step 1 — the shape layer

**What it draws.** Every fill and frame that `furniture.find` records on a
parsed page, outermost first. Each is drawn with its measured colour,
width, line style and corner: a disc is drawn round. Three things are left
out:

- shapes inside a figure, which is drawn from its pixels;
- a table's own lines between cells, and the row fills `looks` draws: they
  are the table's grid and move with its cells;
- rules between blocks, which stay as they are drawn now.

**What each shape is anchored to.** This is a new offline step after
`locate`. A shape takes the printed lines (Cells) whose ink lies inside its
box. A shape holding none takes the nearest line above it and the nearest
below, with the page's distance to each.

**Where it is placed.** In the browser, after the text is laid out
(`SHAPES_JS`, after `FIT_JS` and `HEIGHT_JS`), so the shape follows the text
as drawn, not the picture.

- Top and bottom: from its lines' drawn boxes, plus the page's distance
  from the shape's edge to them.
- Left and right: where the page sets them, since the render is at the
  page's width. They widen to hold the shape's lines wherever those are
  drawn wider.
- A shape holding no line sits under its line above, at the page's gap, and
  never runs past its line below.
- A shape at the page's edge runs to the render's edge.

**How it is painted.**

- It sits in one layer behind the text and never covers a letter.
- A line's colour is kept readable on the innermost shape under it
  (`render._readable_on`). That shape replaces its Zone's fill as the
  line's ground.
- The text keeps its place. Where a Zone's padding came from its own border
  or fill, the padding becomes the page's distance from the shape's edge to
  the text.

**What retires on a parsed page.** These no longer draw anything, because
each drew a shape through the grouping:

- a Zone's own fill, border, Title bar and band;
- `.doc`'s page border.

`style.chrome`'s measures stay in the IR; they just no longer paint. One
record paints each shape. Where the layer draws a fill, no Zone and no
Cell's chip paints it again. A fill that `looks` already draws as a table
row's fill stays the table's, and the layer skips it.

**Guards.**

- A shape with no line to anchor to is not drawn: never guess.
- The old pipeline is untouched (`furnish.parsed`), so the replay of
  `s14-result/` stays 21 of 21.

**Expected on the traced pages:**

- c0574's button a third of the page wide;
- c0398's and c0009's frames round their tables only, with the headings
  outside;
- c0009's label column shaded;
- probe_datasheet's band running edge to edge.

### Step 2 — the page: its paper, its desk, its margins

**One ground: the paper's.** The page's ground is the colour its text
stands on most. `style.measure` and `furniture.find` both take this one
ground.

Where the picture's edge is another colour, the page is a paper on a desk,
which is how a photographed page is already handled:

- `Source.paper` is the box of the paper's colour that holds the text;
- `Source.surround` is the desk's colour;
- `render._measure` draws both as it draws a photographed page's.

The desk is then no longer a shape, and a band touching it is found on its
own (c0191's header).

**Margins from the text.** The page's margins come from its text, so
`render._content` no longer takes in a shape that runs to the page's edge.
That shape runs past the margins to the edge, drawn by the layer
(probe_datasheet, c0514).

A coarse count, taken 2026-12-06, finds 17 dev pages whose most common
colour is not the ground measured now. It is a pointer, not a measurement.

### Step 3 — find what the finder misses

Each case is one test. Each threshold comes from the dev pages'
distribution, where that distribution shows an empty band. A test with no
clean band is dropped, not tuned.

- **3a. A solid area is a fill at any thickness above a rule's.** A fill's
  short side may be as thin as a rule's thickest; its long side is still
  `FILL`. This finds c0514's strip, and badges and labels shorter than
  three glyphs.
- **3b. A large area needs less contrast to be seen.** A fill is found at a
  lower contrast than a line, where it is one colour across and
  rectangular. This finds c0442's columns and zebra rows. A shadow, or the
  uneven light on a photograph, is neither one colour nor rectangular.
- **3c. Type knocked out of a solid makes it a fill.** A solid in the type's
  colour, no larger than a letter, stays a letter unless type in the
  ground's colour is printed inside it (c0072's `Part I`).
- **3d. Form boxes and lines are traced first.** These are c0072's digit
  boxes, c0487's signature box and dotted lines, and c0071's boxes drawn as
  underlines. Each is traced to its stage on the sample before any rule is
  written. A rule is added only where one cause covers several pages.

## 5. The one decision: shapes placed in the browser

ADR 0002 and 0005 reject a positioned facsimile: text placed at coordinates
is brittle under skew and meaningless to a screen reader. `furnish` went a
step further and placed no shape by coordinates either; each was "drawn in
the flow with the thing it belongs to". That rule is the cause found in §2:
a shape can only take a shape the grouping has.

**This spec places shapes, never text.** The text stays a semantic flow of
tables, lists and headings, selectable and read as before. The shapes are
decoration under it. They are placed from where the browser drew the lines
they hold, so they follow the text, not the picture's coordinates.

**This approach is recommended.** The alternative is to extend today's
design, making each shape a container round what it holds. That needs one
more kind of anchor for each new case, and there are eighteen already. It
also cannot draw:

- a fill down a table's column;
- a band across parts of three Zones;
- a shape that holds nothing.

## 6. How it is judged

- **Redraw.** Each step is drawn again from `E2E-2`'s regions with no model:
  `tools/d2.py S35-<n> --pages dev --regions E2E-2 --previous <last> --sheets`.
  The run names the pages the step moves, and its time is stated before it
  starts.
- **By eye.** Judge 20 random pages the step moves (seed recorded), then a
  second 20 to confirm. Each page is called better, same or worse, with a
  sentence naming the shape. The nine traced pages are the ones the step
  was built on, so they are judged separately.
- **Content.** No page gains or loses a letter or digit.
- **Checks.** Their counts point to pages to open. The three kinds they
  cannot see (a frame where the page has none, a shape holding no words,
  the margins) are for the eye.
- **Tests.**
  - the changed files' tests;
  - the replay of `s14-result/` (21 of 21) where shared code moves;
  - `mypy src/`.

## 7. Rules

- Local models only; the vault stays closed.
- No panel page in a test or to tune anything.
- The replay of `s14-result/` stays 21 of 21.
- Simple and general: one mechanism per principle and no page-specific
  rule, with thresholds in glyphs taken from the dev distribution.

## 8. Not in this spec

- the review's other three groups: small stacks inside a block, blocks in
  the wrong column or box, and which answer is ticked;
- words and type;
- a table's own lines between cells;
- figures;
- the old pipeline.

## 9. The prompt for the next session

> Implement spec 0035 on arm D2: the page's shapes drawn as the page draws
> them, meaning bands, fills, frames, boxes, badges, and the page's ground
> and margins. **This group only.** Branch `layout`, dev pages only,
> baseline `E2E-2` (all 231 dev pages converted end to end at `b97acbf`).
> Keep `debug/runs/E2E-2/`: every redraw reads its recorded regions and
> grids, so it must not be cleared.
>
> First read `CLAUDE.md`'s READ THIS FIRST, then
> `docs/specs/0035-shapes-as-the-page-draws-them.md` (the whole spec, §2's
> traces above all), then `docs/agents/review-criteria.md`. Then read the
> code it names: `furniture.py` (`find`, `_fills`), `furnish.py`
> (`Anchors`, `anchor`), `style.chrome` and `style.measure`,
> `parser_first.measure`, and in `render.py` `_measure`, `_content`,
> `_page_frame`, `FIT_JS` and `HEIGHT_JS`.
>
> 1. **Ask him §5 first**, on a one-issue Artifact page: may shapes, never
>    text, be placed in the browser under the text, anchored to the lines
>    they hold? Build nothing before his answer. If he declines, stop and
>    re-plan step 1 with him. Steps 2 and 3 stand either way.
> 2. **Prove first.** Run the replay of `s14-result/` (21 of 21) and
>    `mypy src/`. Then draw `S35-0` from `E2E-2`'s regions at `b97acbf`
>    with `tools/d2.py S35-0 --pages dev --regions E2E-2`. It should match
>    `E2E-2` byte for byte; if it does not, `S35-0` is the baseline. State
>    the redraw's time before starting it, and watch memory pressure: the
>    machine has 8 GB, so use fewer `--jobs` if pressure goes critical.
> 3. **Then the steps in the spec's order (0, 1, 2, 3a–3d), one at a
>    time.** Each ships before the next starts.
>    - Each step is one mechanism that enforces one principle. No
>      page-specific or family-specific rule.
>    - Thresholds are in glyphs, taken from the dev distribution's empty
>      band. A test with no clean band is dropped, not tuned.
>    - Every shape is drawn by exactly one record. Whatever drew a shape
>      through a Zone retires on parsed pages only (`furnish.parsed`), so
>      the old pipeline does not move.
>    - Never guess: a shape with nothing to anchor to is not drawn.
> 4. **Judge each step by eye.** Redraw it with
>    `tools/d2.py S35-<n> --pages dev --regions E2E-2 --previous <last> --sheets`,
>    then run `tools/measure_run.py debug/runs/S35-<n> --model glm-ocr:latest`
>    for the checks; their counts only point to pages. Open 20 random pages
>    the step moves (seed recorded), then a second 20 to confirm. Call each
>    page better, same or worse, with a sentence naming the shape. No page
>    may gain or lose a letter or digit. The nine traced pages in §2 are
>    the ones the step was built on, so judge them separately. Record each
>    step's outcome in the spec as spec 0034 did (§4 progress, §5
>    outcome).
> 5. **3d (form boxes and lines) is traced before it is built.** Find each
>    stage from the IR and the trace, never from the picture. Add a rule
>    only where one cause covers several pages; otherwise record it as
>    left.
> 6. **Stop and report after each step.** Report what changed, page /
>    before / after, and the worse pages with what they lost. Wait for his
>    word before the next step, and before any commit.
>
> Rules: local models only; the vault stays closed, never pass
> `unseal=True`. No panel page in a test or to tune anything. Today's
> pipeline stays as it is: the replay of `s14-result/` stays 21 of 21. No
> model conversion runs in this spec. Run nothing he has not asked for,
> beyond the redraws these steps need. Never edit `src/` while a redraw
> runs. Tests minimal: the changed files' tests, the replay when shared
> code moves, `mypy src/`; never the full suite. Keep the implementation
> simple and general, with no page-specific assumptions, even where that
> is not optimal for a page. Nothing outside group 1: the review's other
> groups (stacks inside a block, blocks in the wrong column or box, tick
> state), words, type and a table's own grid lines all wait. Judge by
> eye; a number is a pointer to a page. Replies concise: what worked or
> not and why, each change as page / before / after; no process lines and
> nothing he already knows.

## 10. Progress

**§5 decided — Alessandro, 2026-12-06, round 16: agree.** Shapes, never
text, are placed in the browser under the text, anchored to the lines
they hold.

**The proofs.** The replay of `s14-result/` is 21 of 21. `S35-0`, drawn
again from `E2E-2`'s regions at `b97acbf`, matches `E2E-2` on all 231
pages byte for byte, so `E2E-2` stays the baseline.

### Step 0 — the paint under a word: done

A word's ground is the topmost paint under its centre, and a box's
ground is the topmost paint beneath the box at its centre
(`projection.paintedUnder`, `groundUnder`). Both come from the browser's
hit test, `document.elementsFromPoint`. Three things the hit test does
not give are added:

- a table's rows and row groups, which it leaves out (c0063's black
  total row): each hit element is followed by those of its ancestors
  the test left out whose box holds the point;
- a point below the window, which is scrolled to and then put back;
- a picture element under a word, which reads as an image, `''`.

`E2E-2` measured again (`S35-0`, the same HTML) moves the checks on two
pages. Both sources draw a shape as a sibling under a white word:

| page | before | after |
|---|---|---|
| c0072 | `Part I` read white on white | read on its black label: chip drawn plain (minor), the fault §2 names |
| c0274 | the page number `18` read on white, so "ground changed" (major) | read on its blue corner: the false major gone |

### Step 1 — the shape layer: done

**What it is.** On a parsed page (`furnish.parsed`) every fill and frame
`furniture.find` records is drawn once, by its own record, in a layer
under the text (`shapes.layer`, `render._layer`, `render.SHAPES_JS`).
Each is anchored offline to the printed lines it holds — those whose
middle lies inside its box and which lie across inside it, half a body
em of slack (`shapes.HELD`) — and to the nearest line outside it above
and below. The render marks those lines (`data-s`, `data-m`) and places
the shape in the browser once the text is laid out: top and bottom from
its first and last lines as drawn, left and right from their drawn
extent, each at the page's distance from them; never over a line it
does not hold; at the page's edge where the page draws it there. A
shape holding no line is placed at the page's distance from its line
above, never past its line below. Nothing grouped round a shape paints
it again: a Zone's fill, a frame's border, a band, a chip, a lane, the
page frame each leave it to the layer, their box kept, its border made
transparent. A fill no record draws stays its element's, drawn in the
layer on the element's box, so the layer's order (largest first) holds
for every fill. Not drawn by the layer: a shape inside a figure, a
table row's fill (`looks` draws it with the row), rules, a fill inside a
printed line (its ink), and a shape with nothing to anchor to.

**Found by the finder, parsed pages only** (`furniture.find(parsed=True)`):

- *one colour each* (`furniture._one_colour`): an area of two colours
  that touch is two fills, where the split is clean (every piece
  covers `FILLED` of its box). c0191's navy band and the grey row of
  column heads under it were one area, measured navy, and drawn so it
  covered the heads; c0112's navy band, joined to its page frame's
  sides, covered the grey box between them.
- *a disc is round* (`furniture.ROUND`, 1.3): over the dev pages' 32
  discs the round ones run 1.00 to 1.13 and the next is 1.51 (c0407's
  display letters); c0065's black `PART` bands, white type punched out
  of them, covered pi over four of their box and were drawn as ellipses.

Every measure still reads today's records (`parser_first.measure`), so a
shape drawn as the page draws it moves no line of type; the page keeps
the split fills once measured.

**Tried on the way and changed, each on its page:**

| page | drawn first | why | now |
|---|---|---|---|
| c0009 | the forms' frames at the page's left, their text drawn further right | placed at page coordinates | across from the lines' drawn extent |
| c0219 | the OBJECTIVE band squeezed | placed by the lines' boxes, taller than their ink | by the lines' middles |
| c0219 | in-flow Zone fills over the layer's shapes | two layers of fill | every fill in the layer, largest first |
| c0112 | table heads light on light | a measure read a split fill | measures read today's records |
| c0199 | light ink spread to a continuation's body | ink set per Zone | ink per held line (`_marks`) |
| c0543 | `$19 /mo` held by the middle card | its box runs across three cards | a held line lies across inside (`HELD`) |
| c0187 | white `$3,893.88` drawn dark on its violet bar | `_readable_on`'s channel measure calls white on violet faint | a line's measured ink is the page's, kept |
| c0012 | header band ending through its second line | the band's last line chosen by page order; the render set `Version 7` beside the form number | first and last lines as drawn |
| c0012 | card frames running into the next card | the page's 70 px past `ZONE C2`, which the render sets flush right | past a line drawn further right, no more room than on its left |
| c0407, c0571 | display letters drawn as blots under their titles | each heavy letter found as a fill | a fill inside a printed line, or a Title's room, is its ink |
| c0065 | `PART` bands drawn as ellipses | found as discs | a disc is round |
| c0571, c0374 | `GO BLAZE`, a strip's words set light on yellow | the ink set for the layer's navy, the line's own button or row fill nearer | a line on its row's or Zone's own fill keeps their ink |
| probe_quiz | the Instructions box's frame lost | its fill, one box with it, painted over it | frames over every fill |

A clamp keeping a shape inside the one holding it on the page was tried
for c0571's buttons and taken out: the cards there are no record, and
where it fired (c0065) it changed nothing.

**Outcome — `S35-1` against `E2E-2`.** 170 of 231 pages moved, none
timed out; no page gained or lost a letter or digit. The checks' new
"frame missing" (38 pages) is the checks' own: they read a table's frame
from its cells' borders, and the layer draws it beside them (c0398's,
round the table alone, is the page's).

The traced pages:

| page | before | after |
|---|---|---|
| c0574 | the round button drawn across its row | button-sized, square (minor) |
| c0398 | the frame round the heading too | round the table only |
| c0009 | the frames round the headings; the shaded label column lost | round each table; the column shaded |
| c0514 | the frame drawn to the page's edges | at the page's inset |
| c0191 | the navy band over the grey column heads | the band and the heads apart; the paper, step 2 |
| probe_datasheet | the band pulled in | edge to edge; its text still flush (the margins, set aside) |

c0442's columns and c0072's labels are 3b's and 3c's.

Two random samples of 20 moved pages (seed 3501, the nine traced pages
left out), the two bugs above counted as fixed:

| sample | better | same | mixed | worse |
|---|---|---|---|---|
| A | 5 | 9 | 2 | 4 |
| B | 2 | 13 | 0 | 5 |

- *Better:* c0008 (SECTION 3 and 5 bands, the TR7 box), c0152 (the pay
  box as wide as the page's), c0338 (the memo's boxes round its values,
  not the whole head), c0530 and c0482 (the double frame), c0374 (the
  offer's button a button), c0443 (two orange day cells).
- *Mixed:* c0010 and c0071 (field boxes drawn as boxes, over a label).
- *Worse:* seven of nine where a shape follows its words and the
  render sets them elsewhere than the page — c0177's four boxes overlap
  (the render's values 159 px apart, the boxes 182 px wide), c0023's
  boxes over their labels, c0231's two bands each another width,
  c0567's card fills shifted, c0571's buttons out of their cards (their
  words set right), c0274's frame across a paragraph's second line,
  c0045's empty title band over a table's head (the band inside the
  table's region, its title unread); c0551's illustration drawn as one
  flat green; c0199's thin nav strip lost by the split (3a).

**What is left:** the shapes follow the text, so where the text is set
elsewhere than the page — columns narrower, words set right — they
follow it there. That is the text's placement, groups 2 and 3 of the
review.

### Step 2, first half — the paper on its desk: done

**One ground: the paper's** (`furniture.paper`). The ground a parsed
page's type stands on is the dominant colour of a ring round every
line's ink. Where the picture's edge is another colour, `GROUND_SAME`
apart, the page is a paper on a desk: the paper is the region of its
colour holding the most of that ring, where it holds `PAPER_HOLDS`
(0.5) of it. Over the 23 dev pages whose type stands on another colour
than the edge (2026-12-06), that region holds 0.67 to 0.95 on a paper,
ticket or card on a desk, and 0.09 and 0.16 where the type stands on
cards of the page's own (c0567, c0568): the band between is empty.

The paper is `Document.paper`, a fill the shape layer draws, placed by
the lines it holds like any shape; the desk stays the body's colour
(`Style.page_bg`, the picture's edge, as `style.measure` takes it). The
finder takes the desk and the paper as grounds (`furniture.find`'s
`grounds`), so a band touching the desk is found on its own.

**Deviation from §4.** The spec put the paper in `Source.paper` and
`Source.surround` and drew it as a photographed page's. That path draws
a photographed page at its paper's share of the picture, type and
gaps scaled by it, which a page shot flat is not; and the paper in
`document.furniture` was read by every pass that reads a fill
(`render._filled`, a lane's fill, `furnish`) as a fill round the Zones —
c0538 and c0191 were drawn twice their height. So it is a record of its
own, written only where one is found: today's pipeline writes every
document as before, and a page with no paper is drawn as in step 1.
It is not a row's fill (`shapes._a_rows_fill`), whatever table it holds.

**Outcome.** The paper is found on 21 dev pages and on no other; every
other page is drawn as in step 1. The 21 drawn with it (`S35-P`) against
the same code with it switched off (`S35-P0`): no letter or digit gained
or lost; 10 better, 11 the same, none worse.

| page | before | after |
|---|---|---|
| c0124, c0522 | each Zone a white box on the desk | one paper |
| c0482, c0530 | each Zone a white box on the cream card | the card drawn once, inside its double frame |
| c0538 | the dark card drawn as five dark boxes | one dark card on its desk; it runs about 15 px past the page's right and bottom edges, following its type |
| c0191, c0203, c0141 | the header band drawn in pieces, the Zones white boxes on grey | one white paper, the header one band (c0141's paper a few px past its right edge) |
| c0424 | the header band in pieces | one band |
| c0532 | the orange stub drawn as a box round its lines | as tall as the ticket |

The same: the eight receipts and tickets already drawn white on their
desk (c0133, c0135, c0140, c0166, c0167, c0172, c0194, receipt_0010),
c0493, c0509 and ticket_0020.

### Set aside — Alessandro, 2026-12-06

Step 2's second half, the margins from the type, and step 3 are not
built: only the paper, the change most likely to help without hurting
other pages. Where they stood:

- **Margins from the type** were built and drawn on ten pages
  (probe_datasheet's type got its margin), then taken out before the
  sample: they move 68 pages, 40 of them with a box drawn round the type
  that must reach past the new margin without moving it.
- **3a** (a fill as thin as a rule's thickest): 499 candidates on 89
  pages; of a random 48, about 20 were strokes of display letters. With
  those inside a figure or a printed line left out, 217 remain, mostly
  chips, thin bands, zebra rows and digit boxes, about one in seven
  still a letter. A chip round one word of a longer line would be drawn
  apart from its word.
- **3b** (a faint fill of one colour): every flat area `FILL` glyphs both
  ways and covering `FILLED` of its box lies 6 or more off its ground
  and none 0 to 5 — 286 on 66 pages, a clean band; a random 36 were
  form fields, card fills and header rows, and c0543's white letters.
- **3c** (type knocked out of a solid) is dropped: no clean band. With
  its knocked-out type filled in, a solid's holes run 0 to 60 with no
  gap, and of the solids with many holes and little hole area half are
  real bars (`PATIENT AND PROCEDURE`, c0072's `Part I`) and half bold
  words whose counters merged (`nts`, `284`, `REPRODUCT`).
- **3d** is traced, no rule: three causes, one page each, all in the
  finder — c0072's SSN boxes found side by side as rules and never put
  together as frames (`_frames`); c0487's dotted lines not found
  (`_dashed`); c0071's left boxes' sides lost and two boxes' sides 4 px
  apart read as one double rule (`_stands`, `_doubled`). Digit boxes
  drawn would also need their digits set in them, the text's.
