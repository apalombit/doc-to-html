"""Spec 0024, B: arm D2's lanes from the parser's own Zones.

Every case is built by hand: no dev page's regions are read here, and no
panel page's ever is."""
from __future__ import annotations

import numpy as np

from doc_to_html.adapter import ENGINE
from doc_to_html.ir import (BBox, Block, Cell, Document, Flow, Kind, Reading, Region,
                            Source, Zone)
from doc_to_html.parser_first import (outlined, own_lines, parted, title_lines, title_roles,
                                      without_pictures)

PAGE = Region(top=0.0, bottom=1.0)


def zone(left: int, top: int, right: int, bottom: int) -> Zone:
    return Zone(kind=Kind.PROSE, bbox=BBox(left / 1000, top / 1000, right / 1000, bottom / 1000))


class TestParted:
    def test_a_column_beside_a_tall_block_is_a_lane(self) -> None:
        # c0011's questions, one Zone each, beside the travel diary.
        zones = [zone(20, 200, 470, 260), zone(20, 270, 470, 330), zone(20, 340, 470, 400),
                 zone(500, 200, 970, 860)]
        found = parted(PAGE, zones)
        assert [(r.top, r.bottom, r.flow) for r in found] == [
            (0.0, 0.2, Flow.SINGLE), (0.2, 0.86, Flow.COLUMNS), (0.86, 1.0, Flow.SINGLE)]
        assert found[1].splits == (0.5,)

    def test_the_split_is_where_the_lane_begins(self) -> None:
        # invoice_0002's logo, far right of the title it stands beside.
        found = parted(PAGE, [zone(10, 50, 230, 100), zone(10, 110, 260, 150),
                              zone(680, 20, 740, 130)])
        assert found[1].splits == (0.68,)

    def test_rows_of_pairs_that_line_up_stay_rows(self) -> None:
        zones = [zone(50, 100, 200, 120), zone(300, 100, 600, 120),
                 zone(50, 130, 200, 150), zone(300, 130, 600, 150)]
        assert parted(PAGE, zones) == [PAGE]

    def test_a_block_across_the_gutter_parts_nothing(self) -> None:
        zones = [zone(20, 200, 470, 260), zone(20, 270, 470, 330),
                 zone(500, 200, 970, 330), zone(20, 300, 970, 320)]
        assert parted(PAGE, zones) == [PAGE]

    def test_a_drawn_strip_round_both_sides_is_one_block(self) -> None:
        # c0112's header: its fields, a gutter apart, on one filled strip.
        zones = [zone(30, 30, 390, 150), zone(500, 40, 640, 60), zone(500, 90, 640, 150)]
        strip = BBox(0.02, 0.02, 0.98, 0.16)
        assert parted(PAGE, zones, [strip]) == [PAGE]
        assert parted(PAGE, zones)[1].flow is Flow.COLUMNS

    def test_two_frames_side_by_side_keep_their_gutter(self) -> None:
        zones = [zone(30, 200, 470, 260), zone(30, 270, 470, 330), zone(510, 200, 970, 860)]
        frames = [BBox(0.02, 0.19, 0.48, 0.92), BBox(0.495, 0.19, 0.98, 0.92)]
        assert parted(PAGE, zones, frames)[1].splits == (0.495,)

    def test_a_region_of_lanes_is_left_as_it_is(self) -> None:
        lanes = Region(top=0.0, bottom=1.0, flow=Flow.COLUMNS, splits=(0.3,))
        assert parted(lanes, [zone(20, 200, 470, 260)]) == [lanes]


def page_with(lines: list[tuple[int, int]]) -> np.ndarray:
    """A white page 1000 px square, each line a row of letter-sized marks
    from x 100 to 400 between its two rows."""
    image = np.full((1000, 1000, 3), 255, dtype=np.uint8)
    for top, bottom in lines:
        for left in range(100, 400, 14):
            image[top:bottom, left:left + 8] = 20
    return image


def one_line_zone(top: int, bottom: int, cell_top: int, cell_bottom: int) -> tuple[Document, Cell]:
    cell = Cell(bbox=BBox(0.1, cell_top / 1000, 0.4, cell_bottom / 1000),
                readings=[Reading(engine=ENGINE, text="1 120 x 980 x 420 mm")])
    held = Zone(kind=Kind.PROSE, bbox=BBox(0.1, top / 1000, 0.4, bottom / 1000),
                blocks=[Block(kind="paragraph", lines=[cell])])
    document = Document(source=Source(path="x.png", sha256="0", width=1000, height=1000),
                        zones=[held])
    return document, cell


class TestOwnLines:
    """Spec 0027, cause 6: c0424's value under its label, its box taking in
    the label's foot from the crop's padding."""

    def test_a_line_outside_the_zone_leaves_the_cells_box(self) -> None:
        # The label 230-240, the value 250-268 in a Zone 245-272; the box
        # `locate` gave reaches up to the crop's top, 235.
        document, cell = one_line_zone(245, 272, 235, 270)
        assert own_lines(page_with([(230, 240), (250, 268)]), document) == 1
        assert cell.bbox is not None
        assert 0.248 <= cell.bbox.top <= 0.251
        assert cell.bbox.bottom > 0.267

    def test_a_line_across_the_zones_edge_stays(self) -> None:
        document, cell = one_line_zone(245, 272, 235, 270)
        assert own_lines(page_with([(238, 249), (252, 268)]), document) == 0
        assert cell.bbox == BBox(0.1, 0.235, 0.4, 0.27)

    def test_a_box_inside_its_zone_is_left_as_it_is(self) -> None:
        document, cell = one_line_zone(245, 272, 249, 269)
        assert own_lines(page_with([(230, 240), (250, 268)]), document) == 0
        assert cell.bbox == BBox(0.1, 0.249, 0.4, 0.269)


def counted(lines: list[tuple[int, int, int]]) -> int | None:
    """`title_lines` on a Zone 100-300 down whose first placed line is
    200-218, its Title printed above as marks 6 px wide from x `left`,
    each line `(top, bottom, left)`; a mark is hollow, as a glyph is."""
    image = page_with([])
    for top, bottom, left in lines:
        for x in range(left, 390, 14):
            image[top:bottom, x:x + 6] = 20
            image[top + 3:bottom - 3, x + 2:x + 4] = 255
    image[200:218, 100:300] = 20
    document, _ = one_line_zone(100, 300, 200, 218)
    document.zones[0].title = "A Title"
    title_lines(image, document)
    return document.zones[0].title_lines


class TestTitleLines:
    """Spec 0030, step 3: a Title held to the lines the page prints it in."""

    def test_the_lines_above_the_first_placed_line_are_counted(self) -> None:
        assert counted([(120, 138, 110)]) == 1
        assert counted([(120, 138, 110), (150, 168, 110)]) == 2

    def test_two_lines_set_touching_are_not_read_as_one(self) -> None:
        # c0511: `An Evening of Sibelius &` over `Elgar`, no blank row
        # between them, read as one band twice a glyph's height.
        assert counted([(120, 138, 110), (138, 156, 117)]) is None

    def test_a_line_touching_the_first_placed_line_is_not_read_as_the_titles(self) -> None:
        # c0427: `spade` set touching `Tempered blade with a` under it.
        assert counted([(150, 168, 110), (170, 200, 117)]) is None


class TestOutlined:
    """Spec 0028: a line round a box only where the page draws one."""

    BOX = BBox(0.2, 0.2, 0.8, 0.6)

    def picture(self, fill: int, line: int | None) -> np.ndarray:
        image = np.full((200, 200, 3), 255, dtype=np.uint8)
        image[40:120, 40:160] = fill
        if line is not None:
            image[40:42, 40:160] = image[118:120, 40:160] = line
            image[40:120, 40:42] = image[40:120, 158:160] = line
        return image

    def test_a_fill_with_no_line_round_it_is_not_outlined(self) -> None:
        # c0093's black LR-24 box.
        assert not outlined(self.picture(0, None), self.BOX)

    def test_a_frame_is_outlined(self) -> None:
        assert outlined(self.picture(255, 0), self.BOX)

    def test_a_filled_card_with_a_line_round_it_is_outlined(self) -> None:
        assert outlined(self.picture(235, 60), self.BOX)


def titled(title: str, size: float, *, color: tuple[int, int, int] = (30, 30, 30),
           caps: bool = False, bold: bool | None = True) -> Zone:
    return Zone(kind=Kind.PROSE, bbox=BBox(0.1, 0.1, 0.4, 0.2), title=title,
                title_size=size, title_color=color, title_caps=caps, title_bold=bold)


def titles_of(zones: list[Zone]) -> list[float | None]:
    title_roles(Document(source=Source(path="x.png", sha256="0", width=1000, height=1000),
                         zones=zones))
    return [z.title_size for z in zones]


class TestTitleRoles:
    """Spec 0028: one size per role across a page's Titles."""

    def test_titles_of_one_look_within_the_noise_are_drawn_at_one_size(self) -> None:
        # c0378's four card titles, one size on the page.
        assert titles_of([titled("Camp", 1.19), titled("Sea", 1.17),
                          titled("Headlamps", 1.11), titled("Ranger", 1.11)]) == [1.14] * 4

    def test_a_title_further_than_the_noise_keeps_its_size(self) -> None:
        # c0378's pull quote over its cards, and its headline.
        assert titles_of([titled("Quote", 1.33), titled("Camp", 1.19), titled("Sea", 1.17),
                          titled("Headline", 1.89)]) == [1.33, 1.18, 1.18, 1.89]

    def test_titles_printed_unalike_are_not_one_role(self) -> None:
        assert titles_of([titled("A", 1.0), titled("B", 1.1, color=(200, 40, 40))]) == [1.0, 1.1]
        assert titles_of([titled("A", 1.0), titled("B", 1.1, caps=True)]) == [1.0, 1.1]
        assert titles_of([titled("A", 1.0), titled("B", 1.1, bold=False)]) == [1.0, 1.1]
        assert titles_of([titled("A", 1.0), titled("B", 1.1, bold=None)]) == [1.05, 1.05]


class TestWithoutPictures:
    """Spec 0028: a picture beside a Zone is no part of its type."""

    def test_a_picture_in_a_crops_margin_is_painted_in_its_ground(self) -> None:
        # c0378's fourth card: grey card, the picture's edge 10 px left of the text.
        image = np.full((200, 200, 3), 240, dtype=np.uint8)
        image[40:120, 20:80] = 60
        image[50:60, 90:150] = 20
        picture = Zone(kind=Kind.FIGURE, bbox=BBox(0.1, 0.2, 0.4, 0.6))
        text = Zone(kind=Kind.PROSE, bbox=BBox(0.45, 0.25, 0.75, 0.3))
        out = without_pictures(image, [picture, text])
        assert (out[40:120, 20:80] == 240).all()
        assert (out[50:60, 90:150] == 20).all()

    def test_a_zones_own_box_keeps_its_ink_where_a_picture_runs_over_it(self) -> None:
        image = np.full((200, 200, 3), 255, dtype=np.uint8)
        image[40:120, 20:100] = 60
        picture = Zone(kind=Kind.FIGURE, bbox=BBox(0.1, 0.2, 0.5, 0.6))
        text = Zone(kind=Kind.PROSE, bbox=BBox(0.4, 0.3, 0.7, 0.4))
        out = without_pictures(image, [picture, text])
        assert (out[60:80, 80:100] == 60).all()
        assert (out[40:120, 20:76] == 255).all()

    def test_a_page_with_no_picture_is_the_page(self) -> None:
        image = np.zeros((10, 10, 3), dtype=np.uint8)
        assert without_pictures(image, [Zone(kind=Kind.PROSE, bbox=BBox(0, 0, 1, 1))]) is image
