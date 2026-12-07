# A cell's stack: a digit missed is no contradiction, words before ink

**Status: shipped 2026-12-01.** Alessandro, after spec 0032 shipped, on
its left cells: "go - test on 40 pages to be sure is not losing anything
and no doc specific fixes". Branch `layout`, arm D2, dev pages only.
Baseline `T32-4`, spec 0032's last run.

**Read first**: [`0032-cells-in-their-printed-lines.md`](0032-cells-in-their-printed-lines.md),
§3 and §6.

---

## 1. The fault

Spec 0032 finds a cell printed in two lines as a stack of tesseract's
lines (`locate._from_stack`) and cuts it where the page breaks it. Its
§6 left four cells drawn as one run-on line. Reading tesseract's words on
those two pages gives two causes, neither the one §6 names:

| cell | tesseract reads | why no stack |
|---|---|---|
| c0052 `A5 CITY` / `Marrowfield` | `as city` / `marrowfield` | the `5` read as `s`: the stack's digits must equal the cell's |
| c0052 `A7 DATE OF BIRTH` / `03/19/1988` | `at date of birth` / `03191988` | the `7` read as `t`, likewise |
| c0052 `A9 DAYTIME TELEPHONE` / `(502) 555-0136` | `a9 daytime telephone` / `502 s550 ui30e` | the number's digits read as letters |
| c0065 `3 DATE OF BIRTH` / `08/14/1987` | `3 date of birth` / `08141987` | `_from_grid` boxed it first on its label line, the row's height from a neighbour placed on its label alone; the stack revisits only a cell placed on a run of words |

## 2. The rule

1. **A digit missed is no contradiction** (`locate._missed`). A stack's
   digits are the printed ones, some missed: each read digit a printed
   one, in order. A digit read as another, `£24.20` for `£22.40`, still
   rules it out. For the stack only, whose lines under one another
   already pin the place; a run on one line keeps `place`'s exact digits.
2. **Words before ink.** The stack is looked for before the fallbacks
   that read ink (`_from_grid`, `_from_pairs`, `_from_ink`,
   `_from_marks`); they fill what the words could not.

Both general: no page, form or language named.

## 3. How it is judged

Every page the change moves: its drawn letters and digits counted before
and after, none lost. Forty of them, at random, judged by eye against
`T32-4` (all of them if fewer move).

## 4. Rules

- Local models only; the vault stays closed.
- No panel page in a test or to tune anything.
- The replay of `s14-result/` stays 21 of 21: parsed pages only
  (`locate(…, parts=True)`).
- Simple and general, with no page-specific rule.

## 5. Progress — 2026-12-01

**First built as planned, `T33-1`: 60 pages moved, none lost a letter
or digit, and both rules went too far.**

- *Words before ink* moved the stack ahead of `_from_grid`, which then
  took each row's height from cells already stacked two lines tall and
  boxed its own cells over label and value, and through a column's
  widest cell over the next column: c0095's values drawn bold, c0369's
  `图示` boxed over the whole figure, timetable_0019's lessons smaller,
  c0065's `5 TEST DATE` bold.
- *Each read digit a printed one, in order* let a stack drop a digit:
  c0312's `9. Termination.` placed on `termination` / `the`, from the
  clause below.

**Rebuilt, `T33-2`:**

1. **A character misread in place** (`locate._misread`): every digit
   either side stands opposite a character of the other, the same digit
   or a letter. `5`→`s` and `TEST`→`ils1` are misreads; a digit dropped,
   added or read as another digit contradicts.
2. **The grid's boxes stay; words outrank them.** The fallbacks run
   first, as before, and the stack revisits a table cell `_from_grid`
   boxed from ink. Where no stack is found the grid's box stays as it
   was.

c0052's A9 stays run-on: tesseract dropped digits from its number.
c0065's `5 TEST DATE` too: `5 ils1 date` does not open the cell.

## 6. Outcome — `T32-4` to `T33-2`

- 35 of 231 dev pages move; none gains or loses a letter or digit; no
  page past the time limit. The replay of `s14-result/` is 21 of 21.
- By eye, all 35: **18 better, 1 mixed, 4 slightly worse, 12 the same**.

| | pages |
|---|---|
| better | timetable_0019 (nearly every lesson subject over room and teacher), c0065 (`3 DATE OF BIRTH`), c0052 (A5, A7), c0095 (`TIME AT ADDRESS`), c0328 (three header fields), c0221 (`DATA DELLA RELAZIONE`), c0079 (header fields), c0152, c0177, c0167 (an item's second line under it, grey), c0179, c0320 (an address in its lines), c0197 (`22. UNITED STATES OF / AMERICA BY`), c0407 (a quote's lines), c0493 (small print set small), c0548 (intro on two lines), c0020 and c0404 slightly |
| mixed | c0360: `Paga / marzo` and `Complemento / a SMI 2025` as printed; three headers on one line in a wider column, the opening paragraph's indent lost |
| slightly worse | c0049, c0227, c0331: a cut line wraps again in a column drawn narrower than printed (`(couple`, `marginal`, `compter` alone; c0227's `7 jours` and `5 jours` wrapped); c0068: `Lampe L₂` cut at its subscript, which tesseract reads as a line of its own |
| same | c0012, c0075, c0141, c0235, c0253, c0312, c0317, c0336, c0345, c0419, c0464, c0545 |

The four slightly worse are spec 0032's left fault, a cut line wrapping
again, on cells now cut, and a subscript; none is a stack on the wrong
words.

**Shipped — Alessandro, 2026-12-01: "keep it and move to items about higher-level review of global format and style".**
