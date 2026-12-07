"""The page's skeleton, top-down: its parts before its Zones — spec 0025, step 2 (③a).

GLM-OCR hands over the page's smallest blocks in a learned reading order
and no structure (`docs/glm-ocr.md` §3). Today's adapter builds structure
bottom-up, two blocks at a time (`adapter.groups_of`), and one wrong join
spreads. This reads it the other way: **the page is cut into parts, one
cut at a time, the page first**, from four signals checked against each
other: the boxes the page draws, the lines it draws, the empty gaps
between its blocks, and the parser's reading order.

At each part:

1. **Drawn containers are units.** A frame or fill holding two blocks or
   more (by their centres) is one piece at this level, never cut through,
   and cut again inside (`Part.kind` "box").
2. **The gaps.** Across: a stretch of the part's height no unit reaches.
   Down: a stretch of its width no unit reaches, at least `GUTTER` lines
   wide. Measured on each block's ink (`snapped`): the layout model's
   boxes are generous. Where no gutter is clean, one that a single block
   crosses is a candidate too, the block **lifted** to the side its
   neighbour in the parser's order stands on: a last resort, taken only
   where every clean cut sets blocks against the order, and only where
   the far column runs beside the block (`_beside`, spec 0028). **No cut runs
   through a line the page draws** (spec 0028): a line across the gap
   that parts the blocks on one side of it at least, and runs through
   none, joins what the cut would part (`_Cutter._through_a_line`). A
   drawn box's edges are not such lines (`_loose`), and a line is only
   where its ink runs (`furniture.runs`).
3. **The order chooses.** Each candidate cut is scored by the pairs of
   blocks it sets against the parser's order (a block of the first part
   read after one of the second), as a share of the pairs it makes; the
   fewest wins, the wider gap on a tie. **A cut down must set no more
   pairs against the order than reading the part by position does**:
   rows of label | value read across are never cut into a column of
   labels and a column of values. A cut across is taken even against the
   order: the parser errs locally on 91 of 228 dev pages (spec 0025,
   step 1), and a gap across is the page's. **And a cut across beats the
   order where the part is rows of items** read column by column, each
   row set apart wider than anything inside an item (`_rows_of_items`,
   spec 0027): a grid of cards no box is drawn round.
4. **The roles bind.** At the page, `header` and `number` blocks above
   every other block are its top row and `footer` and `number` blocks
   below every other its bottom row, unless a drawn box holds them with the body; a
   `figure_title` is never set in another column
   than the figure, table or chart it captions.
5. **Stop** at one unit; or where no cut is taken: the part is kept
   **flat** (several blocks, today's grouping inside it) and the reason
   recorded. A run of rows each cut into the same columns, or of columns
   each cut into the same rows, every cell of three blocks or fewer, is a
   **grid** (a form's fields). **So is a run of parts whose blocks fall on
   shared rows and columns** however the order cut them (`_lattice`,
   spec 0028).

Then `check`: every block in exactly one leaf; no two sibling parts
overlapping on the blocks' ink; no column set against the order more
than the position sort; every drawn container of two blocks a part. A
part that fails is kept flat and recorded, so the worst case is today's
grouping. Constants are in lines (`adapter.line_height`), never in pixels.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .adapter import FIGURES, Region, line_height
from .ir import BBox

PAGE_SHARE = 0.80
"""A drawn box covering more of the page than this is the page, not a
container (`adapter.PAGE_SHARE`)."""

GUTTER = 0.5
"""How wide a gap down a part must be, in lines, to part two columns: wider
than the space between two words, so fragments of one printed line part
only where the page sets them apart."""

GRID_CELL = 3
"""The most blocks a cell of a grid holds: a field's number, its label
and its value."""

SLIVER = 0.25
"""How far, in lines, a block's box may run into the top of the block
below and the two still stand one above the other — spec 0027, cause 8:
c0075's schedule, its box 0.04 of a line into the footer line under it,
and c0197's table 0.15 and 0.19 into its two footer parts. With no gap
across, the table was lifted and the footer's right part cut into a lane
beside it, drawn far from its line. Measured over the dev pool, such
overlaps run on with no empty band; this is the least that holds those
two."""

ITEM_GAP = 0.5
"""How much wider, in lines, the gap between two rows of items stands than
any gap inside an item; and how near, in lines, the items of one row start
(spec 0027, cause 1)."""

CAPTIONED = frozenset({"image", "chart", "table", "header_image", "footer_image"})
"""What a `figure_title` captions."""

EDGE = 0.25
"""How near, in lines, a line the page draws runs to a drawn box's edge
to be that edge (`_loose`): the line finder traces a box's sides as lines
too, and joins a row of cards' edges across the gaps between them
(c0427's, 9 pixels apart, one line across the page)."""


@dataclass
class Part:
    """One part of the page: its kind, its box (the union of its blocks' and
    containers' boxes, 0-1 of the picture), the parser's indices of every
    block it holds, in the parser's order, and its parts, in reading order.

    kind: "page", "rows", "columns", "grid", "box" (a drawn container),
    "block" (one of the parser's regions), "flat" (several blocks no cut
    was taken in: today's grouping inside it)."""

    kind: str
    box: BBox
    blocks: tuple[int, ...]
    children: list[Part] = field(default_factory=list)
    drawn: BBox | None = None
    note: str = ""
    items: bool = False
    """A row of items (`_Cutter._rows_of_items`): never a grid."""
    lifted: tuple[int, ...] = ()
    """The block a cut down was taken across, lifted to one side."""

    def walk(self) -> list[Part]:
        out = [self]
        for child in self.children:
            out += child.walk()
        return out

    def describe(self, depth: int = 0) -> str:
        b = self.box
        line = (f"{'  ' * depth}{self.kind} ({b.left:.2f},{b.top:.2f},{b.right:.2f},"
                f"{b.bottom:.2f}) {list(self.blocks)}" + (f"  [{self.note}]" if self.note else "")
                + ("  [items]" if self.items else ""))
        return "\n".join([line] + [c.describe(depth + 1) for c in self.children])


@dataclass
class _Unit:
    """A piece one cut never passes through: a block, or a drawn container
    with what it holds."""

    box: BBox
    blocks: tuple[int, ...]
    drawn: BBox | None = None
    held: list[_Unit] = field(default_factory=list)


def _union(boxes: Sequence[BBox]) -> BBox:
    return BBox(min(b.left for b in boxes), min(b.top for b in boxes),
                max(b.right for b in boxes), max(b.bottom for b in boxes))


def _centre_in(outer: BBox, box: BBox) -> bool:
    x, y = (box.left + box.right) / 2, (box.top + box.bottom) / 2
    return outer.left <= x <= outer.right and outer.top <= y <= outer.bottom


def snapped(regions: Sequence[Region], ink: Any | None) -> dict[int, BBox]:
    """Each region's box drawn in to the ink inside it: the layout model's
    boxes are generous, and two that overlap may stand apart on the page.
    A picture keeps its box; so does a box with no ink in it."""
    out = {r.index: r.box for r in regions}
    if ink is None:
        return out
    mask = np.asarray(ink) > 0
    height, width = mask.shape[:2]
    for region in regions:
        if region.label in FIGURES:
            continue
        b = region.box
        x0, x1 = max(0, int(b.left * width)), min(width, int(np.ceil(b.right * width)))
        y0, y1 = max(0, int(b.top * height)), min(height, int(np.ceil(b.bottom * height)))
        if x1 <= x0 or y1 <= y0:
            continue
        crop = mask[y0:y1, x0:x1]
        rows, cols = np.flatnonzero(crop.any(axis=1)), np.flatnonzero(crop.any(axis=0))
        if rows.size and cols.size:
            out[region.index] = BBox((x0 + cols[0]) / width, (y0 + rows[0]) / height,
                                     (x0 + cols[-1] + 1) / width, (y0 + rows[-1] + 1) / height)
    return out


def _held(box: BBox, block: BBox) -> bool:
    """Whether a drawn box holds a block: its centre inside, or the block
    set on the box's top edge within its width, as a fieldset's legend is
    (c0093's `SIGN HERE`, its centre just above the frame's top rule)."""
    if _centre_in(box, block):
        return True
    return (block.top < box.top < block.bottom and block.left >= box.left
            and block.right <= box.right)


def _containers(regions: Sequence[Region], drawn: Sequence[BBox], boxes: Mapping[int, BBox]
                ) -> tuple[dict[tuple[int, ...], BBox], list[BBox], set[tuple[int, ...]]]:
    """The drawn boxes that hold two blocks or more, by the set they hold
    (the tightest box for each set); those dropped because they cross
    another's set without holding it or being held by it; and, of those
    kept, the ones that are only the outline of a row of single fields'
    boxes, cut as one but never drawn — spec 0027, cause 4: c0153's two
    field boxes a row, each a value, also found as one frame across the
    row and drawn as one box round both values, twice their height. Each
    value keeps its own box (`parser_first.measure`)."""
    every: dict[tuple[int, ...], BBox] = {}
    for box in drawn:
        if (box.right - box.left) * (box.bottom - box.top) >= PAGE_SHARE:
            continue
        held = tuple(sorted(r.index for r in regions if _held(box, boxes[r.index])))
        if not held:
            continue
        area = (box.right - box.left) * (box.bottom - box.top)
        if held not in every or area < _area(every[held]):
            every[held] = box
    held_two = {held: box for held, box in every.items() if len(held) >= 2}
    sets = {held: box for held, box in held_two.items() if not _outline(held, held_two)}
    outlines = {held for held in sets if _outline(held, every)}
    dropped: list[BBox] = []
    for held in sorted(sets, key=len, reverse=True):
        if held not in sets:
            continue
        mine = set(held)
        for other in [o for o in sets if o != held and len(o) <= len(held)]:
            theirs = set(other)
            if mine & theirs and not theirs <= mine:
                dropped.append(sets.pop(other))
    return sets, dropped, outlines & set(sets)


OUTLINE = 0.002
"""How near, as a share of the page, a box's edges stand to the outline of
the boxes inside it to be that outline: a pixel or two on the dev pages."""


def _outline(held: tuple[int, ...], sets: Mapping[tuple[int, ...], BBox]) -> bool:
    """Whether a drawn box is only the outline of the drawn boxes inside it
    — spec 0026, part two (a). Every block it holds is in one of two or
    more boxes inside it, and its edges are theirs: c0427's twelve cards,
    traced as one box round them all, which the page does not draw, and
    a box inside a box is not drawn (spec 0025), so no card was. A frame
    the page draws round a grid stands clear of it. `sets` is the drawn
    boxes by the blocks they hold."""
    box, mine = sets[held], set(held)
    inner = [s for s in sets if set(s) < mine]
    if len(inner) < 2 or {i for s in inner for i in s} != mine:
        return False
    union = _union([sets[s] for s in inner])
    return all(abs(a - b) <= OUTLINE for a, b in
               ((box.left, union.left), (box.top, union.top),
                (box.right, union.right), (box.bottom, union.bottom)))


def _area(box: BBox) -> float:
    return max(0.0, box.right - box.left) * max(0.0, box.bottom - box.top)


def _units(blocks: Sequence[int], sets: Mapping[tuple[int, ...], BBox],
           boxes: Mapping[int, BBox]) -> list[_Unit]:
    """A part's units: its outermost containers, each holding its own, and
    the blocks no container holds. A container holding every block of the
    part is its one unit (a page drawn inside a frame)."""
    mine = set(blocks)
    inside = [s for s in sets if set(s) <= mine]
    outer = [s for s in inside if not any(set(s) < set(o) for o in inside)]
    units = []
    for held in outer:
        drawn = sets[held]
        units.append(_Unit(box=_union([drawn] + [boxes[i] for i in held]), blocks=held,
                           drawn=drawn))
    taken = {i for s in outer for i in s}
    units += [_Unit(box=boxes[i], blocks=(i,)) for i in blocks if i not in taken]
    return units


@dataclass
class _Cut:
    across: bool
    first: list[_Unit]
    second: list[_Unit]
    gap: float
    """In pixels."""
    against: int
    """Pairs of blocks set against the parser's order."""
    lifted: tuple[int, ...] = ()
    ruled: bool = False
    """A line the page draws runs through it (`_Cutter._through_a_line`)."""

    @property
    def share(self) -> float:
        pairs = sum(len(u.blocks) for u in self.first) * sum(len(u.blocks) for u in self.second)
        return self.against / max(pairs, 1)


def _against(first: Sequence[_Unit], second: Sequence[_Unit]) -> int:
    later = [i for u in first for i in u.blocks]
    earlier = [i for u in second for i in u.blocks]
    return sum(1 for a in later for b in earlier if a > b)


def _beside(lifted: _Unit, far: Sequence[_Unit]) -> bool:
    """Whether a block crossing a gutter stands beside the column it is not
    lifted to: a unit of that side runs along part of its height — spec
    0028. A block crossing the gutter between columns that run beside it
    (a figure wider than its column) is in them, and lifted to one side;
    a block nothing on the far side runs beside lies in a band of its own
    across the part, over or under the far column, and a cut across sets
    it apart, even against the parser's order. c0347's closing paragraph,
    the width of both columns under them, and c0317's closing line were
    read before the right column's last lines, lifted into a lane and
    drawn in it, at half their width."""
    box = lifted.box
    return any(min(u.box.bottom, box.bottom) > max(u.box.top, box.top) for u in far)


def _between_drawn(units: Sequence[_Unit], start: float, end: float) -> bool:
    """Whether a gap down from `start` to `end` lies between drawn boxes:
    every unit that reaches it from either side is one. A `GUTTER` keeps
    the words of one printed line together; drawn edges part two boxes
    however close the page sets them — spec 0026, part two (a): c0427's
    twelve cards stand 9 pixels apart, under half a line, and each row of
    four was kept flat, its cards' fields read across the row."""
    edges = [u for u in units if u.box.right == start or u.box.left == end]
    return bool(edges) and all(u.drawn is not None for u in edges)


def _covered(spans: Sequence[tuple[float, float]]) -> float:
    """How much of a line the spans cover, overlaps counted once."""
    total, reach = 0.0, None
    for start, end in sorted(spans):
        if reach is None or start > reach:
            total += end - start
            reach = end
        elif end > reach:
            total += end - reach
            reach = end
    return total


def _loose(rules: Sequence[BBox], drawn: Sequence[BBox], size: tuple[int, int],
           line: float) -> list[tuple[bool, BBox]]:
    """The lines the page draws that are no drawn box's edge, each with
    whether it runs down — spec 0028. A box's sides are already the
    skeleton's signal (its containers); a line along half its length or
    more within `EDGE` lines of drawn boxes' edges is those edges. `rules`
    are `furniture.find`'s, 0-1 of the picture; `line` is in pixels."""
    width, height = size
    out = []
    for rule in rules:
        down = (rule.bottom - rule.top) * height > (rule.right - rule.left) * width
        if down:
            at, start, end = (rule.left + rule.right) / 2, rule.top, rule.bottom
            near = EDGE * line / width
            edges = [(b.top, b.bottom) for b in drawn for x in (b.left, b.right)
                     if abs(x - at) <= near]
        else:
            at, start, end = (rule.top + rule.bottom) / 2, rule.left, rule.right
            near = EDGE * line / height
            edges = [(b.left, b.right) for b in drawn for y in (b.top, b.bottom)
                     if abs(y - at) <= near]
        on = _covered([(max(s, start), min(e, end)) for s, e in edges if e > start and s < end])
        if on < 0.5 * (end - start):
            out.append((down, rule))
    return out


def _by_position(units: Sequence[_Unit], boxes: Mapping[int, BBox]) -> int:
    """Pairs of a part's blocks a top-to-bottom, left-to-right reading sets
    against the parser's order."""
    blocks = sorted((i for u in units for i in u.blocks),
                    key=lambda i: (boxes[i].top, boxes[i].left))
    return sum(1 for n, a in enumerate(blocks) for b in blocks[n + 1:] if a > b)


def _gaps(spans: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """The empty stretches between sorted, merged spans."""
    out = []
    reach = None
    for start, end in sorted(spans):
        if reach is not None and start > reach:
            out.append((reach, start))
        reach = end if reach is None else max(reach, end)
    return out


def _captions(regions: Sequence[Region], boxes: Mapping[int, BBox], line: float
              ) -> dict[int, int]:
    """Each `figure_title` and the figure, table or chart it captions: the
    nearest above or below that it overlaps across."""
    out = {}
    for caption in (r for r in regions if r.label == "figure_title"):
        c = boxes[caption.index]
        best = None
        for other in regions:
            if other.label not in CAPTIONED:
                continue
            o = boxes[other.index]
            shared = min(c.right, o.right) - max(c.left, o.left)
            if shared < 0.5 * min(c.right - c.left, o.right - o.left):
                continue
            gap = max(o.top - c.bottom, c.top - o.bottom)
            if gap <= 2 * line and (best is None or gap < best[0]):
                best = (gap, other.index)
        if best is not None:
            out[caption.index] = best[1]
    return out


class _Cutter:
    def __init__(self, regions: Sequence[Region], boxes: Mapping[int, BBox],
                 sets: Mapping[tuple[int, ...], BBox], size: tuple[int, int],
                 outlines: set[tuple[int, ...]] | None = None,
                 rules: Sequence[tuple[bool, BBox]] = ()) -> None:
        self.boxes = boxes
        self.sets = sets
        self.outlines = outlines or set()
        self.rules = rules
        self.width, self.height = size
        self.line = line_height(regions) * self.height
        self.captions = _captions(regions, boxes, line_height(regions))
        self.ruled = 0
        """Cuts refused in the part last cut for running through a drawn line."""

    # -- candidates ------------------------------------------------------------

    def _through_a_line(self, across: bool, first: Sequence[_Unit], second: Sequence[_Unit],
                        start: float, end: float) -> bool:
        """Whether a line the page draws runs through a cut — spec 0028. It
        crosses the cut's gap and runs along units on both of its sides,
        through none of them, parting one side's units at least, some
        before it and some after: the page joins what the cut would part.
        c0427's cards each draw a rule between the description and the
        CODE, SIZE and FINISH under it; the parser's order cut the
        Secateurs card down into a column of its words and a column of its
        picture and FINISH, and the Dutch hoe card into a column of its
        words and fields and one of its picture, its price apart. A cut
        down meets a line across; a cut across a line down. A line through
        a block (a table's rule joined across two tables) parts nothing."""
        for down, rule in self.rules:
            if down != across:
                continue
            if across:
                lo, hi, at = rule.top, rule.bottom, (rule.left + rule.right) / 2
            else:
                lo, hi, at = rule.left, rule.right, (rule.top + rule.bottom) / 2
            if not (lo < start and hi > end):
                continue
            sides = [self._met(side, across, at, (lo, hi)) for side in (first, second)]
            if all(s is not None for s in sides) and any(sides):
                return True
        return False

    def _met(self, side: Sequence[_Unit], across: bool, at: float,
             along: tuple[float, float]) -> bool | None:
        """How a line at `at`, running along `along`, meets a side's
        units: None where it runs along none of them or through one;
        else whether it parts them, one wholly before it and one wholly
        after. A drawn box is one unit, and a line through it parts
        nothing at this level: c0096's two checklist cards, a rule under
        each item at the same height in both, each pair found as one
        line across the gap between the cards."""
        before = after = False
        for unit in side:
            b = unit.box
            first, last = (b.left, b.right) if across else (b.top, b.bottom)
            reach = (b.top, b.bottom) if across else (b.left, b.right)
            if reach[1] <= along[0] or reach[0] >= along[1]:
                continue
            if first < at < last:
                return None
            before = before or last <= at
            after = after or first >= at
        if not (before or after):
            return None
        return before and after

    def _cuts(self, units: list[_Unit]) -> list[_Cut]:
        cuts = self._candidates(units)
        kept = [c for c in cuts if not c.ruled]
        self.ruled = len(cuts) - len(kept)
        return kept

    def _candidates(self, units: list[_Unit]) -> list[_Cut]:
        cuts = []
        sliver = SLIVER * self.line / self.height
        for across in (True, False):
            scale = self.height if across else self.width

            def span(u: _Unit, across: bool = across) -> tuple[float, float]:
                if across:
                    return (u.box.top, max(u.box.top, u.box.bottom - sliver))
                return (u.box.left, u.box.right)
            for start, end in _gaps([span(u) for u in units]):
                if (not across and (end - start) * scale < GUTTER * self.line
                        and not _between_drawn(units, start, end)):
                    continue
                if across and (end - start) * scale < 1:
                    continue
                first = [u for u in units if span(u)[1] <= start]
                second = [u for u in units if span(u)[0] >= end]
                cuts.append(_Cut(across, first, second, (end - start) * scale,
                                 _against(first, second),
                                 ruled=self._through_a_line(across, first, second, start, end)))
            if across or len(units) < 3:
                continue
            for lifted in units:
                if lifted.drawn is not None:
                    continue
                rest = [u for u in units if u is not lifted]
                for start, end in _gaps([span(u) for u in rest]):
                    if (end - start) * scale < GUTTER * self.line:
                        continue
                    if not (lifted.box.left < start and lifted.box.right > end):
                        continue
                    first = [u for u in rest if span(u)[1] <= start]
                    second = [u for u in rest if span(u)[0] >= end]
                    if not first or not second:
                        continue
                    mine = self._side(lifted, first, second)
                    if not _beside(lifted, second if mine else first):
                        continue
                    (first if mine else second).append(lifted)
                    cuts.append(_Cut(False, first, second, (end - start) * scale,
                                     _against(first, second), lifted=lifted.blocks,
                                     ruled=self._through_a_line(False, first, second,
                                                                start, end)))
        return cuts

    def _side(self, unit: _Unit, first: list[_Unit], second: list[_Unit]) -> bool:
        """Whether a lifted block goes with the first side: the side its
        neighbour in the parser's order stands on, the block before it
        first."""
        me = unit.blocks[0]
        left = {i for u in first for i in u.blocks}
        right = {i for u in second for i in u.blocks}
        before = [i for i in left | right if i < me]
        if before:
            return max(before) in left
        after = [i for i in left | right if i > me]
        if after:
            return min(after) in left
        x = (unit.box.left + unit.box.right) / 2
        return x < (_union([u.box for u in second]).left)

    def _rows_of_items(self, units: Sequence[_Unit], cuts: Sequence[_Cut]) -> _Cut | None:
        """The widest gap across, where the part is rows of items read
        column by column — spec 0027, cause 1. c0384's four questions, two
        a row, no box drawn round them: the parser reads 1 and 3, then 2
        and 4, so the cut down set nothing against the order and won, each
        column was drawn as a lane of its own, and the second row was
        staggered. A gap two columns of text share by chance must never be
        taken while the gutter between them stands (spec 0025, step 1), so
        the gap across wins only where the part is cut, at every gap across
        within `ITEM_GAP` of the widest and at every gutter, into cells
        that are each an item:
        - every cell holds two blocks or more: never a lone heading, label
          or value torn from what it heads; and one holds more than a
          field's `GRID_CELL`: cells all of a field's size are a form's
          grid, read column by column as `_grids` reads them (c0493's
          dates under their labels);
        - every gap across inside a cell is `ITEM_GAP` narrower than the
          narrowest gap between rows, as the page sets its items apart;
        - each row's cells start within `ITEM_GAP` of each other."""
        across = [c for c in cuts if c.across]
        down = [c for c in cuts if not c.across and not c.lifted]
        if not across or not down:
            return None
        slack = ITEM_GAP * self.line
        widest = max(across, key=lambda c: c.gap)
        rows = [c for c in across if c.gap >= widest.gap - slack]
        tops = sorted(min(u.box.top for u in c.second) for c in rows)
        lefts = sorted(min(u.box.left for u in c.second) for c in down)
        cells: dict[tuple[int, int], list[_Unit]] = {}
        for unit in units:
            row = sum(1 for y in tops if unit.box.top >= y)
            column = sum(1 for x in lefts if unit.box.left >= x)
            cells.setdefault((row, column), []).append(unit)
        if len(cells) != (len(tops) + 1) * (len(lefts) + 1):
            return None
        sizes = [sum(len(u.blocks) for u in cell) for cell in cells.values()]
        if min(sizes) < 2 or max(sizes) <= GRID_CELL:
            return None
        inner = max(((end - start) * self.height for cell in cells.values()
                     for start, end in _gaps([(u.box.top, u.box.bottom) for u in cell])),
                    default=0.0)
        if inner > min(c.gap for c in rows) - slack:
            return None
        for row in range(len(tops) + 1):
            starts = [min(u.box.top for u in cells[(row, column)])
                      for column in range(len(lefts) + 1)]
            if (max(starts) - min(starts)) * self.height > slack:
                return None
        return widest

    def _parts_captions(self, cut: _Cut) -> bool:
        """Whether a cut down sets a caption in another column than its figure."""
        if cut.across:
            return False
        first = {i for u in cut.first for i in u.blocks}
        second = {i for u in cut.second for i in u.blocks}
        return any((c in first and f in second) or (c in second and f in first)
                   for c, f in self.captions.items())

    # -- the cut ---------------------------------------------------------------

    def part(self, units: list[_Unit], drawn: BBox | None = None) -> Part:
        blocks = tuple(sorted(i for u in units for i in u.blocks))
        box = _union([u.box for u in units] + ([drawn] if drawn else []))
        if drawn is not None:
            inner = self.part(units) if len(units) > 1 else self._leaf(units[0])
            return Part("box", box, blocks, [inner],
                        drawn=None if blocks in self.outlines else drawn)
        if len(units) == 1:
            return self._leaf(units[0])
        # A lifted block is a last resort: only where every clean cut sets
        # blocks against the order (a figure straddling two columns' gutter).
        cuts = sorted(self._cuts(units),
                      key=lambda c: (c.share > 0, bool(c.lifted), c.share, -c.gap))
        position = _by_position(units, self.boxes)
        refused = ["through a drawn line"] * min(self.ruled, 1)
        for cut in cuts:
            if self._parts_captions(cut):
                refused.append("a caption from its figure")
                continue
            if not cut.across and cut.against > position:
                refused.append(f"down against the order ({cut.against} > {position})")
                continue
            items = None if cut.across else self._rows_of_items(units, cuts)
            cut = items or cut
            kind = "rows" if cut.across else "columns"
            children = []
            for side in (cut.first, cut.second):
                child = self.part(side)
                # Each row of items, cut down into its items, is no grid:
                # c0187's two tables, each under its title, are not one.
                child.items = child.items or (items is not None and child.kind == "columns")
                children += child.children if child.kind == kind and not child.note else [child]
            note = f"lifted {list(cut.lifted)}" if cut.lifted else ""
            return Part(kind, box, blocks, children, note=note, lifted=cut.lifted)
        return Part("flat", box, blocks,
                    note="no cut" + (f": {refused[0]}" if refused else ""))

    def _leaf(self, unit: _Unit) -> Part:
        if unit.drawn is not None:
            inner = _units(unit.blocks, {s: b for s, b in self.sets.items()
                                         if set(s) < set(unit.blocks)}, self.boxes)
            return self.part(inner, drawn=unit.drawn)
        return Part("block", unit.box, unit.blocks)


def _grids(part: Part, across: float, down: float) -> None:
    """A run of rows each cut into the same columns, every cell of
    `GRID_CELL` blocks or fewer, is a grid; so is a run of columns each cut
    into the same rows (c0511's four fields, read column by column).
    `across` and `down` are a line's height as a share of the page's width
    and of its height: a column's cells start or end within half a line of
    each other, and so do a row's, as a form's fields do (c0511's `Venue`
    is read with its label, `Date` without: their tops differ, their feet
    meet); two lists side by side, their items wrapped differently, do not
    (c0511's ADMISSION and GETTING HERE)."""
    for child in part.children:
        _grids(child, across, down)
    if part.kind not in ("rows", "columns") or len(part.children) < 2 or part.items:
        return
    inner = "columns" if part.kind == "rows" else "rows"
    runs = part.children
    if not all(r.kind == inner and len(r.children) == len(runs[0].children) >= 2 for r in runs):
        return
    if any(len(cell.blocks) > GRID_CELL for r in runs for cell in r.children):
        return
    slack = 0.5 * (across if inner == "columns" else down)
    for n in range(len(runs[0].children)):
        cells = [r.children[n].box for r in runs]
        starts = [c.left if inner == "columns" else c.top for c in cells]
        ends = [c.right if inner == "columns" else c.bottom for c in cells]
        if min(max(starts) - min(starts), max(ends) - min(ends)) > slack:
            return
    part.kind = "grid"


def _cells_only(part: Part) -> bool:
    """Whether a part may join a lattice: its blocks cut into rows and
    columns only, never a drawn box, a flat part or a row of items."""
    return (part.kind in ("block", "rows", "columns", "grid") and not part.items
            and all(_cells_only(c) for c in part.children))


def _lattice(run: Sequence[Part], boxes: Mapping[int, BBox], across: float,
             down: float) -> Part | None:
    """A run of parts whose blocks the page sets as one grid of rows and
    columns, as a grid; None where it does not — spec 0028, class 4.

    A form's fields: c0493's six dates under their labels, three a row,
    were cut by the parser's order into a row of labels, a row of dates
    and a third row cut down, its first column apart from a grid of the
    other two; c0045's fields likewise. Each piece was drawn by its own
    measure, a value under the wrong label.

    The blocks' tops fall into rows, each row's within half a line of its
    first, and no block runs into the row under it; their lefts into
    columns, likewise; no cell holds more than `GRID_CELL` blocks, and no
    cell runs into the next one in its row. Two rows hold two cells at
    least, and every part of the run holds one such row: a heading over
    the fields, or a line under them, is not one of them. **The grid opens
    and closes on such a row, and most of its rows are such rows**: two
    columns of lines or paragraphs whose first lines happen to stand level
    are not one (c0305's letterhead and the letter under it, c0522's two
    columns of terms, c0347's address beside its reference lines, a
    lane's last line drawn across the page). A grid the check would
    refuse (`problems`) is not made."""
    if not all(_cells_only(p) for p in run) or (len(run) == 1 and run[0].kind != "columns"):
        return None
    blocks = sorted({i for p in run for i in p.blocks}, key=lambda i: (boxes[i].top, i))
    rows: list[list[int]] = []
    for i in blocks:
        if rows and boxes[i].top - boxes[rows[-1][0]].top <= 0.5 * down:
            rows[-1].append(i)
        else:
            rows.append([i])
    if len(rows) < 2:
        return None
    tops = [boxes[row[0]].top for row in rows]
    if any(boxes[i].bottom > below for row, below in zip(rows, tops[1:]) for i in row):
        return None
    edges: list[float] = []
    for left in sorted(boxes[i].left for i in blocks):
        if not edges or left - edges[-1] > 0.5 * across:
            edges.append(left)
    # Each block's column: the last edge at or left of it.
    column = {i: max(n for n, e in enumerate(edges) if e <= boxes[i].left) for i in blocks}
    if len(edges) < 2:
        return None
    out = []
    wide = 0
    across_of: set[int] = set()
    for row in rows:
        cells: dict[int, list[int]] = {}
        for i in row:
            cells.setdefault(column[i], []).append(i)
        if any(len(c) > GRID_CELL for c in cells.values()):
            return None
        order = sorted(cells)
        for a, b in zip(order, order[1:]):
            if max(boxes[i].right for i in cells[a]) > min(boxes[i].left for i in cells[b]):
                return None
        wide += len(order) > 1
        if len(order) > 1:
            across_of.update(row)
        parts = []
        for n in order:
            held = tuple(sorted(cells[n]))
            parts.append(Part("block" if len(held) == 1 else "flat",
                              _union([boxes[i] for i in held]), held))
        out.append(Part("columns", _union([p.box for p in parts]),
                        tuple(sorted(i for p in parts for i in p.blocks)), parts))
    if (wide < 2 or 2 * wide < len(rows) or len(out[0].children) < 2
            or len(out[-1].children) < 2
            or any(not set(p.blocks) & across_of for p in run)):
        return None
    grid = Part("grid", _union([p.box for p in out]), tuple(sorted(blocks)), out)
    if any(problems(p, boxes) for p in [grid, *out]):
        return None
    return grid


def _lattices(part: Part, boxes: Mapping[int, BBox], across: float, down: float) -> None:
    """Each run of a part's children that is one grid of fields, made one
    (`_lattice`): the longest run from each child, a child alone too."""
    for child in part.children:
        _lattices(child, boxes, across, down)
    kids = part.children
    stacked = part.kind in ("rows", "page")
    out: list[Part] = []
    start = 0
    while start < len(kids):
        ends = range(len(kids), start, -1) if stacked else [start + 1]
        for end in ends:
            grid = _lattice(kids[start:end], boxes, across, down)
            if grid is not None:
                out.append(grid)
                start = end
                break
        else:
            out.append(kids[start])
            start += 1
    part.children = out


def skeleton(regions: Sequence[Region], drawn: Sequence[BBox] = (), ink: Any | None = None,
             size: tuple[int, int] = (1000, 1000), rules: Sequence[BBox] = ()) -> Part:
    """The page's parts, top-down. `drawn` is every box the page draws
    (`parser_first.containers`); `ink` the page's content ink, rules
    removed and fills read against their own ground; `size` the picture's
    width and height, which turn the boxes' shares into pixels; `rules`
    the lines the page draws (`furniture.find`'s), which no cut runs
    through (spec 0028)."""
    boxes = snapped(regions, ink)
    sets, dropped, outlines = _containers(regions, drawn, boxes)
    loose = _loose(rules, drawn, size, line_height(regions) * size[1]) if regions else []
    cutter = _Cutter(regions, boxes, sets, size, outlines, loose)
    every = [r.index for r in regions]
    page = BBox(0.0, 0.0, 1.0, 1.0)
    if not every:
        return Part("page", page, ())
    edges = ("header", "header_image", "footer", "footer_image", "number")
    body = [r for r in regions if r.label not in edges]
    top = min((boxes[r.index].top for r in body), default=1.0)
    foot = max((boxes[r.index].bottom for r in body), default=0.0)
    # A drawn box holding a body block keeps its page-edge blocks with it.
    boxed = {i for s in sets if any(r.index in s and r.label not in edges for r in regions)
             for i in s}
    heads = [r.index for r in regions if r.label in ("header", "header_image", "number")
             and boxes[r.index].bottom <= top and r.index not in boxed]
    feet = [r.index for r in regions if r.label in ("footer", "footer_image", "number")
            and boxes[r.index].top >= foot and r.index not in boxed and r.index not in heads]
    middle = [i for i in every if i not in heads and i not in feet]
    rows = [cutter.part(_units(group, sets, boxes)) for group in (heads, middle, feet) if group]
    root = Part("page", _union([p.box for p in rows]), tuple(sorted(every)), rows)
    root.note = f"{len(dropped)} drawn boxes crossing another dropped" if dropped else ""
    _lattices(root, boxes, cutter.line / size[0], cutter.line / size[1])
    _grids(root, cutter.line / size[0], cutter.line / size[1])
    return check(root, regions, boxes, sets)


# ---- the check ------------------------------------------------------------------

def problems(part: Part, boxes: Mapping[int, BBox], sliver: float = 0.0) -> list[str]:
    """What is wrong with one part's own cut: two of its parts overlapping
    on their blocks' ink, or a column set against the order more than
    reading by position. Rows may overlap by `sliver`, the share of the
    page's height `SLIVER` lines make."""
    found = []
    if part.kind in ("rows", "columns", "grid"):
        spans = [_union([boxes[i] for i in c.blocks]) for c in part.children]
        lifted = "lifted" in part.note
        slack = sliver if part.kind == "rows" else 0.0
        for n, a in enumerate(spans):
            for b in spans[n + 1:]:
                if (not lifted and min(a.right, b.right) > max(a.left, b.left)
                        and min(a.bottom, b.bottom) > max(a.top, b.top) + slack):
                    found.append("two parts overlap")
        if part.kind == "columns":
            units = [_Unit(box=s, blocks=c.blocks) for s, c in zip(spans, part.children)]
            against = sum(_against(units[n:n + 1], units[m:m + 1])
                          for n in range(len(units)) for m in range(n + 1, len(units)))
            if against > _by_position(units, boxes):
                found.append("columns against the order")
    return found


def check(root: Part, regions: Sequence[Region], boxes: Mapping[int, BBox],
          sets: Mapping[tuple[int, ...], BBox]) -> Part:
    """The skeleton checked: each failing part kept flat, the reason
    recorded. Every block in exactly one leaf, and every drawn container of
    two blocks a part, or the page itself is flat."""
    sliver = SLIVER * line_height(regions)

    def mend(part: Part) -> Part:
        wrong = problems(part, boxes, sliver)
        if wrong:
            return Part("flat", part.box, part.blocks, note="check: " + ", ".join(sorted(set(wrong))))
        part.children = [mend(c) for c in part.children]
        return part

    root = mend(root)
    leaves = [i for p in root.walk() if not p.children for i in p.blocks]
    every = sorted(r.index for r in regions)
    if sorted(leaves) != every:
        return Part("flat", root.box, root.blocks, note="check: a block not in exactly one leaf")
    held = {p.blocks for p in root.walk() if p.kind == "box"}
    flat = [p for p in root.walk() if p.kind == "flat"]
    for blocks in sets:
        if blocks not in held and not any(set(blocks) <= set(f.blocks) for f in flat):
            root.note = (root.note + "; " if root.note else "") + f"container {list(blocks)} not a part"
    return root
