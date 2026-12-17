#!/usr/bin/env python3
"""Check every outside link the catalog holds, and remember which ones fail.

check_links.py guards the links BETWEEN the site's own pages. Nothing watched
the ~2,500 links that leave it: paper URLs and DOIs, code repositories,
dataset deposits, checkpoints, supplements, patents, project websites. They
rot, a repository is deleted, a deposit is withdrawn, and nobody notices.

A link is REPORTED only when it failed two runs in a row (the weekly
check-external-links.yml), so a host that is down for an afternoon is never
reported. The state lives in `link_check`, which this script owns: one row per
link that failed its latest check, deleted again once it passes. A quiet week
therefore changes nothing in denovo.db.

What counts as a failure, and what does not:

  * FAILED: 404 or 410, a 5xx, a DNS failure, a refused connection, a timeout.
  * UNVERIFIED, never a failure: 401, 403 and 429, which is how publishers
    (ACS, Wiley, ScienceDirect, OpenReview) answer a script whether or not the
    page exists; and a certificate error, since a chain missing an
    intermediate still loads in a browser. These are counted, never stored.

Three kinds of link are asked an API rather than fetched, because the page
answers 200 for anything:

  * a DOI (publication.doi, or a doi.org URL): the doi.org handle API, which
    says 404 for a DOI that was never registered;
  * a hdl.handle.net URL: the same API at hdl.handle.net;
  * a PRIDE project page: the PRIDE v3 API (the page itself is a JavaScript
    app that answers 200 even for PXD999999).

A dead link is too late to archive, so with --archive-minutes the run also
keeps a recent Wayback Machine capture of every link that answers, in
`link_archive`, which this script also owns: it looks each link up once, asks
for a new capture when there is none or the newest is over a year old, and
looks a failing link with no capture up again each week in case an older one
turns up. Once a link has failed REPORT_AFTER checks in a row and has a
capture, the pages link the capture instead (see archived_fallbacks), and the
report lists it apart from the links that need a person.

Stdlib only. A report goes to stdout and, with --summary, to a Markdown file
the workflow posts as an issue.

    python3 scripts/check_external_links.py                 # check, report only
    python3 scripts/check_external_links.py --write         # also update link_check
    python3 scripts/check_external_links.py --limit 50      # a quick sample
    python3 scripts/check_external_links.py --write --archive-minutes 40
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import socket
import sqlite3
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from contact import user_agent  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "denovo.db"
TIMEOUT = 25
WORKERS = 16
PER_HOST = 3          # polite: at most three requests in flight to one host
REPORT_AFTER = 2      # consecutive failed runs before a link is reported
UNVERIFIED_CODES = {401, 403, 429}

# Where each link comes from, so the report can say which page carries it.
SOURCES = [
    ("publication", "SELECT id, url FROM publication WHERE url LIKE 'http%'"),
    ("publication doi", "SELECT id, 'https://doi.org/' || doi FROM publication"
                        " WHERE doi IS NOT NULL AND doi <> ''"),
    ("algorithm website", "SELECT id, website FROM algorithm WHERE website LIKE 'http%'"),
    ("algorithm documentation", "SELECT id, documentation FROM algorithm"
                                " WHERE documentation LIKE 'http%'"),
    ("repository", "SELECT algorithm_id, url FROM algorithm_repository"),
    ("reimplementation", "SELECT algorithm_id, url FROM reimplementation"),
    ("dataset version", "SELECT dataset_version_id, url FROM dataset_address WHERE url LIKE 'http%'"),
    ("checkpoint", "SELECT algorithm_id, url FROM checkpoint WHERE url LIKE 'http%'"),
    ("checkpoint mirror", "SELECT algorithm_id, mirror_url FROM checkpoint"
                          " WHERE mirror_url LIKE 'http%'"),
    ("supplement", "SELECT publication_id, url FROM publication_supplement WHERE url LIKE 'http%'"),
    ("patent", "SELECT id, url FROM patent WHERE url LIKE 'http%'"),
]

DOI_URL = re.compile(r"^https?://(?:dx\.)?doi\.org/(10\..+)$", re.I)
HANDLE_URL = re.compile(r"^https?://hdl\.handle\.net/(\d[^?#]*)$", re.I)
PRIDE_URL = re.compile(r"^https?://www\.ebi\.ac\.uk/pride/archive/projects/(PXD\d{6})", re.I)

# The Wayback Machine. With --archive-minutes, every run also makes sure each
# link has a recent capture there, so a link that dies later can fall back to
# it: build_pages.py and index.qmd link the capture in place of a link that
# failed REPORT_AFTER checks in a row (archived_fallbacks below).
#
# Not archived: DOIs and handles, which are persistent identifiers that fail
# only when one was mistyped, never by rotting, so a capture could not help;
# PRIDE project pages, a JavaScript app whose capture shows nothing; links that
# are already Wayback captures; and checkpoints, multi-gigabyte files a capture
# request would make the Wayback Machine download.
ARCHIVE_SKIP_SOURCES = {"publication doi", "checkpoint", "checkpoint mirror"}
WAYBACK = "https://web.archive.org"
ARCHIVE_STALE_DAYS = 365   # a capture older than this is renewed while the link answers
SAVE_AGAIN_DAYS = 28       # never ask for the same link's capture more often than this
LOOKUP_DEAD_AGAIN_DAYS = 7  # a failing link with no capture is looked up again weekly
# The Internet Archive blocks an address that sends it more than about 15
# requests a minute, and a blocked address sees refused or hanging connections
# for an hour or more: the first CI run, pausing 1 s between lookups (~24 a
# minute), was cut off after 25. So every request is followed by a pause that
# keeps the rate near 8 a minute, and a refusal by a longer one.
LOOKUP_PAUSE = 6           # seconds after each lookup
SAVE_PAUSE = 8             # seconds after each capture request (which itself takes ~7 s)
REFUSED_PAUSE = 120        # seconds after a refusal or a failed request
SNAPSHOT = re.compile(r"/web/(\d{14})/")

_host_locks: dict[str, threading.Semaphore] = defaultdict(lambda: threading.Semaphore(PER_HOST))
_host_guard = threading.Lock()


def ensure_table(con: sqlite3.Connection) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS link_check (
            url          TEXT PRIMARY KEY,
            failures     INTEGER NOT NULL,   -- consecutive failed runs
            first_failed TEXT NOT NULL,      -- date of the first of them
            last_status  TEXT NOT NULL       -- '404', '503', 'timeout', 'dns', ...
        )""")
    con.execute("""
        CREATE TABLE IF NOT EXISTS link_archive (
            url            TEXT PRIMARY KEY,
            snapshot       TEXT,             -- newest Wayback capture that answered, or NULL
            captured       TEXT,             -- its date
            looked_up      TEXT,             -- when the Wayback Machine was last asked for one
            save_requested TEXT              -- when a new capture was last requested
        )""")


def archived_fallbacks(con: sqlite3.Connection) -> dict[str, str]:
    """{dead link: its Wayback capture}, for the pages to link instead.

    A link counts as dead once it is REPORTED, after REPORT_AFTER failed weekly
    checks, so a host down for a day never swaps a page's links. Read by
    build_pages.py and index.qmd; empty on a database without the tables."""
    try:
        return dict(con.execute(
            "SELECT c.url, a.snapshot FROM link_check c JOIN link_archive a USING (url)"
            " WHERE c.failures >= ? AND a.snapshot IS NOT NULL", (REPORT_AFTER,)))
    except sqlite3.OperationalError:
        return {}


def archivable(url: str, sources: list[tuple[str, int]]) -> bool:
    if DOI_URL.match(url) or HANDLE_URL.match(url) or PRIDE_URL.match(url):
        return False
    if urllib.parse.urlsplit(url).hostname in {"web.archive.org", "archive.org"}:
        return False
    return any(label not in ARCHIVE_SKIP_SOURCES for label, _owner in sources)


class WaybackRefused(Exception):
    """A 429 or 5xx from the Wayback Machine: stop asking for this run."""


def wayback_get(url: str, timeout: int) -> urllib.request.addinfourl | urllib.error.HTTPError:
    req = urllib.request.Request(url, headers={
        "User-Agent": user_agent("awesome-de-novo-link-check/1.0")})

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        return urllib.request.build_opener(NoRedirect).open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code == 429 or e.code >= 500:
            raise WaybackRefused(str(e.code)) from e
        return e


def wayback_latest(url: str) -> tuple[str, str] | None:
    """(capture URL, date) of the newest capture that answered 2xx or 3xx."""
    q = urllib.parse.urlencode({"url": url, "limit": "-1", "output": "json",
                                "fl": "timestamp,original", "filter": "statuscode:[23].."})
    r = wayback_get(f"{WAYBACK}/cdx/search/cdx?{q}", 60)
    if getattr(r, "status", None) != 200:
        return None
    rows = json.loads(r.read() or b"[]")
    if len(rows) < 2:
        return None
    ts, original = rows[-1]
    return f"{WAYBACK}/web/{ts}/{original}", f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"


def wayback_save(url: str) -> tuple[str, str] | None:
    """Ask for a capture now. The anonymous endpoint answers with a redirect to it."""
    r = wayback_get(f"{WAYBACK}/save/{url}", 120)
    loc = r.headers.get("Location") or ""
    if (m := SNAPSHOT.search(loc)):
        ts = m[1]
        return loc, f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
    return None


def days_since(day: str | None, today: str) -> float:
    if not day:
        return float("inf")
    return (datetime.fromisoformat(today) - datetime.fromisoformat(day)).days


def archive(con: sqlite3.Connection, links: dict[str, list[tuple[str, int]]],
            results: dict[str, str], state: dict[str, tuple[int, str, str]],
            today: str, minutes: float, max_saves: int) -> dict[str, int]:
    """Keep a recent Wayback capture of every archivable link, within a time budget.

    In order: failing links with no capture (find an old one before the page
    needs it), links never looked up, then working links whose capture is
    missing or older than ARCHIVE_STALE_DAYS (ask for a new one). One request
    at a time, and the first refusal ends the run: the Wayback Machine is a
    shared, free service."""
    deadline = time.monotonic() + minutes * 60
    rows = {u: dict(zip(("snapshot", "captured", "looked_up", "save_requested"), r))
            for u, *r in con.execute("SELECT url, snapshot, captured, looked_up,"
                                     " save_requested FROM link_archive")}
    cand = [u for u in sorted(links) if archivable(u, links[u])]
    empty = {"snapshot": None, "captured": None, "looked_up": None, "save_requested": None}

    def rank(u: str) -> tuple:
        r = rows.get(u, empty)
        if u in state and not r["snapshot"]:
            return (0, r["looked_up"] or "")
        if not r["looked_up"]:
            return (1, "")
        return (2, r["captured"] or "")
    tally = Counter()
    strikes = 0   # refusals or errors in a row; a single one is often transient (a 523)
    for u in sorted(cand, key=rank):
        if time.monotonic() > deadline:
            tally["stopped: out of time"] += 1
            break
        r = dict(rows.get(u, empty))
        dead = u in state
        try:
            if (not r["looked_up"]
                    or (dead and not r["snapshot"]
                        and days_since(r["looked_up"], today) >= LOOKUP_DEAD_AGAIN_DAYS)):
                if (got := wayback_latest(u)):
                    r["snapshot"], r["captured"] = got
                r["looked_up"] = today
                tally["looked up"] += 1
                time.sleep(LOOKUP_PAUSE)
            if (results.get(u) == "ok" and tally["saved"] + tally["save failed"] < max_saves
                    and days_since(r["captured"], today) > ARCHIVE_STALE_DAYS
                    and days_since(r["save_requested"], today) >= SAVE_AGAIN_DAYS):
                r["save_requested"] = today
                if (got := wayback_save(u)):
                    r["snapshot"], r["captured"] = got
                    tally["saved"] += 1
                else:
                    tally["save failed"] += 1
                time.sleep(SAVE_PAUSE)
            strikes = 0
        except (WaybackRefused, urllib.error.URLError, OSError, ValueError) as e:
            why = (str(e) if isinstance(e, WaybackRefused)
                   else f"{type(e).__name__}: {getattr(e, 'reason', e)}"[:80])
            tally[f"refused or failed ({why})"] += 1
            strikes += 1
            if strikes >= 3:
                tally["stopped: three refusals in a row"] += 1
                break
            time.sleep(REFUSED_PAUSE)
            continue   # this link keeps its old row and is tried again next run
        if r != rows.get(u, empty):
            rows[u] = r
            con.execute(
                "INSERT INTO link_archive (url, snapshot, captured, looked_up, save_requested)"
                " VALUES (?, ?, ?, ?, ?) ON CONFLICT(url) DO UPDATE SET"
                " snapshot = excluded.snapshot, captured = excluded.captured,"
                " looked_up = excluded.looked_up, save_requested = excluded.save_requested",
                (u, r["snapshot"], r["captured"], r["looked_up"], r["save_requested"]))
    con.executemany("DELETE FROM link_archive WHERE url = ?",
                    [(u,) for u in rows if u not in links])
    con.commit()
    tally["archivable"] = len(cand)
    tally["with a capture"] = sum(1 for u in cand if rows.get(u, empty)["snapshot"])
    return tally


def probe_url(url: str) -> str:
    """The URL actually requested: an API for DOIs, handles and PRIDE projects."""
    if m := DOI_URL.match(url):
        return "https://doi.org/api/handles/" + urllib.parse.quote(urllib.parse.unquote(m[1]), safe="/")
    if m := HANDLE_URL.match(url):
        return "https://hdl.handle.net/api/handles/" + m[1]
    if m := PRIDE_URL.match(url):
        return "https://www.ebi.ac.uk/pride/ws/archive/v3/projects/" + m[1].upper()
    return url


def fetch(url: str) -> str:
    """'ok', 'unverified:<why>' or the failure: an HTTP code or an error class."""
    probe = probe_url(url)
    host = urllib.parse.urlsplit(probe).hostname or ""
    with _host_guard:
        lock = _host_locks[host]
    req = urllib.request.Request(probe, headers={
        "User-Agent": user_agent("awesome-de-novo-link-check/1.0"),
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.5"})
    with lock:
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                r.read(1024)
                return "ok"
        except urllib.error.HTTPError as e:
            if e.code in UNVERIFIED_CODES:
                return f"unverified:{e.code}"
            return str(e.code)
        except urllib.error.URLError as e:
            reason = e.reason
            if isinstance(reason, ssl.SSLError) or "CERTIFICATE" in str(reason).upper():
                return "unverified:certificate"
            if isinstance(reason, socket.gaierror):
                return "dns"
            if isinstance(reason, (socket.timeout, TimeoutError)):
                return "timeout"
            if isinstance(reason, ConnectionRefusedError):
                return "refused"
            return "error"
        except (socket.timeout, TimeoutError):
            return "timeout"
        except (ConnectionError, OSError):
            return "error"
        except Exception:  # noqa: BLE001  (a malformed URL, an odd redirect)
            return "error"


def check(url: str) -> str:
    """One retry after a pause for anything that looks transient."""
    status = fetch(url)
    if status in {"timeout", "error", "refused"} or status.startswith("5"):
        time.sleep(5)
        status = fetch(url)
    return status


def interleave(urls: list[str]) -> list[str]:
    """Round-robin the links across hosts.

    Sorted, a host's links sit together: the first sixteen were all doi.org,
    every worker waited on doi.org's two slots, and the pool ran two requests
    at a time (a full run was still going after 24 minutes). Dealt out one
    host at a time, the workers spread over hosts and the per-host limit stays
    polite without idling the pool.
    """
    by_host: dict[str, list[str]] = defaultdict(list)
    for u in urls:
        by_host[urllib.parse.urlsplit(probe_url(u)).hostname or ""].append(u)
    queues = sorted(by_host.values(), key=len, reverse=True)
    out = []
    for i in range(len(queues[0]) if queues else 0):
        out += [q[i] for q in queues if i < len(q)]
    return out


def collect(con: sqlite3.Connection) -> dict[str, list[tuple[str, int]]]:
    links: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for label, sql in SOURCES:
        for owner, url in con.execute(sql):
            url = (url or "").strip()
            if url:
                links[url].append((label, owner))
    return links


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="update the link_check table")
    ap.add_argument("--limit", type=int, help="check only this many links (a sample)")
    ap.add_argument("--summary", type=Path, help="write the Markdown report here")
    ap.add_argument("--db", type=Path, default=DB, help="default denovo.db")
    ap.add_argument("--archive-minutes", type=float, default=0,
                    help="with --write, spend up to this long keeping Wayback Machine "
                         "captures current (default 0: off)")
    ap.add_argument("--max-saves", type=int, default=100,
                    help="most new captures to request in one run (default 100)")
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    ensure_table(con)
    links = collect(con)
    urls = interleave(sorted(links))
    if args.limit:
        urls = urls[: args.limit]
    print(f"checking {len(urls)} distinct outside links")

    started = time.monotonic()
    results: dict[str, str] = {}
    with cf.ThreadPoolExecutor(WORKERS) as pool:
        for url, status in zip(urls, pool.map(check, urls)):
            results[url] = status
    tally = Counter("ok" if s == "ok" else "unverified" if s.startswith("unverified")
                    else "failed" for s in results.values())
    print(f"done in {time.monotonic() - started:.0f}s: {dict(tally)}")

    today = datetime.now(timezone.utc).date().isoformat()
    prev = {u: (f, first) for u, f, first in
            con.execute("SELECT url, failures, first_failed FROM link_check")}
    state: dict[str, tuple[int, str, str]] = {}
    for url, status in results.items():
        if status == "ok" or status.startswith("unverified"):
            continue
        failures, first = prev.get(url, (0, today))
        state[url] = (failures + 1, first, status)

    if args.write:
        checked = set(results)
        with con:
            # Only links this run checked are updated, so a --limit sample
            # cannot wipe the state of the links it skipped.
            con.executemany("DELETE FROM link_check WHERE url = ?",
                            [(u,) for u in checked if u not in state and u in prev])
            # A link no longer in the catalog is forgotten.
            con.executemany("DELETE FROM link_check WHERE url = ?",
                            [(u,) for u in prev if u not in links])
            con.executemany(
                "INSERT INTO link_check (url, failures, first_failed, last_status)"
                " VALUES (?, ?, ?, ?) ON CONFLICT(url) DO UPDATE SET"
                " failures = excluded.failures, first_failed = excluded.first_failed,"
                " last_status = excluded.last_status",
                [(u, f, first, s) for u, (f, first, s) in state.items()])

    wayback = Counter()
    if args.write and args.archive_minutes > 0:
        started = time.monotonic()
        wayback = archive(con, links, results, state, today, args.archive_minutes, args.max_saves)
        print(f"Wayback Machine, {time.monotonic() - started:.0f}s: {dict(wayback)}")
    fallback = archived_fallbacks(con)

    reported = sorted((u, v) for u, v in state.items()
                      if v[0] >= REPORT_AFTER and u not in fallback)
    covered = sorted((u, v) for u, v in state.items()
                     if v[0] >= REPORT_AFTER and u in fallback)
    new = sum(1 for v in state.values() if v[0] < REPORT_AFTER)
    lines = [f"Checked {len(results)} outside links on {today}: {tally['ok']} answered, "
             f"{tally['unverified']} could not be verified (a publisher refusing scripts, "
             f"or a certificate problem a browser forgives), {tally['failed']} failed.", ""]
    if reported:
        lines += [f"**{len(reported)} link(s) failed {REPORT_AFTER} or more weekly checks in a row:**", "",
                  "| Link | Status | Failing since | Where |", "|---|---|---|---|"]
        for url, (f, first, status) in reported:
            where = "; ".join(sorted({f"{label} {owner}" for label, owner in links[url]}))
            lines.append(f"| <{url}> | {status} | {first} ({f} checks) | {where} |")
    else:
        lines.append(f"No link without a Wayback Machine copy has failed {REPORT_AFTER} "
                     "checks in a row.")
    if covered:
        lines += ["", f"{len(covered)} more failing link(s) need no action now: the site "
                  "links their Wayback Machine copy instead. Fix the record when you can.", "",
                  "| Link | Status | Failing since | Copy shown |", "|---|---|---|---|"]
        for url, (f, first, status) in covered:
            lines.append(f"| <{url}> | {status} | {first} ({f} checks) | <{fallback[url]}> |")
    if new:
        lines += ["", f"{new} more failed for the first time this week; they are "
                  "reported if they fail again next week."]
    if wayback:
        lines += ["", f"Wayback Machine: {wayback['with a capture']} of {wayback['archivable']} "
                  f"archivable links have a capture; this run looked up {wayback['looked up']} "
                  f"and requested {wayback['saved'] + wayback['save failed']} new captures "
                  f"({wayback['saved']} made)."
                  + "".join(f" {k[0].upper() + k[1:]} ({n})." for k, n in sorted(wayback.items())
                            if k.startswith(("refused", "stopped")))]
    report = "\n".join(lines) + "\n"
    print(report)
    if args.summary:
        args.summary.write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
