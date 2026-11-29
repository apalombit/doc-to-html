"""Each dev page's drawn height against its picture's — spec 0029, §6.

    python tools/heights.py <label> [--previous <label>] [--jobs 6]

reads `debug/runs/<label>/dump/glm-ocr_latest/<page>/document.html` (what
`tools/d2.py` writes), measures it in headless Chrome at its picture's
width (`projection`'s height: the body's box, or the ink's foot under it),
and writes `heights.json` beside the dump: per page the picture's height,
the drawn one and their ratio, every block whose type the page fitted
(`data-fit`), and what the page's height check names (`data-over`, spec
0029's third layer). It prints the counts §6 asks for; with `--previous`,
the pages that moved, each against that label's `heights.json`.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from PIL import Image  # noqa: E402

from doc_to_html import projection  # noqa: E402
from doc_to_html.corpus import names, page  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
ARM = "glm-ocr_latest"
AT = 0.02
TALL = 0.10

_FIT = re.compile(r'data-fit="([0-9.]+)"')
_OVER = re.compile(r'data-over="([^"]*)"')


def measure(name: str, html: Path) -> dict[str, object]:
    """One page: its picture's size, its drawn height, and what it fitted."""
    with Image.open(page(name).png_path(REPO)) as picture:
        wide, tall = picture.size
    width = max(wide, projection.MIN_WIDTH)
    with tempfile.TemporaryDirectory() as work:
        target = Path(work) / "measured.html"
        target.write_text(projection._inject(html.read_text(encoding="utf-8")),
                          encoding="utf-8")
        result = subprocess.run(
            [str(projection.CHROME), *projection._FLAGS, "--virtual-time-budget=5000",
             "--dump-dom", f"--window-size={width},3000", target.resolve().as_uri()],
            capture_output=True, timeout=projection.TIMEOUT_S)
    dom = result.stdout.decode("utf-8", "replace")
    start = dom.find('id="__projection">') + len('id="__projection">')
    payload = json.loads(base64.b64decode(dom[start:dom.find("</pre>", start)].strip()))
    over = _OVER.search(dom)
    return {"page": name, "png": tall, "width": wide, "drawn": payload["height"],
            "ratio": payload["height"] / tall,
            "fits": [float(f) for f in _FIT.findall(dom)],
            "over": over.group(1) if over else None}


def summary(rows: list[dict[str, object]]) -> str:
    ratios = [float(r["ratio"]) for r in rows]  # type: ignore[arg-type]
    fits = [f for r in rows for f in r["fits"]]  # type: ignore[attr-defined]
    named = [r for r in rows if r["over"]]
    lines = [
        f"pages {len(rows)}",
        f"  at the page's height (within {AT:.0%}): {sum(abs(x - 1) <= AT for x in ratios)}",
        f"  within 5%: {sum(abs(x - 1) <= 0.05 for x in ratios)}",
        f"  a tenth or more taller: {sum(x >= 1 + TALL for x in ratios)}",
        f"  a tenth or more shorter: {sum(x <= 1 - TALL for x in ratios)}",
        f"  median distance: {median(abs(x - 1) for x in ratios):.1%}",
        f"  blocks fitted: {len(fits)} on {sum(bool(r['fits']) for r in rows)} pages"
        + (f", median {median(fits):.2f}, least {min(fits):.2f}" if fits else ""),
        f"  pages the check names: {len(named)}",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("--previous", metavar="LABEL")
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    dump = REPO / "debug" / "runs" / args.label / "dump" / ARM
    wanted = [n for n in names("dev") if (dump / n / "document.html").exists()]
    with ProcessPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(measure, wanted, [dump / n / "document.html" for n in wanted]))
    out = REPO / "debug" / "runs" / args.label / "heights.json"
    out.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    print(summary(rows))
    for row in rows:
        if row["over"]:
            print(f"    {row['page']}  {float(row['ratio']):.2f}  {row['over']}")  # type: ignore[arg-type]
    if args.previous:
        before = {r["page"]: float(r["ratio"]) for r in json.loads(
            (REPO / "debug" / "runs" / args.previous / "heights.json").read_text())}
        now = {str(r["page"]): float(r["ratio"]) for r in rows}  # type: ignore[arg-type]
        shared = [p for p in now if p in before]
        closer = [p for p in shared if abs(now[p] - 1) < abs(before[p] - 1) - AT]
        further = [p for p in shared if abs(now[p] - 1) > abs(before[p] - 1) + AT]
        print(f"against {args.previous}: {len(closer)} closer by more than {AT:.0%}, "
              f"{len(further)} further")
        for p in sorted(shared, key=lambda p: now[p] - before[p]):
            if abs(now[p] - before[p]) > AT:
                print(f"    {p}  {before[p]:.2f} -> {now[p]:.2f}")
    print(f"-> {out.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
