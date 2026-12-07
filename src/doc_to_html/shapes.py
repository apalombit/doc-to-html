"""The page's shapes as a layer under its text — spec 0035, step 1.

**Every shape the page draws is drawn once, where and as large as the page
draws it, whatever the text's grouping.** `furniture.find` records each
fill and frame once, on the whole page, with its own box. Drawn through
the parser's grouping — a fill as a Zone's fill, a frame as a Zone's
border, a band as a Zone's top, the page frame as `.doc`'s border — a
shape whose box is not a Zone's took the Zone's shape instead: c0574's
round button drawn across its row, c0398's table frame drawn round its
heading too, c0009's label column not at all (spec 0035, §2).

So on a page the parser read (`furnish.parsed`) the text and its shapes
are two layers. The text is laid out as before. Each shape is anchored
here, offline, to the printed lines it holds: the Cells whose middle lies
inside its box and which lie across inside it, and a Zone's Title where
its line does. A shape holding
none takes the nearest line above it and the nearest below. The render
marks those lines and draws the shape under the text in the browser, once
the text is laid out (`render.SHAPES_JS`), from where its lines were drawn
and the page's distance from its edges to them.

**What is not drawn here:** a shape inside a figure, which is drawn from
its pixels; a fill `looks` draws as a table row's (`Row.fill`, a header's
`Zone.header_fill`), which moves with its cells; a fill inside a printed
line, which is its ink (`_ink_of_a_line`); rules, which stay as `furnish`
draws them; and a shape with no line to anchor to — never guess.
Today's pipeline is untouched: on a page the parser did not read there is
no layer.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import furnish
from .ir import BBox, Cell, Document, Furniture, Kind, RowRole, Zone

SLACK_PX = 1.0
"""How far, in source pixels, a line's middle may stand outside a shape's
box and still be held by it: a box found on the pixels and a line placed
on its ink meet to within a pixel."""

ROW_SPAN = 0.8
"""How much of a table's width a fill runs to be a row's fill, which
`looks` draws with the row (`furnish.SPANNED`'s measure)."""

APART = 60
"""How far apart two colours stand, summed over the channels, to be two
colours: `render.COLOUR_APART`."""

TITLE_EM = 0.95
"""A Title's size in ems of the body where none is measured: the house
Title's, `render.TITLE_EM`."""


@dataclass(frozen=True)
class Line:
    """A printed line a shape is anchored to: a Cell, or a Zone's Title
    (`cell` None, `title` its Zone's index), with its box on the page."""

    box: BBox
    cell: Cell | None = None
    title: int | None = None


@dataclass(frozen=True)
class Shape:
    """One fill or frame the layer draws, and the lines it is placed by:
    those it holds, and the nearest outside it above and below, which it
    never covers. A shape holding none is placed by those two."""

    item: Furniture
    held: tuple[Line, ...] = ()
    above: Line | None = None
    below: Line | None = None


def layer(document: Document) -> list[Shape]:
    """Every fill and frame a parsed page draws, outermost first, each with
    its lines. Empty on a page the parser did not read."""
    drawn = document.furniture + ([document.paper] if document.paper is not None else [])
    if not drawn or not furnish.parsed(document):
        return []
    scale = furnish._scale(document)
    figures = [z.bbox for z in document.zones if z.kind is Kind.FIGURE and z.bbox is not None]
    lines = _lines(document)
    out = []
    for item in drawn:
        if item.kind not in ("fill", "frame"):
            continue
        if any(furnish._holds(figure, item.bbox, scale) for figure in figures):
            continue
        if item.kind == "fill" and item is not document.paper and _a_rows_fill(item, document):
            continue
        held = tuple(line for line in lines if _inside(line.box, item.bbox, scale))
        if item.kind == "fill" and not held and _ink_of_a_line(item.bbox, document, scale):
            continue
        above, below = _beside(item.bbox, lines, scale, across=bool(held))
        if not held and above is None and below is None:
            continue
        out.append(Shape(item, held, above, below))
    return sorted(out, key=lambda shape: -_area(shape.item.bbox))


def _beside(box: BBox, lines: list[Line], scale: furnish._Scale, *,
            across: bool) -> tuple[Line | None, Line | None]:
    """The nearest line wholly above a shape and the nearest wholly below
    it, of those that run across it; for a shape holding no line (`across`
    False), of any where none does."""
    slack = SLACK_PX / scale.y

    def over(line: Line) -> bool:
        return min(line.box.right, box.right) > max(line.box.left, box.left)

    def chosen(candidates: list[Line]) -> list[Line]:
        crossing = [line for line in candidates if over(line)]
        return crossing if crossing or across else candidates

    above = max(chosen([line for line in lines if line.box.bottom <= box.top + slack]),
                key=lambda line: line.box.bottom, default=None)
    below = min(chosen([line for line in lines if line.box.top >= box.bottom - slack]),
                key=lambda line: line.box.top, default=None)
    return above, below


def _lines(document: Document) -> list[Line]:
    """Every placed line the page prints outside its figures: each Cell
    with a box, and each Zone's Title, its box from the Zone's top to just
    above its first entry."""
    scale = furnish._scale(document)
    out = []
    for index, zone in enumerate(document.zones):
        if zone.kind is Kind.FIGURE:
            continue
        cells = _cells(zone)
        out += [Line(cell.bbox, cell=cell) for cell in cells if cell.bbox is not None]
        title = title_box(zone, [c.bbox for c in cells if c.bbox is not None],
                          scale.body / scale.y)
        if title is not None:
            out.append(Line(title, title=index))
    return out


def _cells(zone: Zone) -> list[Cell]:
    cells = [line for block in zone.blocks + zone.extra for line in block.lines]
    cells += [cell for pair in zone.pairs for cell in (pair.label, pair.value)]
    for row in zone.rows:
        for cell in row.cells:
            cells += [cell, *cell.below]
    return cells


def title_box(zone: Zone, entries: list[BBox], body: float) -> BBox | None:
    """Where a Zone's Title line lies: across the Zone, from its top, one
    em of the Title's size deep (`body` the body's size, as a share of the
    page's height), and never past its first entry. None with no Title."""
    if not zone.title or zone.bbox is None:
        return None
    box = zone.bbox
    first = min((b.top for b in entries), default=box.bottom)
    return BBox(box.left, box.top, box.right,
                min(box.top + (zone.title_size or TITLE_EM) * body, max(first, box.top)))


HELD = 0.5
"""How far, in body ems, a line held by a shape may run past either of its
sides: a line is the shape's where its middle lies inside it and it lies
across inside it. c0543's `$19 /mo`, its box running across all three
price cards, is not the middle card's."""


def _inside(line: BBox, shape: BBox, scale: furnish._Scale) -> bool:
    reach = HELD * scale.body / scale.x
    return (furnish._holds(shape, line, scale)
            and line.left >= shape.left - reach and line.right <= shape.right + reach)


def _ink_of_a_line(box: BBox, document: Document, scale: furnish._Scale) -> bool:
    """Whether a fill holding no line lies inside a printed line, its
    middle in the line's box and no taller than it: the line's own ink, a
    display letter or a mark drawn with its words, never a shape. A
    Title's line is the room above its Zone's first entry. c0407's
    `A LÃ VOLTA À SERRA` and c0571's `PICK A PLAN.`, each heavy letter
    found as a fill, were drawn as blots under their titles."""
    slack = SLACK_PX / scale.y
    for zone in document.zones:
        if zone.kind is Kind.FIGURE:
            continue
        cells = [cell.bbox for cell in _cells(zone) if cell.bbox is not None]
        rooms = list(cells)
        if zone.title and zone.bbox is not None:
            first = min((b.top for b in cells), default=zone.bbox.bottom)
            rooms.append(BBox(zone.bbox.left, zone.bbox.top, zone.bbox.right,
                              max(first, zone.bbox.top)))
        for room in rooms:
            if (furnish._holds(room, box, scale)
                    and box.bottom - box.top <= room.bottom - room.top + 2 * slack):
                return True
    return False


def _area(box: BBox) -> float:
    return max(0.0, box.right - box.left) * max(0.0, box.bottom - box.top)


def _apart(one: tuple[int, int, int], other: tuple[int, int, int]) -> int:
    return sum(abs(a - b) for a, b in zip(one, other))


def _a_rows_fill(item: Furniture, document: Document) -> bool:
    """Whether a fill is a table row's that `looks` draws with the row: it
    lies in a table, runs `ROW_SPAN` of its width, and holds a row the
    table fills in its colour."""
    box = item.bbox
    middle = ((box.left + box.right) / 2, (box.top + box.bottom) / 2)
    for zone in document.zones:
        table = zone.frame or zone.bbox
        if zone.kind is not Kind.TABLE or table is None or zone.bbox is None:
            continue
        if not (table.left <= middle[0] <= table.right and table.top <= middle[1] <= table.bottom):
            continue
        if box.right - box.left < ROW_SPAN * (zone.bbox.right - zone.bbox.left):
            continue
        for row in zone.rows:
            fill = row.fill or (zone.header_fill if row.role is RowRole.HEADER else None)
            tops = [c.bbox for c in row.cells if c.bbox is not None]
            if (fill is not None and _apart(fill, item.color) <= APART and tops
                    and all(box.top <= (b.top + b.bottom) / 2 <= box.bottom for b in tops)):
                return True
    return False


def fill_under(shapes: list[Shape], box: BBox,
               colour: tuple[int, int, int] | None = None) -> Furniture | None:
    """The innermost solid or hatched fill the layer draws under `box`'s
    middle — in `colour`, within `APART`, where one is given."""
    middle = ((box.left + box.right) / 2, (box.top + box.bottom) / 2)
    found = None
    for shape in shapes:  # outermost first, so the last found is innermost
        item = shape.item
        if item.kind != "fill":
            continue
        edge = item.bbox
        if not (edge.left <= middle[0] <= edge.right and edge.top <= middle[1] <= edge.bottom):
            continue
        if colour is not None and _apart(item.color, colour) > APART:
            continue
        found = item
    return found


def frame_at(shapes: list[Shape], box: BBox, document: Document) -> Furniture | None:
    """The frame the layer draws as `box`, to within `furnish.EDGE` source
    pixels on each side."""
    scale = furnish._scale(document)
    for shape in shapes:
        if shape.item.kind == "frame" and furnish._same_box(shape.item.bbox, box, scale):
            return shape.item
    return None


def draws(shapes: list[Shape], item: Furniture | None) -> bool:
    """Whether the layer draws this record."""
    return item is not None and any(shape.item is item for shape in shapes)
