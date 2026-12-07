"""Where every entry sits on the page — spec 0011, step 2.

`place` and the fallbacks are tested on hand-made words, so most of this
runs with no tesseract; the tests that read a picture skip without it. The
corpus check is the overlays — `tools/locate_overlay.py` — not a number.
"""

from __future__ import annotations

import re

import numpy as np
import pytest

from doc_to_html import locate
from doc_to_html.ir import (BBox, Block, Document, Kind, Pair, Row, RowRole,
                            Source, Unclaimed, Zone, cell)
from doc_to_html.locate import (Word, _between, _from_grid, _from_pairs, fold, leaders,
                                place, unclaimed)
from doc_to_html.preprocess import PAD_X
from doc_to_html.render import render
from doc_to_html.report import flagged

SIDE = 400


def at(left: int, top: int, right: int, bottom: int) -> BBox:
    return BBox(left / SIDE, top / SIDE, right / SIDE, bottom / SIDE)


def word(text: str, left: int, top: int, line: int) -> Word:
    """A word tesseract found: 8px a letter, 10px tall, on line `line`."""
    return Word(fold(text), at(left, top, left + 8 * len(text), top + 10),
                (0, 1001, line))


def prose(*lines: str, **fields: object) -> Zone:
    return Zone(kind=Kind.PROSE, bbox=at(0, 0, SIDE, SIDE), complete=True,
                blocks=[Block(kind="paragraph", lines=[cell(t) for t in lines])],
                **fields)  # type: ignore[arg-type]


def table(*rows: tuple[RowRole, list[str]]) -> Zone:
    return Zone(kind=Kind.TABLE, bbox=at(0, 0, SIDE, SIDE), complete=True,
                rows=[Row(cells=[cell(t) for t in texts], role=role)
                      for role, texts in rows])


class TestFold:
    def test_letters_and_digits_only_case_and_accents_dropped(self) -> None:
        assert fold("At risk") == "atrisk"
        assert fold("1,180.00") == "118000"
        assert fold("Καθαρή αξία") == "καθαρηαξια"
        assert fold("— ·") == ""


class TestLeaders:
    def test_a_dotted_leader_is_found_and_a_full_stop_is_not(self) -> None:
        ink = np.zeros((40, 200), np.uint8)
        for x in range(20, 120, 6):
            ink[20:22, x:x + 2] = 255
        ink[20:22, 150:152] = 255  # one dot, alone
        found = leaders(ink, glyph=10.0)
        assert found[20:22, 20:118].any()
        assert not found[20:22, 150:152].any()

    def test_letters_are_not_leaders(self) -> None:
        ink = np.zeros((40, 200), np.uint8)
        for x in range(20, 120, 10):
            ink[10:20, x:x + 6] = 255
        assert not leaders(ink, glyph=10.0).any()


class TestPlace:
    def test_each_cell_takes_its_own_words(self) -> None:
        zone = prose("Potted brown shrimp", "Ox tongue")
        found = [word("Potted", 10, 10, 1), word("brown", 70, 10, 1),
                 word("shrimp", 120, 10, 1), word("Ox", 10, 40, 2),
                 word("tongue", 30, 40, 2)]
        boxes = place(zone, found)
        assert boxes[0] == at(10, 10, 168, 20)
        assert boxes[1] == at(10, 40, 78, 50)

    def test_a_cell_that_wraps_covers_every_line_it_prints(self) -> None:
        zone = prose("Figures are stated on an accruals basis last year")
        found = [word(w, 10 + 60 * i, 10, 1) for i, w in
                 enumerate("Figures are stated on an accruals basis".split())]
        found += [word("last", 10, 30, 2), word("year", 50, 30, 2)]
        [box] = place(zone, found)
        assert box is not None and box.top == at(0, 10, 0, 0).top
        assert box.bottom == at(0, 0, 0, 40).bottom

    def test_a_heading_line_above_is_not_taken_with_the_paragraph(self) -> None:
        # Tesseract reads the Zone's Title too; a run starting on it matches
        # the paragraph nearly as well, and must not win.
        zone = prose("This review covers the operations")
        found = [word("Purpose", 10, 10, 1), word("and", 80, 10, 1),
                 word("scope", 120, 10, 1)]
        found += [word(w, 10 + 70 * i, 40, 2) for i, w in
                  enumerate("This review covers the operations".split())]
        [box] = place(zone, found)
        assert box is not None and box.top == at(0, 40, 0, 0).top

    def test_digits_must_agree(self) -> None:
        zone = table((RowRole.DATA, ["1,180.00"]))
        assert place(zone, [word("1,238.50", 10, 10, 1)]) == [None]

    def test_repeated_text_goes_to_its_own_row(self) -> None:
        zone = table((RowRole.DATA, ["Ingest", "Healthy"]),
                     (RowRole.DATA, ["Query", "Healthy"]))
        found = [word("Ingest", 10, 10, 1), word("Healthy", 200, 10, 1),
                 word("Query", 10, 40, 2), word("Healthy", 200, 40, 2)]
        boxes = place(zone, found)
        assert boxes[1] is not None and boxes[1].top == at(0, 10, 0, 0).top
        assert boxes[3] is not None and boxes[3].top == at(0, 40, 0, 0).top

    def test_a_cell_whose_own_word_went_unread_takes_no_other_rows(self) -> None:
        # `nonlatin_0014`: `Καθαρή αξία` heads a column in a white header
        # tesseract does not read, and labels a total below, which it does.
        zone = table((RowRole.HEADER, ["Hours", "Net value"]),
                     (RowRole.DATA, ["Survey", "84"]),
                     (RowRole.SUMMARY, ["Net value", "10,030.50"]))
        found = [word("Survey", 10, 40, 2), word("84", 200, 40, 2),
                 word("Net", 10, 70, 3), word("value", 50, 70, 3),
                 word("10,030.50", 200, 70, 3)]
        boxes = place(zone, found)
        assert boxes[1] is None
        assert boxes[4] is not None and boxes[4].top == at(0, 70, 0, 0).top

    def test_a_word_is_claimed_once(self) -> None:
        zone = table((RowRole.DATA, ["BAC"]), (RowRole.DATA, ["BAC"]))
        boxes = place(zone, [word("BAC", 10, 40, 2)])
        assert sum(box is not None for box in boxes) == 1

    def test_nothing_alike_places_nothing(self) -> None:
        assert place(prose("Revit"), [word("Python", 10, 10, 1)]) == [None]


def inked(*rects: tuple[int, int, int, int]) -> np.ndarray:
    """A white page with glyph-sized blocks across each rectangle."""
    image = np.full((SIDE, SIDE, 3), 255, np.uint8)
    for left, top, right, bottom in rects:
        for x in range(left, right - 4, 8):
            image[top:bottom, x:x + 5] = 0
    return image


class TestBuilt:
    """Spec 0024, C: a table counts as `spans.read`'s only once it is boxed."""

    def test_a_spanned_table_with_its_boxes_keeps_them(self) -> None:
        zone = table((RowRole.HEADER, ["Item", "Price"]), (RowRole.DATA, ["Tea", "2.00"]))
        zone.rows[0].cells[0].span = 2
        for row in zone.rows:
            for c in row.cells:
                c.bbox = at(0, 0, 10, 10)
        assert len(locate._built(zone)) == 4

    def test_a_spanned_table_with_no_box_is_placed_like_any_other(self) -> None:
        # Arm D2's tables: spans and second lines from the parser's HTML.
        zone = table((RowRole.HEADER, ["Item", "Price"]), (RowRole.DATA, ["Tea", "2.00"]))
        zone.rows[0].cells[0].span = 2
        zone.rows[1].cells[0].below = [cell("green")]
        assert locate._built(zone) == set()


class TestFallbacks:
    def test_a_table_cell_comes_from_its_row_and_its_column(self) -> None:
        image = inked((20, 20, 100, 30), (200, 20, 260, 30),
                      (20, 60, 100, 70), (200, 60, 260, 70))
        zone = table((RowRole.DATA, ["Potted", "9.50"]),
                     (RowRole.DATA, ["Ox", "10.25"]))
        boxes = _from_grid(image, zone, [at(20, 20, 100, 30), at(200, 20, 260, 30),
                                         at(20, 60, 100, 70), None])
        assert boxes[3] is not None
        assert abs(boxes[3].top * SIDE - 60) <= 1 and abs(boxes[3].left * SIDE - 200) <= 1

    def test_a_value_beside_its_label_comes_from_the_labels_line(self) -> None:
        image = inked((20, 20, 80, 30), (150, 20, 300, 30),
                      (20, 60, 80, 70), (150, 60, 300, 70))
        zone = Zone(kind=Kind.PAIRS, bbox=at(0, 0, SIDE, SIDE), complete=True,
                    pairs=[Pair(cell("Bank"), cell("GR96 0110")),
                           Pair(cell("Tax"), cell("A Piraeus"))])
        boxes = _from_pairs(image, zone, [at(20, 20, 80, 30), None,
                                          at(20, 60, 80, 70), at(150, 60, 300, 70)])
        assert boxes[1] is not None
        assert abs(boxes[1].left * SIDE - 150) <= 1 and abs(boxes[1].top * SIDE - 20) <= 1

    def test_a_value_under_its_label_takes_nothing_from_the_line(self) -> None:
        # A form: the value sits in a box under the label, not beside it.
        image = inked((20, 20, 80, 30), (20, 50, 150, 60), (200, 20, 260, 30))
        zone = Zone(kind=Kind.PAIRS, bbox=at(0, 0, SIDE, SIDE), complete=True,
                    pairs=[Pair(cell("Name"), cell("Whitlock")),
                           Pair(cell("Postcode"), cell("CT9 4RD"))])
        placed = [at(20, 20, 80, 30), at(20, 50, 150, 60), at(200, 20, 260, 30), None]
        assert _from_pairs(image, zone, placed) == placed


def test_the_boxes_change_no_byte_of_the_page_outside_the_ir() -> None:
    def document(boxed: bool) -> Document:
        zone = prose("Potted brown shrimp")
        if boxed:
            zone.blocks[0].lines[0].bbox = at(10, 10, 168, 20)
        return Document(source=Source(path="x.png", sha256="0", width=SIDE,
                                      height=SIDE), zones=[zone])

    ir = re.compile(r'<script type="application/json" id="doc-ir">.*?</script>', re.S)
    plain, boxed = render(document(False)), render(document(True))
    assert plain != boxed
    assert ir.sub("", plain) == ir.sub("", boxed)


@pytest.mark.skipif(not locate.available(), reason="no tesseract on PATH")
class TestBetweenPlacedLines:
    """Spec 0012, G8 — a heading on two printed lines held as one Cell."""

    LINES = [(0, 10), (14, 24), (40, 48), (52, 58), (62, 68), (72, 78)]

    def test_unplaced_lines_between_two_placed_ones_take_the_lines_between(self) -> None:
        heading, email = BBox(0.1, 0.0, 0.9, 0.24), BBox(0.3, 0.72, 0.7, 0.78)
        placed: list[BBox | None] = [heading, None, None, None, email]
        assert _between(self.LINES, placed, 0, 100) == [
            (1, (40, 48)), (2, (52, 58)), (3, (62, 68))]

    def test_a_run_counting_otherwise_takes_nothing(self) -> None:
        heading, email = BBox(0.1, 0.0, 0.9, 0.24), BBox(0.3, 0.72, 0.7, 0.78)
        placed: list[BBox | None] = [heading, None, None, email]
        assert _between(self.LINES, placed, 0, 100) == []

    def test_touching_lines_one_cell_counts_as_one_line(self) -> None:
        # Spec 0013 step 3c, `pricing_0017`'s `£12 / user / month`: its
        # figure, set three times its unit's size, is parted at the valleys
        # of its own ink into three lines with no blank row between them.
        lines = [(0, 12), (13, 19), (20, 30), (40, 48)]
        placed: list[BBox | None] = [None, BBox(0.1, 0.40, 0.9, 0.48)]
        assert _between(lines, placed, 0, 100) == [(0, (0, 30))]


class TestCutCopies:
    """Spec 0013 step 3d — `pricing_0017`'s toggle read a third item, `Sav`,
    located on the first letters of `Save 20% with annual billing`, which
    the Zone beside it prints whole."""

    def toggle(self, last: str = "Sav") -> Document:
        items = [cell("Monthly"), cell("Annual"), cell(last)]
        for item, left in zip(items, (136, 172, 200)):
            item.bbox = at(left, 74, left + 20, 80)
        toggle = Zone(kind=Kind.LIST, bbox=at(136, 70, 195, 87), complete=True,
                      blocks=[Block(kind="item", lines=[item]) for item in items])
        save = cell("Save 20% with annual billing")
        save.bbox = at(200, 74, 263, 82)
        beside = Zone(kind=Kind.PROSE, bbox=at(200, 74, 263, 82), complete=True,
                      blocks=[Block(kind="paragraph", lines=[save])])
        return Document(source=Source(path="x.png", sha256="0", width=SIDE,
                                      height=SIDE), zones=[toggle, beside])

    def test_a_cut_copy_of_the_line_it_lies_on_goes(self) -> None:
        document = self.toggle()
        assert locate.without_cut_copies(document) == [(0, "Sav")]
        assert [b.lines[0].text for b in document.zones[0].blocks] == ["Monthly", "Annual"]

    def test_a_cell_that_does_not_start_the_line_stays(self) -> None:
        document = self.toggle("Yearly")
        assert locate.without_cut_copies(document) == []
        assert len(document.zones[0].blocks) == 3


def sure(text: str, left: int, top: int, line: int, confidence: float = 95.0) -> Word:
    found = word(text, left, top, line)
    return Word(found.text, found.box, found.line, confidence)


class TestUnclaimedLines:
    """Spec 0012, G9 — a printed line no Cell claims is reported."""

    def timetable(self) -> Zone:
        zone = table((RowRole.HEADER, ["Time", "Monday", "Tuesday"]),
                     (RowRole.DATA, ["09:00", "Mathematics", "English"]))
        for index, (left, right) in enumerate([(0, 40), (60, 160), (200, 260)]):
            zone.rows[1].cells[index].bbox = at(left, 20, right, 30)
        return zone

    def test_a_row_nobody_read_is_a_line_no_cell_claims(self) -> None:
        zone = self.timetable()
        found = [sure("09:00", 0, 20, 1), sure("Mathematics", 60, 20, 1),
                 sure("English", 200, 20, 1),
                 sure("10:00", 0, 60, 2), sure("Science", 60, 60, 2),
                 sure("English", 200, 60, 2)]
        boxes = [c.bbox for row in zone.rows for c in row.cells if c.bbox]
        lines = unclaimed(zone, found, boxes)
        assert [(round(box.top * SIDE), count) for box, count, _ in lines] == [(60, 3)]

    def test_a_word_tesseract_is_unsure_of_does_not_count(self) -> None:
        zone = self.timetable()
        found = [sure("Studio", 0, 60, 2, 20.0), sure("Varga", 60, 60, 2, 30.0)]
        assert unclaimed(zone, found, []) == []

    def test_one_word_alone_is_a_line(self) -> None:
        """Spec 0015, step 1: `Tags:`, `Lunch`, a note's last word."""
        lines = unclaimed(self.timetable(), [sure("Lunch", 60, 60, 2)], [])
        assert [count for _, count, _ in lines] == [1]

    def test_a_cell_claims_a_line_by_whole_words_only(self) -> None:
        """By letters, `osl` is inside `oslogardermoen`."""
        zone = prose("OSLO GARDERMOEN")
        assert len(unclaimed(zone, [sure("OSL", 0, 60, 2)], [])) == 1
        assert unclaimed(zone, [sure("Gardermoen", 0, 60, 2)], []) == []

    def test_a_cell_claims_a_line_by_half_its_letters_not_half_its_words(self) -> None:
        """`ticket_0020`'s gate note, `gate` and `before` left unclaimed:
        the Cell `GATE` spells one word of two, four letters of ten."""
        zone = prose("GATE", "C14")
        found = [sure("Gate", 0, 60, 2), sure("before", 120, 60, 2)]
        assert [count for _, count, _ in unclaimed(zone, found, [])] == [2]

    def test_one_long_word_does_not_claim_a_line_of_three(self) -> None:
        """`timetable_0019`'s legend: `Mathematics` is eleven letters of
        twenty, and one word of three."""
        zone = table((RowRole.DATA, ["Mathematics", "Science"]))
        found = [sure("Mathematics", 0, 60, 2), sure("Science", 100, 60, 2),
                 sure("PE", 170, 60, 2)]
        assert len(unclaimed(zone, found, [])) == 1

    def test_a_cell_placed_on_the_wrong_ink_still_claims_its_line(self) -> None:
        zone = prose("Gate closes 20 minutes before departure")
        found = [sure("Gate", 0, 60, 2), sure("close", 40, 60, 2),
                 sure("minutes", 100, 60, 2)]
        assert unclaimed(zone, found, []) == []

    def test_a_title_with_a_word_left_out_still_claims_its_line(self) -> None:
        zone = table((RowRole.HEADER, ["Περιγραφή", "Ώρες"]))
        zone.title = "Ανάλυση παρεχόμενων υπηρεσιών"
        found = [sure("Ανάλυση", 0, 10, 1), sure("υπηρεσιών", 120, 10, 1)]
        assert unclaimed(zone, found, []) == []

    def test_a_word_twice_is_one_word(self) -> None:
        zone = table((RowRole.DATA, ["English"]))
        found = [sure("12:20", 0, 60, 2), sure("Art", 50, 60, 2),
                 sure("English", 100, 60, 2), sure("PE", 180, 60, 2),
                 sure("English", 220, 60, 2)]
        assert [count for _, count, _ in unclaimed(zone, found, [])] == [5]

    def test_it_is_read_from_its_box_padded_as_a_crop_is(self) -> None:
        zone = self.timetable()
        [(box, _, reach)] = unclaimed(zone, [sure("Lunch", 60, 60, 2)], [])
        assert reach == BBox(box.left - PAD_X, box.top,
                             box.right + PAD_X, box.bottom)

    def test_its_crop_stops_halfway_to_a_claimed_word_of_its_line(self) -> None:
        """Padded whole, `13:20 Lunch` brings `13:20` into the crop and the
        reading repeats it."""
        zone = self.timetable()
        found = [sure("13:20", 30, 60, 2), sure("Lunch", 80, 60, 2),
                 sure("Hall", 130, 60, 2)]
        claimed = [at(30, 60, 70, 70), at(130, 60, 162, 70)]
        [(box, count, reach)] = unclaimed(zone, found, claimed)
        assert count == 1
        assert reach.left == pytest.approx((70 / SIDE + box.left) / 2)
        assert reach.right == pytest.approx((130 / SIDE + box.right) / 2)
        assert (reach.top, reach.bottom) == (box.top, box.bottom)

    def test_they_are_reported_with_their_share_and_survive_the_json(self) -> None:
        document = Document(source=Source(path="x", sha256="0" * 64, width=100,
                                          height=100),
                            zones=[self.timetable()],
                            unclaimed=[Unclaimed(zone_index=0, bbox=at(0, 160, 300, 172),
                                                 words=14, ink_share=0.023,
                                                 reach=at(0, 160, 310, 172)),
                                       Unclaimed(zone_index=0, bbox=at(0, 180, 300, 192),
                                                 words=6, ink_share=0.009)])
        back = Document.from_json(document.to_json())
        assert back.unclaimed == document.unclaimed
        html = flagged(back)
        assert ("Zone 0 (<code>table</code>) has 2 printed lines no Cell claims, "
                "20 words between 40% and 48% down the page, 3% of the page") in html


class TestAnExtraLineTakesTheLineItClaims:
    """Spec 0015, 2d: a line read again goes back on the printed line it was
    read from, by `unclaimed`'s own test, where its words do not match run
    for run — the ticket's gate note, read by tesseract as `gate user
    minutes before`."""

    def stub(self) -> Zone:
        zone = Zone(kind=Kind.PAIRS, bbox=at(0, 0, SIDE, SIDE), complete=True,
                    pairs=[Pair(cell("GATE", bbox=at(0, 20, 32, 30)),
                                cell("C14", bbox=at(0, 40, 24, 50)))],
                    extra=[Block(kind="paragraph",
                                 lines=[cell("Gate closes 20 minutes before")])])
        return zone

    def test_it_is_placed_on_the_line_it_claims(self) -> None:
        zone = self.stub()
        found = [sure("Gate", 0, 200, 9), sure("user", 40, 200, 9, 45.0),
                 sure("minutes", 80, 200, 9, 40.0), sure("before", 150, 200, 9)]
        boxes = locate._from_lines(zone, found, [at(0, 20, 32, 30), at(0, 40, 24, 50), None])
        assert boxes[2] == BBox(0.0, 0.5, 198 / SIDE, 210 / SIDE)

    def test_its_box_is_all_of_the_line_it_claims(self) -> None:
        """Spec 0016, 4c: at a body of 9.0px tesseract reads the note's
        first line as `gre` 5, `90` 39, `141` 0, `4` 0, `before` 95. The
        confident `before` claims the line; the box is every word on it."""
        zone = self.stub()
        found = [sure("gre", 0, 200, 9, 5.0), sure("90", 40, 200, 9, 39.0),
                 sure("141", 70, 200, 9, 0.0), sure("4", 100, 200, 9, 0.0),
                 sure("before", 150, 200, 9)]
        boxes = locate._from_lines(zone, found, [at(0, 20, 32, 30), at(0, 40, 24, 50), None])
        assert boxes[2] == BBox(0.0, 0.5, 198 / SIDE, 210 / SIDE)

    def test_not_on_a_line_it_does_not_claim(self) -> None:
        zone = self.stub()
        found = [sure("Boarding", 0, 200, 9), sure("closes", 80, 200, 9)]
        boxes = locate._from_lines(zone, found, [at(0, 20, 32, 30), at(0, 40, 24, 50), None])
        assert boxes[2] is None

    def test_unclaimed_it_stands_where_it_was_read_from(self) -> None:
        """Spec 0018, A1: at glyph 9 tesseract reads the note's first line
        as `gre`, `sc`, `before`; nothing claims it, and the model read it
        off that line's crop."""
        zone = self.stub()
        zone.extra[0].read_from = at(0, 200, 198, 210)
        found = [sure("gre", 0, 200, 9, 5.0), sure("before", 150, 200, 9, 40.0)]
        boxes = locate._from_lines(zone, found, [at(0, 20, 32, 30), at(0, 40, 24, 50), None])
        assert boxes[2] == at(0, 200, 198, 210)

    def test_a_block_of_lines_is_not_put_on_one_crop(self) -> None:
        zone = self.stub()
        zone.extra[0] = Block(kind="paragraph", read_from=at(0, 200, 198, 230),
                              lines=[cell("Gate closes"), cell("20 minutes before")])
        boxes = locate._from_lines(zone, [], [at(0, 20, 32, 30), at(0, 40, 24, 50),
                                              None, None])
        assert boxes[2:] == [None, None]

    def test_read_from_is_written_only_where_it_is_set(self) -> None:
        page = Document(source=Source(path="p.png", sha256="0", width=SIDE, height=SIDE),
                        zones=[self.stub()])
        assert "read_from" not in page.to_json()
        assert "read_from" not in render(page)
        page.zones[0].extra[0].read_from = at(0, 200, 198, 210)
        assert Document.from_json(page.to_json()).zones[0].extra[0].read_from \
            == at(0, 200, 198, 210)


class TestTheDisplayRead:
    """Spec 0015, step 1: the Zone read again for type the first read erased
    as rules, kept only where the first read was sure of nothing."""

    def read(self, monkeypatch: pytest.MonkeyPatch, first: list[Word],
             second: list[Word]) -> list[Word]:
        asked: list[float] = []

        def fake(image: object, zone: Zone, *, glyph: float, languages: str = "eng",
                 inverted: bool = False) -> list[Word]:
            asked.append(glyph)
            return second

        monkeypatch.setattr(locate, "words", fake)
        out = locate.display_words(np.zeros((SIDE, SIDE), np.uint8), prose("x"), first)
        assert asked == [locate.DISPLAY_GLYPH]
        return out

    def test_a_word_where_the_first_read_was_sure_of_nothing_is_kept(
            self, monkeypatch: pytest.MonkeyPatch) -> None:
        first = [sure("ry", 0, 60, 2, 38.0), sure("it", 30, 60, 2, 12.0)]
        [kept] = self.read(monkeypatch, first, [sure("OSL", 0, 58, 1, 96.0)])
        assert kept.text == "osl" and kept.line == (2, 1001, 1)

    def test_a_word_the_first_read_was_sure_of_is_not_read_twice(
            self, monkeypatch: pytest.MonkeyPatch) -> None:
        first = [sure("Halvorsen", 0, 20, 1)]
        assert self.read(monkeypatch, first, [sure("Halvorsen", 2, 21, 1)]) == []

    def test_a_single_character_the_first_read_was_sure_of_blocks_nothing(
            self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Spec 0016, 4b: the ticket's `5` at 93 over `OSL`."""
        first = [sure("5", 0, 60, 2, 93.0)]
        [kept] = self.read(monkeypatch, first, [sure("OSL", 0, 58, 1, 96.0)])
        assert kept.text == "osl"


class TestOnAPicture:
    @staticmethod
    def page() -> tuple[np.ndarray, Document]:
        import cv2
        image = np.full((300, 600, 3), 255, np.uint8)
        cv2.putText(image, "Potted brown shrimp", (20, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2, cv2.LINE_AA)
        cv2.putText(image, "Lamb cutlets", (20, 140),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2, cv2.LINE_AA)
        zone = Zone(kind=Kind.PROSE, bbox=BBox(0.0, 0.0, 1.0, 1.0), complete=True,
                    blocks=[Block(kind="paragraph",
                                  lines=[cell("Potted brown shrimp"),
                                         cell("Lamb cutlets"), cell("Revit")])])
        zone.blocks[0].lines[2].bbox = BBox(0.1, 0.1, 0.2, 0.2)  # stale
        return image, Document(source=Source(path="x.png", sha256="0",
                                             width=600, height=300), zones=[zone])

    def test_each_line_lands_on_its_own_ink_and_the_rest_is_cleared(self) -> None:
        image, document = self.page()
        placed, cells = locate.locate(image, document)
        first, second, absent = document.zones[0].blocks[0].lines
        assert (placed, cells) == (2, 3)
        assert first.bbox is not None and second.bbox is not None
        assert 30 / 300 < first.bbox.bottom < 70 / 300
        assert 110 / 300 < second.bbox.bottom < 150 / 300
        assert absent.bbox is None

    def test_the_same_picture_places_the_same_boxes(self) -> None:
        image, one = self.page()
        _, two = self.page()
        locate.locate(image, one)
        locate.locate(image, two)
        assert ([c.bbox for c in one.zones[0].blocks[0].lines]
                == [c.bbox for c in two.zones[0].blocks[0].lines])


class TestACellFoundAsAStackOfLines:
    """Spec 0032, step 1: tesseract reads a row of cells a line at a time,
    so a cell printed in two lines is no one run of words."""

    def week(self) -> tuple[Zone, list[Word]]:
        """c0442's calendar: each day's number over its event, the numbers
        read first across the row, the events after."""
        zone = table((RowRole.DATA, ["2Bank clearing", "3Council meeting"]))
        found = [word("2", 10, 20, 1), word("3", 200, 20, 1),
                 word("Bank", 10, 34, 2), word("clearing", 50, 34, 2),
                 word("Council", 200, 34, 2), word("meeting", 260, 34, 2)]
        return zone, found

    def test_each_line_is_found_under_the_one_before(self) -> None:
        zone, found = self.week()
        runs: list[tuple[int, int] | None] = [None, None]
        assert place(zone, found, runs) == [None, None]
        boxes, stacks = locate._from_stack(zone, found, [None, None], runs)
        assert boxes == [at(10, 20, 114, 44), at(200, 20, 316, 44)]
        assert stacks == {0: [0, 2, 3], 1: [1, 4, 5]}

    def test_a_word_another_cell_holds_is_not_taken(self) -> None:
        zone, found = self.week()
        held = at(0, 15, 120, 50)
        assert locate._from_stack(zone, found, [None, held], [None, None])[0][0] is None

    def test_two_places_as_good_leave_the_cell_where_it_was(self) -> None:
        zone = table((RowRole.DATA, ["2Bank clearing"]))
        found = [word("2", 10, 20, 1), word("2", 200, 20, 1),
                 word("Bank", 10, 34, 2), word("clearing", 50, 34, 2),
                 word("Bank", 200, 34, 2), word("clearing", 240, 34, 2)]
        assert locate._from_stack(zone, found, [None], [None])[0] == [None]

    def test_a_cell_placed_on_its_label_alone_takes_its_value(self) -> None:
        """c0065's `1 APPLICANT LAST NAME` over `HOLLOWAY`, read beside the
        next field's label, so its run is the label alone."""
        zone = table((RowRole.DATA, ["1 APPLICANT LAST NAME HOLLOWAY", "2 FIRST NAME DESMOND"]))
        found = [word("1", 10, 20, 1), word("APPLICANT", 20, 20, 1),
                 word("LAST", 100, 20, 1), word("NAME", 140, 20, 1),
                 word("2", 200, 20, 1), word("FIRST", 210, 20, 1), word("NAME", 260, 20, 1),
                 word("HOLLOWAY", 10, 34, 2), word("DESMOND", 200, 34, 2)]
        runs: list[tuple[int, int] | None] = [None, None]
        boxes = place(zone, found, runs)
        assert boxes[0] == at(10, 20, 172, 30)
        boxes, _ = locate._from_stack(zone, found, boxes, runs)
        assert boxes == [at(10, 20, 172, 44), at(200, 20, 292, 44)]

    def test_a_prose_line_no_run_placed_is_found_as_a_stack(self) -> None:
        """c0532's `Pier 9 Hall, Seattle`, printed in two lines, as spec
        0031's `_from_parts` found it."""
        found = [word("Pier", 10, 20, 1), word("9", 50, 20, 1), word("Hall,", 66, 20, 1),
                 word("Seattle", 10, 34, 2)]
        boxes, _ = locate._from_stack(prose("Pier 9 Hall, Seattle"), found, [None], [None])
        assert boxes == [at(10, 20, 106, 44)]

    def test_a_word_another_cell_holds_opens_the_stack_and_is_left_out(self) -> None:
        """c0532's `VENUE`, the label line's, over `Pier 9 Hall,` and
        `Seattle`: the cell is the two lines under it."""
        found = [word("VENUE", 10, 6, 0), word("Pier", 10, 20, 1), word("9", 50, 20, 1),
                 word("Hall,", 66, 20, 1), word("Seattle", 10, 34, 2)]
        held = at(0, 4, 200, 17)
        boxes, stacks = locate._from_stack(prose("VENUE Pier 9 Hall, Seattle"), found,
                                           [None, held], [None, None])
        assert boxes[0] == at(10, 20, 106, 44)
        assert stacks[0] == [1, 2, 3, 4]

    def test_a_word_another_cell_holds_under_the_first_line_rules_it_out(self) -> None:
        """c0328's `Mrs P.` inside a box drawn too wide for its neighbour:
        `LANDLORD` over `Whitcombe` alone is not the cell."""
        zone = table((RowRole.DATA, ["LANDLORD Mrs P. Whitcombe"]))
        found = [word("LANDLORD", 10, 20, 1), word("Mrs", 10, 34, 2), word("P.", 42, 34, 2),
                 word("Whitcombe", 66, 34, 2)]
        held = at(0, 30, 60, 50)
        assert locate._from_stack(zone, found, [None, held], [None, None])[0][0] is None

    def test_a_line_does_not_run_on_over_a_column_gap(self) -> None:
        """c0075's `(c) Check here if the` over `qualifying person`, beside
        the next column's `(d) Qualified`, which it took for its own
        `qualifying`: the stack stops at the gap, in its own column."""
        zone = table((RowRole.DATA, ["Check here if the qualifying person"]))
        found = [word("Check", 10, 20, 1), word("here", 58, 20, 1), word("if", 98, 20, 1),
                 word("the", 122, 20, 1), word("Qualified", 220, 20, 1),
                 word("person", 10, 34, 2)]
        boxes, _ = locate._from_stack(zone, found, [None], [None])
        assert boxes == [at(10, 20, 146, 44)]

    def test_a_digit_read_as_a_letter_is_misread(self) -> None:
        """Spec 0033: c0052's `A5 CITY` over `Marrowfield`, its `5` read
        as `s` in small type."""
        zone = table((RowRole.DATA, ["A5 CITYMarrowfield"]))
        found = [word("as", 10, 20, 1), word("city", 34, 20, 1),
                 word("Marrowfield", 10, 34, 2)]
        boxes, _ = locate._from_stack(zone, found, [None], [None])
        assert boxes == [at(10, 20, 98, 44)]

    def test_a_digit_read_as_another_rules_it_out(self) -> None:
        zone = table((RowRole.DATA, ["A5 CITYMarrowfield"]))
        found = [word("A6", 10, 20, 1), word("city", 34, 20, 1),
                 word("Marrowfield", 10, 34, 2)]
        assert locate._from_stack(zone, found, [None], [None])[0] == [None]

    def test_a_cell_the_grid_boxed_from_ink_is_found_as_a_stack(self) -> None:
        """Spec 0033: c0065's `3 DATE OF BIRTH 08/14/1987`, boxed on its
        label line alone from the ink where its row and column cross."""
        zone = table((RowRole.DATA, ["3 DATE OF BIRTH 08/14/1987"]))
        found = [word("3", 10, 20, 1), word("DATE", 18, 20, 1), word("OF", 58, 20, 1),
                 word("BIRTH", 82, 20, 1), word("08141987", 10, 34, 2)]
        boxes, _ = locate._from_stack(zone, found, [at(10, 20, 122, 30)], [None])
        assert boxes == [at(10, 20, 122, 44)]


class TestDigitsMisread:
    """Spec 0033: a stack's digits agree with the Cell's, a character
    misread in place allowed."""

    def test_the_same_digits(self) -> None:
        assert locate._misread("a7dateofbirth03191988", "a7dateofbirth03191988")

    def test_a_digit_read_as_a_letter(self) -> None:
        assert locate._misread("a7dateofbirth03191988", "atdateofbirth03191988")
        assert locate._misread("a5citymarrowfield", "ascitymarrowfield")

    def test_a_letter_read_as_a_digit(self) -> None:
        """c0065's `TEST` read as `ils1`."""
        assert locate._misread("5testdate10242026", "5ils1date10242026")

    def test_a_digit_read_as_another(self) -> None:
        assert not locate._misread("2240", "2420")

    def test_a_digit_dropped(self) -> None:
        """c0312's `9. Termination.` is not `termination the`."""
        assert not locate._misread("9termination", "terminationthe")

    def test_a_digit_added(self) -> None:
        assert not locate._misread("termination", "9termination")


class TestACellCutAtItsPrintedLines:
    """Spec 0032, step 2: a table cell placed on two printed lines is cut
    where the page breaks it, each line after the first a `Cell.below`."""

    def test_a_label_glued_to_its_value_is_cut_between_them(self) -> None:
        """c0052's `A1 FIRST NAME AND MIDDLE INITIALCorinne M.`"""
        found = [word("A1", 10, 20, 1), word("FIRST", 30, 20, 1), word("INITIAL", 80, 20, 1),
                 word("Corinne", 10, 34, 2), word("M.", 70, 34, 2)]
        pieces = locate._in_lines(cell("A1 FIRST INITIALCorinne M."), found)
        assert pieces is not None
        assert [p.text for p in pieces] == ["A1 FIRST INITIAL", "Corinne M."]
        assert [p.bbox for p in pieces] == [at(10, 20, 136, 30), at(10, 34, 86, 44)]

    def test_a_bracket_opens_the_line_after_a_glued_cut(self) -> None:
        """c0052's `A9 DAYTIME TELEPHONE(502) 555-0136`."""
        found = [word("TELEPHONE", 10, 20, 1), word("(502)", 10, 34, 2), word("555", 60, 34, 2)]
        pieces = locate._in_lines(cell("TELEPHONE(502) 555"), found)
        assert pieces is not None
        assert [p.text for p in pieces] == ["TELEPHONE", "(502) 555"]

    def test_one_printed_line_is_not_cut(self) -> None:
        found = [word("Oil", 10, 20, 1), word("level", 40, 20, 1)]
        assert locate._in_lines(cell("Oil level"), found) is None

    def test_a_run_wrapping_into_another_column_is_not_cut(self) -> None:
        found = [word("Total", 200, 20, 1), word("due", 10, 34, 2)]
        assert locate._in_lines(cell("Total due"), found) is None


class TestALineSetInColumns:
    """Spec 0034: where the page steps across a gap to a column, the line
    is set in columns (`Cell.tabs`), not as one run of words."""

    @staticmethod
    def lines(*texts: str, kind: str = "paragraph", alone: bool = True) -> Zone:
        blocks = ([Block(kind=kind, lines=[cell(t)]) for t in texts] if alone
                  else [Block(kind=kind, lines=[cell(t) for t in texts])])
        return Zone(kind=Kind.PROSE, bbox=at(0, 0, SIDE, SIDE), complete=True, blocks=blocks)

    @staticmethod
    def placed(zone: Zone, *rows: list[Word]) -> dict[int, list[Word]]:
        cells = [line for block in zone.blocks for line in block.lines]
        for line, words in zip(cells, rows):
            line.bbox = BBox(min(w.box.left for w in words), min(w.box.top for w in words),
                             max(w.box.right for w in words), max(w.box.bottom for w in words))
        return {id(line): words for line, words in zip(cells, rows)}

    def test_labels_whose_values_start_in_one_column(self) -> None:
        """probe_email's `From`, `To` and `Cc`."""
        zone = self.lines("From Sofia Lindqvist", "To Giulia Marchetti", "Cc Ben Adeyemi")
        words = self.placed(zone, [word("From", 10, 20, 1), word("Sofia", 70, 20, 1),
                                   word("Lindqvist", 118, 20, 1)],
                            [word("To", 10, 40, 2), word("Giulia", 70, 40, 2),
                             word("Marchetti", 126, 40, 2)],
                            [word("Cc", 10, 60, 3), word("Ben", 70, 60, 3),
                             word("Adeyemi", 102, 60, 3)])
        locate._tabs([(zone, words)])
        assert [block.lines[0].tabs for block in zone.blocks] == [
            ((5, 70 / SIDE),), ((3, 70 / SIDE),), ((3, 70 / SIDE),)]

    def test_a_gap_no_other_line_shares_is_no_column(self) -> None:
        zone = self.lines("From Sofia", "To Giulia")
        words = self.placed(zone, [word("From", 10, 20, 1), word("Sofia", 70, 20, 1)],
                            [word("To", 10, 40, 2), word("Giulia", 120, 40, 2)])
        locate._tabs([(zone, words)])
        assert [block.lines[0].tabs for block in zone.blocks] == [None, None]

    def test_a_hanging_number(self) -> None:
        """c0281's `1.` before `Main roof.`, the item's next line under
        `Main roof.`"""
        zone = self.lines("1. Main roof", "tiles, probably", alone=False)
        words = self.placed(zone, [word("1.", 10, 20, 1), word("Main", 40, 20, 1),
                                   word("roof", 76, 20, 1)],
                            [word("tiles,", 40, 34, 2), word("probably", 92, 34, 2)])
        locate._tabs([(zone, words)])
        assert zone.blocks[0].lines[0].tabs == ((3, 40 / SIDE),)
        assert zone.blocks[0].lines[1].tabs is None

    def test_an_item_of_two_printed_lines_hangs(self) -> None:
        """c0281's items reach `locate` as one Cell of four printed lines."""
        zone = self.lines("1. Main roof tiles")
        words = self.placed(zone, [word("1.", 10, 20, 1), word("Main", 40, 20, 1),
                                   word("roof", 76, 20, 1), word("tiles", 40, 34, 2)])
        locate._tabs([(zone, words)])
        assert zone.blocks[0].lines[0].tabs == ((3, 40 / SIDE),)

    def test_a_paragraph_lines_are_not_compared(self) -> None:
        """A justified line's wide spaces fall where they fall."""
        zone = self.lines("Every business that", "makes something must", "answer a plain",
                          alone=False)
        words = self.placed(zone, [word("Every", 10, 20, 1), word("business", 70, 20, 1)],
                            [word("makes", 10, 34, 2), word("something", 70, 34, 2)],
                            [word("answer", 10, 48, 3), word("plain", 70, 48, 3)])
        locate._tabs([(zone, words)])
        assert all(line.tabs is None for line in zone.blocks[0].lines)

    def test_a_monospaced_word_space_is_no_step(self) -> None:
        """c0008's `Tax year` and `THE REVENUE`: a monospaced space is a
        letter wide, and two first words of one length line up."""
        zone = self.lines("Tax year 6 April", "THE REVENUE OFFICE")
        words = self.placed(zone, [word("Tax", 10, 20, 1), word("year", 42, 20, 1),
                                   word("6", 82, 20, 1), word("April", 98, 20, 1)],
                            [word("THE", 10, 40, 2), word("REVENUE", 42, 40, 2),
                             word("OFFICE", 106, 40, 2)])
        locate._tabs([(zone, words)])
        assert [block.lines[0].tabs for block in zone.blocks] == [None, None]

    def test_a_word_is_never_cut(self) -> None:
        """tesseract reads c0409's `Environnement` as `E` and `nvironnement`."""
        line = cell("Environnement")
        locate._tabbed(line, [[word("E", 10, 20, 1)], [word("nvironnement", 30, 20, 1)]])
        assert line.tabs is None

    def test_the_render_starts_each_part_where_the_page_does(self) -> None:
        zone = self.lines("1. Main roof", "tiles, probably", alone=False)
        zone.blocks[0].lines[0].bbox = at(10, 20, 112, 30)
        zone.blocks[0].lines[1].bbox = at(40, 34, 160, 44)
        zone.blocks[0].lines[0].tabs = ((3, 40 / SIDE),)
        page = Document(source=Source(path="p.png", sha256="0", width=SIDE, height=SIDE),
                        zones=[zone])
        drawn = render(page)
        assert "padding-left:30px;text-indent:-30px" in drawn
        assert ('<span style="display:inline-block;text-indent:0;box-sizing:border-box;'
                'padding-right:.3em;min-width:30px">1. </span>Main roof') in drawn
        assert Document.from_json(page.to_json()).zones[0].blocks[0].lines[0].tabs \
            == ((3, 40 / SIDE),)
        assert page.to_json().count('"tabs"') == 1

    def test_a_glyph_tesseract_did_not_read_is_no_gap(self) -> None:
        """c0024's `total = 0`: the `=` stands in the gap, mid-height."""
        ink = np.zeros((SIDE, SIDE), bool)
        row = [word("total", 10, 20, 1), word("0", 80, 20, 1)]
        assert locate._gapped(row, None, locate._blank(ink)) is not None
        ink[24:26, 60:70] = True
        assert locate._gapped(row, None, locate._blank(ink)) is None

    def test_leader_dots_on_the_baseline_leave_the_gap_blank(self) -> None:
        ink = np.zeros((SIDE, SIDE), bool)
        ink[29, 60:70:3] = True
        assert locate._blank(ink)(word("Name", 10, 20, 1), word("Amelia", 80, 20, 1))

    def test_leader_dots_go_with_the_part_before(self) -> None:
        """c0029's `Name ..... Amelia Stirling`: tesseract reads no dots."""
        line = cell("Name ..... Amelia Stirling")
        locate._tabbed(line, [[word("Name", 10, 20, 1)],
                              [word("Amelia", 200, 20, 1), word("Stirling", 254, 20, 1)]])
        assert line.tabs == ((11, 200 / SIDE),)

    def test_a_line_alone_is_drawn_as_a_row(self) -> None:
        zone = self.lines("Name Amelia")
        zone.blocks[0].lines[0].bbox = at(10, 20, 250, 30)
        zone.blocks[0].lines[0].tabs = ((5, 200 / SIDE),)
        page = Document(source=Source(path="p.png", sha256="0", width=SIDE, height=SIDE),
                        zones=[zone])
        drawn = render(page)
        assert ('<span style="display:inline-flex;width:100%;text-indent:0">'
                '<span style="flex:0 1 190px;box-sizing:border-box;padding-right:.3em">Name </span>'
                '<span style="flex:1 0 auto">Amelia</span></span>') in drawn
