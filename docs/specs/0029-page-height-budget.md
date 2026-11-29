# The page's height as a budget: each part fitted to its box, the page's empty space taking the rest

**Status: proposed, 2026-11-29, not started — an idea to evaluate
before building.** Written at Alessandro's request at the end of spec
0028 §11, to be picked up from a clean chat: "write this down as
principle and idea to be evaluated and implemented from clean chat …
from there we evaluate if worth it". Branch `layout`, arm D2 (pages the
parser read), dev pages only. No GitHub issue yet: one is opened if he
decides to build it.

**Read first**: `CLAUDE.md`'s READ THIS FIRST (it and `docs/status.md`
predate spec 0028; 0028 is the latest work);
[`0028-whole-layout.md`](0028-whole-layout.md) §10 and §11;
[`../agents/review-criteria.md`](../agents/review-criteria.md).

---

## 1. The principle

**A rendered page is as tall as the page it was converted from. The
parts inside it may be imperfect, but the total holds, mechanically.**

The page's size is a fact of the page, so it is set first and handed
down: page → rows → parts → type. Each level takes its room from the
level above and has to fit inside it. Where a part does not fit, the
fault is absorbed as close to it as possible and named. It must never
add to the page's height without saying so.

Alessandro, 2026-11-27: "this property should be top bottom: we set
this up at high level in document first then work our way down in boxes
and text which should comply with this constraint so we can ensure high
level structure dimensionally make sense". And on 2026-11-29: "we can
mechanically check total will be always consistent to whole page size
even if subparts are not perfect and adjust preserving the total".

## 2. What it is meant to fix

**Pages drawn taller than their source.** It is the most common
whole-page fault on the panel (`M3-D2-panel`, 200 pages: 80 a tenth or
more taller, spec 0028 §10). Spec 0028 moved the dev pages a long way,
2026-11-27 to 2026-11-29, each run drawn and measured the same day:

| over the 231 dev pages | before §10 (`H0`) | after §10 (`H6`) | after §11 (`H10`) |
|---|---|---|---|
| a tenth or more taller than the page | 76 | 36 | 28 |
| a tenth or more shorter | 7 | 0 | 0 |
| within 5% of the page | 90 | 147 | 157 |
| median distance from the page's height | 7.4% | 2.8% | 2.2% |

**What §10 did:** every row holds its slot, the page's distance from its
top to the next row's top, so empty space is the page's. **What is
left** is a part whose content is bigger than the room the page gives
it. Its overflow pushes everything below it down, and the page grows by
that much.

**Why it happens, measured on `H6`'s 36 tall pages (2026-11-27).** Each
part's drawn height was set against its height on the page:
- 41% of the extra height is text drawn on more lines than printed. Of
  83 such blocks, 48 are in type drawn more than 5% wider than printed:
  a wider face, or a size measured too large. The other 31 are at the
  printed width but have no room to spare.
- About a quarter is parts drawn taller with as many lines (c0409's
  contents list, at 1.22 of its printed spacing).
- Table rows wrapping make 12%, on 7 pages.
- The rest is spread thin.

One example, c0384's header: on the page it is 75 px tall; drawn, it
is 151. Its headline is printed in one line of a narrow italic serif,
and ours is wider, so it takes two. Everything below starts 76 px
late.

**Why §11 only went part of the way.** §11 fitted a block's type to the
*number of lines* the page prints it in, and that count is often not
known:
- a table cell carries none;
- the parser gives some paragraphs as one entry with no box, and some
  two-line titles as one entry;
- some blocks need more than the fit's floor because their size was
  measured wrong (c0384's headline needs about 0.65).

Each gap would need its own patch. §11 fitted 126 blocks on 74 pages
and moved few of the 28.

**The insight.** A part's *height* on the page is known for every
part, whatever it holds: a paragraph, a table, a list, a title, an
entry with no line count. So height is the general constraint, and
line counts are one special case of it.

## 3. The idea, in three layers

**Layer 1: each part fitted to its box.** Every part's content is
measured in the browser against the height the page gives it. Where it
comes out taller, its type comes down a step at a time until it fits,
never below a floor (§11's was 0.7 of its size). This is §11's
`FIT_JS` with "no taller than its box" as the test in place of "no
more lines than printed". It reaches table cells, unplaced paragraphs
and wrongly sized type alike, because it does not ask why the part is
too tall.

**Layer 2: the page's empty space as slack.** What still does not fit
at the floor is taken out of the page's gaps, not added to its height:
- the page is drawn at the source's height;
- each top-level row asks for its slot;
- rows with room to spare give it up to the row that overflows, so the
  gaps below an overflow close as far as needed.

Nothing is clipped and nothing is drawn over anything. CSS can do this
on its own. The page becomes a flex column of fixed height. Each row's
basis is its slot, and it may shrink but never below its content.
Flexbox then takes the room from the rows that have it.

**Layer 3: the check.** On every page the drawn height must equal the
source's, within a pixel or two. Where it does not, the page's content
is taller than the page even at the floor with every gap closed. The
check names the part or parts that overflowed and by how much. Record
each part's fitted scale and the gap it borrowed too, so a shrunk part
is never silent.

## 4. What it cannot do, and the risks to weigh

- **Content taller than the page even at the floor with every gap
  closed.** The total has to grow, or text would be cut or overlapped,
  which never happens. ticket_0020 is likely one: four fields printed
  in a row are drawn as a list (1.76 in `H10`). The check names it.
- **Shrinking can hide a structural fault.** A part too tall because
  its structure is wrong (fields as a list, a grid read the other way)
  gets smaller type instead of the right structure. The scale recorded
  per part keeps it visible: a deep fit points at a fault elsewhere.
- **Shrunk type is itself a change one sees.** Peers may come out at
  different sizes, since each part is fitted alone (§11 already shows
  it: c0574's `Two gardeners`, c0366's paragraph). By
  `review-criteria.md`, a line's own size changed by more than 10% is a
  major type fault, unless the size was wrong to begin with.
- **Closing gaps moves what lies below an overflow up from where the
  page puts it.** It is local, and usually smaller than today's push
  down, but it is a change.
- **What "its box" is has to be defined.** A Zone's `bbox` is its ink.
  The drawn box adds the stylesheet's room above and below the ink
  (`render.ABOVE_INK`, `BELOW_INK`) and any padding of a frame or fill.
  Parts also sit inside nests, lanes, frames and columns (`render._stack`,
  `_nested`, `_columns`). The first decision is which element is "the
  part" and which height is its room.
- **The page's own frame.** Photographed pages draw `.doc` on the
  paper inside the picture (`render._measure`), and a page frame is
  `.doc`'s border. A fixed height has to be the paper's, inside both.

## 5. Questions to settle when evaluating

1. **Which element is a part, and what is its room?** The Zone's
   section, against its slot in its row, or its own box on the page?
2. **Height fit in place of the line-count fit, or both?** Line counts
   where they are known, which keeps a line on its printed line, and
   height everywhere?
3. **The floor.** Re-measure the distribution with the height test,
   drawn once with no floor, and look for the empty band, as §11 did.
4. **Slack at the top level only, or inside nests and lanes too?**
5. **Does anything already on the page fight a fixed height?**
   Margins, `.doc`'s padding, a page frame, a photographed page's
   paper.

## 6. How to judge whether it is worth it

**Baseline: `H10`, commit `1e8c8cb`.** Rebuild it first if
`debug/runs/` has been cleared:

```
python tools/d2.py H10 --pages dev --regions L5-D2-dev --jobs 7
```

That takes 10 to 20 minutes, with no model; the parser's regions are
recorded in `debug/runs/L5-D2-dev/`.

**Measure, all 231 dev pages, before and after.** Each page's drawn
height comes from `projection.project(html, width=W).height`, where W
is the width of the page's picture (`corpus.page(p).png_path()`); set
it against the picture's height. Count:
- pages at the page's height (within 2%), and more than a tenth taller;
- the median distance;
- the distribution of fitted scales;
- the parts the check names.

The scripts used for §10 and §11 lived in a session scratchpad and are
gone. Writing a small `heights` tool into `tools/` would be the first
step.

**By eye**, the only judge:
- each page that moved most;
- each page the check names;
- a random ten of the pages it touched, with the seed recorded;
- each sheet set beside its source and `H10`, judged better / same /
  worse with a sentence naming the element (`tools/d2.py`'s `sheet`).

Watch for type shrunk past 10% where its size was right, peers at
different sizes, gaps closed where the page shows them, and anything
squeezed or lost.

**Alessandro decides.** It ships on net gain, each worse page named
(`review-criteria.md`). If it does not beat `H10` by eye, it is dropped
and recorded here.

## 7. Where things are

- **`render.py`, all under `_SLOTS`, which is set only on a parsed
  page:**
  - slots: `_Row.markup`, `_slots`, `_stack`, `_nested`, `_reach_of`,
    `SLOTTED_CSS`;
  - the line fit: `_lines`, `_one_line`, `ONE_LINE`, `FIT_JS`,
    `FIT_STEP`, `FIT_FLOOR`;
  - widths: `_band`, `_beside_rows`, `_crosses`, `_own_frame`,
    `_column_shares`, `_row_pitches`.
- **`furnish._frame`**: a page-sized frame is the page's only if it
  holds every Zone.
- **Tests**: `tests/test_top_down.py`, and `tests/test_furniture.py`
  for the page frame.
- **Runs**: `debug/runs/H6` and `H10`, both gitignored, so they may be
  gone. Rebuild them with `tools/d2.py` as above.

## 8. Outcome — the evaluation, 2026-11-29

**Alessandro took the four recommendations** (round 15,
`review-criteria.md`): a part's room is its slot and the free gaps
below it; both fits, the line fit first; every level, below the part
only, the page's foot last; floor 0.7, the Zones whose overflow
reaches the foot together, undone and named where the page still
does not fit.

**Built as `render.HEIGHT_JS`**, run after `FIT_JS` on a parsed page.
Each row carries its slot (`data-slot`) and, if it draws a box, the
box's size (`data-extent`); `<body>` carries the page's height
(`data-height`, `_height`) and, where the page still runs over, what
the check names (`data-over`). Tests: `tests/test_top_down.py`,
`TestThePageHoldsItsHeight`. Run `H29`, drawn from `L5-D2-dev`'s
regions like `H10`; `tools/heights.py` measures both.

| 231 dev pages | `H10` | gaps only | `H29` |
|---|---|---|---|
| at the page's height, within 2% | 104 | 193 | **217** |
| within 5% | 157 | | 221 |
| a tenth or more taller | 28 | 12 | 6 |
| a tenth or more shorter | 0 | | 0 |
| median distance | 2.2% | | 0.0% |
| pages whose type the height fit changed | – | 0 | 30: 242 Zones, median 0.90, least 0.76 |
| pages the check names | – | | 20 |

"Gaps only" is the evaluation's first probe, the type fit off.

**Tried and dropped: fitting only the Zones that run past their row's
slot**, nested rows included. 24 pages fitted, but harder (c0419 and
c0493 at 0.72), and 211 at the page's height: c0522 back to 1.15,
where the decided rule draws it right, and c0493's two short bullets
smaller still.

**Kept: a box keeps its own size**, only gaps give way. It moves two
pages: c0551 1.02 to 1.06, blank space under an empty picture box,
and c0489, nothing visible.

**By eye, 40 pages against `H10`**: the pages that moved most, every
page the check names, the type-fit pages, and a random ten (seed
2029: probe_contract, c0426, c0423, c0175, probe_nutrition, c0172,
letter_0016, c0349, c0443, receipt_0010). **18 better, 2 mixed, 2
worse, 18 the same.**

| page | `H10` → `H29` | | the element |
|---|---|---|---|
| c0522 | 1.21 → 1.00 | better | the ticket's three boxes and the small print where the page prints them |
| c0419 | 1.16 → 1.00 | better | the agenda, the three steps and the foot strip in place |
| c0511 | 1.17 → 1.00 | better | the title on two lines as printed; the programme and both columns in place |
| c0409 | 1.16 → 1.00 | better | the contents list at about the page's size; `H10` drew it a size larger, past the page |
| c0553 | 1.11 → 1.00 | better | the button and the small print at the page's foot |
| c0529 | 1.31 → 1.02 | better | RSVP and the reply line in place; the rule under the banner now touches it |
| c0384 | 1.20 → 1.00 | better | the second row of questions and the footer in place |
| c0509 | 1.19 → 1.00 | better | the signature block and the terms at the foot |
| c0536 | 1.17 → 1.00 | better | the frame's foot where the page draws it |
| c0075 | 1.15 → 1.00 | better | the whole form at the page's proportions |
| c0378 | 1.21 → 1.15 | better | the four cards higher |
| c0587 | 1.18 → 1.11 | better | the second row of cards higher; the two rows now touch |
| c0492 | 1.13 → 1.03 | better | the frame nearer its height |
| c0574 | 1.05 → 1.00 | better | the cards and the button in place; the first two cards touch |
| c0585 | 1.05 → 1.00 | better | the second row of plans and the add-ons table in place |
| c0263 | 1.08 → 1.04 | better | the third row of cards higher |
| c0600 | 1.22 → 1.07 | better | the booking slip higher; `Pay on the day` touches the table |
| c0172 | 1.08 → 1.00 | better | the receipt's paper ends at its height, the barcode on it |
| c0493 | 1.21 → 1.00 | mixed | in place, but the first two bullets at 0.82, a size under the three after them (another Zone) |
| c0167 | 1.14 → 1.00 | mixed | the total and the footer in place; the items a size under printed |
| c0024 | 1.09 → 1.00 | worse | Part B's code and the marking scheme at 0.76; the excess was code lines spaced as paragraphs |
| c0399 | 1.12 → 1.00 | worse | the paragraphs and the table at 0.84, room made for the drop cap drawn as its own row |

The same: ticket_0020, c0079, c0072, c0112, c0516, c0008, cv_0013,
c0364, c0551 and nine of the random ten.

**What the evidence says.**
- **Closing the gaps carries the gain, and no page in the sample is
  worse for it.** Its one fault: two drawn boxes can come to touch
  where the page leaves a few pixels between them (c0574, c0587,
  c0600, c0529).
- **Both worse pages are the type fit making up for a fault of
  structure**: a drop cap drawn as a row, code lines spaced as
  paragraphs. So are both mixed pages. By round 14, prose drawn
  smaller than printed is minor.
- **Of the 20 pages the check names**, 15 hold a Zone that still runs
  long at 0.7. The largest are faults of structure: a table's columns
  drawn as rows (c0079, c0072), a ticket drawn as a column
  (ticket_0020), a statement's header as a tall column (c0112); three
  are under 8 px (c0166, c0275, c0369). On 5 no Zone runs past its
  room, and the excess is in what the render draws round the rows:
  c0492's rule above the first row inside the page frame, c0516,
  c0187, c0364, c0529.

**Shipped — Alessandro, 2026-11-29: "Ship it".** The worse pages go
next in line: c0399's drop cap and c0024's code lines, and the boxes
brought to touch.

## The prompt for the next session

> Evaluate spec 0029, the page's height as a budget, on arm D2 and the
> dev pages, branch `layout`. Read `CLAUDE.md`'s READ THIS FIRST (it
> and `docs/status.md` predate spec 0028), then spec 0028 §10 and §11,
> spec 0029 whole, and `docs/agents/review-criteria.md`.
>
> 1. **Prove first**: the replay of `s14-result/` 21 of 21
>    (`python tools/replay_run.py tests/frozen/s14-result --label
>    <label>`) and `mypy src/`.
> 2. **Rebuild the baseline** `H10` if `debug/runs/H10` is gone, and
>    write a small `tools/heights.py`: each dev page's drawn height
>    against its picture's.
> 3. **Settle spec 0029 §5's questions with Alessandro before
>    building**: which element is a part and what its room is, height
>    fit in place of or beside the line-count fit, slack at the top
>    level only or deeper. Give a recommendation for each, with a page
>    that shows why.
> 4. **Build the three layers** as one general mechanism, no
>    page-specific rule. Set the floor from the dev distribution.
>    Measure all 231 dev pages against `H10`, then open the sheets
>    (§6).
> 5. **Report**: how many pages now come out at the page's height, the
>    ones the check names and why, and each page better or worse by
>    eye. He decides whether it ships.
>
> Rules: local models only; the vault stays closed, never pass
> `unseal=True`. No panel page in a test or to tune anything, c0001
> and c0002 above all; a fault seen on a panel page is reproduced on a
> dev page first. Today's pipeline stays as it is: the replay of
> `s14-result/` stays 21 of 21. One conversion at a time, nothing
> beside it. Run nothing he has not asked for, beyond the redraws this
> evaluation needs. Tests minimal: the changed files' tests, the replay
> when shared code moves, `mypy src/`; never the full suite. Keep the
> implementation simple and general, with no page-specific
> assumptions, even where not optimal for a page. Judge by eye; a
> number is a pointer to a page. Replies concise: what worked or not
> and why, each change as page / before / after; no process lines and
> nothing he already knows.
