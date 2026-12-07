
# Awesome *De Novo* Peptide Sequencing

[![DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.20825736-blue.svg)](https://doi.org/10.5281/zenodo.20825736)

A comprehensive, curated, and interactive map of the *de novo* peptide sequencing field. Algorithms, post-processors, downstream applications and adjacent tools, covering both deep-learning and classical approaches. Includes a SQLite database of papers, models, authors, affiliations, and venues, alongside a Quarto-based interactive website with Observable JS visualisations tracking publication impact, journal metrics, and GitHub activity across the field, plus a generated page for every paper, author, method, institution, venue, application area and architecture family, and a benchmark section ranking the methods on both public benchmarks.

🌐 **Live site:** <https://jeroen.vangoey.be/awesome_de_novo_peptide_sequencing/>

## Scope

The repository tracks the *de novo* peptide sequencing field broadly. Every catalogued entry carries three classifier columns on its `algorithm` row, which its papers inherit through `publication_algorithm`:

- **`kind`**: one of: `algorithm` (core sequencer), `post-processor` (re-ranker / FDR / refinement), `downstream-application` (uses de novo output for biology, e.g. neoantigen discovery), `adjacent` (DB search hybrids, glycopeptide tools), `review` (literature survey), `benchmark` (evaluation framework / dataset), or `meta` (everything else: commentaries, theses without a method, …).
- **`is_deep_learning`**: `TRUE` / `FALSE`, so readers can compare DL-based and classical approaches side by side.
- **`acquisition_mode`**: `DDA`, `DIA`, `both`, or *not applicable*.


## What's here

- **`denovo.db`**: SQLite database of papers, models, authors, affiliations, cities, countries, and venues. **The source of truth.**
- **`denovo.sql`**: committed SQL dump of `denovo.db` so diffs are reviewable in git.
- **`index.qmd` + `_quarto.yml`**: the Quarto site. `index.qmd` is the interactive overview, charts powered by Observable JS; `pages/` holds a generated detail page for every publication, author, algorithm, institution, venue, application area and multi-method architecture family, written by `scripts/build_pages.py` at build time and not committed.
- **`scripts/`**: every script that builds, refreshes, mines or checks the catalog, each described in [`scripts/README.md`](scripts/README.md). In short:
  - **scheduled refreshes** that each own a slice of the database and run on a cron in `.github/workflows/`: citation graph, OpenAlex citation counts, venue metrics, GitHub activity, and the two public benchmarks ([bittremieuxlab/denovo_benchmarks](https://github.com/bittremieuxlab/denovo_benchmarks) and [ProteoBench](https://proteobench.cubimed.rub.de/denovo_DDA_HCD));
  - **curation tools** that fill abstracts, author identifiers, affiliations and preprint links, and that propose papers, datasets and code repositories the catalog is missing, for a person to accept;
  - **the PDF library and its miners**, local only: a folder of paper PDFs kept in step with the catalog, from which repository accessions and the papers' own comparison tables are read;
  - **the site**: `build_pages.py` writes a page per entity and `slugs.py` keeps every published URL stable;
  - **checks**: `check_counts.py` keeps every number quoted in the docs equal to the database, and `check_chart_overlap.py` fails on a colliding chart label.
- **Curated judgement**, committed beside the data because it cannot be re-derived: `paper_comparison_review.json` (which mined comparison tables a person signed off), `screening_decisions.tsv` (papers screened and rejected or held, so they are not proposed again) and `slugs.lock` (every published URL).
- **`BENCHMARKS.md`**: which public benchmarks of the field exist, which two the site charts and why, and the retrained-versus-released trap that makes three of them look comparable when they are not.
- **`WATCHLIST.md`**: methods that belong in the catalog but have nothing citable yet, plus things deliberately left out and why.
- **[BioGeek/denovo-radar](https://huggingface.co/spaces/BioGeek/denovo-radar)**: a Hugging Face Space listing recent *de novo* peptide sequencing papers, each marked against this catalog; refreshed weekly by `.github/workflows/refresh-denovo-radar.yml`.
- **`plots.ipynb`**: Jupyter notebook for offline exploration / sanity checks (static matplotlib figures, not published).

## Use the data

Everything on this site comes from one SQLite file, and you are welcome to it:

- [**`denovo.db`**](https://github.com/BioGeek/awesome_de_novo_peptide_sequencing/raw/main/denovo.db) (about 9 MB): the database itself. Open it with the `sqlite3` CLI, [DB Browser for SQLite](https://sqlitebrowser.org/), Python's `sqlite3`, R's `RSQLite`, or DuckDB's `sqlite` extension.
- [**`denovo.sql`**](https://github.com/BioGeek/awesome_de_novo_peptide_sequencing/blob/main/denovo.sql): the same data as a plain-text SQL dump, for diffing or loading into another database.
- [**`feed.xml`**](https://jeroen.vangoey.be/awesome_de_novo_peptide_sequencing/feed.xml): an Atom feed of the papers as they are added.

The tables that matter most are `publication`, `algorithm` and `author`, joined through `publication_algorithm` (whose `role` says whether a paper `describes` a method or `uses` it) and `publication_author`. `algorithm_usage` says what it takes to run each tool. Which open-source deep-learning methods released their trained weights, oldest first:

```sql
SELECT a.name, MIN(p.publication_date) AS first_paper, u.licence
  FROM algorithm a
  JOIN algorithm_usage u        ON u.algorithm_id = a.id
  JOIN publication_algorithm pa ON pa.algorithm_id = a.id AND pa.role = 'describes'
  JOIN publication p            ON p.id = pa.publication_id
 WHERE a.is_deep_learning = 1
   AND u.availability = 'open source' AND u.weights = 'released'
 GROUP BY a.id ORDER BY first_paper;
```

The data are [CC BY 4.0](LICENSE): use them for anything, with credit. To cite a fixed snapshot rather than a moving `main`, use a [Zenodo](https://doi.org/10.5281/zenodo.20825736) version; see the citation below. The `data/*.json` files the homepage loads are its own internals and change shape without notice: build on the database instead.

## Contributing

**Easiest:** [suggest a paper](https://github.com/BioGeek/awesome_de_novo_peptide_sequencing/issues/new?template=suggest-paper.yml) with a link to it (DOI, arXiv, bioRxiv, OpenReview, …) and I'll wire it into the database for you. Corrections (wrong author lists, missing affiliations, mis-classified `kind` / `is_deep_learning` / `acquisition_mode`, broken links, you name it) are equally welcome: [report an error](https://github.com/BioGeek/awesome_de_novo_peptide_sequencing/issues/new?template=report-error.yml). Anything else can go in a [blank issue](https://github.com/BioGeek/awesome_de_novo_peptide_sequencing/issues/new).

### Advanced: edit the database directly

If you're comfortable with SQLite, the source of truth is `denovo.db` and you can edit it with any tool: `sqlite3` CLI, [DB Browser for SQLite](https://sqlitebrowser.org/), DataGrip. A new paper typically needs:

- One row in **`algorithm`** if the method is new (set `name`, `algorithm_family`, `short_description`, `kind`, `is_deep_learning`, `acquisition_mode`, and `subdomain` for a `downstream-application`). Code repositories are **not** a column here: add one row per repo to **`algorithm_repository`** (`algorithm_id`, `url`, `sort_order`).
- One row in **`publication`** (`title`, `publication_date`, `doi`, `publisher`, `url`, `journal`, `publication_type`).
- One row per author in **`author`** if they are new, then one row per author in **`publication_author`** with `author_order` set to the byline position.
- One row in **`publication_algorithm`** connecting the new publication to its model(s). Set `role` to `'uses'` for a tool the paper runs but does not introduce, and leave it at the `'describes'` default for the method the paper is about. The distinction drives what each method page lists as its papers and its authors, so a paper that ran PEAKS on a snake venom does not turn its authors into PEAKS authors.
- Affiliations: insert into **`country` → `city` → `affiliation`** and link each author with **`author_affiliation`** (re-use existing rows where possible: author names and `(affiliation.name, department)` are the natural keys).

Then regenerate the human-readable dump so the diff is reviewable:

```bash
sqlite3 denovo.db .dump > denovo.sql
git add denovo.db denovo.sql
```

Open a PR with both files. The GitHub Action rebuilds the site and pushes to `gh-pages` on merge. It renders only the pages the change touches, so it is usually live within 10 to 20 minutes, or about an hour if the change touches more than 60 pages and every page is re-rendered.

**One-time setup per clone**: run `git config core.hooksPath .githooks` to activate the tracked pre-commit hook. Whenever you stage `denovo.db` it regenerates `denovo.sql`, so the two cannot drift apart in a commit, and it refreshes the row counts quoted in the documentation.

## Preview locally

```bash
uv sync
uv run quarto preview
```

## License

Dual-licensed so the data and the code each get the convention of their own community:

- **Curated catalog + prose** (`denovo.db`, `denovo.sql`, `index.qmd`, README and other docs) → [**CC BY 4.0**](LICENSE). Use it for anything, commercial or otherwise; the only ask is appropriate credit (see [Citation](#citation)).
- **Python scripts** (every `.py` file in [`scripts/`](scripts/)) → [**MIT**](LICENSE-CODE). Standard permissive terms; copyright notice must be preserved when redistributing.

The Zenodo deposit is archived under CC BY 4.0 (the umbrella that covers the bulk of the artefact). The MIT terms on the helper scripts ride along for anyone who wants to lift the scripts into a permissively-licensed downstream tool.

## Citation

If you use this catalog, please cite it:

> Van Goey, J. *Awesome De Novo Peptide Sequencing.* Zenodo. <https://doi.org/10.5281/zenodo.20825736>

Machine-readable metadata lives in [`CITATION.cff`](CITATION.cff); GitHub renders a "Cite this repository" button in the sidebar that exposes BibTeX / APA / RIS / EndNote conversions.

