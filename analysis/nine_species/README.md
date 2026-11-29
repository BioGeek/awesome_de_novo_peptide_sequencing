# Nine-species versions, spectrum by spectrum

The code behind the site page *The nine-species benchmark, version by version*,
whose source is [`page.qmd`](page.qmd) in this folder. It puts every public
version of the nine-species benchmark on one spectrum key, `(species, raw file,
scan)`, and compares them.

It is **not** part of the catalog's pipeline: nothing here reads or writes
`denovo.db`, nothing runs in CI, and `scripts/check_counts.py` does not look in
this folder. It needs about 110 GB of downloads and 30 GB of RAM, so it was run on
a workstation, under `~/data/ninespecies/` (every path below is relative to that):
`raw/` for downloads, `tables/` for one parquet per source file, `results/` for
the outputs. Python 3.12 with polars, pyarrow, numpy, requests and pyteomics.

## Run order

[`run_all.sh`](run_all.sh) runs everything below in order, from public sources
to the numbers the page prints, and skips what it finds done. Every input is in
[`sources.py`](sources.py), which [`download_sources.py`](download_sources.py)
fetches from and the page's appendix links to. The environment is
[`requirements.txt`](requirements.txt), Python 3.12.

**Every number on the page comes from [`page_numbers.py`](page_numbers.py)**, one
decorated function per number, naming its sources and the scripts its input
comes from. It writes [`page_numbers.json`](page_numbers.json), which
`scripts/build_pages.py` substitutes into the page's `{{n:<id>}}` placeholders
and turns into the page's appendix, code included; `page_numbers.py --check`
recomputes them all and compares. A number with no function behind it cannot
reach the page, so do not type one into `page.qmd`.

| step | script | what it does |
|---|---|---|
| list | `massive_ls.py`, `zip_ls.py`, `ftp_head.py` | list MSV000081382 and MSV000090982 over FTPS (TLS is required), list a remote zip's members over HTTP range requests, peek at a file's first bytes |
| jobs | `make_jobs.py`, `make_jobs_zip.py` | one extraction job per MGF: the original's species files, 10k subsets and fold files, the three MassIVE releases, Zenodo main and balanced |
| download | `pdl.py`, `start_zenodo.sh` | segmented parallel download; Zenodo gives about 0.7 MB/s to one connection and 40 MB/s to sixteen |
| extract | `run_jobs.py` → `extract.py` | one parquet per MGF: label (raw and normalised), precursor, charge, RT, peak count, TIC, top-10 peak m/z |
| extract | `run_tabular.sh` → `extract_tabular.py` | the same schema for the non-MGF copies: InstaNovo's parquet split and IPC files, dIon's parquet, Percolator's PSM tables |
| extract | `datazip.py` | spectrum headers of Zenodo's 59 GB `nine-species-data.zip`, streamed one request per member, never written to disk |
| key | `percolator_keyed.py` | Percolator's `PSMId` to (raw file, scan), via the file-index lines in `percolator.log.txt` |
| compare | `a_*.py` | one script per question; `ns.py` (loading, label normalisation, masses) and `compare.py` (spectrum-level diff) are shared |
| denovo_benchmarks | `make_jobs_dnb.py` → `run_jobs.py`, then `a_dnb.py` | its nine-species MGF chunks in MSV000096182, keyed through its own `9_species_*_labels.csv` (`<raw>_<chunk>:<index>`) |
| label census | `page_numbers.py` (`census_*`) | ProteoBench's `SEQ=` lines, denovo_benchmarks' 2024 labels and its newer sample-data labels (pinned to commit `8a0b8cc`, fetched by `download_sources.py`), read straight from `raw/`: how often each set modifies a peptide and which modifications it uses |
| site | `export_site_data.py` | the small `site_data.json` the site page's charts read, Sankey flows included; `page.qmd` is that page's source, copied to `pages/analyses/` by `scripts/build_pages.py` |
| numbers | `page_numbers.py` | every number the page prints, into `page_numbers.json` |

The order within `a_*.py` matters in one place: `a_flow.py build` writes
`results/registry.parquet`, one row per spectrum seen in any version, and
`a_leak.py`, `a_fate.py`, `a_converted.py` and `a_dnb.py` read it. `a_dnb.py`
writes `dnb_keyed.parquet`, which a second run of `a_leak.py` picks up.

## Four things worth knowing before changing anything

- **The InstaNovo split is keyed by POSITION.** Its records carry no scan, but
  row *i* of its train and valid is row *i* of v1's yeast-excluded fold files and
  row *i* of its test is row *i* of v1's yeast file (all 639,286 agree on
  precursor and peak count), so `a_flow.py` keys it by row. Matching records to
  scans by precursor and peaks, as `a_instanovo.py` does, lost 744 to ties.

- **Labels go through one normaliser** (`extract.norm_seq`, re-applied at load
  time by `ns.renorm`), because the versions spell the same peptide six ways:
  `C(+57.02)`, `C+57.021`, `+42.011ABC`, `[+42.0106]-ABC`, denovo_benchmarks'
  `n[42.0106]ABC` and Tide's
  `A[42.0106]BC`, which puts an N-terminal modification on the first residue,
  after that residue's own modification if it has one. Static
  carbamidomethylation is written out everywhere, because Tide and DeepNovo omit
  it. A difference the normaliser does not absorb shows up as a fake label
  change, so check one before believing a count.
- **The original deposit spells two species "bacteria"**, so species come from
  the PXD in each TITLE (`ns.original`), never from the PEAKS project name.
- **Join versions that lack a raw file through one that has it.** Zenodo main
  carries only species and scan; it is keyed through MassIVE 2024 on (species,
  scan, precursor string, RT), and through Percolator's PSM for the 20,123
  spectra the 2024 release does not hold. Balanced and dIon are keyed through
  main.

## To do: a twelfth version, Zenodo's July 2024 release

Found on 2026-11-29, after the page was computed, and postponed by choice. Zenodo
record 12819174 has two versions: [12819175](https://doi.org/10.5281/zenodo.12819175)
(2024-07-25) and 13685813 (2024-09-04), the v2 main and balanced this page uses. The
July `nine-species-main.zip` is a different build. Its own `nine-species-main.txt`
counts 2,843,631 spectra and 258,105 peptides, against 2,838,117 and 168,422 in
September's. It ships one MGF per raw file (339 in species folders) and no mzSpecLib,
so it carries the raw file that v2 main lacks. Its total is 1,274 short of the
MassIVE 2024 build's, so it may be that build trimmed. FragR (bioRxiv
10.64898/2026.11.23.768748) evaluates on 77 whole MGFs from it. The catalog already
records it, as dataset version "revised (Zenodo July 2024)".

To add it to the page:

1. In `sources.py`, add `v2_main_july2024`
   (`https://zenodo.org/records/12819175/files/nine-species-main.zip`, 12.4 GB), and
   fetch it with `pdl.py`.
2. In `make_jobs_zip.py`, add one `zip_mgf` job per member, with source
   `zenodo_july2024` and the raw file taken from the member path.
3. Compare it with v2 main on (species, scan, precursor string, RT), and with the
   MassIVE 2024 build on (species, raw file, scan). Count spectra shared and only
   in one version, labels changed, and peptides in more than one species.
4. Add `page_numbers.py` functions for those counts. Then add a row to the
   versions table and change "eleven" to "twelve" in `page.qmd`, its description
   and NINE_SPECIES.md.

Three ways to scope it, as weighed on 2026-11-29:

- **Targeted:** both Zenodo mains, about 37 GB, 1 to 2 hours.
- **Plus MassIVE 2024:** adds about 30 GB more.
- **Full rerun of `run_all.sh`:** puts it in the flow chart, the registry and the
  leak numbers too. About 110 GB, and space has to be freed on localchor first.

`page_numbers.py` has no merge mode: `--only` computes without writing. A targeted
run therefore needs one, or the full rerun, because the tables behind the other
numbers are gone.
