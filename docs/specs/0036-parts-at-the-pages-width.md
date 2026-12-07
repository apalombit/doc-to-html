# A part beside others, as wide as the page draws it

**Status: shipped 2026-12-07.** Alessandro, after spec 0035: the step-1
pages it made worse had shapes following text set somewhere other than
the page does. He asked for the minimal change on the text's placement,
confirmed it ("go ahead and fix"), and kept it ("ok we keep this").
Branch `layout`, arm D2, dev pages only.

## The fault

In a row of parts set side by side (`render._band`), each part was given
its lane's share of the row: from where the page starts the part to where
it starts the next (`_lanes`). The page's gap is already inside that
share, and the stylesheet's `.band { gap:2rem }` was added on top. So
every part after the first started late, by up to 2rem a part, and the
shapes the layer draws round its lines (spec 0035) followed it there.

| page | drawn | the page |
|---|---|---|
| c0567 | card text 47 px from its picture; the card fills shifted | 14 px |
| c0023 | field labels and boxes 21, 14 and 7 px right of the page's; the checklist boxes past the right edge | at the page's |

## The change

On a parsed page (`_SLOTS`), each part with a lane is as wide as the
page draws it and followed by the page's room before the next part,
both as shares of the row. `_after` gives that room:
`flex:0 0 <width>%; box-sizing:border-box; margin-right:<room>%`. The
band's `column-gap` is 0. `border-box` matters: a padded part (a framed
box, a card, a chip) is otherwise its width *plus* its padding, and the
last part runs past the page's edge. The first draw had that bug (c0049,
c0568, probe_email), and the second draw fixed it. Today's pipeline is
untouched: the replay of `s14-result/` stays 21 of 21.

Not changed: `.columns` lanes (a Region's lanes, measured from its
splits), alignment inside a part, and tables, whose columns already come
from the page (`_column_shares`).

## Outcome

`S36-1` against `S36-0` (`4166104`), all 231 dev pages from `E2E-2`'s
regions: 171 pages move, none timed out. `S36-2` draws the
`border-box` fix on the 13 pages it concerns.

20 random moved pages (seed 3601), by eye:

| better | same | mixed | worse |
|---|---|---|---|
| 7 | 9 | 1 | 3 |

- *Better:* c0126 (header and party columns at the page's places),
  c0131 (`STATEMENT DATE` on one line, the balance cards at the page's
  places), c0152 and c0194 (a header line, a tip row, set together as
  printed), c0240 (the three boxes at the page's widths, the table no
  longer squeezed), c0568 and probe_email (cards and chips at the page's
  places); also both traced pages, c0567 and c0023.
- *Same:* c0012, c0049, c0063, c0246, c0443, c0521, c0536, letter_0016,
  newsletter_0008.
- *Mixed:* c0265, its header at the page's place, its title drawn smaller.
- *Worse, one cause:* where the browser draws something wider than the
  page does, it now meets the part beside it. The doubled gap used to
  hide that: c0585's display prices overlap `per user`, c0232's name
  touches its logo, and c0132's chart caption is fitted to tiny type.
  That is the face's width, not this change's arithmetic.

## What is left

- Alignment inside a part: c0023's `Observações` value is set 100 px in,
  and c0571's words are set right.
- A part drawn wider than the page's (the three worse pages above).
- `.columns` lanes, which may carry the same doubled gap; not measured.
