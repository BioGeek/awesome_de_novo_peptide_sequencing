#!/usr/bin/env python3
"""Write _site/feed.xml, an Atom feed of the papers most recently added.

A reader who wants to know what the catalog gained since they last looked can
subscribe to this instead of revisiting the homepage's "Recently added" list.
Each entry is one paper, dated by `publication.added_on` (the day it entered
the catalog, not the day it was published) and linked to its page here.

`added_on` was backfilled on 2026-12-07 from git history: the first commit on
main whose denovo.db holds the paper's id. A trigger fills it with the day of
insertion for every paper since, so nothing has to remember it.

Stdlib only, no network, deterministic: the same database gives the same file
byte for byte (no build timestamp), so a publish that adds no paper leaves
gh-pages unchanged. postrender.py calls write_feed() on every publish, since a
full render empties _site. Run it on its own to look at the output:

    python3 scripts/feed.py            # writes _site/feed.xml
    python3 scripts/feed.py --stdout
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from slugs import all_slugs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "denovo.db"
OUT = ROOT / "_site" / "feed.xml"
ENTRIES = 50          # enough for a monthly reader; the catalog adds ~30 a month
SUMMARY_CHARS = 600


def plain(text: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text or "")).strip()


def clip(text: str, n: int) -> str:
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "…"


def site_url() -> str:
    m = re.search(r"^\s*site-url:\s*(\S+)\s*$",
                  (ROOT / "_quarto.yml").read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit("feed: no site-url in _quarto.yml")
    return m.group(1).rstrip("/") + "/"


def build_feed(con: sqlite3.Connection, base: str) -> str:
    slugs = all_slugs(con)["publications"]
    rows = con.execute(
        "SELECT id, title, journal, publication_date, publication_type, url, doi,"
        "       abstract, added_on"
        "  FROM publication WHERE added_on IS NOT NULL"
        " ORDER BY added_on DESC, id DESC LIMIT ?", (ENTRIES,)).fetchall()
    ids = [r[0] for r in rows]
    marks = ",".join("?" * len(ids))
    authors: dict[int, list[str]] = {}
    for pid, name in con.execute(
            f"SELECT pa.publication_id, a.name FROM publication_author pa"
            f"  JOIN author a ON a.id = pa.author_id"
            f" WHERE pa.publication_id IN ({marks})"
            f" ORDER BY pa.publication_id, pa.author_order", ids):
        authors.setdefault(pid, []).append(name)
    methods: dict[int, dict[str, list[str]]] = {}
    for pid, name, role in con.execute(
            f"SELECT pa.publication_id, al.name, pa.role FROM publication_algorithm pa"
            f"  JOIN algorithm al ON al.id = pa.algorithm_id"
            f" WHERE pa.publication_id IN ({marks}) ORDER BY al.name", ids):
        methods.setdefault(pid, {}).setdefault(role, []).append(name)

    home = base
    updated = f"{rows[0][8]}T00:00:00Z" if rows else "1970-01-01T00:00:00Z"
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<feed xmlns="http://www.w3.org/2005/Atom">',
           "  <title>Awesome De Novo Peptide Sequencing: papers added</title>",
           "  <subtitle>Papers newly added to the catalog of the de novo peptide "
           "sequencing field, newest first.</subtitle>",
           f"  <id>{escape(home)}feed.xml</id>",
           f'  <link rel="self" type="application/atom+xml" href={quoteattr(home + "feed.xml")}/>',
           f'  <link rel="alternate" type="text/html" href={quoteattr(home)}/>',
           f"  <updated>{updated}</updated>",
           "  <author><name>Jeroen Van Goey</name><uri>https://jeroen.vangoey.be/</uri></author>",
           "  <rights>CC BY 4.0</rights>"]
    for pid, title, journal, pdate, ptype, url, doi, abstract, added in rows:
        slug = slugs.get(pid)
        page = f"{home}pages/publications/{slug}.html" if slug else (
            url or (f"https://doi.org/{doi}" if doi else f"{home}#every-paper"))
        names = authors.get(pid, [])
        byline = ", ".join(names[:3]) + (" et al." if len(names) > 3 else "")
        m = methods.get(pid, {})
        facts = [", ".join(x for x in (journal, pdate, ptype) if x)]
        if m.get("describes"):
            facts.append("Describes " + ", ".join(m["describes"]))
        if m.get("uses"):
            facts.append("Uses " + ", ".join(m["uses"]))
        summary = ". ".join(f for f in facts if f) + "."
        if abstract:
            summary += " " + clip(plain(abstract), SUMMARY_CHARS)
        stamp = f"{added}T00:00:00Z"
        out += ["  <entry>",
                f"    <title>{escape(plain(title))}</title>",
                f'    <link rel="alternate" type="text/html" href={quoteattr(page)}/>',
                f"    <id>{escape(page)}</id>",
                f"    <published>{stamp}</published>",
                f"    <updated>{stamp}</updated>"]
        if byline:
            out.append(f"    <author><name>{escape(byline)}</name></author>")
        for name in m.get("describes", []) + m.get("uses", []):
            out.append(f"    <category term={quoteattr(name)}/>")
        out += [f"    <summary>{escape(summary)}</summary>", "  </entry>"]
    out.append("</feed>")
    return "\n".join(out) + "\n"


def write_feed(out: Path = OUT) -> int:
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as con:
        text = build_feed(con, site_url())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return text.count("<entry>")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stdout", action="store_true", help="print instead of writing")
    args = ap.parse_args()
    if args.stdout:
        with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as con:
            sys.stdout.write(build_feed(con, site_url()))
        return 0
    n = write_feed()
    print(f"feed: wrote {OUT.relative_to(ROOT)} ({n} papers)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
