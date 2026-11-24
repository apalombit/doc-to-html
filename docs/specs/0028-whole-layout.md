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
| 3 | cards losing their shape: an inner box outside its card, rows apart, one card scattered | c0587, c0427, c0595 | ⑤ one frame a Zone (c0587); ③a a card cut down by the parser's order across a rule the page draws (c0427); c0595 mended by §3 |
| 4 | a label-and-value grid inside a box broken: bars, a word a line, values under the wrong label | c0045, c0493 | not yet traced |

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
