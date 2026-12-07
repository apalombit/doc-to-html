"""Spec 0035, step 1: the page's shapes as a layer under its text.

`shapes.layer` anchors each fill and frame a parsed page draws to the lines
it holds; the render draws it under the text, placed in the browser from
where those lines were drawn (`render.SHAPES_JS`), and nothing grouped round
it paints it again. Today's pipeline draws no layer.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from doc_to_html import furniture, projection, shapes
from doc_to_html.adapter import ENGINE
from doc_to_html.ir import (BBox, Block, Document, Furniture, Kind, Look, Region, Row,
                            RowRole, Source, Style, Zone, cell)
from doc_to_html.projection import project
from doc_to_html.render import render

needs_chrome = pytest.mark.skipif(
    not projection.available(), reason="no headless Chrome on this machine"
)


def line(text: str, box: BBox, *, parsed: bool = True) -> Block:
    return Block(kind="paragraph",
                 lines=[cell(text, engine=ENGINE if parsed else "fixture", bbox=box)])


def prose(blocks: list[Block], box: BBox, **fields: object) -> Zone:
    return Zone(kind=Kind.PROSE, bbox=box, complete=True, blocks=blocks,
                **fields)  # type: ignore[arg-type]


def page(zones: list[Zone], drawn: list[Furniture]) -> Document:
    return Document(source=Source(path="page.png", sha256="0", width=1000, height=1000,
                                  rectified_width=1000, rectified_height=1000),
                    style=Style(body_px=16.0, page_bg=(255, 255, 255)), zones=zones,
                    regions=[Region(top=0.0, bottom=1.0)], furniture=drawn,
                    page_px=1000)


GREEN = (13, 122, 110)


class TestAnchors:
    def test_a_fill_holds_the_lines_inside_it_whatever_its_zone(self) -> None:
        """c0574's button: a fill a third of its Zone's width holds its line."""
        button = line("Book your first visit", BBox(0.40, 0.50, 0.60, 0.52))
        note = line("Plans start at one visit", BBox(0.10, 0.60, 0.90, 0.62))
        zone = prose([button, note], BBox(0.10, 0.50, 0.90, 0.62), fill=GREEN)
        fill = Furniture(kind="fill", bbox=BBox(0.35, 0.48, 0.65, 0.54), color=GREEN)
        (shape,) = shapes.layer(page([zone], [fill]))
        assert [held.cell.text for held in shape.held if held.cell] == ["Book your first visit"]

    def test_a_frame_round_a_table_holds_its_cells_and_not_its_title(self) -> None:
        """c0398: the Title sits above the frame, outside it."""
        rows = [Row(cells=[cell("Item", engine=ENGINE, bbox=BBox(0.12, 0.42, 0.20, 0.44))]),
                Row(cells=[cell("Butter", engine=ENGINE, bbox=BBox(0.12, 0.47, 0.20, 0.49))])]
        table = Zone(kind=Kind.TABLE, bbox=BBox(0.10, 0.30, 0.40, 0.50), complete=True,
                     title="Ingredients", rows=rows)
        frame = Furniture(kind="frame", bbox=BBox(0.10, 0.40, 0.40, 0.51), thickness=0.001,
                          color=(136, 136, 136))
        (shape,) = shapes.layer(page([table], [frame]))
        assert [held.cell.text for held in shape.held if held.cell] == ["Item", "Butter"]
        assert all(held.title is None for held in shape.held)

    def test_a_shape_holding_no_line_takes_the_lines_above_and_below(self) -> None:
        above = line("signed", BBox(0.1, 0.40, 0.3, 0.42))
        below = line("date", BBox(0.1, 0.60, 0.3, 0.62))
        zone = prose([above, below], BBox(0.1, 0.40, 0.3, 0.62))
        strip = Furniture(kind="fill", bbox=BBox(0.0, 0.50, 1.0, 0.52), color=GREEN)
        (shape,) = shapes.layer(page([zone], [strip]))
        assert not shape.held
        assert shape.above is not None and shape.above.cell is above.lines[0]
        assert shape.below is not None and shape.below.cell is below.lines[0]

    def test_never_guess_a_shape_with_no_line_is_not_drawn(self) -> None:
        zone = prose([line("words", BBox(0.1, 0.1, 0.3, 0.12))], BBox(0.1, 0.1, 0.3, 0.12))
        figure = Zone(kind=Kind.FIGURE, bbox=BBox(0.5, 0.5, 0.9, 0.9), complete=True)
        inside = Furniture(kind="fill", bbox=BBox(0.6, 0.6, 0.8, 0.8), color=GREEN)
        assert shapes.layer(page([zone, figure], [inside])) == []

    def test_a_rows_fill_is_the_tables(self) -> None:
        rows = [Row(cells=[cell("Item", engine=ENGINE, bbox=BBox(0.12, 0.42, 0.20, 0.44)),
                           cell("Cost", engine=ENGINE, bbox=BBox(0.70, 0.42, 0.78, 0.44))],
                    role=RowRole.HEADER, fill=(230, 236, 244))]
        table = Zone(kind=Kind.TABLE, bbox=BBox(0.10, 0.41, 0.80, 0.45), complete=True,
                     rows=rows)
        fill = Furniture(kind="fill", bbox=BBox(0.10, 0.41, 0.80, 0.45), color=(230, 236, 244))
        assert shapes.layer(page([table], [fill])) == []

    def test_todays_pipeline_draws_no_layer(self) -> None:
        zone = prose([line("words", BBox(0.4, 0.5, 0.6, 0.52), parsed=False)],
                     BBox(0.1, 0.5, 0.9, 0.52))
        fill = Furniture(kind="fill", bbox=BBox(0.35, 0.48, 0.65, 0.54), color=GREEN)
        document = page([zone], [fill])
        assert shapes.layer(document) == []
        assert 'class="shapes"' not in render(document)


    def test_a_fill_inside_a_printed_line_is_its_ink(self) -> None:
        """c0407: each heavy letter of a display title found as a fill."""
        title = line("A LA VOLTA", BBox(0.10, 0.10, 0.60, 0.16))
        zone = prose([title], BBox(0.10, 0.10, 0.60, 0.16))
        letter = Furniture(kind="fill", bbox=BBox(0.12, 0.105, 0.15, 0.155), color=GREEN)
        assert shapes.layer(page([zone], [letter])) == []

    def test_a_fill_in_a_titles_room_is_its_ink(self) -> None:
        """c0571: the Title's letters, above the Zone's first entry."""
        note = line("Every plan includes", BBox(0.20, 0.30, 0.80, 0.32))
        zone = prose([note], BBox(0.20, 0.10, 0.80, 0.32), title="PICK A PLAN.")
        letter = Furniture(kind="fill", bbox=BBox(0.30, 0.12, 0.34, 0.18), color=GREEN)
        assert shapes.layer(page([zone], [letter])) == []


class TestDrawn:
    def zones(self) -> Document:
        button = line("Book your first visit", BBox(0.40, 0.50, 0.60, 0.52))
        zone = prose([button], BBox(0.10, 0.50, 0.90, 0.52), fill=GREEN)
        fill = Furniture(kind="fill", bbox=BBox(0.35, 0.48, 0.65, 0.54), color=GREEN)
        return page([zone], [fill])

    def test_the_zone_does_not_paint_the_fill_the_layer_draws(self) -> None:
        html = render(self.zones())
        section = html[html.index("<section"):html.index(">", html.index("<section"))]
        assert "background" not in section
        assert 'data-s="0"' in html and 'data-k="0"' in html

    @needs_chrome
    def test_the_fill_is_drawn_as_wide_as_the_page_draws_it_round_its_line(self) -> None:
        detail = project(render(self.zones()), width=1000, detail=True).detail
        assert detail is not None
        fills = [box for box in detail.boxes if box.fill == "rgb(13, 122, 110)"]
        assert len(fills) == 1
        left, top, right, bottom = fills[0].rect
        assert abs((right - left) - 300) <= 2
        words = [word for word in detail.words if word.text in ("Book", "visit")]
        assert all(top < word.rect[1] and word.rect[3] < bottom for word in words)
        assert all(word.ground == "rgb(13, 122, 110)" for word in words)


    def test_a_lines_own_ink_is_kept_on_its_fill(self) -> None:
        """c0187: white `$3,893.88` on a violet bar, which the channel
        measure of `_readable_on` calls too faint."""
        violet = (91, 61, 245)
        amount = Block(kind="paragraph", lines=[cell("$3,893.88", engine=ENGINE,
                                                     bbox=BBox(0.40, 0.50, 0.60, 0.52))])
        amount.lines[0].look = Look(color=(255, 255, 255))
        zone = prose([amount], BBox(0.10, 0.50, 0.90, 0.52), fill=violet)
        bar = Furniture(kind="fill", bbox=BBox(0.35, 0.48, 0.65, 0.54), color=violet)
        html = render(page([zone], [bar]))
        span = html[html.index('<span data-s="0"'):]
        assert span[:span.index(">")].count("color") == 0


    def test_a_line_on_its_zones_own_fill_keeps_its_ink(self) -> None:
        """c0571: `GO BLAZE` on its yellow button, inside the navy card the
        layer draws; the button is its Zone's own fill."""
        navy, yellow = (27, 18, 55), (255, 210, 63)
        go = line("GO BLAZE", BBox(0.42, 0.50, 0.58, 0.52))
        button = prose([go], BBox(0.40, 0.49, 0.60, 0.53), fill=yellow)
        card = Furniture(kind="fill", bbox=BBox(0.30, 0.30, 0.70, 0.70), color=navy)
        html = render(page([button], [card]))
        span = html[html.index('<span data-s="0"'):]
        assert "color" not in span[:span.index(">")]

    @needs_chrome
    def test_a_frame_is_drawn_over_a_fill_of_its_box(self, tmp_path: Path) -> None:
        """probe_quiz: the Instructions box, its fill and its frame one box,
        lost its frame under its fill."""
        from PIL import Image
        words = line("Answer all questions.", BBox(0.20, 0.50, 0.60, 0.52))
        zone = prose([words], BBox(0.20, 0.50, 0.60, 0.52))
        box = BBox(0.15, 0.47, 0.65, 0.55)
        fill = Furniture(kind="fill", bbox=box, color=(238, 238, 238))
        frame = Furniture(kind="frame", bbox=box, thickness=0.003, color=(0, 0, 0))
        html = tmp_path / "page.html"
        html.write_text(render(page([zone], [fill, frame])), encoding="utf-8")
        projection.screenshot(html, tmp_path / "page.png", width=1000)
        picture = Image.open(tmp_path / "page.png").convert("L")
        top = next(y for y in range(picture.height) if picture.getpixel((400, y)) < 250)
        assert picture.getpixel((400, top + 1)) < 80  # the frame's edge, dark, over the grey


class TestOneColour:
    def test_two_fills_that_touch_are_two_on_a_parsed_page(self) -> None:
        """c0191: a navy band over a grey row, found as one navy area."""
        image = np.full((240, 300, 3), 255, np.uint8)
        image[40:80, 20:280] = (102, 51, 0)      # BGR navy
        image[80:120, 20:280] = (244, 236, 230)  # BGR grey
        image[150:158, 30:200] = 0               # a line of type, for the glyph
        image[165:173, 30:200] = 0
        today = [f for f in furniture.find(image) if f.kind == "fill"]
        parsed = [f for f in furniture.find(image, parsed=True) if f.kind == "fill"]
        assert len(today) == 1
        assert sorted(f.color for f in parsed) == [(0, 51, 102), (230, 236, 244)]

    def test_a_rule_drawn_on_from_a_fills_edge_is_not_the_fill(self) -> None:
        """c0112: a page frame's navy sides join a navy band round a grey
        box; the band is the band and the box the box."""
        image = np.full((260, 300, 3), 255, np.uint8)
        image[30:70, 20:280] = (102, 51, 0)       # BGR navy band
        image[70:150, 22:278] = (238, 244, 244)   # BGR grey box, under it
        image[70:150, 20:22] = (102, 51, 0)       # the frame's sides, 2 px
        image[70:150, 278:280] = (102, 51, 0)
        image[190:198, 30:200] = 0                # lines of type, for the glyph
        image[205:213, 30:200] = 0
        parsed = [f for f in furniture.find(image, parsed=True) if f.kind == "fill"]
        navy = [f for f in parsed if f.color == (0, 51, 102)]
        assert len(navy) == 1 and navy[0].bbox.bottom <= 72 / 260


    def test_a_disc_is_round_on_a_parsed_page(self) -> None:
        """c0065: a black band, white type punched out of it, covers pi over
        four of its box like a disc."""
        import cv2
        image = np.full((240, 400, 3), 255, np.uint8)
        cv2.ellipse(image, (200, 60), (150, 30), 0, 0, 360, (0, 0, 0), -1)
        image[150:158, 30:200] = 0
        image[165:173, 30:200] = 0
        today = [f for f in furniture.find(image) if f.kind == "fill"]
        parsed = [f for f in furniture.find(image, parsed=True) if f.kind == "fill"]
        assert [f.disc for f in today] == [True]
        assert [f.disc for f in parsed] == [False]


class TestHeld:
    def test_a_line_running_past_a_shape_is_not_held(self) -> None:
        """c0543: `$19 /mo`, its box across three price cards."""
        wide = line("$19 /mo", BBox(0.08, 0.34, 0.86, 0.35))
        own = line("$79 /mo", BBox(0.42, 0.32, 0.52, 0.35))
        zone = prose([wide, own], BBox(0.07, 0.30, 0.87, 0.52))
        card = Furniture(kind="fill", bbox=BBox(0.36, 0.24, 0.64, 0.56), color=(255, 90, 54))
        (shape,) = shapes.layer(page([zone], [card]))
        assert [held.cell.text for held in shape.held if held.cell] == ["$79 /mo"]


class TestThePage:
    """Spec 0035, step 2: the page's paper, its desk, its margins."""

    def test_a_paper_on_a_desk_is_found_with_its_desk(self) -> None:
        """c0191: white paper on a grey desk."""
        image = np.full((300, 300, 3), 230, np.uint8)       # the desk
        image[30:270, 40:260] = 255                          # the paper
        for top in range(60, 240, 20):                       # its type
            image[top:top + 7, 60:240] = 0
        found = furniture.paper(image)
        assert found is not None
        sheet, desk = found
        assert desk == (230, 230, 230) and sheet.color == (255, 255, 255)
        assert abs(sheet.bbox.left - 40 / 300) < 0.01 and abs(sheet.bbox.bottom - 270 / 300) < 0.01

    def test_a_page_that_is_its_paper_has_none(self) -> None:
        image = np.full((300, 300, 3), 255, np.uint8)
        for top in range(60, 240, 20):
            image[top:top + 7, 60:240] = 0
        assert furniture.paper(image) is None

    def test_the_layer_draws_the_paper_and_no_zone_paints_it(self) -> None:
        words = line("Pay date", BBox(0.20, 0.30, 0.40, 0.32))
        zone = prose([words], BBox(0.20, 0.30, 0.40, 0.32), fill=(255, 255, 255))
        document = page([zone], [])
        document.style = Style(body_px=16.0, page_bg=(230, 230, 230))
        document.paper = Furniture(kind="fill", bbox=BBox(0.1, 0.1, 0.9, 0.9),
                                   color=(255, 255, 255))
        (shape,) = shapes.layer(document)
        assert shape.item is document.paper
        html = render(document)
        section = html[html.index("<section"):html.index(">", html.index("<section"))]
        assert "background" not in section and "data-g" not in section
