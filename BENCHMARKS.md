# Benchmarks

Which public benchmarks of *de novo* peptide sequencing exist, which of them this
catalog charts, and why the rest are not charted. Written 2026-09-30; the
availability column is the part that dates fastest, so it carries the evidence
that was actually checked rather than a conclusion.

Every benchmark below is also a catalogued `algorithm` row with
`kind='benchmark'` and a page of its own. This file is about their **results**.

## The two the site charts

| | [denovo_benchmarks](https://github.com/bittremieuxlab/denovo_benchmarks) | [ProteoBench](https://proteobench.cubimed.rub.de/denovo_DDA_HCD) |
|---|---|---|
| Question | how does a tool hold up across conditions | with these settings, on this data, where does it land |
| Data | 86 datasets: instruments, organisms, digests, PTMs, synthetic | one, the published nine-species benchmark, 779,879 spectra |
| Who runs the tools | the benchmark, in per-tool containers | whoever submits, with their parameters recorded |
| Results | `results/<dataset>/*.csv`, committed per dataset | one JSON per submission, committed |
| Refreshed by | `build_benchmarks.py` | `build_proteobench.py` |

Both are polled weekly by `refresh-benchmarks.yml`, which no-ops when the
upstream commit has not moved. The metric definitions, and the three ways they
are easy to misread, are in `docs/benchmarks.md` under **Public benchmarks** and
**ProteoBench**.

## The ones it does not chart, and what would have to change

| benchmark | results published as | blocker, as checked |
|---|---|---|
| **AbNovoBench** | leaderboard at abnovobench.com | The site's TLS certificate is **self-signed**: `curl` exits 35 and WebFetch refuses. The GitHub repo (`dumbgoos/AbNovoBench`) is 34 blobs of evaluation pipeline with no results file. A valid certificate, or a results file in the repo, would make this a two-hour job. |
| **NovoBench** | Table 2 of the paper (the PDF committed to its repo is an earlier draft; see below) | 117 blobs, no CSV or JSON. And it answers a different question: see below. |
| **NovoBoard** | — | `nh2tran/NovoBoard` carries no results files. |
| **DLDN-Bench** | — | `ddz-icb/DLDN-Bench` has `create_result_csv.py`, a script that *produces* result CSVs, but no CSVs. |
| **MSConsensus** | Table 8 of the NeurIPS 2026 paper, and a leaderboard at msconsensus-leaderboard.netlify.app | Checked 2026-11-26. The leaderboard's two rows (InstaNovo 1.2.2, Casanovo 5.1.2: AA precision, recall, F1) are compiled into its JavaScript bundle, whose file name is a build hash, so there is no stable address to poll; they equal Table 8 without its two AP columns. `chrisagrams/MSConsensus` holds a README, a data-loader notebook and the project files, no results. Unlike NovoBench it runs the released checkpoints, but on its own consensus holdout, which v1.0 splits by spectrum row. A results file in that repository would make it a small job. |
| **Living proteomics benchmark** | Nature Methods Registered Report, March 2026 | **Already charted: its running implementation IS denovo_benchmarks** (`bittremieuxlab/denovo_benchmarks`), the first benchmark above. What is still missing is the peer-reviewed results paper, not the data. It is explicitly designed as a continuously updated resource, co-authored by 53 researchers spanning most of the groups whose tools it evaluates. |

The bar for adding one is the same bar the two charted benchmarks clear: results
published as data, at a stable address, refreshed by their owners. A leaderboard
that can only be read by a human is a page to link to, not a source to chart.

## The retrained-versus-released trap

**NovoBench's numbers are not comparable with the other two, and all three say
"nine-species".** This is the single most likely way to publish a wrong
comparison in this field, so it is written down here.

NovoBench **retrains every architecture itself but one**: batch size 32, 30
epochs, on the nine-species split of 499,402 training spectra, keeping the
checkpoint with the lowest validation loss. The one exception is InstaNovo: "We
used the official pre-trained Instanovo model for testing on the Nine-species
and HC-PT datasets, while the remaining models were trained from scratch on
three datasets" (Section 7.1, in both the arXiv version and the NeurIPS 2024
proceedings). denovo_benchmarks and ProteoBench run the checkpoint you would
download for every tool.

The gap that produces is large and, crucially, runs in **both directions**:

| nine-species, peptide-level precision | NovoBench (retrained) | ProteoBench (released) |
|---|---|---|
| Casanovo | 0.481 | **0.650** |
| π-HelixNovo | 0.517 | **0.595** |
| AdaNovo | 0.505 | **0.589** |
| DeepNovo | **0.428** | 0.346 |
| InstaNovo | 0.532, the **released** checkpoint (0.164 retrained, in the repository's draft only) | not submitted; 0.853 median AP over 86 datasets in denovo_benchmarks |

DeepNovo scores *better* retrained, because its released weights are old. That
two-way split is the tell: NovoBench measures an architecture's data efficiency
at a small fixed budget, which flatters tools whose public checkpoints are weak
and penalises tools whose checkpoints came from far more data.

**Which NovoBench you read decides InstaNovo's row.** The PDF committed to
NovoBench's repository, `NovoBench_revised_version.pdf`, is an earlier draft in
which InstaNovo was retrained like the rest: 0.164 peptide precision on
nine-species, 0.057 on HC-PT, and a note that "InstaNovo have a lower training
loss than CasaNovo". Released InstaNovo was trained on **28 million labelled
spectra** against that run's 499,402, a 56-fold difference. The published
versions dropped the retrained run and printed the released checkpoint instead:
0.532 on nine-species, 0.572 on HC-PT, and no seven-species result. This file
used to quote the draft's 0.164 as NovoBench's; it is a true statement about a
model the draft trained, and about no version of the paper anyone cites. The
catalog's comparison tables are read from the published versions, with
InstaNovo's basis recorded as released and every other model's as retrained.

**That training split also overlaps ProteoBench's test set.** NovoBench's
499,402 training spectra are the original 2017 deposit's yeast-held-out fold,
the same set InstaNovo publishes as its split, and 132,897 of ProteoBench's
779,879 spectra (17%) are the same scans, relabelled by the revised search:
71% of its mouse spectra and half its human ones. Only yeast and *B. subtilis*
are clean. A NovoBench-style model scored on ProteoBench is partly scored on
its training data, and the same goes for denovo_benchmarks' nine-species sets:
22% of their spectra are scans from that split.

**And denovo_benchmarks' nine species are not the revised benchmark**, although
its `datasets_info.py` names MSV000090982. Its own deposit, MSV000096182, holds
101 raw files relabelled by its own search, and half its spectra are not in
Zenodo main, so its nine-species numbers and ProteoBench's are on different
spectra. The spectrum-level trace is the site page
[The nine-species benchmark, version by version](https://jeroen.vangoey.be/awesome_de_novo_peptide_sequencing/pages/analyses/nine-species-versions.html).

Two smaller versions of the same trap, both already live on the site:

- **Precision at a tool's own coverage flatters a tool that answers less.**
  ProteoBench's design discussion works this out and settles on the area under
  the precision-coverage curve; the site offers precision, precision at full
  coverage and AUC, and π-PrimeNovo moves from first to fourth between the first
  and the last.
- **The AP of an averaged curve is not the average of APs.** InstaNovo's median
  per-dataset AP is 0.854 and the AP of its dataset-macro-averaged curve is
  0.736. Both are correct; they answer different questions, and the site labels
  which is which.

## Not benchmarks, though they are often cited as one

- The **nine-species dataset** and its rebalanced successor are *data*, not a
  leaderboard. Three benchmarks above evaluate on it, which is exactly why
  "on nine-species" identifies almost nothing on its own. [The nine-species benchmark, version by version](https://jeroen.vangoey.be/awesome_de_novo_peptide_sequencing/pages/analyses/nine-species-versions.html)
  follows every spectrum through its eleven public versions.
- **NovoBoard** is an FDR and accuracy *framework*: a way to compute a number,
  not a published set of numbers.
- Several catalogued `kind='benchmark'` rows are one-off evaluation papers
  (monoclonal-antibody assembly, sequence ambiguity, noise and missing
  cleavages, degraded proteins). They are worth reading and are not sources of
  refreshable results.
