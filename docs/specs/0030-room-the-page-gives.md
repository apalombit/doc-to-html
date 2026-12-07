# Each part in the room the page gives it: its place, its spacing, its width

**Status: shipped 2026-11-29.** Alessandro asked for it after spec 0029
shipped: "can we then fix the 2-3-5 cohesively to have a robust general
improvement in this regards? keep 4 separate if not related", then
"write spec 0030 and start working on it". Branch `layout`, arm D2
(pages the parser read), dev pages only. Baseline `H29`, spec 0029's
run.

**Read first**: [`0029-page-height-budget.md`](0029-page-height-budget.md)
§8, [`0028-whole-layout.md`](0028-whole-layout.md) §10 and §11,
[`../agents/review-criteria.md`](../agents/review-criteria.md).

---

## 1. The principle

**Each part is drawn in the room the page gives it.** That covers
three things:
- **its place**: inside, beside or under the parts round it, as the page
  sets it;
- **its spacing**: the gap under its Title and between its lines, as
  printed;
- **its width**: its lines break where the page breaks them.

A part drawn taller than its room is one fault, and spec 0029's budget
shows it in three ways:
- where a gap sits under the part, the gap takes the extra, and two
  boxes can come to touch (c0574, c0587, c0600, c0529);
- where nothing under it can, its type comes down (c0399, c0024, c0493,
  c0167);
- where even 0.7 does not hold, the check names the page (ticket_0020,
  c0079, c0072, c0112).

The budget stays as the safety net. Each step here takes height away
at its source, so the budget has less to hide.

**Not in this spec**: height the render adds outside every row, in its
own margins (c0492's rule above its first row inside the page frame).
The measurement below finds none of it inside a row, so it is a
separate piece of work.

## 2. The measurement, 2026-11-29

`H29` redrawn with the budget off, so each part's overflow shows instead
of being absorbed. Every row's height past its slot is split over its
parts, and each part's extra over its printed box goes to a cause.
180 of the 231 dev pages run over, by about 7,100 px of rows in all.
The shares point where to look; they are not exact.

| cause | share | pages | e.g. |
|---|---|---|---|
| **spacing**: the gap under a Title, the lines' leading, the stylesheet's margins round a part | 44% | ~140 | c0072, c0587, c0493 |
| **width**: lines that wrap more than printed | 19% | 48 | c0529's title, c0409, c0574's cards |
| …the same in tables whose cells the parser did not place, so the count cannot be checked | 16% | 69 | c0079, c0075, c0439 |
| **place**: parts the page sets inside or beside one another, drawn one under another | 18% | 61 | ticket_0020's stub, c0378's cards, c0112's header, c0399's drop cap |
| **markup**: the parser's ```` ``` ```` lines drawn as text | 2% | 1 | c0024 |

Spacing, split further:
- **the gap under a Title**: 8 px more than printed on average, over 135
  Titles;
- **leading inside a block**: +2.4 px a line. Over 493 prose Zones of
  three lines or more, the drawn pitch is the printed pitch at the
  median (deciles 0.90 to 1.18), so this is not a house line height
  set against the page's;
- **between two blocks**: +0.5 px, nothing.

**Place, a finding.** `render._nested` joins a row to the one before
it when their *drawn* boxes overlap, and a drawn box is the type plus
the stylesheet's margins (`ABOVE_INK`, `BELOW_INK`). Of the height the
joined rows add, 53% is rows the page sets one *under* another, only
closer than those margins. Joined, they lose the page's gaps between
them. The rows the page truly sets beside one another add 18%, and
those it sets inside another 13%.

## 3. The steps

One at a time, each judged by eye before the next.

1. **Place.**
   - **1a, beside**: rows `_nested` joins that the page sets side by
     side, their printed boxes apart across, are drawn side by side.
     Each lane is as wide as the page gives it and rebuilt for that
     width, and each starts as far down as the page starts it.
   - **1b, inside**: a part the page sets inside another, a picture
     above all (a drop cap, an icon beside its line, a box's number),
     is drawn at its place in it, to one side, the text running beside
     it.
   - **1c, apart**: rows the page sets apart are joined no more, each
     holding its own slot.
2. **Spacing**: the gap under each Title and a block's leading from its
   printed lines.
3. **Width**: first, for each part that wraps more than printed, trace
   whether its type is wider than the page's or its box narrower; then
   mend that.
4. **Markup**: a line that is only ```` ``` ````, with or without a
   language name, is the parser's markup, and is dropped.

## 4. How each step is judged

- **Heights**: `python tools/heights.py <label> --previous H29`. The 217
  pages at the page's height must not fall; the 30 pages whose type the
  height fit changed and the 20 the check names should fall.
- **By eye**, against `H29`: the pages that moved most, the pages the
  step was for, a random ten with the seed recorded. Each is better /
  same / worse with a sentence naming the element. It ships on net
  gain, each worse page named.
- **Tests**: the changed files' tests, the replay of `s14-result/` 21 of
  21 when shared code moves, and `mypy src/`.
- **Redraws**: these are render changes, so a step is redrawn from each
  page's embedded IR in seconds, not with `tools/d2.py`.

## 5. Rules

- Local models only; the vault stays closed.
- No panel page in a test or to tune anything.
- Simple and general, with no page-specific rule.
- Run nothing he has not asked for beyond the redraws a step needs.

## 6. Where things are

- **`render.py`**:
  - `_nested`, `_stack`, `_slots` (rows and their slots);
  - `_band`, `_lanes` (a row's parts, laid out against its `span`);
  - `_columns` (a Region's lanes);
  - `HEIGHT_JS` (spec 0029's budget).
- **Runs**: `debug/runs/H29`, gitignored. Rebuild it with `tools/d2.py
  H29 --pages dev --regions L5-D2-dev --jobs 7` on commit `2032495`.

## 7. Progress

### Step 1a, beside — built 2026-11-29, run `P30-1a`

**What it does** (`render._lanes_of_run`, called from `_nested`):
- A run `_nested` joins is split into lanes by where the page puts its
  Zones across, each Zone by its extent with its own frame (`_extent`).
- A row in one lane wholly above, or below, every other lane stays a row
  of its own, before or after the lanes.
- With two lanes or more left, the run is drawn as a `columns` Region of
  its own through `_columns`, its lanes banded as the page's skeleton
  reads them; otherwise it stays one row, as before.

**Three guards it needed, each found on a sheet:**
- **A fill across the lanes is the row's, not each lane's** (`_filled`'s
  `region`): c0392's "At a glance" box was drawn again in each lane, from
  each lane's edges, and grew a blank band.
- **A fill inside the pictures it holds is their own ground**: invoice_0002's
  logo on its black square was painted across its whole lane.
- **On a parsed page, a fill that cuts through a Zone is not a ground**
  (`_cuts`): c0191's Earnings strip, measured down into its table, was
  drawn twice its height once its lane held it alone.

**Tried and changed:**
- **Rebuilding each row for its lane** (a `remake` on `_Row`): it reached
  4 pages, because the rows' parts had already been laid out across the
  page. Splitting the run's Zones into a Region of their own reaches 65.
- **Lanes from the Zones' boxes alone**: they split c0153's labels from
  their values, which sit at the right of the box the label heads, and
  lost the boxes. The extent, frame included, keeps them together.

**Heights**, against `H29`:
- at the page's height: 217 → **220**;
- a tenth or more taller: 6 → 3;
- named by the check: 20 → 17. ticket_0020 1.61 → 1.00, c0378 1.15 → 1.00,
  c0112 1.14 → 1.00;
- type fitted: 30 pages → 33. The three new ones are the three pages
  above, which the check named before and which now fit: ticket_0020 at
  0.80 to 0.98, c0378 at 0.88, c0153 at 0.94;
- no page further from its height.

**By eye**, against `H29`: 65 pages changed; 38 opened (the 20 that
moved most, the pages each guard moved, a random ten with seed 3001:
c0157, c0219, c0236, c0265, c0285, c0392, c0458, form_0007,
nonlatin_0014, probe_flyer). **8 better, 2 mixed, none worse, 28 the
same.**

| page | | the element |
|---|---|---|
| ticket_0020 | better | the stub beside the main part, the flight details in a row under OSL and TRD |
| c0378 | better | each card's picture beside its chip, title and text |
| c0112 | better | the account number, statement period and statement number in one row |
| c0132 | better | the invoice's dates and references in one row; INVOICE beside the firm's name |
| c0509 | better | venue, city and show time in one row |
| invoice_0002 | better | the company's address beside the logo |
| form_0007 | better | the date-of-birth comb and the postcode field their printed width |
| c0487 | better | the consent line level with the contact line, as printed |
| c0153 | mixed | each value under its label at the column's right, as printed; the boxes round C7/C8 and C13/C14 lost, which the parser gave as one frame across both |
| c0571 | mixed | BLAZE beside its icon, as printed; its MOST LOVED chip wraps to two lines |

**Tests**: `TestPartsThePageSetsBesideOneAnother` in
`tests/test_top_down.py`; `test_drawn.py`, `test_furniture.py`,
`test_boxes.py`; the replay of `s14-result/` 21 of 21; `mypy src/`.

### Step 1b, inside — built 2026-11-29, run `P30-1b`

**What it does** (`render._insets`, `_inset_into`): a picture the page
sets inside a prose Zone, whose lines beside it all start past its right
edge (or end before its left), is drawn at the start of the Block it
stands beside, floated to its side at the page's distance, and is no
longer a row of its own under the Zone. A picture at a Block's top,
beside its first line and two of its lines or more (`CAP_LINES`), is the
Block's first letter: the parser reads that letter into the line
(c0399's `Every`), so the text keeps it and the picture draws it
(`INSET_CSS`).

**Tried and changed**: the cap test first used spec 0019's "twice a
line's height". Line boxes are the ink, so c0509's 17 px pin beside an
8 px line passed, and `Accessible` lost its `A`. A drop cap stands
beside two lines or more; an icon beside one.

**Not reached**: a picture inside a *table* Zone — c0008's box numbers
9–16, c0079's picture at its table's foot. The numbers are also read
as cell text, so drawing them again would print them twice; they stay
as they are.

**Heights**, against `P30-1a`: no count moves, because the budget had
already absorbed these pages. The type comes back where the row is gone:
c0399 0.84 → 0.94.

**By eye**, against `P30-1a`, all 8 pages it changed: **6 better, 2 the
same, none worse.**

| page | | the element |
|---|---|---|
| c0399 | better | the drop cap `E` at the paragraph's start, the lines beside it; the stray `E` under the text gone |
| c0407 | better | the drop cap `A` likewise; the red block above `VOLTARAM A TER FUMO` gone |
| c0509 | better | each venue line's icon beside it |
| c0493 | better | the pin, phone and clock beside their lines |
| c0551 | better | the clock beside `Walking days run four to six hours` |
| form_0007 | better | the ☒ beside `Locker required`, no longer under the line |

The same: c0008 (one tick box beside its line, the box numbers left),
c0039.

### Step 1c, apart — tried and dropped 2026-11-29

Joining rows in `_nested` only where their *printed* boxes overlap,
so rows the page sets one under another keep their own slots: at the
page's height 220 → 192, 30 pages further, none closer. Apart, each
row's drawn height still runs past its slot by what the stylesheet
draws round its ink; joined, those margins had collapsed. So the extra
height in the joined rows is spacing, and step 2 takes it.

### Step 2, spacing — built 2026-11-29, run `P30-2`

**What it does**, on a page drawn top-down:
- **No margin below a part's last block** (`SLOTTED_CSS`, `BELOW_MARGIN`,
  `_closes`): the slot gives the page's gap after the part, and the
  block's `.4em` was added to it.
- **The gap under a Title is the page's** (`_title_gap`): from the
  Title's ink top to the Zone's first placed line, less what the Title's
  line box and the first block draw round their ink. With the house
  `.55em`, the drawn gap ran from 16 px short to 12 px long of the
  page's (deciles over 529 titled Zones); now from 2 px short to 6 px
  long. Not for a Title in a bar or a card, whose padding is drawn.
- **A block's leading is its printed pitch** (`_leading`): the median
  distance between its placed lines' tops, where it is 1.05 to 3 times
  their ink. 907 blocks on 206 pages. Drawn pitch against printed, over
  505 prose Zones: deciles 0.90–1.18 before, 0.94–1.06 now.

**Heights**, against `P30-1b`, one part at a time:

| | at the page's height | named | pages type-fitted | Zones type-fitted |
|---|---|---|---|---|
| `P30-1b` | 220 | 17 | 35 | 230 |
| no last margin | 223 | 15 | 25 | 152 |
| + the Title's gap | 222 | 15 | 25 | 142 |
| + the leading (`P30-2`) | **224** | **14** | **25** | **139** |

c0587 1.11 → 1.00, c0072 1.27 → 1.00, c0551 1.06 → 1.05. The Title's
gap alone makes c0551 3% taller: the page sets more room under its
Titles than the house drew.

**By eye**, against `P30-1b`: every page moved by a few pixels; 28 opened
(the 12 that moved most, the 6 the step was for, a random ten with seed
3002: c0004, c0045, c0179, c0331, c0345, c0493, c0536, invoice_0002,
menu_0012, newsletter_0008). **5 better, none worse, 23 the same.**

| page | | the element |
|---|---|---|
| c0072 | better | the W-9 at the page's proportions, no longer a long column |
| c0587 | better | the four plan cards at their printed sizes, the second row level |
| c0419 | better | the agenda's entries as close together as printed |
| c0407 | better | the lead paragraph in three lines, as printed |
| c0493 | better | the membership card's lines nearer the page |

c0475 the same: a blank band moves from under `Prices effective` to
above it, the Title `HAND TOOLS` drawn far smaller than printed.

### Step 3, width — built 2026-11-29, run `P30-3`

**The trace.** Of the parts drawn in more lines than printed, most are
Titles: a paragraph carries its printed line count (`data-lines`, held
by `FIT_JS`) and a Title carried none, so a Title the house face sets
wider than the page's wrapped and pushed its part down.

**What it does:**
- **A Title's printed lines are counted** (`parser_first.title_lines`,
  `Zone.title_lines`): the type lines of its crop that stand above its
  first placed line.
- **The count is left unread where a band is not surely one line**, so
  no Title is held to fewer lines than it prints:
  - a band taller than `ONE_LINE` 1.9 glyphs. Over the dev pages' 580
    Title bands, one line measures 1.0 to 1.75 glyphs and nothing
    measures 1.8 to 2.1. c0511's `An Evening of Sibelius &` and `Elgar`,
    set touching, are one band of 2.76;
  - a band running on past the first placed line: c0427's `spade`
    touching `Tempered blade with a`.
- **The Title is held to it** (`render._section`): a `data-lines` span in
  its `h2`, which `FIT_JS` brings down until it holds, or reverts.

484 Titles counted, 446 at one line. A count read long holds nothing.

**Heights**, against `P30-2`: 224 at the page's height, the same; the 14
pages the check names, the same. Six pages draw a Title smaller to
hold its lines: c0384 at 0.70, c0285 at 0.80, c0378 at 0.90, c0404 at
0.86, c0529 at 0.90, c0530 at 0.92.

**By eye**, against `P30-2`, the eight pages that moved: **5 better, 1
mixed, 2 the same, none worse.**

| page | | the element |
|---|---|---|
| c0384 | better | `Domande frequenti sull'abbonamento` on one line, as printed |
| c0529 | better | `SISKIN TURNS FIVE` on one line, its card no longer half empty |
| c0530 | better | the induction's title in two lines, as printed, not three |
| c0285 | better | `THE NUTHATCH RETROFIT PROGRAMME` on one line, no longer justified across two |
| c0378 | better | `Camp cooking beyond the noodle` on one line, as printed |
| c0404 | mixed | `Como medimos o índice de refracção` on one line, as printed, but smaller than the two column titles beside it |
| c0317 | same | `3.1` in two lines as printed, the letter's close a few pixels lower |
| c0427 | same | unchanged: the count is left unread |

**Not reached:** table cells drawn in more lines than printed (c0028,
c0066, c0253, c0328) and boxes drawn narrower than printed (c0522,
c0227).

### Step 4, markup — built 2026-11-29, run `P30-3`

**What it does** (`adapter.FENCED`, in `regions_of`): a region of text
between a code block's fences keeps its lines, and the fences go.
Only c0024 among the dev pages has one: three snippets, each drawn
with ```` ```python ```` or ```` ```c ```` above its code and ```` ``` ````
below.

**By eye**: c0024 better: the six lines the page does not print are
gone. One thing left, which this step uncovered: the code, its lines
now all placed, is drawn at its measured size (0.75 for `def f(n):`)
in the page's proportional face, where the page sets it in a mono face.
The reader's fence says it is code, and `looks` measures a face per
page, not per Zone.

## 8. Outcome — 2026-11-29, `H29` to `P30-3`

| run | at the page's height | named | pages type-fitted for height | Zones |
|---|---|---|---|---|
| `H29` (spec 0029) | 217 | 20 | 30 | 242 |
| `P30-1a` beside | 220 | 17 | 36 | 233 |
| `P30-1b` inside | 220 | 17 | 35 | 230 |
| `P30-2` spacing | 224 | 14 | 25 | 139 |
| `P30-3` width, markup | **224** | **14** | 25 | 139, and 5 Titles held to their lines |

By eye, step by step: **24 pages better, 3 mixed, none worse.** 1a 8
better, 2 mixed (c0153's boxes, c0571's chip); 1b 6 better; 2 5
better; 3 5 better, 1 mixed (c0404); 4 1 better (c0024). 1c was tried
and dropped (§7).

**Left**, by what the step-0 measure named:
- **tables whose cells the parser did not place**, so their line count
  cannot be checked: c0079, c0075, c0439; c0008's box numbers, also read
  as cell text;
- **table cells and boxes narrower than printed**: c0028, c0066, c0253,
  c0328; c0522, c0227;
- **code in the page's face**: c0024, a face measured per page;
- **height the render adds in its own margins, outside every row**,
  kept apart from this spec (§1): c0492's rule above its first row
  inside the page frame; c0516, c0187, c0364, c0529.

**Shipped — Alessandro, 2026-11-29: "Ship it".** Next, his word the same
day: spec 0031, the tables — above all those whose cells the parser did
not place.
