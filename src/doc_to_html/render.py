"""IR -> one self-contained HTML file, with the IR embedded inside it.

The HTML is a derived artifact and is never hand-edited: a re-render overwrites
it. Corrections live in the IR and are applied here at render time, so the body
shows the corrected value while the IR retains what each Engine actually read.

This must tolerate an incomplete IR. Drafts are rendered partway through a
Conversion so a human can see the output converging on the Source Image, so a
Zone that has been detected but not yet extracted renders as a skeleton rather
than raising.
"""

from __future__ import annotations

import html
import json
import math
import re
import unicodedata
from collections import Counter
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from enum import Enum
from functools import lru_cache
from itertools import groupby
from statistics import median
from typing import Any, Callable, Sequence

from . import furnish, shapes as shapes_module
from .adapter import AMOUNT, ENGINE
from .locate import cells_of
from .looks import TWO_SIZES
from .ir import (BBox, Block, Cell, CellState, Document, Flow, Furniture, Kind,
                 Look, Pair, Reading, Region, Role, Row, RowRole, Run, Style, Zone)
from .probes import is_numeric
from .wire import MARKS, bands_from_boxes, under_holders

STYLESHEET = """
:root { --ink:#1a1a1a; --muted:#666; --rule:#e0e0e0; --shade:#f4f4f4;
        --page-bg:#fff; --accent:inherit;
        --flag:#b45309;
        --link:#0645ad; --mark-bg:#fff2a8; }
@media (prefers-color-scheme: dark) {
  :root { --ink:#e8e8e8; --muted:#9a9a9a; --rule:#333; --shade:#1e1e1e;
          --page-bg:#111;
          --flag:#fbbf24;
          --link:#7aa7ff; --mark-bg:#5a4a12; }
}
body { font:16px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
       color:var(--ink); background:var(--page-bg); margin:0; padding:2rem 1rem; }
.doc { max-width:52rem; margin:0 auto; }
/* Inline runs. `<a>` carries no href — nothing read off the page says where a
   link goes — so it needs styling of its own to read as one. */
a { color:var(--link); text-decoration:underline; }
code { font-family:ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
       font-size:0.92em; }
mark { background:var(--mark-bg); color:inherit; padding:0 0.15em; }
.band { display:flex; gap:2rem; align-items:flex-start;
        margin-bottom:1.75rem; flex-wrap:wrap; }
.band > * { flex:1 1 12rem; min-width:0; }
/* A `columns` Region: its lanes side by side, each read top to bottom and as
   wide as the page draws it. Spec 0008, step 2. */
.columns { display:flex; gap:2rem; align-items:flex-start; margin-bottom:1.75rem; }
.lane { min-width:0; }
.lane > :last-child { margin-bottom:0; }
/* A rectangle the page draws round a run of Zones in one lane, drawn once
   round the run. Spec 0011, step 1a — see `rhythm.frames`. */
.frame { border:1px solid var(--rule); border-radius:4px; margin-bottom:1.75rem; }
/* One Zone of a Continuation, holding its own margins, so the gap drawn before it is
   the page's and not that gap collapsed into a paragraph's. Spec 0011, 1b. */
.cont { display:flow-root; }
/* A `grid` Region: its Zones by row and by lane, never wrapped. Spec 0010, B1. */
.grid { display:grid; column-gap:2rem; row-gap:1.75rem; align-items:start;
        margin-bottom:1.75rem; }
.grid > * { min-width:0; }
/* A label column in a lane takes at most half of it. A lane is narrower than
   the page, and `cv_0013`'s `Chartered Engineer, Engineers Ireland (2019)`
   sized the `auto` track to the whole sidebar, leaving `Reg. no. 11408` a
   sliver that `anywhere` broke after every letter — N4's fault, in a lane. */
.columns dl.pairs { grid-template-columns:fit-content(50%) 1fr; }
.zone-header { font-size:1.05em; }
.zone-footer { color:var(--muted); font-size:.875em; }
h1 { font-size:1.6em; margin:0 0 .35em; letter-spacing:.01em; }
section.boxed { border:1px solid var(--rule); border-radius:4px; overflow:hidden; }
section.filled { border-radius:4px; overflow:hidden; }
h2.zone-title { font-size:.95em; font-weight:600; margin:0; padding:.55em 0; }
h2.zone-title.barred { padding:.55em .9em; }
section.boxed > h2.zone-title, section.filled > h2.zone-title { padding:.55em .9em; }
.zone-body { padding:0; }
section.boxed > .zone-body, section.filled > .zone-body { padding:.9em; }
section.boxed > .zone-body > .table-wrap,
section.filled > .zone-body > .table-wrap { margin:-.9em; }
section.filled.grounded > h2.zone-title { padding:.55em 0; }
section.filled.grounded > .zone-body { padding:0; }
section.filled.grounded > .zone-body > .table-wrap { margin:0; }
blockquote { margin:.6em 0 .3em 1.5em; }
p.attribution { color:var(--muted); font-size:.85em; margin:0 0 .4em; }
ul { margin:0 0 .4em; padding-left:1.3em; }
.zone-header ul { display:flex; flex-wrap:wrap; gap:1.1rem;
                  list-style:none; padding:0; }
p { margin:0 0 .4em; }
dl.pairs { display:grid; grid-template-columns:auto 1fr; gap:.15em .75em; margin:0; }
/* A long unbreakable value must wrap, not be hidden. `section.filled` and
   `section.boxed` both set `overflow:hidden` to keep a fill inside its own
   rounded corner, so anything wider than the Zone is silently cut off in the
   screenshot — recall says the text is present and the picture does not
   contain it. `cv_0013`'s sidebar was the corpus's one case: the `auto` track
   sized itself to `ines.halloran@fempost.example`, which has no break
   opportunity, giving the Zone a 368px content width inside a 256px box.
   `anywhere` rather than `break-word` because only `anywhere` lowers the
   min-content width the grid track is measured from. Measured 2026-09-25 over
   all fifteen: corpus `clipped` 1 -> 0, `beside_agreement` +0.0033,
   `alignment_agreement` +0.0019, ratchet clean, and `cv_0013`'s height_ratio
   1.77 -> 2.14, which is the wrapped address taking the lines it needs. */
dl.pairs dt, dl.pairs dd { overflow-wrap:anywhere; }
/* A label with no value is not in the label column. Left there, the `auto`
   track sizes itself to it as if a value stood beside it, and the `1fr` track
   gets what is left: `catalogue_0015`'s `Suffolk pattern, 265 mm, beeswax` took
   the whole card and `each`, the next line's value, was broken after every
   letter by the `anywhere` above. Across both columns it sizes neither, so the
   label column is as wide as the labels that have values. N4, 2026-10-10. */
dl.pairs dt.alone { grid-column:1 / -1; }
dl.pairs dt.alone + dd { display:none; }
dl.pairs dt { color:var(--muted); }
/* A pairs Zone whose lines the page sets centred or flush right: each pair a
   line, label beside value, so the line can sit where the page sets it. */
dl.pairs.lines { display:block; }
dl.pairs.lines dt, dl.pairs.lines dd { display:inline; }
dl.pairs dd { margin:0; }
.zone-summary dl.pairs dd { font-weight:600; text-align:right; }
.table-wrap { overflow-x:auto; }
table { border-collapse:collapse; width:100%; }
th, td { padding:.45em .6em; text-align:left; border-bottom:1px solid var(--rule); }
thead th { background:var(--shade); font-weight:600; }
td.num, th.num { text-align:right; font-variant-numeric:tabular-nums; }
tfoot td:last-child { text-align:right; }
tfoot td { font-weight:600; border-top:2px solid var(--rule); border-bottom:none; }
figure.omitted { margin:0; border:1px dashed var(--rule); border-radius:3px;
                 min-height:3rem; display:flex; align-items:center;
                 justify-content:center; color:var(--muted); font-size:.8em; }
figure.omitted figcaption { padding:.5em; text-align:center; }
.mark { display:inline-block; border:2px solid var(--flag); color:var(--flag);
        padding:.15em .6em; border-radius:3px; font-weight:600; letter-spacing:.08em; }
.disputed { cursor:help; }
.corrected { border-bottom:2px solid var(--rule); cursor:help; }
.skeleton { background:repeating-linear-gradient(135deg, var(--shade),
            var(--shade) 6px, transparent 6px, transparent 12px);
            border:1px dashed var(--rule); min-height:2.5rem; border-radius:3px; }
"""


def render(document: Document, *, title: str | None = None) -> str:
    """Render the IR to a complete, self-contained HTML document."""
    parsed = furnish.parsed(document)
    face = _SANS.set(PARSED_SANS if parsed else OWN_FACE["sans"])
    display = _DISPLAY.set(_page(document).body if parsed and document.style is not None
                           and document.style.face not in FACE_CSS else None)
    slots = _SLOTS.set(frozenset(_shared(document)) if parsed else None)
    drawn = shapes_module.layer(document)
    layer = _LAYER.set(drawn)
    marks = _MARKS.set(_marks(drawn, document))
    grounds = _GROUNDS.set([])
    try:
        body = _body(document)
        framed = _page_frame(document)
        under = _layer(document, drawn, _GROUNDS.get())

        heading = title or _infer_title(document) or "Document"
        return (
            "<!doctype html>\n"
            '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{html.escape(heading)}</title>\n"
            f"<style>{STYLESHEET}</style>\n"
            f"{_style_css(document)}"
            f"{f'<style>{SHAPES_CSS}</style>' if under else ''}"
            f"</head>\n<body{_height(document)}>\n"
            f'<div class="doc"{framed}>\n{under}{"".join(filter(None, body))}\n</div>\n'
            f"{FIT_JS + HEIGHT_JS if parsed else ''}"
            f"{SHAPES_JS if under else ''}"
            f"{_embedded_ir(document)}\n</body>\n</html>\n"
        )
    finally:
        _GROUNDS.reset(grounds)
        _MARKS.reset(marks)
        _LAYER.reset(layer)
        _SANS.reset(face)
        _DISPLAY.reset(display)
        _SLOTS.reset(slots)


@dataclass(frozen=True)
class _Page:
    """What a gap read off the page is measured in — spec 0011, step 1a.

    `y` and `x` are source pixels per unit of a normalised box, and `body` the
    size the body is drawn at. The render is laid out in the source's pixels
    — `Style.body_px` is scaled from the rectified image to the source's
    width — so a gap measured on the page is drawn at that many CSS pixels.
    """

    y: float
    x: float
    body: float


def _page(document: Document) -> _Page:
    source = document.source
    wide = source.rectified_width or source.width
    tall = source.rectified_height or source.height
    # Spec 0012, G5: a photographed page is drawn at its paper's share of the
    # picture, so its type and its gaps are that share of what they would be
    # across the whole picture. `Style.body_px` is measured as if the paper
    # filled it.
    share = source.paper.right - source.paper.left if source.paper is not None else 1.0
    across = source.width * share
    scale = across / wide if wide else 1.0
    body = (document.style.body_px * share if document.style is not None
            and document.style.body_px else 16.0)
    return _Page(y=tall * scale, x=float(across), body=body)


ABOVE_INK = {"p": 0.31, "h1": 0.39, "table": 0.75, "dl": 0.31, "title": 0.88,
             "li": 0.31}
BELOW_INK = {"p": 0.62, "h1": 0.53, "table": 0.72, "dl": 0.25, "li": 0.22}
"""How far the stylesheet's boxes reach past their ink, in ems — measured.

Spec 0011, step 1a draws the page's own gap between two rows: the gap
between their ink, less what CSS adds round the ink on each side. The spec
probed it as one figure, 1.3 body ems for a paragraph over a paragraph. It
was re-measured on 2026-10-12, each element alone in headless Chrome with this
stylesheet, at 13 and 16px, from the first inked row to the box above and
from the last to the box below, margins included: a paragraph 0.31 above and
0.62 below, so 0.93 rather than 1.3; a heading 0.39 and 0.53 of its own size
(0.62 and 0.85 at the house 1.6em); a table 0.75 and 0.72; a pairs list
0.31 and 0.25; a Zone Title 0.88 of its own size above; a list item, inside
a list, 0.31 and 0.22. So the figure is subtracted per side, by what each
row opens and closes with.
"""

BELOW_MARGIN = {"p": 0.4, "h1": 0.35}
"""What of `BELOW_INK` is the block's own margin below — `p`'s and
`ul`'s `.4em`, `h1`'s `.35em` of its own size — which a page drawn
top-down does not draw after a part's last block (`SLOTTED_CSS`),
so `_closes` leaves it out there."""

FILLED_PAD = 0.9
"""`section.filled > .zone-body`'s padding, in ems: a titled Zone with a fill
of its own reaches this much further below its ink."""


def _opens(zone: Zone) -> float:
    """What the stylesheet draws above a Zone's first ink, in ems of the body."""
    if zone.title:
        return ABOVE_INK["title"] * (zone.title_size or 0.95)
    if zone.kind is Kind.TABLE:
        return ABOVE_INK["table"]
    if zone.kind is Kind.PAIRS:
        return ABOVE_INK["dl"]
    if zone.kind is Kind.FIGURE:
        return 0.0
    first = zone.blocks[0] if zone.blocks else None
    if first is not None and first.kind == "heading":
        return ABOVE_INK["h1"] * (first.size or 1.6)
    return ABOVE_INK["p"]


def _closes(zone: Zone, *, plain: bool = False) -> float:
    """What the stylesheet draws below a Zone's last ink, in ems of the body."""
    padded = FILLED_PAD if (zone.title and zone.fill is not None
                            and not zone.boxed and not plain) else 0.0
    if zone.kind is Kind.TABLE:
        return BELOW_INK["table"] + padded
    if zone.kind is Kind.PAIRS:
        # A Zone drawn as fields ends on its last box or rule, which is ink.
        drawn = any(pair.marks for pair in zone.pairs)
        return (0.0 if drawn else BELOW_INK["dl"]) + padded
    if zone.kind is Kind.FIGURE:
        return padded
    last = zone.blocks[-1] if zone.blocks else None
    slotted = _SLOTS.get() is not None
    if last is not None and last.kind == "heading":
        own = BELOW_INK["h1"] - (BELOW_MARGIN["h1"] if slotted else 0.0)
        return own * (last.size or 1.6) + padded
    return BELOW_INK["p"] - (BELOW_MARGIN["p"] if slotted else 0.0) + padded


def _own_frame(zone: Zone) -> bool:
    """Whether the Zone is drawn as its own card, so its edge is its frame's.

    **On a parsed page, only a frame no other Zone is drawn in**
    (`_SLOTS`). A frame several Zones share is drawn once round them
    (`_framed`); measured as each one's own edge, it padded c0040's four
    answer boxes 464 px down from their section's top, and set each one's
    place on the page at the section's."""
    shared = _SLOTS.get()
    return (zone.boxed and zone.frame is not None
            and (shared is None or zone.frame not in shared))


def _top(zone: Zone, page: _Page) -> float | None:
    """Where the Zone's drawn box begins on the page, in source pixels."""
    if _own_frame(zone):
        assert zone.frame is not None
        return zone.frame.top * page.y
    if zone.bbox is None:
        return None
    return zone.bbox.top * page.y - _opens(zone) * page.body


def _bottom(zone: Zone, page: _Page, *, plain: bool = False) -> float | None:
    """Where the Zone's drawn box ends on the page, in source pixels."""
    if _own_frame(zone):
        assert zone.frame is not None
        return zone.frame.bottom * page.y
    if zone.bbox is None:
        return None
    return zone.bbox.bottom * page.y + _closes(zone, plain=plain) * page.body


def _px(value: float) -> str:
    return f"{_whole(value)}px"


def _whole(value: float) -> str:
    """A length in whole CSS pixels, never below none."""
    return f"{max(0.0, value):.0f}"


def _index(document: Document, zone: Zone) -> int:
    """The Zone's place in the Document, by identity."""
    return next((i for i, z in enumerate(document.zones) if z is zone), -1)


def _line(item: Furniture, page: _Page, side: str | None = "top") -> str:
    """A rule or frame the page draws, as the border on `side` of the
    element it belongs to — all four for None — at its own width, style and
    colour. Spec 0012, G3a; see `furnish`."""
    style = item.style if item.style in ("dashed", "dotted", "double") else "solid"
    width = max(3 if style == "double" else 1, round(item.thickness * page.x))
    edge = "border" if side is None else f"border-{side}"
    return f"{edge}:{width}px {style} {_rgb(item.color)}"


def _strip(item: Furniture, page: _Page) -> str:
    """One rule drawn on its own: its border, or a dashed one's dashes at the
    period the page draws them, which a CSS dashed border does not keep."""
    if item.style == "dashed" and item.period:
        width = max(1, round(item.thickness * page.x))
        period = item.period * page.x
        return (f"height:{width}px;background:repeating-linear-gradient(90deg,"
                f"{_rgb(item.color)} 0 {period / 2:.1f}px,transparent "
                f"{period / 2:.1f}px {period:.1f}px)")
    return _line(item, page)


def _hatching(item: Furniture, page: _Page, prop: str = "background") -> str:
    """A hatched fill's two colours in stripes, at its angle and period. The
    period is measured along a row of pixels; a gradient's runs across its
    stripes, at 45 degrees to the row."""
    period = (item.period or 0.0) * page.x / math.sqrt(2) or 12.0
    half = period / 2
    return (f"{prop}:repeating-linear-gradient({item.angle or 45}deg,"
            f"{_rgb(item.color)} 0 {half:.1f}px,"
            f"{_rgb(item.second or item.color)} {half:.1f}px {period:.1f}px)")


def _middle(item: Furniture) -> float:
    return (item.bbox.top + item.bbox.bottom) / 2


def _span(zones: Sequence[Zone]) -> tuple[float, float] | None:
    """How far across the page a stack's Zones reach — what a rule drawn
    between them is measured against."""
    boxes = [zone.bbox for zone in zones if zone.bbox is not None]
    if not boxes:
        return None
    return min(b.left for b in boxes), max(b.right for b in boxes)


FULL = 0.02
"""How near each end of its stack, as a share of the stack's width, a rule
reaches to be drawn the stack's full width."""


def _rule_lines(rules: Sequence[Furniture], page: _Page,
                span: tuple[float, float] | None, below: float | None,
                after: float | None = None) -> list[str]:
    """Rules between two rows of a stack, top to bottom, each line at the
    height the page draws it: the rules beside one another on one line —
    `certificate_0021`'s two signature lines — drawn as one. `below` is where
    the next row starts, in source pixels, and `after`, where given, where
    the row above ends."""
    lines: list[list[Furniture]] = []
    for rule in sorted(rules, key=lambda r: r.bbox.top):
        if lines and rule.bbox.top <= max(r.bbox.bottom for r in lines[-1]):
            lines[-1].append(rule)
        else:
            lines.append([rule])
    out = []
    for at, line in enumerate(lines):
        bottom = max(r.bbox.bottom for r in line) * page.y
        following = lines[at + 1] if at + 1 < len(lines) else None
        to = (min(r.bbox.top for r in following) * page.y
              if following is not None else below)
        above = (_px(min(r.bbox.top for r in line) * page.y - after)
                 if after is not None and not at else "0")
        margin = (f"margin:{above} 0 {_px(to - bottom)}" if to is not None
                  else f"margin-top:{above}" if above != "0" else "")
        out.append(_rule_line(line, page, span, margin))
    return out


def _rule_line(line: list[Furniture], page: _Page,
               span: tuple[float, float] | None, margin: str) -> str:
    left = span[0] if span else min(r.bbox.left for r in line)
    right = span[1] if span else max(r.bbox.right for r in line)
    wide = max(right - left, 1e-6)
    pieces = sorted(line, key=lambda r: r.bbox.left)
    if (len(pieces) == 1 and pieces[0].bbox.left <= left + FULL * wide
            and pieces[0].bbox.right >= right - FULL * wide):
        style = ";".join(part for part in (_strip(pieces[0], page), margin) if part)
        return f'<div class="separator" style="{style}"></div>'
    parts = []
    cursor = left
    for rule in pieces:
        start, end = max(rule.bbox.left, cursor), min(rule.bbox.right, right)
        if end <= start:
            continue
        parts.append(f'<div style="margin-left:{(start - cursor) / wide * 100:.2f}%;'
                     f'width:{(end - start) / wide * 100:.2f}%;{_strip(rule, page)}"></div>')
        cursor = end
    return f'<div class="separator rules"{_styled(margin)}>{"".join(parts)}</div>'


def _held(document: Document) -> BBox | None:
    """What `.doc` holds inside a page frame: the Zones, and the frames the
    render draws round them (`_framed`).

    **Spec 0013 step 2.** `certificate_0021` draws a second frame inside
    its page frame. `.doc` was padded from the page frame to the Zones and
    as wide as them, and the inner frame, a row inside `.doc`, padded from
    itself to the Zones again: the gap counted twice left 360 of 1000 px
    for the text, and the page was drawn portrait. Padded to the inner
    frame and as wide as it, the gap is counted once, by the inner frame."""
    boxes = [zone.bbox for zone in document.zones if zone.bbox is not None]
    return _union(boxes + list(_shared(document))) \
        if boxes else None


def _height(document: Document) -> str:
    """The page's height in the render's pixels, on `<body>`, for
    `HEIGHT_JS`: on a page drawn top-down (`_SLOTS`) whose margins are the
    page's (`_measure`). A photographed page's is its picture's, the paper
    drawn at its place in it."""
    if (_SLOTS.get() is None or document.page_px is None or document.style is None
            or not any(zone.bbox is not None for zone in document.zones)):
        return ""
    tall = (document.source.height if document.source.paper is not None
            else _page(document).y)
    return f' data-height="{_whole(tall)}"'


def _page_frame(document: Document) -> str:
    """The frame the page draws round everything, as `.doc`'s border, with
    the space the page leaves inside it — `certificate_0021` — to what it
    holds (`_held`)."""
    frame = furnish.anchor(document).page
    inside = _held(document)
    if frame is None or inside is None:
        return ""
    page = _page(document)
    width = max(1, round(frame.thickness * page.x))
    box = frame.bbox
    padding = (f"padding:{_px((inside.top - box.top) * page.y - width)} "
               f"{_px((box.right - inside.right) * page.x - width)} "
               f"{_px((box.bottom - inside.bottom) * page.y - width)} "
               f"{_px((inside.left - box.left) * page.x - width)}")
    border = _transparent(frame, page) if _layer_draws(frame) else _line(frame, page, None)
    return f' style="{border};{padding}"'


_LAYER: ContextVar[list[shapes_module.Shape]] = ContextVar("_LAYER", default=[])
"""On a page the parser read, the shapes drawn as a layer under its text
(`shapes.layer`, spec 0035, step 1); empty on any other — set by
`render`."""

_MARKS: ContextVar[dict[object, str]] = ContextVar("_MARKS", default={})
"""Each line a shape of the layer is placed by, and the shapes it places:
a Cell by `id`, a Zone's Title by `("title", index)`, each to the tokens
`_cell` and `_section` mark it with (`data-s`, `_anchored`) — the shape's number for
a line it holds, `a` and `b` before it for its line above and below."""

_GROUNDS: ContextVar[list[tuple[str, str]]] = ContextVar("_GROUNDS", default=[])
"""The fills a parsed page's grouping still paints, because no record of
the layer draws them — a Zone's, a shared frame's, a lane's, a Title
bar's (`style.chrome`'s) — each with the token of the element that holds
it and its paint: drawn in the layer on that element's box (`_grounded`),
so no fill painted in the text's flow covers a shape of the layer."""

EDGE_PX = 2.0
"""How near, in source pixels, a shape stands to the page's edge to run to
the render's edge (`SHAPES_JS`)."""


def _marks(drawn: list[shapes_module.Shape], document: Document) -> dict[object, str]:
    """Each line a shape is placed by, to the attributes `_anchored` marks
    it with: the shapes' tokens (`data-s`), the line's middle on the page,
    in source pixels (`data-m`), and, for a line a fill holds with no ink
    of its own measured, an ink readable on the innermost fill holding it
    (`_readable_on`): the fill replaces its Zone's as the line's ground.
    A measured ink is the page's, printed on that fill, and is kept: c0187's
    white `$3,893.88` on its violet bar. A line its row's or its Zone's
    own fill lies under, nearer than the shape's, keeps their ink: c0571's
    `GO BLAZE` on its yellow button inside the navy card, and c0374's
    yellow strip of a row under its navy band, were set light."""
    page = _page(document)
    house = document.style.ink if document.style is not None else None
    zone_of = {id(cell): zone for zone in document.zones for cell in shapes_module._cells(zone)}
    row_fill = {id(cell): fill for zone in document.zones for row in zone.rows
                if (fill := row.fill or (zone.header_fill if row.role is RowRole.HEADER
                                         else None)) is not None
                for cell in row.cells}
    out: dict[object, list[str]] = {}
    middle: dict[object, float] = {}
    ground: dict[object, tuple[tuple[int, int, int], tuple[int, int, int] | None] | None] = {}
    for number, shape in enumerate(drawn):  # outermost first: the last fill is innermost
        for prefix, lines in (("", shape.held), ("a", (shape.above,)), ("b", (shape.below,))):
            for line in lines:
                if line is None:
                    continue
                key: object = id(line.cell) if line.cell is not None else ("title", line.title)
                out.setdefault(key, []).append(f"{prefix}{number}")
                middle[key] = (line.box.top + line.box.bottom) / 2 * page.y
                if prefix == "" and shape.item.kind == "fill" and shape.item.style != "hatched":
                    own = (line.cell.look.color if line.cell is not None
                           and line.cell.look is not None else None)
                    zone = (document.zones[line.title] if line.title is not None
                            else zone_of.get(id(line.cell)))
                    if line.title is not None:
                        own = document.zones[line.title].title_color
                    nearer = row_fill.get(id(line.cell))
                    if (nearer is None and zone is not None and zone.bbox is not None
                            and shapes_module._area(zone.bbox)
                            < shapes_module._area(shape.item.bbox)):
                        nearer = zone.fill
                    if (nearer is not None
                            and shapes_module._apart(nearer, shape.item.color) > COLOUR_APART):
                        ground[key] = None  # its row's or Zone's own fill, nearer
                    else:
                        ground[key] = (shape.item.color, own)
    marked = {}
    for key, tokens in out.items():
        attrs = f'data-s="{" ".join(tokens)}" data-m="{middle[key]:.1f}"'
        under = ground.get(key)
        if under is not None and under[1] is None:
            # A line's own ink is the page's, printed on this fill: kept.
            readable = _readable_on(under[0], house)
            if readable is not None:
                attrs += f' style="color:{_rgb(readable)}"'
        marked[key] = attrs
    return marked


def _anchored(key: object, markup: str) -> str:
    """`markup` in a span the layer finds it by, where a shape is placed
    by this line (`_MARKS`)."""
    marked = _MARKS.get().get(key)
    return f'<span {marked}>{markup}</span>' if marked else markup


def _grounded(paint: str) -> str:
    """A fill no record of the layer draws, drawn in the layer on the box
    of the element this marks (`_GROUNDS`): the attribute that marks it."""
    grounds = _GROUNDS.get()
    token = f"g{len(grounds)}"
    grounds.append((token, paint))
    return f' data-g="{token}"'


def _layer(document: Document, drawn: list[shapes_module.Shape],
           grounds: Sequence[tuple[str, str]] = ()) -> str:
    """The shapes as a layer under the text, outermost first, each with the
    page's box and the boxes of the lines it is placed by, in source
    pixels, for `SHAPES_JS` to place once the text is laid out. '' where
    the page draws none."""
    if not drawn and not grounds:
        return ""
    page = _page(document)
    paper = document.source.paper
    ox = paper.left * document.source.width if paper is not None else 0.0
    oy = paper.top * document.source.height if paper is not None else 0.0

    def px(box: BBox) -> list[float]:
        return [box.left * page.x, box.top * page.y, box.right * page.x, box.bottom * page.y]

    def numbers(values: list[float]) -> str:
        return " ".join(f"{value:.1f}" for value in values)

    ground = document.style.page_bg if document.style is not None else (255, 255, 255)
    parts = []
    for number, shape in enumerate(drawn):
        item = shape.item
        box = px(item.bbox)
        attrs = [f'data-k="{number}"', f'data-box="{numbers(box)}"']
        if shape.held:
            attrs.append(f'data-ink="{numbers(px(_union([line.box for line in shape.held])))}"')
        edges = "".join(side for side, near in (
            ("l", box[0]), ("t", box[1]), ("r", page.x - box[2]), ("b", page.y - box[3]))
            if near <= EDGE_PX)
        if edges:
            attrs.append(f'data-edge="{edges}"')
        if item.kind == "frame":
            attrs.append("data-frame")
            paint = _line(item, page, None)
        elif item.style == "hatched":
            paint = _hatching(item, page)
        else:
            paint = f"background:{_rgb(item.color)}"
            if item.disc:
                paint += ";border-radius:50%"
                if item.ring is not None and item.second is not None:
                    gap, width = item.ring[0] * page.x, (item.ring[0] + item.ring[1]) * page.x
                    paint += (f";box-shadow:0 0 0 {_px(gap)} {_rgb(ground)},"
                              f"0 0 0 {_px(width)} {_rgb(item.second)}")
        parts.append(f'<div {" ".join(attrs)} style="{paint}"></div>')
    parts += [f'<div data-k="{token}" data-on="{token}" style="{paint}"></div>'
              for token, paint in grounds]
    origin = f' data-ox="{ox:.1f}" data-oy="{oy:.1f}"' + (" data-paper" if paper is not None else "")
    return f'<div class="shapes" aria-hidden="true"{origin}>{"".join(parts)}</div>\n'


SHAPES_CSS = (".doc { position:relative; z-index:0; }"
              " .shapes { position:absolute; left:0; top:0; width:0; height:0; z-index:-1; }"
              " .shapes > div { position:absolute; box-sizing:border-box; visibility:hidden; }")
"""The layer under the text: `.doc` its stacking context, so a shape
paints over the page's ground and under every line (spec 0035, step 1)."""

SHAPES_JS = """<script>
window.addEventListener('load', function () {
  var layer = document.querySelector('.doc > .shapes');
  if (!layer) return;
  var doc = layer.parentElement, root = document.documentElement;
  function nums(v) { return (v || '').split(' ').filter(Boolean).map(Number); }
  function lines(selector) {
    var out = [], found = document.querySelectorAll(selector),
        dx = window.scrollX, dy = window.scrollY;
    for (var i = 0; i < found.length; i++) {
      var rects = Array.prototype.filter.call(found[i].getClientRects(),
                                              function (r) { return r.width > 0 && r.height > 0; });
      if (!rects.length) continue;
      var first = rects[0], last = rects[rects.length - 1], l = Infinity, r = -Infinity;
      rects.forEach(function (q) { l = Math.min(l, q.left); r = Math.max(r, q.right); });
      out.push({mid: +found[i].getAttribute('data-m'), l: l + dx, r: r + dx,
                top: [first.top + dy, first.bottom + dy], foot: [last.top + dy, last.bottom + dy]});
    }
    return out;
  }
  var d = doc.getBoundingClientRect(),
      x0 = d.left + window.scrollX + doc.clientLeft, y0 = d.top + window.scrollY + doc.clientTop,
      ox = +layer.getAttribute('data-ox') || 0, oy = +layer.getAttribute('data-oy') || 0,
      edge = layer.hasAttribute('data-paper')
        ? {l: x0, t: y0, r: x0 + doc.clientWidth, b: y0 + doc.clientHeight}
        : {l: 0, t: 0, r: root.clientWidth,
           b: Math.max(root.scrollHeight, document.body.scrollHeight)};
  var all = Array.prototype.slice.call(layer.children), area = [];
  for (var i = 0; i < all.length; i++) {
    var s = all[i], k = s.getAttribute('data-k'), on = s.getAttribute('data-on');
    if (on) {
      var el = document.querySelector('[data-g="' + on + '"]');
      if (!el) continue;
      var g = el.getBoundingClientRect();
      s.style.left = (g.left + window.scrollX - x0) + 'px';
      s.style.top = (g.top + window.scrollY - y0) + 'px';
      s.style.width = g.width + 'px'; s.style.height = g.height + 'px';
      s.style.borderRadius = getComputedStyle(el).borderRadius;
      s.style.visibility = 'visible';
      area.push([g.width * g.height, i, s]);
      continue;
    }
    var box = nums(s.getAttribute('data-box')),
        l = ox + box[0], r = ox + box[2], t, b,
        held = lines('[data-s~="' + k + '"]');
    if (held.length) {
      var ink = nums(s.getAttribute('data-ink')), up = held[0], down = held[0],
          left = Infinity, right = -Infinity;
      held.forEach(function (h) {
        var high = h.top[0] - up.top[0], deep = h.foot[1] - down.foot[1];
        if (high < -1 || (high <= 1 && h.mid < up.mid)) up = h;
        if (deep > 1 || (deep >= -1 && h.mid > down.mid)) down = h;
        left = Math.min(left, h.l); right = Math.max(right, h.r);
      });
      var half = (up.top[1] - up.top[0]) / 2, low = (down.foot[1] - down.foot[0]) / 2,
          aside = Math.max(0, ink[0] - box[0]);
      t = up.top[0] - Math.max(0, up.mid - half - box[1]);
      b = down.foot[1] + Math.max(0, box[3] - down.mid - low);
      l = left - aside;
      r = Math.max(l + (box[2] - box[0]),
                   right + Math.min(aside, Math.max(0, box[2] - ink[2])));
      var over = lines('[data-s~="a' + k + '"]'), under = lines('[data-s~="b' + k + '"]');
      if (over.length) t = Math.min(up.top[0], Math.max(t, over[0].foot[1]));
      if (under.length) b = Math.max(down.foot[1], Math.min(b, under[0].top[0]));
    } else {
      var above = lines('[data-s~="a' + k + '"]'), below = lines('[data-s~="b' + k + '"]'),
          tall = box[3] - box[1];
      if (above.length) {
        var a = above[0].foot;
        t = (a[0] + a[1]) / 2 + (box[1] - above[0].mid); b = t + tall;
        if (below.length) b = Math.max(t, Math.min(b, below[0].top[0]));
      } else if (below.length) {
        var w = below[0].top;
        b = (w[0] + w[1]) / 2 - (below[0].mid - box[3]); t = b - tall;
      } else { t = oy + box[1]; b = oy + box[3]; }
    }
    var at = s.getAttribute('data-edge') || '';
    if (at.indexOf('l') >= 0) l = edge.l;
    if (at.indexOf('r') >= 0) r = edge.r;
    if (at.indexOf('t') >= 0) t = edge.t;
    if (at.indexOf('b') >= 0) b = edge.b;
    s.style.left = (l - x0) + 'px'; s.style.top = (t - y0) + 'px';
    s.style.width = Math.max(0, r - l) + 'px'; s.style.height = Math.max(0, b - t) + 'px';
    s.style.visibility = 'visible';
    area.push([Math.max(0, r - l) * Math.max(0, b - t), i, s]);
  }
  area.sort(function (p, q) {
    return p[2].hasAttribute('data-frame') - q[2].hasAttribute('data-frame')
      || q[0] - p[0] || p[1] - q[1];
  });
  area.forEach(function (p) { layer.appendChild(p[2]); });
});
</script>
"""
"""Spec 0035, step 1: each shape of the layer placed from where the text
was drawn, after `FIT_JS` and `HEIGHT_JS`. **Top and bottom from its
first and last lines as drawn** — c0012's council line, drawn under the
form's number its page sets beside it, is the band's last — and the
page's distance from their middles to its edges, less half the drawn
line, so the shape holds the
line whole: a line's box on the page may be taller than its ink (c0219's
`OBJECTIVE`, its box 33 px in a 28 px band), its middle is where it is
printed. **It never covers a line it does not hold**: it stops at the
nearest line outside it above and below, as drawn (c0112's header band,
the account holder's line drawn closer under it than printed). **Left and right from its lines' drawn extent** and the page's
distance from its edges to them, as wide as the page draws it at least:
a column of text drawn a little right of where the page sets it (c0009's
forms) takes its frames and fills with it. Past a line drawn further
right than the page sets it, the shape keeps no more room than on its
left: c0012's `ZONE C2`, set flush right in its card, took the page's
70 px past it and its frame into the next card. A shape holding no line sits
at the page's distance below its line above's middle, never past its
line below; one at the page's edge runs to the render's edge (the
paper's, on a photographed page). A fill no record draws (`_GROUNDS`) is
drawn on its element's box. Then every fill is painted largest first,
so the one inside another is over it, and every frame over the fills:
probe_quiz's Instructions box, its grey fill and its frame one box, lost
its frame under its fill."""


def _layer_fill(box: BBox | None, colour: tuple[int, int, int] | None) -> bool:
    """Whether the layer draws a fill in `colour` under `box`'s middle, so
    nothing grouped round it paints it again."""
    return (box is not None and colour is not None
            and shapes_module.fill_under(_LAYER.get(), box, colour) is not None)


def _layer_frame(box: BBox | None, document: Document) -> bool:
    """Whether the layer draws a frame as `box`."""
    return box is not None and shapes_module.frame_at(_LAYER.get(), box, document) is not None


def _layer_draws(item: Furniture | None) -> bool:
    return shapes_module.draws(_LAYER.get(), item)


def _transparent(item: Furniture, page: _Page) -> str:
    """A frame the layer draws, kept as the border's width alone: the
    element's place is as before and nothing is painted twice."""
    width = max(3 if item.style == "double" else 1, round(item.thickness * page.x))
    return f"border:{width}px solid transparent"


@dataclass
class _Row:
    """One row of a stack — a band, a region, a frame — with where the page
    draws it, so the stack can put the page's gap after it."""

    cls: str
    inner: str
    zones: list[Zone]
    top: float | None
    bottom: float | None
    style: list[str] = field(default_factory=list)
    box: BBox | None = None
    """The box a frame row is drawn round (`_framed`)."""
    attrs: str = ""
    """Attributes of its own: the mark of a fill drawn in the layer on its
    box (`_grounded`)."""

    def markup(self, margin: float | None = None, slot: float | None = None) -> str:
        """The row, followed by `margin`: the page's distance from its
        bottom to whatever the stack draws next.

        **Or, on a parsed page, holding its `slot`** (`_SLOTS`, `_slots`):
        at least as tall as the page's distance from its top to what comes
        next, with no margin. The next row then starts where the page
        starts it, whatever the row's own content adds up to: type that
        runs longer than printed uses up the gap below it before it pushes
        anything down, and a row drawn shorter leaves the page's room. The
        house margin is never drawn there.

        **A row that draws a box holds the box's own size, the rest of its
        slot a margin** (`_draws`): a frame, a fill, a row of cards or a
        lane its rule runs down would otherwise draw its border or ground
        across the page's gap below it — c0071's first box, its border
        stretched down to the second's.

        **The slot is written beside it** (`data-slot`), and a box's own
        size (`data-extent`), for `HEIGHT_JS`: where a row above runs past
        its slot, the rows under it give up their room before anything is
        pushed down — their gap, never a box's own size."""
        style = list(self.style)
        data = ""
        if slot is not None and self._draws() and self.top is not None \
                and self.bottom is not None:
            extent = self.bottom - self.top
            style.append(f"min-height:{_px(extent)};box-sizing:border-box;"
                         f"margin-bottom:{_px(slot - extent)}")
            data = f' data-slot="{_whole(slot)}" data-extent="{_whole(extent)}"'
        elif slot is not None:
            style.append(f"min-height:{_px(slot)};box-sizing:border-box;margin-bottom:0")
            data = f' data-slot="{_whole(slot)}"'
        elif margin is not None:
            style.append(f"margin-bottom:{_px(margin)}")
        elif _SLOTS.get() is not None:
            style.append("margin-bottom:0")
        attribute = f' style="{";".join(style)}"' if style else ""
        return f'<div class="{self.cls}"{attribute}{data}{self.attrs}>{self.inner}</div>'

    def _draws(self) -> bool:
        """Whether the row draws something a taller box would stretch: a
        frame or a fill of its own, lanes or units stretched to its height."""
        return (self.cls in ("frame", "filled")
                or any(part.startswith(("background", "border", "align-items:stretch"))
                       for part in self.style)
                or "stretch" in self.inner)


def _shared(document: Document) -> set[BBox]:
    """The frames more than one Zone is drawn inside — see `rhythm.frames` —
    and every box drawn round a Zone's frame (`Zone.within`, spec 0028)."""
    counts = Counter(zone.frame for zone in document.zones
                     if zone.frame is not None)
    return ({frame for frame, count in counts.items() if count > 1}
            | {box for zone in document.zones for box in zone.within})


def _chain(zone: Zone, shared: set[BBox]) -> list[BBox]:
    """The boxes `_framed` draws round a Zone, outermost first: those round
    its frame, and its frame where other Zones share it."""
    return [box for box in (*zone.within, zone.frame) if box is not None and box in shared]


def _ground(zones: list[Zone]) -> tuple[int, int, int] | None:
    """The fill a frame's Zones stand on, which the frame paints: the one
    most of them carry. A Zone of another fill paints its own — spec 0013
    step 3a, `pricing_0017`'s Team card, white, with its `Start a 14-day
    trial` button blue. Where all carry one fill, as `darkdeck_0009`'s
    OPEN RISKS panel, it is that one."""
    ranked = Counter(zone.fill for zone in zones).most_common()
    if not ranked or ranked[0][0] is None or (len(ranked) > 1
                                               and ranked[1][1] == ranked[0][1]):
        return None
    return ranked[0][0]


def _plain(document: Document, shared: set[BBox]) -> set[int]:
    """The Zones a shared frame paints: those standing on its ground."""
    grounds = {frame: _ground([z for z in document.zones if z.frame == frame])
               for frame in shared}
    return {id(zone) for zone in document.zones
            if zone.frame in shared and (zone.fill is None
                                         or zone.fill == grounds[zone.frame])}


def _units(zones: list[Zone]) -> list[list[Zone]]:
    """`zones` with each Continuation gathered into one unit, at its first member's
    place, members top to bottom — see `rhythm.groups`."""
    runs: dict[int, list[Zone]] = {}
    out: list[list[Zone]] = []
    for zone in zones:
        if zone.group is None:
            out.append([zone])
            continue
        if zone.group not in runs:
            runs[zone.group] = []
            out.append(runs[zone.group])
        runs[zone.group].append(zone)
    for unit in out:
        unit.sort(key=lambda z: z.bbox.top if z.bbox is not None else 0.0)
    return out


def _unit_box(unit: list[Zone]) -> BBox | None:
    boxes = [zone.bbox for zone in unit if zone.bbox is not None]
    if not boxes:
        return None
    return BBox(min(b.left for b in boxes), min(b.top for b in boxes),
                max(b.right for b in boxes), max(b.bottom for b in boxes))


def _band(units: list[list[Zone]], document: Document, page: _Page,
          plain: set[int], span: tuple[float, float] | None = None) -> _Row:
    """One row of side-by-side units. **A unit set flush right with others
    beside it** shrinks to its content and is pushed to the row's end, so the
    unit before it takes the room the page gives it — `Q3 2026 · INTERNAL`
    beside `Platform review`, `Account` beside the statement's title. **Each
    unit starts as far below the row's top as the page starts it**, so
    `Q3 2026 · INTERNAL` stands level with the Title beside it and `2021 —
    present` with its job, not with the heading above it. **Each unit takes
    the lane the page gives it** across `span`, the row's reach on the page
    (`_lanes`, spec 0015, 3a). **Side-by-side units the page sets as one
    grid are drawn as one** (`_one_grid`, spec 0016, step 2)."""
    starts = [_top(unit[0], page) for unit in units]
    known = [t for t in starts if t is not None]
    first = min(known) if known else None
    lanes = _lanes(units, document, span)
    after = (_after(units, document, span) if _SLOTS.get() is not None
             else [0.0] * len(units))
    exact = _SLOTS.get() is not None and bool(lanes) and lanes[0] is not None

    def width(share: float, room: float) -> str:
        # Spec 0036: as wide as the page draws it, the page's room after it.
        if exact:
            return (f"flex:0 0 {(share - room) * 100:.2f}%;box-sizing:border-box;"
                    f"margin-right:{room * 100:.2f}%")
        return f"flex:{share * 100:.1f} 1 0"

    runs = dict(_one_grid(units, document))
    indent = _indent_in_row(units[0], document, page, span) if units else 0.0
    # Spec 0028: a unit after a rule down the row's gutter runs the row's
    # height, so the rule does, starting its type as far down by padding.
    drawn = furnish.anchor(document) if document.furniture else None
    # Not one a rule is drawn under: stretched, it would draw the rule low.
    ruled = ({id(document.zones[index]) for index in drawn.dividers
              if index not in drawn.bottoms} if drawn is not None else set())
    stretched = {position for position, unit in enumerate(units)
                 if id(unit[0]) in ruled and not unit[0].boxed and unit[0].fill is None}
    setting_right = len(units) > 1 and len(units[-1]) == 1 and units[-1][0].align == "right"
    parts = []
    position = 0
    while position < len(units):
        end = runs.get(position, position + 1)
        begun = [t for t in starts[position:end] if t is not None]
        extra = []
        if position in stretched:
            extra.append("align-self:stretch")
        if first is not None and begun and min(begun) - first >= 1:
            down = "padding-top" if position in stretched else "margin-top"
            extra.append(f"{down}:{_px(min(begun) - first)}")
        if position == 0 and indent:
            extra.append(_indented(indent, lanes, end, span, page))
        if end - position > 1:
            shares = [share for share in lanes[position:end] if share is not None]
            if len(shares) == end - position:
                extra.append(width(sum(shares), after[end - 1]))
            parts.append(_grid_unit([unit[0] for unit in units[position:end]], document,
                                    ";".join(extra)))
            position = end
            continue
        unit = units[position]
        # Spec 0028, §11: on a parsed page a row never wraps, so the unit
        # set flush right, sized to its content, could take the whole row
        # from those beside it (c0409's chip squeezed to nothing by its
        # one-line title); each of them keeps the width the page prints.
        if (position < len(units) - 1 and setting_right and _SLOTS.get() is not None
                and span is not None and (box := _unit_box(unit)) is not None):
            share = (box.right - box.left) / max(span[1] - span[0], 1e-6)
            extra.append(f"min-width:{min(share, 1.0) * 100:.1f}%")
        if (len(units) > 1 and position == len(units) - 1
                and len(unit) == 1 and unit[0].align == "right"):
            extra.append("flex:0 1 auto;margin-left:auto")
        elif (lane := lanes[position]) is not None:
            extra.append(width(lane, after[position]))
        parts.append(_unit(unit, document, page,
                           plain=id(unit[0]) in plain, extra=";".join(extra)))
        position = end
    zones = [zone for unit in units for zone in unit]
    tops = known
    bottoms = [b for unit in units
               if (b := _bottom(unit[-1], page, plain=id(unit[0]) in plain
                                or _on_its_ground(unit[-1], document)))
               is not None]
    return _Row("band", "".join(parts), zones,
                min(tops) if tops else None, max(bottoms) if bottoms else None,
                style=["column-gap:0"] if exact else [])


def _indent_in_row(unit: list[Zone], document: Document, page: _Page,
                   span: tuple[float, float] | None) -> float:
    """How far, as a share of the page, a row's first unit stands in from
    the row's left edge where the page sets it in — spec 0017, 1a. Zero
    where it starts within `ALIGN_SLACK` of the edge, and for a unit set
    centred or flush right, whole or by its Blocks (`_block_aligns`),
    which `text-align` places — `paper_0018`'s centred title, pushed in
    by its own centring, wrapped a word early — or inside a frame other
    Zones share, which `_framed` pads to it. **Not for a list**: its box
    starts at its marker or at its text as the detector drew it, and the
    stylesheet draws the marker — `sample_semantic_0005`'s second and
    third bullets, a Zone of their own boxed from their text, stood in
    from the first.

    `ticket_0020`'s teal strip and its wordmark run to the paper's edge,
    so the main pane's row starts there; the field grid under them was
    drawn against the card's edge, where the page sets it 22px in."""
    box = _extent(unit, document)
    if span is None or box is None or any(
            zone.kind is Kind.LIST or zone.align in TEXT_ALIGN
            or any(set_to != "left" for set_to in _block_aligns(zone, document).values())
            for zone in unit):
        return 0.0
    shared = _shared(document)
    if any(zone.frame in shared for zone in unit):
        return 0.0
    inset = box.left - span[0]
    return inset if inset * page.x > ALIGN_SLACK * page.body else 0.0


def _indented(indent: float, lanes: list[float | None], end: int,
              span: tuple[float, float] | None, page: _Page) -> str:
    """The margin that sets a row's first part `indent` in (`_indent_in_row`):
    in pixels where it is the row's only part, else as a share of the row,
    which its lane gives up (`_lanes`)."""
    if end >= len(lanes) or lanes[0] is None or span is None:
        return f"margin-left:{_px(indent * page.x)}"
    share = indent / max(span[1] - span[0], 1e-6)
    lanes[0] = max(lanes[0] - share, 0.0)
    return f"margin-left:{share * 100:.2f}%"


LEVEL = 2
"""How many printed lines two side-by-side Zones share, to be one grid on
the page (`_one_grid`)."""


def _one_grid(units: list[list[Zone]], document: Document) -> list[tuple[int, int]]:
    """Runs of side-by-side units, `(start, end)`, that the page sets as one
    grid — spec 0016, step 2a. Each unit of a run is one PAIRS Zone drawn by
    its printed lines (`_printed_lines`), with nothing drawn round or behind
    it — no frame, card, fill or Title bar — and not set centred or flush
    right; and each shares at least `LEVEL` printed lines with the one
    before it.

    `ticket_0020`'s main pane is one grid of fields that the detector cut
    at its widest gutter, between the grid's third and fourth columns, into
    two Zones — the second holding `TRD` and the `DEPARTS` / `CLASS`
    column. Drawn as two units, each spacing its lines from its own top,
    `DEPARTS` stood a line below `BOARDING` and `TRD` below `OSL`, where
    every line of the second sits level with one of the first.

    **The gates are what keeps it to the ticket.** With the frame and fill
    gates dropped, `LEVEL` at 1 and every pairs Zone's lines taken,
    `invoice_0002`'s framed `Company Details` and `Customer Details` panels
    merge into one grid, which the page does not draw."""

    def lines(unit: list[Zone]) -> list[BBox] | None:
        zone = unit[0]
        if (len(unit) != 1 or zone.kind is not Kind.PAIRS or zone.align in TEXT_ALIGN
                or zone.frame is not None or zone.boxed or zone.fill is not None
                or zone.title_fill is not None):
            return None
        printed = _printed_lines(zone, document)
        if printed is None:
            return None
        return [_union([box for _, _, box in line]) for line in printed]

    found = [lines(unit) for unit in units]
    runs: list[tuple[int, int]] = []
    start = 0
    while start < len(units):
        end = start + 1
        while end < len(units):
            mine, before = found[end], found[end - 1]
            if mine is None or before is None or sum(
                    1 for box in mine if any(_same_line(box, other) for other in before)) < LEVEL:
                break
            end += 1
        if end - start > 1:
            runs.append((start, end))
        start = end
    return runs


def _grid_unit(zones: list[Zone], document: Document, extra: str) -> str:
    """Zones the page sets as one grid (`_one_grid`) drawn as one unit:
    their printed lines gathered by the line they share, and one column
    grid over them (`_placed`) — spec 0016, step 2.

    - **2b. Each Zone's Title is a line of the grid** (`_title_line`), at
      its printed place: `TRD`, flush right over `TRONDHEIM VÆRNES`, on the
      line of `OSL`.
    - **2c. An entry placed by inference joins its role's line.** The
      placed entries are gathered first; an entry with no box of its own
      (`_inferred`) then joins the nearest line holding a placed entry of
      its own role, label or value, within its own height — so `CLASS`,
      set over `Economy` by the page's habit, takes the line of `GATE`,
      `SEAT` and `GROUP`."""
    entries: list[tuple[Cell, bool, BBox]] = []
    for zone in zones:
        own = [entry for line in _printed_lines(zone, document) or [] for entry in line]
        entries += own
        if zone.title and zone.bbox is not None and own and not _title_as_label(zone):
            entries.append(_title_line(zone, min(box.top for _, _, box in own)))
    printed: list[list[tuple[Cell, bool, BBox]]] = []
    for entry in sorted(entries, key=lambda e: (e[0].bbox is None, e[2].top)):
        cell, label, box = entry
        if cell.bbox is None:
            middle = (box.top + box.bottom) / 2

            def off(line: list[tuple[Cell, bool, BBox]]) -> float:
                return abs((line[0][2].top + line[0][2].bottom) / 2 - middle)

            near = [line for line in printed
                    if any(other.bbox is not None and role == label for other, role, _ in line)
                    and off(line) <= box.bottom - box.top]
            if near:
                home = min(near, key=off)
                at = home[0][2]
                home.append((cell, label, BBox(box.left, at.top, box.right, at.bottom)))
                continue
        line = next((line for line in printed if _same_line(box, line[0][2])), None)
        if line is None:
            printed.append([entry])
        else:
            line.append(entry)
    printed.sort(key=lambda line: min(b.top for _, _, b in line))
    style = f' style="{extra}"' if extra else ""
    return (f'<section class="zone zone-{zones[0].role.value}"{style}>'
            f'{_placed(zones[0], document, printed, banded=False)}</section>')


TITLE_LINE = 0.85
"""How far down from a Zone's top to its first entry a Title drawn as a
line reaches (`_title_line`): the Title holds no box of its own, and the
rest is the gap the page leaves under it."""


def _title_line(zone: Zone, below: float) -> tuple[Cell, bool, BBox]:
    """A Zone's Title as a printed line of a grid (`_grid_unit`): a box from
    the Zone's top to just above its first entry, at `below`, starting at
    the Zone's left, at its right edge for a Title set flush right, or its
    middle for one centred (`Zone.title_align`). Its look is the Title's:
    its size, else the house Title's, bold, in its colour and capitals."""
    assert zone.bbox is not None
    box = zone.bbox
    bottom = box.top + TITLE_LINE * max(below - box.top, 0.0)
    at = {"right": box.right, "centre": (box.left + box.right) / 2}.get(
        zone.title_align or "", box.left)
    look = Look(size=zone.title_size or TITLE_EM, bold=zone.title_bold is not False,
                color=zone.title_color, caps=zone.title_caps or None)
    drawn = BBox(at, box.top, at, bottom)
    title = Cell(bbox=drawn, readings=[Reading(engine="title", text=zone.title or "")],
                 look=look)
    return title, False, drawn


TITLE_EM = 0.95
"""The house Title's size in ems of the body, as `STYLESHEET` draws
`.zone-title`, for a Title drawn as a line with no measured size."""


def _lanes(units: list[list[Zone]], document: Document,
           span: tuple[float, float] | None) -> list[float | None]:
    """Each unit's share of its row, as the page lays the row out — spec
    0015, 3a: from where the page starts the unit to where it starts the
    next, the first from the row's left and the last to its right, across
    the row's reach on the page (`span`, as `_stack` measures its rules
    against) and anything a unit draws past it. None for every unit of a
    row of one, or of one a unit of which has no box.

    **Where the page starts a unit is its extent** (`_extent`): its box,
    with its frame and what the render draws for it. Its box alone is its
    type, and `certificate_0021` centres each name under a signature rule
    a quarter of the page wide: `H. Brandt`'s lane from its type came out
    16% of the row, one word to a line.

    Before this every unit asked the stylesheet's `flex:1 1 12rem`, and the
    certificate's three — 3 × 192px and two 32px gaps, 640px in a 636px
    box — wrapped: measured in Chrome, the one band in the corpus that did.
    A table's reservation (`COLUMN_REM`) is a `min-width` beside it, so a
    row whose table wants more room than its lane still wraps."""
    if len(units) < 2 or span is None:
        return [None] * len(units)
    extents = [_extent(unit, document) for unit in units]
    shown = [box for box in extents if box is not None]
    if len(shown) < len(extents):
        return [None] * len(units)
    left = min([span[0]] + [box.left for box in shown])
    right = max([span[1]] + [box.right for box in shown])
    edges = [left] + [box.left for box in shown[1:]] + [right]
    if any(b <= a for a, b in zip(edges, edges[1:])):
        return [None] * len(units)
    return [(b - a) / (right - left) for a, b in zip(edges, edges[1:])]


def _after(units: list[list[Zone]], document: Document,
           span: tuple[float, float] | None) -> list[float]:
    """The room the page leaves after each unit of a row, between where its
    extent (`_extent`) ends and where the page starts the next unit, as a
    share of the row, in `_lanes`' measure; 0 for the last unit, and for
    every unit where `_lanes` gives none.

    **On a parsed page a unit is drawn as wide as the page draws it, this
    room after it** (spec 0036): each lane runs from where the page starts
    its unit to where it starts the next, so the page's gap is already in
    it, and the stylesheet's `gap:2rem` counted it twice. c0567's card text
    stood 47 px from its picture, where the page sets it 14 px; c0023's
    field labels each started further right than the page's."""
    if _lanes(units, document, span)[0] is None or span is None:
        return [0.0] * len(units)
    extents = [_extent(unit, document) for unit in units]
    boxes = [box for box in extents if box is not None]
    left = min([span[0]] + [box.left for box in boxes])
    right = max([span[1]] + [box.right for box in boxes])
    starts = [box.left for box in boxes[1:]]
    return [max(0.0, start - min(box.right, start)) / (right - left)
            for box, start in zip(boxes, starts)] + [0.0]


def _extent(unit: list[Zone], document: Document) -> BBox | None:
    """A unit's box together with a frame only it sits in and what the
    render draws for its Zones (`furnish.anchor`): `invoice_0002`'s panels
    from their frames, `sample_semantic_0005`'s TL;DR from the bar down its
    left side, the certificate's names from their signature rules."""
    box = _unit_box(unit)
    if box is None:
        return None
    members = {id(zone) for zone in unit}
    indices = {index for index, zone in enumerate(document.zones) if id(zone) in members}
    parts = [box] + [zone.frame for zone in unit if zone.frame is not None
                     and all(id(other) in members for other in document.zones
                             if other.frame == zone.frame)]
    if document.furniture:
        anchors = furnish.anchor(document)
        for by_zone in (anchors.boxes, anchors.sides, anchors.title_sides,
                        anchors.under_title, anchors.tops, anchors.bottoms,
                        anchors.hatches, anchors.bands, anchors.dividers):
            parts += [item.bbox for index, item in by_zone.items() if index in indices]
        for by_part in (anchors.blocks, anchors.pairs, anchors.rows,
                        anchors.cell_lefts, anchors.cell_tops):
            parts += [item.bbox for key, item in by_part.items() if key[0] in indices]
    return BBox(min(p.left for p in parts), box.top, max(p.right for p in parts), box.bottom)


def _gap(above: _Row, below: _Row) -> float | None:
    if above.bottom is None or below.top is None:
        return None
    return below.top - above.bottom


def _slots(rows: list[_Row]) -> list[float | None]:
    """Where each row of a stack starts on the page, in source pixels, on a
    parsed page (`_SLOTS`): its top, the rows nested first (`_nested`).
    None for every row on any other page, and for a row the page does not
    place."""
    if _SLOTS.get() is None:
        return [None] * len(rows)
    return [row.top if row.bottom is not None else None for row in rows]


def _reach_of(rows: list[_Row]) -> float | None:
    """Where a stack's rows end on the page: its last row's bottom, or, on
    a parsed page (`_SLOTS`), its lowest row's — c0532's seat line, last
    in its lane and set inside the venue block above it, put the lane's
    foot, and its card's padding, 257 px above the page's."""
    if _SLOTS.get() is None:
        return rows[-1].bottom if rows else None
    return max((row.bottom for row in rows if row.bottom is not None), default=None)


def _nested(rows: list[_Row], page: _Page,
            span: tuple[float, float] | None = None) -> list[_Row]:
    """A stack's rows with each run the page sets one inside another drawn
    as one row, on a parsed page (`_SLOTS`): a row starting inside the
    extent of the ones before it joins them, and the run holds the box
    they take together on the page, its rows drawn one after another in
    it with no slot of their own.

    The parser's regions can lie one inside another: c0008's `8 List each
    property` inside its table's box, c0369's picture inside the card it
    read as a table, c0532's seat line inside its venue block. Drawn
    after the outer row, an inner row pushes by its own height where the
    outer row fills its box (c0008's table), and by nothing where the
    outer row's content, drawn short, leaves room (c0369's card, its
    picture under its text; c0532's venue, its type drawn small). Each
    row holding its own slot instead pushed c0369 to 1.59 of the page."""
    if _SLOTS.get() is None:
        return rows
    out: list[_Row] = []
    run: list[_Row] = []

    def close() -> None:
        if len(run) == 1:
            out.append(run[0])
        elif run:
            tops = [row.top for row in run if row.top is not None]
            bottoms = [row.bottom for row in run if row.bottom is not None]
            laid = _lanes_of_run(run, page, span)
            out.extend(laid or [_Row(
                "nest", "".join(row.markup() for row in run),
                [zone for row in run for zone in row.zones], min(tops), max(bottoms))])
        run.clear()

    for row in rows:
        reach = max((r.bottom for r in run if r.bottom is not None), default=None)
        if (run and row.top is not None and row.bottom is not None
                and reach is not None and row.top < reach):
            run.append(row)
            continue
        close()
        run.append(row)
    close()
    return out


def _row_box(row: _Row) -> BBox | None:
    """The box a row's parts take on the page: its frame's, or its Zones'."""
    if row.box is not None:
        return row.box
    boxes = [zone.bbox for zone in row.zones if zone.bbox is not None]
    return _union(boxes) if boxes and len(boxes) == len(row.zones) else None


def _lanes_of_run(run: list[_Row], page: _Page,
                  span: tuple[float, float] | None) -> list[_Row] | None:
    """A run `_nested` joins, drawn side by side where the page sets its
    parts apart across — spec 0030, 1a. The run's Zones fall into lanes
    by where the page puts them across, a Zone joining the lane its extent
    (`_extent`: its box with its own frame, so a value set at the right of
    the box its label heads is the label's lane, c0153) overlaps by more
    than `SLACK`. **A row in one lane wholly above, or below, every other
    lane's Zones is no part of the lanes**: it stays a row of its own,
    before or after them (c0218's `Rx` over the patient's fields, which
    in the left lane pushed that lane alone). With two lanes or more left,
    they are drawn as a `columns` Region of their own (`_columns`): each
    lane as wide as the page gives it across the stack's reach, its Zones
    in rows of their own as the page's skeleton reads them (`banded`),
    starting as far down as the page starts them; a frame or a fill the
    page draws within one lane is drawn round its rows there, one across
    the lanes is the run's, drawn round it already (`_across`). None
    where the run is one lane, or holds a Region's rows, which `_columns`
    and `_grid` lay out already: it stays one row, drawn after one another.

    `_nested` joins rows whose drawn boxes overlap down the page, and
    some it joins the page sets beside one another: c0112's account
    number beside the statement's period, ticket_0020's stub beside its
    main part, c0378's cards, a picture beside its text. Drawn after one
    another, each added its whole height."""
    drawing = _DRAWING.get()
    if drawing is None or any(row.cls in ("columns", "grid") for row in run):
        return None
    document, shared, plain = drawing
    extents = {id(zone): box for row in run for zone in row.zones
               if (box := _extent([zone], document)) is not None}
    if len(extents) < sum(len(row.zones) for row in run):
        return None
    rows = sorted(run, key=lambda row: row.top if row.top is not None else 0.0)
    lead: list[_Row] = []
    trail: list[_Row] = []
    while len(rows) > 1:
        lanes = _lanes_across([zone for row in rows for zone in row.zones], extents)
        if len(lanes) < 2:
            return None
        first, last = rows[0], rows[-1]
        if _apart_from_lanes(first, lanes, below=False):
            lead.append(rows.pop(0))
        elif _apart_from_lanes(last, lanes, below=True):
            trail.insert(0, rows.pop())
        else:
            break
    if len(rows) < 2:
        return None
    lanes = _lanes_across([zone for row in rows for zone in row.zones], extents)
    starts = [min(extents[id(zone)].left for zone in lane) for lane in lanes]
    reaches = [max(extents[id(zone)].right for zone in lane) for lane in lanes]
    splits = tuple((reach + after) / 2 for reach, after in zip(reaches, starts[1:]))
    boxes = [zone.bbox for row in rows for zone in row.zones if zone.bbox is not None]
    region = Region(top=min(box.top for box in boxes), bottom=max(box.bottom for box in boxes),
                    flow=Flow.COLUMNS, splits=splits, banded=True)
    within = {frame for frame in shared if not _across(frame, region)}
    across = (min(starts[0], span[0]) if span else starts[0],
              max(reaches[-1], span[1]) if span else reaches[-1])
    middle = _columns(region, [zone for lane in lanes for zone in lane], document, page,
                      within, set(plain), across)
    return [*lead, middle, *trail]


def _lanes_across(zones: list[Zone], extents: dict[int, BBox]) -> list[list[Zone]]:
    """`zones` in lanes, left to right, a Zone joining the lane its extent
    overlaps across by more than `SLACK` (`_lanes_of_run`)."""
    lanes: list[list[Zone]] = []
    reach = 0.0
    for zone in sorted(zones, key=lambda z: extents[id(z)].left):
        box = extents[id(zone)]
        if lanes and box.left < reach - SLACK:
            lanes[-1].append(zone)
            reach = max(reach, box.right)
        else:
            lanes.append([zone])
            reach = box.right
    return lanes


def _apart_from_lanes(row: _Row, lanes: list[list[Zone]], *, below: bool) -> bool:
    """Whether every Zone of `row` lies in one lane, and wholly above (or,
    `below`, wholly under) every Zone of the other lanes on the page."""
    members = {id(zone) for zone in row.zones}
    homes = [lane for lane in lanes if any(id(zone) in members for zone in lane)]
    if len(homes) != 1 or not row.zones:
        return False
    others = [zone.bbox for lane in lanes if lane is not homes[0] for zone in lane
              if zone.bbox is not None]
    own = [zone.bbox for zone in row.zones if zone.bbox is not None]
    if not others or len(own) < len(row.zones):
        return False
    if below:
        return min(box.top for box in own) >= max(box.bottom for box in others) - SLACK
    return max(box.bottom for box in own) <= min(box.top for box in others) + SLACK


_DRAWING: ContextVar[tuple[Document, frozenset[BBox], frozenset[int]] | None] = \
    ContextVar("_DRAWING", default=None)
"""The page being drawn, its shared frames and the Zones drawn plain in
them, while `_body` draws it: what `_lanes_of_run` lays a run out with."""


WITHIN = 0.95
"""How much of the narrower of two units' width the other must cover for
the narrower to lie within it across, not beside it (`_beside_rows`).
Over the 231 dev pages, 2026-11-27, of 976 pairs of Zones in one Band,
961 share no width; four, a mark beside its text — c0232's logo,
form_0007's tick boxes, c0392's step badge — share 0.49 to 0.91 of the
mark's, their boxes generous; eleven share all of it, a line or a figure
inside a table's box and two references one under the other."""


def _beside_rows(units: list[list[Zone]]) -> list[list[list[Zone]]]:
    """A Band's units in the rows the page can set them in side by side,
    on a parsed page (`_SLOTS`): a unit lying across within another
    (`WITHIN`) is not beside it, and is stacked by its top, in the first
    row it lies within nothing in. Any other page's Band is one row.

    A row of parts is drawn as the page's widths, and never wraps; a unit
    inside another's stretch across cannot have a lane of its own. c0008's
    `8 List each property` lies inside its table's box (the parser's
    regions): a wrapping row had drawn the table under it, and a row that
    keeps its parts beside pressed the table to 0.7% of the page."""
    if _SLOTS.get() is None or len(units) < 2:
        return [units]
    boxes = [_unit_box(unit) for unit in units]

    def apart(i: int, j: int) -> bool:
        a, b = boxes[i], boxes[j]
        if a is None or b is None:
            return True
        narrower = min(a.right - a.left, b.right - b.left)
        shared = min(a.right, b.right) - max(a.left, b.left)
        return narrower <= 0 or shared < WITHIN * narrower

    rows: list[list[int]] = []
    tops = [box.top if box is not None else 0.0 for box in boxes]
    for i in sorted(range(len(units)), key=lambda k: (tops[k], k)):
        for row in rows:
            if all(apart(i, j) for j in row):
                row.append(i)
                break
        else:
            rows.append([i])
    return [[units[i] for i in sorted(row)] for row in rows]


def _stack(rows: list[_Row], page: _Page, rules: Sequence[Furniture] = (),
           span: tuple[float, float] | None = None) -> list[str]:
    """Rows one under another, each followed by the gap the page leaves
    before the next — spec 0011, step 1a.

    The gap is the page's ink gap less what the stylesheet draws round the
    ink on either side (`ABOVE_INK`, `BELOW_INK`), or measured from a drawn
    box's edge where the row is one. **The house 1.75rem is the fallback**,
    for a row with no box to measure.

    **A rule the page draws between two rows splits the gap where it lies**
    — spec 0009, step D, 4b: a bordered `div`, not an `<hr>`, because
    `projection` counts an `<hr>` as a forced line break. A rule is drawn
    after a row when it lies between the bottom of everything drawn so far
    and the top of the next row, so a rule at a height some Zone already
    spans is never drawn through it; above the first row, or below the last,
    when it lies there. **Since spec 0012, G3a, every rule is one of
    `furnish`'s**, drawn as the page draws it — width, style, colour, and how
    far across `span` it runs — where spec 0009 drew `Document.separators`
    as the house's thin grey line, full width.
    """
    out: list[str] = []
    pending = sorted(rules, key=lambda r: r.bbox.top)
    above: float | None = None
    rows = _nested(rows, page, span)
    starts = _slots(rows)
    for index, row in enumerate(rows):
        boxes = [z.bbox for z in row.zones if z.bbox is not None]
        if index == 0 and pending and boxes:
            lead = [r for r in pending if _middle(r) <= min(b.top for b in boxes)]
            if lead:
                out += _rule_lines(lead, page, span, row.top)
        following = rows[index + 1] if index + 1 < len(rows) else None
        reach = max([b.bottom for b in boxes] + ([above] if above is not None else []),
                    default=None)
        drawn: list[Furniture] = []
        if pending and reach is not None:
            if following is None:
                drawn = [r for r in pending if _middle(r) >= reach]
            else:
                nexts = [z.bbox.top for z in following.zones if z.bbox is not None]
                if nexts:
                    drawn = [r for r in pending if reach <= _middle(r) <= min(nexts)]
        at = starts[index]
        nxt = starts[index + 1] if index + 1 < len(rows) else None
        if at is not None and row.top is not None and row.bottom is not None:
            # Spec 0028, §10: the row holds its slot, to the next row's
            # place or, under it, the first rule's; the last its extent.
            reach_to = (min(r.bbox.top for r in drawn) * page.y if drawn
                        else nxt if nxt is not None else None)
            extent = row.bottom - row.top
            slot = max(extent, reach_to - at) if reach_to is not None else extent
            out.append(row.markup(slot=slot))
            if drawn:
                # The rule is drawn where the row's slot ends, below its
                # place on the page where the rows above were pushed; its
                # gap to the next row is measured from there.
                pushed = at + slot - min(r.bbox.top for r in drawn) * page.y
                out += _rule_lines(drawn, page, span,
                                   nxt - pushed if nxt is not None
                                   else max(r.bbox.bottom for r in drawn) * page.y)
        elif not drawn:
            out.append(row.markup(None if following is None else _gap(row, following)))
        elif row.bottom is not None:
            out.append(row.markup(min(r.bbox.top for r in drawn) * page.y - row.bottom))
            out += _rule_lines(drawn, page, span,
                               following.top if following is not None
                               else max(r.bbox.bottom for r in drawn) * page.y)
        else:
            out.append(row.markup(None if following is None else _gap(row, following)))
            out += _rule_lines(drawn, page, span, None)
        if boxes:
            bottom = max(box.bottom for box in boxes)
            above = bottom if above is None else max(above, bottom)
    return out


def _framed(rows: list[_Row], document: Document, page: _Page,
            shared: set[BBox]) -> list[_Row]:
    """Consecutive rows whose every Zone is drawn inside one shared frame,
    gathered into that frame, drawn once round them — the card
    `darkdeck_0009` draws round OPEN RISKS and DECISIONS WANTED.

    Its padding is the page's: from the frame's edge to the first row's top,
    to the Zones' left edge, and from the last row's bottom. Its fill is its
    Zones' common fill, which they then do not paint again. Its border is the
    one the page draws, where `furniture` found it — spec 0012, G3a — and
    the rules inside it are drawn between its rows.

    **A box inside a box is gathered first** — spec 0028. c0587's Readers
    and Billing fields sit in a box inside each plan's card: gathered into
    their box, they are one row of the card, and the card is drawn round
    them. The card's padding then reaches the inner box's edge, its fill
    is the one its own Zones stand on, and a rule inside the inner box is
    the inner box's."""
    anchors = furnish.anchor(document)
    chains = {id(zone): _chain(zone, shared) for zone in document.zones}
    boxes = {box for chain in chains.values() for box in chain}
    for frame in sorted(boxes, key=lambda b: ((b.right - b.left) * (b.bottom - b.top),
                                              b.top, b.left)):
        rows = _gathered(rows, frame, chains, document, page, anchors)
    return rows


def _gathered(rows: list[_Row], frame: BBox, chains: dict[int, list[BBox]],
              document: Document, page: _Page, anchors: furnish.Anchors) -> list[_Row]:
    """`rows` with each run whose every Zone is drawn inside `frame` gathered
    into it (`_framed`)."""
    def inside(row: _Row) -> bool:
        return bool(row.zones) and all(frame in chains.get(id(zone), ())
                                       for zone in row.zones)

    out: list[_Row] = []
    index = 0
    while index < len(rows):
        if not inside(rows[index]):
            out.append(rows[index])
            index += 1
            continue
        run = [rows[index]]
        while index + len(run) < len(rows) and inside(rows[index + len(run)]):
            run.append(rows[index + len(run)])
        index += len(run)
        zones = [zone for row in run for zone in row.zones]
        own = [zone for zone in zones if chains.get(id(zone), [None])[-1] == frame]
        style = []
        fill = _ground(own or zones)
        marker = ""
        if fill is not None:
            if _LAYER.get() and not _layer_fill(frame, fill):
                marker = _grounded(f"background:{_rgb(fill)}")
            elif not _layer_fill(frame, fill):
                style.append(f"background:{_rgb(fill)}")
            ink = _readable_on(fill, document.style.ink if document.style else None)
            if ink is not None:
                style.append(f"color:{_rgb(ink)}")
        top = frame.top * page.y
        bottom = frame.bottom * page.y
        inner = [row.box for row in run if row.box is not None]
        lefts = [box.left for box in inner] + [
            z.bbox.left for row in run if row.box is None
            for z in row.zones if z.bbox is not None]
        side = (min(lefts) - frame.left) * page.x if lefts else 0.0
        head = run[0].top - top if run[0].top is not None else 0.0
        foot = bottom - run[-1].bottom if run[-1].bottom is not None else 0.0
        if _SLOTS.get() is not None:
            low = _reach_of(run)
            foot = bottom - low if low is not None else 0.0
        style.append(f"padding:{_px(head)} {_px(side)} {_px(foot)}")
        drawn = anchors.frames.get(frame)
        if drawn is not None:
            style.append(_transparent(drawn, page) if _layer_draws(drawn)
                         else _line(drawn, page, None))
        elif _layer_frame(frame, document):
            style.append("border-color:transparent")
        rules = [r for r in anchors.between if _within(r.bbox, frame)
                 and not any(_within(r.bbox, box) for box in inner)]
        if _SLOTS.get() is not None:
            # Spec 0028, §10: the row's place covers what it holds — c0008's
            # section 1 fields, gathered into the address box at their
            # foot, stood above its top, and the row before it was given
            # a slot down to that box.
            top = min([top] + [row.top for row in run if row.top is not None])
            bottom = max([bottom] + [row.bottom for row in run if row.bottom is not None])
        out.append(_Row("frame", "".join(_stack(run, page, rules, _span(zones))),
                        zones, top, bottom, style, box=frame, attrs=marker))
    return out


def _filled(rows: list[_Row], document: Document, page: _Page,
            region: Region | None = None) -> list[_Row]:
    """Consecutive rows whose every Zone lies inside one solid fill the page
    draws and no Zone holds, gathered onto that fill and drawn once behind
    them — spec 0016, 3a, as `_lane_fill` paints a lane (`cv_0013`'s
    sidebar) but for a fill that holds rows.

    `ticket_0020`'s teal strip holds its wordmark and `BOARDING PASS`. The
    render drew no free solid fill, so each Zone on it painted a teal box
    of its own and the page's ground showed between them: the strip came
    back in pieces. A Zone on it qualifies when it paints no fill or the
    fill's own colour (within `COLOUR_APART`); within `SLACK` of its edge.
    Its padding is the page's, from the fill's top to the first row and
    from the last row to its bottom, and its ink is readable on it.

    **On a parsed page, a fill that cuts through a Zone is not a ground**
    (`_cuts`): c0191's Earnings strip, measured down into the table under
    it, drew the strip twice its height once its lane held it alone
    (spec 0030, 1a). **In a lane of a banded Region (`region`), a fill
    across its lanes is not the lane's**: it is drawn round the Region's row, and drawn again
    in each lane it padded each from its own edges, as tall as itself
    (spec 0030, 1a)."""
    fills = [item for item in document.furniture
             if item.kind == "fill" and item.style == "solid" and item.zone is None
             and not (region is not None and _across(item.bbox, region))
             and not (_SLOTS.get() is not None and _cuts(item.bbox, document))]
    if not fills:
        return rows

    def fill_of(row: _Row) -> Furniture | None:
        boxes = [zone.bbox for zone in row.zones if zone.bbox is not None]
        if not boxes or len(boxes) < len(row.zones):
            return None
        pictures = (_union(boxes) if all(zone.kind is Kind.FIGURE for zone in row.zones)
                    else None)
        for item in fills:
            edge = item.bbox
            if (pictures is not None and pictures.left - SLACK <= edge.left
                    and edge.right <= pictures.right + SLACK
                    and pictures.top - SLACK <= edge.top
                    and edge.bottom <= pictures.bottom + SLACK):
                # Spec 0030, 1a: a fill inside the pictures it holds is
                # their own ground, drawn with their pixels: invoice_0002's
                # logo on its black square, painted across its lane.
                continue
            if (all(edge.left - SLACK <= b.left and b.right <= edge.right + SLACK
                    and edge.top - SLACK <= b.top and b.bottom <= edge.bottom + SLACK
                    for b in boxes)
                    and all(zone.fill is None or _apart(zone.fill, item.color) <= COLOUR_APART
                            for zone in row.zones)):
                return item
        return None

    out: list[_Row] = []
    index = 0
    while index < len(rows):
        item = fill_of(rows[index])
        if item is None:
            out.append(rows[index])
            index += 1
            continue
        run = [rows[index]]
        while index + len(run) < len(rows) and fill_of(rows[index + len(run)]) is item:
            run.append(rows[index + len(run)])
        index += len(run)
        zones = [zone for row in run for zone in row.zones]
        top, bottom = item.bbox.top * page.y, item.bbox.bottom * page.y
        head = max(0.0, run[0].top - top) if run[0].top is not None else 0.0
        foot = max(0.0, bottom - run[-1].bottom) if run[-1].bottom is not None else 0.0
        if _SLOTS.get() is not None:
            low = _reach_of(run)
            foot = max(0.0, bottom - low) if low is not None else 0.0
        style = ([] if _layer_draws(item) else [f"background:{_rgb(item.color)}"]) \
            + [f"padding:{_px(head)} 0 {_px(foot)}"]
        ink = _readable_on(item.color, document.style.ink if document.style else None)
        if ink is not None:
            style.append(f"color:{_rgb(ink)}")
        # The last row's own margin would fall through the fill's foot: the
        # page's distance from it to the fill's edge is the padding alone.
        run[-1] = replace(run[-1], style=run[-1].style + ["margin-bottom:0"])
        if _SLOTS.get() is not None:
            # Spec 0028, §10: the row's place covers what it holds (`_gathered`).
            top = min([top] + [row.top for row in run if row.top is not None])
            bottom = max([bottom] + [row.bottom for row in run if row.bottom is not None])
        out.append(_Row("filled", "".join(_stack(run, page, (), _span(zones))),
                        zones, top, bottom, style))
    return out


SLACK = 0.01


def _cuts(box: BBox, document: Document) -> bool:
    """Whether `box` runs part way into a Zone: overlaps it by more than
    `SLACK` each way without holding it whole."""
    for zone in document.zones:
        z = zone.bbox
        if z is None:
            continue
        across = min(box.right, z.right) - max(box.left, z.left)
        down = min(box.bottom, z.bottom) - max(box.top, z.top)
        held = (box.left - SLACK <= z.left and z.right <= box.right + SLACK
                and box.top - SLACK <= z.top and z.bottom <= box.bottom + SLACK)
        if across > SLACK and down > SLACK and not held:
            return True
    return False
"""How far past a fill's edge, in shares of the page, a Zone on it may
reach (`_filled`): a snapped box stops on its ink, and the fill's edge is
anti-aliased."""


def _on_its_ground(zone: Zone, document: Document) -> bool:
    """Whether the Zone's fill is the fill it stands on — a sidebar, a strip
    no Zone holds — and not a card of its own: spec 0018, A1. Such a Zone
    keeps its colours and takes no card's padding: once A1 read
    `cv_0013`'s sidebar type as type, `CONTACT` and `REGISTRATION` were
    read as their Zones' Titles, and each was padded in from the lane as a
    card the page does not draw."""
    if zone.fill is None or zone.bbox is None:
        return False
    return any(item.kind == "fill" and item.style == "solid"
               and _apart(item.color, zone.fill) <= COLOUR_APART
               and _within(zone.bbox, item.bbox) and not _within(item.bbox, zone.bbox)
               for item in document.furniture)


def _within(box: BBox, outer: BBox) -> bool:
    middle_x, middle_y = (box.left + box.right) / 2, (box.top + box.bottom) / 2
    return outer.left <= middle_x <= outer.right and outer.top <= middle_y <= outer.bottom


def _body(document: Document) -> list[str]:
    """`_drawn`, with the page in hand while it is drawn (`_DRAWING`)."""
    shared = _shared(document)
    token = _DRAWING.set((document, frozenset(shared), frozenset(_plain(document, shared))))
    insets = _INSETS.set(_insets(document))
    try:
        return _drawn(document)
    finally:
        _INSETS.reset(insets)
        _DRAWING.reset(token)


def _drawn(document: Document) -> list[str]:
    """Every Band as a row, except where a `columns` Region reads down.

    **A page with no `columns` Region is drawn Band by Band.** Where there is
    one, its Zones leave the page's Bands and are drawn together, where the
    first of them would have been: each lane a stack of its own rows, read
    top to bottom, so `cv_0013`'s sidebar is no longer paired with whichever
    main-column item sits at its height. A `grid` Region is drawn the same
    way, as one grid — see `_grid`.

    **Spec 0011, step 1.** Every row is followed by the page's own gap (see
    `_stack`); a Continuation is drawn as one section (`_unit`); a frame a run of rows shares is drawn once round them
    (`_framed`).
    """
    page = _page(document)
    shared = _shared(document)
    plain = _plain(document, shared)
    columns = [r for r in document.regions
               if r.flow in (Flow.COLUMNS, Flow.GRID)]
    home: dict[int, Region] = {}
    for zone in document.zones:
        for region in columns:
            if (zone.bbox is not None and region.holds(zone.bbox)
                    and not _crosses(zone.bbox, region)):
                home[id(zone)] = region
                break

    later = {id(zone) for unit in _units(document.zones) for zone in unit[1:]}
    heads = {id(unit[0]): unit for unit in _units(document.zones)}
    rows: list[_Row] = []
    drawn: set[int] = set()
    carried = {id(inset.picture) for held in _INSETS.get().values() for inset in held}
    for band in document.bands():
        outside = [heads[id(zone)] for zone in band
                   if id(zone) not in home and id(zone) not in later and id(zone) not in carried]
        if outside:
            rows += [_band(units, document, page, plain, _span(document.zones))
                     for units in _beside_rows(outside)]
        for zone in band:
            held = home.get(id(zone))
            if held is None or id(held) in drawn:
                continue
            drawn.add(id(held))
            inside = [z for z in document.zones
                      if home.get(id(z)) is held and id(z) not in carried]
            if held.flow is Flow.GRID and not _cards(held, inside):
                rows.append(_grid(held, inside, document, page))
            else:
                rows.append(_columns(held, inside, document, page, shared, plain))
    # The rules drawn between the page's own rows: none a lane's, a grid's
    # or a shared frame's, which their own stacks draw or the page's never
    # reaches. Spec 0012, G3a.
    inner = [r for r in document.regions if r.flow in (Flow.COLUMNS, Flow.GRID)]
    rules = [rule for rule in furnish.anchor(document).between
             if not any(r.top <= _middle(rule) <= r.bottom for r in inner)
             and not any(_within(rule.bbox, frame) for frame in shared)]
    return _stack(_filled(_framed(rows, document, page, shared), document, page),
                  page, rules, _span(document.zones))


def _cards(region: Region, zones: list[Zone]) -> bool:
    """Whether a `grid` Region is a row of cards read as several Zones each,
    and so drawn lane by lane, each lane one stack in its frame (`_columns`,
    `_framed`) — spec 0013, step 3a.

    `pricing_0017`'s three plans are one row of copies, each card five to
    seven Zones. Drawn as a grid, each Zone took the row of its band, and a
    band holds parts of different cards: Team's price sat far below its
    name, every feature list started where the tallest price ended. A grid
    of one row has one cell to a lane, so its lane is the card; a lane of
    one Zone stays a cell of `_grid`, one height with its copies."""
    if region.rows != 1:
        return False
    lanes = Counter(region.lane_of(z.bbox) for z in zones if z.bbox is not None)
    return any(count > 1 for count in lanes.values())


SPLIT_SLACK = 0.005
"""How far, as a share of the page, a frame or a fill may reach past a
lane's split and still be the lane's own: the split is where the next
lane's blocks begin, and a frame round them stands just outside them."""

ACROSS = 0.05
"""How far, as a share of the page, a Zone must reach past a lane's split
on both sides not to be in a lane (`_crosses`). Over the 231 dev pages'
Zones inside a `columns` Region, 2026-11-27: of 300 reaching past a
split, 293 by under 0.01 (a box's edge), one by 0.012, then none until
six by 0.1 or more — c0072's form table, 0.05 to 0.94 of the page, in a
Region its header's three parts had set."""


def _crosses(box: BBox, region: Region) -> bool:
    """Whether a Zone runs across one of a `columns` Region's splits, on a
    parsed page (`_SLOTS`): then no lane holds it, and it is drawn as its
    own row across the page (`_body`) — the top-down rule a row of parts
    keeps (`_beside_rows`). c0072's form table, read into the middle
    lane of the Region its header set, was drawn a third of its width
    and twice the page's height."""
    return (_SLOTS.get() is not None and region.flow is Flow.COLUMNS
            and any(min(split - box.left, box.right - split) > ACROSS
                    for split in region.splits))


def _across(box: BBox, region: Region) -> bool:
    """Whether a box reaches across one of a banded Region's splits: a frame
    or a fill round the Region's row (spec 0025), not one lane's."""
    return region.banded and any(box.left + SPLIT_SLACK < x < box.right - SPLIT_SLACK
                                 for x in region.splits)


def _columns(region: Region, zones: list[Zone], document: Document,
             page: _Page, shared: set[BBox], plain: set[int],
             across: tuple[float, float] | None = None) -> _Row:
    """One `columns` Region: its lanes side by side, each as wide as the page
    draws it and holding its own Zones in rows worked out among themselves —
    so `2021 — present` sits beside `Senior Structural Engineer` in its lane,
    as on the page.

    **Each lane is stacked on its own**, and it costs T3 `beside`, measured
    before choosing. A two-column page's side-by-side pairs are coincidences
    of height between independent columns, and the Band render reproduced them
    by construction — it is built from exactly those overlaps, which is also
    why it interleaved the columns. Two ways of keeping them were measured
    offline over F1-sweep's IRs, spec 0008 step 2: lanes sharing row lines
    taken from the page (`cv_0013` beside 0.36 -> 0.41, `darkdeck_0009`
    0.81 -> 0.85) open gaps in every lane wherever the other is taller, and
    rows proportional to the page's own (`darkdeck_0009` 0.93) make it
    3 to 6 times the source's height. Both look less like the page than this.

    A lane whose Zones all carry one fill is painted with it, so the source's
    sidebar is one strip and its aside one panel, not a stack of cards —
    unless a frame is drawn round them, which paints it. **Each lane starts
    as far down as the page starts it** (spec 0011, step 1a): `newsletter_0008`'s
    third column opens on a Title set below the first column's top line.
    """
    lanes: list[list[Zone]] = [[] for _ in range(region.lanes)]
    for zone in zones:
        assert zone.bbox is not None
        lanes[region.lane_of(zone.bbox)].append(zone)
    edges = [across[0] if across else 0.0, *region.splits, across[1] if across else 1.0]

    def lane_fill(lane: list[Zone]) -> BBox | None:
        # Spec 0025: a fill round a banded Region's row is drawn round the
        # row, and a lane is not inset from its edges: probe_datasheet's
        # VERIDIAN lane, inset 800px from the header strip's left, pressed
        # the title's lane to a word a line.
        box = _lane_fill(lane, document)
        return None if box is None or _across(box, region) else box

    stacks: list[list[_Row]] = []
    for lane in lanes:
        units = _units(lane)
        boxes = [_unit_box(unit) for unit in units]
        if region.banded:
            # Spec 0025, step 3: the lane's rows as the page's skeleton read
            # them, carried on its Zones; not re-banded from their boxes.
            placed = [(unit[0].band, unit[0].column) for unit, box in zip(units, boxes) if box]
        else:
            placed = bands_from_boxes(under_holders([box for box in boxes if box is not None]))
        rows: dict[int, list[tuple[int, list[Zone]]]] = {}
        for unit, (band, column) in zip([u for u, b in zip(units, boxes) if b],
                                        placed):
            rows.setdefault(band, []).append((column, unit))
        # Spec 0025: a frame across the banded Region's lanes (c0514's
        # certificate round its signature row, c0511's ticket round stub and
        # main) is the page rows', drawn once round them; a lane draws only
        # the frames that cross no split.
        inside = {f for f in shared if not _across(f, region)}
        framed = _framed(
            [_band(units, document, page, plain, _span(lane)) for b in sorted(rows)
             for units in _beside_rows([u for _, u in sorted(rows[b], key=lambda r: r[0])])],
            document, page, inside)
        # Spec 0016, 3a: a lane its fill paints whole is not painted again.
        stacks.append(framed if lane_fill(lane) is not None
                      else _filled(framed, document, page, region))

    # Spec 0012, G3a: each lane's own rules, and the rule down its left edge.
    anchors = furnish.anchor(document)
    number = next((i for i, r in enumerate(document.regions) if r is region), -1)
    held = [[r for r in anchors.between
             if furnish.container(r.bbox, document.regions) == (number, lane)]
            for lane in range(region.lanes)]
    dividers = {lane: rule for kept, lane, rule in anchors.lanes if kept is region}
    # Spec 0012, G4: a filled lane starts where its fill starts and keeps
    # the inset the page gives its type — `cv_0013`'s sidebar.
    painted = [lane_fill(lane) for lane in lanes]
    heads: list[float | None] = []
    for stack, rules, ground in zip(stacks, held, painted):
        tops: list[float] = [stack[0].top] if stack and stack[0].top is not None else []
        if ground is not None:
            tops = [ground.top * page.y]
        first = [z.bbox.top for z in (stack[0].zones if stack else [])
                 if z.bbox is not None]
        if first:
            tops += [r.bbox.top * page.y for r in rules if _middle(r) <= min(first)]
        heads.append(min(tops) if tops else None)
    firsts = [head for head in heads if head is not None]
    start = min(firsts) if firsts else None
    cards = _card_row(region, stacks, page)
    parts = []
    for index, (lane, stack) in enumerate(zip(lanes, stacks)):
        style = f"flex:{(edges[index + 1] - edges[index]) * 100:.1f} 1 0"
        if cards:
            style += ";display:flex;flex-direction:column"
            stack[0].style.append("flex:1 0 auto")
        fills = {zone.fill for zone in lane}
        marked, grounded = "", False
        if (lane and len(fills) == 1 and None not in fills
                and not all(id(zone) in plain for zone in lane)):
            grounded = True
            (fill,) = fills
            assert fill is not None
            if not all(_layer_fill(zone.bbox, fill) for zone in lane):
                if _LAYER.get():
                    marked = _grounded(f"background:{_rgb(fill)}")
                else:
                    style += f";background:{_rgb(fill)}"
        box = painted[index]
        if box is not None and not _framed_whole(lane, stack):
            entries = [b for z in lane for b in furnish._entries(z)
                       if box.left <= b.left]
            style += f";{_inset(box, entries, page, width=0)}"
        head = heads[index]
        if stack and start is not None and head is not None and head - start >= 1:
            style += (f";margin-top:{_px(head - start)}" if box is not None
                      else f";padding-top:{_px(head - start)}")
        divider = dividers.get(index)
        if divider is not None:
            inks = [z.bbox.left for z in lane if z.bbox is not None]
            gap = (min(inks) - divider.bbox.right) * page.x if inks else 0.0
            style += f";{_line(divider, page, 'left')};padding-left:{_px(gap)}"
            # Spec 0028: a rule the page draws down to the row's foot runs
            # the row's height, where nothing paints the lane: c0486's,
            # down both columns; c0063's, down the charges alone, does not.
            foot = max((z.bbox.bottom for z in zones if z.bbox is not None), default=0.0)
            if (box is None and not grounded and furnish.parsed(document)
                    and (foot - divider.bbox.bottom) * page.y <= page.body):
                style += ";align-self:stretch"
        parts.append(f'<div class="lane" style="{style}"{marked}>'
                     + "".join(_stack(stack, page, held[index], _span(lane)))
                     + "</div>")
    lasts = [last for stack in stacks if stack
             and (last := _reach_of(stack)) is not None]
    return _Row("columns", "".join(parts), list(zones), start,
                max(lasts) if lasts else None, ["align-items:stretch"] if cards else [])


def _framed_whole(lane: list[Zone], stack: list[_Row]) -> bool:
    """Whether a D2 lane is drawn whole inside one frame, which insets its
    type from the frame's own edges, the lane's fill being that frame's.
    The lane then takes no inset of its own — spec 0028: c0516's sidebar,
    a frame round its photo and its lines, was padded again by its lane to
    the first line of type, the name under the photo, and started 159 px
    down the page and ended 259 px past its foot."""
    return (len(stack) == 1 and stack[0].cls == "frame"
            and any(line.readings and line.readings[0].engine == ENGINE
                    for zone in lane for block in zone.blocks for line in block.lines))


def _card_row(region: Region, stacks: list[list[_Row]], page: _Page) -> bool:
    """Whether a banded Region's row is a row of cards: every lane one frame,
    the page drawing them all from one top to one bottom — spec 0026, part
    two (a). Each frame is then drawn to the row's height, as a card grid
    stretches its cards: c0427's four cards a row, each framed round its own
    text, ended at four heights where the page ends them at one. Spec 0012,
    G4 draws a grid's copies one height the same way."""
    if not region.banded or len(stacks) < 2 or any(
            len(stack) != 1 or stack[0].cls != "frame" for stack in stacks):
        return False
    tops = [stack[0].top for stack in stacks]
    bottoms = [stack[0].bottom for stack in stacks]
    if any(edge is None for edge in tops + bottoms):
        return False
    slack = ALIGN_SLACK * page.body
    return (max(t for t in tops if t is not None) - min(t for t in tops if t is not None) <= slack
            and max(b for b in bottoms if b is not None)
            - min(b for b in bottoms if b is not None) <= slack)


def _lane_fill(lane: list[Zone], document: Document) -> BBox | None:
    """The fill a lane's Zones all stand on, where the page draws one and
    `furniture` found it: its box. None for a lane on the page's ground."""
    fills = {zone.fill for zone in lane}
    if not lane or len(fills) != 1 or None in fills:
        return None
    (colour,) = fills
    assert colour is not None
    for item in document.furniture:
        if (item.kind == "fill" and item.style == "solid"
                and _apart(item.color, colour) <= COLOUR_APART
                and all(z.bbox is None or _within(z.bbox, item.bbox) for z in lane)):
            return item.bbox
    return None


def _grid(region: Region, zones: list[Zone], document: Document,
          page: _Page) -> _Row:
    """One `grid` Region: each Zone in the row and the lane the page puts it
    in, lanes as wide as the page draws them — spec 0010, step B1.

    **Drawn as a grid because a Band wraps.** `.band > *` asks 12rem of each
    Zone and wraps what does not fit, which is right for a row of unrelated
    blocks and wrong for a lattice the page draws: `darkdeck_0009`'s four
    metric tiles need more than the 52rem column and came out three and one.
    A grid's lanes are the page's own, so they cannot wrap, and a lane with
    no Zone in some row stays empty rather than letting the next one slide in.

    **Its rows are as far apart as the page sets them** (spec 0011, step 1a):
    the median of the gaps between its rows, a grid's gap being one figure.
    """
    edges = [0.0, *region.splits, 1.0]
    tracks = " ".join(f"minmax(0,{(edges[i + 1] - edges[i]) * 100:.1f}fr)"
                      for i in range(region.lanes))
    boxes = [zone.bbox for zone in zones if zone.bbox is not None]
    placed = bands_from_boxes(boxes)
    rows = sorted({band for band, _ in placed})
    copies = {band for band in rows
              if _copies([z for z, (b, _) in zip(zones, placed) if b == band])}
    cells = []
    for zone, (band, _) in zip(zones, placed):
        assert zone.bbox is not None
        row, lane = rows.index(band) + 1, region.lane_of(zone.bbox) + 1
        # Spec 0012, G4: copies in one row drawn one height, as the page
        # draws them — the cell stretches to the row, its card to the cell.
        stretched = ";align-self:stretch;display:grid" if band in copies else ""
        cells.append(((row, lane, zone.bbox.left),
                      f'<div style="grid-row:{row};grid-column:{lane}{stretched}">'
                      f'{_zone(zone, document)}</div>'))
    tops: dict[int, list[float]] = {}
    bottoms: dict[int, list[float]] = {}
    for zone, (band, _) in zip(zones, placed):
        if (top := _top(zone, page)) is not None:
            tops.setdefault(band, []).append(top)
        if (bottom := _bottom(zone, page, plain=_on_its_ground(zone, document))) is not None:
            bottoms.setdefault(band, []).append(bottom)
    gaps = [min(tops[b]) - max(bottoms[a]) for a, b in zip(rows, rows[1:])
            if tops.get(b) and bottoms.get(a)]
    style = [f"grid-template-columns:{tracks}"]
    if gaps:
        style.append(f"row-gap:{_px(float(median(gaps)))}")
    every_top = [t for ts in tops.values() for t in ts]
    every_bottom = [b for bs in bottoms.values() for b in bs]
    # In reading order in the markup too, not only on the screen: a reader
    # of the HTML — and `project()` — meets them row by row, left to right.
    return _Row("grid",
                "".join(markup for _, markup in sorted(cells, key=lambda c: c[0])),
                list(zones), min(every_top) if every_top else None,
                max(every_bottom) if every_bottom else None, style)


SAME_HEIGHT = 0.01
"""How far apart, as a share of the page's height, two cards' frames may
stand in height and still be copies drawn one height: `darkdeck_0009`'s
four tiles and `catalogue_0015`'s rows of cards are one height to the pixel."""


def _copies(row: list[Zone]) -> bool:
    """Whether a grid row is drawn cards of one height — spec 0012, G4."""
    frames = [z.frame for z in row if z.boxed and z.frame is not None]
    if len(row) < 2 or len(frames) != len(row):
        return False
    heights = [f.bottom - f.top for f in frames]
    return max(heights) - min(heights) <= SAME_HEIGHT


def _rgb(colour: tuple[int, int, int]) -> str:
    return f"rgb({colour[0]},{colour[1]},{colour[2]})"


def _toward(ink: tuple[int, int, int], ground: tuple[int, int, int],
            part: float) -> tuple[int, int, int]:
    """Ink moved `part` of the way toward the ground, as a colour."""
    near = [round(i + (g - i) * part) for i, g in zip(ink, ground)]
    return near[0], near[1], near[2]


def _mix(ink: tuple[int, int, int], ground: tuple[int, int, int], part: float) -> str:
    """Ink moved `part` of the way toward the ground.

    Muted text and rules are not measured — they are quieter versions of the
    ink, and the only thing that makes them quiet is how close to the ground
    they sit. Hard-coding them cannot work once the ground moves: `--muted:#666`
    is grey-on-white by design and near-invisible on `darkdeck_0009`'s black,
    while `--rule:#e0e0e0` stops being a hairline and becomes the brightest
    thing on that page.
    """
    return _rgb(_toward(ink, ground, part))


def _style_css(document: Document) -> str:
    """The measured Style Record, as CSS that overrides the house defaults.

    **A second `<style>` after the first, and that is deliberate.** The base
    stylesheet carries a `prefers-color-scheme: dark` block, and a measured
    palette written into `:root` above it would lose to that block on any
    machine in dark mode — which is precisely the harness fault Thread 0 spent a
    day finding, arriving by a different route. Later rules win, so these do.

    Emitted only for what was actually measured. A `Document` with neither a
    Style nor a width — a hand-built one in a test, an IR written before this
    existed — gets nothing here and renders exactly as it always did.

    `accent` and `shade` are omitted when the page has neither, rather than
    given a fallback. Inventing an accent would put a saturated colour in our
    output that the source does not have, and the scorer would find it: T5
    compares the most-saturated non-neutral on each side, so a fabricated
    accent turns a clean 0.00 into a finding.
    """
    # `document.page_px` was carried and ignored from run 89 to spec 0012:
    # at the source's width `invoice_0002`'s `dl` rows re-wrapped and its
    # beside score fell, and the shelf note asked for "a real column model"
    # first. Spec 0008's lanes and Regions are that model, and spec 0012, G5
    # acts on the width — see `_measure`.
    rules: list[str] = []
    # Spec 0009, step D, 4b — emitted only where there is a rule to draw, so a
    # page without one renders as it did. Since spec 0012, G3a, each rule
    # carries its own border: this is the place it takes in a gap nobody
    # measured, and a line of several rules side by side.
    if furnish.anchor(document).between:
        rules.append(".separator { margin:-0.875rem 0 0.875rem; }")
        rules.append(".rules { display:flex; } .rules > div { flex:none; }")
    if _has_fields(document):
        rules.extend(FIELD_CSS)
    if any(zone.kind is Kind.PAIRS and zone.align not in TEXT_ALIGN
           and _printed_lines(zone, document) is not None for zone in document.zones):
        rules.extend(PLACED_CSS)
    if _alone(document):
        rules.extend(LINE_CSS)
    if any(_rows_read(zone) for zone in document.zones if zone.kind is Kind.TABLE):
        rules.extend(ROWS_CSS)
    if any(row.gap is not None for zone in document.zones for row in zone.rows):
        rules.extend(SPACED_CSS)
    if any(row.leader is not None and row.leader.kind != "none"
           for zone in document.zones for row in zone.rows):
        rules.extend(LEADER_CSS)
    if any(block.lines and block.lines[0].display == "cap"
           for zone in document.zones for block in zone.blocks):
        rules.append(CAP_CSS)
    if any(inset.cap for held in _insets(document).values() for inset in held):
        rules.append(INSET_CSS)

    style = document.style
    if style is None:
        return _wrap([], rules)

    # Spec 0010, step D1 — the body at the page's own size. Only `body`: every
    # other size is in ems of it, and `.doc`'s width is in rems, which it
    # leaves alone.
    if style.body_px is not None:
        # `--body` is what a Cell's measured size is in ems of (4a): an
        # element's own `em` is its parent's, and a footer's is 0.875 of it.
        body = round(_page(document).body, 2)
        rules.append(f"body {{ font-size:{body:g}px;"
                     f" --body:{body:g}px; }}")
    rules.extend(_measure(document))
    if _SLOTS.get() is not None:
        rules.append(SLOTTED_CSS)
    if style.face in FACE_CSS:
        rules.append(f"body {{ font-family:{FACE_CSS[style.face]}; }}")
    elif _SANS.get() != OWN_FACE["sans"]:
        rules.append(f"body {{ font-family:{_SANS.get()}; }}")
    root = [
        f"--page-bg:{_rgb(style.page_bg)}",
        f"--ink:{_rgb(style.ink)}",
        f"--muted:{_mix(style.ink, style.page_bg, 0.33)}",
        f"--rule:{_mix(style.ink, style.page_bg, 0.85)}",
    ]
    # **`--shade` is derived, never the measured `Style.shade`.** The renderer
    # shades table header rows whether or not the source does, so the token has
    # to exist — but filling it with a page-wide measurement puts a colour on
    # the page that nothing on the page is: `receipt_0010` got heavy beige bars
    # and `menu_0012` tan ones, on sources with no fill anywhere, and
    # `cv_0013`'s came out accent blue. Two discriminators were built to tell a
    # real shaded band from antialiasing and texture — coverage share, and the
    # longest run of rows that are mostly the colour — and **neither separated
    # them** on the corpus (`receipt_0010` 2.7% against `invoice_0002`'s real
    # 1.9%; runs of 0-2 across the board). A-1's rule applies: do not build a
    # third without a new kind of evidence.
    #
    # A whisper of ink into the ground is the least wrong answer — it lands
    # near the `#f4f4f4` it replaces on a light page and stays dark on a dark
    # one, and it can never introduce a hue. **The measured fills are not
    # discarded**: they are per-Zone, they were accurate on `invoice_0002`,
    # `nonlatin_0014`, `form_0007` and `darkdeck_0009`, and they are emitted as
    # inline styles by `_inline_style`. Region colour is a region measurement.
    root.append(f"--shade:{_mix(style.ink, style.page_bg, 0.94)}")
    if style.accent is not None:
        # Declared and deliberately **not spent**. Every rule tried so far
        # invented the colour somewhere the source does not put it: colouring
        # `h1` text turned all of `sample_css_0004`'s dark navy headings blue,
        # and underlining `h1` instead put three rules on `sample_semantic_0005`
        # that its source does not draw. The measurement is sound and is in the
        # IR; where a page *puts* its accent is a detection problem this thread
        # has not solved. The token stays so a later pass can spend it without
        # re-measuring, and so the IR and the CSS agree about what was found.
        root.append(f"--accent:{_rgb(style.accent)}")

    return _wrap(root, rules)


def _measure(document: Document) -> list[str]:
    """The page's own width and margins — spec 0012, G5 — where the house
    drew every page in a 52rem column with 2rem round it.

    The body is padded to the page's margins and `.doc` is as wide as the
    page's type, so at the source's width every line wraps where the page
    wraps it; in a wider window the page stays centred. A frame round the
    page is `.doc`'s border (`_page_frame`), so the margins are outside it.
    **A photographed page is its paper**: `.doc` is drawn on the paper's
    ground at the paper's place and share of the picture, padded to its
    margins on the paper, and the body takes the colour round it."""
    if document.page_px is None or document.style is None:
        return []
    boxes = [zone.bbox for zone in document.zones if zone.bbox is not None]
    if not boxes:
        return []
    page = _page(document)
    frame = furnish.anchor(document).page
    content = (_held(document) if frame is not None else _content(document)) \
        or _union(boxes)
    tops = [t for zone in document.zones if (t := _top(zone, page)) is not None]
    bottoms = [b for zone in document.zones
               if (b := _bottom(zone, page, plain=_on_its_ground(zone, document))) is not None]
    if frame is not None:
        edges = (frame.bbox.top * page.y, page.x - frame.bbox.right * page.x,
                 page.y - frame.bbox.bottom * page.y, frame.bbox.left * page.x)
    else:
        edges = (min(tops, default=0.0), page.x - content.right * page.x,
                 page.y - max(bottoms, default=page.y), content.left * page.x)
    wide = (content.right - content.left) * page.x
    paper = document.source.paper
    if paper is None:
        return [f"body {{ padding:{' '.join(_px(e) for e in edges)}; }}",
                f".doc {{ max-width:{wide:.0f}px; }}"]
    across, down = document.source.width, document.source.height
    around = (paper.top * down, across - paper.right * across,
              down - paper.bottom * down, paper.left * across)
    rules = [f"body {{ padding:{' '.join(_px(e) for e in around)}; }}",
             f".doc {{ max-width:{wide:.0f}px; padding:{' '.join(_px(e) for e in edges)};"
             " background:var(--page-bg); }"]
    if document.source.surround is not None:
        rules.append(f"html, body {{ background:{_rgb(document.source.surround)}; }}")
    return rules


def _content(document: Document) -> BBox | None:
    """How far across the page's content reaches — spec 0012, G5: as far as
    anything it draws, since a card's frame and a rule run past the type
    they hold (`sample_css_0004`). Inside a page frame the type sets it, as
    `_page_frame` pads."""
    boxes = [zone.bbox for zone in document.zones if zone.bbox is not None]
    if not boxes:
        return None
    if furnish.anchor(document).page is None:
        boxes += [*(zone.frame for zone in document.zones if zone.frame is not None),
                  *(item.bbox for item in document.furniture)]
    return _union(boxes)


ALIGN_SLACK = 1.0
"""How far apart, in ems of the body, two edges may stand and still be
one edge — spec 0012, G6. Half of it for the edges of a column's entries,
which are set to one edge exactly."""

CENTRED_ROOM = 2.0
"""The room, in ems, an entry must leave on both sides to be centred."""

FLUSH_ROOM = 4.0
"""The room, in ems, an entry must leave on one side to be set flush to
the other."""

ONE_LINE = 1.8
"""How tall, in its own size, a box may be and hold one printed line."""

BREAK_ROOM = 1.5
"""The room, in ems, a line must leave after the next line's first word
for the page to have broken it, not wrapped it."""


@dataclass(frozen=True)
class _Lane:
    """The measure a Zone's lines are set in, across, normalised, and
    whether the Zone has it to itself."""

    low: float
    high: float
    alone: bool


def _lane(zone: Zone, document: Document) -> _Lane | None:
    """Spec 0012, G6: a Zone's lane in a `columns` Region, or the page's
    content, narrowed by the Zones beside it in that lane."""
    box = zone.bbox
    if box is None:
        return None
    home = furnish.container(box, document.regions)
    mates = [other.bbox for other in document.zones if other.bbox is not None
             and furnish.container(other.bbox, document.regions) == home]
    whole = _content(document) if home is None else _union(mates)
    if whole is None:
        return None
    low, high, alone = whole.left, whole.right, True
    for other in mates:
        if other is box or min(other.bottom, box.bottom) <= max(other.top, box.top):
            continue
        if other.right <= box.left:
            low, alone = max(low, other.right), False
        elif other.left >= box.right:
            high, alone = min(high, other.left), False
    return _Lane(low, high, alone)


def _spread(values: Sequence[float], page: _Page) -> float:
    return (max(values) - min(values)) * page.x / page.body


def _set(block: Block, lane: _Lane, page: _Page) -> str | None:
    """How the page sets one Block in its lane, from its entries' boxes —
    spec 0012, G6. `centre`, `right` or `left` for entries of one printed
    line each; `spans` where the Block reaches both edges; `even` for taller
    entries with even room both sides, which may be centred lines or an
    indented column — the boxes cannot say which; None otherwise, and where
    no entry has a box. Entries with no box are left out of the judgement:
    the paper's equation, between two lines that span its column."""
    located = [cell.bbox for cell in block.lines if cell.bbox is not None]
    if not located:
        return None
    extent = _union(located)
    left = (extent.left - lane.low) * page.x / page.body
    right = (lane.high - extent.right) * page.x / page.body
    if left <= ALIGN_SLACK and right <= ALIGN_SLACK:
        return "spans"
    even = (min(left, right) > CENTRED_ROOM
            and abs(left - right) <= max(ALIGN_SLACK, 0.15 * max(left, right)))
    size = _drawn_size(block) * page.body
    if any((box.bottom - box.top) * page.y > ONE_LINE * size for box in located):
        return "even" if even else None
    if len(located) > 1:
        if _spread([box.left for box in located], page) <= ALIGN_SLACK / 2:
            return "left"
        if _spread([box.right for box in located], page) <= ALIGN_SLACK / 2:
            return "right" if left > FLUSH_ROOM else None
        middles = [(box.left + box.right) / 2 for box in located]
        return "centre" if even and _spread(middles, page) <= ALIGN_SLACK else None
    if even:
        return "centre"
    if right <= ALIGN_SLACK and left > FLUSH_ROOM:
        return "right"
    if left <= ALIGN_SLACK and right > FLUSH_ROOM:
        return "left"
    return None


def _block_aligns(zone: Zone, document: Document) -> dict[int, str]:
    """Each Block's `text-align`, by id, where the page sets it otherwise
    than its Zone — spec 0012, G6: `report_0011`'s centred footer under a
    footnote; the paper's centred heads over their columns. Only for a Zone
    with its lane to itself, whose box is the lane: beside another, its box
    is its share of a row. **A Zone of centred Blocks is centred whole**,
    the Blocks with no box with it — the certificate's `✦ ✦ ✦` under its
    title — unless one of them is set otherwise."""
    lane = _lane(zone, document)
    if lane is None or not lane.alone:
        return {}
    page = _page(document)
    sets = [_set(block, lane, page) for block in zone.blocks]
    drawn = zone.align if zone.align in ("centre", "right") else "left"
    if (drawn != "centre" and "centre" in sets
            and all(each in ("centre", "even", None) for each in sets)):
        return {id(block): "center" for block in zone.blocks}
    return {id(block): TEXT_ALIGN.get(each, "left")
            for block, each in zip(zone.blocks, sets)
            if each in ("centre", "right", "left") and each != drawn}


INDENT = (0.5, 4.0)
"""How far, in ems, a paragraph's first line may start right of its others
to be a first-line indent — spec 0012, G6: the paper's 1.2."""


def _indent(block: Block, page: _Page) -> str:
    """A paragraph's first-line indent, from its lines' boxes: the first
    starts right of the others, half of which at least start together — the
    paper's equation and its number are among them. Three located lines at
    least: two of a centred Block start apart by chance."""
    located = [cell.bbox for cell in block.lines if cell.bbox is not None]
    if len(located) < 3 or block.lines[0].bbox is None:
        return ""
    first, rest = located[0], located[1:]
    least = min(box.left for box in rest)
    together = [box for box in rest if (box.left - least) * page.x <= ALIGN_SLACK / 2 * page.body]
    if 2 * len(together) < len(rest):
        return ""
    into = (first.left - least) * page.x
    if not INDENT[0] <= into / page.body <= INDENT[1]:
        return ""
    return f"text-indent:{_px(into)}"


def _broken(block: Block, lane: _Lane, page: _Page) -> tuple[set[int], set[int]]:
    """Where the page breaks a Block's lines rather than wrapping them, and
    which lines it sets flush right on their own — spec 0012, G6.

    A line is broken, not wrapped, when the next line's first word would
    have fitted after it with `BREAK_ROOM` to spare: the letter's `Enc.` and
    `cc:`, the certificate's `Helena Brandt` over `COURSE LEADER`, the
    paper's line before its equation. The measure is the lane, narrowed on
    both sides by the Block's own indent; a centred Block is measured by its
    lines' widths. A line of a left-set Block that starts past the middle of
    the lane and ends at its edge, where every other line starts in the
    lane's left half, is set flush right on its own: the paper's equation
    number. Nothing is judged in a Block that runs out of its lane. Returns
    the indices a break comes before, and the indices set flush right."""
    located = [cell.bbox for cell in block.lines if cell.bbox is not None]
    em = page.body / page.x
    slack = ALIGN_SLACK * em
    if not located or any(box.left < lane.low - slack or box.right > lane.high + slack
                          for box in located):
        # A Block that runs out of its lane has no measure to judge by:
        # `pricing_0017`'s Zones, cut through its middle card (step U).
        return set(), set()
    least = min(box.left for box in located)
    middles = [(box.left + box.right) / 2 for box in located]
    centred = (len(located) > 1
               and _spread([box.left for box in located], page) > ALIGN_SLACK / 2
               >= _spread(middles, page))
    high = lane.high - max(0.0, least - lane.low)
    widths = sorted((cell.bbox.right - cell.bbox.left) / len(cell.text)
                    for cell in block.lines if cell.bbox is not None and cell.text)
    per = widths[len(widths) // 2] if widths else 0.0
    middle = (lane.low + lane.high) / 2
    breaks, right = set(), set()
    for index, (line, after) in enumerate(zip(block.lines, block.lines[1:]), start=1):
        box = after.bbox
        if box is not None and line.bbox is not None and _beside(line.bbox, box):
            # On the printed line of the one before — spec 0019, C1: the
            # certificate's three stars, each a Cell, placed side by side.
            continue
        if (not centred and box is not None and box.left > middle
                and lane.high - box.right <= ALIGN_SLACK * em
                and all(other.left < middle for other in located if other is not box)):
            right.add(index)
            continue
        if line.bbox is None or not after.text.split():
            continue
        need = (len(after.text.split()[0]) + 1) * per
        room = ((lane.high - lane.low) - (line.bbox.right - line.bbox.left) if centred
                else high - line.bbox.right)
        if room - need > BREAK_ROOM * em:
            breaks.add(index)
    return breaks, right


def _beside(before: BBox, box: BBox) -> bool:
    """Whether `box` stands after `before` on its printed line: sharing
    half the shorter's height, and starting where `before` ends or later."""
    shared = min(before.bottom, box.bottom) - max(before.top, box.top)
    shorter = min(before.bottom - before.top, box.bottom - box.top)
    return shorter > 0 and shared > 0.5 * shorter and box.left >= before.right


def _wrap(root: list[str], rules: list[str]) -> str:
    """Custom properties and rules as one `<style>`, or nothing at all."""
    if not root and not rules:
        return ""
    declared = f":root {{ {'; '.join(root)}; }}\n" if root else ""
    return f"<style>{declared}" + "\n".join(rules) + "</style>\n"


def _infer_title(document: Document) -> str | None:
    for zone in document.zones:
        for block in zone.blocks:
            if block.kind == "heading" and block.lines:
                return block.lines[0].text
    return None


MIN_ON_FILL = 0.35
"""How far a Zone's ink must sit from its own fill before it is legible.

The same figure as `style.MIN_INK_CONTRAST`, and the same reasoning: below it
the two colours are not telling a reader anything apart. Measured on
`cv_0013`, whose page ground reads white, whose ink reads **(38,51,63)**, and
whose sidebar Zone's measured fill is **(38,51,63) — the same colour**. The
renderer painted the panel and then set the type on it in the panel's own
colour, so the whole sidebar arrived invisible.

An ink measured against the *page* says nothing about a region the page does
not share a colour with. A filled Zone chooses its own.
"""

INK_ON_DARK = (232, 232, 232)
INK_ON_LIGHT = (26, 26, 26)
"""The two safe defaults, used only when the document's own ink is unreadable
on a Zone's fill. Not a palette: a legibility floor."""


def _readable_on(fill: tuple[int, int, int],
                 ink: tuple[int, int, int] | None = None) -> tuple[int, int, int] | None:
    """An ink for this fill, or None to leave the document's own ink alone.

    Returns a colour only when the document's ink would be illegible on this
    fill — the common case is a Zone whose fill is close to the page's, where
    the page's ink is exactly right and overriding it would invent a colour.
    """
    from .style import _contrast  # local import: render owns no CV of its own

    if ink is not None and _contrast(ink, fill) >= MIN_ON_FILL:
        return None
    lighter = sum(fill) > 382
    return INK_ON_LIGHT if lighter else INK_ON_DARK


COLUMN_REM = 6.0
"""Width a table column is assumed to want, when a Zone reserves room.

**Measured on 2026-09-22, and it sits in a narrow window rather than on a
plateau — say so before moving it.** `.band > * { flex:1 1 12rem; min-width:0 }`
lets a flex child shrink below its own content and `.table-wrap`'s
`overflow-x:auto` then clips the overflow, which in a screenshot is silent.
Three of fifteen renders clipped and none of the fifteen sources did:
`statement_0006`'s transactions table had 256px for the 569px it needed,
`darkdeck_0009`'s service table 400 for 467, and `cv_0013`'s sidebar pairs 256
for 368. Recall said the text was present; the picture did not contain it.

Reserving `columns x COLUMN_REM` lets `.band`'s existing `flex-wrap` put a wide
Zone on its own line instead of crushing it. Swept over the corpus with
everything else held fixed, counting clips against `beside_agreement`:

| rem | clips left | beside | what it costs |
|---|---|---|---|
| 0 | 3 | 0.717 | — |
| 5 | 3 | 0.717 | nothing, and fixes nothing |
| **6** | **1** | **0.719** | **nothing** |
| 7 | 1 | 0.715 | `catalogue_0015` 0.227 -> 0.200 |
| 8 | 1 | 0.708 | and `darkdeck_0009` 0.867 -> 0.856 |
| 10 | 1 | 0.706 | `catalogue_0015` down to 0.085 |

Six clears `statement_0006` and `darkdeck_0009` and **improves** the hard tier.
Seven begins prising `catalogue_0015`'s nine-card grid apart. Five does
nothing. There is no plateau here, so re-measure rather than nudge.
"""

PAIRS_REM = 0.0
"""The same reservation for a label/value list — **measured, and not shipped.**

`cv_0013`'s sidebar is the corpus's only clipped pairs list, 256px for the
368px it wants, and every reservation large enough to fix it costs the hard
tier. Swept with `COLUMN_REM` held at 0:

| rem | cv_0013 clip | beside | what it costs |
|---|---|---|---|
| 18, 20 | still clipped | 0.717 | nothing, and fixes nothing |
| 22 | still clipped | 0.715 | `cv_0013` 0.450 -> 0.429 |
| 24 | **fixed** | 0.712 | `cv_0013` 0.450 -> 0.409, `catalogue_0015` 0.227 -> 0.194 |
| 28 | fixed | 0.678 | `invoice_0002` 0.640 -> 0.250, `nonlatin_0014` 0.912 -> 0.662 |

Buying the clip by breaking `beside_agreement` is a T3 regression, and spec
0007 fails a phase on the hard tier regardless of what improved. A pairs list
has no column count to reserve against, so the fix is not a bigger number — it
is knowing how wide the list actually is, which is A2's question. Left at zero
and **reported** instead: `Layout.clipped` now carries it, so it is a number on
the report rather than something only a picture shows.
"""


def _reserved(zone: Zone) -> float:
    """How many rem this Zone's content needs before it starts being clipped.

    **None on a parsed page** (`_SLOTS`): its Zones take the width the page
    gives them, and a row never wraps one under another."""
    if _SLOTS.get() is not None:
        return 0.0
    if zone.kind is Kind.TABLE:
        columns = max((len(row.cells) for row in zone.rows), default=0)
        return columns * COLUMN_REM
    if zone.kind is Kind.PAIRS:
        return PAIRS_REM
    return 0.0


def _inline_style(zone: Zone,
                  document_ink: tuple[int, int, int] | None = None, *,
                  plain: bool = False, extra: str = "") -> str:
    """A Zone's measured fill, as an inline style.

    Inline rather than a class, because the colour is per Zone: one document can
    hold a white card, a grey card and a tinted one, and there is no fixed set
    of classes that covers what a page might do. The palette-wide values stay in
    custom properties on `:root`; only what varies Zone by Zone lands here.

    Carries more per-Zone facts for the same reason. **The ink is chosen
    against the Zone's own fill, not the page's ground** — see `_readable_on`.
    A Zone reserves the width its content needs, so the band wraps around
    it instead of clipping it — see `COLUMN_REM`. And its lines are set where
    the page sets them — `Zone.align`, spec 0011, step 1c.

    `plain` leaves the fill to a frame drawn round the Zone — see `_framed`.
    """
    parts = []
    marker = ""
    if zone.fill is not None and not plain:
        # Spec 0035: a fill the layer draws under the Zone is not painted
        # again, and one it does not is drawn in the layer on the Zone's
        # box (`_grounded`); a line on another fill is inked for it
        # (`_marks`).
        if not _LAYER.get():
            parts.append(f"background:{_rgb(zone.fill)}")
        elif not _layer_fill(zone.bbox, zone.fill):
            marker = _grounded(f"background:{_rgb(zone.fill)}")
        ink = _readable_on(zone.fill, document_ink)
        if ink is not None:
            parts.append(f"color:{_rgb(ink)}")
    reserved = _reserved(zone)
    if reserved:
        parts.append(f"min-width:min({reserved:g}rem,100%)")
    if zone.align in TEXT_ALIGN:
        parts.append(f"text-align:{TEXT_ALIGN[zone.align]}")
    if zone.face in OWN_FACE:
        parts.append(f"font-family:{_own_face(zone.face)}")
    if extra:
        parts.append(extra)
    return (f' style="{";".join(parts)}"' if parts else "") + marker


def _title_band(zone: Zone) -> BBox | None:
    """Where a Zone's Title line lies on the page (`shapes.title_box`),
    while a page is drawn (`_DRAWING`)."""
    drawing = _DRAWING.get()
    if drawing is None:
        return None
    page = _page(drawing[0])
    return shapes_module.title_box(zone, furnish._entries(zone), page.body / page.y)


TEXT_ALIGN = {"centre": "center", "right": "right", "justify": "justify"}
"""`Zone.align` and `Zone.title_align` as CSS. Left is the house default and
draws nothing; `justify` is a prose Zone's only (spec 0012, G6)."""


def _inline_title_style(zone: Zone, extra: str = "") -> str:
    """The Title bar's measured fill, when the source draws one, the Title's
    printed size — spec 0010, step D2 — where its line sits over the
    Zone — spec 0011, step 1c — and the rules the page draws beside or
    under it — spec 0012, G3a."""
    rules = [extra] if extra else []
    marker = ""
    if zone.title_fill is not None and not _layer_fill(_title_band(zone), zone.title_fill):
        if _LAYER.get():
            marker = _grounded(f"background:{_rgb(zone.title_fill)}")
        else:
            rules.append(f"background:{_rgb(zone.title_fill)}")
    if zone.title_size is not None:
        rules.append(f"font-size:{zone.title_size:.2f}em")
    if _display(zone.title_size) and zone.face in (None, "sans"):
        rules.append(_display(zone.title_size))
    if zone.title_align in TEXT_ALIGN:
        rules.append(f"text-align:{TEXT_ALIGN[zone.title_align]}")
    if zone.title_caps:
        rules.append("font-variant:small-caps")
    if zone.title_bold is False:
        # Spec 0019, C2: a Title the page prints regular.
        rules.append("font-weight:400")
    return (f' style="{";".join(rules)}"' if rules else "") + marker


def _zone(zone: Zone, document: Document, *, plain: bool = False,
          extra: str = "") -> str:
    """Render one Zone, with the chrome the **source** draws and no other.

    **This used to key off the Title, and that was the fault.** Having a caption
    turned a Zone into a bordered panel with a shaded title bar, on the
    reasoning that documents which caption a block that way read as panels.
    Some do. Most of this corpus does not, and the rule drew a card round every
    titled Zone on roughly ten documents — a full-width blue banner across
    `sample_css_0004`'s cards, and heavy grey bars over `receipt_0010`, which
    draws no fill anywhere on the page. It was invisible in every scored axis
    and obvious the moment a render was opened beside its source.

    So the border comes from `Zone.boxed`, the panel fill from `Zone.fill` and
    the bar from `Zone.title_fill` — all three measured off the Source Image by
    `style.chrome`, all three defaulting to nothing. A Zone nobody measured
    renders as plain text on the page, which is what the majority of real Zones
    actually are. A Zone inside a frame it shares is drawn `plain`: the frame
    is its card.
    """
    return _section(zone, _zone_body(zone, document), document,
                    plain=plain, extra=extra)


def _section(zone: Zone, body: str, document: Document, *, plain: bool,
             extra: str) -> str:
    classes = f"zone zone-{zone.role.value}"
    if zone.boxed and not plain and not _ringed(zone, document):
        classes += " boxed"
    elif zone.fill is not None and not plain:
        classes += " filled grounded" if _on_its_ground(zone, document) else " filled"

    own, titled, lead = _furnished(zone, document, plain=plain)
    gap = _title_gap(zone, document, classes)
    if gap:
        titled = ";".join(part for part in (titled, gap) if part)
    # The Title's own ink, where it is not the one it would be drawn in.
    house = document.style.ink if document.style is not None else None
    if zone.fill is not None and not plain:
        house = _readable_on(zone.fill, house) or house
    if (zone.title_color is not None and house is not None
            and _apart(zone.title_color, house) > COLOUR_APART):
        titled = ";".join(part for part in (titled, f"color:{_rgb(zone.title_color)}")
                          if part)
    bar = ' class="zone-title barred"' if zone.title_fill else ' class="zone-title"'
    if (zone.boxed and not plain and "border:" not in own
            and _layer_frame(zone.frame or zone.bbox, document)):
        # Spec 0035: the layer draws the frame; the box keeps its place.
        own = ";".join(part for part in (own, "border-color:transparent") if part)
    style_of = _inline_style(
        zone, document.style.ink if document.style else None,
        plain=plain, extra=";".join(part for part in (extra, own) if part))
    # Spec 0017, 2b: a Title drawn as its first value's label is a line of
    # the Zone's grid, not a heading over it.
    labelled = (_title_as_label(zone) and zone.align not in TEXT_ALIGN
                and _printed_lines(zone, document) is not None)
    text = _anchored(("title", _index(document, zone)), html.escape(zone.title or ""))
    if _SLOTS.get() is not None and zone.title_lines:
        # Spec 0030, step 3: held to the lines the page prints it in.
        text = f'<span data-lines="{zone.title_lines}">{text}</span>'
    title = (
        f"<h2{bar}{_inline_title_style(zone, titled)}>{text}</h2>"
        if zone.title and not labelled else ""
    )
    if title:
        body = f'<div class="zone-body">{body}</div>'
    return f'<section class="{classes}"{style_of}>{lead}{title}{body}</section>'


TITLE_INK = 0.33
"""How far below its line box's top a Title's ink starts, in ems of its
own size: `ABOVE_INK["title"]` less `h2.zone-title`'s `.55em` padding."""

LINE_HEIGHT = 1.5
"""The house line height (`body`'s `font`), which a Title inherits."""


def _title_gap(zone: Zone, document: Document, classes: str) -> str:
    """The space under a Zone's Title, as the page prints it, on a page
    drawn top-down (`_SLOTS`) — spec 0030, step 2: from the Title's ink top
    (the Zone's top, as `_opens` takes it) to its first placed line, less
    what the Title's line box reaches below its ink and what the first
    block draws above its own (`_opens` of the Zone without its Title).
    The house drew `.55em` under every Title, over 135 dev Titles 8 px
    more than printed on average. '' for a Title in a bar or a card, whose
    padding is drawn round it, and where the page's line is not placed."""
    if (_SLOTS.get() is None or not zone.title or zone.bbox is None
            or zone.title_fill is not None or "boxed" in classes
            or ("filled" in classes and "grounded" not in classes)):
        return ""
    placed = furnish._entries(zone)
    if not placed:
        return ""
    page = _page(document)
    size = (zone.title_size or 0.95) * page.body
    printed = (min(box.top for box in placed) - zone.bbox.top) * page.y
    drawn = size * (LINE_HEIGHT - TITLE_INK) + _opens(replace(zone, title=None)) * page.body
    return f"padding-bottom:{_px(printed - drawn)}"


def _reach(zone: Zone) -> list[BBox]:
    """The boxes a Zone's content covers on the page: everything `locate`
    placed, and, on a parsed page (`_SLOTS`) where some of its text was not
    placed, the Zone's own box — a box is padded from its frame to its
    content, and content nobody placed is still there. c0274's table, its
    paragraph unplaced, was padded 647 px from the right to its label
    and drew the paragraph in a sliver."""
    placed = furnish._entries(zone)
    if _SLOTS.get() is None or zone.bbox is None:
        return placed
    cells = [line for block in zone.blocks for line in block.lines]
    cells += [cell for pair in zone.pairs for cell in (pair.label, pair.value)]
    cells += [cell for row in zone.rows for cell in row.cells]
    if any(cell.bbox is None and cell.text.strip() for cell in cells):
        return placed + [zone.bbox]
    return placed


def _furnished(zone: Zone, document: Document, *,
               plain: bool) -> tuple[str, str, str]:
    """What the page draws on this Zone, from `furnish`: the section's own
    borders, its Title's, and a hatch drawn over its top — spec 0012, G3a.

    Each border keeps the space the page leaves between it and the type:
    a side bar's from the Zone's ink, a rule under the Zone from its last
    line, a frame from its entries — less what the stylesheet already draws
    round the ink. A Zone drawn as a card or a fill keeps the card's own
    padding inside its bar."""
    anchors = furnish.anchor(document)
    index = _index(document, zone)
    page = _page(document)
    own: list[str] = []
    titled: list[str] = []
    lead = ""
    box = zone.bbox
    entries = _union(_reach(zone)) if _reach(zone) else box
    padded = zone.boxed or (zone.fill is not None and not plain)

    if (not plain and not zone.title and _own_frame(zone)
            and index not in anchors.boxes and zone.kind is not Kind.FIGURE):
        assert zone.frame is not None
        # Not round a figure: a mark — the certificate's seal, its lines
        # placed since spec 0019, C1 — is drawn in its own shape.
        # Spec 0012, G4: a card keeps the inset the page gives it, from its
        # frame to its type — `catalogue_0015`'s cards, which a card with no
        # Title drew with its type against the border.
        own.append(_inset(zone.frame, _reach(zone), page, zone))
    frame = anchors.boxes.get(index)
    if zone.boxed and zone.outlined is False and frame is None and not plain:
        # Spec 0028: a box the page paints and draws no line round.
        own.append("border-color:transparent")
    if frame is not None and not plain:
        own.append(_transparent(frame, page) if _layer_draws(frame) else _line(frame, page, None))
        if not zone.boxed and entries is not None:
            width = max(1, round(frame.thickness * page.x))
            edge = frame.bbox
            own.append(
                f"padding:{_px((entries.top - edge.top) * page.y - width - _opens(zone) * page.body)} "
                f"{_px((edge.right - entries.right) * page.x - width)} "
                f"{_px((edge.bottom - entries.bottom) * page.y - width - _closes(zone) * page.body)} "
                f"{_px((entries.left - edge.left) * page.x - width)}")
    side = anchors.sides.get(index)
    if side is not None and box is not None:
        own.append(_line(side, page, "left"))
        if not padded:
            own.append(f"padding-left:{_px((box.left - side.bbox.right) * page.x)}")
    rule = anchors.dividers.get(index)
    if rule is not None and box is not None:
        # Spec 0028: a rule down a row's gutter, before the Zone right of
        # it; a Zone set centred between two rules is centred between them.
        own.append(_line(rule, page, "left"))
        if not padded and zone.align != "centre":
            own.append(f"padding-left:{_px((box.left - rule.bbox.right) * page.x)}")
    rule = anchors.tops.get(index)
    if rule is not None and entries is not None:
        own.append(_line(rule, page, "top"))
        own.append(f"padding-top:{_px((entries.top - rule.bbox.bottom) * page.y - _opens(zone) * page.body)}")
    rule = anchors.bottoms.get(index)
    if rule is not None and box is not None:
        own.append(_line(rule, page, "bottom"))
        own.append(f"padding-bottom:{_px((rule.bbox.top - box.bottom) * page.y - _closes(zone, plain=plain) * page.body)}")
    bar = anchors.title_sides.get(index)
    if bar is not None and box is not None:
        titled.append(_line(bar, page, "left"))
        if not zone.title_fill:
            titled.append(f"padding-left:{_px((box.left - bar.bbox.right) * page.x)}")
    rule = anchors.under_title.get(index)
    if rule is not None:
        titled.append(_line(rule, page, "bottom"))
    hatch = anchors.hatches.get(index)
    if hatch is not None and not _layer_draws(hatch):
        # A band across the top of the Zone's box, behind whatever the page
        # prints over it; the entries below it are pushed under it by the
        # Zone's own body — see `_below_hatch`.
        holder = zone.frame or box
        assert holder is not None
        own.append(_hatching(hatch, page, "background-image"))
        own.append(f"background-size:100% {_px((hatch.bbox.bottom - holder.top) * page.y)};"
                   "background-repeat:no-repeat")
    band = anchors.bands.get(index)
    if band is not None and not _layer_fill(band.bbox, band.color):
        # Spec 0016, 3b: a solid fill across the Zone's top, drawn as a
        # hatch is; the entries below it are pushed under it.
        holder = zone.frame or box
        assert holder is not None
        colour = _rgb(band.color)
        own.append(f"background-image:linear-gradient({colour},{colour});"
                   f"background-size:100% {_px((band.bbox.bottom - holder.top) * page.y)};"
                   "background-repeat:no-repeat")
    return ";".join(own), ";".join(titled), lead


def _inset(box: BBox, entries: list[BBox], page: _Page, zone: Zone | None = None,
           width: int = 1) -> str:
    """The padding that keeps a box's type where the page sets it inside
    it — spec 0012, G4: from the box's edge to its placed entries, less what
    the stylesheet draws round the ink and the box's own border. The right
    side is the left's: a line of type stops where it stops, not at the
    padding. **For D2, both are the nearer side's** — spec 0027, cause 4:
    c0153's `$3,400`, set right in its field box, padded 187 px both sides
    from its left, outgrew its half of the row and drew the box beside it
    under it."""
    if not entries:
        return ""
    ink = _union(entries)
    above = _opens(zone) if zone is not None else 0.0
    below = _closes(zone) if zone is not None else 0.0
    inset = ink.left - box.left
    if zone is not None and any(line.readings and line.readings[0].engine == ENGINE
                                for block in zone.blocks for line in block.lines):
        inset = min(inset, box.right - ink.right)
    side = _px(inset * page.x - width)
    return (f"padding:{_px((ink.top - box.top) * page.y - width - above * page.body)} "
            f"{side} "
            f"{_px((box.bottom - ink.bottom) * page.y - width - below * page.body)} "
            f"{side}")


def _below_hatch(zone: Zone, document: Document,
                 tops: list[float | None]) -> tuple[int, str] | None:
    """The first of a Zone's entries, by their tops, that the page prints
    below a hatch across its top, with the margin that puts it there — spec
    0012, G3a. The entries above it are printed over the hatch."""
    if not document.furniture:
        return None
    anchors, index = furnish.anchor(document), _index(document, zone)
    hatch = anchors.hatches.get(index) or anchors.bands.get(index)
    if hatch is None:
        return None
    page = _page(document)
    holder = zone.frame or zone.bbox
    assert holder is not None
    last = holder.top
    for position, top in enumerate(tops):
        if top is None:
            continue
        if top >= hatch.bbox.bottom:
            return position, f"margin-top:{_px((top - last) * page.y - page.body)}"
        last = top + page.body / page.y
    return None


def _zone_body(zone: Zone, document: Document) -> str:
    if not zone.complete and zone.kind is not Kind.FIGURE:
        # A titled Zone keeps its caption even while its contents are pending,
        # so a Draft shows what is being worked on rather than an unlabelled box.
        return '<div class="skeleton"></div>'
    renderers = {
        Kind.TABLE: _table,
        Kind.PROSE: _prose,
        Kind.LIST: _list,
        Kind.FIGURE: _figure,
    }
    # Spec 0015, 2d: a pairs Zone drawn by its printed lines draws its extra
    # lines among them, and they are not drawn again before or after it.
    body, among = (_pairs(zone, document) if zone.kind is Kind.PAIRS
                   else (renderers[zone.kind](zone, document), set()))
    extra = [block for block in zone.extra
             if not all(id(cell) in among for cell in block.lines)]
    if not extra:
        return body
    before, after = _extra(zone, document, extra)
    return before + body + after


def _extra(zone: Zone, document: Document, extra: list[Block]) -> tuple[str, str]:
    """The lines the Zone's Kind has no place for, `Zone.extra`, each drawn
    as a prose Block inside the Zone's own container — spec 0014, step 1.

    **Before the body or after it, never between its rows or pairs** —
    except in a pairs Zone drawn by its printed lines, which draws them
    among its lines (spec 0015, 2d) and leaves only the rest here. A
    Block goes before when its first placed line lies above the body's
    first placed Cell — its middle over that Cell's top — and after it
    otherwise, which is also where a Block nothing placed goes:
    `form_0007`'s note under its tick boxes, `timetable_0019`'s legend
    under its grid. Consecutive items go together, as `_prose` gathers
    them (`_items`)."""
    lines = {id(cell) for block in zone.extra for cell in block.lines}
    first = next((cell.bbox for cell, _ in cells_of(zone)
                  if cell.bbox is not None and id(cell) not in lines), None)
    before: list[str] = []
    after: list[str] = []
    for is_item, run in groupby(extra, key=lambda b: b.kind == "item"):
        blocks = list(run)
        line = next((cell.bbox for block in blocks for cell in block.lines
                     if cell.bbox is not None), None)
        above = (line is not None and first is not None
                 and (line.top + line.bottom) / 2 < first.top)
        (before if above else after).append(
            _items(blocks, zone, document) if is_item
            else "".join(_block(_as_set(block), document) for block in blocks))
    return "".join(before), "".join(after)


def _as_set(block: Block) -> Block:
    """A line read again on its own crop, drawn as the page sets it — spec
    0015, step 1. On one isolated word the prose reader answers `heading`,
    and a heading is drawn at the stylesheet's `h1` size and weight,
    because `style.heading_sizes` sizes a Zone's Blocks and not its extra
    lines: `sample_semantic_0005`'s `Tags:`, set at 0.83 of the body and
    not bold, came out the page's largest type. A heading whose every line
    is measured neither bold nor larger than the body is a line."""
    if block.kind != "heading" or not all(
            line.look is not None and not line.look.bold
            and (line.look.size or 1.0) <= 1.0 for line in block.lines):
        return block
    return replace(block, kind="paragraph")


def _items(listed: list[Block], zone: Zone, document: Document) -> str:
    """Items in a list — on one line, with the page's gap, where the page
    prints them side by side (`_side_by_side`): `timetable_0019`'s legend
    under its grid. Spec 0014, step 2."""
    across = _side_by_side(listed, zone, document)
    items = "".join(f"<li{_li_style(b, document)}>{_lines(b, document)}</li>"
                    for b in listed)
    if across is None:
        return f"<ul>{items}</ul>"
    return (f'<ul style="display:flex;flex-wrap:wrap;gap:{_px(across)};'
            f'list-style:none;padding:0">{items}</ul>')


def _unit(unit: list[Zone], document: Document, page: _Page, *,
          plain: bool = False, extra: str = "") -> str:
    """One Zone, or a Continuation — Zones that continue one another —
    drawn as one section under the first one's Title — spec 0011, step 1b.
    See `rhythm.groups`.

    **The page's gap is kept between the members**, measured as between
    rows: a list Continuation is one `<ul>` whose item opening each member
    stands as far below the last as the page sets it, and a prose one is its members'
    blocks one after another, each in a `div` that holds its own margins.
    """
    if len(unit) == 1:
        return _zone(unit[0], document, plain=plain, extra=extra)
    head = unit[0]
    # Spec 0012, G3a: a rule the page draws between two members is drawn
    # between them — `cv_0013`'s rules under its sidebar's headings.
    rules = furnish.anchor(document).between if document.furniture else []
    box = _unit_box(unit)
    home = furnish.container(box, document.regions) if box is not None else None
    # Measured across the lane it is drawn in, as the lane's own rules are.
    span = _span([z for z in document.zones if z.bbox is not None
                  and furnish.container(z.bbox, document.regions) == home]
                 if home is not None else unit)

    def gap(upper: Zone, lower: Zone, ink: float) -> str:
        if upper.bbox is None or lower.bbox is None:
            return ""
        space = (lower.bbox.top - upper.bbox.bottom) * page.y - ink * page.body
        return f' style="margin-top:{_px(space)}"'

    def among(upper: Zone, lower: Zone) -> list[Furniture]:
        if upper.bbox is None or lower.bbox is None or span is None:
            return []
        return [r for r in rules
                if upper.bbox.bottom <= _middle(r) <= lower.bbox.top
                and r.bbox.left < span[1] and r.bbox.right > span[0]]

    # A member holding lines its Kind has no place for is drawn through
    # `_zone_body`, which draws them: the one `<ul>` here has no place either.
    if all(zone.kind is Kind.LIST and zone.complete and not zone.extra
           for zone in unit):
        items = []
        for position, zone in enumerate(unit):
            listed = [b for b in zone.blocks if b.kind == "item"]
            within = _spacing(listed, page) if len(listed) == len(zone.blocks) else []
            for index, block in enumerate(listed):
                drawn = among(unit[position - 1], zone) if position and not index else []
                if drawn and zone.bbox is not None and unit[position - 1].bbox is not None:
                    rule, previous = drawn[0], unit[position - 1].bbox
                    assert previous is not None
                    spaced = _styled(
                        f"margin-top:{_px((rule.bbox.top - previous.bottom) * page.y - BELOW_INK['li'] * page.body)};"
                        f"{_line(rule, page)};"
                        f"padding-top:{_px((zone.bbox.top - rule.bbox.bottom) * page.y - ABOVE_INK['li'] * page.body)}")
                elif position and not index:
                    spaced = gap(unit[position - 1], zone,
                                 BELOW_INK["li"] + ABOVE_INK["li"])
                else:
                    spaced = _styled(within[index][0]) if within else ""
                items.append(f"<li{_li_style(block, document, spaced)}>"
                             f"{_lines(block, document)}</li>")
        body = f"<ul>{''.join(items)}</ul>"
    else:
        parts = [f'<div class="cont">{_zone_body(head, document)}</div>']
        for upper, lower in zip(unit, unit[1:]):
            drawn = among(upper, lower)
            if drawn and upper.bbox is not None and lower.bbox is not None:
                parts += _rule_lines(
                    drawn, page, span,
                    lower.bbox.top * page.y - _opens(lower) * page.body,
                    upper.bbox.bottom * page.y + _closes(upper, plain=True) * page.body)
                spaced = ' style="margin-top:0"'
            else:
                spaced = gap(upper, lower, _closes(upper, plain=True) + _opens(lower))
            parts.append(f'<div class="cont"{spaced}>'
                         f'{_zone_body(lower, document)}</div>')
        body = "".join(parts)
    return _section(head, body, document, plain=plain, extra=extra)


UNDER_SLACK = 0.004
"""How far, as a share of the page, a cell may overlap the bottom of the
cell before it, or start left of it, and still be printed under it."""


def _under(zone: Zone) -> set[int]:
    """Columns the page prints *under* the column before them, not beside it
    — spec 0012, G5: `menu_0012`'s `Main courses` holds each dish's
    description as a second cell, and the page prints it below the dish,
    from the dish's left. Drawn beside, it took a third of the column and
    wrapped four dish names once the page had its own width.

    A column qualifies when every entry in it has a box that starts below
    its row's previous cell and inside that cell's span. One header entry, or
    one entry with no box, and it is a column."""
    width = max((len(row.cells) for row in zone.rows), default=0)
    under = set()
    for column in range(1, width):
        entries = [(row, row.cells[column], row.cells[column - 1]) for row in zone.rows
                   if column < len(row.cells) and row.cells[column].text.strip()]
        if entries and all(
                row.role is not RowRole.HEADER and cell.bbox is not None
                and before.bbox is not None
                and cell.bbox.top >= before.bbox.bottom - UNDER_SLACK
                and before.bbox.left - UNDER_SLACK <= cell.bbox.left < before.bbox.right
                for row, cell, before in entries):
            under.add(column)
    return under


def _spans(zone: Zone, page: _Page, under: set[int]) -> dict[tuple[int, int], int]:
    """How many columns each entry the page prints across its neighbours
    spans, by (row, column) — spec 0012, G6. An entry whose box runs past
    where the next column's entries start, over that column's empty cell,
    takes it: `receipt_0010`'s `Subtotal` and `TOTAL` over its item column,
    `statement_0006`'s `Totals for the period` over the descriptions. Drawn
    in one column, each widened its column to itself. A row whose one entry
    is its first, with no box to place it by, spans the row where the
    others hold entries elsewhere: the receipt's `AID` line. So does a row
    of one cell: menu's `From the grill`."""
    width = max((len(row.cells) for row in zone.rows), default=0)
    starts: dict[int, float] = {}
    for column in range(width):
        lefts = [row.cells[column].bbox.left for row in zone.rows  # type: ignore[union-attr]
                 if column < len(row.cells) and row.cells[column].bbox is not None
                 and row.cells[column].text.strip()]
        if lefts:
            starts[column] = min(lefts)
    past = ALIGN_SLACK / 2 * page.body / page.x
    out: dict[tuple[int, int], int] = {}
    for position, row in enumerate(zone.rows):
        filled = [index for index, cell in enumerate(row.cells) if cell.text.strip()]
        if len(row.cells) == 1 < width or (
                filled == [0] and row.cells[0].bbox is None and len(row.cells) == width > 1
                and not under and all(column in starts for column in range(1, width))):
            out[(position, 0)] = width
            continue
        for column in filled:
            box = row.cells[column].bbox
            if box is None:
                continue
            end = column + 1
            while (end < len(row.cells) and end not in under and end in starts
                   and not row.cells[end].text.strip() and box.right > starts[end] + past):
                end += 1
            if end > column + 1:
                out[(position, column)] = end - column
    return out


def _centred_in(cell: Cell, zone: Zone, page: _Page) -> bool:
    """Whether an entry across its whole table sits centred in it — menu's
    `From the grill` over its dishes: even room both sides, `CENTRED_ROOM`
    at least."""
    if cell.bbox is None or zone.bbox is None:
        return False
    left = (cell.bbox.left - zone.bbox.left) * page.x / page.body
    right = (zone.bbox.right - cell.bbox.right) * page.x / page.body
    return (min(left, right) > CENTRED_ROOM
            and abs(left - right) <= max(ALIGN_SLACK, 0.15 * max(left, right)))


def _centred_across(cell: Cell, zone: Zone, column: int, span: int, page: _Page) -> bool:
    """Whether an entry a ruled grid draws across columns sits centred in
    them — spec 0019, B1: `timetable_0019`'s `Registration and tutor time`
    and `Lunch` across the five days. Measured from where the first column's
    entries start to where the next column's do, or the table's edge;
    `_centred_in`'s test."""
    room = _room(cell, zone, column, span, page)
    if room is None:
        return False
    before, after = room
    return (min(before, after) > CENTRED_ROOM
            and abs(before - after) <= max(ALIGN_SLACK, 0.15 * max(before, after)))


def _room(cell: Cell, zone: Zone, column: int, span: int,
          page: _Page) -> tuple[float, float] | None:
    """The room, in ems, an entry leaves before and after it in its
    columns: from where the first column's entries start to where the
    next column's do, or the table's edge."""
    if cell.bbox is None or zone.bbox is None:
        return None

    def start(at: int) -> float | None:
        lefts = [row.cells[at].bbox.left for row in zone.rows  # type: ignore[union-attr]
                 if at < len(row.cells) and row.cells[at].bbox is not None
                 and row.cells[at].text.strip() and row.cells[at].span is None]
        return min(lefts) if lefts else None

    left = start(column)
    right = start(column + span) if column + span < max(len(r.cells) for r in zone.rows) \
        else zone.bbox.right
    if left is None or right is None:
        return None
    return ((cell.bbox.left - left) * page.x / page.body,
            (right - cell.bbox.right) * page.x / page.body)


def _flush_right(cell: Cell, row: Row, zone: Zone, column: int, span: int,
                 page: _Page) -> bool:
    """Whether the label of a row of a label and its amount, D2's, is set
    flush against the amount, in a column set left — spec 0027, cause 7:
    invoice_0001's `Total:`, printed right before its `$385.00`, in the
    column of the items' names. The row prints its first cell and its last
    only, the last an amount (`adapter.AMOUNT`): c0439's `Weight`, beside
    `Approx. 95 g`, stays where the page sets it. Room before the label of
    `FLUSH_ROOM` at least, and after it of `ALIGN_SLACK` at most,
    `_centred_across`'s measure."""
    if not (cell.readings and cell.readings[0].engine == ENGINE):
        return False
    printed = [at for at, other in enumerate(row.cells) if other.text.strip()]
    if (column != 0 or printed != [0, len(row.cells) - 1] or len(row.cells) < 2
            or not AMOUNT.fullmatch(row.cells[-1].text.strip())):
        return False
    room = _room(cell, zone, column, span, page)
    return room is not None and room[0] > FLUSH_ROOM and room[1] <= ALIGN_SLACK


def _column_aligns(zone: Zone, page: _Page, spans: dict[tuple[int, int], int],
                   numeric: set[int]) -> dict[int, str]:
    """Each column's `text-align`, where its entries' boxes set it otherwise
    than the stylesheet — spec 0012, G6. Edges agree within half
    `ALIGN_SLACK` over the column's data entries in rows of the table's
    full width, or with its header where there is one data row — a tile's
    label over its value: lefts and not rights is
    left, rights and not lefts right, centres and neither centre. Both is
    entries of one width, which say nothing. `statement_0006`'s balance
    tiles, set left over numbers; darkdeck's `P95` times, set right."""
    width = max((len(row.cells) for row in zone.rows), default=0)
    edge = ALIGN_SLACK / 2
    out: dict[int, str] = {}
    for column in range(width):
        entries = [(row.role, row.cells[column].bbox) for position, row in enumerate(zone.rows)
                   if len(row.cells) == width and row.cells[column].text.strip()
                   and (position, column) not in spans]
        located = [box for role, box in entries if box is not None and role is RowRole.DATA]
        if len(located) < 2:
            located = [box for _, box in entries if box is not None]
        if len(located) < 2:
            continue
        lefts = _spread([box.left for box in located], page)
        rights = _spread([box.right for box in located], page)
        middles = _spread([(box.left + box.right) / 2 for box in located], page)
        if lefts <= edge < rights:
            want = "left"
        elif rights <= edge < lefts:
            want = "right"
        elif min(lefts, rights) > edge >= middles:
            want = "center"
        else:
            continue
        if want != ("right" if column in numeric else "left"):
            out[column] = want
    return out


def _numeric_columns(zone: Zone) -> set[int]:
    """Column indices whose data rows are predominantly numbers.

    Alignment follows content rather than position. Right-aligning everything
    but the first column looks right on an invoice and wrong on a table whose
    second and fifth columns are country codes and currencies.

    The test is whether a cell *is* a number, not whether it contains one: an
    item column reading "Hosting (3 months)" and "Domain name (1 year)" would
    otherwise be right-aligned on the strength of the digits inside its
    descriptions.

    **An empty cell votes neither way — measured 2026-09-25.** It used to vote
    against, and a sparse money column is mostly empty: `statement_0006`'s
    "Paid out" holds five amounts in forty rows, so it scored 5/40 and stayed
    left-aligned beside "Paid in" and "Balance", which are dense and did not.
    Counted over the cells that hold something it is **5 of 5**. Skipping the
    blanks right-aligns **42 cells** in that one document — 92 `.num` cells to
    134 — and clears all seven of its `right`-against-`left` disagreements with
    its source.

    **It moved `alignment_agreement` by exactly nothing, 0.935 to 0.935**, and
    that is a fact about the axis rather than about the change: a right-aligned
    cell in a cramped seven-column table has no slack between its ink and its
    box, so `scoring._alignment` reads it as `fill`. The ratio is a function of
    our own column widths as much as of our alignment. Gate this on a count of
    the named columns, in the DOM — see `docs/specs/0007-a2-measurements.md`.
    """
    counts: dict[int, list[int]] = {}
    for row in zone.rows:
        if row.role is not RowRole.DATA:
            continue
        for index, cell in enumerate(row.cells):
            seen = counts.setdefault(index, [0, 0, 0])
            seen[2] += 1
            if not cell.text.strip():
                continue
            seen[0] += 1
            if is_numeric(cell.text):
                seen[1] += 1
    return {index for index, (total, numeric, rows) in counts.items()
            if _speaks_for_its_column(total, rows) and numeric / total > 0.6}


def _speaks_for_its_column(filled: int, rows: int) -> bool:
    """Whether this many non-empty cells can decide a whole column.

    **One cell decides a column only when it *is* the column.** Skipping blanks
    lets a single value speak for a column it is a quarter of: `cv_0013`'s
    education table holds `2015` above three empty cells, and right-aligning
    the years on that evidence put ink where the source does not — eight cells
    across the corpus, on the one document whose table nobody had a reading
    for.

    A minimum of two would also have thrown away `invoice_0001`'s payment
    table, which has exactly one data row and belongs right-aligned. So the
    test is two cells **or** a column with nothing skipped, and measured over
    every table in the corpus it changes exactly the one case it is written
    for: eighteen table Zones, twenty-one right-aligned columns between them,
    and only `cv_0013`'s two years move.
    """
    return filled >= 2 or filled == rows


def _table(zone: Zone, document: Document) -> str:
    """Header rows into `<thead>`, data into `<tbody>`, summaries into `<tfoot>`.

    **Except a header row with data rows on both sides**, which is a section
    heading and stays where it is, inside `<tbody>`: `menu_0012`'s `From the
    grill`, `Main courses` and `Puddings` came back as rows 7, 12 and 19, each
    above its own dishes, and gathering them stacked all three above the first
    dish. A header with nothing after it still goes on top — that is
    `sample_table_0003`'s column header, which the model returned as its last
    row — **unless the table already opens with its header**, when a later one
    is a line of the table like any other: `receipt_0010`, read whole in Q5,
    opens with `Till 02` / `Order 00418` and ends with `THANK YOU — PLEASE
    CALL AGAIN`, and lifting that to the top put the farewell above the order.

    **Summaries go to `<tfoot>` only when nothing follows them.** The same
    receipt's `Subtotal` to `TOTAL` are followed by `Card`, `Change` and the
    payment lines, and gathering them at the foot drew the total below the
    change. Every other summary row in the corpus closes its table, so this
    moves no other document.
    """
    numeric = _numeric_columns(zone)
    under = _under(zone)
    width = max((len(row.cells) for row in zone.rows), default=0)
    page = _page(document)
    spans = _spans(zone, page, under)
    # Spec 0019, B1: where the page's ruled grid was read, its spans are the
    # grid's, down as well as across.
    drawn_spans = {(position, column): cell.span
                   for position, row in enumerate(zone.rows)
                   for column, cell in enumerate(row.cells) if cell.span is not None}
    if drawn_spans:
        spans = {at: span[1] for at, span in drawn_spans.items() if span[1] > 1}
    tall = {at: span[0] for at, span in drawn_spans.items() if span[0] > 1}
    beneath = {(position + down, column + across)
               for (position, column), (rows, columns) in drawn_spans.items()
               for down in range(1, rows) for across in range(columns)}
    aligned = _column_aligns(zone, page, spans, numeric)
    roles = [row.role for row in zone.rows]
    data_at = [i for i, role in enumerate(roles) if role is RowRole.DATA]
    opening = next((i for i, role in enumerate(roles)
                    if role is not RowRole.HEADER), len(roles))
    closing = len(roles)
    while closing and roles[closing - 1] is RowRole.SUMMARY:
        closing -= 1

    groups: dict[RowRole, list[str]] = {role: [] for role in RowRole}
    ink = _house(document)
    read = _rows_read(zone)
    places: list[bool] = []
    for position, row in enumerate(zone.rows):
        if row.role is RowRole.HEADER:
            between = bool(data_at) and data_at[0] < position < data_at[-1]
            places.append(position >= opening and (opening > 0 or between))
        else:
            places.append(row.role is RowRole.SUMMARY and position < closing)
    # The order rows are drawn in: what opens the table, its body, what closes it.
    drawn = [position for bucket in (RowRole.HEADER, RowRole.DATA, RowRole.SUMMARY)
             for position, row in enumerate(zone.rows)
             if (RowRole.DATA if places[position] else row.role) is bucket]
    spaced = any(row.gap is not None for row in zone.rows)
    pitches = _row_pitches(zone, page)
    # Spec 0012, G3a: the bars beside a cell, the rules over one that
    # `looks` did not draw, and a hatch behind a row.
    anchors = furnish.anchor(document) if document.furniture else None
    index_of = _index(document, zone)
    for position, row in enumerate(zone.rows):
        tag = "th" if row.role is RowRole.HEADER else "td"
        padding = ""
        if spaced:
            at = drawn.index(position)
            above = zone.rows[drawn[at - 1]] if at else None
            below = zone.rows[drawn[at + 1]] if at + 1 < len(drawn) else None
            padding = _row_padding(row, above, below, page)

        def styled(cell: Cell, number: int) -> str:
            looked = _look(cell, bold=row.role is not RowRole.DATA, house=ink)
            drawn = []
            if number in aligned and (position, number) not in spans:
                drawn.append(f"text-align:{aligned[number]}")
            elif spans.get((position, number)) == width and _centred_in(cell, zone, page):
                drawn.append("text-align:center")
            elif (position, number) in drawn_spans and (position, number) in spans and \
                    _centred_across(cell, zone, number, spans[(position, number)], page):
                drawn.append("text-align:center")
            elif number not in numeric and number not in aligned and _flush_right(
                    cell, row, zone, number, spans.get((position, number), 1), page):
                drawn.append("text-align:right")
            if drawn_spans:
                # Spec 0019, B1: each entry at the top of its drawn cell.
                drawn.append("vertical-align:top")
            if anchors is not None:
                bar = anchors.cell_lefts.get((index_of, position, number))
                if bar is not None:
                    drawn.append(_line(bar, page, "left"))
                side = anchors.cell_rights.get((index_of, position, number))
                if side is not None:
                    drawn.append(_line(side, page, "right"))
                rule = anchors.cell_tops.get((index_of, position, number))
                if rule is not None:
                    drawn.append(_line(rule, page, "top"))
            looked = ";".join(part for part in (looked, padding, *drawn) if part)
            return f' style="{looked}"' if looked else ""

        led = _leader(row, page)

        def entry(index: int, c: Cell) -> str:
            text = (f'<span class="leader" style="{led}">{_cell(c, document)}</span>'
                    if led and c is row.cells[0] else _cell(c, document))
            for line in c.below:
                look = _own_look(line, c, house=ink)
                text += (f'<div{f" style=\"{look}\"" if look else ""}>'
                         f'{_cell(line, document)}</div>')
            following = index + 1
            while following in under and following < len(row.cells):
                below = row.cells[following]
                if below.text.strip():
                    look = _look(below, house=ink)
                    text += (f'<div{f" style=\"{look}\"" if look else ""}>'
                             f'{_cell(below, document)}</div>')
                following += 1
            return text

        def opened(index: int, c: Cell) -> str:
            span = spans.get((position, index))
            number = (is_numeric(c.text) if span is not None else index in numeric)
            rows = tall.get((position, index))
            return (f'<{tag}{" class=\"num\"" if number else ""}'
                    f'{f" rowspan=\"{rows}\"" if rows is not None else ""}'
                    f'{f" colspan=\"{span}\"" if span is not None else ""}'
                    f'{styled(c, index)}>')

        covered = {index for (at, start), span in spans.items() if at == position
                   for index in range(start + 1, start + span)}
        cells = "".join(
            opened(index, c) + entry(index, c) + f"</{tag}>"
            for index, c in enumerate(row.cells)
            if index not in under and index not in covered
            and (position, index) not in beneath
        )
        in_place = places[position]
        hatch = anchors.rows.get((index_of, position)) if anchors else None
        styled_row = (_row_style(row, page, opens=not in_place,
                                 ink=document.style.ink if document.style else None,
                                 shaded=zone.header_fill is not None)
                      if read else "")
        if hatch is not None and not _layer_draws(hatch):
            styled_row = _merged(styled_row, _hatching(hatch, page))
        if position in pitches:
            styled_row = _merged(styled_row, f"height:{_px(pitches[position])}")
        if any(column < len(row.cells) and row.cells[column].text.strip() for column in under):
            # The price is printed on the dish's line, not between it and
            # the line under it.
            styled_row = _merged(styled_row, "vertical-align:baseline")
        groups[RowRole.DATA if in_place else row.role].append(
            f"<tr{styled_row}>{cells}</tr>")

    parts = []
    if groups[RowRole.HEADER]:
        parts.append(f"<thead{_header_style(zone, document)}>"
                     f"{''.join(groups[RowRole.HEADER])}</thead>")
    if groups[RowRole.DATA]:
        parts.append(f"<tbody>{''.join(groups[RowRole.DATA])}</tbody>")
    if groups[RowRole.SUMMARY]:
        parts.append(f"<tfoot>{''.join(groups[RowRole.SUMMARY])}</tfoot>")
    css = " ".join(name for name, on in (("read", read), ("spaced", spaced)) if on)
    table = f'<table class="{css}">' if css else "<table>"
    shares = _column_shares(zone, spans, under)
    if shares is not None:
        table += ("<colgroup>" + "".join(f'<col style="width:{share * 100:.1f}%">'
                                         for share in shares) + "</colgroup>")
    return f'<div class="table-wrap">{table}{"".join(parts)}</table></div>'


def _row_pitches(zone: Zone, page: _Page) -> dict[int, float]:
    """Each table row's height on the page, from its placed cells' tops to
    the next row's, on a parsed page (`_SLOTS`): the floor a row is drawn
    at, as a row of the page holds its slot (`_Row.markup`) — the page's
    size first, one level down (spec 0028, §10). c0112's transactions,
    drawn tighter than printed, left the page's room under the table
    rather than between its rows. A row's top is the median of its
    placed cells' tops.

    **A written row none of whose cells were placed sits where the placed
    rows round it leave room** (spec 0031, step 1): the rows between two
    placed ones share the distance between their tops evenly. c0442's
    calendar, its first week unplaced, drew that week and the header
    above it at their words' height, the month 272 px short. Only where
    every row between is written, and the share is no more than the
    tallest row the table shows between two placed rows: a blank row is
    thinner than a written one (receipt_0010's dashed rules), and a gap
    can hold what is drawn beside the table (c0369's legend row, beside
    its picture). None for the rows after the last placed row, a row
    whose next the page does not set lower, and in a table whose rows the
    page does not set top to bottom."""
    if _SLOTS.get() is None:
        return {}
    tops: list[float | None] = []
    for row in zone.rows:
        placed = [cell.bbox.top for cell in row.cells
                  if cell.bbox is not None and cell.text.strip()]
        tops.append(float(median(placed)) if placed else None)
    known = [(position, top) for position, top in enumerate(tops) if top is not None]
    if any(below < top for (_, top), (_, below) in zip(known, known[1:])):
        # Not the page's rows in the page's order: c0072's form, read as
        # one table, its rows' tops 0.53 then 0.07 of the page.
        return {}
    pitches = {}
    shown = [below - top for (start, top), (end, below) in zip(known, known[1:])
             if end == start + 1 and below > top]
    for (start, top), (end, below) in zip(known, known[1:]):
        share = (below - top) / (end - start)
        if below <= top or end > start + 1 and (
                not shown or share > max(shown)
                or not all(any(cell.text.strip() for cell in row.cells)
                           for row in zone.rows[start + 1:end])):
            continue
        for position in range(start, end):
            pitches[position] = share * page.y
    return pitches


def _column_shares(zone: Zone, spans: dict[tuple[int, int], int],
                   under: set[int]) -> list[float] | None:
    """Each column's share of a table's width as the page sets it, on a
    parsed page (`_SLOTS`) — the page's size first, one level down (spec
    0028, §10): a column runs from the middle of the gap before its cells
    to the middle of the gap after them, measured on every cell of one
    column, whatever its alignment, its lines below included, the table's
    own edges outside.

    Left to the browser, a column took what its words asked for: c0274's
    `Documentation, Limitations…` row, a label column and a paragraph,
    drew the paragraph in a third of its width and four times its lines.
    None on any other page, for a table with cells drawn under others,
    where a column of a table of two rows or more is placed in fewer than
    two, and where two neighbouring columns have no placed cell or their
    cells overlap across: the widths are then not the page's to give."""
    if _SLOTS.get() is None or zone.bbox is None or under:
        return None
    width = max((len(row.cells) for row in zone.rows), default=0)
    if width < 2:
        return None
    lefts: list[list[float]] = [[] for _ in range(width)]
    rights: list[list[float]] = [[] for _ in range(width)]
    for position, row in enumerate(zone.rows):
        if len(row.cells) != width:
            continue
        for column, cell in enumerate(row.cells):
            if ((position, column) in spans or cell.bbox is None or not cell.text.strip()
                    or (cell.span is not None and cell.span[1] > 1)):
                continue
            # Spec 0031, step 2: a cell's lines below it are its ink too —
            # c0253's `PATIENT` over `Kayla Jackson`, whose column was cut
            # at the label's right and its value wrapped.
            boxes = [line.bbox for line in (cell, *cell.below)
                     if line.bbox is not None and line.text.strip()]
            lefts[column].append(min(box.left for box in boxes))
            rights[column].append(max(box.right for box in boxes))
    if not any(lefts):
        return None
    # A column's place is the page's where the page shows it in two rows,
    # in a table of two rows or more: c0394's newsletter, read as one
    # table, took its four columns from the nav bar alone and pressed its
    # second column of articles to a seventh of the page.
    written = sum(1 for row in zone.rows if any(cell.text.strip() for cell in row.cells))
    if written >= 2 and any(len(found) < 2 for found in lefts):
        return None
    bounds = [min([zone.bbox.left] + lefts[0])]
    for column in range(width - 1):
        # A column none of whose cells the page placed takes the room
        # between its neighbours' ink: c0274's paragraph, everything right
        # of its label's.
        if rights[column] and lefts[column + 1]:
            before, after = max(rights[column]), min(lefts[column + 1])
            if after <= before:
                return None
            bounds.append((before + after) / 2)
        elif rights[column]:
            bounds.append(max(rights[column]))
        elif lefts[column + 1]:
            bounds.append(min(lefts[column + 1]))
        else:
            return None
    bounds.append(max([zone.bbox.right] + rights[-1]))
    shares = [bounds[i + 1] - bounds[i] for i in range(width)]
    total = sum(shares)
    if total <= 0 or any(share <= 0 for share in shares):
        return None
    return [share / total for share in shares]


ROWS_CSS = (
    "table.read th, table.read td { border-bottom:none; }",
    "table.read thead th { background:none; }",
    "table.read tfoot td { border-top:none; }",
)
"""The stylesheet for a table whose lines and fills were read off the page
— spec 0011, step 4c: the house rule under every cell, shade on the header
and rule over the totals give way to each row's own. Emitted only for a page
that has one, so every other page keeps its bytes."""


LEADER_CSS = (
    ".leader { display:flex; align-items:baseline; }",
    '.leader::after { content:""; flex:1; min-width:0; margin-left:.3em;'
    " border-bottom:var(--leader); }",
)
"""A row's leader, run from its first entry to the end of its cell — spec
0011, step 4d. Emitted only for a page that has one. No minimum width: a
name that wraps leaves its leader no room rather than a stub, and the
column is sized as if it had none."""


FACE_CSS = {
    "serif": 'Georgia, "Times New Roman", serif',
    "mono": "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
}
"""The family a page set in a serif or a mono face is drawn in — spec 0011,
step 4f; a sans page keeps the house's. Each stands its capitals near the
house's 0.7em, so the body's measured size holds: `style.EM_PER_GLYPH`."""

OWN_FACE = {
    "serif": "Georgia, 'Times New Roman', serif",
    "mono": FACE_CSS["mono"],
    "sans": "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    "script": "'Snell Roundhand', 'Apple Chancery', 'Segoe Script', cursive",
}
"""The family an entry or a Zone set in its own face is drawn in — spec
0012, G7: a sans Zone on a serif page, the house's own; script, a joined
hand. Quoted singly, since it is drawn in a `style` attribute."""

PARSED_SANS = "'Helvetica Neue', Helvetica, Arial, sans-serif"
"""The sans a page the parser read is drawn in — spec 0028. The house's,
the system face, sets a line wider than the page's: at a body's size it
is drawn in its text cut, whose letters and spaces are a tenth wider
than at display sizes (`a` 0.55em at 12px, 0.50em at 100px, measured in
headless Chrome). Over the 159 dev pages set in a sans, a line printed
on the page and set again in the house face at the measured size came
out 6% wider at the median, wider by more than 5% on 86 pages and by
more than 10% on 23; a column the page fills to its edge then breaks a
line the page does not. Set in Helvetica Neue, 0.99 at the median, 27
pages and 5. The corpus's sans pages are set in Helvetica Neue,
Helvetica, Arial and Avenir Next above all."""

_SANS: ContextVar[str] = ContextVar("_SANS", default=OWN_FACE["sans"])
"""The sans this render draws in: `PARSED_SANS` on a page the parser
read, the house's on any other — set by `render`."""

DISPLAY_PX = 18.0
"""The size from which a parsed sans page's type keeps the house face
(`_display`). The system face is drawn in its display cut from about
20px, tighter than its text cut: over a pangram with its figures and
capitals, 0.513em a letter at 14px and 0.482 at 24, where Helvetica
Neue is 0.498 at every size (headless Chrome). The two cross at 18px.
Set in Helvetica Neue, a headline the page prints narrow broke a line
more on four dev pages — c0419's condensed one, c0345's light one —
while no body text broke more anywhere."""

_DISPLAY: ContextVar[float | None] = ContextVar("_DISPLAY", default=None)
"""The body's size on a parsed page set in a sans, for `_display`; None
on any other page — set by `render`."""

_SLOTS: ContextVar[frozenset[BBox] | None] = ContextVar("_SLOTS", default=None)
"""On a page the parser read, the frames more than one Zone is drawn in
(`_shared`); None on any other page — set by `render`.

**Where set, the page is drawn top-down, the page's size first** (spec
0028, §10): every row of every stack holds its slot on the page
(`_Row.markup`), from its top to the next row's, rows the page sets one
inside another holding their box together (`_nested`), so the page's
height is the page's and only content too big for its slot pushes what
follows down; a row of parts the page sets side by side never wraps,
each part as wide as the page sets it (`_reserved`, `SLOTTED_CSS`,
`_beside_rows`, `_crosses`); a Zone is measured from a frame only when
the frame is its own, and padded from all its content (`_own_frame`,
`_reach`); and a table's columns and rows take the page's widths and
heights (`_column_shares`, `_row_pitches`).
Measured first, over the 200 panel pages of M3-D2-panel: of what the
80 pages drawn a tenth or more too tall added, 4% was type set longer
than printed, the rest space the render drew round it."""

SLOTTED_CSS = (".band { flex-wrap:nowrap; }"
               " section.zone > :last-child, section.zone > .zone-body > :last-child"
               " { margin-bottom:0; }")
"""What a page drawn top-down (`_SLOTS`) changes in the stylesheet: the
parts of a row stay side by side, and a part's last block draws no margin
below it — spec 0030, step 2: the slot gives the page's gap after the
part, and the margin added to it (`BELOW_MARGIN`)."""


FIT_STEP = 0.02
"""How much of its size a block's type gives up at each step of `FIT_JS`."""

FIT_FLOOR = 0.7
"""The least share of its size `FIT_JS` sets a block's type at. A block
that still runs to more lines than the page prints there is left as it was:
its count, or its room, is not the page's. Measured over the 231 dev pages
with no floor: of 231 blocks fitted, 219 come to rest at 0.7 or more; the
thin tail below mixes a size measured wrong (c0571's `MOST LOVED`, drawn at
28 px over 9 px of ink) with a count the page does not hold (c0409's
three-line title, one entry) and a face or a box narrower than the page's
(c0427's Georgia against a narrower serif)."""

FIT_JS = f"""<script>
window.addEventListener('load', function () {{
  function lines(el) {{
    var count = 0, rects = el.getClientRects();
    for (var i = 0; i < rects.length; i++) if (rects[i].width > 0) count++;
    return count;
  }}
  var all = document.querySelectorAll('[data-lines]');
  for (var i = 0; i < all.length; i++) {{
    var el = all[i], printed = +el.getAttribute('data-lines');
    if (lines(el) <= printed) continue;
    var look = getComputedStyle(el), size = parseFloat(look.fontSize),
        body = parseFloat(look.getPropertyValue('--body')), scale = 1, held = false;
    while (!held && scale - {FIT_STEP} >= {FIT_FLOOR} - 1e-9) {{
      scale -= {FIT_STEP};
      el.style.fontSize = size * scale + 'px';
      if (body) el.style.setProperty('--body', body * scale + 'px');
      held = lines(el) <= printed;
    }}
    if (held) el.setAttribute('data-fit', scale.toFixed(2));
    else {{ el.style.fontSize = ''; el.style.removeProperty('--body'); }}
  }}
}});
</script>
"""
"""Spec 0028, §11: every line as printed, its type sized to fit its box
(`docs/agents/review-criteria.md`, 4). Each block of a page drawn top-down
is marked with the lines the page prints it in (`_lines`); where the
browser sets it in more, its type comes down `FIT_STEP` at a time until it
takes no more, or is left as it was at `FIT_FLOOR`. Measured in the page,
so it holds for whatever face, weight, size and room the block is drawn
in; on `load`, once every picture beside it has its size."""

HEIGHT_JS = f"""<script>
window.addEventListener('load', function () {{
  var body = document.body, doc = document.querySelector('.doc');
  if (!doc) return;
  function px(v) {{ return parseFloat(v) || 0; }}
  var stacks = [], placed = doc.querySelectorAll('[data-slot]');
  for (var i = 0; i < placed.length; i++)
    if (stacks.indexOf(placed[i].parentElement) < 0) stacks.push(placed[i].parentElement);
  stacks.forEach(function (stack) {{
    for (var c = stack.firstElementChild; c; c = c.nextElementSibling) {{
      c.__slot = c.hasAttribute('data-slot') ? +c.getAttribute('data-slot')
               : c.offsetHeight + px(getComputedStyle(c).marginBottom);
      c.__gives = c.hasAttribute('data-slot') && !c.hasAttribute('data-extent');
    }}
  }});
  var H = +body.getAttribute('data-height') || 0,
      foot = [doc, body].map(function (e) {{ return px(getComputedStyle(e).paddingBottom); }});
  function bottom() {{
    return body.getBoundingClientRect().bottom + window.scrollY + px(getComputedStyle(body).marginBottom);
  }}
  function settle() {{
    for (var i = stacks.length - 1; i >= 0; i--) {{
      var debt = 0, chain = [];
      for (var c = stacks[i].firstElementChild; c; c = c.nextElementSibling) {{
        if (c.__slot === undefined) continue;
        var room = c.__slot - debt;
        c.style.marginBottom = '0px';
        if (c.__gives) c.style.minHeight = Math.max(0, room) + 'px';
        var tall = c.offsetHeight;
        c.style.marginBottom = Math.max(0, room - tall) + 'px';
        debt = Math.max(0, tall - room);
        if (debt <= 1) chain = [];
        else if (tall > c.__slot + 1) chain.push(c);
      }}
      stacks[i].__chain = chain;
    }}
    if (!H) return 0;
    doc.style.paddingBottom = foot[0] + 'px'; body.style.paddingBottom = foot[1] + 'px';
    var over = bottom() - H, inside = Math.min(over, foot[0]);
    doc.style.paddingBottom = foot[0] - inside + 'px';
    if (over > inside) body.style.paddingBottom = Math.max(0, foot[1] - (over - inside)) + 'px';
    return bottom() - H;
  }}
  function reaching(stack) {{
    var out = [];
    (stack.__chain || []).forEach(function (row) {{
      var inner = [];
      stacks.forEach(function (s) {{
        if (s !== stack && row.contains(s) && s.__chain.length && !stacks.some(function (q) {{
              return q !== s && q !== stack && row.contains(q) && q.contains(s); }}))
          inner = inner.concat(reaching(s));
      }});
      out = out.concat(inner.length ? inner : [row]);
    }});
    return out;
  }}
  function zones(row) {{
    var all = Array.prototype.filter.call(row.querySelectorAll('section'), function (s) {{
      var held = s.parentElement.closest('section');
      return !held || !row.contains(held); }});
    if (row.classList.contains('nest')) return all;
    var end = row.getBoundingClientRect().top + row.__slot,
        past = all.filter(function (s) {{ return s.getBoundingClientRect().bottom > end + 1; }});
    return past.length ? past : all;
  }}
  var over = settle(), parts = [];
  if (over > 1) {{
    reaching(doc).forEach(function (row) {{
      zones(row).forEach(function (s) {{ if (parts.indexOf(s) < 0) parts.push(s); }}); }});
    var was = parts.map(function (s) {{
      var look = getComputedStyle(s);
      return [s.style.fontSize, s.style.getPropertyValue('--body'),
              px(look.fontSize), px(look.getPropertyValue('--body'))]; }});
    function sized(scale) {{
      parts.forEach(function (s, k) {{
        s.style.fontSize = scale < 1 ? was[k][2] * scale + 'px' : was[k][0];
        if (scale < 1 && was[k][3]) s.style.setProperty('--body', was[k][3] * scale + 'px');
        else if (was[k][1]) s.style.setProperty('--body', was[k][1]);
        else s.style.removeProperty('--body');
      }});
    }}
    var scale = 1;
    while (parts.length && over > 1 && scale - {FIT_STEP} >= {FIT_FLOOR} - 1e-9) {{
      scale -= {FIT_STEP}; sized(scale); over = settle();
    }}
    if (over > 1) {{ sized(1); over = settle(); }}
    else parts.forEach(function (s) {{ s.setAttribute('data-fit', scale.toFixed(2)); }});
  }}
  if (over > 1) {{
    var named = parts.map(function (s) {{ return (s.textContent || '').trim().slice(0, 24); }})
                     .filter(Boolean);
    body.setAttribute('data-over', Math.round(over) + ' px: ' + (parts.length
        ? parts.length + ' Zones at {FIT_FLOOR} still run long: ' + named.slice(0, 3).join(' | ')
        : 'no Zone runs past its room'));
  }}
}});
</script>
"""
"""Spec 0029: the page's height as a budget. Run after `FIT_JS`, on a page
drawn top-down (`_SLOTS`), in three steps.

1. **The gaps first.** In every stack, deepest first, a row that runs past
   its slot (`_Row.markup`) takes its overflow out of the rows under it,
   their room and their gap, before it pushes anything down; a rule
   between two rows gives up its gap too, and a box keeps its own size
   (`data-extent`). The rows above keep their place.
   Then the page's foot is what is left of the page's height
   (`data-height`, `_height`): inside its frame first, then below it.
2. **Then the type, only where the page would grow.** Where the page is
   still taller than its height, the Zones whose overflow reaches the
   foot — in a row that runs past its slot, nothing under it with the room
   to take it — come down together `FIT_STEP` at a time, each part
   re-settled, to `FIT_FLOOR`; where the page still does not hold, they are
   left as they were.
3. **What is left is named** (`data-over` on `<body>`): by how much, and
   the Zones the type could not bring back, or that no part runs long, the
   excess being in what the render draws round the rows.

Measured over the 231 dev pages drawn as `H10`, 104 at the page's height
within 2%: closing the gaps alone brings 193 there; with the type after
them, 217, the type changed on 29 pages, 0.76 the least. The type first
instead changes it on 166 pages, for overflows the gap below takes anyway;
every stack against `.doc`'s alone moves 3 pages. By eye, on 40 pages
(spec 0029, §8): 18 better, 2 mixed, 2 worse, 18 the same."""


def _own_face(face: str) -> str:
    """The family a Zone or an entry set in its own `face` is drawn in."""
    return _SANS.get() if face == "sans" else OWN_FACE[face]


def _display(size: float | None) -> str:
    """The house face, as a rule, for type drawn `size` ems of the body
    across on a parsed sans page, where that is `DISPLAY_PX` or more."""
    body = _DISPLAY.get()
    if body is None or size is None or size * body < DISPLAY_PX:
        return ""
    return f"font-family:{OWN_FACE['sans']}"


def _leader(row: Row, page: _Page) -> str:
    """The `--leader` a row's first cell draws, or empty. None where a cell
    with words stands between the first and the last: `menu_0012`'s notes,
    printed under each dish, are a column of the table beside it, and a
    leader would run into the note rather than to the price."""
    line = row.leader
    if line is None or line.kind == "none" or not row.cells:
        return ""
    if any(cell.text.strip() for cell in row.cells[1:-1]):
        return ""
    width = max(1, round(line.width * page.y))
    colour = _rgb(line.color) if line.color else "var(--muted)"
    return f"--leader:{width}px {line.kind} {colour}"


ROW_ABOVE, ROW_BELOW, ROW_BELOW_LOW = 0.35, 0.37, 0.20
"""How far a table row's line box reaches past its ink with no padding, in
ems — measured 2026-10-12 in headless Chrome with this stylesheet at 11, 13
and 16px: 0.31-0.38 above; below, 0.36-0.38, or 0.18-0.23 for a row whose
words reach below the baseline. Spec 0011, step 4e draws the page's gap
between rows less these."""

DESCENDERS = frozenset("gjpqy,;()")
"""Characters that reach below the baseline, so a row's ink ends lower."""

SPACED_CSS = (
    "table.spaced td, table.spaced th { padding-top:0; padding-bottom:0; }",
)
"""A table whose rows stand as far apart as the page sets them — spec 0011,
step 4e. Emitted only for a page that has one."""


def _between(upper: Row, lower: Row, page: _Page) -> float | None:
    """The space the page leaves between two rows' line boxes, in pixels, or
    None where the lower row's gap was not read."""
    if lower.gap is None:
        return None
    low = any(set(c.text) & DESCENDERS for c in upper.cells)
    ink = ROW_ABOVE + (ROW_BELOW_LOW if low else ROW_BELOW)
    return max(0.0, lower.gap * page.y - ink * page.body)


def _heading_size(block: Block) -> float | None:
    """A heading's size, in ems of the body: its own, or else the median
    of its lines' measured sizes where every line has one — spec 0016, 3c.
    `style.heading_sizes` measures a Zone's leading heading on the page's
    ground, so `ticket_0020`'s `BOARDING PASS`, white on its teal strip,
    was left unsized and drawn at the house 1.6em, wrapping in its lane,
    where its line measures 1.06."""
    if block.size:
        return block.size
    sizes = [cell.look.size for cell in block.lines
             if cell.look is not None and cell.look.size is not None]
    if sizes and len(sizes) == len(block.lines):
        return round(float(median(sizes)), 2)
    return None


def _drawn_size(block: Block) -> float:
    """The size a Block is drawn at, in ems of the body: a heading's own,
    an attribution's, or the one most of its lines are measured at (4a)."""
    if block.kind == "heading":
        return _heading_size(block) or 1.6
    sizes = Counter(round(cell.look.size, 2) for cell in block.lines
                    if cell.look is not None and cell.look.size is not None
                    and abs(cell.look.size - 1.0) >= SIZE_STEP)
    if sizes:
        size, count = sizes.most_common(1)[0]
        if count * 5 >= len(block.lines) * 3:
            return size
    return 0.85 if block.kind == "attribution" else 1.0


def _spacing(blocks: list[Block], page: _Page) -> list[tuple[str, bool]]:
    """Each Block's space above, and whether its own margin below gives way,
    so it stands as far below the one before as the page sets it — spec
    0011, step 4e, as `_between` does for rows: the gap between their ink
    less what each line box reaches past it, all above the lower Block. A
    gap not read keeps the house's margins."""
    over: list[float | None] = [None]
    for upper, lower in zip(blocks, blocks[1:]):
        if lower.gap is None:
            over.append(None)
            continue
        last = upper.lines[-1].text if upper.lines else ""
        below = ROW_BELOW_LOW if set(last) & DESCENDERS else ROW_BELOW
        ink = below * _drawn_size(upper) + ROW_ABOVE * _drawn_size(lower)
        over.append(max(0.0, lower.gap * page.y - ink * page.body))
    return [("" if space is None else f"margin-top:{_px(space)}",
             following is not None)
            for space, following in zip(over, over[1:] + [None])]


def _row_padding(row: Row, above: Row | None, below: Row | None, page: _Page) -> str:
    """A row's cells' padding, so the rows stand the page's gap apart: the
    space between two rows split between them, so a line the page draws
    between them falls in its middle, as `receipt_0010`'s dashed rules do.
    The first and last rows keep the house padding outside them, which step
    1 measures the table's own gap by; a gap not read keeps the house's."""
    over = _between(above, row, page) if above is not None else None
    under = _between(row, below, page) if below is not None else None
    top = ".45em" if over is None else _px(over / 2)
    bottom = ".45em" if under is None else _px(under / 2)
    return f"padding-top:{top};padding-bottom:{bottom}"


def _rows_read(zone: Zone) -> bool:
    return any(row.under is not None for row in zone.rows)


def _row_style(row: Row, page: _Page, *, opens: bool,
               ink: tuple[int, int, int] | None = None, shaded: bool = False) -> str:
    """A row's own line and ground, as the page draws them: spec 0011, step
    4c. A row not read keeps the house rule, and a header that opens the
    table the house shade — one inside it, `menu_0012`'s `PUDDINGS`, never
    had it.

    **A filled row's ink is chosen against its fill** where the page's
    ink would be illegible on it, as `_header_style`'s is — spec 0024, C:
    c0004's `1. DELEGATE`, white on navy, measured its fill and not its
    ink, and was drawn dark on dark. Only for a row with a Cell whose
    colour is not measured: a measured colour is the Cell's own, and
    states it.

    **A fill measured on a row whose line is not is still the row's** —
    spec 0024, C2: `looks` measures a row's ground over its own span and
    its line in the gap below it, and a row with no gap below — c0010's
    teal header, set flush on its first row — has the one and not the
    other. Its fill is drawn, and the house rule stays. A header row's
    fill is also its `--shade`, which its header cells paint over the
    row's own background — unless the Zone has a measured `header_fill`
    (`shaded`), which `_header_style` already paints: `timetable_0019`'s
    dark header."""
    parts = []
    if row.under is None:
        parts.append("border-bottom:1px solid var(--rule)")
    elif row.under.kind != "none":
        least = 3 if row.under.kind == "double" else 1
        width = max(least, round(row.under.width * page.y))
        colour = _rgb(row.under.color) if row.under.color else "var(--ink)"
        parts.append(f"border-bottom:{width}px {row.under.kind} {colour}")
    if row.fill is None or (row.under is None and row.role is RowRole.HEADER and shaded):
        if row.under is None and row.role is RowRole.HEADER and opens:
            parts.append("background:var(--shade)")
    else:
        if row.under is None and row.role is RowRole.HEADER:
            parts.append(f"--shade:{_rgb(row.fill)}")
        parts.append(f"background:{_rgb(row.fill)}")
        readable = _readable_on(row.fill, ink) if ink is not None else None
        if readable is not None and any(
                c.text.strip() and (c.look is None or c.look.color is None)
                for c in row.cells):
            parts.append(f"color:{_rgb(readable)}")
    return f' style="{";".join(parts)}"' if parts else ""


def _header_style(zone: Zone, document: Document) -> str:
    """The header row's measured fill, when the source draws one.

    Set as the `thead`'s own `--shade`, which `thead th` already paints, so
    `STYLESHEET` is untouched and no other document's bytes move. The ink is
    chosen against the fill the way a filled Zone's is — see `_readable_on` —
    which is what puts `nonlatin_0014`'s white-on-blue header back.
    """
    if zone.header_fill is None:
        return ""
    parts = [f"--shade:{_rgb(zone.header_fill)}"]
    ink = _readable_on(zone.header_fill,
                       document.style.ink if document.style else None)
    if ink is not None:
        parts.append(f"color:{_rgb(ink)}")
    return f' style="{";".join(parts)}"'


FIELD_CSS = (
    ".fields { display:grid; align-items:start; }",
    ".fields > .field { min-width:0; }",
    ".field > .label { display:block; font-size:.85em; line-height:1.25;"
    " color:var(--muted); white-space:nowrap; }",
    ".field > .box { border:1px solid var(--muted); padding:0 .4em; display:flex;"
    " align-items:center; white-space:nowrap; overflow:hidden; box-sizing:border-box; }",
    ".field > .comb { display:flex; }",
    ".field > .comb > span { border:1px solid var(--muted); display:flex;"
    " align-items:center; justify-content:center; flex:none; box-sizing:border-box; }",
    ".field > .ruled { border-bottom:1px solid var(--ink); display:flex;"
    " align-items:flex-end; padding-left:.2em; white-space:nowrap; box-sizing:border-box; }",
    ".field.option { display:flex; align-items:center; white-space:nowrap; }",
    ".tick { border:1px solid var(--ink); display:inline-flex; align-items:center;"
    " justify-content:center; font-size:.85em; line-height:1; flex:none;"
    " box-sizing:border-box; }",
    '.tick.on:empty::after { content:"\\2715"; }',
)
"""The stylesheet for fields — spec 0011, step 3c. Emitted only for a page
that draws one (`_style_css`), so every other page keeps its bytes."""

LANE_TOLERANCE = 1.0
"""Field edges within this many body ems of each other are one grid line."""

LABEL_ABOVE, LABEL_BELOW = 0.21, 0.15
"""How far a field label's line box reaches past its ink, in body ems —
measured 2026-10-12 in headless Chrome with `FIELD_CSS`, at 13 and 16px:
0.19-0.23 above; below, 0.08-0.13 for a label with a descender and
0.23-0.25 without. A gap read off the page is between inks, so these come
off it, as `ABOVE_INK` and `BELOW_INK` do between Zones."""


def _has_fields(document: Document) -> bool:
    return any(pair.marks for zone in document.zones for pair in zone.pairs)


def _lane_span(zone: Zone, document: Document) -> tuple[float, float]:
    """The left and right edges, normalised, of the lane the Zone is read
    in: as far as any Zone in it reaches. The fields grid spans the lane,
    so its lines fall where the page's do."""
    assert zone.bbox is not None
    mates = [zone]
    for region in document.regions:
        if region.holds(zone.bbox) and region.flow is not Flow.GRID:
            lane = region.lane_of(zone.bbox)
            mates = [z for z in document.zones if z.bbox is not None
                     and region.holds(z.bbox) and region.lane_of(z.bbox) == lane]
            break
    return (min(z.bbox.left for z in mates if z.bbox is not None),
            max(z.bbox.right for z in mates if z.bbox is not None))


def _union(boxes: list[BBox]) -> BBox:
    return BBox(min(b.left for b in boxes), min(b.top for b in boxes),
                max(b.right for b in boxes), max(b.bottom for b in boxes))


def _field(pair: Pair, document: Document, page: _Page) -> str:
    """One field: its label over its box, comb or rule; a tick box beside
    its option; or a signature line over its caption — as the page draws
    it. The value is the model's words; the mark is only drawn."""
    label, value = _cell(pair.label, document), _cell(pair.value, document)
    label += html.escape(pair.separator or "")
    tone = _look(pair.label, sized=False, bold=True, house=_house(document, muted=True))
    if tone:
        label = f'<span style="{tone}">{label}</span>'
    held = _look(pair.value, sized=False, house=_house(document))
    if held and value:
        value = f'<span style="{held}">{value}</span>'
    marks = pair.marks
    if not marks:
        return (f'<div class="field"><span class="label">{label}</span>'
                f"<div>{value}</div></div>")
    first = marks[0]
    tall = (first.bbox.bottom - first.bbox.top) * page.y
    wide = (first.bbox.right - first.bbox.left) * page.x
    caption = pair.label.bbox
    if first.kind == "tick":
        on = " on" if first.ticked or pair.value.text.strip() else ""
        gap = (caption.left - first.bbox.right) * page.x if caption is not None else 5.0
        return (f'<div class="field option" style="gap:{_px(gap)}">'
                f'<span class="tick{on}" style="width:{_px(tall)};height:{_px(tall)}">'
                f"{value}</span><span>{label}</span></div>")
    if first.kind == "line" and caption is not None and first.bbox.bottom <= caption.top:
        below = (caption.top - first.bbox.bottom) * page.y - LABEL_ABOVE * page.body
        return (f'<div class="field"><div class="ruled" style="height:1px"></div>'
                f'<span class="label" style="margin-top:{_px(below)}">{label}</span></div>')
    under = 0.0
    if caption is not None:
        under = (first.bbox.top - caption.bottom) * page.y - LABEL_BELOW * page.body
    head = f'<span class="label" style="margin-bottom:{_px(under)}">{label}</span>'
    if first.kind == "comb":
        characters = pair.value.text.split()
        if len(characters) != first.count:
            characters = list(pair.value.text.replace(" ", ""))
        if len(characters) == first.count:
            spacing = tall / 8
            each = (wide - spacing * (first.count - 1)) / first.count
            boxes = "".join(
                f'<span style="width:{_px(each)};height:{_px(tall)}">'
                f"{html.escape(c)}</span>" for c in characters)
            return (f'<div class="field">{head}<div class="comb" style="gap:{_px(spacing)}">'
                    f"{boxes}</div></div>")
    if first.kind == "line":
        # The value sits on the first rule: one box from under the label to
        # the rule, the value at its foot.
        reach = tall
        if caption is not None:
            reach = (first.bbox.bottom - caption.bottom) * page.y - LABEL_BELOW * page.body
        rules = [f'<div class="ruled" style="height:{_px(reach)}">{value}</div>']
        for upper, lower in zip(marks, marks[1:]):
            step = (lower.bbox.bottom - upper.bbox.bottom) * page.y
            rules.append(f'<div class="ruled" style="height:{_px(step)}"></div>')
        return (f'<div class="field"><span class="label">{label}</span>'
                f'{"".join(rules)}</div>')
    return (f'<div class="field">{head}<div class="box" style="height:{_px(tall)}">'
            f"{value}</div></div>")


def _fields(zone: Zone, document: Document) -> str | None:
    """A pairs Zone the page draws as fields — spec 0011, step 3c: a grid
    whose lines are the page's, each field where the page puts it.

    The grid's lines are every field's left and right edge on the page,
    those within `LANE_TOLERANCE` of each other taken as one, and the
    lane's own edges; each track is as wide, in `fr`, as the page has it, so
    `form_0007`'s two half-width columns and its full-width fields fall
    where the page's do at any width. Fields stand in rows by where they
    sit, each row as far below the last as the page sets it, and a row of
    tick options flows as the page's does. A pair with nothing placed
    leaves the Zone to `_pairs`."""
    page = _page(document)
    anchors: list[BBox] = []
    for pair in zone.pairs:
        boxes = [b for b in (pair.label.bbox, pair.value.bbox) if b is not None]
        boxes += [mark.bbox for mark in pair.marks]
        if not boxes:
            return None
        anchors.append(_union(boxes))
    left, right = _lane_span(zone, document)
    left = min([left] + [a.left for a in anchors])
    right = max([right] + [a.right for a in anchors])
    tolerance = LANE_TOLERANCE * page.body / page.x
    lines: list[float] = []
    for edge in sorted([left, right] + [a.left for a in anchors]
                       + [a.right for a in anchors]):
        if not lines or edge - lines[-1] > tolerance:
            lines.append(edge)
    if len(lines) < 2:
        return None

    def line(edge: float) -> int:
        return min(range(len(lines)), key=lambda i: abs(lines[i] - edge)) + 1

    def opens_with_label(i: int) -> bool:
        pair = zone.pairs[i]
        if pair.label.bbox is None:
            return False
        if not pair.marks:
            return True
        return (pair.marks[0].kind != "tick"
                and pair.marks[0].bbox.top >= pair.label.bbox.bottom)

    order = sorted(range(len(anchors)), key=lambda i: (anchors[i].top, anchors[i].left))
    rows: list[list[int]] = []
    for i in order:
        if rows and anchors[i].top < min(anchors[j].bottom for j in rows[-1]):
            rows[-1].append(i)
        else:
            rows.append([i])
    parts = []
    for number, members in enumerate(rows, start=1):
        gap = 0.0
        if number > 1:
            gap = (min(anchors[i].top for i in members)
                   - max(anchors[j].bottom for j in rows[number - 2])) * page.y
            if any(opens_with_label(i) for i in members):
                gap -= LABEL_ABOVE * page.body
        members = sorted(members, key=lambda i: anchors[i].left)
        if all(zone.pairs[i].marks and zone.pairs[i].marks[0].kind == "tick"
               for i in members):
            # A row of tick options flows like the page's, each the page's
            # distance after the last: a track as wide as the page's text
            # overflows when ours sets it wider.
            spot = f"grid-row:{number};grid-column:1 / -1;display:flex"
            if gap:
                spot += f";margin-top:{_px(gap)}"
            edge = lines[0]
            options = []
            for i in members:
                after = (anchors[i].left - edge) * page.x
                options.append(f'<div style="margin-left:{_px(after)};flex:none">'
                               f"{_field(zone.pairs[i], document, page)}</div>")
                edge = anchors[i].right
            parts.append(f'<div style="{spot}">' + "".join(options) + "</div>")
            continue
        for i in members:
            start, end = line(anchors[i].left), line(anchors[i].right)
            end = max(end, start + 1)
            spot = f"grid-row:{number};grid-column:{start} / {end}"
            if gap:
                spot += f";margin-top:{_px(gap)}"
            parts.append(f'<div style="{spot}">{_field(zone.pairs[i], document, page)}</div>')
    tracks = " ".join(f"minmax(0,{(b - a) * page.x:.0f}fr)"
                      for a, b in zip(lines, lines[1:]))
    return (f'<div class="fields" style="grid-template-columns:{tracks}">'
            + "".join(parts) + "</div>")


def _pairs(zone: Zone, document: Document) -> tuple[str, set[int]]:
    """One `dt` and one `dd` per pair — and the extra lines it drew among
    them, by `id`. A value whose label was its Zone's Title is drawn
    alone, as a line — see `wire._without_title_echo`.

    **A label with no value and no mark is a line** — spec 0015, 2c: drawn
    in its own look across both columns, `dd class="line"`, and not as a
    label, which the stylesheet draws muted: `invoice_0002`'s bank lines,
    `cv_0013`'s `REGISTRATION`, `darkdeck_0009`'s `+9%`.

    **A pairs Zone the page sets centred or flush right is drawn as lines**
    — spec 0011, step 1c: each pair a line, its label beside its value, so
    `text-align` can put the line where the page does. `statement_0006`'s
    `Account 40-21-88 / 60114427` and `invoice_0001`'s `Invoice #: 123` are
    lines set flush right, not a two-column list."""
    if any(pair.marks for pair in zone.pairs) and zone.bbox is not None:
        drawn = _fields(zone, document)
        if drawn is not None:
            return drawn, set()
    lines = zone.align in TEXT_ALIGN
    if not lines and (printed := _printed_lines(zone, document)) is not None:
        return _placed(zone, document, printed), {id(c) for line in printed
                                                   for c, _, _ in line}
    summary = zone.role is Role.SUMMARY
    anchors = furnish.anchor(document) if document.furniture else None
    index, page = _index(document, zone), _page(document)
    pushed = _below_hatch(zone, document, [
        min((c.bbox.top for c in (pair.label, pair.value) if c.bbox is not None),
            default=None) for pair in zone.pairs])
    flush = _labels_flush(zone, page)
    after = _printed_after(document)
    parts = []
    for position, pair in enumerate(zone.pairs):
        label = _cell(pair.label, document) + after.get(id(pair.label), "")
        value = _cell(pair.value, document) + after.get(id(pair.value), "")
        named: Cell | None = pair.label
        held: Cell | None = pair.value
        if not label.strip() and value.strip():
            label, value = value, ""
            named, held = pair.value, None
        alone = not value.strip() and not pair.marks

        def styled(cell: Cell | None, bold: bool = False, muted: bool = False) -> str:
            looked = _look(cell, bold=bold, house=_house(document, muted=muted))
            return f' style="{looked}"' if looked else ""

        dt, dd = styled(named, muted=not alone), styled(held, bold=summary)
        if flush and not lines:
            dt = _merged(dt, "text-align:right")
        rule = anchors.pairs.get((index, position)) if anchors else None
        if rule is not None and not lines:
            # Spec 0012, G3a: a rule the page draws over this pair, across
            # both columns — `catalogue_0015`'s rule over each card's foot.
            drawn = f"{_line(rule, page)};padding-top:.4em;margin-top:.4em"
            dt = _merged(dt, drawn)
            dd = _merged(dd, drawn)
        if pushed is not None and pushed[0] == position:
            dt, dd = _merged(dt, pushed[1]), _merged(dd, pushed[1])
        if alone:
            line = f'<dd class="line"{dt}>{label}</dd>'
            parts.append(f"<div>{line}</div>" if lines else line)
            continue
        if lines:
            parts.append(f"<div><dt{dt}>{label}</dt>"
                         + (f" <dd{dd}>{value}</dd>" if value.strip() else "")
                         + "</div>")
            continue
        tag = f"<dt{dt}>" if value.strip() else f'<dt class="alone"{dt}>'
        parts.append(f"{tag}{label}</dt><dd{dd}>{value}</dd>")
    css = "pairs lines" if lines else "pairs"
    return f'<dl class="{css}">' + "".join(parts) + "</dl>", set()


def _printed_after(document: Document) -> dict[int, str]:
    """What the page prints after a pair's Cell, by `id` — spec 0019, B4:
    the label's separator, `Created:`, and the divider after a value before
    the next pair on its line, `554775/R1 |`."""
    after: dict[int, str] = {}
    for zone in document.zones:
        for pair in zone.pairs:
            if pair.separator:
                after[id(pair.label)] = html.escape(pair.separator)
            if pair.divider:
                after[id(pair.value)] = " " + html.escape(pair.divider)
    return after


def _labels_flush(zone: Zone, page: _Page) -> bool:
    """Whether the page sets a pairs list's labels flush right against
    their values — spec 0012, G6, `invoice_0002`'s `Name`, `Industry` and
    `Tax Office`: their right edges agree within half `ALIGN_SLACK` and
    their left edges do not."""
    labels = [pair.label.bbox for pair in zone.pairs if pair.label.bbox is not None
              and pair.label.text.strip() and pair.value.text.strip()]
    located = [box for box in labels if box is not None]
    if len(located) < 2:
        return False
    return (_spread([box.right for box in located], page) <= ALIGN_SLACK / 2
            < _spread([box.left for box in located], page))


def _printed_lines(zone: Zone, document: Document | None = None
                   ) -> list[list[tuple[Cell, bool, BBox]]] | None:
    """A pairs Zone's entries by the lines the page prints them on, each
    with whether it is drawn as a label and its box — or None where a
    label and its value per line is what the page prints, and the `dl`
    draws it.

    Spec 0012, G4: `catalogue_0015`'s card prints price, unit and stock on
    one line, two pairs; its last card, and `cv_0013`'s registration, print
    a value under its label. Spec 0015, step 2, four amendments:
    - **2a, lines by position.** An entry joins whichever line it shares
      with, not only the last, and the lines go down the page: the model
      listed `ticket_0020`'s stub column by column, `FLIGHT`, `GATE`,
      then `SEAT`, `GROUP`, which by the model's order were four lines.
    - **2b, an entry nothing placed takes the place its neighbours
      imply** (`_inferred`), where before one such entry sent the whole
      Zone back to the `dl`.
    - **2c, a label with no value and no mark is not drawn as a label.**
    - **2d, the Zone's extra lines** that are placed join the printed
      lines where they are printed — the ticket's `OSLO GARDERMOEN`
      under the name — once the pairs alone have decided the Zone is
      drawn this way.

    `document`, where given, is the page whose habit places an entry
    nothing else does (`_inferred`'s third rule, spec 0016, 2d)."""
    entries = [(c, c is pair.label and (bool(pair.value.text.strip()) or bool(pair.marks)),
                number)
               for number, pair in enumerate(zone.pairs)
               for c in (pair.label, pair.value) if c.text.strip()]
    if not entries:
        return None
    boxes = _inferred(zone, entries, document)
    printed = _by_line(entries, boxes)
    if printed is None:
        return None
    lines_of = {number: {index for index, line in enumerate(printed)
                         for _, _, n in line if n == number}
                for _, _, number in entries}
    if not (any(len({n for _, _, n in line}) > 1 for line in printed)
            or any(len(found) > 1 for found in lines_of.values())):
        return None
    extra = [(c, False, -1 - k) for k, c in enumerate(
        c for block in zone.extra for c in block.lines
        if c.text.strip() and c.bbox is not None)]
    boxes.update({id(c): c.bbox for c, _, _ in extra})
    printed = _by_line(entries + extra, boxes)
    assert printed is not None
    lines = [[(c, label, box) for c, label, _ in line
              if (box := boxes[id(c)]) is not None] for line in printed]
    if _title_as_label(zone) and zone.bbox is not None:
        # Spec 0017, 2b: a Title set as the Zone's labels are is the first
        # value's label, a line of its own over it.
        lines.insert(0, [_title_label(zone, min(box.top for line in lines
                                                for _, _, box in line))])
    return lines


def _same_line(box: BBox, other: BBox) -> bool:
    """Whether two boxes share at least half the shorter one's height —
    on one printed line."""
    shared = min(box.bottom, other.bottom) - max(box.top, other.top)
    return shared >= 0.5 * min(box.bottom - box.top, other.bottom - other.top)


def _by_line(entries: list[tuple[Cell, bool, int]],
             boxes: dict[int, BBox | None]) -> list[list[tuple[Cell, bool, int]]] | None:
    """Entries gathered by printed line, down the page — or None where one
    has no box."""
    printed: list[list[tuple[Cell, bool, int]]] = []
    for entry in entries:
        box = boxes[id(entry[0])]
        if box is None:
            return None
        line = next((line for line in printed
                     if _same_line(box, boxes[id(line[0][0])])), None)  # type: ignore[arg-type]
        if line is None:
            printed.append([entry])
        else:
            line.append(entry)
    return sorted(printed, key=lambda line: min(
        boxes[id(c)].top for c, _, _ in line))  # type: ignore[union-attr]


def _inferred(zone: Zone, entries: list[tuple[Cell, bool, int]],
              document: Document | None = None) -> dict[int, BBox | None]:
    """Each entry's box by `id`: its own, or for one `locate` placed
    nowhere, the place its neighbours imply — spec 0015, 2b. Three rules,
    in order, each from placed entries only:

    1. **Its partner's column**, on the line where the entries of its own
       role sit for the pairs whose other entry shares its partner's line
       — where those sit on a line of their own, as in a grid.
       `ticket_0020`'s `NL 0482`, which tesseract reads as `nl 0429`, goes
       under `FLIGHT`, on the line of `14 OCT 2026` and `07:35`.
    2. **Otherwise on the line of the next placed entry**, in reading
       order and not its own partner — where its partner, if placed, is on
       that line too, and the line has room before the entries it precedes
       — before every entry there that it precedes. `catalogue_0015`'s
       `£9.80` and `£28.00` go on the line of `each` and `In stock`;
       `OK-330` on the line of `NEW`. The ticket's `DEPARTS` is left
       unplaced: its value `08:05` is not on the line of the next entry,
       `Economy`, and nothing says whether the page sets it over its value
       or beside it. So is `darkdeck_0009`'s `$2.14`: the next entry,
       `+9%`, starts where the tile's type starts, and the page prints the
       figure over it.
    3. **Otherwise as the page sets every pair it placed** (`_habit`, spec
       0016, 2d): where every pair of the page with both entries placed
       sets its label over its value at its left edge, a label goes over
       its placed value and a value under its placed label, as far from it
       as the page sets them. `ticket_0020`'s `DEPARTS` and `CLASS`, which
       tesseract never placed, go over `08:05` and `Economy`.

    A box implied is no wider than a point: it says where the entry
    starts and on which line. It is the render's, never the IR's."""
    boxes: dict[int, BBox | None] = {id(c): c.bbox for c, _, _ in entries}
    placed = [c.bbox for c, _, _ in entries if c.bbox is not None]
    for index, (mine, _, number) in enumerate(entries):
        if mine.bbox is not None or not placed:
            continue
        pair = zone.pairs[number]
        partner = pair.value if mine is pair.label else pair.label
        there = partner.bbox if partner.text.strip() else None
        boxes[id(mine)] = (_in_column(zone, pair, mine is pair.label, there)
                           or _before_next(entries, index, partner, there, placed)
                           or _habit(document, there, mine is pair.label))
    return boxes


HABIT = 3
"""How many pairs a page sets with both entries placed, for how it sets them
to say where it sets one with an entry placed nowhere (`_habit`)."""


def _habit(document: Document | None, there: BBox | None, label: bool) -> BBox | None:
    """Where an entry goes beside its placed partner `there`, by the page's
    habit: where every pair of the page with both entries placed — at least
    `HABIT` of them — sets its label over its value with their left edges
    within a body glyph, a label goes over `there` and a value under it, as
    far from it and as tall as the page's medians.

    The habit has to be unanimous. `form_0007` sets most labels over their
    values and some beside them, so nothing is placed there by it."""
    if document is None or there is None:
        return None
    page = _page(document)
    both = [(p.label.bbox, p.value.bbox) for zone in document.zones if zone.kind is Kind.PAIRS
            for p in zone.pairs if p.label.bbox is not None and p.value.bbox is not None
            and p.label.text.strip() and p.value.text.strip()]
    placed = [(lab, val) for lab, val in both if lab is not None and val is not None]
    if len(placed) < HABIT or not all(
            lab.bottom <= val.top and abs(lab.left - val.left) * page.x <= page.body
            for lab, val in placed):
        return None
    gap = float(median(val.top - lab.bottom for lab, val in placed))
    if label:
        high = float(median(lab.bottom - lab.top for lab, _ in placed))
        return BBox(there.left, there.top - gap - high, there.left, there.top - gap)
    high = float(median(val.bottom - val.top for _, val in placed))
    return BBox(there.left, there.bottom + gap, there.left, there.bottom + gap + high)


def _in_column(zone: Zone, pair: Pair, label: bool, there: BBox | None) -> BBox | None:
    if there is None:
        return None
    own = [(p.label if label else p.value).bbox for p in zone.pairs
           if p is not pair and (p.value if label else p.label).bbox is not None
           and (p.label if label else p.value).bbox is not None
           and _same_line((p.value if label else p.label).bbox, there)]  # type: ignore[arg-type]
    shown = [box for box in own if box is not None]
    if not shown or any(_same_line(box, there) for box in shown):
        return None
    return BBox(there.left, median(b.top for b in shown), there.left,
                median(b.bottom for b in shown))


def _before_next(entries: list[tuple[Cell, bool, int]], index: int, partner: Cell,
                 there: BBox | None, placed: list[BBox]) -> BBox | None:
    after = next((c.bbox for c, _, _ in entries[index + 1:]
                  if c.bbox is not None and c is not partner), None)
    if after is None or (there is not None and not _same_line(there, after)):
        return None
    line = [c.bbox for c, _, _ in entries if c.bbox is not None and _same_line(c.bbox, after)]
    ahead = [b for c, _, _ in entries[:index]
             if (b := c.bbox) is not None and _same_line(b, after)]
    left = (max(b.right for b in ahead) if ahead
            else min(b.left for b in placed))
    # Only where the line has room before the entries it precedes — at least
    # a glyph: `darkdeck_0009`'s `+9%` starts where its tile's type starts,
    # and the page prints `$2.14` over it, not beside it.
    following = [b.left for b in line if b.left >= left]
    if not following or min(following) - left <= after.bottom - after.top:
        return None
    return BBox(left, after.top, left, after.bottom)


def _placed(zone: Zone, document: Document,
            printed: list[list[tuple[Cell, bool, BBox]]], banded: bool = True) -> str:
    """A pairs Zone drawn line by line as the page prints it — spec 0012,
    G4: each entry starting where its box starts across the Zone's type,
    the last flush right where the page sets it there, and each line as
    far below the one before as the page sets it. The boxes are
    `_printed_lines`', which include those it implied (spec 0015, 2b).

    **No wider than its type on the page** — spec 0015, step 3: the lines'
    tracks are shares of the width they are drawn across, and given a lane
    as wide as the page gives its unit (`_lanes`), `invoice_0002`'s `NO
    554775/R1  Date 01/01/2015` spread across the two thirds of the row
    that run to the ACME mark, where the page prints it in its first
    quarter. A line wider than that in the render's type overflows the
    cap rather than wrapping or overlapping.

    **One column grid for the whole Zone** — spec 0016, step 1. Each line's
    tracks were built from that line's starts alone, its last track `auto`,
    so a column kept no edge from row to row and a line's last entry slid
    to wherever the leftover width put it: `ticket_0020`'s grid had its
    third column pushed flush right. Now an entry in a column of the Zone
    (`_aligned`) starts its track at the column's edge, or ends it there
    where only the right edges agree, and every track is a share of the
    Zone's width (`_edges`). An entry that shares its line does not
    wrap; one printed on more than one line (`WRAPS`) wraps as the page
    wraps it.

    **Under a solid band across its top** (`furnish.Anchors.bands`, spec
    0016, 3b) the first line is set as far below the Zone's top as the page
    sets it. A hatched band keeps spec 0011's placement: pushing it too
    doubled the catalogue `CP-402` card's offset. `banded` False is a grid
    of several Zones (`_grid_unit`), which no one Zone's band opens."""
    page = _page(document)
    boxes = [box for line in printed for _, _, box in line]
    left, right = min(b.left for b in boxes), max(b.right for b in boxes)
    wide = max(right - left, 1e-6)
    reach = page.body / page.x
    aligned = _aligned(printed, reach)
    sized = _role_sizes(printed, aligned, document)
    parts = []
    above: tuple[float, float] | None = None
    band = (furnish.anchor(document).bands.get(_index(document, zone))
            if banded and document.furniture else None)
    holder = zone.frame or zone.bbox
    if (band is not None and holder is not None
            and min(box.top for _, _, box in printed[0]) >= band.bbox.bottom):
        above = (holder.top, 0.0)
    after = _printed_after(document)
    for line in printed:
        line = sorted(line, key=lambda entry: entry[2].left)
        tails = [after.get(id(c), "") for c, _, _ in line]
        shown = [box for _, _, box in line]
        ends = [_flush(box, position, len(line), right, reach, aligned.get(id(c)))
                for position, (c, _, box) in enumerate(line)]
        edges = _edges(shown, ends, right)
        if edges is None:
            # Overlapping entries: each its share up to the next one's start.
            edges = [b.left for b in shown] + [right]
        tracks = [f"minmax(0,{(b - a) / wide * 100:.2f}fr)" for a, b in zip(edges, edges[1:])]
        if ends[-1][0] and right - edges[-1] > reach:
            # Set flush right short of the Zone's right: its track ends at
            # its column's edge, and the rest of the line is white space.
            tracks.append(f"minmax(0,{(right - edges[-1]) / wide * 100:.2f}fr)")
        line = [(sized.get(id(c), c), label, box) for c, label, box in line]
        size = max((c.look.size or 1.0) if c.look else 1.0 for c, _, _ in line)
        style = [f"grid-template-columns:{' '.join(tracks)}"]
        if edges[0] - left > reach:
            style.append(f"margin-left:{(edges[0] - left) / wide * 100:.2f}%")
        top, bottom = min(b.top for b in shown), max(b.bottom for b in shown)
        if above is not None:
            gap = ((top - above[0]) * page.y
                   - (ROW_BELOW * above[1] + ROW_ABOVE * size) * page.body)
            style.append(f"margin-top:{_px(gap)}")
        spans = []
        for (c, label, box), (end, _), tail in zip(line, ends, tails):
            looked = _look(c, house=_house(document, muted=label))
            if end:
                looked = ";".join(part for part in (looked, "justify-self:end") if part)
            glyph = (c.look.size if c.look and c.look.size else 1.0) * page.body
            if (box.bottom - box.top) * page.y > WRAPS * glyph:
                # Printed on more than one line: it wraps as the page wraps it.
                looked = ";".join(part for part in (looked, "white-space:normal") if part)
            css = ' class="label"' if label else ""
            spans.append(f"<span{css}{_styled(looked)}>{_cell(c, document)}{tail}</span>")
        parts.append(f'<div class="line" style="{";".join(style)}">{"".join(spans)}</div>')
        above = (bottom, size)
    inset = ""
    if (zone.bbox is not None and zone.frame is None and not zone.boxed
            and zone.fill is None
            and (left - zone.bbox.left) * page.x > ALIGN_SLACK * page.body):
        # Spec 0017, 1b: a box that starts short of its type — the stub's,
        # from the perforation — keeps the page's inset to it. Not on a
        # fill: a painted lane pads to the type already (`_columns`), and
        # `cv_0013`'s REGISTRATION stood in twice.
        inset = f";margin-left:{_px((left - zone.bbox.left) * page.x)}"
    return (f'<div class="placed" style="max-width:{_px(wide * page.x)}{inset}">'
            f'{"".join(parts)}</div>')


WRAPS = 2.0
"""How many of its own glyph heights tall an entry's box is, to be printed on
more than one line (`_placed`): every other entry drawn by its lines is
drawn on one."""


def _aligned(printed: list[list[tuple[Cell, bool, BBox]]],
             reach: float) -> dict[int, tuple[bool, float]]:
    """Each entry, by `id`, that the page sets in one column with entries of
    other lines: `(False, x)` where their left edges agree at `x`, `(True,
    x)` where only their right edges do. Edges agree within `reach`, a body
    glyph. An entry in no such column is absent.

    Measured over the twenty-one at `s11-result/`: the right-edge rule
    fires on three lone lines whose right edge meets another line's —
    `form_0007`'s `CT9 4RD`, one `catalogue_0015` card's `each`,
    `ticket_0020`'s `departure` — and draws each ending where the page
    ends it. The stub's `SEAT` and `12A` agree on both edges, so they are
    a left column."""
    entries = [(id(c), index, box) for index, line in enumerate(printed) for c, _, box in line]

    def columns(edge: Callable[[BBox], float], first: bool) -> dict[int, float]:
        found: dict[int, float] = {}
        group: list[tuple[int, int, BBox]] = []

        def close() -> None:
            if len({index for _, index, _ in group}) > 1:
                at = edge(group[0][2]) if first else edge(group[-1][2])
                found.update({key: at for key, _, _ in group})

        for entry in sorted(entries, key=lambda e: edge(e[2])):
            if group and edge(entry[2]) - edge(group[-1][2]) > reach:
                close()
                group = []
            group.append(entry)
        close()
        return found

    starts, ends = columns(lambda box: box.left, True), columns(lambda box: box.right, False)
    out = {key: (False, at) for key, at in starts.items()}
    out.update({key: (True, at) for key, at in ends.items() if key not in out})
    return out


def _flush(box: BBox, position: int, count: int, right: float, reach: float,
           column: tuple[bool, float] | None) -> tuple[bool, float]:
    """Whether an entry is set flush right, and the edge it is set to: its
    column's (`_aligned`), or else the last entry of a line flush right
    where the page sets it at the Zone's right — `In stock`."""
    if column is not None:
        return column
    if position and position == count - 1 and box.right >= right - reach:
        return True, box.right
    return False, box.left


def _edges(shown: list[BBox], ends: list[tuple[bool, float]],
           right: float) -> list[float] | None:
    """Where each entry's track of a line starts, and the last one ends —
    spec 0016, step 1: an entry set from the left starts its track at its
    column's edge, one set flush right ends it there, and between two
    entries otherwise the track changes halfway across the gap. None where
    the edges do not increase."""
    edges = [ends[0][1] if not ends[0][0] else shown[0].left]
    for position in range(1, len(shown)):
        (before_end, before_at), (end, at) = ends[position - 1], ends[position]
        if not end:
            edges.append(at)
        elif before_end:
            edges.append(before_at)
        else:
            edges.append((shown[position - 1].right + shown[position].left) / 2)
    edges.append(max(right, ends[-1][1]) if not ends[-1][0] else ends[-1][1])
    if any(b <= a for a, b in zip(edges, edges[1:])):
        return None
    return edges


PEERS = 3
"""How many measured entries a role's group holds, for its size to be the
one the page sets the group in (`_role_sizes`)."""


def _role_sizes(printed: list[list[tuple[Cell, bool, BBox]]],
                aligned: dict[int, tuple[bool, float]],
                document: Document) -> dict[int, Cell]:
    """Each pair entry, by `id`, drawn at the size its role's group shares
    — spec 0017, 2a. A group is the entries of one role, label or value,
    joined by sharing a printed line or a column (`_aligned`): a grid's
    values are one group, its labels another. Where at least `PEERS` of a
    group are measured, every entry with no size, or one within
    `SIZE_STEP` of the group's median — the measure's noise — takes the
    median. A page sets a grid's values in one style, as `_common_look`
    takes a paragraph to be set in one face; a size further from the
    median than the noise is the page's own, and stays.

    `ticket_0020`'s `NL 0482`, which `locate` never placed, was drawn at the
    body's size among values at 1.50, and the stub's five values came out
    at 1.25 and 1.38. Each entry taking its own line's and column's median
    instead only traded the stub's sizes between them: `C14` went to 1.25
    as `HALVORSEN / A` went to 1.38. Entries a Title or a Zone's extra
    lines placed are in no group."""
    pairs = {id(c) for zone in document.zones for pair in zone.pairs
             for c in (pair.label, pair.value)}
    entries = [(c, label, index) for index, line in enumerate(printed)
               for c, label, _ in line if id(c) in pairs]
    group = list(range(len(entries)))

    def root(at: int) -> int:
        while group[at] != at:
            group[at] = group[group[at]]
            at = group[at]
        return at

    for one, (cell, label, line) in enumerate(entries):
        column = aligned.get(id(cell))
        for other in range(one + 1, len(entries)):
            peer, role, at = entries[other]
            if role == label and (at == line or (column is not None
                                                 and aligned.get(id(peer)) == column)):
                group[root(other)] = root(one)

    def measured(cell: Cell) -> float | None:
        return cell.look.size if cell.look is not None else None

    members: dict[int, list[Cell]] = {}
    for position, (cell, _, _) in enumerate(entries):
        members.setdefault(root(position), []).append(cell)
    out: dict[int, Cell] = {}
    for cells in members.values():
        known = [size for cell in cells if (size := measured(cell)) is not None]
        if len(known) < PEERS:
            continue
        common = round(float(median(known)), 2)
        for cell in cells:
            own = measured(cell)
            if own is not None and (own == common or abs(own - common) >= SIZE_STEP):
                continue
            look = replace(cell.look, size=common) if cell.look is not None else Look(size=common)
            out[id(cell)] = replace(cell, look=look)
    return out


def _title_as_label(zone: Zone) -> bool:
    """Whether a pairs Zone's Title is its first value's label — spec 0017,
    2b: the first pair has a value and no label, the Title is set at the
    Zone's left, and it is measured as the Zone's other labels are, its
    size within `SIZE_STEP` of their median and its ink within
    `COLOUR_APART` of theirs. A heading over the fields is set apart from
    them, larger or in another ink: `darkdeck_0009`'s `COST PER MILLION`,
    0.7 over labels of 0.9 in red, stays a Title.

    `ticket_0020`'s `PASSENGER`, 0.88 among labels of 0.88 and 1.0, was
    lifted into its Zone's Title by the caption pass and drawn bold in the
    page's ink, the one label of the grid not muted; the stub prints the
    same word as a label."""
    if (zone.kind is not Kind.PAIRS or not zone.title or not zone.pairs
            or zone.title_align not in (None, "left") or zone.title_size is None
            or any(pair.marks for pair in zone.pairs)):
        return False
    first = zone.pairs[0]
    if first.label.text.strip() or not first.value.text.strip():
        return False
    looks = [pair.label.look for pair in zone.pairs[1:]
             if pair.label.text.strip() and pair.label.look is not None]
    sizes = [look.size for look in looks if look.size is not None]
    if len(sizes) < PEERS or abs(float(median(sizes)) - zone.title_size) >= SIZE_STEP:
        return False
    inks = [look.color for look in looks if look.color is not None]
    if zone.title_color is not None and inks:
        middle = (int(median(i[0] for i in inks)), int(median(i[1] for i in inks)),
                  int(median(i[2] for i in inks)))
        if _apart(zone.title_color, middle) > COLOUR_APART:
            return False
    return True


def _title_label(zone: Zone, below: float) -> tuple[Cell, bool, BBox]:
    """A Zone's Title drawn as its first value's label (`_title_as_label`):
    at the place `_title_line` gives it, in its own measured look, not bold."""
    cell, _, box = _title_line(zone, below)
    look = Look(size=zone.title_size, color=zone.title_color,
                caps=zone.title_caps or None)
    return replace(cell, look=look), True, box


PLACED_CSS = (
    ".placed .line { display:grid; align-items:baseline; }",
    ".placed .line > span { white-space:nowrap; padding-right:.3em; }",
    ".placed .line > span:only-child { white-space:normal; }",
    ".placed .label { color:var(--muted); }",
)
"""A pairs Zone drawn by its printed lines — spec 0012, G4. Emitted only
for a page that has one."""


LINE_CSS = (
    "dl.pairs dd.line { grid-column:1 / -1; }",
    ".zone-summary dl.pairs dd.line { font-weight:inherit; text-align:inherit; }",
)
"""A pairs entry with no partner and no mark drawn as a line — spec 0015,
2c. Emitted only for a page that has one."""


def _alone(document: Document) -> bool:
    """Whether a pairs Zone holds an entry with no partner and no mark —
    a line, `LINE_CSS`."""
    return any(bool(pair.label.text.strip()) != bool(pair.value.text.strip())
               and not pair.marks
               for zone in document.zones if zone.kind is Kind.PAIRS
               for pair in zone.pairs)


def _merged(attribute: str, css: str) -> str:
    """A ` style="..."` attribute with `css` added to it."""
    if not attribute:
        return f' style="{css}"'
    return attribute[:-1] + f';{css}"'


def _prose(zone: Zone, document: Document) -> str:
    """Blocks in order, with runs of `item` gathered into lists.

    `prose` and `list` are not disjoint: `PROSE_PROMPT` offers `item` as a block
    kind, so a bulleted region read as prose comes back with exactly the blocks a
    LIST Zone would have. Rendering those as paragraphs made the classifier's
    choice change the HTML for identical content — silently, since a prose Zone
    full of items is complete, carries no Failure and no Caveat, and reads as a
    success. Gathering them here means the Kind decides which prompt is asked and
    stops deciding what the reader gets.

    Only *consecutive* items group, because a paragraph between two bullets ends
    the list on the page and should end it here.
    """
    # Spec 0019, C3: a chip printed on the line before it is drawn there.
    onto = _on_its_line(zone.blocks)
    carried = {id(block) for chips in onto.values() for block in chips}
    blocks = [block for block in zone.blocks if id(block) not in carried]
    spacing = dict(zip(map(id, blocks), _spacing(blocks, _page(document))))
    for key, ruled in _ruled(zone, document).items():
        if key in spacing:
            spacing[key] = (ruled, spacing[key][1])
    # Spec 0012, G6: each Block set where the page sets it, its lines
    # broken where the page breaks them.
    aligns = _block_aligns(zone, document)
    lane = _lane(zone, document)
    insets = _INSETS.get().get(id(zone), [])
    parts = []
    for is_item, run in groupby(blocks, key=lambda b: b.kind == "item"):
        if is_item:
            listed = list(run)
            items = "".join(_inset_into(
                f"<li{_li_style(b, document, _styled(spacing[id(b)][0]))}>"
                f"{_lines(b, document, lane)}</li>", b, insets, document) for b in listed)
            # The list's own margin below gives way, as a paragraph's does.
            closed = spacing[id(listed[-1])][1]
            parts.append(f"<ul{_styled('margin-bottom:0' if closed else '')}>"
                         f"{items}</ul>")
        else:
            for b in run:
                above, closed = spacing[id(b)]
                aligned = f"text-align:{aligns[id(b)]}" if id(b) in aligns else ""
                drawn = _block(b, document, ";".join(
                    part for part in (above, "margin-bottom:0" if closed else "", aligned)
                    if part), lane)
                if id(b) in onto:
                    cut = drawn.rindex("</")
                    drawn = drawn[:cut] + _chips_on(b, onto[id(b)], document) + drawn[cut:]
                parts.append(_inset_into(drawn, b, insets, document))
    return "".join(parts)


@dataclass(frozen=True)
class _Inset:
    """A picture the page sets inside a text Zone, beside its lines
    (`_insets`): drawn at the start of the Block it is set beside,
    floated to its side, `down` below the Block's top and `gap` from its
    lines; `cap` where it is the Block's first letter."""

    picture: Zone
    block: Block
    side: str
    down: float
    gap: float
    cap: bool


_INSETS: ContextVar[dict[int, list[_Inset]]] = ContextVar("_INSETS", default={})
"""The pictures drawn inside their text Zone, by the Zone's id, while
`_body` draws the page (`_insets`)."""


def _insets(document: Document) -> dict[int, list[_Inset]]:
    """The pictures a parsed page (`_SLOTS`) sets inside a prose Zone,
    beside its lines — spec 0030, 1b: c0509's icon before each venue
    line, c0399's and c0407's drop caps, c0008's box numbers before their
    fields. Each lies within the Zone's box, and the Zone's lines set beside
    it all start past its right edge (or end before its left): the text
    runs beside it. Drawn on its own row under the Zone, each added its
    height and stood apart from the line it marks.

    **A picture at a Block's top, beside its first line and `CAP_LINES`
    of its lines or more, is the Block's first letter** (spec 0019, C4's
    rule): the parser reads the letter into the line's text — c0399's
    `Every`, its box starting past the `E` — so the text keeps it, and the
    picture draws it (`INSET_CSS`). An icon stands beside one line:
    c0509's pin beside `Accessible entrance`, 17 px against the line's
    8 px of ink, is no letter. A picture beside no line, or in a Zone
    of any other Kind, is drawn as before."""
    if _SLOTS.get() is None:
        return {}
    page = _page(document)
    hosts = [zone for zone in document.zones
             if zone.kind is Kind.PROSE and zone.bbox is not None and zone.blocks]
    found: dict[int, list[_Inset]] = {}
    for picture in document.zones:
        box = picture.bbox
        if (picture.kind is not Kind.FIGURE or not picture.pixels or box is None
                or (picture.graphic_kind or "figure") in MARKS):
            continue
        holding = [zone for zone in hosts if zone.bbox is not None
                   and zone.bbox.left - SLACK <= box.left and box.right <= zone.bbox.right + SLACK
                   and zone.bbox.top - SLACK <= box.top and box.bottom <= zone.bbox.bottom + SLACK]
        if not holding:
            continue
        host = min(holding, key=lambda z: (z.bbox.right - z.bbox.left) * (z.bbox.bottom - z.bbox.top)
                   if z.bbox is not None else 0.0)
        beside = [(block, line) for block in host.blocks for line in block.lines
                  if line.bbox is not None and _overlaps_down(line.bbox, box)]
        if not beside:
            continue
        lines = [line.bbox for _, line in beside if line.bbox is not None]
        if all(line.left >= box.right - SLACK / 4 for line in lines):
            side, gap = "left", (min(line.left for line in lines) - box.right) * page.x
        elif all(line.right <= box.left + SLACK / 4 for line in lines):
            side, gap = "right", (box.left - max(line.right for line in lines)) * page.x
        else:
            continue
        block = min(beside, key=lambda pair: pair[1].bbox.top if pair[1].bbox else 0.0)[0]
        first = block.lines[0].bbox
        if first is None:
            continue
        cap = (side == "left" and box.top <= first.bottom
               and sum(1 for own, _ in beside if own is block) >= CAP_LINES
               and block.lines[0].text[:1].isalpha())
        found.setdefault(id(host), []).append(_Inset(
            picture, block, side, max(0.0, (box.top - first.top) * page.y), max(0.0, gap), cap))
    return found


def _overlaps_down(line: BBox, box: BBox) -> bool:
    """Whether a printed line stands beside `box`: a third of its height
    or more within the box's."""
    return min(line.bottom, box.bottom) - max(line.top, box.top) >= (line.bottom - line.top) / 3


def _inset_into(drawn: str, block: Block, insets: list[_Inset], document: Document) -> str:
    """`drawn`, the Block's element, with the pictures set beside it
    (`_insets`) floated at its start, its first letter left to the
    picture where the picture is that letter."""
    own = [inset for inset in insets if inset.block is block]
    if not own:
        return drawn
    page = _page(document)
    pictures = "".join(
        f'<img class="inset" src="data:image/png;base64,{inset.picture.pixels}"'
        f' alt="{html.escape(inset.picture.graphic_kind or "figure")}"'
        f' style="float:{inset.side};clear:{inset.side};height:auto;'
        f'width:{_px((inset.picture.bbox.right - inset.picture.bbox.left) * page.x)};'
        + (f'margin:{_px(inset.down)} {_px(inset.gap)} 0 0"' if inset.side == "left"
           else f'margin:{_px(inset.down)} 0 0 {_px(inset.gap)}"') + ">"
        for inset in own if inset.picture.bbox is not None)
    opened = drawn.index(">") + 1
    head = drawn[:opened]
    if any(inset.cap for inset in own):
        head = (head.replace(' class="', ' class="capped ', 1) if ' class="' in head
                else head[:-1] + ' class="capped">')
    return head + pictures + drawn[opened:]


CAP_LINES = 2
"""How many of its Block's lines a picture set at the Block's top stands
beside, at least, to be its first letter (`_insets`): a drop cap is set
two lines deep or more (spec 0019, C4), c0399's three, c0407's four."""

INSET_CSS = ".capped::first-letter { font-size:0; }"
"""A Block's first letter where a picture set beside it draws it
(`_insets`): kept in its word, for `project()` reads the word, and drawn
by the picture alone."""


def _on_its_line(blocks: list[Block]) -> dict[int, list[Block]]:
    """The chips the page prints at the end of a line, by the id of the
    Block that line ends — spec 0019, C3: a Block of one line printed on a
    chip, standing after the last line of the Block before it
    (`_beside`). `sample_css_0004`'s badge after its heading, which the
    model returned as an item of its own and the render drew on a line
    below. Items are left to `_items`, which sets them side by side."""
    host: dict[int, Block] = {}
    onto: dict[int, list[Block]] = {}
    for before, block in zip(blocks, blocks[1:]):
        if len(block.lines) != 1 or not before.lines:
            continue
        chip, last = block.lines[0], before.lines[-1]
        look = chip.look
        target = host.get(id(before), before)
        if (look is None or look.fill is None or look.chip is None
                or chip.bbox is None or last.bbox is None or target.kind == "item"
                or not _beside(last.bbox, look.chip)):
            continue
        host[id(block)] = target
        onto.setdefault(id(target), []).append(block)
    return onto


def _chips_on(block: Block, chips: list[Block], document: Document) -> str:
    """The chips at the end of `block`'s last line, each its page's gap
    from what it follows. In a heading a chip keeps its own size — the
    body's where it was not measured — and not the heading's."""
    page = _page(document)
    before = block.lines[-1].bbox
    out = []
    for chip in chips:
        cell = chip.lines[0]
        look, box = cell.look, cell.bbox
        assert look is not None and look.chip is not None and before is not None
        parts = [f"margin-left:{_px(max(0.0, (look.chip.left - before.right) * page.x))}"]
        if look.size is not None:
            parts.append(f"font-size:{_calc(look.size)}")
        elif block.kind == "heading":
            parts.append("font-size:var(--body, 1em)")
        if look.bold is False:
            parts.append("font-weight:400")
        out.append(_cell(cell, document, ";".join(parts)))
        before = look.chip if box is not None else before
    return "".join(out)


def _styled(css: str) -> str:
    return f' style="{css}"' if css else ""


def _ruled(zone: Zone, document: Document) -> dict[int, str]:
    """The Blocks a rule the page draws stands over, by id, each with the
    style that draws it — spec 0012, G3a: the space from the Block above
    to the rule, the rule, and the space from it to the Block's own ink,
    each less what the line boxes reach past the ink, as `_spacing` takes
    it. `certificate_0021`'s signature lines, `cv_0013`'s sidebar rules."""
    if not document.furniture:
        return {}
    anchors = furnish.anchor(document)
    index = _index(document, zone)
    page = _page(document)
    out: dict[int, str] = {}
    for position, block in enumerate(zone.blocks):
        rule = anchors.blocks.get((index, position))
        if rule is None or not position:
            continue
        uppers = [c.bbox for c in zone.blocks[position - 1].lines if c.bbox is not None]
        lowers = [c.bbox for c in block.lines if c.bbox is not None]
        if not uppers or not lowers:
            continue
        upper, lower = _union(uppers), _union(lowers)
        above = (rule.bbox.top - upper.bottom) * page.y \
            - ROW_BELOW * _drawn_size(zone.blocks[position - 1]) * page.body
        below = (lower.top - rule.bbox.bottom) * page.y \
            - ROW_ABOVE * _drawn_size(block) * page.body
        out[id(block)] = (f"margin-top:{_px(above)};{_line(rule, page)};"
                          f"padding-top:{_px(below)}")
    return out


def _list(zone: Zone, document: Document) -> str:
    """Items only, and deliberately nothing else.

    Kept separate from `_prose` rather than routed through it. Dropping a
    non-item block is the point: a LIST Zone that comes back as paragraphs
    renders an empty `<ul>`, which is visible as the mis-read it is. `_prose`
    keeps every block because there nothing has claimed the region is a list.
    """
    listed = [b for b in zone.blocks if b.kind == "item"]
    across = _side_by_side(listed, zone, document)
    if across is not None:
        items = "".join(f"<li{_li_style(b, document)}>{_lines(b, document)}</li>"
                        for b in listed)
        justify = {"centre": ";justify-content:center",
                   "right": ";justify-content:flex-end"}.get(zone.align or "", "")
        return (f'<ul style="display:flex;flex-wrap:wrap;gap:{_px(across)};'
                f'list-style:none;padding:0{justify}">{items}</ul>')
    # Spaced only where every Block is drawn: a gap is from the Block before.
    spacing = ([above for above, _ in _spacing(listed, _page(document))]
               if len(listed) == len(zone.blocks) else [""] * len(listed))
    ruled = _ruled(zone, document) if len(listed) == len(zone.blocks) else {}
    spacing = [ruled.get(id(b), above) for b, above in zip(listed, spacing)]
    items = "".join(
        f"<li{_li_style(b, document, _styled(above))}>{_lines(b, document)}</li>"
        for b, above in zip(listed, spacing)
    )
    return f"<ul>{items}</ul>"


def _side_by_side(items: list[Block], zone: Zone, document: Document) -> float | None:
    """The gap between items the page prints side by side on one printed
    line, in pixels, or None — spec 0013, step 3d. `pricing_0017`'s
    Monthly / Annual toggle and `sample_semantic_0005`'s `html, web,
    standards` were drawn as bulleted columns; neither page prints a
    marker. A header's list is drawn on one line by the house style."""
    boxes = [line.bbox for block in items for line in block.lines]
    if (zone.role is Role.HEADER or len(items) < 2
            or any(len(block.lines) != 1 for block in items)):
        return None
    placed = [box for box in boxes if box is not None]
    if (len(placed) != len(boxes) or max(b.top for b in placed) >= min(b.bottom for b in placed)
            or any(b.left < a.right for a, b in zip(placed, placed[1:]))):
        return None
    page = _page(document)
    return float(median((b.left - a.right) * page.x for a, b in zip(placed, placed[1:])))


FIGURE_PLACE = {"centre": ";margin:0 auto", "right": ";margin-left:auto"}
"""A picture is a block, which `text-align` does not move: it is set centred
or flush right by its margins — `receipt_0010`'s barcode, `invoice_0002`'s
logo. Spec 0011, step 1c."""


def _figure(zone: Zone, document: Document) -> str:
    """A Graphic is drawn from its own pixels; a Mark keeps its text.

    **Drawn since spec 0007 Phase A3, 2026-09-26.** A Graphic with pixels is an
    `<img>` of them, and whatever was read off it goes to `alt` — reachable,
    and not printed. Printed, it was invented text: `sparksuite` was
    `invoice_0001`'s only invented word and `logo` one of `receipt_0010`'s,
    because the page shows both only as pixels. Decided on entry with the
    measurement: both words leave, precision reaches 1.000 on both documents,
    and nothing else scored moves.

    The styling is on the elements rather than in `STYLESHEET`, because the
    stylesheet is inside every render and a rule added there changed the bytes
    of all fifteen documents to draw two of them.

    A Graphic with no pixels — a hand-built Zone, an IR read back from before
    A3 — keeps the placeholder, and a chart's title and axis labels there are
    still captured as a caption. Chart data is never reconstructed from
    geometry either way.
    """
    kind = zone.graphic_kind or "figure"
    if kind in MARKS:
        disc = _disc(zone, document)
        if disc is not None:
            return _on_disc(zone, disc, document)
        # A Mark with no text — an illegible signature — falls back to naming
        # itself. That it is there is the finding, and an empty box states it
        # less clearly than the word does.
        text = "".join(_lines(b, document) for b in zone.blocks)
        return (
            f'<div class="mark" data-kind="{html.escape(kind)}">'
            f"{text or html.escape(kind)}</div>"
        )

    if zone.pixels:
        read = " ".join(cell.text for block in zone.blocks for cell in block.lines)
        return (
            f'<figure style="margin:0" data-kind="{html.escape(kind)}"'
            f'{_bbox_attr(zone)}>'
            f'<img src="data:image/png;base64,{zone.pixels}"'
            f' alt="{html.escape(read or kind)}"'
            ' style="display:block;max-width:100%;height:auto'
            f'{FIGURE_PLACE.get(zone.align or "", "")}"></figure>'
        )

    caption = "".join(
        f"<figcaption>{_lines(b, document)}</figcaption>"
        for b in zone.blocks
        if b.lines
    )
    bbox = _bbox_attr(zone)
    return (
        f'<figure class="omitted" data-kind="{html.escape(kind)}"{bbox}>'
        f"{caption or f'<figcaption>{html.escape(kind)}</figcaption>'}</figure>"
    )


def _disc(zone: Zone, document: Document) -> Furniture | None:
    """The disc a Mark is printed on, where the page draws one: a solid
    fill drawn round (`Furniture.disc`) whose middle lies in the Zone."""
    if zone.bbox is None:
        return None
    for item in document.furniture:
        if item.kind == "fill" and item.style == "solid" and item.disc:
            middle = ((item.bbox.left + item.bbox.right) / 2,
                      (item.bbox.top + item.bbox.bottom) / 2)
            if (zone.bbox.left <= middle[0] <= zone.bbox.right
                    and zone.bbox.top <= middle[1] <= zone.bbox.bottom):
                return item
    return None


def _ringed(zone: Zone, document: Document) -> bool:
    """Whether the frame round a Zone is the ring round the disc its Mark
    is printed on — drawn with the disc, by `_on_disc`, and not as a box."""
    if zone.graphic_kind not in MARKS:
        return False
    disc = _disc(zone, document)
    return disc is not None and disc.ring is not None


def _on_disc(zone: Zone, disc: Furniture, document: Document) -> str:
    """A Mark drawn as the disc the page prints it on — spec 0019, C3: the
    disc's size and fill, and each of its lines on a line of its own in its
    own size, weight and ink, centred: `certificate_0021`'s seal, which the
    render drew as a text box in the flag's colour."""
    page = _page(document)
    lines = [line for block in zone.blocks for line in block.lines]
    inks = [line.look.color for line in lines
            if line.look is not None and line.look.color is not None]
    parts = ["display:inline-flex", "flex-direction:column", "align-items:center",
             "justify-content:center", "border:0", "padding:0", "border-radius:50%",
             "letter-spacing:normal", "font-weight:400", "line-height:1.15",
             f"width:{_px((disc.bbox.right - disc.bbox.left) * page.x)}",
             f"height:{_px((disc.bbox.bottom - disc.bbox.top) * page.y)}"]
    painted = not _layer_draws(disc)
    if painted:
        parts.append(f"background:{_rgb(disc.color)}")
    if inks:
        parts.append(f"color:{_rgb(Counter(inks).most_common(1)[0][0])}")
    if painted and disc.ring is not None and disc.second is not None:
        # The ring the page draws round it, clear of it.
        gap, width = disc.ring[0] * page.x, (disc.ring[0] + disc.ring[1]) * page.x
        ground = document.style.page_bg if document.style is not None else (255, 255, 255)
        parts.append(f"box-shadow:0 0 0 {_px(gap)} {_rgb(ground)},"
                     f"0 0 0 {_px(width)} {_rgb(disc.second)}")
    drawn = "".join(f'<span style="{";".join(p for p in ("display:block", _look(line)) if p)}">'
                    f"{_cell(line, document)}</span>" for line in lines)
    return (f'<div class="mark" data-kind="{html.escape(zone.graphic_kind or "mark")}"'
            f' style="{";".join(parts)}">{drawn}</div>')


SIZE_STEP = 0.15
"""A Cell's measured size is drawn only this far from the body or more —
spec 0011, step 4a. Over the labelled Cells the measure is within 0.12 of
the source's size nine times in ten; inside that it is noise."""


COLOUR_APART = 60
"""Channel-sum by which an entry's measured ink must differ from the colour
its element is drawn in for the render to draw it — spec 0011, step 4b.
Over the 649 labelled Cells of the ten screenshots the measured ink is
within 2 of the colour Chrome drew nine times in ten and within 18 nineteen
in twenty; the nearest true difference from a page's ink is
`statement_0006`'s green credit figures, 69."""


def _apart(one: tuple[int, int, int], other: tuple[int, int, int]) -> int:
    return sum(abs(a - b) for a, b in zip(one, other))


def _house(document: Document, *, muted: bool = False) -> tuple[int, int, int]:
    """The colour an element is drawn in when no entry says otherwise: the
    page's ink, or for a muted element — a `dt`, an attribution, a field's
    label — the ink a third of the way to the ground, as `--muted` is."""
    style = document.style or Style()
    return _toward(style.ink, style.page_bg, 0.33) if muted else style.ink


def _look(cell: Cell | None, *, sized: bool = True, bold: bool = False,
          house: tuple[int, int, int] | None = None) -> str:
    """The inline style for how the page prints one entry — spec 0011,
    step 4: its size against the page's body, and bold or italic **where
    the page sets it and the stylesheet does not**. **Weight as measured,
    never by element** — spec 0019, C2: an element the stylesheet draws
    bold — a heading, a header cell, a total — is drawn regular where its
    entry measured regular, and keeps the house weight only where nothing
    was measured. A slant the house style draws is never removed. `sized`
    is False where the element already has its own size (a heading);
    `bold` is True where it is already bold.
    `house` is the colour the element is drawn in otherwise: the entry's
    own is drawn where it differs by more than `COLOUR_APART` (4b). A chip
    carries its own colour — see `_chip`."""
    look = cell.look if cell is not None else None
    if look is None:
        return ""
    parts = []
    if sized and look.size is not None and abs(look.size - 1.0) >= SIZE_STEP:
        parts.append(f"font-size:calc({look.size:.2f} * var(--body, 1em))")
        if look.face is None and _display(look.size):
            parts.append(_display(look.size))
    if look.bold and not bold:
        parts.append("font-weight:700")
    elif bold and look.bold is False:
        parts.append("font-weight:400")
    if look.italic:
        parts.append("font-style:italic")
    if look.caps:
        parts.append("font-variant:small-caps")
    if look.face in OWN_FACE:
        parts.append(f"font-family:{_own_face(look.face)}")
    if (house is not None and look.color is not None and look.fill is None
            and _apart(look.color, house) > COLOUR_APART):
        parts.append(f"color:{_rgb(look.color)}")
    return ";".join(parts)


def _own_look(line: Cell, above: Cell, *, house: tuple[int, int, int] | None) -> str:
    """A second line's style inside its first line's cell — spec 0019, B1:
    `_look`'s, and its size and weight stated even where they are the
    house's, since the element round it carries the first line's."""
    parts = [part for part in _look(line, house=house).split(";") if part]
    look, first = line.look, above.look
    if look is None or first is None:
        return ";".join(parts)
    if (look.size is not None and first.size is not None
            and abs(look.size - 1.0) < SIZE_STEP <= abs(first.size - look.size)):
        parts.insert(0, "font-size:var(--body, 1em)")
    if first.bold and look.bold is False:
        parts.append("font-weight:400")
    if first.italic and look.italic is False:
        parts.append("font-style:normal")
    return ";".join(parts)


def _common_colour(cells: list[Cell], house: tuple[int, int, int] | None) -> str:
    """One colour for a block of lines: the middle of theirs, where most of
    its lines are within `COLOUR_APART` of it and it is that far from the
    house colour."""
    ink = _common_ink(cells, house)
    return "" if ink is None else f"color:{_rgb(ink)}"


def _common_ink(cells: list[Cell], house: tuple[int, int, int] | None
                ) -> tuple[int, int, int] | None:
    """`_common_colour`'s colour, or None where the block takes the house's."""
    if house is None or not cells:
        return None
    inks = [cell.look.color for cell in cells
            if cell.look is not None and cell.look.color is not None
            and cell.look.fill is None]
    if not inks:
        return None
    middle = (int(median(i[0] for i in inks)), int(median(i[1] for i in inks)),
              int(median(i[2] for i in inks)))
    near = sum(1 for ink in inks if _apart(ink, middle) <= COLOUR_APART)
    if near * 5 < len(cells) * 3 or _apart(middle, house) <= COLOUR_APART:
        return None
    return middle


def _own_inks(block: Block, rendered: list[str], ink: tuple[int, int, int] | None) -> None:
    """Each kept line of the parser's in its own colour, where it measured
    `COLOUR_APART` from the colour its block is drawn in — spec 0024, part
    two, direction 1: c0568's orange `Thursday, November 5` over its grey
    `7:00 pm, Reading Room`, statement_0006's green and red amounts, one
    colour for the block drew both in one ink. D2's alone."""
    if ink is None or not any(line.readings and line.readings[0].engine == ENGINE
                              for line in block.lines):
        return
    for index, line in enumerate(block.lines):
        look = line.look
        if (look is not None and look.color is not None and look.fill is None
                and _apart(look.color, ink) > COLOUR_APART):
            rendered[index] = f'<span style="color:{_rgb(look.color)}">{rendered[index]}</span>'


def _common_look(cells: list[Cell], *, sized: bool = True, bold: bool = False,
                 house: tuple[int, int, int] | None = None) -> str:
    """One style for a block of lines: the one most of its lines have, or
    none — a paragraph is set in one face, and a line measured otherwise is
    more likely noise than a change of face mid-paragraph."""
    if not cells:
        return ""
    styles = Counter(_look(cell, sized=sized, bold=bold) for cell in cells)
    style, count = styles.most_common(1)[0]
    shape = style if count * 5 >= len(cells) * 3 else ""
    return ";".join(part for part in (shape, _common_colour(cells, house)) if part)


def _li_style(block: Block, document: Document, spaced: str = "") -> str:
    """A list item's `style`, its own look added to any it already has."""
    looked = ";".join(part for part in (_common_look(block.lines, house=_house(document)),
                                        _leading(block, document)) if part)
    if not looked:
        return spaced
    if spaced:
        return spaced[:-1] + ";" + looked + '"'
    return f' style="{looked}"'


def _leading(block: Block, document: Document) -> str:
    """A Block's line height as the page prints its lines, on a page drawn
    top-down (`_SLOTS`) — spec 0030, step 2: the median distance from one
    placed line's top to the next's. Over 493 dev prose Zones the house's
    1.5 drew the pitch 0.90 to 1.18 of the page's (deciles). '' for a
    Block of one placed line, or one whose lines the page does not set
    one under another at a pitch a line can hold (`LEADING`)."""
    if _SLOTS.get() is None:
        return ""
    boxes = [line.bbox for line in block.lines if line.bbox is not None]
    if len(boxes) < 2 or len(boxes) < len(block.lines):
        return ""
    pitches = [b.top - a.top for a, b in zip(boxes, boxes[1:])]
    if any(pitch <= 0 for pitch in pitches):
        return ""
    page = _page(document)
    pitch = median(pitches) * page.y
    ink = median(box.bottom - box.top for box in boxes) * page.y
    if not LEADING[0] * ink <= pitch <= LEADING[1] * ink:
        return ""
    return f"line-height:{pitch:.1f}px"


LEADING = (1.05, 3.0)
"""The pitch a Block's lines are drawn at, as a share of their ink's
height, within which it is the page's leading (`_leading`): closer, the
lines overlap; further apart, the page sets space between them that is
not leading."""


def _block(block: Block, document: Document, spacing: str = "",
           lane: _Lane | None = None) -> str:
    if block.kind == "heading":
        # A size is only ever set smaller than `h1`'s own 1.6em — see
        # `style.heading_sizes` — so the stylesheet keeps the heading's weight
        # and margins and this changes only how large it is.
        looked = _common_look(block.lines, sized=False, bold=True, house=_house(document))
        measured = _heading_size(block)
        size = f"font-size:{measured:.2f}em" if measured else ""
        if "font-family" not in looked:
            size = ";".join(part for part in (size, _display(measured or 1.6)) if part)
        both = ";".join(part for part in (size, looked, spacing, _leading(block, document))
                        if part)
        return f"<h1{_styled(both)}>{_lines(block, document, lane)}</h1>"
    looked = _common_look(block.lines, house=_house(
        document, muted=block.kind == "attribution"))
    leading = _leading(block, document)
    indent = _hanging(block, _page(document)) or _indent(block, _page(document))
    style = _styled(";".join(part for part in (looked, spacing, indent, leading)
                             if part))
    if block.kind == "quote":
        return f"<blockquote{style}>{_lines(block, document, lane)}</blockquote>"
    if block.kind == "attribution":
        return f'<p class="attribution"{style}>{_lines(block, document, lane)}</p>'
    cap = _cap(block, document)
    if cap:
        style = _styled(";".join(part for part in (
            looked, spacing, indent, cap, leading) if part))
        return f'<p class="cap"{style}>{_lines(block, document, lane)}</p>'
    if block.kind in KEEPS_ITS_LINES:
        house = _house(document)
        return f"<p{style}>{_lines(block, document, lane, _common_ink(block.lines, house) or house)}</p>"
    return f"<p{style}>{_lines(block, document, lane)}</p>"


CAP_CSS = ("p.cap::first-letter { float:left; font-size:var(--cap, 3em); line-height:1;"
           " padding-right:var(--cap-gap, .1em); font-weight:var(--cap-weight, normal); }")
"""A drop cap, drawn as the page draws one — spec 0019, C4: the
paragraph's first letter floated, its lines running round it. A
`::first-letter`, so the letter stays in its word's text: a floated
element is a block to `project()`, which would read `T` and `he` where the
page prints `The`. Emitted only on a page that has one."""


def _cap(block: Block, document: Document) -> str:
    """A drop cap's size, weight and room, as the custom properties
    `CAP_CSS` reads: as tall as the page draws it (its measured size, in
    ems of the body), bold where it measured bold, and as far from the
    lines set beside it as the page sets them. '' where the paragraph has
    no cap."""
    first = block.lines[0] if block.lines else None
    if first is None or first.display != "cap" or first.bbox is None:
        return ""
    page, box, look = _page(document), first.bbox, first.look
    parts = []
    if look is not None and look.size is not None:
        parts.append(f"--cap:{_calc(look.size)}")
    if look is not None and look.bold:
        parts.append("--cap-weight:700")
    beside = [cell.bbox.left for cell in block.lines[1:]
              if cell.bbox is not None and box.top <= cell.bbox.top <= box.bottom]
    if beside:
        parts.append(f"--cap-gap:{_px(max(0.0, (median(beside) - box.right) * page.x))}")
    return ";".join(parts)


KEEPS_ITS_LINES = frozenset({"address"})
"""Block kinds whose line structure is content rather than an artefact of wrapping.

**Measured, not assumed — Phase A1, 2026-09-24.** Over the corpus, the extra
lines carried by every other kind sum *exactly* to the excess hard breaks the
scorer reports per document: `newsletter_0008` 30 paragraph + 1 heading = its
+31, `darkdeck_0009` 5 + 1 item = +6, `report_0011` 5 = +5,
`sample_semantic_0005` 3 + 1 quote = +4, `cv_0013` 1 = +1. All eight multi-line
`address` blocks sit in `invoice_0001`, `invoice_0002` and `receipt_0010` —
the three documents whose sources genuinely print 6, 3 and 9 hard breaks.

So reflowing everything but an address removes precisely the breaks the output
invented and leaves every break the page really has. A postal address, a set of
metric lines and a signature block read as lines; a paragraph does not.
"""


WORDLISTS = ("/usr/share/dict/words", "/usr/dict/words")
"""Where to look for a list of English words, in order. First one wins.

**A hyphen at a line end is ambiguous and the picture cannot resolve it.**
`newsletter_0008` breaks `con-` / `firmed`, where the hyphen exists only
because the line wrapped — the source DOM says `confirmed` — and in the same
document breaks `nine-` / `month`, where the hyphen is part of the compound and
the source says `nine-month`. Both look identical in the crop the model reads,
so nothing in the pixels tells them apart. Knowing which is which is knowing
the language, and that is what a word list is.

**Absent, every hyphen is kept**, which is the side where being wrong is free:
keeping one that should have gone leaves `con` and `firmed` exactly as they
score today, while dropping one that should have stayed turns `nine-month` into
`ninemonth` and costs two source words. Phase A1 measured that failure rather
than predicting it — the T1 ratchet caught `nine` on the first replay.
"""

_PREFIXES = ("re", "un", "pre", "sub", "non", "over", "under", "mis", "dis",
             "co", "inter", "anti")


@lru_cache(maxsize=1)
def _vocabulary() -> frozenset[str]:
    for path in WORDLISTS:
        try:
            with open(path, encoding="utf-8", errors="ignore") as handle:
                return frozenset(line.strip().lower() for line in handle
                                 if line.strip())
        except OSError:
            continue
    return frozenset()


def _is_a_word(candidate: str, vocabulary: frozenset[str] | None = None) -> bool:
    """Whether joining the two fragments spells something English.

    Light morphology on top of the list, because `web2` carries lemmas: it has
    `slipway` but not `slipways`, and `line` but not `relined`. Without the
    suffix and prefix steps the rule strips 3 of the corpus's 5 soft hyphens
    instead of 5, and with them it is right on all 15 cases measured — every
    soft hyphen dropped, every compound kept.
    """
    words = _vocabulary() if vocabulary is None else vocabulary
    if not words:
        return False
    word = candidate.lower()
    if word in words:
        return True
    for suffix in ("s", "es", "d", "ed", "ing", "ly"):
        if word.endswith(suffix) and word[: -len(suffix)] in words:
            return True
    for suffix in ("ed", "ing"):
        if word.endswith(suffix) and word[: -len(suffix)] + "e" in words:
            return True
    for prefix in _PREFIXES:
        if not word.startswith(prefix) or len(word) <= len(prefix) + 2:
            continue
        rest = word[len(prefix):]
        if rest in words:
            return True
        for suffix in ("d", "ed", "s"):
            if rest.endswith(suffix) and rest[: -len(suffix)] in words:
                return True
        for suffix in ("ed", "d"):
            if rest.endswith(suffix) and rest[: -len(suffix)] + "e" in words:
                return True
    return False


_LAST_WORD = re.compile(r"[^\W_]+\Z")
_FIRST_WORD = re.compile(r"\A[^\W_]+")

SPACE, TIGHT, DEHYPHENATE = "space", "tight", "dehyphenate"


def _how_to_join(previous: str, following: str) -> str:
    """How two wrapped lines are put back together.

    `SPACE` is the ordinary case — one line wrapped into the next and the words
    either side are whole. The other two are the cases where a word itself was
    cut, both measured in the corpus rather than imagined:

    - `TIGHT` for a **drop cap**. `newsletter_0008`'s masthead sets `T` in its
      own box, so the model reads a line of one letter and then `he stretch of
      towpath`. Joined with a space that scores as `t` and `he`; joined tight
      it is `the`. `TIGHT` also covers a **compound** whose own hyphen fell at
      the line end, where the hyphen is kept.
    - `DEHYPHENATE` for a **soft hyphen**, which is dropped.
    """
    if not previous or not following or not following[:1].islower():
        return SPACE
    if len(previous) == 1 and previous.isalpha():
        return TIGHT
    if not previous.endswith("-"):
        return SPACE
    tail = _LAST_WORD.search(previous[:-1])
    head = _FIRST_WORD.search(following)
    if tail and head and _is_a_word(tail.group() + head.group()):
        return DEHYPHENATE
    return TIGHT


_TRAILING_HYPHEN = re.compile(r"-(?=(?:</[a-z]+>)*\Z)")
"""The soft hyphen at the very end of a rendered line, past any closing tags.

Applied to rendered HTML rather than to `Cell.text`, because a corrected or
disputed cell renders wrapped in a `<span>` and the hyphen is then inside it.
"""


def _lines(block: Block, document: Document, lane: _Lane | None = None,
           ink: tuple[int, int, int] | None = None) -> str:
    """The block's lines (`_line_markup`); on a page the parser read, held
    to as many lines as the page prints — spec 0028, §11: `data-lines`,
    which `FIT_JS` sets the type to."""
    markup = _line_markup(block, document, lane, ink)
    printed = [line for line in block.lines if line.display != "cap"]
    if _SLOTS.get() is None or not printed or not all(
            _one_line(line, block, _page(document)) for line in printed):
        return markup
    return f'<span data-lines="{len(printed)}">{markup}</span>'


ONE_LINE = 1.6
"""How many of its size an entry's box stands at most, to be one printed
line (`_one_line`). Over the 231 dev pages' 5,664 placed entries, a line's
box stands 0.7 to 1.3 of its size, few stand 1.4 to 1.5, fewest 1.6, and
from 1.7 the entries the parser gave two or more lines as one: c0545's
headline 1.8, c0409's three-line title 2.8."""


def _one_line(line: Cell, block: Block, page: _Page) -> bool:
    """Whether an entry is one printed line, so its block can be held to
    the count (`_lines`). Not where the parser gave it no box — a paragraph
    as one entry, c0522's conditions — nor where its box stands more than
    `ONE_LINE` of its size: how many lines it is printed in is not known."""
    if line.bbox is None:
        return False
    size = (line.look.size if line.look is not None and line.look.size else _drawn_size(block))
    return (line.bbox.bottom - line.bbox.top) * page.y <= ONE_LINE * size * page.body


def _line_markup(block: Block, document: Document, lane: _Lane | None = None,
                 ink: tuple[int, int, int] | None = None) -> str:
    """The block's lines, reflowed unless its kind keeps them.

    **Reflowing must not delete the per-line Cells** — they are what a
    Correction anchors to and what makes each reading a ground-truth label, so
    this joins `block.lines` for display only and leaves the IR alone. The IR
    embedded in the rendered file still carries one Cell per printed line.

    **Given its lane, a line the page breaks stays broken** — spec 0012, G6,
    `_broken` — and a line it sets flush right on its own is drawn so.
    """
    hanging = bool(_hanging(block, _page(document)))
    rendered = [_cell(line, document, hang=hanging and index == 0)
                for index, line in enumerate(block.lines)]
    # Spec 0013 step 3c: a line set `TWO_SIZES` from its block's size is
    # not noise in the measure but a size of its own — `pricing_0017`'s
    # `£0` beside its `/ month`.
    drawn = _drawn_size(block)
    for index, line in enumerate(block.lines):
        look = line.look
        if (block.kind != "heading" and look is not None and look.size
                and not look.sizes and line.display != "cap"
                and max(look.size / drawn, drawn / look.size) >= TWO_SIZES):
            size = look.size
            rendered[index] = f'<span style="font-size:{_calc(size)}">{rendered[index]}</span>'
    if block.kind in KEEPS_ITS_LINES or len(rendered) < 2:
        if len(rendered) > 1:
            _own_inks(block, rendered, ink)
        return "<br>".join(rendered)
    breaks, right = (_broken(block, lane, _page(document)) if lane is not None
                     else (set(), set()))
    apart = _displayed(block, rendered)
    # A drop cap runs into the line after it: `CAP_CSS` floats it.
    capped = {index + 1 for index, line in enumerate(block.lines) if line.display == "cap"}
    breaks, right = set(breaks) - apart - capped, set(right) - apart
    for index in right:
        rendered[index] = f'<span style="display:block;text-align:right">{rendered[index]}</span>'

    out = [rendered[0]]
    for index, (previous, cell, piece) in enumerate(
            zip(block.lines, block.lines[1:], rendered[1:]), start=1):
        how = _how_to_join(previous.text.rstrip(), cell.text.lstrip())
        if index in right or index - 1 in right or index in apart or index - 1 in apart:
            out.append(piece)
        elif index in breaks:
            out.append("<br>" + piece)
        elif how == DEHYPHENATE:
            out[-1] = _TRAILING_HYPHEN.sub("", out[-1])
            out.append(piece)
        elif how == TIGHT:
            out.append(piece)
        else:
            out.append(" " + piece)
    return _SEAM.sub("", "".join(out))


DISPLAY = "display:flex;align-items:baseline;margin:.5em 0"
"""A display line's own line: apart above and below, its number on it —
spec 0019, B3. `paper_0018` sets its equation 8px apart in 13px type."""


def _displayed(block: Block, rendered: list[str]) -> set[int]:
    """A display line drawn on a line of its own, centred in the room its
    number leaves, the number flush right — spec 0019, B3 — in place in
    `rendered`. Returns the indexes, the line's and its number's, that
    neither join the lines beside them nor break apart from them: the
    flex line is a line of its own. The number is not drawn `<span>`
    bare, which `_SEAM` would join to the line before it."""
    apart: set[int] = set()
    for index, line in enumerate(block.lines):
        if line.display != "line":
            continue
        inner = f'<span style="flex:1;text-align:center">{rendered[index]}</span>'
        following = index + 1
        if following < len(block.lines) and block.lines[following].display == "number":
            inner += f'<span style="flex:none">{rendered[following]}</span>'
            rendered[following] = ""
            apart.add(following)
        rendered[index] = f'<span style="{DISPLAY}">{inner}</span>'
        apart.add(index)
    return apart


_SEAM = re.compile(r"</([a-z]+)><\1>")
"""Two adjacent elements of the same kind, left by a tight join.

**A rendering seam the picture cannot show you and the scorer can.** When a
word is cut across two marked lines — `...council con-` and `firmed on
Tuesday`, both marked `strong` — joining the rendered strings gives
`<strong>...con</strong><strong>firmed...</strong>`. The page reads
`confirmed` correctly, and `project()` still sees **two text nodes**, so T1
scores `con` and `firmed` and reports a word that is plainly printed as
missing.

Closing the seam merges them into one element and one text node. It can only
fire where two runs of one kind are directly adjacent with nothing between,
which a space join never produces — `</strong> <strong>` does not match.
"""


def _cell(cell: Cell, document: Document, extra: str = "", hang: bool = False) -> str:
    """One value (`_drawn_cell`), marked where a shape of the layer is
    placed by it (`_marked`)."""
    return _anchored(id(cell), _drawn_cell(cell, document, extra, hang))


def _drawn_cell(cell: Cell, document: Document, extra: str = "", hang: bool = False) -> str:
    """Render one value, applying any Correction anchored to its pixels.

    A Correction wins over every Engine reading; the readings it displaced stay
    in the embedded IR, which is what makes each one a ground-truth label.

    A Disputed Cell is drawn as the page prints it — the reading drawn, on
    its chip — and its rival readings are kept in its title and `data-alt`,
    never drawn: spec 0019, D2. A tinted ground and an underline no page
    prints flagged five pages' lines, and on `cv_0013`'s dark sidebar the
    ground made the email unreadable.
    """
    correction = (
        document.correction_for(cell.bbox) if cell.bbox is not None else None
    )
    if correction is not None:
        was = html.escape(correction.replaced or cell.text)
        return (
            f'<span class="corrected" title="read as: {was}">'
            f"{html.escape(correction.text)}</span>"
        )

    if cell.state is CellState.DISPUTED and len(cell.readings) > 1:
        alt = " / ".join(r.text for r in cell.readings[1:])
        return (
            f'<span class="disputed" data-alt="{html.escape(alt)}" '
            f'title="also read as: {html.escape(alt)}">'
            f"{_chip(cell, _runs(cell), document, extra)}</span>"
        )
    if cell.tabs and cell.bbox is not None:
        return _chip(cell, _tabbed(cell, document, hang), document, extra)
    return _chip(cell, _runs(cell), document, extra)


def _tabbed(cell: Cell, document: Document, hang: bool = False) -> str:
    """A line set in columns as the page sets it — spec 0034: each part
    but the last as wide as from where the page starts it to where it
    starts the next (`Cell.tabs`), so the next starts where the page starts
    it; where a part is drawn longer than printed, the next follows it,
    never over it. A part keeps its marks and its sizes.

    A line alone is a row (`inline-flex`, the line's width): where the
    parts are drawn wider than the line, the steps narrow, never the last
    part, and the line does not wrap — c0029's `Name` and its value,
    c0511's `9 min`.
    A hanging number (`hang`, `_hanging`) stands inline before its text,
    which wraps under the text, not under the number."""
    assert cell.tabs is not None and cell.bbox is not None
    page = _page(document)
    starts = [0] + [at for at, _ in cell.tabs]
    xs = [cell.bbox.left] + [x for _, x in cell.tabs]
    sizes = cell.look.sizes if cell.look is not None and cell.look.sizes else ()
    bounds = sorted(set(starts) | {at for at, _ in sizes})

    def size_at(offset: int) -> float:
        return next((size for at, size in reversed(sizes) if at <= offset), 1.0)

    parts: list[list[str]] = [[] for _ in starts]
    for bound, (size, segment) in zip(bounds, _cut(cell.runs, tuple(
            (bound, size_at(bound)) for bound in bounds))):
        if not segment:
            continue
        inner = _marked(segment)
        if sizes:
            inner = f'<span style="font-size:{_calc(size)}">{inner}</span>'
        parts[max(k for k, start in enumerate(starts) if start <= bound)].append(inner)
    out = []
    for k, part in enumerate(parts):
        inner = "".join(part)
        step = _px((xs[k + 1] - xs[k]) * page.x) if k + 1 < len(parts) else ""
        if hang and step:
            # Its own first line is not indented: `text-indent` is
            # inherited, and the hanging paragraph's would move the number
            # out by its width again. Drawn longer than printed, it keeps
            # a space before the next (`TAB_SPACE`).
            inner = (f'<span style="display:inline-block;text-indent:0;box-sizing:border-box;'
                     f'padding-right:{TAB_SPACE};min-width:{step}">{inner}</span>')
        elif not hang:
            inner = (f'<span style="flex:0 1 {step};box-sizing:border-box;'
                     f'padding-right:{TAB_SPACE}">{inner}</span>' if step
                     else f'<span style="flex:1 0 auto">{inner}</span>')
        out.append(inner)
    if hang:
        return "".join(out)
    return f'<span style="display:inline-flex;width:100%;text-indent:0">{"".join(out)}</span>'



TAB_SPACE = ".3em"
"""The least room between a part of a line set in columns and the next
(`_tabbed`), about a word space: the part's box is at least as wide as the
page's step, room included, so where it fits it ends where the page starts
the next part."""


def _hanging(block: Block, page: _Page) -> str:
    """A paragraph whose first line steps across a gap to where its next
    lines start, set with a hanging indent — spec 0034: c0281's `1.` before
    `Main roof.`, the rest of the item under `Main roof.`; `locate._tabs`
    marks such a first line only."""
    first = block.lines[0] if block.lines else None
    if (block.kind in KEEPS_ITS_LINES or len(block.lines) < 2 or first is None
            or not first.tabs or first.bbox is None):
        return ""
    into = (first.tabs[0][1] - first.bbox.left) * page.x
    return f"padding-left:{_px(into)};text-indent:-{_px(into)}"


def _chip(cell: Cell, inner: str, document: Document, extra: str = "") -> str:
    """The chip a Cell is printed on, when the page prints it on one — a
    badge, a pill, a code tag: spec 0011, step 4b. Its fill, its ink, and
    the padding and corner the page gives it, round the Cell's words.
    `extra` is where it stands on a line it shares — `_on_its_line`."""
    look = cell.look
    if look is None or look.fill is None or look.chip is None or cell.bbox is None:
        return inner
    page, chip, box = _page(document), look.chip, cell.bbox
    across = ((box.left - chip.left) + (chip.right - box.right)) / 2 * page.x
    down = ((box.top - chip.top) + (chip.bottom - box.bottom)) / 2 * page.y
    corner = (look.radius or 0.0) * (chip.bottom - chip.top) * page.y
    parts = ([] if _layer_fill(chip, look.fill) else [f"background:{_rgb(look.fill)}"]) \
        + [f"padding:{_px(down)} {_px(across)}", f"border-radius:{_px(corner)}"]
    if look.color is not None:
        parts.append(f"color:{_rgb(look.color)}")
    if extra:
        parts.append(extra)
    return f'<span class="chip" style="{";".join(parts)}">{inner}</span>'



TAG_FOR_RUN = {
    "link": "a", "code": "code", "strong": "strong", "em": "em", "mark": "mark",
    "sup": "sup",
}
"""Which element carries each Run kind.

These are `projection.INLINE_BY_TAG`'s own tags, so a Run rendered here is read
back as the same kind the source is read as. T6 compares the two projections
run for run, and a kind that only one side can express would score as a loss
however the page actually looks.
"""


SUP = "font-size:0.7em;line-height:0"
"""A raised mark's size, and no height of its own, so its line keeps the
spacing of every other: `paper_0018` and `report_0011` set theirs at
0.68em and 10px on 13px — spec 0019, B2."""


def _runs(cell: Cell) -> str:
    """One Cell's text, with its marked spans wrapped in their elements.

    An unmarked Cell renders exactly as it did before Runs existed: `Cell.runs`
    returns a single `text` Run and this emits the escaped string and nothing
    else.

    The `<a>` carries no `href`. The output is a picture of a document, not a
    working hypertext — a link's *destination* was never read off the page and
    inventing one would put a guess in the output. What is being recorded is
    that the span is set apart as a link, which is what T6 asks.
    """
    runs = cell.runs
    sizes = cell.look.sizes if cell.look is not None else None
    if sizes:
        return "".join(f'<span style="font-size:{_calc(size)}">{_marked(part)}</span>'
                       for size, part in _cut(runs, sizes) if part)
    return _marked(runs)


def _marked(runs: list[Run]) -> str:
    if len(runs) == 1 and runs[0].kind == "text":
        return html.escape(runs[0].text)
    out = []
    for run in runs:
        # A superscript character is a raised glyph already, and inside
        # `<sup>` it would be raised twice: drawn as the page prints it, its
        # plain form raised — the one character to a reader and to the
        # scorer, which folds `¹` to `1` (spec 0019, B2).
        text = html.escape(unicodedata.normalize("NFKC", run.text)
                           if run.kind == "sup" else run.text)
        tag = TAG_FOR_RUN.get(run.kind)
        # Its size and line inline, not in the stylesheet, so a page with no
        # mark renders byte for byte as it did.
        opened = f'<{tag} style="{SUP}">' if run.kind == "sup" else f"<{tag}>"
        out.append(f"{opened}{text}</{tag}>" if tag else text)
    return "".join(out)


def _calc(size: float) -> str:
    return f"calc({size:.2f} * var(--body, 1em))"


def _cut(runs: list[Run], sizes: tuple[tuple[int, float], ...]
         ) -> list[tuple[float, list[Run]]]:
    """A Cell's Runs cut where its line changes size (`Look.sizes`), each
    part with its size — spec 0013, step 3c. Cutting only splits Runs, so
    the parts still spell the Cell's text."""
    starts = [at for at, _ in sizes] + [sum(len(run.text) for run in runs)]
    out: list[tuple[float, list[Run]]] = []
    for (start, size), end in zip(sizes, starts[1:]):
        part: list[Run] = []
        offset = 0
        for run in runs:
            low, high = max(start, offset), min(end, offset + len(run.text))
            if low < high:
                part.append(Run(text=run.text[low - offset:high - offset], kind=run.kind))
            offset += len(run.text)
        out.append((size, part))
    return out


def _bbox_attr(zone: Zone) -> str:
    if zone.bbox is None:
        return ""
    b = zone.bbox
    return f' data-bbox="{b.left:.4f},{b.top:.4f},{b.right:.4f},{b.bottom:.4f}"'


def _embedded_ir(document: Document) -> str:
    """Embed the IR as JSON.

    `</` is escaped so a document containing the literal text `</script>` cannot
    terminate the block and break the page.
    """
    payload = json.dumps(document.to_data(), default=_encode, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")
    return f'<script type="application/json" id="doc-ir">{payload}</script>'


def _encode(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    raise TypeError(f"not JSON-serialisable: {type(value).__name__}")
