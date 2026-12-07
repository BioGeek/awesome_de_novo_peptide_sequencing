#!/usr/bin/env python3
"""Fetch GitHub activity metrics for every repository in algorithm_repository.

Re-execute when new repos are added or to refresh the stars / issue / PR
counts. Idempotent and **silent on quiet days**: the UPSERT only touches a row
(and bumps fetched_at) when at least one metric actually moved, so a no-change
run produces zero diff and the daily refresh-repo-metrics.yml workflow doesn't
noise-commit. `fetched_at` therefore means "when did this row's data last
change", not "when did the script last query this row".

Uses the `gh` CLI for authentication so callers don't need to fiddle with
GITHUB_TOKEN. `gh auth login` must already be set up (the CI workflow sets
GH_TOKEN from secrets.GITHUB_TOKEN, which gh picks up automatically).

Per repository we record:
  - stars              from /repos
  - forks              from /repos
  - last_pushed        from /repos.pushed_at
  - open_issues        from /search/issues?q=...is:issue+is:open  (excludes PRs)
  - closed_issues      from /search/issues?q=...is:issue+is:closed
  - open_prs           from /search/issues?q=...is:pr+is:open
  - closed_prs         from /search/issues?q=...is:pr+is:closed
  - latest_release     from /releases/latest, falling back to the most
                       recent /tags entry; NULL if neither exists.
  - archived           from /repos.archived, 1 when the owner has archived
                       it (read-only, no further development), else 0
  - license            from /repos.license.spdx_id: 'MIT', 'GPL-3.0', ...;
                       'NOASSERTION' when GitHub finds a licence file it
                       cannot classify; NULL when the repository has none,
                       which legally means all rights reserved

(`open_issues_count` on /repos is unusable in isolation; GitHub counts pull
requests as issues for that field, a longstanding quirk.)

Non-GitHub URLs (PyPI, anonymous.4open.science, project home pages, …) are
skipped: the script logs them and leaves the row absent.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "denovo.db"

GH_URL_RE = re.compile(r"https?://github\.com/([^/\s]+)/([^/\s#?]+)")
REPO_DELAY   = 0.5  # delay between /repos calls (5000/hr quota)
SEARCH_DELAY = 2.5  # delay between /search calls (30/min secondary limit, easy to trip)


def gh_api(path: str) -> dict | None:
    """Call `gh api <path>` and return the parsed JSON, or None on failure."""
    try:
        cp = subprocess.run(
            ["gh", "api", path],
            capture_output=True, text=True, timeout=30, check=True,
        )
        return json.loads(cp.stdout)
    except subprocess.CalledProcessError as e:
        print(f"  ! gh api {path}: {e.stderr.strip().splitlines()[0] if e.stderr else e}",
              file=sys.stderr)
        return None
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
        print(f"  ! gh api {path}: {e}", file=sys.stderr)
        return None


def fetch_repo(owner: str, repo: str) -> dict | None:
    """Pull the metrics we need for one repo. Returns a dict or None on failure."""
    base = gh_api(f"/repos/{owner}/{repo}")
    if not base:
        return None
    time.sleep(REPO_DELAY)

    # Latest release tag. /releases/latest only matches non-draft + non-prerelease;
    # repos that just tag without formally releasing get a fallback to the most
    # recent /tags entry. Either endpoint returning 404 means 'no release yet'.
    release = gh_api(f"/repos/{owner}/{repo}/releases/latest")
    if release and release.get("tag_name"):
        latest_release = release["tag_name"]
    else:
        tags = gh_api(f"/repos/{owner}/{repo}/tags?per_page=1")
        latest_release = tags[0].get("name") if (tags and isinstance(tags, list) and tags) else None
    time.sleep(REPO_DELAY)
    # Strip trailing .git if present in the URL.
    q_repo = f"{owner}/{repo}"
    counts = {}
    for kind, qual in [
        ("open_issues",   "is:issue+is:open"),
        ("closed_issues", "is:issue+is:closed"),
        ("open_prs",      "is:pr+is:open"),
        ("closed_prs",    "is:pr+is:closed"),
    ]:
        # The search-issues endpoint counts PRs as issues unless we use `is:issue`,
        # so the four buckets stay disjoint.
        path = f"/search/issues?q=repo:{q_repo}+{qual}&per_page=1"
        body = gh_api(path)
        counts[kind] = body.get("total_count", 0) if body else None
        time.sleep(SEARCH_DELAY)

    return {
        "stars":          base.get("stargazers_count"),
        "forks":          base.get("forks_count"),
        "last_pushed":    base.get("pushed_at"),
        "latest_release": latest_release,
        "archived":       int(bool(base.get("archived"))),
        "license":        (base.get("license") or {}).get("spdx_id"),
        **counts,
    }


def ensure_table(cur: sqlite3.Cursor) -> None:
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS repository_metrics (
            url            TEXT PRIMARY KEY,
            stars          INTEGER,
            forks          INTEGER,
            open_issues    INTEGER,
            closed_issues  INTEGER,
            open_prs       INTEGER,
            closed_prs     INTEGER,
            last_pushed    TEXT,
            fetched_at     TEXT NOT NULL,
            latest_release TEXT
        )
        """
    )
    # Idempotent migration: tables created by older builds lack the later
    # columns; add each one missing. ALTER TABLE ADD COLUMN raises when the
    # column exists, so check pragma first.
    have = {r[1] for r in cur.execute("PRAGMA table_info(repository_metrics)")}
    for col, decl in (("latest_release", "TEXT"), ("archived", "INTEGER"),
                      ("license", "TEXT")):
        if col not in have:
            cur.execute(f"ALTER TABLE repository_metrics ADD COLUMN {col} {decl}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--retry-missing", action="store_true",
                    help="Only fetch rows whose search-API counts are NULL "
                         "(handy after a partial run hits secondary rate-limits).")
    args = ap.parse_args()

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    cur  = conn.cursor()
    ensure_table(cur)
    conn.commit()

    if args.retry_missing:
        urls = [u for (u,) in cur.execute(
            """SELECT url FROM repository_metrics
               WHERE open_issues IS NULL OR closed_issues IS NULL
                  OR open_prs   IS NULL OR closed_prs   IS NULL"""
        ).fetchall()]
        print(f"--retry-missing: {len(urls)} rows with NULL counts to refetch.")
    else:
        urls = [u for (u,) in cur.execute("SELECT DISTINCT url FROM algorithm_repository").fetchall()]
        print(f"Found {len(urls)} repo URLs.")
    gh_urls = [u for u in urls if GH_URL_RE.match(u)]
    skipped = [u for u in urls if not GH_URL_RE.match(u)]
    print(f"  → {len(gh_urls)} GitHub URLs, {len(skipped)} non-GitHub (skipped).")
    for u in skipped:
        print(f"  - skipped (not github): {u}")

    fetched_at = datetime.utcnow().isoformat(timespec="seconds")
    ok = fail = 0
    for idx, url in enumerate(gh_urls, 1):
        m = GH_URL_RE.match(url)
        owner, repo = m.group(1), m.group(2).removesuffix(".git")
        print(f"[{idx}/{len(gh_urls)}] {owner}/{repo}")
        metrics = fetch_repo(owner, repo)
        if not metrics:
            fail += 1
            continue
        cur.execute(
            """
            INSERT INTO repository_metrics
                (url, stars, forks, open_issues, closed_issues, open_prs, closed_prs,
                 last_pushed, fetched_at, latest_release, archived, license)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                stars          = excluded.stars,
                forks          = excluded.forks,
                open_issues    = excluded.open_issues,
                closed_issues  = excluded.closed_issues,
                open_prs       = excluded.open_prs,
                closed_prs     = excluded.closed_prs,
                last_pushed    = excluded.last_pushed,
                fetched_at     = excluded.fetched_at,
                latest_release = excluded.latest_release,
                archived       = excluded.archived,
                license        = excluded.license
                -- Only touch the row (and bump fetched_at) when at least one
                -- metric actually moved. IS NOT is the null-safe inequality
                -- check; '!=' returns NULL for NULL operands, which would let
                -- a NULL→value transition slip past the guard.
                WHERE stars          IS NOT excluded.stars
                   OR forks          IS NOT excluded.forks
                   OR open_issues    IS NOT excluded.open_issues
                   OR closed_issues  IS NOT excluded.closed_issues
                   OR open_prs       IS NOT excluded.open_prs
                   OR closed_prs     IS NOT excluded.closed_prs
                   OR last_pushed    IS NOT excluded.last_pushed
                   OR latest_release IS NOT excluded.latest_release
                   OR archived       IS NOT excluded.archived
                   OR license        IS NOT excluded.license
            """,
            (url, metrics["stars"], metrics["forks"],
             metrics["open_issues"], metrics["closed_issues"],
             metrics["open_prs"], metrics["closed_prs"],
             metrics["last_pushed"], fetched_at, metrics.get("latest_release"),
             metrics["archived"], metrics["license"]),
        )
        print(f"  ★ {metrics['stars']:>5}  "
              f"issues open/closed {metrics['open_issues']}/{metrics['closed_issues']}  "
              f"PRs open/closed {metrics['open_prs']}/{metrics['closed_prs']}  "
              f"release {metrics.get('latest_release') or 'n/a'}  "
              f"{'ARCHIVED  ' if metrics['archived'] else ''}"
              f"licence {metrics['license'] or 'none'}  "
              f"last pushed {metrics['last_pushed']}")
        ok += 1

    conn.commit()
    conn.close()
    print(f"\nDone. ok={ok} failed={fail} skipped={len(skipped)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
