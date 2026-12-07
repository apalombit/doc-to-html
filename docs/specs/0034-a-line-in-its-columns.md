# A line set in its columns

**Status: shipped 2026-12-01.** Alessandro, after the review of global
format and style on `T33-2` (30 random dev pages), on its first fault
class: "tackle only #1 for now and verify on 20 docs". Branch `layout`,
arm D2, dev pages only. Baseline `T33-2`, spec 0033's last run.

---

## 1. The fault

A printed line often steps across a wide gap to a column: a hanging
number before its text, a label before its value, a contents title before
its page number. The parser returns such a line as one run of text, and
it is drawn so: the number runs into its text, the label into its value.
The criteria call a hanging number lost a major ("numbered steps drawn as
bullets, or a hanging number lost").

On 13 of the 30 pages reviewed on `T33-2`:

| what is flattened | pages |
|---|---|
| a hanging number or letter (`1.`, `1.1`, `(a)`) | c0281, c0290, c0308, c0336, c0068, probe_contract, c0045 |
| a label and its value (`From Sofia Lindqvist`) | probe_email, c0265, nonlatin_0014, c0187 |
| a contents line (`1.1 Pays du monde 10`) | c0409 |

All of them are lines of prose Zones.

## 2. The rule

**A line steps to a column where the page does** (`locate._tabs`, set as
`Cell.tabs`; drawn by `render._tabbed` and `render._hanging`).

tesseract's words give each gap. A gap is a step to a column only where
the column is shared: the gap alone does not tell them apart, since a
column's gap measured 1.2 to 7.3 letters and a justified line's word space
up to 1.5.

- **A line alone**, a paragraph of one line or a line of a Block that
  keeps its lines: a part starts where parts of other such lines of the
  page start (or, its last part, ends where theirs end: page numbers set
  flush right), in a quarter of its Zone's such lines, two at least. A
  step after the first needs a column's gap, three letters.
- **A paragraph's first printed line**, its first gap: where the
  paragraph's next printed line starts, right of where the first starts.
  That is a hanging number, and the paragraph is drawn with a hanging
  indent.
- The lines inside a paragraph are not compared with one another: a
  justified line's wide spaces fall where they fall.
- A word is never cut: a column starts after a space in the text.

The text stays whole. A part is drawn at least as wide as from where the
page starts it to where it starts the next, so the next starts where the
page starts it, or after the part where it is drawn longer. It is never
drawn over it.

Judged by eye against `T33-2` on 20 random pages of those it moves; no
page loses a letter or digit.

## 3. Rules

- Local models only; the vault stays closed.
- No panel page in a test or to tune anything.
- The replay of `s14-result/` stays 21 of 21: parsed pages only
  (`locate(…, parts=True)`).
- Simple and general, with no page-specific rule.

## 4. Progress — 2026-12-01

**`T34-1`, the rule as first built: 90 pages moved, none lost a letter
or digit.** Judging its first random 20 and the six pages it was built on
found three faults, each mended by a general rule:

- **A part drawn longer than printed ran into the next** (c0008's
  `Return by31/01/2027`): a part keeps a word space before the next
  (`render.TAB_SPACE`).
- **A box printed before a number split it from its full stop** (c0039's
  `☑ 1 | . Hall`): `checkboxes.restore` puts the box before the text and
  now shifts the columns with it.
- **A monospaced line's word spaces lined up by chance** (c0008's `Tax
  year`): a step spans two of the line's own word spaces at least
  (`locate.TAB_SPACES`).

**`T34-2`, a second random 20, found three more:**

- **A glyph tesseract did not read stood in the gap** (c0024's `total =
  0`, c0511's `Sibelius – Finlandia`, c0011's `Part time`): a gap is a
  step only where the page prints nothing in the middle of the line's
  height (`locate._blank`). Leader dots sit on the baseline.
- **Leader dots went with the value** (c0029's `Name | ..... Amelia`):
  text no word matched goes with the part before (`locate._cuts`,
  `before`).
- **A line drawn wider than its block wrapped its parts**, one word to
  a line (c0029, c0511): a line alone is drawn as one row
  (`inline-flex`). Its steps narrow where it is wider than the block, and
  its last part never does.

## 5. Outcome — `T33-2` to `T34-3`

- 60 of 231 dev pages move; none gains or loses a letter or digit; none
  past the time limit. The replay of `s14-result/` is 21 of 21.
- By eye, 20 random pages the earlier rounds had not opened: **19
  better, 1 the same, none worse**.

| | pages |
|---|---|
| better | c0045, c0055, c0068, c0181, c0199, probe_contract, probe_quiz (numbers hang as printed); c0335, c0345, c0317 (clause numbers hang, header labels in a column); c0227, c0157, probe_payslip (values set right of their labels, as printed); c0309, ticket_0020, c0565, c0427 (labels and values in columns); menu_0012 (most prices in their column); probe_minutes (item numbers apart from their headings) |
| same | c0093 |

Of the fault pages of the earlier rounds: c0029 and c0511 better
(values and durations flush right as printed), c0024 and c0011 as
`T33-2`, c0044 and c0488 better in part.

**Left**:
- a line whose gap tesseract does not see (menu_0012's `Potted brown
  shrimp 9.50`, c0488's `B Castle Street crossing ..... 0.4 km`);
- a hanging number's paragraph keeps its text indented on later lines
  only where the paragraph is one Block (probe_minutes' items);
- lines of a paragraph with more than one line are not compared with one
  another, by design: c0335's `2.1` under a heading stays as it was.

**Shipped — Alessandro, 2026-12-01: "cleanup - commit and ship".**
