"""The Style Record — Thread 2/B, the palette and page-width increment.

Every test here runs offline with no model, which is the point of the thread:
ADR 0005 measures style from pixels precisely so that it is deterministic and
testable without Ollama.

**What this increment covers and what it does not.** Palette, page width and
the border finder, and the one part of the type scale that ships — a heading
drawn no larger than the page prints it. `style.py`'s module docstring holds
the numbers that keep the rest unshipped.

The border finder's one end-to-end test, through a real Conversion, lives in
`tests/test_list_and_figure.py::TestCards` beside the render it has to reach.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from doc_to_html.corpus import SOURCES, SWEEP
from doc_to_html.ir import (
    BBox,
    Block,
    Cell,
    Document,
    Kind,
    Reading,
    Role,
    Row,
    RowRole,
    Source,
    Style,
    Zone,
)
from doc_to_html.orchestrator import Conversion
from doc_to_html.preprocess import (
    MIN_BAND,
    MIN_ROW_GAP,
    content_ink,
    header_band,
    ink_bands,
    rectify,
)
from doc_to_html.render import render
from doc_to_html.style import (
    MIN_ACCENT_SHARE,
    box_around,
    boxes_for,
    chrome,
    dominant,
    glyph_height,
    heading_sizes,
    measure,
    modal,
    rectangles,
    type_lines,
)

from .replay import (
    ReplayTransport,
    break_zone,
    engines_replaying,
    geometry,
    recorded_for,
)

REPO = Path(__file__).resolve().parent.parent


def _read(text: str) -> Reading:
    return Reading(engine="test", text=text)


def page(colour: tuple[int, int, int],
         marks: list[tuple[tuple[int, int, int], tuple[int, int, int, int]]],
         ) -> np.ndarray:
    """A flat BGR page with coloured rectangles drawn on it.

    BGR, because `measure` takes the Rectified Image as OpenCV holds it and the
    swap to RGB is one of the things being tested. A test written in RGB would
    pass against a `measure` that had forgotten the swap.
    """
    image = np.full((200, 200, 3), 0, dtype=np.uint8)
    image[:, :] = colour[::-1]
    for rgb, (left, top, right, bottom) in marks:
        image[top:bottom, left:right] = rgb[::-1]
    return image


def tokens(html: str) -> dict[str, str]:
    """The custom properties the render's override block declares."""
    block = re.search(r"<style>:root \{(.*?)\}", html, re.S)
    if block is None:
        return {}
    return dict(
        part.strip().split(":", 1) for part in block.group(1).split(";")
        if part.strip()
    )


def sum_of(colour: str) -> int:
    return sum(int(n) for n in re.findall(r"\d+", colour))


class TestTheModalColour:
    """`modal` is the one rounding rule, shared with `scoring`."""

    def test_it_finds_the_colour_most_of_the_page_is(self) -> None:
        pixels = np.full((10, 10, 3), 250, dtype=np.int64)
        pixels[0:2, 0:2] = 10
        assert modal(pixels) == (248, 248, 248)

    def test_it_survives_channel_values_that_overflow_a_small_int(self) -> None:
        # The bug the docstring records: `g * 256` overflowing an int16 array
        # silently, and every page coming back the same colour.
        pixels = np.full((8, 8, 3), (200, 240, 210), dtype=np.uint8)
        assert modal(pixels) == (200, 240, 208)

    def test_no_pixels_is_not_an_exception(self) -> None:
        assert modal(np.zeros((0, 3), dtype=np.int64)) == (0, 0, 0)


class TestTheDominantColour:
    """`dominant` is what gets emitted as CSS, and it must be the page's own
    colour rather than the bucket's floor."""

    def test_a_white_page_is_white_and_not_nearly_white(self) -> None:
        """Reported from looking at a render beside its source: every white
        document was being laid on `#f8f8f8`, because `255 // 8 * 8` is 248.
        Invisible in `background_delta`, obvious on the screen."""
        assert dominant(np.full((10, 10, 3), 255, dtype=np.uint8)) == (255, 255, 255)
        assert modal(np.full((10, 10, 3), 255, dtype=np.uint8)) == (248, 248, 248)

    def test_a_black_page_is_black(self) -> None:
        assert dominant(np.zeros((10, 10, 3), dtype=np.uint8)) == (0, 0, 0)

    def test_the_bucket_still_picks_the_winner(self) -> None:
        """The bucketing is not abandoned, only stopped from naming the colour:
        near-identical antialiased shades still count as one, and the winner's
        own pixels then say what it is."""
        pixels = np.full((10, 10, 3), 250, dtype=np.int64)
        pixels[0, 0] = 251
        pixels[0, 1] = 252   # same bucket as 250, so the ground is one thing
        pixels[1:4, :] = 10  # a smaller, darker region
        assert dominant(pixels) == (250, 250, 250)

    def test_no_pixels_is_not_an_exception(self) -> None:
        assert dominant(np.zeros((0, 3), dtype=np.int64)) == (0, 0, 0)


class TestMeasuringAPage:
    def test_a_white_page_renders_on_white(self) -> None:
        measured = measure(page((255, 255, 255), [((26, 26, 26), (10, 10, 190, 60))]))
        assert measured.page_bg == (255, 255, 255)

    def test_a_light_page_reads_light(self) -> None:
        measured = measure(page((255, 255, 255), [((26, 26, 26), (10, 10, 190, 60))]))
        assert measured.page_bg == (255, 255, 255)
        assert sum(measured.ink) < 120

    def test_a_dark_page_read_through_rectification_stays_dark(self) -> None:
        """The reason `inverted` is a parameter rather than something inferred.

        `rectify` has already turned the page over by the time anything
        downstream sees it, so the image handed to `measure` is light — and
        measuring it as it stands reports white paper for a page printed on
        near-black.
        """
        turned_over = page((255, 255, 255), [((26, 26, 26), (10, 10, 190, 60))])

        as_it_stands = measure(turned_over)
        as_printed = measure(turned_over, inverted=True)

        assert sum(as_it_stands.page_bg) > sum(as_printed.page_bg)
        assert sum(as_printed.page_bg) < 120
        assert sum(as_printed.ink) > 600

    def test_an_accent_is_found_where_the_page_has_one(self) -> None:
        marked = page(
            (255, 255, 255),
            [((26, 26, 26), (20, 90, 180, 130)),
             ((11, 87, 208), (20, 20, 180, 60))],
        )
        measured = measure(marked)
        assert measured.accent is not None
        red, green, blue = measured.accent
        assert blue > red

    def test_an_accent_is_not_invented_on_a_page_without_one(self) -> None:
        """A fabricated accent is a T5 finding, not a harmless default.

        The scorer compares the most-saturated non-neutral on each side, so
        giving a grey page an accent turns a clean palette delta into a
        difference the render caused.
        """
        assert measure(page((255, 255, 255),
                            [((26, 26, 26), (10, 10, 190, 60))])).accent is None

    def test_a_hue_smaller_than_the_threshold_is_antialiasing(self) -> None:
        speck = page((255, 255, 255), [((26, 26, 26), (10, 10, 190, 60))])
        speck[0:1, 0:1] = (208, 87, 11)  # BGR; 1 of 40000 pixels
        assert 1 / 40000 < MIN_ACCENT_SHARE
        assert measure(speck).accent is None

    def test_a_shaded_band_is_the_pages_furniture(self) -> None:
        shaded = page(
            (255, 255, 255),
            [((26, 26, 26), (20, 90, 180, 130)),
             ((224, 224, 224), (20, 20, 180, 60))],
        )
        measured = measure(shaded)
        assert measured.shade is not None
        assert sum(measured.ink) < sum(measured.shade) < sum(measured.page_bg)

    def test_a_plain_page_has_no_furniture(self) -> None:
        assert measure(page((255, 255, 255),
                            [((26, 26, 26), (10, 10, 190, 60))])).shade is None

    def test_a_greyscale_image_gets_the_house_palette_rather_than_a_guess(
            self) -> None:
        """Not every caller holds three channels, and a wrong palette is worse
        than none: the default Style is what the renderer already draws."""
        assert measure(np.full((40, 40), 200, dtype=np.uint8)) == Style()


class TestMeasuringTheCorpus:
    """Two real documents, because a synthetic page cannot fail the way a
    photograph of a real one can."""

    def test_darkdeck_is_measured_as_the_dark_page_it_is(self) -> None:
        rectified = rectify(REPO / SOURCES["darkdeck_0009"].png)
        measured = measure(rectified.image, inverted=rectified.inverted)

        assert rectified.inverted, "rectify should have turned this page over"
        assert sum(measured.page_bg) < sum(measured.ink)
        assert sum(measured.page_bg) < 200

    def test_a_light_document_is_not_turned_over(self) -> None:
        rectified = rectify(REPO / SOURCES["invoice_0001"].png)
        measured = measure(rectified.image, inverted=rectified.inverted)

        assert not rectified.inverted
        assert sum(measured.page_bg) > sum(measured.ink)


def document(**fields: object) -> Document:
    doc = Document(source=Source(path="x.png", sha256="0" * 64,
                                 width=1164, height=900))
    for name, value in fields.items():
        setattr(doc, name, value)
    return doc


class TestTheRecordSurvivesTheIR:
    """A-1 shipped a decoder that dropped `Gap.ink_share` silently, so findings
    printed 0% while their own note said 3.2%. `_decode_document` builds each
    object field by field, so every new field is that bug waiting. One test per
    field, and they are cheap."""

    def test_the_page_width_round_trips(self) -> None:
        back = Document.from_json(document(page_px=1164).to_json())
        assert back.page_px == 1164

    def test_the_palette_round_trips_as_tuples_not_lists(self) -> None:
        style = Style(page_bg=(0, 0, 0), ink=(192, 200, 216),
                      accent=(64, 136, 208), shade=(16, 24, 32))
        back = Document.from_json(document(style=style).to_json())

        assert back.style == style
        assert isinstance(back.style.page_bg, tuple) if back.style else False

    def test_an_absent_record_round_trips_as_absent(self) -> None:
        back = Document.from_json(document().to_json())
        assert back.style is None
        assert back.page_px is None

    def test_an_ir_written_before_this_existed_still_decodes(self) -> None:
        raw = document().to_json()
        older = raw.replace('"style": null,', "").replace('"page_px": null,', "")
        back = Document.from_json(older)
        assert back.style is None and back.page_px is None


class TestTheRendererReacts:
    def test_an_unmeasured_document_renders_exactly_as_it_always_did(
            self) -> None:
        html = render(document())
        assert html.count("<style>") == 1
        assert "max-width:52rem" in html.replace(" ", "")

    def test_the_measured_palette_wins_over_the_house_one(self) -> None:
        """The override block must come *after* the base stylesheet.

        The base carries a `prefers-color-scheme: dark` block, and a measured
        palette declared above it loses to that block on any machine in dark
        mode — the same harness fault Thread 0 spent a day finding, arriving by
        a different route.
        """
        html = render(document(style=Style(page_bg=(0, 0, 0),
                                           ink=(192, 200, 216))))
        assert html.index("prefers-color-scheme") < html.index("<style>:root")

    def test_the_measured_width_is_carried_but_not_yet_drawn(self) -> None:
        """Measured, traced, round-tripped — and deliberately not rendered.

        Run `89-style-record` set `.doc` to the source's width and
        `invoice_0002`'s `beside_agreement` fell 0.640 -> 0.295, isolated to the
        width by re-rendering that run's own IR with the palette held fixed. It
        is a hard-tier regression and its cause is the band model, which is
        A2's. `render.py` records what would have to become true for this to be
        re-tried; this test is what stops it being switched on by accident in
        the meantime.
        """
        html = render(document(page_px=1164))
        assert "width:1164px" not in html
        assert "max-width:52rem" in html.replace(" ", "")
        assert Document.from_json(document(page_px=1164).to_json()).page_px == 1164

    def test_a_measured_page_declares_its_ground_and_ink(self) -> None:
        html = render(document(style=Style(page_bg=(255, 255, 255),
                                           ink=(26, 26, 26))))
        declared = tokens(html)
        assert declared["--page-bg"] == "rgb(255,255,255)"
        assert declared["--ink"] == "rgb(26,26,26)"

    def test_rules_and_muted_text_follow_the_ground_rather_than_staying_light(
            self) -> None:
        """`--muted:#666` and `--rule:#e0e0e0` are grey-on-white by design.

        On `darkdeck_0009`'s near-black they stop meaning what they are named:
        the muted text goes near-invisible and the hairline rule becomes the
        brightest thing on the page. Both are derived from the measured pair
        instead, and the test is the ordering, not the exact value.
        """
        declared = tokens(render(document(style=Style(page_bg=(0, 0, 0),
                                                      ink=(192, 200, 216)))))
        ink, ground = sum_of(declared["--ink"]), sum_of(declared["--page-bg"])
        assert ground < sum_of(declared["--rule"]) < sum_of(declared["--muted"])
        assert sum_of(declared["--muted"]) < ink

    def test_a_light_page_keeps_the_values_those_constants_had(self) -> None:
        """The derivation may not be a change of behaviour on a white page.

        Fourteen of fifteen corpus documents are light, so a derivation that
        drifted from the shipped constants would move every one of them for no
        reason and muddy whatever the checkpoint measures.
        """
        declared = tokens(render(document(style=Style(page_bg=(255, 255, 255),
                                                      ink=(26, 26, 26)))))
        assert abs(sum_of(declared["--rule"]) - 0xE0 * 3) < 12   # was #e0e0e0
        assert abs(sum_of(declared["--shade"]) - 0xF4 * 3) < 12  # was #f4f4f4
        assert abs(sum_of(declared["--muted"]) - 0x66 * 3) < 12  # was #666

    def test_an_accent_is_declared_and_deliberately_not_spent(self) -> None:
        """Measured, recorded, and applied to nothing — for now.

        Two spends were tried and both invented the colour somewhere the source
        does not put it: colouring `h1` text turned all of `sample_css_0004`'s
        dark navy headings blue, and underlining `h1` instead drew three rules
        on `sample_semantic_0005` that its source does not have. Where a page
        puts its accent is a detection problem, not a palette one. The token
        stays so a later pass can spend it without re-measuring.
        """
        html = render(document(style=Style(page_bg=(255, 255, 255),
                                           ink=(26, 26, 26),
                                           accent=(11, 87, 208))))
        assert "--accent:rgb(11,87,208)" in html
        assert "var(--accent)" not in html.split("</style>")[-1]
        assert "h1 { color:var(--accent)" not in html
        assert "border-bottom:2px solid var(--accent)" not in html

    def test_a_page_with_no_accent_declares_none(self) -> None:
        html = render(document(style=Style(page_bg=(255, 255, 255),
                                           ink=(26, 26, 26))))
        assert "--accent:rgb" not in html
        assert "var(--accent)" not in html.split("</style>")[-1]
        assert "border-bottom:2px solid var(--accent)" not in html

    def test_the_shade_token_is_derived_and_never_the_measured_one(self) -> None:
        """A page-wide shade measurement is not evidence that the page has a
        fill, and using it as one put beige bars on `receipt_0010` and tan ones
        on `menu_0012`, whose sources draw no fill anywhere. The token is
        derived from the measured pair instead — it can never introduce a hue —
        and real fills travel per Zone, inline. See `render._style_css`."""
        measured = Style(page_bg=(255, 255, 255), ink=(26, 26, 26),
                         shade=(185, 166, 137))
        declared = tokens(render(document(style=measured)))
        assert declared["--shade"] != "rgb(185,166,137)"
        red, green, blue = (int(n) for n in re.findall(r"\d+", declared["--shade"]))
        assert red == green == blue, "a derived shade cannot carry a hue"

    def test_a_dark_page_gets_a_dark_shade(self) -> None:
        declared = tokens(render(document(style=Style(page_bg=(0, 0, 0),
                                                      ink=(192, 200, 216)))))
        assert sum_of(declared["--shade"]) < 120

    def test_the_document_still_renders_its_content(self) -> None:
        """A palette change that broke the body would show here before it showed
        in `project()`."""
        zone = Zone(kind=Kind.PROSE, bbox=BBox(0.0, 0.0, 1.0, 1.0))
        html = render(document(zones=[zone], page_px=800,
                               style=Style(page_bg=(255, 255, 255),
                                           ink=(26, 26, 26))))
        assert '<div class="doc">' in html
        assert "<section" in html


# --- the border finder ------------------------------------------------------


def sheet(width: int = 400, height: int = 400,
          ground: tuple[int, int, int] = (255, 255, 255)) -> np.ndarray:
    image = np.full((height, width, 3), 0, dtype=np.uint8)
    image[:, :] = ground[::-1]
    return image


def draw_box(image: np.ndarray, box: tuple[int, int, int, int],
             rule: tuple[int, int, int] = (225, 232, 237),
             fill: tuple[int, int, int] | None = None,
             thickness: int = 1) -> None:
    """A rule around a rectangle, optionally over a fill, in the real colours.

    `#e1e8ed` on `#f7f9fb` is `sample_css_0004`'s actual card: the rule's grey
    is 230, well above `preprocess.INK_LEVEL`, so it is not ink and never
    reaches the mask the Zone box is snapped against.
    """
    left, top, right, bottom = box
    if fill is not None:
        image[top:bottom, left:right] = fill[::-1]
    for t in range(thickness):
        image[top + t, left:right] = rule[::-1]
        image[bottom - 1 - t, left:right] = rule[::-1]
        image[top:bottom, left + t] = rule[::-1]
        image[top:bottom, right - 1 - t] = rule[::-1]


def write_text(image: np.ndarray, rows: list[tuple[int, int, int]]) -> None:
    """Dark bars standing in for lines of type."""
    for top, left, right in rows:
        image[top:top + 6, left:right] = (26, 26, 26)


class TestFindingTheDrawnBoxes:
    """A rule is a property of the page, not of a Zone's crop.

    The crop is snapped onto content ink and `preprocess.content_ink` deletes
    separators from that mask by name — "a horizontal rule, a panel border, a
    column divider" — so the rule is not merely outside the box, it is
    invisible to the thing that placed the box.
    """

    def test_a_drawn_card_is_found_where_it_is_drawn(self) -> None:
        image = sheet()
        draw_box(image, (40, 40, 360, 200), fill=(247, 249, 251))
        write_text(image, [(70, 60, 300), (90, 60, 250)])

        found = rectangles(image, ground=(255, 255, 255))

        assert len(found) == 1
        box = found[0]
        assert box.left * 400 == 40 and box.top * 400 == 40
        assert round(box.right * 400) == 360 and round(box.bottom * 400) == 200

    def test_a_rectangle_bigger_than_the_page_guard_is_the_page(self) -> None:
        """`invoice_0001`'s only drawn box is the frame round the whole
        invoice, at 0.981 of the page. Unguarded, every Zone on that page sits
        inside it and every Zone is a card."""
        image = sheet()
        draw_box(image, (4, 4, 396, 396))
        write_text(image, [(60, 40, 300)])

        assert rectangles(image, ground=(255, 255, 255)) == ()

    def test_a_tick_box_is_drawn_and_is_not_a_panel(self) -> None:
        """`form_0007` draws 30 full boxes and 16 are checkboxes and
        single-character cells. Reporting them would card every tick."""
        image = sheet()
        draw_box(image, (40, 40, 54, 54))

        assert rectangles(image, ground=(255, 255, 255)) == ()

    def test_prose_is_not_a_rectangle(self) -> None:
        """What separates a card from a block of text, with no second
        detector: a paragraph's bounding box has ink on a small fraction of
        each edge, and `_bordered` wants 80%."""
        image = sheet()
        write_text(image, [(60 + n * 20, 40, 340 - (n % 3) * 40) for n in range(8)])

        assert rectangles(image, ground=(255, 255, 255)) == ()

    def test_two_cards_do_not_weld_into_one(self) -> None:
        image = sheet(height=500)
        draw_box(image, (40, 40, 360, 200), fill=(247, 249, 251))
        draw_box(image, (40, 230, 360, 400), fill=(247, 249, 251))

        assert len(rectangles(image, ground=(255, 255, 255))) == 2

    def test_a_rule_resampled_across_two_lines_is_still_a_rule(self) -> None:
        """Spec 0018, B1: on a photographed page a 1px rule falls across two
        lines, and where the outer one is the blur's fringe, too faint to
        tell from the page, the edge is read on the line inside it."""
        image = sheet()
        draw_box(image, (40, 40, 360, 200), rule=(200, 200, 200))
        fringe = (246, 246, 246)[::-1]
        image[40, 40:220] = fringe       # the top edge's first half, faint
        image[41, 40:220] = (200, 200, 200)
        image[40:120, 40] = fringe       # the left edge's first half
        image[40:120, 41] = (200, 200, 200)

        assert len(rectangles(image, ground=(255, 255, 255))) == 1

    def test_a_dark_page_is_measured_on_its_own_polarity(self) -> None:
        """`darkdeck_0009` and `cv_0013` are printed light on dark, and
        `rectify` turns them over before anything downstream sees them."""
        image = sheet(ground=(18, 22, 28))
        draw_box(image, (40, 40, 360, 200), rule=(70, 78, 90),
                 fill=(30, 36, 44))
        turned = 255 - image

        found = rectangles(turned, ground=(18, 22, 28), inverted=True)

        assert len(found) == 1


class TestGivingAZoneItsBox:
    def test_the_smallest_containing_rectangle_wins(self) -> None:
        """A card inside a panel inside a page is three containers and only
        the nearest one is this Zone's own chrome."""
        outer = BBox(0.0, 0.0, 1.0, 1.0)
        inner = BBox(0.1, 0.1, 0.5, 0.5)
        zone = BBox(0.2, 0.2, 0.3, 0.3)

        assert box_around(zone, (outer, inner)) == inner

    def test_a_zone_no_rectangle_holds_gets_none(self) -> None:
        assert box_around(BBox(0.6, 0.6, 0.9, 0.9),
                          (BBox(0.1, 0.1, 0.5, 0.5),)) is None

    def test_a_zone_straddling_two_cards_is_not_boxed(self) -> None:
        left = BBox(0.05, 0.1, 0.45, 0.9)
        right = BBox(0.55, 0.1, 0.95, 0.9)

        assert box_around(BBox(0.1, 0.2, 0.9, 0.8), (left, right)) is None

    def test_a_zone_snapped_a_pixel_outside_its_rounded_corner_keeps_it(self) -> None:
        card = BBox(0.10, 0.10, 0.50, 0.50)

        assert box_around(BBox(0.099, 0.10, 0.50, 0.50), (card,)) == card


class TestChromeNoLongerGuessesABorder:
    def test_a_tight_line_of_type_is_not_a_bordered_region(self) -> None:
        """Asking a crop directly was not merely blind, it was wrong: a crop
        cut tight around one line of type has ink on all four of its edges."""
        line = np.full((8, 120, 3), 255, dtype=np.uint8)
        line[1:7, 2:118] = 26

        assert chrome(line, ground=(255, 255, 255)).bordered is False

    def test_what_the_page_found_is_what_is_reported(self) -> None:
        plain = np.full((40, 200, 3), 255, dtype=np.uint8)

        assert chrome(plain, ground=(255, 255, 255), bordered=True).bordered
        assert not chrome(plain, ground=(255, 255, 255)).bordered


class TestFindingBoxesInTheCorpus:
    """Synthetic pages cannot fail the way a real one can, and the fault this
    increment replaces was a detector that answered zero on all fifteen."""

    def test_the_carded_documents_get_their_cards(self) -> None:
        # Spec 0012 step 0, from the source HTML: pricing's three `.plan`
        # cards — a box inside a card, its button, is one component with
        # it — and the timetable's table, ruled both ways, whose frame is
        # one drawn box as `invoice_0002`'s bordered tables are. Since step
        # U the certificate is not warped to its frame, and its `.frame`
        # (6px double) and `.inner` (1px) are two boxes on the page.
        for name, expected in (("sample_css_0004", 2), ("darkdeck_0009", 5),
                               ("nonlatin_0014", 2), ("catalogue_0015", 9),
                               ("pricing_0017", 3), ("timetable_0019", 1),
                               ("certificate_0021", 2)):
            rectified = rectify(REPO / SOURCES[name].png)
            plain = rectified.plain if rectified.plain is not None \
                else rectified.image
            ground = measure(plain, inverted=rectified.inverted).page_bg
            found = rectangles(plain, ground=ground,
                               inverted=rectified.inverted)
            assert len(found) == expected, f"{name}: {len(found)} rectangles"

    def test_a_photographed_catalogue_keeps_its_nine_cards(self, tmp_path: Path) -> None:
        """Spec 0018, B1: on its 1.5° twin, `tools/twins.py`, the catalogue's
        cards were two of nine before an edge was read two lines deep, and
        its 3×3 grid was lost on all five twins."""
        import importlib.util
        import sys

        import cv2

        spec = importlib.util.spec_from_file_location("twins", REPO / "tools" / "twins.py")
        assert spec is not None and spec.loader is not None
        twins = importlib.util.module_from_spec(spec)
        sys.modules["twins"] = twins
        spec.loader.exec_module(twins)
        page = cv2.imread(str(REPO / SOURCES["catalogue_0015"].png), cv2.IMREAD_COLOR)
        picture, _ = twins.draw(page, twins.TWINS["t1.5"])
        cv2.imwrite(str(tmp_path / "twin.png"), picture)
        rectified = rectify(tmp_path / "twin.png")
        plain = rectified.plain if rectified.plain is not None else rectified.image
        ground = measure(plain, inverted=rectified.inverted).page_bg
        assert len(rectangles(plain, ground=ground, inverted=rectified.inverted)) == 9

    def test_documents_that_draw_no_box_get_none(self) -> None:
        """The failure mode this replaces went the other way — the old
        `section.titled` rule carded roughly ten of fifteen documents whose
        sources draw nothing of the kind."""
        # The letter and the paper draw rules and no box; the ticket is a
        # photographed card whose strips run to its edges.
        for name in ("sample_table_0003", "statement_0006", "receipt_0010",
                     "menu_0012", "cv_0013", "report_0011",
                     "newsletter_0008", "sample_semantic_0005",
                     "letter_0016", "paper_0018", "ticket_0020"):
            rectified = rectify(REPO / SOURCES[name].png)
            plain = rectified.plain if rectified.plain is not None \
                else rectified.image
            ground = measure(plain, inverted=rectified.inverted).page_bg
            found = rectangles(plain, ground=ground,
                               inverted=rectified.inverted)
            assert found == (), f"{name}: invented {len(found)} rectangles"

    def test_every_sweep_document_is_covered_by_one_of_those_lists(self) -> None:
        """So a document added to the corpus cannot quietly go unchecked."""
        carded = {"sample_css_0004", "darkdeck_0009", "nonlatin_0014",
                  "catalogue_0015", "pricing_0017", "timetable_0019",
                  "certificate_0021"}
        plain_pages = {"sample_table_0003", "statement_0006", "receipt_0010",
                       "menu_0012", "cv_0013", "report_0011",
                       "newsletter_0008", "sample_semantic_0005",
                       "letter_0016", "paper_0018", "ticket_0020"}
        # invoice_0001 is the page-guard case and invoice_0002 and form_0007
        # are counted in the run report rather than pinned here: form_0007
        # finds 13 of its 14 in-range boxes and that number is a measurement,
        # not a target.
        known = carded | plain_pages | {"invoice_0001", "invoice_0002",
                                        "form_0007"}
        assert set(SWEEP) - known == set()


class TestOneRectangleOneZone:
    """A rectangle several Zones sit inside is a container, and no Zone's own
    chrome. `darkdeck_0009`'s OPEN RISKS panel holds six Zones; giving it to
    each draws six boxes where the page draws one."""

    def test_a_panel_holding_several_zones_is_given_to_none_of_them(self) -> None:
        panel = BBox(0.6, 0.3, 0.97, 0.65)
        inside = [BBox(0.62, 0.32, 0.95, 0.38), BBox(0.62, 0.40, 0.95, 0.46),
                  BBox(0.62, 0.48, 0.95, 0.54)]

        assert boxes_for(inside, (panel,)) == [None, None, None]

    def test_a_card_holding_one_zone_keeps_it(self) -> None:
        card = BBox(0.05, 0.1, 0.45, 0.5)

        assert boxes_for([BBox(0.07, 0.12, 0.43, 0.48)], (card,)) == [card]

    def test_a_zone_with_no_box_does_not_take_one_from_a_neighbour(self) -> None:
        card = BBox(0.05, 0.1, 0.45, 0.5)
        zones = [BBox(0.07, 0.12, 0.43, 0.48), BBox(0.55, 0.1, 0.95, 0.5)]

        assert boxes_for(zones, (card,)) == [card, None]

    def test_a_zone_without_geometry_is_carried_through(self) -> None:
        assert boxes_for([None], (BBox(0.1, 0.1, 0.9, 0.9),)) == [None]

    def test_a_thin_bordered_strip_is_kept_however_little_of_it_is_ink(self) -> None:
        """A ratio test was measured and rejected: `sample_css_0004`'s genuine
        cards sit at 0.26-0.34 of their rectangle, `darkdeck_0009`'s false ones
        at 0.03-0.15, and `invoice_0002`'s real `Services / Products` strip at
        0.04. Only the number of claimants separates them."""
        strip = BBox(0.03, 0.30, 0.97, 0.34)

        assert boxes_for([BBox(0.04, 0.305, 0.20, 0.335)], (strip,)) == [strip]


# --- the renderer's own legibility and width rules --------------------------


class TestInkAgainstTheZonesOwnFill:
    """An ink measured against the *page* says nothing about a region the page
    does not share a colour with.

    `cv_0013`'s page ground reads white, its ink reads (38,51,63), and its
    sidebar Zone's measured fill is **(38,51,63) — the same colour**. The
    renderer painted the panel and set the type on it in the panel's own
    colour, so the whole sidebar arrived invisible while T1 counted every word
    of it as present.
    """

    def test_ink_equal_to_the_fill_is_replaced(self) -> None:
        from doc_to_html.render import INK_ON_DARK, _readable_on

        assert _readable_on((38, 51, 63), (38, 51, 63)) == INK_ON_DARK

    def test_a_light_fill_that_the_page_ink_suits_is_left_alone(self) -> None:
        from doc_to_html.render import _readable_on

        assert _readable_on((246, 248, 250), (26, 26, 26)) is None

    def test_a_dark_fill_takes_light_ink_and_a_light_one_dark(self) -> None:
        from doc_to_html.render import INK_ON_DARK, INK_ON_LIGHT, _readable_on

        assert _readable_on((18, 22, 28), (18, 22, 28)) == INK_ON_DARK
        assert _readable_on((250, 250, 250), (250, 250, 250)) == INK_ON_LIGHT

    def test_the_override_reaches_the_rendered_zone(self) -> None:
        from doc_to_html.ir import Style
        from doc_to_html.render import render

        doc = document(style=Style(page_bg=(255, 255, 255), ink=(38, 51, 63),
                                   accent=None, shade=(230, 230, 230)))
        doc.zones = [Zone(kind=Kind.PROSE, fill=(38, 51, 63))]

        assert "color:rgb(232,232,232)" in render(doc)


class TestReservingRoomForWideContent:
    """`.band > * { flex:1 1 12rem; min-width:0 }` lets a flex child shrink
    below its own content, and `.table-wrap`'s `overflow-x:auto` then clips it
    — silently, in a screenshot. Three renders clipped and no source did."""

    def test_a_table_reserves_room_per_column(self) -> None:
        from doc_to_html.render import COLUMN_REM, _reserved

        zone = Zone(kind=Kind.TABLE,
                    rows=[Row(cells=[Cell() for _ in range(7)])])

        assert _reserved(zone) == 7 * COLUMN_REM

    def test_a_pairs_list_reserves_nothing_and_that_is_measured(self) -> None:
        """Every reservation large enough to stop `cv_0013`'s sidebar clipping
        cost `beside_agreement`, which is the hard tier. See `PAIRS_REM`."""
        from doc_to_html.render import PAIRS_REM, _reserved

        assert PAIRS_REM == 0.0
        assert _reserved(Zone(kind=Kind.PAIRS)) == 0.0

    def test_prose_reserves_nothing(self) -> None:
        from doc_to_html.render import _reserved

        assert _reserved(Zone(kind=Kind.PROSE)) == 0.0

    def test_the_reservation_is_capped_at_the_band(self) -> None:
        """A twenty-column table must not push the page wider than itself."""
        from doc_to_html.render import render

        doc = document()
        doc.zones = [Zone(kind=Kind.TABLE,
                          rows=[Row(cells=[Cell() for _ in range(20)])])]

        assert "min-width:min(120rem,100%)" in render(doc)


class TestATableHeaderRowKeepsItsFill:
    """A header row the source fills is drawn filled, in the source's colour.

    `nonlatin_0014` prints its table's header row white on `#1c4f7c` and
    `statement_0006` on `#16202b`; both rendered as the house's pale
    `--shade`. Nothing was wrong with the reading — the rows were right and
    `RowRole.header` named the row. Nothing measured its colour.

    **The title bar's measurement, pointed at the header row.** Same test —
    a band's fill counts only where it differs from what is under it — on the
    printed line `RowRole.header` names: the crop's first, or its second under
    a Title. Measured on `tests/frozen/a3-result/` it sets exactly four Zones,
    each the colour its source CSS declares: `nonlatin_0014` (28,79,124),
    `statement_0006` (22,32,43), and `invoice_0001`'s two tables (238,238,238).
    """

    DARK = (28, 79, 124)
    WHITE = (255, 255, 255)

    def table(self, *, titled: bool, bar: tuple[int, int, int] | None,
              body: tuple[int, int, int] | None = None) -> np.ndarray:
        """A header line, optionally on a bar, over three lines of type."""
        image = sheet(400, 160, ground=self.WHITE)
        if body is not None:
            image[:, :] = body[::-1]
        top = 0
        if titled:
            write_text(image, [(4, 10, 200)])
            top = 24
        if bar is not None:
            image[top:top + 22, :] = bar[::-1]
            image[top + 8:top + 14, 10:120] = (255, 255, 255)
        else:
            write_text(image, [(top + 8, 10, 120)])
        write_text(image, [(top + 40, 10, 300), (top + 60, 10, 300),
                           (top + 80, 10, 300)])
        return image

    def test_a_dark_header_bar_is_measured(self) -> None:
        crop = self.table(titled=False, bar=self.DARK)

        found = chrome(crop, ground=self.WHITE,
                       header_rows=header_band(crop, titled=False))

        assert found.header_fill == self.DARK

    def test_under_a_title_the_header_is_the_second_line(self) -> None:
        crop = self.table(titled=True, bar=self.DARK)
        band = header_band(crop, titled=True)

        assert band is not None and band[0] >= 24
        assert chrome(crop, ground=self.WHITE,
                      header_rows=band).header_fill == self.DARK

    def test_a_header_on_the_regions_own_fill_is_no_bar(self) -> None:
        """`darkdeck_0009`'s metric cards: the header line sits on the card's
        fill, and so does everything under it. A bar only exists where it
        differs from what is under it."""
        card = (26, 32, 41)
        crop = self.table(titled=False, bar=None, body=card)

        found = chrome(crop, ground=(18, 22, 28),
                       header_rows=header_band(crop, titled=False))

        assert found.fill == card
        assert found.header_fill is None

    def test_a_plain_header_line_is_no_bar(self) -> None:
        crop = self.table(titled=False, bar=None)

        assert chrome(crop, ground=self.WHITE,
                      header_rows=header_band(crop, titled=False)
                      ).header_fill is None

    def test_no_header_row_is_looked_for_unless_named(self) -> None:
        crop = self.table(titled=False, bar=self.DARK)

        assert chrome(crop, ground=self.WHITE).header_fill is None

    def test_a_header_needs_something_printed_under_it(self) -> None:
        """One line is not a header over a body, whatever it is filled with."""
        crop = sheet(400, 40, ground=self.WHITE)
        crop[5:27, :] = self.DARK[::-1]

        assert header_band(crop, titled=False) is None

    def test_the_fill_round_trips_as_a_tuple(self) -> None:
        doc = document()
        doc.zones = [Zone(kind=Kind.TABLE, header_fill=self.DARK)]

        back = Document.from_json(doc.to_json())

        assert back.zones[0].header_fill == self.DARK

    def test_the_header_is_drawn_on_it_in_legible_ink(self) -> None:
        doc = document(style=Style(page_bg=self.WHITE, ink=(26, 26, 26),
                                   accent=None, shade=None))
        doc.zones = [Zone(kind=Kind.TABLE, header_fill=self.DARK, complete=True,
                          rows=[Row(role=RowRole.HEADER, cells=[Cell()]),
                                Row(role=RowRole.DATA, cells=[Cell()])])]

        assert ('<thead style="--shade:rgb(28,79,124);color:rgb(232,232,232)">'
                in render(doc))

    def test_an_unmeasured_header_renders_exactly_as_before(self) -> None:
        doc = document()
        doc.zones = [Zone(kind=Kind.TABLE, complete=True, rows=[
            Row(role=RowRole.HEADER, cells=[Cell()]),
        ])]

        assert "<thead><tr>" in render(doc)


def type_page(rows: list[tuple[str, float]], *, width: int = 640,
              leading: float = 2.2, top: int = 20) -> tuple[np.ndarray, list[int]]:
    """A white BGR page, one line of Hershey type per `(text, scale)` row.

    Returns the page and each line's baseline row, so a test can put a Zone
    round the lines it means.
    """
    import cv2

    image = np.full((top + 20 + int(sum(40 * s * leading for _, s in rows)),
                     width, 3), 255, dtype=np.uint8)
    baselines = []
    y = top
    for text, scale in rows:
        y += int(30 * scale)
        cv2.putText(image, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, scale,
                    (0, 0, 0), max(1, int(round(2 * scale))), cv2.LINE_AA)
        baselines.append(y)
        y += int(40 * scale * (leading - 1)) + 4
    return image, baselines


def zone_round(image: np.ndarray, first: int, last: int, **fields: object) -> Zone:
    """A prose Zone boxed round the rows `first`..`last` of `image`."""
    height = image.shape[0]
    return Zone(kind=Kind.PROSE, complete=True,
                bbox=BBox(0.0, max(0, first) / height, 1.0,
                          min(height, last) / height), **fields)  # type: ignore[arg-type]


class TestAHeadingIsDrawnNoLargerThanItIsPrinted:
    """Q3 of the open-issues queue, the part of the type scale that ships.

    Every heading Block rendered as an `h1` at 1.6em, whatever the page
    printed: `invoice_0002`'s bold body-size `Acme Corporation` was the
    largest text on its page. A leading heading measured smaller than that is
    now drawn at its measured size. Sizing a heading *up* was measured at the
    source's own sizes and crossed the T1 ratchet — see `style.py`.
    """

    def test_a_wall_joining_four_lines_is_cleared_and_the_lines_part(
            self) -> None:
        """`invoice_0002`'s company block: the ACME tile's edge inks every row."""
        image, _ = type_page([("Acme Corporation", 0.6), ("Software house", 0.6),
                              ("Field 3, Moon", 0.6), ("info@acme.com", 0.6)],
                             leading=1.45)
        image[10:image.shape[0] - 10, 600:612] = 0
        mask = content_ink(image)

        assert len(ink_bands(mask.sum(axis=1), MIN_ROW_GAP, MIN_BAND)) == 1
        assert len(type_lines(mask)) == 4

    def test_a_capitals_crossbar_is_not_cut_off_its_own_line(self) -> None:
        """`sample_css_0004`'s `Sample HTML`: the `T`'s bar stands proud."""
        mask = np.zeros((40, 160), dtype=np.uint8)
        mask[5:9, 0:40] = 255        # the crossbar
        mask[5:35, 18:22] = 255      # the stem
        mask[15:35, 50:150] = 255    # the lowercase run beside it

        assert type_lines(mask) == [(5, 34)]

    def test_a_badge_with_its_type_knocked_out_is_not_a_glyph(self) -> None:
        """`catalogue_0015`'s SKU labels: white type on a dark badge."""
        mask = np.zeros((24, 80), dtype=np.uint8)
        mask[2:22, 5:70] = 255
        for left in (15, 30, 45):
            mask[8:16, left:left + 5] = 0

        assert glyph_height(mask, 0, 23) is None

    def test_a_body_size_heading_and_a_large_one_are_both_sized(
            self) -> None:
        image, base = type_page(
            [("Acme Corporation", 0.6),
             ("Software development and consulting", 0.6),
             ("Field three on the moon, by request", 0.6),
             ("Invoices are payable within thirty days", 0.6),
             ("Annual review", 1.2)], leading=2.6)
        small = zone_round(image, base[0] - 25, base[0] + 10,
                           blocks=[Block(kind="heading", lines=[Cell()])])
        body = zone_round(image, base[1] - 25, base[3] + 10,
                          blocks=[Block(kind="paragraph", lines=[Cell()])])
        large = zone_round(image, base[4] - 45, base[4] + 15,
                           blocks=[Block(kind="heading", lines=[Cell()])])

        sizes = heading_sizes(image, [small, body, large])

        assert sizes[0] is not None and 0.8 <= sizes[0] <= 1.2
        assert sizes[1] is None, "only a heading is sized"
        # Sized both ways since spec 0010, step D3: a heading set at twice
        # the body's type is drawn larger than the body, at what it measures —
        # 1.5 here, its capitals lacking the body's descenders.
        assert sizes[2] is not None and 1.4 <= sizes[2] <= 2.4

    def test_under_a_title_the_heading_is_the_second_line(self) -> None:
        image, base = type_page(
            [("RIVERSIDE", 1.2), ("Boathouse to reopen", 0.6),
             ("The towpath opens on the first of October", 0.6),
             ("The slipways follow a fortnight later", 0.6)], leading=2.6)
        titled = zone_round(image, base[0] - 45, base[1] + 10,
                            title="RIVERSIDE",
                            blocks=[Block(kind="heading", lines=[Cell()])])
        body = zone_round(image, base[2] - 25, base[3] + 10,
                          blocks=[Block(kind="paragraph", lines=[Cell()])])

        size = heading_sizes(image, [titled, body])[0]

        assert size is not None and 0.8 <= size <= 1.2

    def test_the_size_round_trips(self) -> None:
        doc = document()
        doc.zones = [Zone(kind=Kind.PROSE, blocks=[
            Block(kind="heading", lines=[Cell()], size=0.84)])]

        back = Document.from_json(doc.to_json())

        assert back.zones[0].blocks[0].size == 0.84

    def test_an_ir_written_before_the_size_existed_still_decodes(self) -> None:
        doc = document()
        doc.zones = [Zone(kind=Kind.PROSE, blocks=[Block(kind="heading")])]
        older = doc.to_json().replace('"size": null', '"_": null')

        assert Document.from_json(older).zones[0].blocks[0].size is None

    def test_a_sized_heading_renders_at_its_size_and_an_unsized_one_as_before(
            self) -> None:
        doc = document()
        doc.zones = [Zone(kind=Kind.PROSE, complete=True, blocks=[
            Block(kind="heading", lines=[Cell(readings=[_read("Acme")])],
                  size=1.0),
            Block(kind="heading", lines=[Cell(readings=[_read("Annual")])])])]

        html = render(doc)

        assert '<h1 style="font-size:1.00em">Acme</h1>' in html
        assert "<h1>Annual</h1>" in html

    def test_through_a_conversion_the_heading_is_measured(self) -> None:
        """The stage runs where a Conversion has Blocks to size, which a rule
        measured on IRs offline does not prove — `title_fill` shipped, was
        verified offline, and was set on no Zone in a conversion for a phase.

        `invoice_0001` replayed, with its sender's address answered as a
        heading over two address lines — the shape `invoice_0002`'s company
        block has. Every line of it is 16px on the page.
        """
        replies = break_zone(
            recorded_for("invoice_0001"), "invoice_0001", 2,
            '{"blocks": [{"kind": "heading", "lines": ["Sparksuite, Inc."]},'
            ' {"kind": "address", "lines": ["12345 Sunny Road",'
            ' "Sunnyville, CA 12345"]}]}')
        conversion = Conversion(source=REPO / "example" / "invoice.png",
                                engines=engines_replaying(ReplayTransport(replies),
                                                          geometry("invoice_0001")))
        document = conversion.run()

        blocks = document.zones[2].blocks
        assert blocks[0].kind == "heading"
        assert blocks[0].size is not None and 0.8 <= blocks[0].size <= 1.2
        assert blocks[1].size is None
        assert '<h1 style="font-size:' in render(document)


class TestTypeIsMeasuredInItsZonesOwnPolarity:
    """Spec 0010, step B3 — `cv_0013`'s dark sidebar on a light page. Measured
    as dark ink, its labels came back as no line at all or 1.6x the body, and
    were drawn at the house heading size, the largest type on the page."""

    def test_the_sidebar_labels_measure_smaller_than_the_body(self) -> None:
        import re
        from doc_to_html.ir import Document
        from doc_to_html.preprocess import rectify
        from doc_to_html.style import heading_sizes

        html = (REPO / "tests" / "frozen" / "s3-result" / "documents"
                / "cv_0013.html").read_text(encoding="utf-8")
        found = re.search(r'id="doc-ir">(.*?)</script>', html, re.S)
        assert found
        zones = Document.from_json(found.group(1).replace("<\\/", "</")).zones
        rectified = rectify(REPO / "example" / "cv.png")
        assert rectified.plain is not None
        sizes = heading_sizes(rectified.plain, zones)
        labels = {zone.blocks[0].lines[0].text: size
                  for zone, size in zip(zones, sizes)
                  if zone.blocks and zone.blocks[0].kind == "heading"
                  and zone.blocks[0].lines[0].text in ("CONTACT", "SOFTWARE",
                                                       "LANGUAGES")}
        assert set(labels) == {"CONTACT", "SOFTWARE", "LANGUAGES"}
        assert all(size is not None and size < 1.0 for size in labels.values())


class TestTypeIsDrawnAtThePagesSize:
    """Spec 0010, steps D1 and D2, measured on the floor's own Zones."""

    @staticmethod
    def floor(name: str) -> list:
        from doc_to_html.ir import Document
        html = (REPO / "tests" / "frozen" / "s3-result" / "documents"
                / f"{name}.html").read_text(encoding="utf-8")
        found = re.search(r'id="doc-ir">(.*?)</script>', html, re.S)
        assert found
        return Document.from_json(found.group(1).replace("<\\/", "</")).zones

    def test_the_body_is_read_within_a_tenth_of_its_css(self) -> None:
        """`newsletter_0008` sets its body at 12px and `statement_0006` at 12;
        `invoice_0001` at 16."""
        from doc_to_html.orchestrator import body_px
        from doc_to_html.preprocess import rectify

        for name, css in (("newsletter_0008", 12), ("statement_0006", 12),
                          ("invoice_0001", 16)):
            rectified = rectify(REPO / SOURCES[name].png)
            assert rectified.plain is not None
            found = body_px(rectified.plain, self.floor(name),
                            rectified.source.width)
            assert found is not None and abs(found - css) <= 0.1 * css, name

    def test_a_masthead_is_drawn_larger_than_its_body(self) -> None:
        from doc_to_html.preprocess import rectify
        from doc_to_html.style import title_sizes

        rectified = rectify(REPO / SOURCES["newsletter_0008"].png)
        assert rectified.plain is not None
        zones = self.floor("newsletter_0008")
        sizes = dict(zip((zone.title for zone in zones),
                         title_sizes(rectified.plain, zones)))
        assert sizes["The Castleton Chronicle"] is not None
        assert sizes["The Castleton Chronicle"] > 2.5


class TestALineTheCropsEdgeCuts:
    """Spec 0028 — c0063's title under a line whose foot ends inside the
    title's crop padding: the 4-pixel sliver was measured as the Title,
    below `SMALLEST_EM`, and the title kept the house size."""

    @staticmethod
    def letters(page: np.ndarray, top: int, height: int, left: int, right: int) -> None:
        """A row of L-shaped letters, `height` tall, dark on the paper."""
        for x in range(left, right, 12):
            page[top:top + height, x:x + 2] = 20
            page[top + height - 2:top + height, x:x + 8] = 20

    def page(self) -> tuple[np.ndarray, list[Zone]]:
        page = np.full((400, 800, 3), 255, np.uint8)
        # The line above, its foot in the title's crop padding (rows 104-107;
        # the title's box starts at 108).
        self.letters(page, 96, 12, 80, 480)
        self.letters(page, 115, 20, 80, 480)       # the title, twice the body
        for top in range(200, 300, 20):            # the body
            self.letters(page, top, 10, 80, 720)
        zones = [Zone(kind=Kind.PROSE, role=Role.BODY, bbox=BBox(0.1, 0.22, 0.6, 0.255),
                      band=0, column=0),
                 Zone(kind=Kind.PROSE, role=Role.BODY, bbox=BBox(0.1, 0.27, 0.6, 0.35),
                      title="The title", band=1, column=0),
                 Zone(kind=Kind.PROSE, role=Role.BODY, bbox=BBox(0.1, 0.5, 0.9, 0.75),
                      band=2, column=0)]
        return page, zones

    def test_the_title_is_measured_on_its_own_line(self) -> None:
        from doc_to_html.style import title_sizes
        page, zones = self.page()
        assert title_sizes(page, zones)[1] == 2.0

    def test_a_line_the_edge_does_not_cut_is_kept(self) -> None:
        from doc_to_html.style import title_sizes
        page, zones = self.page()
        page[96:108] = 255
        self.letters(page, 90, 12, 80, 480)        # ending above the crop
        assert title_sizes(page, zones)[1] == 2.0
