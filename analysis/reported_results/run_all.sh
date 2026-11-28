#!/usr/bin/env bash
# Rebuild the page's data and numbers from denovo.db. Stdlib Python only, no network, under a
# second. build_pages.py runs the same two scripts before it copies the page, so the published
# page always reflects the database it was built from; this script is for a local look.
set -euo pipefail
cd "$(dirname "$0")"
python3 build_site_data.py
python3 page_numbers.py
