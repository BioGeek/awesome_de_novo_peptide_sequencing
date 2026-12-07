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

Stdlib only. A report goes to stdout and, with --summary, to a Markdown file
the workflow posts as an issue.

    python3 scripts/check_external_links.py                 # check, report only
    python3 scripts/check_external_links.py --write         # also update link_check
    python3 scripts/check_external_links.py --limit 50      # a quick sample
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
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

    reported = sorted((u, v) for u, v in state.items() if v[0] >= REPORT_AFTER)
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
        lines.append(f"No link has failed {REPORT_AFTER} checks in a row.")
    if new:
        lines += ["", f"{new} more failed for the first time this week; they are "
                  "reported if they fail again next week."]
    report = "\n".join(lines) + "\n"
    print(report)
    if args.summary:
        args.summary.write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
