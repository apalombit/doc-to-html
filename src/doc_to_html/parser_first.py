"""Arm D2: GLM-OCR's whole pipeline reads the page; we measure its looks and draw it.

Spec 0023. One page goes:

    picture -> GLM-OCR (its layout model, then its reader; a subprocess in
               its own venv, `tools/glmocr_parse.py`) -> its regions
            -> `adapter.document_of` -> Zones, Blocks, Cells, Rows
            -> `measure`: today's style record, furniture, chrome, type
               sizes, placement and looks, measured off the picture
            -> `render.render`

**Where the line is** (the spec's table): the parser decides what the page
says and how it is grouped; this measures how it looks and draws it. So
none of today's reading passes runs here (detector, classify, extract,
locate's unclaimed lines, spans, raised, display, drop caps, separators,
the third reading), and neither does `rectify`'s straightening: the parser
reads the picture as it is, and `flat` gives the measuring passes the same
picture, unwarped. Today's pipeline is untouched; nothing here is called by
a Conversion.

The parser's regions are recorded beside each page's render, so the
adapter and the looks are re-run over them with no model (`tools/d2.py`).
"""

from __future__ import annotations

import json
import re
import subprocess
import time
from collections import Counter
from dataclasses import replace
from statistics import median
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from . import checkboxes, furniture, linebreaks, locate, looks, rhythm
from . import style as style_module
from .adapter import FIGURES, document_of, laid_out, line_height, plain, regions_of
from .adapter import Region as Parsed
from .ir import BBox, Cell, Document, Flow, Kind, Look, Region, RowRole, Zone
from .orchestrator import body_px
from .preprocess import (MIN_ROW_GAP, Rectified, _cv2, caption_band, content_ink,
                         crop_origin, equalise, figure_pixels, ground_is_dark,
                         header_band, ink_bands, resize_long_edge, sha256_of,
                         zone_pixels, TARGET_LONG_EDGE)
from .ir import Source
from .render import COLOUR_APART, SIZE_STEP, render
from .skeleton import Part, skeleton
from .structure import _independent, _marked, _strips, separators, structure
from .style import CONTAINED

REPO = Path(__file__).resolve().parent.parent.parent

MODEL = "glm-ocr:latest"
"""The reader, as Ollama serves it. Its dumps are under `dump/glm-ocr_latest/`."""

CONFIG = REPO / "parser" / "glmocr.yaml"
PARSER_PYTHON = Path.home() / ".venvs" / "glmocr" / "bin" / "python"
"""The parser's own Python: `glmocr[selfhosted]` at `0288f96`, kept out of
this project's environment (spec 0023: it needs PyMuPDF, AGPL-3.0)."""

PARSE = REPO / "tools" / "glmocr_parse.py"
READ = REPO / "tools" / "glmocr_read.py"


def flat(path: Path) -> Rectified:
    """The picture as the parser reads it, for the measuring passes:
    `preprocess.rectify` without its warp and its deskew, so a box on the
    parser's picture is a box on this one. A dark page is still turned over,
    and the equalised and the plain picture are both kept."""
    cv2 = _cv2()
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    height, width = image.shape[:2]
    inverted = ground_is_dark(image)
    if inverted:
        image = 255 - image
    rectified = resize_long_edge(equalise(image), TARGET_LONG_EDGE)
    plain = resize_long_edge(image, TARGET_LONG_EDGE)
    return Rectified(image=rectified, plain=plain, warped=False, inverted=inverted,
                     source=Source(path=str(path), sha256=sha256_of(path), width=width,
                                   height=height, rectified_width=rectified.shape[1],
                                   rectified_height=rectified.shape[0]))


def containers(rectified: Rectified) -> list[BBox]:
    """Every box the page draws round content: its frames, its solid fills,
    and the rectangles `style.rectangles` finds. A hatched fill is a
    picture's texture, not a container."""
    plain = rectified.plain if rectified.plain is not None else rectified.image
    drawn = furniture.find(plain, inverted=rectified.inverted, read=rectified.image)
    boxes = [item.bbox for item in drawn
             if item.kind == "frame" or (item.kind == "fill" and item.style != "hatched")]
    measured = style_module.measure(plain, inverted=rectified.inverted, read=rectified.image,
                                    without=furniture.mask(drawn, plain.shape))
    boxes += style_module.rectangles(plain, ground=measured.page_bg, inverted=rectified.inverted)
    return boxes


CUT = 0.02
"""How far past a lane's split a Zone may reach, as a share of the page's
width, before the split is said to cut it."""


def uncut(region: Region, zones: Sequence[Zone]) -> Region:
    """A region of lanes that cuts through one of the parser's blocks is
    drawn as one flow. `structure` reads lanes off the page's gutters, and
    the parser decides what is one block: pricing's three cards, one picture
    region to the parser, were drawn in one lane of the grid their gutters
    made, at a third of their width."""
    if region.flow is Flow.SINGLE or not region.splits:
        return region
    for zone in zones:
        box = zone.bbox
        if box is None or not region.holds(box):
            continue
        if any(box.left + CUT < split < box.right - CUT for split in region.splits):
            return Region(top=region.top, bottom=region.bottom)
    return region


def parted(region: Region, zones: Sequence[Zone],
           containers: Sequence[BBox] = ()) -> list[Region]:
    """A one-flow region cut into its stretches, each stretch a gutter
    parts into lanes that do not line up drawn as a `columns` region —
    spec 0024, B. `structure` finds lanes at a drawn divider only; the
    detector read a column as one block, the parser reads one block a
    paragraph, so a column of the parser's Zones banded with the tall
    Zone beside it and its second Zone was drawn under it: c0011's
    questions under the travel diary.

    A stretch is a run of Zones down the page, each starting above where
    one before it ends; a gutter is an x none of its Zones reaches
    across; it parts lanes when a Zone on one side stands beside two
    stacked on the other (`structure._independent`), so two rows of
    pairs that line up stay rows. **The split is where the lane's own
    blocks begin**, not the gutter's middle: a lane is drawn from its
    left edge, and invoice_0002's logo, set far right of the title,
    stood at the left of a lane painted with its black. No constant.

    **A Zone inside a drawn container is the container**, as in
    `structure._columns`, and so is one inside a fill or frame the
    page draws (`furniture`): c0112's header is one filled strip, and a
    gutter between its fields parted it into lanes, each painted with
    the strip's padding. c0011's two parts are two frames, and the
    gutter between them stands."""
    if region.flow is not Flow.SINGLE:
        return [region]
    boxes = sorted((zone.bbox for zone in zones
                    if zone.bbox is not None and region.holds(zone.bbox)),
                   key=lambda box: box.top)
    stretches: list[list[BBox]] = []
    for box in boxes:
        if stretches and box.top < max(b.bottom for b in stretches[-1]):
            stretches[-1].append(box)
        else:
            stretches.append([box])
    found: list[Region] = []
    for stretch in stretches:
        splits: list[float] = []
        held = [c for c in containers
                if any(box.overlap_ratio(c) >= CONTAINED for box in stretch)]
        blocks = [box for box in stretch
                  if not any(box.overlap_ratio(c) >= CONTAINED for c in held)] + held
        spans = sorted((box.left, box.right) for box in blocks)
        reach = spans[0][1]
        for left, right in spans[1:]:
            if left > reach:
                x = left
                one = [box for box in stretch if box.right < x]
                other = [box for box in stretch if box.left >= x]
                if _independent(one, other) or _independent(other, one):
                    splits.append(x)
            reach = max(reach, right)
        if splits:
            found.append(Region(top=min(box.top for box in stretch),
                                bottom=max(box.bottom for box in stretch),
                                flow=Flow.COLUMNS, splits=tuple(splits)))
    if not found:
        return [region]
    out: list[Region] = []
    cursor = region.top
    for lanes in found:
        if lanes.top > cursor:
            out.append(Region(top=cursor, bottom=lanes.top))
        out.append(lanes)
        cursor = lanes.bottom
    if cursor < region.bottom:
        out.append(Region(top=cursor, bottom=region.bottom))
    return out


def outlined(image: Any, box: BBox) -> bool:
    """Whether the page draws a line round a box: at `style.BORDER_EDGES` of
    its edges, over `style.BORDER_RUN` of each, a pixel within a few of the
    edge that is neither the box's own fill nor the ground outside it —
    spec 0028. A fill with no line round it is painted, never outlined
    (`Zone.outlined`): c0093's black LR-24 box, its Zone's own box once a
    box inside a box was kept, was drawn with the house's grey border
    round it."""
    pixels = np.asarray(image, dtype=np.int64)
    if pixels.ndim != 3:
        return True
    height, width = pixels.shape[:2]
    left, right = round(box.left * width), round(box.right * width)
    top, bottom = round(box.top * height), round(box.bottom * height)
    reach = 2 * style_module.EDGE_DEPTH
    if right - left < 4 * reach or bottom - top < 4 * reach:
        return True
    fill = np.median(pixels[top + reach:bottom - reach, left + reach:right - reach]
                     .reshape(-1, 3), axis=0)
    out = [pixels[max(0, top - 3 * reach):max(0, top - reach), left:right],
           pixels[bottom + reach:bottom + 3 * reach, left:right],
           pixels[top:bottom, max(0, left - 3 * reach):max(0, left - reach)],
           pixels[top:bottom, right + reach:right + 3 * reach]]
    rings = [o.reshape(-1, 3) for o in out if o.size]
    if not rings:
        return True
    ground = np.median(np.concatenate(rings), axis=0)
    edges = [pixels[max(0, top - reach):top + reach, left:right],
             pixels[max(0, bottom - reach):bottom + reach, left:right],
             pixels[top:bottom, max(0, left - reach):left + reach].transpose(1, 0, 2),
             pixels[top:bottom, max(0, right - reach):right + reach].transpose(1, 0, 2)]
    drawn = 0
    for edge in edges:
        if not edge.size:
            continue
        apart = np.minimum(np.abs(edge - fill).sum(axis=2), np.abs(edge - ground).sum(axis=2))
        if (apart.max(axis=0) > style_module.SAME_COLOUR).mean() >= style_module.BORDER_RUN:
            drawn += 1
    return drawn >= style_module.BORDER_EDGES


def measure(document: Document, rectified: Rectified,
            frames: Sequence[Sequence[BBox]] = ()) -> None:
    """Today's measuring passes over the adapter's IR, in a Conversion's
    order, on the flat picture: the furniture, the palette and the ink;
    each Zone's chrome; the type's sizes; the regions and the rules
    between them; where each Cell sits (`locate.locate`, tesseract as a
    locator only, its words never printed), and a reader's line cut where
    the page breaks it (`linebreaks`); which Zone holds each rule;
    how the lines sit; how each entry is printed; each figure's
    pixels; and the tick boxes the reader does not read (`checkboxes`).
    `frames`, for a page laid out from its skeleton, is the drawn boxes
    round each Zone, outermost first (spec 0025, spec 0028): the innermost
    its frame, the rest `Zone.within`."""
    plain = rectified.plain if rectified.plain is not None else rectified.image
    document.page_px = rectified.source.width
    # Spec 0035: every measure reads today's records, which it was set on;
    # the page keeps the fills the finder finds for a parsed page
    # (`furniture.find(parsed=True)`), once measured, so a shape drawn as
    # the page draws it moves no line of type.
    today = furniture.find(plain, inverted=rectified.inverted, read=rectified.image)
    # Spec 0035, step 2: a paper on a desk is a fill, drawn by the layer,
    # and neither its desk nor it is a fill's ground.
    sheet = furniture.paper(plain, inverted=rectified.inverted, read=rectified.image)
    fills = [item for item in furniture.find(
        plain, inverted=rectified.inverted, read=rectified.image, parsed=True,
        grounds=() if sheet is None else (sheet[1], sheet[0].color))
        if item.kind == "fill"]
    document.paper = None if sheet is None else sheet[0]
    document.furniture = today
    document.style = style_module.measure(plain, inverted=rectified.inverted, read=rectified.image,
                                          without=furniture.mask(today, plain.shape))
    boxes = [z.bbox for z in document.zones if z.bbox is not None]
    drawn = style_module.rectangles(plain, ground=document.style.page_bg,
                                    inverted=rectified.inverted)
    containers = (list(drawn) + _strips(_marked(plain, document.style.page_bg,
                                                rectified.inverted), boxes)
                  + [item.bbox for item in today if item.kind in ("fill", "frame")])
    # A page laid out from its skeleton keeps the stretches it read there
    # (spec 0025, step 3); a page kept flat reads them as before.
    if not document.regions:
        document.regions = [lanes for region in structure(
            plain, boxes, ground=document.style.page_bg, inverted=rectified.inverted,
            furniture=today)
            for lanes in parted(uncut(region, document.zones), document.zones, containers)]
    own = style_module.boxes_for([z.bbox for z in document.zones], drawn)
    framed = rhythm.frames(document.zones, drawn, document.regions)
    # A page laid out from its skeleton takes each Zone's frame from its
    # drawn boxes (`adapter._Laid.frames`), the innermost; a box round one
    # Zone is its own; the boxes round its frame are `Zone.within`.
    for index, chain in enumerate(frames):
        if chain:
            framed[index] = chain[-1]
            document.zones[index].within = list(chain[:-1])
            if sum(1 for other in frames if chain[-1] in other) == 1:
                own[index] = chain[-1]
                if not outlined(plain, chain[-1]):
                    document.zones[index].outlined = False
    ink = furniture.grounded(rectified.image, plain, today,
                             inverted=rectified.inverted,
                             held=[z.bbox for z in document.zones if z.bbox is not None])
    for index, zone in enumerate(document.zones):
        zone.frame = framed[index]
        if zone.bbox is None:
            continue
        read = zone_pixels(ink, zone)
        band = caption_band(read)
        names_a_header = (zone.kind is Kind.TABLE and bool(zone.rows)
                          and zone.rows[0].role is RowRole.HEADER)
        found = style_module.chrome(
            zone_pixels(plain, zone), ground=document.style.page_bg,
            inverted=rectified.inverted,
            title_rows=band.bottom if band is not None and zone.title else 0,
            header_rows=(header_band(read, titled=bool(zone.title))
                         if names_a_header else None),
            bordered=own[index] is not None)
        zone.fill, zone.title_fill, zone.header_fill, zone.boxed = (
            found.fill, found.title_fill, found.header_fill, found.bordered)
        zone.pixels = figure_pixels(rectified, zone) if zone.kind is Kind.FIGURE else None
    type_ = without_pictures(plain, document.zones)
    sizes = style_module.heading_sizes(type_, document.zones)
    for zone, size in zip(document.zones, sizes):
        for position, block in enumerate(zone.blocks):
            block.size = size if position == 0 else None
    document.style.body_px = body_px(type_, document.zones, rectified.source.width)
    for zone, title in zip(document.zones, style_module.title_sizes(type_, document.zones)):
        zone.title_size = title
    document.separators = separators(plain, document.zones, ground=document.style.page_bg,
                                     inverted=rectified.inverted)
    locate.locate(type_, document, parts=True)
    own_lines(type_, document)
    cuts = linebreaks.restore(type_, document)
    furniture.place(document.furniture, document.zones)
    rhythm.read(type_, document)
    looks.read(type_, document, photographed=False, inverted=rectified.inverted)
    title_roles(document)
    title_lines(type_, document)
    table_sizes(document)
    checkboxes.restore(type_, document)
    linebreaks.apart(document, cuts)
    document.furniture = sorted([item for item in today if item.kind != "fill"] + fills,
                                key=lambda f: (round(f.bbox.top, 4), f.bbox.left))


EDGE = 2
"""Pixels a picture's box is widened by before it is painted out
(`without_pictures`): the parser's box sits on the picture to within a
pixel or two, and the sliver it leaves is a column of ink."""


def without_pictures(image: Any, zones: Sequence[Zone]) -> Any:
    """The page with every picture painted in the ground round it, for
    measuring type — spec 0028. Each Zone is measured on its crop, and a
    crop is padded (`preprocess.PAD_X`, `PAD_Y`) so the last glyph is
    whole; beside a picture the pad takes in the picture's edge, and every
    measure of the Zone's type reads it as ink. c0378's fourth card: its
    picture's slope, 17 columns of the crop, ran down beside the text and
    joined its four lines into one band, so the title measured 0.89 where
    its three peers measured 1.11 to 1.20; on the first card the same edge
    stood left of the text and the text was read as centred. 50 dev pages
    have a text Zone whose crop takes in a picture.

    A picture's box is painted, widened by `EDGE`, in the median colour of
    the ring just outside it, the ground it stands on (a card's fill, not
    the page's); every other Zone's own box is then put back as it was, so
    no type is lost where a picture's box runs over a Zone's. Separators
    and each Zone's chrome are measured on the page as it is: a rule
    beside a picture, and a picture's own frame, are not type."""
    pictures = [z.bbox for z in zones if z.kind is Kind.FIGURE and z.bbox is not None]
    if not pictures:
        return image
    height, width = image.shape[:2]
    out = image.copy()

    def pixels(box: BBox, grow: int) -> tuple[int, int, int, int]:
        return (max(0, int(box.left * width) - grow), max(0, int(box.top * height) - grow),
                min(width, int(np.ceil(box.right * width)) + grow),
                min(height, int(np.ceil(box.bottom * height)) + grow))

    for box in pictures:
        left, top, right, bottom = pixels(box, EDGE)
        outer = pixels(box, EDGE + 2)
        ring = np.ones((outer[3] - outer[1], outer[2] - outer[0]), dtype=bool)
        ring[top - outer[1]:bottom - outer[1], left - outer[0]:right - outer[0]] = False
        around = image[outer[1]:outer[3], outer[0]:outer[2]][ring]
        if not len(around):
            continue
        out[top:bottom, left:right] = np.median(around, axis=0).astype(image.dtype)
    for zone in zones:
        if zone.kind is Kind.FIGURE or zone.bbox is None:
            continue
        left, top, right, bottom = pixels(zone.bbox, 0)
        out[top:bottom, left:right] = image[top:bottom, left:right]
    return out


def own_lines(image: Any, document: Document) -> int:
    """A Cell's box keeps only the printed lines its Zone holds — spec
    0027, cause 6. `locate` reads each Zone on its crop, padded by
    `PAD_Y`, and a crop cut from a Zone that stands just under another
    takes in the foot of that Zone's line. The line's box then holds two
    printed lines, and `looks._glyph` sizes it by their median: c0424's
    `1 120 × 980 × 420 mm`, under its label `HAUTEUR × LARGEUR ×
    PROFONDEUR`, measured 0.81 and was drawn small.

    A printed line here is a run of inked rows in the Zone's type
    (`style.type_mask`), parted at `MIN_ROW_GAP` blank rows as the page
    parts its lines, so an accent stays on its letter. One lying wholly
    outside the Zone's box is dropped from the Cell's box, and the box
    is the ink that is left; a line crossing the Zone's edge stays, and
    a box with no line inside its Zone is left as it is. Returns how
    many boxes it cut."""
    height, width = image.shape[:2]
    cut = 0
    for zone in document.zones:
        own = zone.bbox
        if own is None:
            continue
        reaching = [cell for cell, _ in locate.cells_of(zone)
                    if cell.bbox is not None and (cell.bbox.top < own.top
                                                  or cell.bbox.bottom > own.bottom)]
        if not reaching:
            continue
        mask = np.asarray(style_module.type_mask(image, zone)) > 0
        x0, y0 = crop_origin(image, own)
        for cell in reaching:
            box = cell.bbox
            assert box is not None
            top = max(0, int(box.top * height) - y0)
            bottom = min(mask.shape[0], int(np.ceil(box.bottom * height)) - y0)
            left = max(0, int(box.left * width) - x0)
            right = min(mask.shape[1], int(np.ceil(box.right * width)) - x0)
            if bottom <= top or right <= left:
                continue
            patch = mask[top:bottom, left:right]
            lines = ink_bands(patch.sum(axis=1), MIN_ROW_GAP, 1)
            kept = [(first, last) for first, last in lines
                    if (y0 + top + last + 1) / height > own.top
                    and (y0 + top + first) / height < own.bottom]
            if not kept or len(kept) == len(lines):
                continue
            first, last = kept[0][0], kept[-1][1]
            columns = np.where(patch[first:last + 1].any(axis=0))[0]
            cell.bbox = BBox((x0 + left + columns.min()) / width,
                             (y0 + top + first) / height,
                             (x0 + left + columns.max() + 1) / width,
                             (y0 + top + last + 1) / height)
            cut += 1
    return cut


ONE_LINE = 1.9
"""How tall a Title's band of ink may stand, in its glyphs' heights, and
still be one line (`title_lines`). Over the dev pages' 580 Title bands,
the one-line bands measure 1.0 to 1.75, and nothing measures 1.8 to 2.1;
above that are two lines set touching (c0511's `An Evening of Sibelius &`
over `Elgar`) and a Title in a drawn bar, which reads its bar."""


def title_lines(image: Any, document: Document) -> None:
    """Each Title's printed lines, counted from its ink — spec 0030,
    step 3: the type lines of the Zone's crop (`style.type_lines`) that end
    above its first placed line (`furnish._entries`). Left `None` where the
    Zone has no placed line, none of its ink stands above it, or a band is
    not surely one line of the Title: taller than `ONE_LINE` (c0511's two
    lines set touching), or running on past the first placed line (c0427's
    `spade` touching the line under it). A count read short would hold the
    Title to too few lines."""
    from .furnish import _entries
    from .preprocess import crop_origin
    tall = image.shape[0]
    for zone in document.zones:
        if not zone.title or zone.bbox is None:
            continue
        placed = _entries(zone)
        if not placed:
            continue
        first = min(box.top for box in placed) * tall - crop_origin(image, zone.bbox)[1]
        top = zone.bbox.top * tall - crop_origin(image, zone.bbox)[1]
        mask = style_module.type_mask(image, zone)
        lines = [line for line in style_module.type_lines(mask)
                 if line[0] < first and line[1] >= top]
        glyphs = [style_module.glyph_height(mask, *line) for line in lines]
        if lines and all(glyph and lower <= first and lower - upper + 1 <= ONE_LINE * glyph
                         for (upper, lower), glyph in zip(lines, glyphs)):
            zone.title_lines = len(lines)


def title_roles(document: Document) -> None:
    """One size per role across a page's Titles — spec 0028. A page sets
    the Titles of one role in one size: its cards' titles, its numbered
    sections' heads. Each is measured on its own line, from its tallest
    glyphs (`style.GLYPH_PERCENTILE`), and which letters a line holds moves
    that by a pixel or two: c0378's four card titles, one size on the
    page, measured 1.11, 1.11, 1.17 and 1.19 and were drawn so.

    Titles of one look — their ink within `COLOUR_APART`, in capitals or
    not alike, on a bar or not alike, and their weight alike where both
    are measured — are one role where their sizes lie within the
    measure's noise, `SIZE_STEP`, of each other: taken from the smallest,
    each group spans less than `SIZE_STEP`, and every Title of a group of
    two or more is drawn at the group's median. A Title further from its
    peers than the noise is set apart by the page and keeps its size:
    c0378's pull quote, 1.33, over cards at 1.11 to 1.19 in the same ink."""
    titled = [z for z in document.zones if z.title and z.title_size is not None]
    looks: list[list[Zone]] = []
    for zone in titled:
        for group in looks:
            if _one_look(group[0], zone):
                group.append(zone)
                break
        else:
            looks.append([zone])
    for group in looks:
        group.sort(key=lambda z: z.title_size or 0.0)
        start = 0
        while start < len(group):
            end = start + 1
            while (end < len(group) and (group[end].title_size or 0.0)
                   - (group[start].title_size or 0.0) < SIZE_STEP):
                end += 1
            peers = group[start:end]
            if len(peers) >= 2:
                size = round(float(median(z.title_size or 0.0 for z in peers)), 2)
                for zone in peers:
                    zone.title_size = size
            start = end


def _one_look(one: Zone, other: Zone) -> bool:
    """Whether two Titles are printed alike but for their size
    (`title_roles`)."""
    if (bool(one.title_caps) != bool(other.title_caps)
            or (one.title_fill is None) != (other.title_fill is None)):
        return False
    if (one.title_bold is not None and other.title_bold is not None
            and one.title_bold != other.title_bold):
        return False
    if one.title_color is None or other.title_color is None:
        return one.title_color is other.title_color
    return sum(abs(a - b) for a, b in zip(one.title_color, other.title_color)) < COLOUR_APART


PEERS = 3
"""How many measured Cells a table's role, or one column of it, holds for
their median to be the size they are drawn at (`table_sizes`)."""


def table_sizes(document: Document) -> None:
    """One size per role in a table — spec 0025, 3e. A table sets its
    header in one size, its rows in one, its totals in one; a column may
    set its own (a price larger than its item). Each Cell of a role is
    drawn at the median of its column's Cells of that role, where at least
    `PEERS` are measured, else at the median of the role's, where at least
    `PEERS` are; a Cell no group reaches keeps its own.

    A Cell's size is measured on its own line at a glyph of 8 to 11 pixels,
    in whole pixels, so one pixel is 0.09 to 0.12 of the body, and a Cell
    off by three or four is not rare: c0198's backordered row in grey
    italic and its total row at 0.50 among rows at 1.00, its `Ship` header
    at 0.62 among headers at 1.00, c0439's `Hexagon size` at 0.62 in a
    column at 1.00. The page prints every one at the body's size.

    **A row printed larger keeps its size** (spec 0026, part two (b)):
    where two Cells of a row or more measure `SIZE_STEP` or more above
    their group's size, the page set them large — c0177's `Totale` and
    `3.295,22 €` at 1.67 among rows at 1.00 — and each keeps its own; the
    row's other Cells keep their group's (c0177's `PAGAMENTO` note, which
    the parser's table puts in the total's row). One Cell above its peers
    is the measure's: c0112's `Type` header at 1.38, c0489's bold `2,382`
    at 1.22, each printed at its row's size. Below, a whole row is the
    measure's too (c0198's)."""
    for zone in document.zones:
        if zone.kind is not Kind.TABLE:
            continue
        own = {id(cell): cell.look.size for row in zone.rows for cell in row.cells
               if cell.look is not None and cell.look.size is not None}
        for role in RowRole:
            cells = [(column, cell) for row in zone.rows if row.role is role
                     for column, cell in enumerate(row.cells) if cell.text.strip()]

            def measured(group: Sequence[tuple[int, Cell]]) -> float | None:
                sizes = [cell.look.size for _, cell in group
                         if cell.look is not None and cell.look.size is not None]
                return round(float(median(sizes)), 2) if len(sizes) >= PEERS else None

            whole = measured(cells)
            for column in {column for column, _ in cells}:
                group = [(at, cell) for at, cell in cells if at == column]
                size = measured(group)
                size = whole if size is None else size
                if size is None:
                    continue
                for _, cell in group:
                    cell.look = (Look(size=size) if cell.look is None
                                 else replace(cell.look, size=size))
        for row in zone.rows:
            larger = [(cell, look) for cell in row.cells
                      if id(cell) in own and (look := cell.look) is not None
                      and look.size is not None and own[id(cell)] >= look.size + SIZE_STEP]
            if len(larger) >= 2:
                for cell, look in larger:
                    cell.look = replace(look, size=own[id(cell)])


def skeleton_of(raw: Sequence[dict[str, Any]], rectified: Rectified,
                drawn: Sequence[BBox]) -> Part:
    """The page's skeleton (spec 0025): the parser's regions cut top-down,
    on the page's content ink, rules removed and fills read against their
    own ground; no cut through a line the page draws (spec 0028)."""
    plain = rectified.plain if rectified.plain is not None else rectified.image
    found = furniture.find(plain, inverted=rectified.inverted, read=rectified.image)
    ink = content_ink(furniture.grounded(rectified.image, plain, found,
                                         inverted=rectified.inverted))
    height, width = ink.shape[:2]
    rules = furniture.runs(plain, [item for item in found if item.kind == "rule"],
                           furniture.glyph(np.asarray(ink) > 0), inverted=rectified.inverted)
    return skeleton(regions_of(raw), drawn, ink, (width, height), rules)


MARK = 2.0
"""The largest picture, in lines either way, a grid may hold and be read as
a table: a tick box (c0008's, a line square) is a mark the reader's table
mode drops and `checkboxes` puts back from the pixels; a signature
(c0012's, nine lines wide) or a barcode (c0024's) is content it drops."""


def readable(blocks: Sequence[int], regions: dict[int, Any], size: tuple[int, int]) -> bool:
    """Whether a grid may be read as a table: it holds no picture larger
    than a mark (`MARK` lines either way, a line the page's own)."""
    width, height = size
    line = line_height(list(regions.values())) * height
    return not any(regions[i].label in FIGURES
                   and max((regions[i].box.right - regions[i].box.left) * width,
                           (regions[i].box.bottom - regions[i].box.top) * height) > MARK * line
                   for i in blocks)


def grids_of(raw: Sequence[dict[str, Any]], rectified: Rectified,
             drawn: Sequence[BBox]) -> list[dict[str, Any]]:
    """The page's grids (spec 0025, 3c): each grid part of its skeleton,
    the parser's indices it holds and the box it is read in, on 0-1000 as
    the parser's own boxes are: its blocks' boxes and the boxes drawn
    round its cells. A grid holding a picture larger than a mark (`MARK`)
    is not read: its fragments stay."""
    regions = {r.index: r for r in regions_of(raw)}
    size = (rectified.source.width, rectified.source.height)
    out = []
    for part in skeleton_of(raw, rectified, drawn).walk():
        if part.kind != "grid" or not readable(part.blocks, regions, size):
            continue
        boxes = [part.box] + [regions[i].box for i in part.blocks]
        box = [min(b.left for b in boxes), min(b.top for b in boxes),
               max(b.right for b in boxes), max(b.bottom for b in boxes)]
        out.append({"blocks": list(part.blocks),
                    "bbox_2d": [max(0, min(1000, round(v * 1000))) for v in box]})
    return out


def read_grids(png: Path, grids: Sequence[dict[str, Any]], *,
               timeout: float | None = None) -> list[dict[str, Any]]:
    """Each grid read once by the reader in its own table mode, its whole
    crop (`tools/glmocr_read.py`, in the parser's own Python): its content
    and seconds added. Its prompt and settings are the parser's own."""
    import tempfile

    if not grids:
        return []
    with tempfile.TemporaryDirectory(prefix="d2-grids-") as scratch:
        asked = Path(scratch) / "requests.json"
        asked.write_text(json.dumps([{"picture": str(png), "bbox_2d": g["bbox_2d"],
                                      "task": "table"} for g in grids]), encoding="utf-8")
        done = subprocess.run([str(PARSER_PYTHON), str(READ), str(CONFIG), str(asked)],
                              capture_output=True, text=True, timeout=timeout, cwd=REPO)
    if done.returncode != 0:
        raise RuntimeError(f"the reader failed (exit {done.returncode}): "
                           f"{done.stderr.strip().splitlines()[-1:] or ''}")
    answers = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    return [dict(grid, content=answer["content"], seconds=answer["seconds"])
            for grid, answer in zip(grids, answers)]


def _rows(content: str) -> int:
    """A table's rows, as the reader wrote them."""
    return len(re.findall(r"<tr[\s>]", content))


def _printed_lines(regions: Sequence[Parsed], line: float) -> int:
    """How many lines a grid's blocks print: their tops in rows, each row's
    within half a line (`line`, a share of the page's height) of its first,
    each row as many lines as its fullest block holds, a table its rows."""
    rows: list[list[Parsed]] = []
    for region in sorted(regions, key=lambda r: r.box.top):
        if rows and region.box.top - rows[-1][0].box.top <= 0.5 * line:
            rows[-1].append(region)
        else:
            rows.append([region])
    return sum(max(_rows(r.content) if r.label == "table" else max(1, len(r.lines))
                   for r in row) for row in rows)


def _words(content: str) -> Counter[str]:
    return Counter(re.findall(r"\w+", plain(re.sub(r"<[^>]+>", " ", content)).lower()))


def with_grids(raw: Sequence[dict[str, Any]], grids: Sequence[dict[str, Any]]
               ) -> list[dict[str, Any]]:
    """The parser's regions with each grid read as a table in their place:
    one `table` region at the first of the grid's places in the reading
    order. A grid the reader did not read as a table, or whose table drops
    a word its text fragments hold, keeps its regions: never a word lost to
    a second reading. A picture's content is not a printed word (c0024's
    barcode reads as an empty code fence).

    **Nor a line the page does not print** (spec 0028): a table of more
    rows than the grid's blocks print lines (`_printed_lines`) has set a
    cell on a line of its own. c0045's fields, two lines of three, read as
    three rows of two, `Profissão` alone under `Médica de família`."""
    out = list(raw)
    regions = {r.index: r for r in regions_of(raw)}
    line = line_height(list(regions.values())) if regions else 0.0
    for grid in grids:
        content = str(grid.get("content", ""))
        if "<table" not in content:
            continue
        taken = set(grid["blocks"])
        held = sum((_words(str(r.get("content") or "")) for r in raw
                    if int(r.get("index", 0)) in taken and r.get("label") not in FIGURES),
                   Counter())
        if held - _words(content):
            continue
        printed = [regions[i] for i in taken if i in regions and regions[i].label not in FIGURES]
        if _rows(content) > _printed_lines(printed, line):
            continue
        out = [r for r in out if int(r.get("index", 0)) not in taken]
        out.append({"index": min(taken), "label": "table", "content": grid["content"],
                    "bbox_2d": grid["bbox_2d"], "polygon": []})
    return out


def from_regions(raw: Sequence[dict[str, Any]], png: Path,
                 grids: Sequence[dict[str, Any]] = ()) -> Document:
    """The parser's regions for one picture, as a measured IR: grouped and
    placed inside the page's skeleton (spec 0025), or as before where the
    whole page was kept flat. `grids` are its grids as the reader read
    them (`read_grids`), each in its fragments' place."""
    raw = with_grids(raw, grids)
    rectified = flat(png)
    drawn = containers(rectified)
    parts = skeleton_of(raw, rectified, drawn)
    frames: list[tuple[BBox, ...]] = []
    if parts.kind == "flat":
        document = document_of(raw, rectified.source, drawn)
    else:
        document, frames = laid_out(raw, parts, rectified.source, drawn)
    measure(document, rectified, frames)
    return document


def parse(pictures: Sequence[Path], out: Path, *, timeout: float | None = None
          ) -> dict[str, dict[str, Any]]:
    """GLM-OCR over pictures, in one subprocess of the parser's own Python.
    Writes `<out>/<stem>.regions.json` per picture and returns, by stem, the
    regions and the seconds it read the page in."""
    out.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(
        [str(PARSER_PYTHON), str(PARSE), str(CONFIG), str(out), *map(str, pictures)],
        capture_output=True, text=True, timeout=timeout, cwd=REPO)
    if done.returncode != 0:
        raise RuntimeError(f"the parser failed (exit {done.returncode}): "
                           f"{done.stderr.strip().splitlines()[-1:] or ''}")
    found: dict[str, dict[str, Any]] = {}
    for line in done.stdout.splitlines():
        if not line.startswith("{"):
            continue
        entry = json.loads(line)
        stem = Path(entry["picture"]).stem
        entry["regions"] = json.loads((out / f"{stem}.regions.json").read_text(encoding="utf-8"))
        found[stem] = entry
    return found


def convert(name: str, png: Path, scratch: Path) -> tuple[Document, str, dict[str, Any]]:
    """One page through the whole arm: the parser, its grids read as tables
    (spec 0025, 3c), the adapter, the measuring passes and the renderer.
    Returns the IR, the HTML, and the parser's entry (its regions, grids
    and seconds)."""
    started = time.perf_counter()
    entry = parse([png], scratch)[png.stem]
    rectified = flat(png)
    entry["grids"] = read_grids(png, grids_of(entry["regions"], rectified,
                                              containers(rectified)))
    parsed = time.perf_counter()
    document = from_regions(entry["regions"], png, entry["grids"])
    html = render(document)
    entry["seconds_after"] = round(time.perf_counter() - parsed, 2)
    entry["seconds_total"] = round(time.perf_counter() - started, 2)
    return document, html, entry


def attempt(name: str, png: Path) -> Any:
    """One page as the batch runner records it (`bakeoff.Attempt`): the
    parser's regions and its grids as read as tables (`00_regions.json`,
    `01_grids.json`), their seconds as the model's, the render. A temporary
    folder holds the parser's output."""
    import tempfile

    from .bakeoff import Attempt, PassTiming

    with tempfile.TemporaryDirectory(prefix="d2-") as scratch:
        try:
            _, html, entry = convert(name, png, Path(scratch))
        except Exception as error:  # noqa: BLE001 — recorded, as a Conversion's is
            return Attempt(fixture=name, model=MODEL, error=f"{type(error).__name__}: {error}")
    regions = json.dumps(entry["regions"], ensure_ascii=False, indent=1)
    grids = json.dumps(entry["grids"], ensure_ascii=False, indent=1)
    return Attempt(fixture=name, model=MODEL,
                   timings=[PassTiming("parse", float(entry["seconds"])),
                            PassTiming("grids", sum(float(g["seconds"])
                                                    for g in entry["grids"]))],
                   answers=[("regions", regions, CONFIG.read_text(encoding="utf-8")),
                            ("grids", grids, "Table Recognition: (spec 0025, 3c)")],
                   html=html)
