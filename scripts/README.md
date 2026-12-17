# Scripts

Everything that builds, refreshes, mines or checks the catalog. This folder
holds **40 scripts**; every one has an entry below, under a heading that is its
filename, and `check_counts.py` fails the commit when the two drift apart:
**0 scripts** lack an entry below, and **0 entries** name a script that does not
exist.

Run them from the repository root, which is where they read `denovo.db` and
write their audit CSVs and caches:

```bash
uv run python scripts/build_pages.py          # most need the project's deps
python3 scripts/check_counts.py               # a few are stdlib-only
```

The background on each, including the traps met while writing it, is in
`CLAUDE.md` and the topic docs under `docs/` it indexes. Three rules hold across the folder:

- **CI or local.** Scripts marked *CI* run on a schedule in
  `.github/workflows/` and commit only when their data changed. Scripts marked
  *local* need the PDF library, a browser, a GPU or a person's judgement, and
  must never run in CI.
- **Report-only by default.** A script that proposes catalog content (a paper,
  a dataset, a repository) writes a CSV or a page for a person and never
  writes `denovo.db` without an explicit flag.
- **One writer per table.** Each refresh builder owns its tables, which is what
  lets `.github/actions/commit-refreshed-db` recover from a push race.

## Scheduled refreshes (CI)

### `build_repo_metrics.py`
GitHub stars, open issues and pull requests, last push, latest release, the
archived flag and the licence for every repository in `algorithm_repository`,
into `repository_metrics`. Daily. The stars stay off the method pages, since
they move every day; the archived flag, the licence, the release and a push
older than two years are written there, after each repository link
(`repo_facts()` in `build_pages.py`), because they change rarely.

### `build_publication_impact.py`
OpenAlex `cited_by_count` and work id per publication, into
`publication_impact`. Weekly. Run it before `build_affiliations.py`, which
skips any publication without an OpenAlex id.

### `build_citations.py`
The intra-catalog citation graph from Crossref and Semantic Scholar, into
`publication_citation`. Monthly; `--only <ids>` for new papers. Writes
nothing until the walk ends, and fuzzy title matches go to
`citation_audit.csv`. A title match the stricter rule refuses goes to
`citation_refused.csv`, and an edge it once made is deleted when nothing
else in the run supports it.

### `build_journal_metrics.py`
OpenAlex two-year mean citedness per peer-reviewed venue, into
`journal_impact`. Twice a year.

### `build_benchmarks.py`
Results, curves and rankings from bittremieuxlab/denovo_benchmarks, into the
`benchmark_*` tables. Weekly; exits early when the upstream commit has not
moved.

### `build_proteobench.py`
ProteoBench's de novo DDA-HCD submissions, into the `proteobench_*` tables.
Weekly, with the benchmarks.

### `build_candidates.py`
Papers that probably belong in the catalog: works our papers cite and works
citing them, scored by how many of ours they link to. Monthly in CI, writes
`candidates.csv` only, and skips everything in `WATCHLIST.md` and
`screening_decisions.tsv`.

### `build_dnps_candidates.py`
The same question asked of the DNPS-DR daily literature report (a Hugging Face
Space). Monthly in CI, writes `dnps_candidates.csv` only, leaving out anything
already decided; when something is left, the workflow opens an issue.

## Curation (local)

### `build_abstracts.py`
Backfills `publication.abstract` from bioRxiv, arXiv, Europe PMC, OpenAlex
and Crossref, recording the source; never overwrites a hand-entered abstract.

### `build_similar_papers.py`
Embeds every publication's title and abstract with SPECTER2 (`allenai/specter2_base` plus the `allenai/specter2` proximity adapter, trained on citation links) and records each paper's nearest works by cosine similarity in `publication_similar`: every one at or above 0.93, at most 12 and at least 3 (`--min-sim`, `--max-k`, `--min-k`; the reasoning is `MIN_SIM_NOTE` in the script), for the publication pages' **Similar papers**. A preprint and its version of record are one work, and so are two papers with an identical title, so a list never spends two lines on one paper or lists a paper's own other version. A paper with no abstract is embedded from its title, and its page says so. Embeddings are cached in `.cache/embeddings/`, keyed by model and text, so a rerun embeds only new or edited papers (seconds, against about six minutes on CPU for all of them). The model is not a project dependency: `uv run --with adapters --with torch python3 scripts/build_similar_papers.py --write`. Report-only without `--write` (`--json`, `--csv`); `--write` replaces the table in one transaction. `refresh-similar-papers.yml` runs it on every push that changes `denovo.db`, with CPU torch and the embedding file cached; by hand it is only needed to try a setting. `--model specter2_refresh` selects the August 2023 refresh, which the citation-graph test found no better.

### `build_affiliations.py`
Institutions, departments, cities and countries from OpenAlex, matched per
byline into `publication_author_affiliation`. Report-only until `--write`;
refusals go to `affiliation_audit.csv`.

### `build_author_ids.py`
Fills `author.orcid` and `author.openalex_id` from OpenAlex, matched per
publication; anything ambiguous goes to `author_id_audit.csv`.

### `build_versions.py`
Links preprints to their peer-reviewed versions through `publication_version`,
from bioRxiv and Crossref relations; uncertain pairs go to
`version_audit.csv`.

### `build_checkpoints.py`
Checks every recorded model checkpoint link (live, gated, dead,
unverifiable); `--mirror` reports what could be backed up and what blocks it.

### `build_patents.py`
The patent tables' builder. `add` catalogues a patent family by one of its
publication numbers, with the method it claims; `refresh` fills each row from
its Google Patents page (dates, assignee, status, family members, forward
citation counts), links inventors to authors only on evidence, and records
what each patent cites that the catalog holds: other catalogued patent
families, and catalog papers matched from its literature citations by
`build_citations.py`'s own matcher. `search` writes `patent_candidates.csv`
only, from title searches and the citations of every catalogued patent.

### `build_repository_candidates.py`
Proposes code repositories for methods that have none, from the URLs their own
PDFs print, scored by name match and availability wording. Writes
`repository_candidates.csv` only.

### `build_repository_search.py`
Asks GitHub and GitLab for the code of every method with no repository, by
method name and by paper title, and scores each hit on its README: does it
cite the describing paper, is it named after the method, is it owned by one
of the paper's authors. Forks and aggregator READMEs (Awesome lists, paper
digests) are never trusted. Writes `repository_search.csv` only.

## The PDF library and what is mined from it (local)

### `build_pdf_library.py`
Keeps `~/Documents/de_novo_peptide_sequencing/pdfs/` in step with the catalog:
`report`, `fetch` (only what a source states is free), `ingest` (hand
downloads, with chapter slicing), `rename`, `dedupe`, `supplements`.

### `build_pdf_abstracts.py`
Lifts an abstract out of a paper's own PDF for rows no API can serve, and
rejects anything that does not end like an abstract.

### `build_dataset_accessions.py`
Finds repository accessions (PXD, MSV, Zenodo, figshare, Hugging Face) in the
PDFs and their supplementary files, and links papers to datasets already
catalogued, always as `uses`; unknown accessions go to `dataset_candidates.csv`.

### `build_paper_comparisons.py`
The comparison-table miner: locates benchmark tables in the PDFs, parses them
under a set of named guards, and resolves methods, datasets, metrics and
bases. Holds the per-paper registries.

### `review_comparisons.py`
Builds the local review page that puts every mined table beside a crop of the
printed one, takes sign-offs from `paper_comparison_review.json`, and with
`--write-db` rebuilds the `paper_comparison*` tables.

### `image_tables.py`
Finds tables that exist only as images and turns two agreeing vision-model
readings into a grid the miner can resolve.

### `read_table_images.py`
Reads table crops with one vision model per run (GLM-OCR or PaddleOCR-VL)
into a cache, and `--crosscheck` reads the text tables too.

### `crosscheck_tables.py`
Compares every mined text table with both vision-model readings row by row,
and points a person at any cell both models read differently.

### `build_table_vlm.py`
An earlier, single-model cross-check of a table read by a vision model;
report-only.

### `build_table_structure.py`
Reads a table's column grouping from its arXiv LaTeX source, where one
exists, and proposes overrides for the miner.

## The site

### `build_pages.py`
Generates one Quarto page per paper, method, author, institution, venue,
dataset, family and application area, from `denovo.db`.

### `slugs.py`
The URL of every generated page, shared by `build_pages.py` and `index.qmd`;
`--check` guards `slugs.lock`, and `REDIRECTS` keeps renamed URLs working.
`--write` refuses to drop a URL that has no `REDIRECTS` or `GONE` entry, and
`--history` (run in CI) checks every URL the lock has ever held.

### `render_scope.py`
Decides before a publish whether it needs a full, partial or index-only
render, from the manifest the previous run left in `_site`.

### `postrender.py`
Post-render fixes Quarto cannot express itself, run by `publish.yml` as its own
step after the render: the home page's sitemap entry, one search record per
generated page, the hidden OJS source stripped from the home page, and the
IndexNow key file.

### `feed.py`
Writes `_site/feed.xml`, an Atom feed of the 50 papers most recently added,
dated by `publication.added_on` and linked to their pages. Called from
`postrender.py` on every publish; deterministic, so a publish that adds no
paper leaves the file unchanged. `--stdout` prints it.

### `indexnow.py`
Submits the pages a publish changed to IndexNow (Bing and the other
participating engines), from the `.indexnow-urls` list `render_scope.py` writes.
Runs in `publish.yml` after the gh-pages push; never fails the publish.

### `build_og_card.py`
*Local.* Renders the site-wide social-media card, `images/og-card-v1.jpg`,
the picture a shared link shows on LinkedIn, Slack, Bluesky, Mastodon and X:
the title, the hero's four counts rounded down ("1,000+ papers") and papers per
year, laid out in HTML and screenshotted by headless Chrome. Run by hand when
the card should change, with `uv run --with pillow`; bump the `-vN` when the
picture changes. See "The social-media card" in `docs/publishing.md`.

## Checks

### `check_counts.py`
Keeps every number quoted in the docs and comments equal to the database, and
fails on a violated must-be-zero invariant. Runs in the pre-commit hook and in
CI. It also counts this folder against this file.

### `check_chart_overlap.py`
Renders nothing itself: drives the rendered `_site` in headless Chrome and
fails on any colliding or clipped chart label.

### `check_external_links.py`
*CI, weekly.* Checks every link that leaves the site (paper URLs and DOIs,
repositories, dataset deposits, checkpoints, supplements, patents, websites)
and keeps the ones that failed in `link_check`, which it alone writes. A link
is reported only after failing two weekly runs in a row, in one issue labelled
"broken links" (`check-external-links.yml`). DOIs, handles and PRIDE projects
are asked their APIs, since their pages answer 200 for anything; a 401, 403 or
429 (publishers refusing scripts) or a certificate error counts as unverified,
never as failed. With `--archive-minutes` it also keeps a Wayback Machine
capture of each archivable link in `link_archive`, asking for a new one when
there is none or it is over a year old, one request at a time, and stopping
after three refusals in a row; a reported link with a capture is listed
separately, since the site already links the capture in its place
(`archived_fallbacks()`, read by `build_pages.py` and `index.qmd`).

### `check_links.py`
Resolves every internal `.html` link in `index.qmd` and the generated pages to
its source `.qmd` and fails on any that is missing. `slugs.py --check` guards URL
stability; this guards URL existence (a slug computed differently for a page and
a link to it 404s). Runs in CI (`check-links.yml`).

## Shared modules

### `contact.py`
Reads the polite-pool contact address from `$DENOVO_CONTACT` and builds the
User-Agent and the OpenAlex `mailto` parameter that every builder calling
OpenAlex, Crossref, Unpaywall, DataCite or Europe PMC sends. Unset, the
builders name only themselves and the repository. Set it in your shell profile;
the refresh workflows pass the repository secret of the same name.

### `openalex_key.py`
Reads `OPENALEX_API_KEY` from the environment or `.env` and adds it only to
requests going to OpenAlex.
