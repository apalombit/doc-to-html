"""How each entry is printed, from its own ink — spec 0011, step 4.

A synthetic page: body lines drawn with `cv2.putText`, one twice the size,
one with strokes twice as heavy, one sheared 12 degrees — this OpenCV draws
no italic of its own — one in red, one on a dark chip, one on a band
running the page's width. The corpus check is the sheets.
"""

from __future__ import annotations

import cv2
import numpy as np

from doc_to_html import looks
from doc_to_html.adapter import ENGINE
from doc_to_html.ir import (BBox, Block, Cell, Document, Furniture, Kind, Look, Reading, Row,
                            RowRole, Run, Source, Stroke, Style, Zone, cell)
from doc_to_html.preprocess import PAD_X
from doc_to_html.render import SIZE_STEP, render

WIDTH, HEIGHT = 700, 420
BODY = ("Hello there friend of mine", "Another body line here",
        "Third body line for weight")


class Page:
    def __init__(self) -> None:
        self.image = np.full((HEIGHT, WIDTH, 3), 255, np.uint8)
        self.cells: list[Cell] = []
        self.y = 30

    def put(self, text: str, scale: float = 0.6, thick: int = 1,
            sheared: bool = False, ink: tuple[int, int, int] = (0, 0, 0),
            ground: tuple[int, int, int] | None = None, across: bool = False) -> Cell:
        """One line at `scale`; `ink` and `ground` are BGR, and a ground is a
        chip 6px round the words or, `across`, a band the page's width."""
        font = cv2.FONT_HERSHEY_SIMPLEX
        (wide, tall), base = cv2.getTextSize(text, font, scale, thick)
        self.y += tall + 2
        y = self.y
        if ground is not None:
            left, right = (0, WIDTH) if across else (14, 26 + wide)
            cv2.rectangle(self.image, (left, y - tall - 6), (right, y + base + 4), ground, -1)
        if sheared:
            patch = np.full((tall + base + 8, wide + 40, 3), 255, np.uint8)
            cv2.putText(patch, text, (4, tall + 4), font, scale, (0, 0, 0), thick,
                        cv2.LINE_AA)
            shear = np.tan(np.radians(12))
            matrix = np.array([[1, -shear, shear * (tall + 4)], [0, 1, 0]], dtype=np.float32)
            leaned = cv2.warpAffine(patch, matrix, (patch.shape[1], patch.shape[0]),
                                    borderValue=(255, 255, 255))
            self.image[y - tall - 4:y + base + 4, 16:16 + patch.shape[1]] = leaned
        else:
            cv2.putText(self.image, text, (20, y), font, scale, ink, thick, cv2.LINE_AA)
        entry = cell(text)
        entry.bbox = BBox(18 / WIDTH, (y - tall - 3) / HEIGHT,
                          (wide + 22) / WIDTH, (y + base + 2) / HEIGHT)
        self.y += base + 14
        self.cells.append(entry)
        return entry

    def document(self) -> Document:
        zone = Zone(kind=Kind.PROSE, bbox=BBox(10 / WIDTH, 10 / HEIGHT,
                                               690 / WIDTH, self.y / HEIGHT),
                    complete=True, blocks=[Block(kind="paragraph", lines=self.cells)])
        return Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                      height=HEIGHT), zones=[zone],
                        style=Style(ink=(0, 0, 0)))


def body_page() -> Page:
    page = Page()
    for text in BODY:
        page.put(text)
    return page


class TestRead:
    def test_a_line_twice_the_body_reads_twice_its_size(self) -> None:
        page = body_page()
        large = page.put("Large Heading", scale=1.2, thick=2)
        looks.read(page.image, page.document())
        assert large.look is not None and large.look.size is not None
        assert 1.8 <= large.look.size <= 2.1
        for body in page.cells[:3]:
            assert body.look is not None and body.look.size is not None
            assert abs(body.look.size - 1.0) < SIZE_STEP

    def test_heavy_strokes_read_bold_and_the_body_regular(self) -> None:
        page = body_page()
        heavy = page.put("Bold body line", thick=2)
        looks.read(page.image, page.document())
        assert heavy.look is not None and heavy.look.bold is True
        assert [c.look.bold for c in page.cells[:3] if c.look] == [False] * 3

    def test_a_sheared_line_reads_italic_and_the_body_upright(self) -> None:
        page = body_page()
        sloped = page.put("Italic body line", sheared=True)
        looks.read(page.image, page.document())
        assert sloped.look is not None and sloped.look.italic is True
        assert [c.look.italic for c in page.cells[:3] if c.look] == [False] * 3

    def test_a_photographed_page_reads_no_weight_and_still_reads_the_rest(self) -> None:
        page = body_page()
        heavy = page.put("Bold body line", thick=2)
        sloped = page.put("Italic body line", sheared=True)
        looks.read(page.image, page.document(), photographed=True)
        assert all(c.look is not None and c.look.bold is None for c in page.cells)
        assert heavy.look is not None and heavy.look.size is not None
        assert sloped.look is not None and sloped.look.italic is True

    def test_a_line_with_no_tall_letter_has_no_size(self) -> None:
        page = body_page()
        low = page.put("a nice ocean swim")
        looks.read(page.image, page.document())
        assert low.look is not None and low.look.size is None

    def test_a_capital_i_stands_as_tall_as_any_capital(self) -> None:
        # A solid 2px stem is a letter, not a bullet: `Invoice` read at its
        # x-height while it was dropped as one.
        page = body_page()
        stem = page.put("Invoice now")
        looks.read(page.image, page.document())
        assert stem.look is not None and stem.look.size is not None
        assert abs(stem.look.size - 1.0) < SIZE_STEP

    def test_a_figure_and_its_unit_on_one_line_read_each_its_size(self) -> None:
        # Spec 0013 step 3c, `pricing_0017`'s `£29 / user / month`: the
        # figure three times the unit's size, one baseline, one Cell.
        page = body_page()
        font = cv2.FONT_HERSHEY_SIMPLEX
        base = page.y + 40
        (wide, tall), _ = cv2.getTextSize("29", font, 1.8, 3)
        cv2.putText(page.image, "29", (20, base), font, 1.8, (0, 0, 0), 3, cv2.LINE_AA)
        (rest, _), drop = cv2.getTextSize(" / user / month", font, 0.6, 1)
        cv2.putText(page.image, " / user / month", (20 + wide, base), font, 0.6,
                    (0, 0, 0), 1, cv2.LINE_AA)
        price = cell("29 / user / month")
        price.bbox = BBox(18 / WIDTH, (base - tall - 3) / HEIGHT,
                          (22 + wide + rest) / WIDTH, (base + drop + 2) / HEIGHT)
        page.cells.append(price)
        page.y = base + 20
        looks.read(page.image, page.document())
        assert price.look is not None and price.look.sizes is not None
        (start, large), (cut, small) = price.look.sizes
        assert (start, cut) == (0, 2)
        assert large >= 2.5 and abs(small - 1.0) < SIZE_STEP
        assert all(c.look is not None and c.look.sizes is None for c in page.cells[:3])

    def test_a_red_line_reads_red_and_the_body_its_ink(self) -> None:
        page = body_page()
        red = page.put("Paid out 5,772.36", ink=(28, 28, 155))
        looks.read(page.image, page.document())
        assert red.look is not None and red.look.color is not None
        assert sum(abs(a - b) for a, b in zip(red.look.color, (155, 28, 28))) <= 30
        assert all(c.look and c.look.color and sum(c.look.color) <= 30
                   for c in page.cells[:3])
        assert red.look.fill is None

    def test_a_line_on_a_chip_reads_the_chip(self) -> None:
        page = body_page()
        tag = page.put("BR-114", ink=(255, 255, 255), ground=(28, 32, 35))
        looks.read(page.image, page.document())
        assert tag.look is not None and tag.look.fill == (35, 32, 28)
        assert tag.look.color is not None and min(tag.look.color) >= 200
        assert tag.look.chip is not None and tag.bbox is not None
        assert tag.look.chip.left < tag.bbox.left and tag.look.chip.right > tag.bbox.right
        assert tag.look.radius == 0.0

    def test_a_band_across_the_page_is_no_chip_and_its_colour_unread(self) -> None:
        # A shaded row: its ground goes on past the words, and is not the
        # ground the render draws, so neither is taken from it.
        page = body_page()
        row = page.put("Shaded row of the table", ground=(200, 200, 200), across=True)
        looks.read(page.image, page.document())
        assert row.look is not None and row.look.fill is None and row.look.color is None

    def test_type_on_a_drawn_fill_keeps_its_colour(self) -> None:
        # Spec 0013 step 7, `statement_0006`'s transaction header: white on
        # a dark band the page draws and `furniture` finds. Measured and
        # dropped against the Zone's white, it took the page's ink — the
        # band's own colour.
        page = body_page()
        head = page.put("Date Description Balance", ink=(255, 255, 255),
                        ground=(43, 32, 22), across=True)
        document = page.document()
        assert head.bbox is not None
        document.furniture = [Furniture(kind="fill", color=(22, 32, 43), bbox=BBox(
            0.0, head.bbox.top - 3 / HEIGHT, 1.0, head.bbox.bottom + 2 / HEIGHT))]
        looks.read(page.image, document)
        assert head.look is not None and head.look.fill is None
        assert head.look.color is not None and min(head.look.color) >= 200

    def test_a_photographed_page_reads_no_colour(self) -> None:
        page = body_page()
        red = page.put("Paid out 5,772.36", ink=(28, 28, 155))
        tag = page.put("BR-114", ink=(255, 255, 255), ground=(28, 32, 35))
        looks.read(page.image, page.document(), photographed=True)
        assert red.look is not None and red.look.color is None
        assert tag.look is not None and tag.look.fill is None

    def test_a_cell_holding_a_link_reads_no_colour(self) -> None:
        page = body_page()
        line = page.put("Contact: editor@example.com", ink=(238, 0, 0))
        line.readings = [Reading(engine="fixture", text=line.text, runs=[
            Run(text="Contact: "), Run(text="editor@example.com", kind="link")])]
        looks.read(page.image, page.document())
        assert line.look is not None and line.look.color is None

    def test_a_box_past_its_zones_edge_is_read_inside_it(self) -> None:
        # `pricing_0017` stopped here: `locate` drew a box a pixel past its
        # Zone's crop, the page's pixels were cut to the box and the mask to
        # the crop.
        page = body_page()
        wide = page.put("Hello there friend of mine")
        document = page.document()
        zone = document.zones[0]
        assert zone.bbox is not None and wide.bbox is not None
        zone.bbox = BBox(zone.bbox.left, zone.bbox.top,
                         wide.bbox.right - PAD_X - 4 / WIDTH, zone.bbox.bottom)
        looks.read(page.image, document)
        assert wide.look is not None

    def test_an_unplaced_cell_has_no_look(self) -> None:
        page = body_page()
        loose = cell("Nowhere on the page")
        page.cells.append(loose)
        looks.read(page.image, page.document())
        assert loose.look is None


def banded(page: Page, text: str, *, over: int,
           ground: tuple[int, int, int] = (82, 52, 31)) -> tuple[Cell, BBox]:
    """White type on a band the page's width, navy unless `ground` (BGR) says,
    its box `over` pixels past the band at the top and the bottom; the Cell
    and the band's box."""
    font = cv2.FONT_HERSHEY_SIMPLEX
    (wide, tall), base = cv2.getTextSize(text, font, 0.6, 1)
    page.y += tall + 12
    y = page.y
    top, bottom = y - tall - 5, y + base + 3
    cv2.rectangle(page.image, (0, top), (WIDTH, bottom), ground, -1)
    cv2.putText(page.image, text, (20, y), font, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    entry = cell(text)
    entry.bbox = BBox(18 / WIDTH, (top - over) / HEIGHT, (wide + 22) / WIDTH,
                      (bottom + over) / HEIGHT)
    page.y += base + 20
    return entry, BBox(0.0, top / HEIGHT, 1.0, bottom / HEIGHT)


class TestKnockedOut:
    """Spec 0024, C3: light type on a dark ground, measured at its own size
    however the Zone's mask took it."""

    def test_type_on_a_band_its_box_overshoots_reads_its_size(self) -> None:
        # c0424's `Prix unitaire HT`: the box a row tall, the navy fill
        # short of its top and bottom, so its frame is not inked; it
        # measured the fill's rims at 2px where the type is 8.
        page = body_page()
        head, _ = banded(page, "Prix unitaire HT", over=6)
        page.cells.append(head)
        looks.read(page.image, page.document())
        sizes = [c.look.size for c in page.cells[:3] if c.look is not None]
        assert head.look is not None and head.look.size is not None and sizes
        assert abs(head.look.size - float(np.median([s for s in sizes if s]))) <= 0.25

    def test_light_type_its_zones_mask_marks_reads_its_size(self) -> None:
        # c0419's white `INSCRIPTIONS OUVERTES` on its own orange Zone: the
        # mask marks the type, and the Cell's own threshold took the orange
        # between its letters, 5px where the type is 11.
        page = body_page()
        body = page.document()
        foot, band = banded(page, "Inscriptions ouvertes", over=0, ground=(31, 90, 255))
        zone = Zone(kind=Kind.PROSE, complete=True, bbox=band,
                    blocks=[Block(kind="paragraph", lines=[foot])])
        document = Document(source=body.source, zones=[body.zones[0], zone],
                            style=Style(ink=(0, 0, 0)))
        looks.read(page.image, document)
        sizes = [c.look.size for c in page.cells if c.look is not None and c.look.size]
        assert foot.look is not None and foot.look.size is not None and sizes
        assert abs(foot.look.size - float(np.median(sizes))) <= 0.25


def leader_line(boxes: bool = False) -> tuple[np.ndarray, int]:
    """One line's ink, as `_glyph` takes it: `Logo design`, a leader of dots
    ending three pixels over the letters' baseline, `850.00`; or, `boxes`,
    five checkboxes twice the letters' height in place of the dots. With the
    letters' cap height."""
    font = cv2.FONT_HERSHEY_SIMPLEX
    ink = np.zeros((48, 460), np.uint8)
    cv2.putText(ink, "Logo design", (4, 34), font, 0.6, 255, 1)
    cv2.putText(ink, "850.00", (370, 34), font, 0.6, 255, 1)
    if boxes:
        for x in range(130, 330, 40):
            cv2.rectangle(ink, (x, 6), (x + 22, 40), 255, 1)
    else:
        for x in range(130, 360, 5):
            ink[30:32, x:x + 2] = 255
    return ink > 0, cv2.getTextSize("L", font, 0.6, 1)[0][1]


class TestTheLineMeasured:
    """Spec 0024, C3: a line is measured by its letters — not by a leader's
    dots, a table's borders or checkboxes in its box — and a box that does
    not hold its line is not measured at all."""

    def test_a_leaders_dots_measure_their_letters_not_themselves(self) -> None:
        ink, cap = leader_line()
        text = "Logo design ..... £850.00"
        assert looks._glyph(ink, text) is not None and looks._glyph(ink, text) <= 3
        measured = looks._glyph(ink, text, body=float(cap))
        assert measured is not None and abs(measured - cap) <= 2

    def test_a_tables_borders_in_the_box_are_not_its_letters(self) -> None:
        # c0072's `3a`: a box the row's width takes in the table's borders,
        # each a hairline three times the letters' height standing on their
        # baseline; it measured 40px where its letters are 14.
        font = cv2.FONT_HERSHEY_SIMPLEX
        ink = np.zeros((48, 460), np.uint8)
        cv2.putText(ink, "3a Check the box", (20, 38), font, 0.6, 255, 1)
        baseline = int(np.nonzero(ink[:, 20:60].any(axis=1))[0].max())
        ink[0:baseline + 1, 6:8] = 255
        ink[0:baseline + 1, 440:441] = 255
        cap = cv2.getTextSize("L", font, 0.6, 1)[0][1]
        measured = looks._glyph(ink > 0, "3a Check the box")
        assert measured is not None and abs(measured - cap) <= 2

    def test_a_closing_stop_alone_is_no_size_of_its_own(self) -> None:
        # Spec 0032: c0065's `DESMOND R.`, its `R` counted with the name,
        # so the part left was the full stop: ` R.` drawn at 0.25.
        ink = np.zeros((16, 120), bool)
        for letter in range(8):
            left = 4 + 9 * letter + 4 * (letter == 7)
            ink[3:13, left:left + 6] = True
        ink[11:13, 80:82] = True
        assert looks._two_sizes(ink, "DESMOND R.", 10.0) is None

    def test_a_box_that_does_not_hold_its_line_reads_nothing(self) -> None:
        # c0198's boxes 3px tall across a struck-through row: the line
        # measured 2px where its type is 8. Nothing is read off it.
        page = body_page()
        line = page.cells[1]
        assert line.bbox is not None
        sliver = cell("EW-305")
        sliver.bbox = BBox(line.bbox.left, line.bbox.bottom - 5 / HEIGHT,
                           line.bbox.right, line.bbox.bottom)
        page.cells.append(sliver)
        looks.read(page.image, page.document())
        assert sliver.look is not None
        assert sliver.look.size is None and sliver.look.bold is None

    def test_a_measure_at_the_bodys_size_stands_beside_taller_boxes(self) -> None:
        # c0197's checkboxes stand twice its letters; the letters measured.
        ink, cap = leader_line(boxes=True)
        measured = looks._glyph(ink, "□ Logo design □ □ □ □ 850.00", body=float(cap))
        assert measured is not None and abs(measured - cap) <= 2


def paragraph(*lined: Look | None) -> Document:
    lines = []
    for number, look in enumerate(lined):
        entry = cell(f"Line {number}")
        entry.look = look
        lines.append(entry)
    zone = Zone(kind=Kind.PROSE, complete=True,
                blocks=[Block(kind="paragraph", lines=lines)])
    return Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                  height=HEIGHT), zones=[zone])


class TestDraw:
    def test_a_look_draws_its_size_weight_and_slant(self) -> None:
        html = render(paragraph(Look(size=1.5, bold=True, italic=True)))
        assert ('<p style="font-size:calc(1.50 * var(--body, 1em));'
                'font-weight:700;font-style:italic">') in html

    def test_a_size_near_the_body_is_not_drawn(self) -> None:
        html = render(paragraph(Look(size=1.1, bold=False, italic=False)))
        assert "<p>Line 0</p>" in html

    def test_a_paragraph_takes_the_look_most_of_its_lines_have(self) -> None:
        regular = Look(size=1.0, bold=False, italic=False)
        heavy = Look(size=1.0, bold=True, italic=False)
        assert '<p style="font-weight:700">' in render(paragraph(heavy, heavy, regular))
        assert "<p>" in render(paragraph(heavy, regular, regular))

    def test_a_colour_far_from_the_ink_is_drawn_and_a_near_one_is_not(self) -> None:
        assert "color:rgb(155,28,28)" in render(paragraph(Look(color=(155, 28, 28))))
        near = render(paragraph(Look(color=(40, 40, 40))))
        assert "<p>Line 0</p>" in near

    def test_a_chip_is_a_span_with_the_pages_fill_and_padding(self) -> None:
        entry = cell("BR-114")
        entry.bbox = BBox(43 / WIDTH, 98 / HEIGHT, 79 / WIDTH, 107 / HEIGHT)
        entry.look = Look(color=(255, 255, 255), fill=(35, 32, 28), radius=0.12,
                          chip=BBox(37 / WIDTH, 94 / HEIGHT, 85 / WIDTH, 111 / HEIGHT))
        zone = Zone(kind=Kind.PROSE, complete=True,
                    blocks=[Block(kind="paragraph", lines=[entry])])
        html = render(Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                             height=HEIGHT), zones=[zone]))
        assert ('<span class="chip" style="background:rgb(35,32,28);padding:4px 6px;'
                'border-radius:2px;color:rgb(255,255,255)">BR-114</span>') in html

    def test_a_line_in_two_sizes_is_drawn_in_two(self) -> None:
        html = render(paragraph(Look(size=3.33, sizes=((0, 3.33), (6, 1.11)))))
        assert ('<span style="font-size:calc(3.33 * var(--body, 1em))">Line 0</span>'
                in html)
        assert ('<span style="font-size:calc(1.11 * var(--body, 1em))"></span>'
                not in html)
        price = cell("£29 / user / month")
        price.look = Look(size=3.33, sizes=((0, 3.33), (3, 1.11)))
        zone = Zone(kind=Kind.PROSE, complete=True,
                    blocks=[Block(kind="paragraph", lines=[price])])
        html = render(Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                             height=HEIGHT), zones=[zone]))
        assert ('<span style="font-size:calc(3.33 * var(--body, 1em))">£29</span>'
                '<span style="font-size:calc(1.11 * var(--body, 1em))"> / user / month'
                '</span>') in html

    def test_a_figure_twice_its_blocks_size_is_drawn_at_its_own(self) -> None:
        # `pricing_0017`'s Starter: `£0` and `/ month`, two lines of one
        # paragraph, 3.33 and 1.11 — not noise in a paragraph's measure.
        html = render(paragraph(Look(size=3.33), Look(size=1.11)))
        assert ('<span style="font-size:calc(3.33 * var(--body, 1em))">Line 0</span>'
                ' Line 1') in html
        assert "<p>Line 0 Line 1</p>" in render(paragraph(Look(size=1.25),
                                                          Look(size=1.0)))

    def test_items_printed_on_one_line_are_drawn_on_one(self) -> None:
        # Spec 0013 step 3d: `pricing_0017`'s toggle, `Monthly` and `Annual`
        # side by side with no marker, was drawn as a bulleted column.
        items = [cell("Monthly"), cell("Annual")]
        items[0].bbox = BBox(0.36, 0.188, 0.40, 0.206)
        items[1].bbox = BBox(0.43, 0.185, 0.47, 0.206)
        zone = Zone(kind=Kind.LIST, complete=True, bbox=BBox(0.34, 0.17, 0.49, 0.22),
                    blocks=[Block(kind="item", lines=[item]) for item in items])
        html = render(Document(source=Source(path="x.png", sha256="0", width=1000,
                                             height=1000), zones=[zone]))
        assert ('<ul style="display:flex;flex-wrap:wrap;gap:30px;list-style:none;'
                'padding:0"><li>Monthly</li><li>Annual</li></ul>') in html
        zone.align = "right"
        html = render(Document(source=Source(path="x.png", sha256="0", width=1000,
                                             height=1000), zones=[zone]))
        assert "padding:0;justify-content:flex-end\"><li>Monthly" in html

    def test_looks_survive_the_ir(self) -> None:
        document = paragraph(Look(size=0.8, bold=None, italic=True))
        again = Document.from_json(document.to_json())
        assert again.zones[0].blocks[0].lines[0].look == Look(size=0.8, italic=True)
        chip = Look(color=(255, 255, 255), fill=(35, 32, 28), radius=0.12,
                    chip=BBox(0.1, 0.2, 0.3, 0.4))
        again = Document.from_json(paragraph(chip).to_json())
        assert again.zones[0].blocks[0].lines[0].look == chip
        two = Look(size=3.33, sizes=((0, 3.33), (3, 1.11)))
        again = Document.from_json(paragraph(two).to_json())
        assert again.zones[0].blocks[0].lines[0].look == two


def band(height: int = 14, width: int = 300) -> np.ndarray:
    return np.full((height, width, 3), 255, np.uint8)


class TestLinesBetweenRows:
    """Spec 0011, step 4c: the line in the gap under a row, RGB bands."""

    def test_a_pale_rule_across_the_gap_is_solid(self) -> None:
        gap = band()
        gap[7] = (230, 235, 239)
        line = looks._stroke(gap, 9.0, 1000, coloured=True)
        assert line.kind == "solid" and line.color == (230, 235, 239)
        assert line.width == 0.001

    def test_equal_dashes_are_dashed(self) -> None:
        gap = band()
        for x in range(0, 300, 5):
            gap[7, x:x + 3] = (26, 26, 26)
        assert looks._stroke(gap, 9.0, 1000, coloured=False).kind == "dashed"

    def test_two_rules_with_ground_between_are_double(self) -> None:
        gap = band()
        gap[5] = gap[8] = (0, 0, 0)
        assert looks._stroke(gap, 9.0, 1000, coloured=True).kind == "double"

    def test_two_shades_touching_are_one_line(self) -> None:
        # A photograph's blur splits one rule into two runs of grey.
        gap = band()
        gap[6], gap[7] = (120, 120, 120), (30, 30, 30)
        line = looks._stroke(gap, 9.0, 1000, coloured=True)
        assert line.kind == "solid" and line.color == (30, 30, 30)
        assert line.width == 0.002

    def test_a_fill_reaching_into_the_gap_is_no_line(self) -> None:
        # `statement_0006`'s header bar runs 6px into the gap under it.
        gap = band()
        gap[:6] = (43, 32, 22)
        assert looks._stroke(gap, 9.0, 1000, coloured=True).kind == "none"

    def test_the_edge_of_a_stripe_is_no_line(self) -> None:
        gap = band()
        gap[:7] = (249, 247, 244)
        assert looks._stroke(gap, 9.0, 1000, coloured=True).kind == "none"

    def test_a_row_of_words_is_no_line(self) -> None:
        gap = band()
        cv2.putText(gap, "AID A000000031010", (10, 12), cv2.FONT_HERSHEY_SIMPLEX,
                    0.4, (0, 0, 0), 1, cv2.LINE_AA)
        assert looks._stroke(gap, 9.0, 1000, coloured=True).kind == "none"


def striped_table() -> tuple[np.ndarray, Document]:
    """Four rows, RGB: a dark header bar, then white, a stripe, white; a pale
    rule under each data row."""
    image = np.full((HEIGHT, WIDTH, 3), 255, np.uint8)
    rows = []
    for number in range(4):
        top = 40 + number * 30
        if number == 0:
            image[top - 6:top + 22] = (22, 32, 43)
        elif number == 2:
            image[top - 6:top + 22] = (244, 247, 249)
        if number:
            image[top + 22] = (230, 235, 239)
        entry = cell(f"Row {number}")
        entry.bbox = BBox(20 / WIDTH, top / HEIGHT, 120 / WIDTH, (top + 14) / HEIGHT)
        rows.append(Row(cells=[entry], role=RowRole.HEADER if number == 0 else RowRole.DATA))
    zone = Zone(kind=Kind.TABLE, bbox=BBox(10 / WIDTH, 30 / HEIGHT, 690 / WIDTH, 160 / HEIGHT),
                complete=True, rows=rows)
    return image, Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                         height=HEIGHT), zones=[zone])


class TestRows:
    def test_each_row_reads_its_line_and_its_ground(self) -> None:
        image, document = striped_table()
        looks._rows(image, document, 9.0, coloured=True)
        rows = document.zones[0].rows
        assert [r.fill for r in rows] == [(22, 32, 43), None, (244, 247, 249), None]
        assert [r.under.kind if r.under else None for r in rows] == [
            "none", "solid", "solid", "solid"]

    def test_a_photograph_reads_the_lines_and_not_their_colours(self) -> None:
        image, document = striped_table()
        looks._rows(image, document, 9.0, coloured=False)
        rows = document.zones[0].rows
        assert [r.fill for r in rows] == [None] * 4
        assert rows[1].under is not None and rows[1].under.kind == "solid"
        assert rows[1].under.color is None

    def test_a_read_table_draws_its_rows_and_drops_the_house_rules(self) -> None:
        under = Stroke(kind="dashed", width=0.002)
        zone = Zone(kind=Kind.TABLE, complete=True, rows=[
            Row(cells=[cell("Till 02")], role=RowRole.HEADER, under=under),
            Row(cells=[cell("Flat white")], under=Stroke(kind="none"), fill=(244, 247, 249)),
            Row(cells=[cell("Auth")], role=RowRole.HEADER)])
        html = render(Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                             height=HEIGHT), zones=[zone]))
        assert '<table class="read">' in html
        assert "table.read th, table.read td { border-bottom:none; }" in html
        assert '<tr style="border-bottom:1px dashed var(--ink)">' in html
        assert '<tr style="background:rgb(244,247,249)">' in html
        # Unread, inside the table: the house rule, and no shade it never had.
        assert '<tr style="border-bottom:1px solid var(--rule)"><th>Auth</th>' in html

    def test_a_dark_row_with_its_ink_unmeasured_is_drawn_light(self) -> None:
        # Spec 0024, C: c0004's `1. DELEGATE`, white on navy, its fill
        # measured and its ink not; a measured colour states its own.
        zone = Zone(kind=Kind.TABLE, complete=True, rows=[
            Row(cells=[cell("1. DELEGATE")], under=Stroke(kind="none"), fill=(43, 58, 74)),
            Row(cells=[cell("Name")], under=Stroke(kind="none"), fill=(244, 247, 249))])
        marked = Row(cells=[cell("Total")], under=Stroke(kind="none"), fill=(43, 58, 74))
        marked.cells[0].look = Look(color=(255, 255, 255))
        zone.rows.append(marked)
        html = render(Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                             height=HEIGHT), zones=[zone],
                               style=Style(ink=(26, 26, 26))))
        assert '<tr style="background:rgb(43,58,74);color:rgb(232,232,232)">' in html
        assert '<tr style="background:rgb(244,247,249)">' in html
        assert html.count("background:rgb(43,58,74)") == 2
        assert html.count("background:rgb(43,58,74);color") == 1

    def test_an_unread_table_keeps_the_house_rules(self) -> None:
        zone = Zone(kind=Kind.TABLE, complete=True, rows=[Row(cells=[cell("a")])])
        html = render(Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                             height=HEIGHT), zones=[zone]))
        assert "<table>" in html and "table.read" not in html

    def test_a_fill_measured_with_no_line_under_it_is_drawn(self) -> None:
        # Spec 0024, C2: c0010's teal header, set flush on its first row,
        # has a fill and no line measured; it was drawn on the house shade
        # and its white type was lost. A header cell paints `--shade`.
        zone = Zone(kind=Kind.TABLE, complete=True, rows=[
            Row(cells=[cell("Frequency")], role=RowRole.HEADER, fill=(11, 110, 110)),
            Row(cells=[cell("Nightly")], under=Stroke(kind="none")),
            Row(cells=[cell("A PREENCHER")], fill=(15, 118, 110))])
        html = render(Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                             height=HEIGHT), zones=[zone],
                               style=Style(ink=(26, 26, 26))))
        assert ('<tr style="border-bottom:1px solid var(--rule);--shade:rgb(11,110,110);'
                'background:rgb(11,110,110);color:rgb(232,232,232)">') in html
        assert ('<tr style="border-bottom:1px solid var(--rule);'
                'background:rgb(15,118,110);color:rgb(232,232,232)">') in html

    def test_a_measured_header_fill_paints_the_header_row(self) -> None:
        # `timetable_0019`: the Zone's `header_fill` is the header's, and
        # `_header_style` paints it; its row keeps the house shade.
        zone = Zone(kind=Kind.TABLE, complete=True, header_fill=(32, 38, 46), rows=[
            Row(cells=[cell("Monday")], role=RowRole.HEADER, fill=(32, 38, 46)),
            Row(cells=[cell("Maths")], under=Stroke(kind="none"))])
        html = render(Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                             height=HEIGHT), zones=[zone],
                               style=Style(ink=(26, 26, 26))))
        assert '<tr style="border-bottom:1px solid var(--rule);background:var(--shade)">' in html


class TestPaintedChips:
    """Spec 0024, C2: a chip whose ground the render already paints under
    its Cell is not drawn — its padding, on an inline run, reaches over the
    line above — and one the render does not paint is."""

    CHIP = BBox(0.60, 0.10, 0.80, 0.14)

    def zone(self, fill: tuple[int, int, int] | None = None,
             header_fill: tuple[int, int, int] | None = None) -> Zone:
        return Zone(kind=Kind.TABLE, complete=True, bbox=BBox(0.55, 0.08, 0.85, 0.40),
                    header_fill=header_fill, rows=[
                        Row(cells=[cell("Orange juice 1L")], role=RowRole.HEADER, fill=fill)])

    def test_a_chip_on_its_rows_fill_is_painted(self) -> None:
        # c0128: the grey stripe under `Orange juice 1L`.
        assert looks._painted((236, 235, 228), self.CHIP, self.zone(fill=(236, 235, 228)),
                              0, Style(), [])

    def test_a_chip_on_a_fill_holding_its_zone_is_painted(self) -> None:
        # c0523: the cream ticket round a sentence of two lines.
        ticket = Furniture(kind="fill", color=(255, 255, 238), bbox=BBox(0.05, 0.05, 0.95, 0.9))
        assert looks._painted((255, 255, 238), self.CHIP, self.zone(), 0, Style(), [ticket])

    def test_a_fill_that_is_the_chip_is_not_painted(self) -> None:
        # c0355: the red `PRIORIDADE ALTA` pill holds its own words' Zone.
        pill = Furniture(kind="fill", color=(166, 29, 36), bbox=BBox(0.595, 0.098, 0.805, 0.143))
        zone = Zone(kind=Kind.PROSE, complete=True, bbox=BBox(0.61, 0.11, 0.79, 0.13))
        assert not looks._painted((166, 29, 36), self.CHIP, zone, None, Style(), [pill])

    def test_a_header_fill_is_not_a_painted_ground(self) -> None:
        # c0008: `9` in its black box, the header fill measured off the box.
        assert not looks._painted((0, 0, 0), self.CHIP, self.zone(header_fill=(0, 0, 0)),
                                  0, Style(), [])

    def test_a_chip_on_the_pages_ground_is_painted_and_one_off_it_is_not(self) -> None:
        assert looks._painted((254, 254, 254), self.CHIP, self.zone(), 0, Style(), [])
        assert not looks._painted((11, 110, 110), self.CHIP, self.zone(), 0, Style(), [])


def dish_row(dots: bool, note: str = "") -> tuple[np.ndarray, Document]:
    """A menu line, RGB: a dish at the left, its price at the right, dots
    between them on the baseline; a note under the dish when given."""
    image = np.full((HEIGHT, WIDTH, 3), 255, np.uint8)
    dish, price = cell("Potted brown shrimp"), cell("9.50")
    dish.bbox = BBox(20 / WIDTH, 40 / HEIGHT, 160 / WIDTH, 54 / HEIGHT)
    price.bbox = BBox(400 / WIDTH, 40 / HEIGHT, 430 / WIDTH, 54 / HEIGHT)
    if dots:
        for x in range(166, 396, 3):
            image[51, x] = (185, 166, 137)
    cells = [dish]
    if note:
        under = cell(note)
        under.bbox = BBox(20 / WIDTH, 58 / HEIGHT, 140 / WIDTH, 68 / HEIGHT)
        cells.append(under)
    cells.append(price)
    zone = Zone(kind=Kind.TABLE, bbox=BBox(10 / WIDTH, 30 / HEIGHT, 690 / WIDTH, 80 / HEIGHT),
                complete=True, rows=[Row(cells=cells)])
    return image, Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                         height=HEIGHT), zones=[zone])


class TestLeaders:
    def test_dots_from_a_dish_to_its_price_are_its_leader(self) -> None:
        image, document = dish_row(dots=True)
        looks._leaders(image, document, coloured=True)
        leader = document.zones[0].rows[0].leader
        assert leader is not None and leader.kind == "dotted"
        assert leader.color == (185, 166, 137)

    def test_a_note_under_the_dish_does_not_stand_in_the_way(self) -> None:
        image, document = dish_row(dots=True, note="with mace butter")
        looks._leaders(image, document, coloured=True)
        assert document.zones[0].rows[0].leader is not None

    def test_a_line_with_nothing_between_has_no_leader(self) -> None:
        image, document = dish_row(dots=False)
        looks._leaders(image, document, coloured=True)
        assert document.zones[0].rows[0].leader is None

    def test_a_leader_is_drawn_in_the_first_cell_and_styled_only_where_used(self) -> None:
        _, document = dish_row(dots=True)
        document.zones[0].rows[0].leader = Stroke(kind="dotted", color=(185, 166, 137),
                                                  width=2 / HEIGHT)
        html = render(document)
        assert ('<span class="leader" style="--leader:2px dotted rgb(185,166,137)">'
                "Potted brown shrimp</span>") in html
        assert ".leader::after" in html
        _, plain = dish_row(dots=False)
        assert ".leader" not in render(plain)

    def test_no_leader_runs_into_a_cell_with_words(self) -> None:
        # The note printed under the dish is a column beside it in the table.
        _, document = dish_row(dots=True, note="with mace butter")
        document.zones[0].rows[0].leader = Stroke(kind="dotted", width=2 / HEIGHT)
        assert 'class="leader"' not in render(document)


def stacked(*tops: int | None, left: int = 20) -> Document:
    """A prose Zone of paragraphs, each one line 14px tall at its top, or
    not placed where the top is None."""
    blocks = []
    for number, top in enumerate(tops):
        entry = cell(f"Line {number}")
        if top is not None:
            entry.bbox = BBox(left / WIDTH, top / HEIGHT, 160 / WIDTH, (top + 14) / HEIGHT)
        blocks.append(Block(kind="paragraph", lines=[entry]))
    zone = Zone(kind=Kind.PROSE, complete=True, blocks=blocks)
    return Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                  height=HEIGHT), zones=[zone])


class TestSpacing:
    """Spec 0011, step 4e: the gap between rows and Blocks inside a Zone."""

    def test_a_rows_gap_is_from_the_row_before_it_in_the_table(self) -> None:
        image, document = striped_table()
        rows = document.zones[0].rows
        rows[2].cells[0].bbox = None
        looks._rows(image, document, 9.0, coloured=True)
        # Row 3's nearest placed row is row 1: the gap holds row 2 too.
        assert [r.gap for r in rows] == [None, round(16 / HEIGHT, 5), None, None]

    def test_a_blocks_gap_is_read_below_the_one_before_and_not_beside_it(self) -> None:
        document = stacked(40, 70, 70, None, 120)
        document.zones[0].blocks[2].lines[0].bbox = BBox(
            200 / WIDTH, 70 / HEIGHT, 300 / WIDTH, 84 / HEIGHT)
        looks._blocks(document)
        assert [b.gap for b in document.zones[0].blocks] == [
            None, round(16 / HEIGHT, 5), None, None, None]

    def test_a_gap_survives_the_ir(self) -> None:
        document = stacked(40, 70)
        looks._blocks(document)
        again = Document.from_json(document.to_json())
        assert again.zones[0].blocks[1].gap == round(16 / HEIGHT, 5)

    def test_rows_stand_the_pages_gap_apart_split_between_them(self) -> None:
        zone = Zone(kind=Kind.TABLE, complete=True, rows=[
            Row(cells=[cell("Flat white")]),
            Row(cells=[cell("Cortado")], gap=40 / HEIGHT),
            Row(cells=[cell("Bacon roll")])])
        html = render(Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                             height=HEIGHT), zones=[zone]))
        # 40px of the page's gap, less 0.72em of line box round the ink at
        # the house's 16px: 28px, half above the rule and half below it.
        assert '<table class="spaced">' in html and "table.spaced td" in html
        assert '<td style="padding-top:.45em;padding-bottom:14px">Flat white' in html
        assert '<td style="padding-top:14px;padding-bottom:.45em">Cortado' in html
        assert '<td style="padding-top:.45em;padding-bottom:.45em">Bacon roll' in html

    def test_a_table_with_no_gap_read_keeps_its_bytes(self) -> None:
        zone = Zone(kind=Kind.TABLE, complete=True, rows=[Row(cells=[cell("a")])])
        html = render(Document(source=Source(path="x.png", sha256="0", width=WIDTH,
                                             height=HEIGHT), zones=[zone]))
        assert "<table>" in html and "table.spaced" not in html

    def test_a_block_stands_the_pages_gap_below_the_one_before(self) -> None:
        document = stacked(40, 94, 140)
        document.zones[0].blocks[1].gap = 40 / HEIGHT
        html = render(document)
        assert ('<p style="margin-bottom:0">Line 0</p>'
                '<p style="margin-top:28px">Line 1</p><p>Line 2</p>') in html

    def test_items_stand_apart_and_their_list_gives_way_below(self) -> None:
        document = stacked(40, 94, 140)
        blocks = document.zones[0].blocks
        blocks[0].kind = blocks[1].kind = "item"
        blocks[1].gap = blocks[2].gap = 40 / HEIGHT
        html = render(document)
        assert ('<ul style="margin-bottom:0"><li>Line 0</li>'
                '<li style="margin-top:28px">Line 1</li></ul>'
                '<p style="margin-top:28px">Line 2</p>') in html


def letters(pitch: int | None) -> np.ndarray:
    """A line of ink: each letter centred in a cell `pitch` wide, as a mono
    face sets it, or set proportionally, as the Hershey face does, where it
    is None."""
    image = np.full((30, 400), 255, np.uint8)
    font, text = cv2.FONT_HERSHEY_SIMPLEX, "Willow milling quietly"
    if pitch is None:
        cv2.putText(image, text, (4, 22), font, 0.6, 0, 1)
    else:
        for index, letter in enumerate(text):
            wide = cv2.getTextSize(letter, font, 0.6, 1)[0][0]
            cv2.putText(image, letter, (4 + index * pitch + (pitch - wide) // 2, 22),
                        font, 0.6, 0, 1)
    return image < 128


def stems(foot: int) -> tuple[np.ndarray, np.ndarray]:
    """Eight stems 2px wide on one baseline, each ending in a run `foot`
    wide; a dot over each so the line has its x-height."""
    ink = np.zeros((24, 200), bool)
    for index in range(8):
        left = 10 + index * 20
        ink[8:20, left:left + 2] = True
        ink[18:20, left + 1 - foot // 2:left + 1 + (foot + 1) // 2] = True
    return ink.astype(float), ink


class TestFace:
    """Spec 0011, step 4f: the class of face the page's body is set in."""

    def test_letters_one_pitch_apart_fit_it_and_set_ones_do_not(self) -> None:
        fixed, set_ = looks._pitch(letters(12)), looks._pitch(letters(None))
        assert fixed is not None and fixed >= looks.MONO
        assert set_ is not None and set_ < looks.MONO

    def test_a_stem_on_a_foot_is_wider_on_the_baseline(self) -> None:
        assert all(width >= looks.FOOT for width in looks._feet(*stems(6)))
        assert all(width < looks.FOOT for width in looks._feet(*stems(2)))
        assert len(looks._feet(*stems(6))) == 8

    def test_the_face_is_read_from_both_and_left_unread_on_too_little(self) -> None:
        assert looks._face([0.9] * 6, [1.0] * 60) == "mono"
        assert looks._face([0.5] * 6, [2.0] * 50 + [1.0] * 10) == "serif"
        assert looks._face([0.5] * 6, [2.0] * 20 + [1.0] * 40) == "sans"
        assert looks._face([0.9] * 5, [2.0] * 49) is None

    def test_a_serif_page_is_drawn_serif(self) -> None:
        document = paragraph(None)
        document.style = Style(face="serif")
        html = render(document)
        assert 'body { font-family:Georgia, "Times New Roman", serif; }' in html
        document.style = Style(face="sans")
        assert "font-family:Georgia" not in render(document)

    def test_the_face_survives_the_ir(self) -> None:
        document = paragraph(None)
        document.style = Style(face="mono")
        again = Document.from_json(document.to_json())
        assert again.style is not None and again.style.face == "mono"


def marked(page: Page, text: str, word: str) -> Cell:
    """`text` on the page, its Cell read with `word` as a `mark` run."""
    entry = page.put(text)
    before, _, after = text.partition(word)
    entry.readings[0].runs = [Run(text=before), Run(text=word, kind="mark"),
                              Run(text=after)]
    return entry


class TestHighlights:
    """Spec 0012, G2: a `mark` run stays only where the page draws one."""

    def test_a_mark_on_plain_ground_becomes_text_and_keeps_its_words(self) -> None:
        page = body_page()
        entry = marked(page, "Registered in England No. 08812274", "08812274")
        document = page.document()

        assert looks.unmarked(page.image, document) == 1
        assert [run.kind for run in entry.runs] == ["text"]
        assert entry.text == "Registered in England No. 08812274"

    def test_a_fill_behind_the_word_keeps_the_mark(self) -> None:
        page = body_page()
        entry = marked(page, "Registered in England No. 08812274", "08812274")
        assert entry.bbox is not None
        top, bottom = int(entry.bbox.top * HEIGHT), int(entry.bbox.bottom * HEIGHT)
        highlit = page.image.copy()
        under = highlit[top:bottom, 260:340]
        under[(under > 200).all(axis=2)] = (120, 240, 255)
        document = page.document()

        assert looks.unmarked(highlit, document) == 0
        assert [run.kind for run in entry.runs] == ["text", "mark", "text"]

    def test_a_chip_behind_the_whole_line_is_its_ground_not_a_highlight(self) -> None:
        """`pricing_0017`'s ribbon: `MOST POPULAR` on blue, `POPULAR` marked.
        The chip is drawn from `Look.fill`; a mark on part of it is not
        the page's."""
        page = body_page()
        entry = page.put("MOST POPULAR", ink=(255, 255, 255), ground=(200, 90, 70))
        entry.readings[0].runs = [Run(text="MOST "), Run(text="POPULAR", kind="mark")]
        document = page.document()

        assert looks.unmarked(page.image, document) == 1
        assert [run.kind for run in entry.runs] == ["text"]

    def test_a_mark_on_a_cell_not_placed_goes(self) -> None:
        page = body_page()
        entry = marked(page, "Registered in England No. 08812274", "08812274")
        entry.bbox = None
        document = page.document()

        assert looks.unmarked(page.image, document) == 1

    def test_other_runs_are_left_as_they_are(self) -> None:
        page = body_page()
        entry = page.put("Write to editor@example.com today")
        entry.readings[0].runs = [Run(text="Write to "),
                                  Run(text="editor@example.com", kind="link"),
                                  Run(text=" today")]
        document = page.document()

        assert looks.unmarked(page.image, document) == 0
        assert [run.kind for run in entry.runs] == ["text", "link", "text"]


def ink_of(text: str) -> np.ndarray:
    """One line of `text` drawn with `cv2.putText`, as a boolean ink mask."""
    image = np.zeros((40, 900), np.uint8)
    cv2.putText(image, text, (5, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 255, 2)
    return image > 0


class TestALeaderIsNotAFace:
    """Spec 0024, part two, direction 5: menu_0012's dotted leaders read
    the page as mono."""

    def test_a_line_with_a_dotted_leader_is_led(self) -> None:
        ink = ink_of("Lamb cutlets" + " ." * 30 + " 26.50")
        assert looks._led(ink, "Lamb cutlets 26.50")

    def test_a_line_of_words_is_not(self) -> None:
        assert not looks._led(ink_of("Lamb cutlets 26.50"), "Lamb cutlets 26.50")


class TestALineOnStrokesAlone:
    """Spec 0027, cause 5: c0548's `ailleurs.`, its `l`s cleared as rules,
    measured at its x-height; such a line is drawn at its Block's size."""

    def test_a_d2_line_whose_tall_letters_are_strokes_is_not_measured(self) -> None:
        assert looks._strokes_only(cell("ailleurs.", ENGINE))
        assert looks._strokes_only(cell("account)", ENGINE))

    def test_a_capital_or_an_ascender_with_a_bowl_measures_it(self) -> None:
        assert not looks._strokes_only(cell("Mondays.", ENGINE))
        assert not looks._strokes_only(cell("ailleurs, bien", ENGINE))

    def test_todays_pipeline_is_untouched(self) -> None:
        assert not looks._strokes_only(cell("ailleurs.", "fixture"))


class TestAGroundIsOnePiece:
    """Spec 0028: heavy type set tight in its box covers more of it than
    its ground; the colour in pieces is the letters (`looks._around`)."""

    def box(self, letters: int, ground: int, ink: int) -> np.ndarray:
        # Five capitals, each 8 px wide with 1 px between them, filling a
        # box padded by one pixel: the letters are most of the box.
        pixels = np.full((14, 2 + letters * 9, 3), ground, dtype=np.uint8)
        for at in range(letters):
            pixels[1:13, 1 + at * 9:1 + at * 9 + 8] = ink
        return pixels

    def test_white_capitals_tight_on_a_dark_card_stand_on_the_card(self) -> None:
        # c0571's `BLAZE`.
        pixels = self.box(5, 30, 255)
        assert looks.dominant(pixels) == (255, 255, 255)
        assert looks._around(pixels, (255, 255, 255)) == (30, 30, 30)

    def test_a_ground_in_one_piece_is_kept(self) -> None:
        pixels = self.box(2, 255, 30)
        assert looks._around(pixels, (255, 255, 255)) == (255, 255, 255)
