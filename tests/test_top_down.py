"""Spec 0028, §10: a parsed page drawn top-down, the page's size first.

Every rule here is the render's on a page the parser read (`render._SLOTS`);
each test fails without its rule, and the ones that render a page show
today's pipeline drawing it as before.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TypeVar

import pytest

from doc_to_html.adapter import ENGINE
from doc_to_html.ir import (BBox, Block, Document, Flow, Kind, Region, Row, Source, Style,
                            Zone, cell)
from doc_to_html.projection import project
from doc_to_html.render import (_SLOTS, FIT_JS, HEIGHT_JS, _column_shares, _own_frame,
                                _Page, _row_pitches, render)


T = TypeVar("T")


def prose(text: str, bbox: BBox, *, parsed: bool = True, **fields: object) -> Zone:
    engine = ENGINE if parsed else "fixture"
    return Zone(kind=Kind.PROSE, bbox=bbox, complete=True,
                blocks=[Block(kind="paragraph", lines=[cell(text, engine=engine)])],
                **fields)  # type: ignore[arg-type]


def document(zones: list[Zone], **fields: object) -> Document:
    fields.setdefault("regions", [Region(top=0.0, bottom=1.0)])
    return Document(
        source=Source(path="page.png", sha256="0", width=1000, height=1000,
                      rectified_width=1000, rectified_height=1000),
        style=Style(body_px=10.0), zones=zones,
        **fields)  # type: ignore[arg-type]


def body_of(html: str) -> str:
    return html[html.index('<div class="doc">'):html.index('id="doc-ir"')]


def floors(body: str) -> list[int]:
    return [int(m) for m in re.findall(r"min-height:(\d+)px", body)]


class TestARowHoldsItsSlot:
    """`_Row.markup` and `_slots`: each row at least as tall as the page's
    distance from its top to the next row's, no margin; the house's never."""

    def test_the_next_row_starts_where_the_page_starts_it(self) -> None:
        # Each drawn box starts 0.31 em above its ink and ends 0.22 below,
        # its last block's margin not drawn (`ABOVE_INK`, `BELOW_INK`,
        # `BELOW_MARGIN`): 96.9 to 202.2, then 246.9 to 352.2.
        zones = [prose("one", BBox(0.1, 0.10, 0.9, 0.20), band=0),
                 prose("two", BBox(0.1, 0.25, 0.9, 0.35), band=1)]
        html = body_of(render(document(zones)))
        assert floors(html) == [150, 105]
        assert not re.search(r"margin-bottom:[1-9]", html)

    def test_today_a_row_is_followed_by_a_margin(self) -> None:
        zones = [prose("one", BBox(0.1, 0.10, 0.9, 0.20), band=0, parsed=False),
                 prose("two", BBox(0.1, 0.25, 0.9, 0.35), band=1, parsed=False)]
        html = body_of(render(document(zones)))
        assert floors(html) == []
        assert "margin-bottom:41px" in html

    def test_rows_set_one_inside_another_hold_their_box_together(self) -> None:
        """`_nested`: c0008's `8 List each property`, a line inside its
        table's box, drawn after the table; the two hold the box they take
        together, 96.9 to 506.2, and the next row's place, 596.9."""
        zones = [prose("table", BBox(0.1, 0.10, 0.9, 0.50), band=0),
                 prose("inside", BBox(0.1, 0.20, 0.9, 0.30), band=1),
                 prose("after", BBox(0.1, 0.60, 0.9, 0.70), band=2)]
        html = body_of(render(document(zones)))
        assert floors(html) == [500, 105]
        assert html.index('class="nest"') < html.index(">table<") < html.index(">inside<")


    def test_a_frame_keeps_its_own_size_and_the_gap_below_it(self) -> None:
        """`_Row._draws`: c0071's first box, its slot its height, drew its
        border down across the gap to the second. The frame runs 80 to
        300, the next row starts at 396.9."""
        frame = BBox(0.05, 0.08, 0.55, 0.30)
        zones = [prose("one", BBox(0.1, 0.10, 0.5, 0.15), band=0, frame=frame),
                 prose("two", BBox(0.1, 0.20, 0.5, 0.25), band=1, frame=frame),
                 prose("next", BBox(0.1, 0.40, 0.9, 0.50), band=2)]
        html = body_of(render(document(zones)))
        assert re.search(r'class="frame" style="[^"]*min-height:220px;box-sizing:border-box;'
                         r'margin-bottom:97px"', html)


class TestARowOfPartsKeepsThemBeside:
    """`_beside_rows`: a unit lying within another across is stacked under
    it; a mark beside its text, their boxes overlapping, stays beside."""

    def test_a_line_inside_a_tables_box_is_its_own_row(self) -> None:
        zones = [prose("table", BBox(0.05, 0.10, 0.95, 0.40), band=0, column=0),
                 prose("line", BBox(0.10, 0.12, 0.50, 0.15), band=0, column=1)]
        assert body_of(render(document(zones))).count('class="band"') == 2

    def test_a_mark_overlapping_its_text_stays_beside_it(self) -> None:
        zones = [prose("mark", BBox(0.04, 0.10, 0.08, 0.14), band=0, column=0),
                 prose("text", BBox(0.06, 0.10, 0.50, 0.14), band=0, column=1)]
        assert body_of(render(document(zones))).count('class="band"') == 1

    def test_a_row_never_wraps(self) -> None:
        zones = [prose("one", BBox(0.1, 0.10, 0.4, 0.20), band=0)]
        assert ".band { flex-wrap:nowrap; }" in render(document(zones))


class TestAZoneAcrossALaneIsNoLanes:
    """`_crosses`: c0072's form table, read into the middle lane of the
    Region its header set, is drawn across the page."""

    LANES = [Region(top=0.0, bottom=1.0, flow=Flow.COLUMNS, splits=(0.5,))]

    def zones(self, parsed: bool) -> list[Zone]:
        return [prose("left", BBox(0.05, 0.10, 0.45, 0.20), band=0, column=0, parsed=parsed),
                prose("right", BBox(0.55, 0.10, 0.95, 0.20), band=0, column=1, parsed=parsed),
                prose("wide", BBox(0.05, 0.30, 0.90, 0.50), band=1, column=0, parsed=parsed)]

    def test_it_is_drawn_after_the_lanes(self) -> None:
        html = body_of(render(document(self.zones(True), regions=self.LANES)))
        assert html.index(">right<") < html.index(">wide<")

    def test_today_it_is_drawn_in_its_lane(self) -> None:
        html = body_of(render(document(self.zones(False), regions=self.LANES)))
        assert html.index(">wide<") < html.index(">right<")


class TestABoxsOwnMeasures:
    """`_own_frame`, `_column_shares`, `_row_pitches`."""

    def test_a_frame_other_zones_share_is_not_a_zones_own(self) -> None:
        frame = BBox(0.05, 0.10, 0.50, 0.90)
        zone = prose("B", BBox(0.30, 0.80, 0.45, 0.82), boxed=True, frame=frame)
        token = _SLOTS.set(frozenset({frame}))
        try:
            assert not _own_frame(zone)
        finally:
            _SLOTS.reset(token)
        token = _SLOTS.set(frozenset())
        try:
            assert _own_frame(zone)
        finally:
            _SLOTS.reset(token)

    def table(self, second: BBox | None, tops: tuple[float, float] = (0.10, 0.15)) -> Zone:
        rows = [Row(cells=[cell("a", ENGINE, BBox(0.10, tops[0], 0.20, tops[0] + 0.02)),
                           cell("b", ENGINE, BBox(0.50, tops[0], 0.60, tops[0] + 0.02))]),
                Row(cells=[cell("c", ENGINE, BBox(0.10, tops[1], 0.20, tops[1] + 0.02)),
                           cell("d", ENGINE, second)])]
        return Zone(kind=Kind.TABLE, bbox=BBox(0.10, 0.10, 0.90, 0.30), complete=True,
                    rows=rows)

    def slotted(self, call: Callable[[], T]) -> T:
        token = _SLOTS.set(frozenset())
        try:
            return call()
        finally:
            _SLOTS.reset(token)

    def test_a_tables_columns_are_the_pages(self) -> None:
        """From the middle of the gap between columns, the table's edges
        outside: 0.10, 0.35, 0.90."""
        zone = self.table(BBox(0.50, 0.15, 0.60, 0.17))
        shares = self.slotted(lambda: _column_shares(zone, {}, set()))
        assert [round(share, 4) for share in shares] == [0.3125, 0.6875]
        assert _column_shares(zone, {}, set()) is None

    def test_a_column_the_page_shows_in_one_row_of_two_has_no_width(self) -> None:
        """c0394's newsletter, its columns the nav bar's alone."""
        zone = self.table(None)
        assert self.slotted(lambda: _column_shares(zone, {}, set())) is None

    def test_a_tables_rows_are_at_least_the_pages(self) -> None:
        page = _Page(y=1000.0, x=1000.0, body=10.0)
        zone = self.table(BBox(0.50, 0.15, 0.60, 0.17))
        assert self.slotted(lambda: _row_pitches(zone, page)) == {0: pytest.approx(50.0)}
        assert _row_pitches(zone, page) == {}

    def rows(self, tops: list[float | None], texts: list[str] | None = None) -> Zone:
        """A table of one row per top, each row's one cell placed at its
        top, or not placed where it is None."""
        texts = texts or ["x"] * len(tops)
        return Zone(kind=Kind.TABLE, bbox=BBox(0.10, 0.10, 0.90, 0.90), complete=True, rows=[
            Row(cells=[cell(text, ENGINE, None if top is None
                            else BBox(0.10, top, 0.20, top + 0.02))])
            for top, text in zip(tops, texts)])

    def test_rows_the_parser_did_not_place_share_the_room_round_them(self) -> None:
        """Spec 0031, step 1: c0442's calendar, its weeks unplaced."""
        page = _Page(y=1000.0, x=1000.0, body=10.0)
        zone = self.rows([0.10, None, None, 0.16, 0.22])
        assert self.slotted(lambda: _row_pitches(zone, page)) == {
            0: pytest.approx(20.0), 1: pytest.approx(20.0), 2: pytest.approx(20.0),
            3: pytest.approx(60.0)}

    def test_a_blank_row_does_not_share_its_rooms_evenly(self) -> None:
        """receipt_0010's dashed rules, rows of no words."""
        page = _Page(y=1000.0, x=1000.0, body=10.0)
        zone = self.rows([0.10, None, 0.14, 0.18], ["a", "", "b", "c"])
        assert self.slotted(lambda: _row_pitches(zone, page)) == {2: pytest.approx(40.0)}

    def test_no_unplaced_row_takes_more_room_than_the_table_shows_a_row(self) -> None:
        """c0369's legend row, beside the picture its gap holds."""
        page = _Page(y=1000.0, x=1000.0, body=10.0)
        zone = self.rows([0.10, None, 0.40, 0.43])
        assert self.slotted(lambda: _row_pitches(zone, page)) == {2: pytest.approx(30.0)}

    def test_a_cells_lines_below_are_its_columns_ink(self) -> None:
        """Spec 0031, step 2: c0253's `PATIENT` over `Kayla Jackson`."""
        zone = self.table(BBox(0.50, 0.15, 0.60, 0.17))
        label = zone.rows[0].cells[0]
        label.below = [cell("Kayla Jackson", ENGINE, BBox(0.10, 0.12, 0.40, 0.14))]
        shares = self.slotted(lambda: _column_shares(zone, {}, set()))
        assert [round(share, 4) for share in shares] == [0.3125 + 0.125, 0.6875 - 0.125]

    def test_rows_the_page_does_not_set_in_order_have_no_heights(self) -> None:
        """c0072's form, read as one table, its rows' tops 0.53 then 0.07."""
        page = _Page(y=1000.0, x=1000.0, body=10.0)
        zone = self.table(BBox(0.50, 0.05, 0.60, 0.07), tops=(0.10, 0.05))
        assert self.slotted(lambda: _row_pitches(zone, page)) == {}


class TestARightSetPartLeavesTheOthersTheirWidth:
    """`_band`: on a parsed page a row never wraps, so the part set flush
    right, as wide as its content, could take the whole row — c0409's
    title, one line wide, squeezed its chip to nothing. Each part beside
    it keeps the width the page prints it at."""

    def zones(self, parsed: bool) -> list[Zone]:
        return [prose("chip", BBox(0.05, 0.05, 0.20, 0.12), band=0, column=0, parsed=parsed),
                prose("Title", BBox(0.40, 0.05, 0.95, 0.20), band=0, column=1,
                      parsed=parsed, align="right")]

    def test_the_part_beside_it_keeps_its_printed_width(self) -> None:
        html = body_of(render(document(self.zones(True))))
        assert "min-width:16.7%" in html   # 0.15 of the row's 0.90
        assert "flex:0 1 auto;margin-left:auto" in html

    def test_today_it_has_no_floor(self) -> None:
        html = body_of(render(document(self.zones(False))))
        assert "min-width" not in html
        assert "flex:0 1 auto;margin-left:auto" in html


class TestAPartBesideOthersAsWideAsThePageDrawsIt:
    """Spec 0036, `_band`: each lane already runs from where the page
    starts its part to where it starts the next, so the page's gap is in
    it; the stylesheet's 2rem gap counted it twice. On a parsed page a part
    is as wide as the page draws it, the page's room after it."""

    def zones(self, parsed: bool) -> list[Zone]:
        return [prose("left", BBox(0.10, 0.05, 0.40, 0.12), band=0, column=0, parsed=parsed),
                prose("right", BBox(0.50, 0.05, 0.90, 0.12), band=0, column=1, parsed=parsed)]

    def test_each_part_at_the_pages_width_and_gap(self) -> None:
        html = body_of(render(document(self.zones(True))))
        assert 'class="band" style="column-gap:0' in html
        # The row runs 0.10 to 0.90: the left part 0.30 of it, then 0.10.
        assert "flex:0 0 37.50%;box-sizing:border-box;margin-right:12.50%" in html
        assert "flex:0 0 50.00%;box-sizing:border-box;margin-right:0.00%" in html

    def test_today_keeps_its_shares(self) -> None:
        html = body_of(render(document(self.zones(False))))
        assert "column-gap:0" not in html and "flex:50.0 1 0" in html


LINE = "A line the page prints once and we draw it once"


def drawn_lines(html: str, first: str) -> int:
    """How many lines the block starting `first` is drawn in, in Chrome."""
    seen = project(html, width=1000, detail=True, label="fit")
    return next(block.lines for block in seen.blocks if block.text.startswith(first))


class TestEveryLineAsPrinted:
    """`_lines` and `FIT_JS`: a parsed block held to as many lines as the
    page prints it in, its type brought down until it takes no more."""

    def placed(self, *lines: tuple[str, BBox]) -> Zone:
        zone = prose(lines[0][0], lines[0][1])
        zone.blocks[0].lines = [cell(text, ENGINE, box) for text, box in lines]
        return zone

    def test_a_block_is_marked_with_its_printed_lines(self) -> None:
        zone = self.placed(("one", BBox(0.1, 0.10, 0.9, 0.112)), ("two", BBox(0.1, 0.13, 0.9, 0.142)))
        html = render(document([zone]))
        assert '<span data-lines="2">' in body_of(html)
        assert FIT_JS in html

    def test_a_block_with_a_line_the_page_does_not_place_is_not(self) -> None:
        """c0522's conditions, a paragraph the parser gave as one entry."""
        zone = self.placed(("one", BBox(0.1, 0.10, 0.9, 0.112)))
        zone.blocks[0].lines.append(cell("two", engine=ENGINE))
        assert "data-lines=" not in body_of(render(document([zone])))

    def test_a_block_with_two_printed_lines_in_one_entry_is_not(self) -> None:
        """c0545's headline: two printed lines the parser gave as one
        entry, its box 1.8 of its size tall — held to one line, it was
        drawn on one, smaller than printed."""
        line = "Active Week at Netherby Baths"
        assert 'data-lines="1"' in body_of(render(document(
            [self.placed((line, BBox(0.1, 0.10, 0.9, 0.113)))])))
        assert "data-lines=" not in body_of(render(document(
            [self.placed((line, BBox(0.1, 0.10, 0.9, 0.118)))])))

    def test_today_no_block_is_marked(self) -> None:
        html = render(document([prose("one", BBox(0.1, 0.10, 0.9, 0.20), parsed=False)]))
        assert "data-lines" not in html and FIT_JS not in html

    def test_a_line_printed_once_is_drawn_once(self) -> None:
        """Its box as wide as its ink, the type a little wider than the
        page's: drawn in two lines without the fit, in one with it."""
        html = render(document([self.placed((LINE, BBox(0.1, 0.10, 0.29, 0.112)))],
                               page_px=1000))
        assert drawn_lines(html.replace(FIT_JS, ""), "A line") == 2
        assert drawn_lines(html, "A line") == 1


def words(count: int) -> str:
    return " ".join(["words"] * count)


class TestThePageHoldsItsHeight:
    """`HEIGHT_JS`, spec 0029: a row run past its slot takes its overflow
    out of the room under it before it pushes anything down, the page's
    foot is what is left of its height, and the type comes down only where
    the page would still grow."""

    def page(self, *zones: tuple[str, BBox]) -> str:
        return render(document([prose(text, box, band=at)
                                for at, (text, box) in enumerate(zones)], page_px=1000))

    @staticmethod
    def seen(html: str) -> dict[str, tuple[float, float]]:
        """Each block's ink top and size, by its first word."""
        return {block.text.split()[0]: (block.ink[1], block.font_px)
                for block in project(html, width=1000, label="budget").blocks}

    def test_the_room_below_takes_the_overflow(self) -> None:
        """`one` runs some 80 px past the 100 to `two`; `two`'s 400 take it,
        and `three` is drawn where the page prints it."""
        boxes = (BBox(0.1, 0.10, 0.9, 0.12), BBox(0.1, 0.20, 0.9, 0.22),
                 BBox(0.1, 0.60, 0.9, 0.62))
        held = self.page(("one " + words(300), boxes[0]), ("two", boxes[1]),
                         ("three", boxes[2]))
        printed = self.seen(self.page(("one", boxes[0]), ("two", boxes[1]),
                                      ("three", boxes[2])))
        assert self.seen(held)["three"][0] == pytest.approx(printed["three"][0], abs=1)
        assert self.seen(held.replace(HEIGHT_JS, ""))["three"][0] > printed["three"][0] + 40
        assert project(held, width=1000, label="budget").height == 1000

    def test_the_type_comes_down_where_nothing_under_it_can(self) -> None:
        """`one`, last on the page, runs past what is left of the page below it."""
        html = self.page(("one " + words(250), BBox(0.1, 0.90, 0.9, 0.92)))
        assert self.seen(html)["one"][1] < 10
        assert project(html, width=1000, label="budget").height == 1000

    def test_type_that_cannot_fit_at_the_floor_is_left_as_it_was(self) -> None:
        html = self.page(("one " + words(600), BBox(0.1, 0.90, 0.9, 0.92)))
        assert self.seen(html)["one"][1] == 10
        assert project(html, width=1000, label="budget").height > 1000

    def test_a_short_page_takes_the_rest_as_its_foot(self) -> None:
        html = self.page(("one", BBox(0.1, 0.10, 0.9, 0.12)))
        assert project(html, width=1000, label="budget").height == 1000

    def test_today_no_page_is_budgeted(self) -> None:
        html = render(document([prose("one", BBox(0.1, 0.10, 0.9, 0.20), parsed=False)],
                               page_px=1000))
        assert HEIGHT_JS not in html and "data-height" not in html and "data-slot" not in html


class TestPartsThePageSetsBesideOneAnother:
    """`_lanes_of_run`, spec 0030, 1a: rows `_nested` joins that the page
    sets apart across are drawn side by side, each lane as wide as the
    page gives it; a row above every other lane stays a row of its own."""

    def zones(self, parsed: bool = True) -> list[Zone]:
        return [prose("left", BBox(0.05, 0.10, 0.45, 0.20), band=1, parsed=parsed),
                prose("right", BBox(0.55, 0.12, 0.95, 0.20), band=2, parsed=parsed)]

    def test_they_are_drawn_side_by_side(self) -> None:
        html = body_of(render(document(self.zones())))
        assert 'class="columns"' in html and 'class="nest"' not in html
        assert html.index('class="columns"') < html.index(">left<") < html.index(">right<")

    def test_today_they_are_drawn_as_before(self) -> None:
        assert 'class="columns"' not in body_of(render(document(self.zones(parsed=False))))

    def test_a_row_above_the_other_lanes_is_its_own_row(self) -> None:
        """c0218's `Rx` over the patient's fields: in the left lane, its
        height pushed that lane alone."""
        zones = [prose("title", BBox(0.05, 0.02, 0.30, 0.08), band=0), *self.zones()]
        html = body_of(render(document(zones)))
        assert html.index(">title<") < html.index('class="columns"') < html.index(">left<")


class TestAPictureInsideItsText:
    """`_insets`, spec 0030, 1b: a picture the page sets inside a prose
    Zone, beside its lines, is drawn at the start of the line it stands
    beside; at a paragraph's top and beside two lines or more, it is the
    paragraph's first letter."""

    def page(self, picture: BBox, *lines: tuple[str, BBox], parsed: bool = True) -> str:
        zone = prose(lines[0][0], BBox(0.10, 0.10, 0.90, 0.30), band=0, parsed=parsed)
        zone.blocks[0].lines = [cell(text, ENGINE if parsed else "fixture", box)
                                for text, box in lines]
        figure = Zone(kind=Kind.FIGURE, bbox=picture, complete=True, band=1,
                      pixels="AAAA", graphic_kind="logo")
        return body_of(render(document([zone, figure])))

    def test_an_icon_is_drawn_beside_its_line(self) -> None:
        html = self.page(BBox(0.10, 0.10, 0.12, 0.12),
                         ("Accessible entrance", BBox(0.14, 0.105, 0.60, 0.115)))
        assert html.index('class="inset"') < html.index("Accessible")
        assert "<figure" not in html and "capped" not in html

    def test_a_letter_beside_two_lines_is_the_first_letter(self) -> None:
        """c0399's `E`, the parser reading it into `Every`."""
        html = self.page(BBox(0.10, 0.10, 0.14, 0.16),
                         ("Every business", BBox(0.15, 0.10, 0.90, 0.12)),
                         ("makes something", BBox(0.15, 0.13, 0.90, 0.15)),
                         ("and sells it", BBox(0.10, 0.17, 0.90, 0.19)))
        assert 'class="capped"' in html and "Every business" in html

    def test_today_it_is_drawn_as_its_own_row(self) -> None:
        html = self.page(BBox(0.10, 0.10, 0.12, 0.12),
                         ("Accessible entrance", BBox(0.14, 0.105, 0.60, 0.115)), parsed=False)
        assert 'class="inset"' not in html


class TestSpacingAsPrinted:
    """Spec 0030, step 2: on a page drawn top-down, a part's last block
    draws no margin below it, a Title's gap and a block's leading are the
    page's."""

    def test_a_parts_last_block_draws_no_margin_below(self) -> None:
        css = "section.zone > :last-child, section.zone > .zone-body > :last-child"
        assert css in render(document([prose("one", BBox(0.1, 0.10, 0.9, 0.20))]))
        assert css not in render(document([prose("one", BBox(0.1, 0.10, 0.9, 0.20),
                                                 parsed=False)]))

    def test_the_gap_under_a_title_is_the_pages(self) -> None:
        """Title ink at 100, first line at 140: 40 px less what the Title's
        line box (0.95 × 10 px × 1.17) and the paragraph (0.31 × 10 px)
        draw round their ink — 25.8 px."""
        zone = prose("Body", BBox(0.1, 0.10, 0.9, 0.20), title="Heading")
        zone.blocks[0].lines = [cell("Body", ENGINE, BBox(0.1, 0.14, 0.9, 0.15))]
        assert re.search(r'<h2 class="zone-title" style="[^"]*padding-bottom:26px',
                         body_of(render(document([zone]))))

    def test_a_blocks_leading_is_its_printed_pitch(self) -> None:
        zone = prose("one", BBox(0.1, 0.10, 0.9, 0.20))
        zone.blocks[0].lines = [cell("one", ENGINE, BBox(0.1, 0.100, 0.9, 0.110)),
                                cell("two", ENGINE, BBox(0.1, 0.118, 0.9, 0.128))]
        assert "line-height:18.0px" in body_of(render(document([zone])))

    def test_a_title_is_held_to_the_lines_the_page_prints_it_in(self) -> None:
        # Spec 0030, step 3: c0529's `SISKIN TURNS FIVE`, one line.
        zone = prose("Body", BBox(0.1, 0.10, 0.9, 0.20), title="Heading")
        zone.title_lines = 1
        assert '<span data-lines="1">Heading</span></h2>' in body_of(render(document([zone])))
        zone.title_lines = None
        assert ">Heading</h2>" in body_of(render(document([zone])))
