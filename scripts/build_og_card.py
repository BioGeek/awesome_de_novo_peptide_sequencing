#!/usr/bin/env python3
"""Render the site-wide Open Graph card, the picture a shared link shows.

LinkedIn, Slack, Bluesky, Mastodon and X show the image named by `og:image`
(set under `website.open-graph` and `website.twitter-card` in _quarto.yml)
beside a shared link. Without one a link to the catalog showed text only.

The card is a 1200x630 HTML page laid out here, in the site's own fonts
(self-hosted Source Sans Pro from fonts/) and colours (the hero's blue and
greys), screenshotted by headless Chrome and saved as a JPEG. The numbers and
the papers-per-year bars are read from denovo.db, so re-running it brings them
up to date. The counts are rounded DOWN with a "+" ("1,000+ papers"): a card
is cached for months by the platforms that show it, and a floor stays true as
the catalog grows where an exact count would go stale the next day.

Local only, run by hand when the card should change: it needs google-chrome,
and Pillow for the crop, which is deliberately not a project dependency:

    uv run --with pillow python3 scripts/build_og_card.py
    uv run --with pillow python3 scripts/build_og_card.py --html card.html  # keep the HTML

**Bump the -vN suffix of OUT when the picture changes**, here and in
_quarto.yml. LinkedIn caches a card by its URL: a re-scrape of an unchanged
filename keeps serving the old picture for weeks.
"""
from __future__ import annotations

import argparse
import html
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "denovo.db"
FONTS = ROOT / "fonts"
OUT = ROOT / "images" / "og-card-v1.jpg"
W, H = 1200, 630

# The hero's palette (index.qmd: .hero-num, .hero-lbl, .hero-stat).
BLUE, INK, MUTED, TILE = "#1f6feb", "#24292f", "#57606a", "#f6f8fa"


def floor_label(n: int) -> str:
    """1019 -> '1,000+', 840 -> '800+', 3887 -> '3,800+', 518 -> '500+', 73 -> '70+'."""
    step = 100 if n >= 100 else 10
    return f"{n // step * step:,}+" if n >= 10 else str(n)


def read_numbers(con: sqlite3.Connection) -> dict:
    one = lambda sql: con.execute(sql).fetchone()[0]
    per_year = dict(con.execute(
        "SELECT CAST(substr(publication_date, 1, 4) AS INTEGER) AS y, COUNT(*)"
        "  FROM publication WHERE publication_date IS NOT NULL GROUP BY y"))
    return {
        # The same four the homepage's hero shows, in the same order.
        "papers": one("SELECT COUNT(*) FROM publication"),
        "entries": one("SELECT COUNT(*) FROM algorithm"),
        "authors": one("SELECT COUNT(*) FROM author"),
        "datasets": one("SELECT COUNT(*) FROM dataset"),
        "per_year": per_year,
    }


def bars_svg(per_year: dict[int, int], width: int, height: int) -> tuple[str, int, int]:
    """Papers per year, one bar per calendar year, empty years left empty.

    Returns the SVG and the first and last year, for the axis labels.
    """
    first, last = min(per_year), max(per_year)
    years = range(first, last + 1)
    slot = width / len(years)
    bar = max(2.0, slot * 0.68)
    top = max(per_year.values())
    r = min(3.0, bar / 2)
    out = []
    for i, y in enumerate(years):
        n = per_year.get(y, 0)
        if not n:
            continue
        h = max(3.0, n / top * height)
        x = i * slot + (slot - bar) / 2
        # Rounded at the data end, square on the baseline.
        out.append(
            f'<path d="M{x:.1f},{height} V{height - h + r:.1f} '
            f'q0,{-r:.1f} {r:.1f},{-r:.1f} h{bar - 2 * r:.1f} '
            f'q{r:.1f},0 {r:.1f},{r:.1f} V{height} Z"/>')
    return (f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
            f'fill="{BLUE}" aria-hidden="true">{"".join(out)}</svg>'), first, last


def card_html(nums: dict) -> str:
    font = lambda w: (FONTS / f"source-sans-pro-{w}-normal-latin.woff2").as_uri()
    chart_w, chart_h = W - 2 * 72, 165
    svg, first, last = bars_svg(nums["per_year"], chart_w, chart_h)
    stat = lambda n, label: (f'<div class="stat"><div class="num">{floor_label(n)}</div>'
                             f'<div class="lbl">{html.escape(label)}</div></div>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<style>
  @font-face {{ font-family: "SSP"; font-weight: 400; src: url("{font(400)}") format("woff2"); }}
  @font-face {{ font-family: "SSP"; font-weight: 700; src: url("{font(700)}") format("woff2"); }}
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  html, body {{ background: #fff; }}
  .card {{ position: relative; width: {W}px; height: {H}px; overflow: hidden;
          font-family: "SSP", sans-serif; color: {INK}; background: #fff;
          -webkit-font-smoothing: antialiased; }}
  .edge {{ position: absolute; inset: 0 auto 0 0; width: 12px; background: {BLUE}; }}
  .top {{ position: absolute; top: 54px; left: 72px; right: 72px;
         display: flex; justify-content: space-between; gap: 40px; }}
  h1 {{ font-size: 70px; font-weight: 700; line-height: 1.0; letter-spacing: -1px; }}
  h1 em {{ color: {BLUE}; }}
  .sub {{ font-size: 27px; color: {MUTED}; line-height: 1.3; margin-top: 18px; max-width: 610px; }}
  .stats {{ display: grid; grid-template-columns: repeat(2, 178px); gap: 14px; flex: none;
           align-content: start; margin-top: 4px; }}
  .stat {{ background: {TILE}; border-radius: 10px; padding: 14px 10px; text-align: center; }}
  .num {{ font-size: 44px; font-weight: 700; color: {BLUE}; line-height: 1; }}
  .lbl {{ font-size: 17px; color: {MUTED}; text-transform: uppercase; letter-spacing: 0.06em;
         margin-top: 6px; }}
  .chart {{ position: absolute; left: 72px; bottom: 74px; opacity: 0.9; }}
  .axis {{ position: absolute; left: 72px; right: 72px; bottom: 44px; display: flex;
          justify-content: space-between; font-size: 19px; color: {MUTED};
          border-top: 2px solid #d0d7de; padding-top: 6px; }}
  .axis .mid {{ color: {INK}; }}
  .nb {{ white-space: nowrap; }}
</style></head><body>
<div class="card">
  <div class="edge"></div>
  <div class="top">
    <div>
      <h1>Awesome <em>De Novo</em><br>Peptide Sequencing</h1>
      <p class="sub">An interactive map of the whole field: algorithms, post-processors,
        applications and tools, <span class="nb">deep-learning</span> and classical alike.</p>
    </div>
    <div class="stats">
      {stat(nums["papers"], "papers")}
      {stat(nums["entries"], "entries")}
      {stat(nums["authors"], "authors")}
      {stat(nums["datasets"], "datasets")}
    </div>
  </div>
  <div class="chart">{svg}</div>
  <div class="axis"><span>{first}</span><span class="mid">Papers per year</span><span>{last}</span></div>
</div>
</body></html>
"""


def screenshot(page: Path, out: Path) -> None:
    from PIL import Image  # uv run --with pillow; not a project dependency

    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        sys.exit("needs google-chrome (or chromium) on PATH")
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "card.png"
        # Rendered taller than the card and cropped: at a window of exactly
        # 630 px, headless Chrome's viewport comes out shorter than the window
        # and the bottom of the card is cut off. The time budget lets the
        # webfonts load before the shot, so the text is not set in a fallback.
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        f"--user-data-dir={tmp}/profile", f"--window-size={W},{H + 200}",
                        "--virtual-time-budget=4000", f"--screenshot={png}", page.as_uri()],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.open(png).convert("RGB").crop((0, 0, W, H)).save(out, quality=90, optimize=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--html", type=Path, help="also keep the card's HTML here")
    ap.add_argument("--out", type=Path, default=OUT, help=f"default {OUT.relative_to(ROOT)}")
    args = ap.parse_args()

    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as con:
        nums = read_numbers(con)
    page_html = card_html(nums)
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "card.html"
        page.write_text(page_html, encoding="utf-8")
        if args.html:
            args.html.write_text(page_html, encoding="utf-8")
        screenshot(page, args.out)
    print(f"wrote {args.out} ({args.out.stat().st_size // 1024} KB): "
          f"{nums['papers']} papers, {nums['entries']} entries, "
          f"{nums['authors']} authors, {nums['datasets']} datasets")


if __name__ == "__main__":
    main()
