"""The page's skeleton, top-down — spec 0025, step 2 (`doc_to_html.skeleton`),
the page laid out from it, step 3 (`adapter.laid_out`), and a grid read
as a table, step 4 (`parser_first.with_grids`, `readable`), and one size
per role in a table, step 5 (`parser_first.table_sizes`).

Each rule on a small page of the parser's blocks, boxes on 0-1 of a
1000 x 1000 picture, a line 20 px tall; each test fails without its rule.
"""

from __future__ import annotations

import re

from doc_to_html.adapter import Region, _union, laid_out, regions_of
from doc_to_html.ir import (BBox, Cell, Document, Flow, Furniture, Kind, Look, Region as IRRegion,
                            Reading, Row, RowRole, Source, Zone)
from doc_to_html.parser_first import readable, table_sizes, with_grids
from doc_to_html.render import render
from doc_to_html.skeleton import Part, _loose, check, skeleton


def block(index: int, box: tuple[float, float, float, float], label: str = "text",
          content: str = "words") -> Region:
    return Region(index, label, BBox(*box), "" if label == "image" else content)


def parts(root: Part, kind: str) -> list[tuple[int, ...]]:
    return [p.blocks for p in root.walk() if p.kind == kind]


class TestTheOrderChoosesTheCut:
    def test_two_columns_read_column_by_column_are_columns_not_rows(self) -> None:
        # Two gaps across (40 and 50 px) line up in both columns and are
        # wider than the gutter (20 px); the order reads each column through.
        spans = [((0.10, 0.13), (0.12, 0.16)), ((0.20, 0.22), (0.22, 0.25)),
                 ((0.30, 0.32), (0.33, 0.36))]
        left = [block(i, (0.05, l[0], 0.49, l[1])) for i, (l, _) in enumerate(spans)]
        right = [block(3 + i, (0.51, r[0], 0.95, r[1])) for i, (_, r) in enumerate(spans)]
        root = skeleton(left + right)
        assert (0, 1, 2, 3, 4, 5) in parts(root, "columns")
        assert {(0, 1, 2), (3, 4, 5)} <= set(parts(root, "rows"))

    def test_label_value_rows_read_across_are_never_a_column_of_labels(self) -> None:
        # Rows a third of a line into each other, past `SLIVER`, so no gap
        # across; read label, value, label, value.
        regions = []
        for row in range(3):
            top = 0.1 + 0.02 * row
            regions += [block(2 * row, (0.05, top, 0.2, top + 0.03)),
                        block(2 * row + 1, (0.3, top, 0.6, top + 0.03))]
        root = skeleton(regions)
        assert not parts(root, "columns")
        assert [p.note for p in root.walk() if p.kind == "flat"] == [
            "no cut: down against the order (3 > 0)"]

    def test_rows_of_fields_with_gaps_between_them_are_a_grid(self) -> None:
        regions = []
        for row in range(3):
            top = 0.1 + 0.05 * row
            regions += [block(2 * row, (0.05, top, 0.2, top + 0.02)),
                        block(2 * row + 1, (0.3, top, 0.6, top + 0.02))]
        root = skeleton(regions)
        assert parts(root, "grid") == [(0, 1, 2, 3, 4, 5)]


def item(first: int, left: float, tops: list[float]) -> list[Region]:
    """One block a line, each 20 px tall, at these tops, in a lane 400 px wide."""
    return [block(first + n, (left, top, left + 0.4, top + 0.02)) for n, top in enumerate(tops)]


class TestRowsOfItems:
    """Spec 0027, cause 1: a grid of items no box is drawn round, read
    column by column, is rows of items; nothing else is."""

    def test_rows_of_items_read_column_by_column_are_rows(self) -> None:
        # c0384: four questions, two a row, 60 px between the rows and 15 px
        # at most inside a question; read 1, 3, then 2, 4.
        first, third = [0.10, 0.135, 0.165, 0.19], [0.27, 0.305, 0.335, 0.36]
        regions = (item(0, 0.05, first) + item(4, 0.05, third)
                   + item(8, 0.55, first[:2]) + item(10, 0.55, third[:2]))
        root = skeleton(regions)
        assert parts(root, "columns") == [(0, 1, 2, 3, 8, 9), (4, 5, 6, 7, 10, 11)]
        assert all(p.items for p in root.walk() if p.kind == "columns")

    def test_two_columns_of_paragraphs_sharing_one_gap_stay_columns(self) -> None:
        # Each column's paragraphs 10 px apart; one of those gaps runs
        # through both columns by chance, no wider than the rest.
        text = "one\ntwo\nthree"
        left = [(0.10, 0.15), (0.16, 0.21), (0.22, 0.27), (0.28, 0.33),
                (0.34, 0.39), (0.40, 0.45), (0.46, 0.51), (0.52, 0.57)]
        right = [(0.10, 0.19), (0.20, 0.26), (0.27, 0.33), (0.34, 0.38),
                 (0.39, 0.44), (0.45, 0.50), (0.51, 0.57)]
        regions = [block(0, (0.05, 0.03, 0.95, 0.05))]
        regions += [block(1 + n, (0.05, t, 0.48, b), content=text) for n, (t, b) in enumerate(left)]
        regions += [block(9 + n, (0.52, t, 0.95, b), content=text) for n, (t, b) in enumerate(right)]
        root = skeleton(regions)
        assert tuple(range(1, 16)) in parts(root, "columns")
        assert not any(p.items for p in root.walk())

    def test_a_row_of_items_is_never_a_grid(self) -> None:
        # c0585: four cards, two a row, their lines level across the row;
        # read column by column. Each row of two cards is not a table.
        first, third = [0.10, 0.13, 0.16, 0.19], [0.27, 0.30, 0.33, 0.36]
        regions = (item(0, 0.05, first) + item(4, 0.05, third)
                   + item(8, 0.55, first) + item(12, 0.55, third))
        root = skeleton(regions)
        assert parts(root, "columns") == [(0, 1, 2, 3, 8, 9, 10, 11),
                                          (4, 5, 6, 7, 12, 13, 14, 15)]
        assert not parts(root, "grid")

    def test_a_grid_of_fields_under_a_heading_stays_a_grid(self) -> None:
        # c0493: two rows of two fields, a label over its value, read
        # column by column: a field's size, so a form's grid, not items.
        regions = [block(0, (0.05, 0.03, 0.95, 0.05))]
        regions += item(1, 0.05, [0.10, 0.125, 0.175, 0.20]) + item(5, 0.55, [0.10, 0.125,
                                                                              0.175, 0.20])
        root = skeleton(regions)
        assert parts(root, "grid") == [(1, 2, 3, 4, 5, 6, 7, 8)]


def fields(first: int, tops: tuple[float, ...], order: tuple[int, ...]
           ) -> list[Region]:
    """Rows of three fields, a block each, at these tops; numbered in `order`
    (the parser's), row by row, left to right."""
    spots = [(top, left) for top in tops for left in (0.36, 0.56, 0.76)]
    return [block(first + n, (left, top, left + 0.12, top + 0.02))
            for n, (top, left) in zip(order, spots)]


class TestAGridOfFieldsIsOneGrid:
    """Spec 0028, class 4: a form's fields, rows of labels and values the
    page sets on shared columns, are one grid whichever way the parser's
    order cut them."""

    def test_rows_cut_differently_by_the_order_are_one_grid(self) -> None:
        # c0493's six dates under their labels: the first two rows read
        # label, label, value, label, value, value; the last two read the
        # first column down, then the rest. Cut into a row of labels, a row
        # of values and a third part cut down, its first column apart.
        regions = [block(0, (0.36, 0.20, 0.80, 0.24))]
        regions += fields(1, (0.29, 0.32), (0, 1, 3, 2, 4, 5))
        regions += fields(7, (0.36, 0.39), (0, 2, 3, 1, 5, 4))
        regions += [block(13, (0.36, 0.47, 0.66, 0.50))]
        root = skeleton(regions)
        (grid,) = [p for p in root.walk() if p.kind == "grid"]
        assert grid.blocks == tuple(range(1, 13))
        assert [row.blocks for row in grid.children] == [
            (1, 2, 4), (3, 5, 6), (7, 9, 10), (8, 11, 12)]

    def test_a_heading_over_the_fields_and_a_line_under_them_are_not_in_it(self) -> None:
        regions = [block(0, (0.36, 0.25, 0.50, 0.27))]
        regions += fields(1, (0.29, 0.32), (0, 1, 3, 2, 4, 5))
        regions += fields(7, (0.36, 0.39), (0, 2, 3, 1, 5, 4))
        regions += [block(13, (0.36, 0.42, 0.45, 0.44))]
        root = skeleton(regions)
        assert parts(root, "grid") == [tuple(range(1, 13))]

    def test_two_columns_of_lines_one_running_on_are_no_grid(self) -> None:
        # c0124, c0522: the left column's lines level with the right's, and
        # one more under them; drawn as rows, its last line went across the
        # page. A grid opens and closes on a row of two cells.
        regions = [block(0, (0.05, 0.10, 0.30, 0.12)), block(1, (0.05, 0.13, 0.30, 0.15)),
                   block(2, (0.05, 0.16, 0.30, 0.18)),
                   block(3, (0.60, 0.10, 0.80, 0.12)), block(4, (0.60, 0.13, 0.80, 0.15))]
        assert not parts(skeleton(regions), "grid")

    def test_two_columns_of_paragraphs_level_at_the_top_are_no_grid(self) -> None:
        # Their first lines level; the right one runs on past the left's
        # second paragraph's top.
        regions = [block(0, (0.05, 0.10, 0.45, 0.15)), block(1, (0.05, 0.16, 0.45, 0.21)),
                   block(2, (0.55, 0.10, 0.95, 0.19)), block(3, (0.55, 0.20, 0.95, 0.25))]
        assert not parts(skeleton(regions), "grid")


class TestDrawnBoxes:
    def test_a_box_drawn_round_two_blocks_is_one_part(self) -> None:
        regions = [block(0, (0.05, 0.1, 0.45, 0.3)),
                   block(1, (0.6, 0.1, 0.9, 0.12)), block(2, (0.6, 0.2, 0.9, 0.22))]
        root = skeleton(regions, [BBox(0.55, 0.08, 0.95, 0.25)])
        assert parts(root, "box") == [(1, 2)]

    def test_a_legend_on_the_frames_top_edge_is_inside_it(self) -> None:
        # c0093's SIGN HERE: its centre just above the frame's top rule.
        regions = [block(0, (0.08, 0.19, 0.3, 0.21)), block(1, (0.08, 0.25, 0.9, 0.27)),
                   block(2, (0.08, 0.35, 0.9, 0.37)), block(3, (0.08, 0.7, 0.9, 0.72))]
        root = skeleton(regions, [BBox(0.05, 0.2005, 0.95, 0.6)])
        assert parts(root, "box") == [(0, 1, 2)]

    def test_a_frame_round_every_block_is_the_pages_one_part(self) -> None:
        regions = [block(0, (0.1, 0.1, 0.8, 0.12)), block(1, (0.1, 0.2, 0.8, 0.22))]
        root = skeleton(regions, [BBox(0.05, 0.05, 0.85, 0.3)])
        assert parts(root, "box") == [(0, 1)]

    def cards(self) -> tuple[list[Region], list[BBox]]:
        # c0427's cards: three side by side, 9 px apart, under half a line.
        regions, drawn = [], []
        for n, left in enumerate((0.05, 0.359, 0.668)):
            regions += [block(2 * n, (left + 0.02, 0.12, left + 0.25, 0.14)),
                        block(2 * n + 1, (left + 0.02, 0.18, left + 0.25, 0.22))]
            drawn.append(BBox(left, 0.1, left + 0.3, 0.3))
        return regions, drawn

    def test_cards_set_closer_than_a_gutter_are_parted(self) -> None:
        regions, drawn = self.cards()
        root = skeleton(regions, drawn)
        assert parts(root, "box") == [(0, 1), (2, 3), (4, 5)]
        assert parts(root, "columns") == [(0, 1, 2, 3, 4, 5)]

    def test_the_outline_of_the_cards_is_no_box(self) -> None:
        # The cards traced as one box round them all: the page draws no such box.
        regions, drawn = self.cards()
        root = skeleton(regions, drawn + [BBox(0.05, 0.1, 0.968, 0.3)])
        assert parts(root, "box") == [(0, 1), (2, 3), (4, 5)]

    def test_the_outline_of_a_row_of_field_boxes_is_cut_as_one_and_not_drawn(self) -> None:
        # Spec 0027, cause 4: c0153's two field boxes, a value in each, also
        # found as one frame across the row; the page draws two boxes.
        regions = [block(0, (0.03, 0.15, 0.28, 0.17)), block(1, (0.66, 0.15, 0.85, 0.17)),
                   block(2, (0.04, 0.185, 0.22, 0.215)), block(3, (0.67, 0.185, 0.86, 0.215))]
        fields = [BBox(0.028, 0.179, 0.644, 0.228), BBox(0.664, 0.179, 0.972, 0.228)]
        root = skeleton(regions, fields + [BBox(0.028, 0.179, 0.972, 0.228)])
        (row,) = [p for p in root.walk() if p.kind == "box"]
        assert row.blocks == (2, 3) and row.drawn is None


class TestLiftingIsALastResort:
    def test_a_full_width_line_under_a_row_is_its_own_row(self) -> None:
        # c0514: the certificate number under the date, seal and signature.
        regions = [block(0, (0.2, 0.7, 0.33, 0.8), content="12 September\nDate"),
                   block(1, (0.45, 0.7, 0.55, 0.8), "image"),
                   block(2, (0.64, 0.7, 0.82, 0.8), content="Name\nDirector"),
                   block(3, (0.2, 0.84, 0.8, 0.86))]
        root = skeleton(regions)
        assert parts(root, "columns") == [(0, 1, 2)]
        assert [c.blocks for c in root.children[0].children] == [(0, 1, 2), (3,)]

    def test_a_caption_is_never_lifted_into_another_column_than_its_figure(self) -> None:
        # c0541: the caption under the chart is read after the sidebar's
        # first block; lifted to that side it would leave its chart.
        regions = [block(0, (0.05, 0.1, 0.6, 0.4), "chart"),
                   block(1, (0.7, 0.1, 0.95, 0.12)),
                   block(2, (0.05, 0.42, 0.9, 0.44), "figure_title"),
                   block(3, (0.7, 0.15, 0.95, 0.17))]
        root = skeleton(regions)
        assert [c.blocks for c in root.children[0].children] == [(0, 1, 3), (2,)]

    def test_a_block_under_both_columns_is_a_row_under_them_whatever_the_order(self) -> None:
        # Spec 0028: c0347's closing paragraph, the width of both columns
        # under them, read before the right one's last lines; lifted into
        # the right lane, it was drawn there at half its width.
        regions = [block(0, (0.05, 0.10, 0.45, 0.20), content="a\nb"),
                   block(1, (0.05, 0.22, 0.45, 0.40), content="a\nb"),
                   block(2, (0.55, 0.10, 0.95, 0.25), content="a\nb"),
                   block(3, (0.05, 0.50, 0.95, 0.52)),
                   block(4, (0.55, 0.27, 0.95, 0.45), content="a\nb")]
        root = skeleton(regions)
        assert [c.blocks for c in root.children[0].children] == [(0, 1, 2, 4), (3,)]
        assert parts(root, "columns") == [(0, 1, 2, 4)]

    def test_a_figure_wider_than_its_column_beside_the_other_is_lifted(self) -> None:
        # The right column's lines run beside the figure, set in past it.
        regions = [block(0, (0.05, 0.10, 0.45, 0.20), content="a\nb"),
                   block(1, (0.05, 0.22, 0.60, 0.40), "image"),
                   block(2, (0.55, 0.10, 0.95, 0.26), content="a\nb"),
                   block(3, (0.65, 0.28, 0.95, 0.40), content="a\nb")]
        root = skeleton(regions)
        (lifted,) = [p for p in root.walk() if p.lifted]
        assert lifted.lifted == (1,)
        assert [c.blocks for c in lifted.children] == [(0, 1), (2, 3)]


class TestASliver:
    def test_a_footer_line_a_tall_box_runs_into_is_its_own_row(self) -> None:
        # c0197: the table's box 0.15 of a line into its two footer parts;
        # with no gap across, the right part was a lane beside the table.
        regions = [block(0, (0.05, 0.1, 0.95, 0.803), "table"),
                   block(1, (0.05, 0.8, 0.3, 0.82), "footer"),
                   block(2, (0.7, 0.8, 0.95, 0.82), "footer")]
        root = skeleton(regions)
        assert [c.blocks for c in root.children[0].children] == [(0,), (1, 2)]
        assert parts(root, "columns") == [(1, 2)]

    def test_boxes_a_line_deep_into_each_other_are_not_rows(self) -> None:
        regions = [block(0, (0.05, 0.1, 0.95, 0.81), "table"),
                   block(1, (0.05, 0.8, 0.3, 0.82), "footer"),
                   block(2, (0.7, 0.8, 0.95, 0.82), "footer")]
        assert (0,) not in [c.blocks for c in skeleton(regions).children[0].children]


class TestThePagesEdges:
    def test_a_page_number_set_with_the_header_is_its_top_row(self) -> None:
        regions = [block(0, (0.05, 0.02, 0.3, 0.04), "header"),
                   block(1, (0.9, 0.02, 0.95, 0.04), "number"),
                   block(2, (0.05, 0.1, 0.95, 0.12)), block(3, (0.05, 0.2, 0.95, 0.22))]
        root = skeleton(regions)
        assert [c.blocks for c in root.children] == [(0, 1), (2, 3)]


class TestNoCutThroughADrawnLine:
    """Spec 0028: c0427's cards, each a rule drawn between its description
    and its CODE, SIZE and FINISH, cut down by the parser's order."""

    RULE = BBox(0.10, 0.32, 0.40, 0.321)

    def card(self) -> list[Region]:
        # Read CODE, description, SIZE, title, FINISH, picture: the cut
        # down sets nothing against that order.
        return [block(0, (0.10, 0.33, 0.15, 0.36)), block(1, (0.10, 0.24, 0.30, 0.31)),
                block(2, (0.17, 0.33, 0.25, 0.36)), block(3, (0.10, 0.21, 0.20, 0.23)),
                block(4, (0.33, 0.33, 0.40, 0.39)), block(5, (0.34, 0.21, 0.38, 0.29), "image")]

    def test_a_line_across_both_columns_makes_the_card_rows(self) -> None:
        assert skeleton(self.card()).children[0].kind == "columns"
        root = skeleton(self.card(), rules=[self.RULE])
        assert root.children[0].kind == "rows"
        assert [c.blocks for c in root.children[0].children] == [(1, 3, 5), (0, 2, 4)]

    def test_a_line_under_one_side_s_picture_parts_the_card_too(self) -> None:
        # The Dutch hoe card: the line parts the words from the fields and
        # runs under the picture.
        regions = [block(0, (0.10, 0.21, 0.20, 0.23)), block(1, (0.10, 0.24, 0.28, 0.30)),
                   block(2, (0.10, 0.33, 0.25, 0.36)), block(3, (0.32, 0.215, 0.38, 0.30), "image")]
        assert skeleton(regions).children[0].kind == "columns"
        root = skeleton(regions, rules=[self.RULE])
        assert [c.blocks for c in root.children[0].children] == [(0, 1, 3), (2,)]

    def test_a_line_through_a_block_parts_nothing(self) -> None:
        # Two tables side by side, one rule of each found as one line.
        regions = [block(0, (0.05, 0.1, 0.45, 0.5), "table"),
                   block(1, (0.55, 0.1, 0.95, 0.5), "table")]
        root = skeleton(regions, rules=[BBox(0.05, 0.3, 0.95, 0.301)])
        assert root.children[0].kind == "columns"

    def test_a_line_through_two_drawn_boxes_parts_neither(self) -> None:
        # c0096's two checklist cards, a rule under each item at the same
        # height in both, found as one line across the gap between them.
        regions = []
        for n, left in enumerate((0.05, 0.55)):
            regions += [block(2 * n, (left, 0.10, left + 0.3, 0.12)),
                        block(2 * n + 1, (left, 0.16, left + 0.3, 0.18))]
        cards = [BBox(0.03, 0.08, 0.48, 0.20), BBox(0.53, 0.08, 0.98, 0.20)]
        root = skeleton(regions, cards, rules=[BBox(0.04, 0.14, 0.97, 0.141)])
        assert root.children[0].kind == "columns"

    def test_a_drawn_box_s_edges_are_no_line(self) -> None:
        # c0427's row of cards: their bottom edges, 9 px apart, one line.
        cards = [BBox(0.03, 0.2, 0.25, 0.436), BBox(0.26, 0.2, 0.49, 0.436)]
        edge = BBox(0.03, 0.435, 0.49, 0.436)
        assert _loose([edge], cards, (1000, 1000), 20.0) == []
        assert _loose([self.RULE], cards, (1000, 1000), 20.0) == [(False, self.RULE)]


class TestTheCheck:
    def test_parts_overlapping_on_their_blocks_are_kept_flat(self) -> None:
        regions = [block(0, (0.1, 0.1, 0.5, 0.3)), block(1, (0.4, 0.2, 0.9, 0.4))]
        boxes = {r.index: r.box for r in regions}
        rows = Part("rows", BBox(0.1, 0.1, 0.9, 0.4), (0, 1),
                    [Part("block", boxes[0], (0,)), Part("block", boxes[1], (1,))])
        root = check(Part("page", rows.box, (0, 1), [rows]), regions, boxes, {})
        assert root.children[0].kind == "flat"
        assert root.children[0].note == "check: two parts overlap"


# ---- step 3: laid out from the skeleton (`adapter.laid_out`) ----------------------

def raw(index: int, box: tuple[float, float, float, float], label: str = "text",
        content: str = "words") -> dict[str, object]:
    return {"index": index, "label": label, "content": "" if label == "image" else content,
            "bbox_2d": [round(v * 1000) for v in box]}


def laid(entries: list[dict[str, object]], drawn: list[BBox] = ()) -> tuple[Document, list]:
    regions = regions_of(entries)
    source = Source(path="page.png", sha256="0", width=1000, height=1000)
    return laid_out(entries, skeleton(regions, drawn), source, drawn)


class TestLaidOutFromTheSkeleton:
    def test_a_lane_holding_several_zones_is_a_banded_columns_region(self) -> None:
        entries = [raw(0, (0.05, 0.10, 0.30, 0.12), "paragraph_title", "LEFT"),
                   raw(1, (0.05, 0.30, 0.30, 0.50), "image"),
                   raw(2, (0.40, 0.10, 0.95, 0.12), "paragraph_title", "RIGHT"),
                   raw(3, (0.40, 0.35, 0.95, 0.60), "image")]
        document, _ = laid(entries)
        (lanes,) = [r for r in document.regions if r.flow is Flow.COLUMNS]
        assert lanes.banded and lanes.splits == (0.4,)
        bands = [(z.band, z.column) for z in document.zones]
        assert bands == sorted(bands) and len({b for b, _ in bands}) == 4

    def test_a_drawn_box_is_not_one_zone_across_a_picture(self) -> None:
        # c0511's stub: its card rule joined the times above the barcode to
        # the number under it, and the Zone was drawn beside the barcode.
        entries = [raw(0, (0.05, 0.10, 0.25, 0.12), content="Doors open"),
                   raw(1, (0.05, 0.13, 0.25, 0.15), content="6.30 pm"),
                   raw(2, (0.05, 0.20, 0.25, 0.30), "image"),
                   raw(3, (0.05, 0.31, 0.25, 0.33), content="0048213"),
                   raw(4, (0.40, 0.10, 0.95, 0.12), content="Main")]
        document, _ = laid(entries, [BBox(0.03, 0.08, 0.30, 0.40)])
        texts = [" ".join(c.text for b in z.blocks for c in b.lines) for z in document.zones]
        assert "0048213" in texts and not any("6.30 pm" in t and "0048213" in t for t in texts)

    def test_a_box_round_a_banded_region_frames_every_zone_in_it(self) -> None:
        entries = [raw(0, (0.10, 0.10, 0.40, 0.12), "paragraph_title", "A"),
                   raw(1, (0.10, 0.20, 0.40, 0.40), "image"),
                   raw(2, (0.50, 0.10, 0.90, 0.12), "paragraph_title", "B"),
                   raw(3, (0.50, 0.20, 0.90, 0.40), "image")]
        # The left lane's own box is inside the frame, as c0511's stub is
        # inside its ticket: every Zone is framed by the outer box first,
        # and the left lane's by its own box inside it (spec 0028).
        frame, own = BBox(0.05, 0.05, 0.95, 0.45), BBox(0.08, 0.08, 0.42, 0.42)
        document, frames = laid(entries, [frame, own])
        assert [r.banded for r in document.regions if r.flow is Flow.COLUMNS] == [True]
        left = [z.bbox is not None and z.bbox.right < 0.45 for z in document.zones]
        assert frames == [(frame, own) if inside else (frame,) for inside in left]


class TestALiftedBlockSetsNoLaneEdge:
    def test_the_split_is_where_the_lane_s_own_blocks_begin(self) -> None:
        # Spec 0028: c0317's closing line, under both columns and read before
        # the right one's last lines, lifted into the right lane: the lane
        # began at the page's margin and the columns were drawn in steps.
        entries = [raw(0, (0.05, 0.10, 0.30, 0.12), "paragraph_title", "LEFT"),
                   raw(1, (0.05, 0.30, 0.30, 0.50), "image"),
                   raw(2, (0.55, 0.10, 0.95, 0.12), "paragraph_title", "RIGHT"),
                   raw(3, (0.05, 0.65, 0.70, 0.67), content="Yours sincerely"),
                   raw(4, (0.55, 0.35, 0.95, 0.60), "image")]
        boxes = {e["index"]: BBox(*(v / 1000 for v in e["bbox_2d"])) for e in entries}

        def rows(*blocks: int) -> Part:
            return Part("rows", _union([boxes[i] for i in blocks]), blocks,
                        [Part("block", boxes[i], (i,)) for i in blocks])
        left, right = rows(0, 1), rows(2, 3, 4)
        columns = Part("columns", _union([left.box, right.box]), (0, 1, 2, 3, 4),
                       [left, right], note="lifted [3]", lifted=(3,))
        source = Source(path="page.png", sha256="0", width=1000, height=1000)
        document, _ = laid_out(entries, Part("page", columns.box, columns.blocks, [columns]),
                               source)
        (lanes,) = [r for r in document.regions if r.flow is Flow.COLUMNS]
        assert lanes.splits == (0.55,)


class TestBandedIsWrittenOnlyWhereSet:
    def held(self, label: str, content: str) -> dict[str, tuple[int, int]]:
        entries = [raw(0, (0.05, 0.05, 0.95, 0.07), "paragraph_title", "HEAD"),
                   raw(1, (0.05, 0.10, 0.10, 0.16), "image"),
                   raw(2, (0.05, 0.10, 0.50, 0.30), label, content),
                   raw(3, (0.55, 0.10, 0.95, 0.30), "text", "beside")]
        document, _ = laid(entries)
        return {z.kind.value: (z.band, z.column) for z in document.zones[1:3]}

    def test_a_picture_inside_text_is_banded_under_it(self) -> None:
        # c0407's drop capital: banded where it stands, a column beside its
        # paragraph, the paragraph a word a line.
        places = self.held("text", "A paragraph round its drop capital")
        assert places["figure"][0] > places["prose"][0]

    def test_a_picture_inside_a_table_stays_where_it_stands(self) -> None:
        # c0008's number badges, moved under their table, scattered.
        places = self.held("table", "<table><tr><td>9</td><td>Total</td></tr></table>")
        assert places["figure"][0] == places["table"][0]

    def test_a_fill_round_a_banded_row_is_no_lane_s_own(self) -> None:
        # probe_datasheet: the header strip's VERIDIAN lane, inset from the
        # strip's left edge, pressed the title's lane to a word a line.
        entries = [raw(0, (0.05, 0.03, 0.20, 0.05), "header"),
                   raw(1, (0.05, 0.07, 0.45, 0.11), "paragraph_title"),
                   raw(2, (0.85, 0.09, 0.95, 0.11), "header"), raw(3, (0.05, 0.30, 0.95, 0.32))]
        document, _ = laid(entries, [BBox(0.0, 0.0, 1.0, 0.14)])
        assert any(r.banded for r in document.regions)
        ink = (11, 58, 91)
        for zone in document.zones[:3]:
            zone.fill = ink
            for line in (cell for b in zone.blocks for cell in b.lines):
                line.bbox = zone.bbox
        document.furniture = [Furniture("fill", BBox(0.0, 0.0, 1.0, 0.14), color=ink)]
        lanes = re.findall(r'class="lane" style="([^"]*)"', render(document))
        pads = [float(v) for style in lanes for padding in re.findall(r"padding:([^;]*)", style)
                for v in re.findall(r"(\d+)px", padding)]
        assert len(lanes) == 2 and max(pads, default=0) < 100

    def test_today_s_regions_are_written_as_before(self) -> None:
        source = Source(path="page.png", sha256="0", width=1000, height=1000)
        plain = Document(source=source, regions=[IRRegion(top=0.0, bottom=1.0)])
        assert "banded" not in plain.to_data()["regions"][0]
        banded = Document(source=source, regions=[
            IRRegion(top=0.0, bottom=1.0, flow=Flow.COLUMNS, splits=(0.5,), banded=True)])
        assert Document.from_json(banded.to_json()).regions[0].banded


# ---- step 4: a grid read as a table (`parser_first`, 3c) -------------------------

class TestAGridReadAsATable:
    fragments = [raw(0, (0.05, 0.10, 0.20, 0.12), content="Name"),
                 raw(1, (0.30, 0.10, 0.50, 0.12), content="Relationship"),
                 raw(2, (0.05, 0.13, 0.20, 0.15), content="Peter Whitlock"),
                 raw(3, (0.30, 0.13, 0.50, 0.15), content="Father"),
                 raw(4, (0.05, 0.30, 0.95, 0.32), content="Below")]

    def grid(self, content: str) -> dict[str, object]:
        return {"blocks": [0, 1, 2, 3], "bbox_2d": [50, 100, 500, 150], "content": content}

    def test_its_fragments_give_way_to_the_table_in_their_place(self) -> None:
        table = ("<table><tr><td>Name</td><td>Relationship</td></tr>"
                 "<tr><td>Peter Whitlock</td><td>Father</td></tr></table>")
        out = with_grids(self.fragments, [self.grid(table)])
        assert [(r["index"], r["label"]) for r in out] == [(4, "text"), (0, "table")]

    def test_a_table_dropping_a_word_keeps_the_fragments(self) -> None:
        # c0024: the header's exam number, dropped by the table mode.
        table = "<table><tr><td>Name</td><td>Relationship</td></tr></table>"
        assert with_grids(self.fragments, [self.grid(table)]) == self.fragments

    def test_a_table_of_more_rows_than_the_page_prints_lines_keeps_the_fragments(self) -> None:
        # c0045: two printed lines of fields read as three rows, the last
        # field set alone on a line the page does not print.
        table = ("<table><tr><td>Name</td><td>Relationship</td></tr>"
                 "<tr><td>Peter Whitlock</td><td></td></tr><tr><td></td><td>Father</td></tr></table>")
        assert with_grids(self.fragments, [self.grid(table)]) == self.fragments

    def test_a_grid_holding_a_picture_larger_than_a_mark_is_not_read(self) -> None:
        # c0012's signature beside its date; c0008's tick boxes are marks.
        regions = {r.index: r for r in regions_of(self.fragments + [
            raw(5, (0.60, 0.10, 0.62, 0.12), "image"), raw(6, (0.60, 0.20, 0.80, 0.25), "image")])}
        assert readable([0, 1, 5], regions, (1000, 1000))
        assert not readable([0, 1, 6], regions, (1000, 1000))

    def test_a_pictures_content_is_not_a_word_the_table_must_hold(self) -> None:
        fragments = self.fragments[:4] + [{**raw(5, (0.21, 0.10, 0.29, 0.15), "image"),
                                           "content": "```markdown\n\n```"}]
        table = ("<table><tr><td>Name</td><td>Relationship</td></tr>"
                 "<tr><td>Peter Whitlock</td><td>Father</td></tr></table>")
        grid = {"blocks": [0, 1, 2, 3, 5], "bbox_2d": [50, 100, 500, 150], "content": table}
        assert [r["label"] for r in with_grids(fragments, [grid])] == ["table"]


# ---- step 5: one size per role (`parser_first.table_sizes`, 3e) ------------------

class TestOneSizePerRoleInATable:
    def table(self, header: list[float | None], rows: list[list[float | None]]) -> Zone:
        def cells(sizes: list[float | None]) -> list[Cell]:
            return [Cell(readings=[Reading(engine="glm-ocr", text="x")],
                         look=None if size is None else Look(size=size))
                    for size in sizes]
        return Zone(kind=Kind.TABLE, rows=[Row(role=RowRole.HEADER, cells=cells(header))]
                    + [Row(role=RowRole.DATA, cells=cells(row)) for row in rows])

    def sizes(self, zone: Zone) -> list[list[float | None]]:
        table_sizes(Document(source=Source(path="p.png", sha256="0", width=1, height=1),
                             zones=[zone]))
        return [[c.look.size if c.look else None for c in row.cells] for row in zone.rows]

    def test_a_cell_off_its_column_is_drawn_at_the_column_s_size(self) -> None:
        # c0198's backordered row at 0.50 among rows at 1.00.
        zone = self.table([1.0, 1.0], [[1.0, 1.0], [0.5, 0.5], [1.0, 1.12], [None, 1.0]])
        assert self.sizes(zone)[1:] == [[1.0, 1.0]] * 4

    def test_a_header_too_short_for_its_columns_takes_the_role_s_size(self) -> None:
        # c0198's `Ship` at 0.62 among headers at 1.00.
        zone = self.table([1.0, 1.0, 0.62, 1.0], [[1.0, 1.0, 1.0, 1.0]])
        assert self.sizes(zone)[0] == [1.0, 1.0, 1.0, 1.0]

    def test_a_column_keeps_a_size_of_its_own(self) -> None:
        zone = self.table([1.0, 1.0], [[1.0, 1.5], [1.0, 1.5], [1.0, 1.38]])
        assert [row[1] for row in self.sizes(zone)[1:]] == [1.5, 1.5, 1.5]

    def test_a_row_printed_larger_keeps_its_size(self) -> None:
        # c0177's `Totale 3.295,22 €` at 1.67 among rows at 1.00, beside
        # the `PAGAMENTO` note the parser's table puts in its row.
        zone = self.table([1.0, 1.0, 1.0], [[1.0, 1.0, 1.0]] * 3 + [[1.0, 1.67, 1.67]])
        assert self.sizes(zone)[-1] == [1.0, 1.67, 1.67]

    def test_one_cell_above_its_peers_is_drawn_at_theirs(self) -> None:
        # c0112's `Type` header at 1.38 among headers at 1.00.
        zone = self.table([1.0, 1.38, 1.0], [[1.0, 1.0, 1.0]] * 3)
        assert self.sizes(zone)[0] == [1.0, 1.0, 1.0]
