# The comparison-tables page

Source of the site page [What the comparison tables measure](https://jeroen.vangoey.be/awesome_de_novo_peptide_sequencing/pages/analyses/reported-results.html).
`scripts/build_pages.py` runs the two scripts below, copies `page.qmd` to
`pages/analyses/reported-results.qmd`, inlines `site_data.json` as the OJS value `ns`, and
turns every `{{n:<id>}}` into a link to its entry in `page_numbers.json`.

| File | What it is | Written by |
|---|---|---|
| `build_site_data.py` | reads `denovo.db` (read-only) and writes the page's data | |
| `site_data.json` | repeats, measurements, rankings and the ProteoBench comparison | `build_site_data.py` |
| `page_numbers.py` | one function per number on the page | |
| `page_numbers.json` | every number, with its code and sources | `page_numbers.py` |
| `run_all.sh` | runs both, for a local look | |

## What keeps it current

Nothing here is curated: every input is a table the catalog already keeps, the verified
comparison tables (`paper_comparison_measurement`), the two benchmarks (`benchmark_*`,
`proteobench_*`) and the publication rows. So `build_pages.py` rebuilds the data on every
publish (the `rebuild` key of its `ANALYSES` registry), and a new verified table or a weekly
ProteoBench refresh reaches the page without anyone running anything. Both scripts write only
when their output changed, so an unchanged database leaves the page's hash and date alone.
The pre-commit hook also runs `run_all.sh` when `denovo.db` is staged, so the committed copies
stay in step and a diff shows what moved.

A number the page quotes in prose names a model (`casa_aa_papers`, `prime_pb`). If a model
drops out of the data, `page_numbers.py` raises `StopIteration` and the build fails, rather
than printing a stale number: rewrite the sentence.

## The rules, and why

- **A repeat needs three equal species.** One shared average can agree by chance; three species
  in a row, at the coarser of the two printed precisions, do not. `MIN_SHARED` in
  `build_site_data.py`.
- **One work is counted once.** A preprint and its proceedings, or two preprints of one method
  (RankNovo's OpenReview and arXiv postings cannot both be `publication_version`-linked to its
  ICML paper), are one work: they never repeat each other, and a later version's copy of its
  own table is dropped before anything is counted. Without that the first draft counted
  CrossNovo's and RefineNovo's proceedings as repeating other papers a second time and put the
  share at 38%, not 24%.
- **"Sharing an author" is a fact, not a judgement.** Most repeats are one lab reusing its own
  earlier table, which is legitimate; the page says so. What it changes is that agreement
  between those papers is one measurement.
- **The ProteoBench comparison uses peptide recall only.** It is correct peptides over all
  spectra in both ProteoBench and the papers that print it; amino-acid "precision" in the
  Casanovo v3 family is a recall (see the metrics page), so it is not compared.
