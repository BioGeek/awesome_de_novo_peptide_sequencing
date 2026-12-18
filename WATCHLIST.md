# Watch list

Tools that belong in the catalog but cannot be added yet, and things deliberately
left out. Keep it short: this is a note, not a process.

Every one of the 843 `algorithm` rows has at least one linked publication, because
`publication_algorithm` is how an algorithm gets its authors, its date on the
swim-lanes, its venue and its place in the citation graph. A tool with no
manuscript would have no date to plot and an empty Authors section on its
generated page. The only repository-only entries in the catalog are two `kind='meta'` link
collections, `jingbo02 Awesome-Denovo-Peptide-Sequencing` and
`Zenteomics awesome-proteomics`, and
the weakest method-level precedent is DiffNovo-DIA, backed by a thesis. So a method
waits here until it has something citable.

## Waiting for a manuscript

### SemiNovo

| | |
|---|---|
| Repo | <https://github.com/grandOrgan/Seminovo> (MIT) |
| Dataset | `DarkSpec`, 4.5M unlabeled PRIDE spectra, <https://huggingface.co/datasets/PanLiu/DarkSpec> |
| Author | Pan Liu, PhD candidate, HKUST (Guangzhou) |
| First released | 2026-07-27, a single "Initial SemiNovo release" commit |
| Likely title | "SemiNovo: Learning Beyond Search-Identified Spectra for De Novo Peptide Sequencing" (the repo description; the README tagline is the looser "Learning de novo peptide sequencing models from unlabeled tandem mass spectra") |
| Last checked | 2026-08-31 |

Semi-supervised sequencing: a FlashAttention spectrum encoder with multi-scale
Fourier peak features, a causal Transformer decoder, and an exponential-moving-average
teacher generating cumulative-confidence pseudo-labels so spectra that database
search discards can still train the model. Follows the NovoBench data and evaluation
protocol, Casanovo-style beam search.

Searched 2026-08-31 with nothing found: Crossref (both title variants), arXiv,
bioRxiv, OpenAlex, web search, and the repo's own README/NOTICE. OpenAlex returns
346 hits for "seminovo" and every one is Portuguese for "pre-owned car".
OpenReview was inconclusive: keyword-matching blind submissions exist but do not
expose titles, which is consistent with a paper under review. The repo and the
dataset were created within an hour of each other and the repo has one commit, which
looks like code released to accompany a submission.

Do not be misled by the acknowledged `PanLiuCSU/CSL` repo. That is
"Semi supervised semantic segmentation in ICCV 2025", a computer-vision paper cited
for its confidence-based pseudo-label selection, not the SemiNovo manuscript.

When a manuscript appears, the classification is already worked out:
`kind='algorithm'`, `algorithm_family='Transformer (AR)'`, `is_deep_learning=1`,
`acquisition_mode='DDA'` (NovoBench benchmarks are DDA), repo as above.

### tims-Casanovo, ADDED 2026-11-29

Promoted into the catalog when its manuscript appeared: Dammann, Krishnan et
al., "Instrument-specific learning improves *de novo* peptide sequencing from
timsTOF spectra", bioRxiv 10.64898/2026.11.19.767847 (2026-11-28), publication
1018. The byline is the collaboration the June press release named: Noble,
Theis, Bittremieux and Bruker's Willems and Rosenberger. The paper calls the
model Casanovo with a subscript "tims"; the catalog row is `Casanovo-tims`, with
"Casanovotims" and "tims-Casanovo" as aliases. It is the second of the two
readings this entry left open: a separately trained model (6.8 million timsTOF
PSMs from 23 PRIDE projects), released as the `timstof` model of Casanovo v5.2.2
(2026-11-24). Both timsTOF checkpoints now sit on the new row: v5.2.2's, the
paper's model, and v5.2.0's, the earlier one this entry recorded on Casanovo.
The paper never mentions v5.2.0's.

### Beyond Best Guesses (Wilhelm lab, HUPO 2026 poster), ADDED 2026-10-26

Promoted into the catalog as publication 993, a `'presentation'`, once the
presenter, Cemil Can Saylan, sent the poster PDF (HUPO 2026, board
PS02.146, 2026-09-29). Its byline is Saylan, Armin Suleymaniniya and
Mathias Wilhelm, and the method it describes is new algorithm row
`Peptide similarity alignment` (PSA): error grading of *de novo* calls
against database-search peptides by Levenshtein tier and alignment event,
plus a one-class isolation-forest rescorer over Oktoberfest features. It
uses Casanovo and Prosit. The poster has no DOI and is not public, so the
row's URL is the tnuki listing; the PDF is in the local library only.

### Hellbender antimicrobial peptides — ADDED 2026-09-29

Promoted into the catalog as publication 357, once `publication_type`
`'abstract'` existed. This entry had recorded that it was "in scope on the
merits" and waiting "purely because of what the artifact IS", since "no
`publication_type` value fits without inventing an eighth". Two GMU
Journal of Student-Scientists' Research abstracts from the same lab forced that
eighth type, and this became addable in the same move. Kept as a short note
because the entry is the reason the type exists; see CLAUDE.md's schema
section.

### bedrock (MS2 foundation model) and MDLMDec

**Update 2026-10-08: the pair have published a foundation model, and it is
NOT bedrock.** "dIon: Fragmentation-Based Invariance for Self-Supervised
Learning of Tandem Mass Spectra" (arXiv 2610.06282, 2026-10-05; Nilsson,
Lapin, Payne, Wilhelm, Käll) is now publication 981 and algorithm `dIon`,
code at `statisticalbiotechnology/dIon` (one squashed "Initial commit" by
Alfred-N, 2026-10-02), checkpoints at `alfred-n/dIon`. It is a different
codebase and a different approach from the same people, with an overlapping
lineage, so this entry stays for both bedrock and MDLMDec.

Bedrock is Joel Lapin's long-running multi-task self-supervised sandbox: its
commit history runs 2023-10-27 to 2026-10-02 (the GitHub repo was only
created 2026-08-06, which is the date in the table below). Its `migratednv`
branch has none of dIon's machinery: no DINO, Sinkhorn, prototypes,
mixture/competing spectra or null-precursor views. What it has is a menu of
tasks:
- HiddenPeak, masked m/z classification over 0.1 Da bins with uniform 15%
  masking: dIon's objective in naive form, without span masking or isotope
  co-masking;
- HiddenCharge and HiddenMass, which amount to dIon's mixture-free
  precursor-inference ablation;
- MassCompetition, NaryTask, Maldi, ResidualRegression, a VAE and a
  diffusion decoder;
- JEPA (2026-09-27, "Running but not performing yet") and Data2Vec with an
  EMA target encoder (2026-09-30).

The encoder also has a pairwise-attention option (`bias='pairwise'`) and
optional charge/mass injection. So other objectives were still being tried
there days before dIon was released, and bedrock remains unpublished. MDLMDec
is not dIon either: dIon's sequencer is a Casanovo-style autoregressive
decoder, MDLMDec's name says masked diffusion, and PR 87 is still open.


| | |
|---|---|
| Repos | <https://github.com/jlapin1/foundation> (Apache-2.0, Python) and the MDLMDec submission at <https://github.com/bittremieuxlab/denovo_benchmarks/pull/87> |
| Authors | Joel Lapin (author 31, TUM Computational Mass Spectrometry) and Alfred Nilsson (author 32, KTH Science for Life Laboratory) |
| First released | 2026-08-06 (history from 2023-10-27); last pushed 2026-10-02 |
| Last checked | 2026-10-08 |

Two artefacts from the same pair, tracked together because they appear to be one
line of work. The repo is named `foundation`, described as "Foundational model
take 2", and its README reads in full: "# bedrock / Alfred and Joel's project on
foundation models for ms2 spectra". The other is **MDLMDec**, opened as PR 87
against the Bittremieux lab's `denovo_benchmarks` on 2026-08-20 and still open,
whose author describes it in the PR body as "Unpublished model I've worked on".

Both authors are already in the catalog as co-authors of Pairwise Attention
(publications 4 and 269), which is how the README's first names resolve: "Joel"
is Joel Lapin at TUM and "Alfred" is Alfred Nilsson at KTH. That is inference
from the pairing and the repo owner, not something either artefact states.

Searched 2026-09-22 with nothing found: Crossref by title and by author, arXiv
(`all:MDLMDec`, 0 entries), and OpenAlex (`search=MDLMDec`, 0 works). The repo
carries no citation file, no preprint link and no homepage.

One connection worth noting but NOT relied on: PR 87 targets a benchmark that is
plausibly the project behind publication 259, "A living proteomics benchmark for
comprehensive evaluation of deep learning-based de novo peptide sequencing
tools" (algorithm 229, a Nature Methods Registered Report on which Lapin is an
author). The repo itself carries no description, licence, homepage or README
reference to that registered report or its figshare DOI, so the link is likely
rather than established, and no repository URL has been recorded against
algorithm 229 on the strength of it.

When a manuscript appears, two entries are likely rather than one, and they need
separating before classification: a foundation model for MS2 spectra is not
necessarily a de novo sequencer at all (compare `Diffusion spectrum foundation
model`, algorithm 242, which is `kind='adjacent'`, against `InstaNovo-FM` and
`Casanovo Foundation`, which are `kind='algorithm'`), and MDLMDec being
submitted to a de novo benchmark implies it is one. Do not assume the repo and
the PR describe the same model.

### AlphaNovo

| | |
|---|---|
| Cited as | Lebedev, M. et al. "AlphaNovo enables de novo peptide discovery beyond canonical proteomes." In preparation. |
| Group | Mann lab, Max Planck Institute of Biochemistry, Martinsried; "Lebedev, M." is presumably Mikhail Lebedev (ORCID 0009-0008-3646-7899), fourth author of FastaLake |
| Training data | MetaPTCM, "a large corpus that includes non-tryptic peptides and diverse post-translational and chemical modifications alongside conventional tryptic spectra" |
| Checkpoint named | `model-epoch12-step058020-peprecall0.5156.ckpt`, SHA-256 `68ff1bfa6e20a2eab7a32f2589d6354e4a0d9e7d41d38ff7dfcf999ca863eacd` |
| Surfaced by | FastaLake (publication 985, `10.64898/2026.10.08.757395`), its reference 16 and supplementary reference 6 |
| Last checked | 2026-10-12 |

A *de novo* sequencer that FastaLake uses but does not describe: FastaLake takes
its "full-length" predictions as exact queries to pick metaproteomic search
databases. What the FastaLake preprint does report about it, all on DDA data:
the top-ranked prediction matched the reference-database identification for
51.8% of 801,613 CAMPI spectra, I and L treated as equal (per-acquisition median
67.7%, range 26.3-79.2%), and 85.3% of the 271,469 that passed the score filter
used for database selection. It also emits "bags", runs of residues with a
predicted composition but no fixed order, which FastaLake tried and set aside.
The `peprecall0.5156` in the checkpoint name is a training-time validation
figure, not a benchmark result.

Searched 2026-10-12 with nothing found: OpenAlex (its only AlphaNovo hit is
FastaLake), GitHub repository search, and `MannLabs/alphanovo` (404). FastaLake's
data statement says its AlphaNovo prediction exports will be released on
publication, which may come before the model itself.

When a manuscript appears: `kind='algorithm'`, `is_deep_learning=1`,
`acquisition_mode='DDA'` at least (its only reported use), the family read from
the paper rather than guessed, and a `'uses'` link from publication 985 to the
new row. That link is the reason to record it here rather than leave it in
FastaLake's reference list.

### RawSci-Bench (general language models on the nine-species yeast holdout)

| | |
|---|---|
| Title | "A benchmark of general language models on raw scientific records" |
| Authors | Hanna Liu, Carl Ma, Kelvin Mo, Zihuai He, Luna Lyu, Le Cong, Vadim N. Gladyshev, Eric Sun, James Zou, Tony Wyss-Coray, Kejun Ying (corresponding, Stanford) |
| Manuscript | <https://albert-ying.github.io/RawSci-Bench/RawSci-Bench_paper.pdf>, a PDF on the project site, no DOI or arXiv id |
| Repo | <https://github.com/albert-ying/RawSci-Bench> (MIT), created 2026-11-27 |
| Task | `w8-nine-species-yeast`, <https://albert-ying.github.io/RawSci-Bench/#task=w8-nine-species-yeast> |
| Last checked | 2026-11-29 |

54 specialist benchmarks from six fields, each re-posed as a prompt to seven
general-purpose language models given only the raw record, no tools and no task
training. One is *de novo* sequencing: 40 spectra sampled from the 111,312 of
InstaNovo's nine-species test split (`InstaDeepAI/ms_ninespecies_benchmark`, the
yeast holdout; the catalog's `InstaNovo split` version), scored as peptide recall
at full coverage with I and L equal. Gemini 4 Neon sequenced 26 of 40 (0.65,
interval 0.50-0.80); the other six scored 0.26 to 0.375 (Claude Fable 5.2 and
Gemini 4 Hydrogen 0.375, GPT-6.2 Astra 0.325, Claude Opus 5.5 and GPT-6.2 Sol
0.30, Gemini 3.8 Flash 0.26). With the spectrum withheld every model scored 0.
The paper deliberately prints **no specialist list** for this task, saying the
published evaluations "differed from the conversion in subjects, folds, inputs or
targets", so it is not a ranking against InstaNovo or Casanovo, and 40 spectra
leave a wide interval.

Searched 2026-11-29 with nothing found: Crossref, arXiv and OpenAlex by title and
by "RawSci-Bench". When a citable version appears: a `kind='benchmark'` row, a
publication `'uses'` link to the nine-species benchmark at its `InstaNovo split`
version, and a sentence in `BENCHMARKS.md`, since it is the first record of
general language models sequencing spectra directly.

### nf-ms-dda-casanovo (Nextflow workflow for Casanovo)

| | |
|---|---|
| Repo | <https://github.com/mriffle/nf-ms-dda-casanovo>, created 2024-07-08, Apache-2.0 |
| Docs | <https://nf-ms-dda-casanovo.readthedocs.io/> |
| Linked from | Casanovo's "Running it" note |
| Last checked | 2026-12-08 |

A Nextflow workflow that runs Casanovo end to end in pinned containers:
optional msconvert conversion of vendor raw files to mzML, Casanovo itself,
and conversion and upload of the results to Limelight. Inputs may be local or
PanoramaWeb WebDAV URLs. No paper and no DOI: the README and its Read the Docs
site cite nothing, checked 2026-12-08.

When something citable describes it: `kind='adjacent'`, `is_deep_learning=0`,
`acquisition_mode='DDA'`, then drop the explicit link from Casanovo's note,
since the page links catalog methods by name.

### casanovoutils (Noble lab evaluation toolkit)

| | |
|---|---|
| Repo | <https://github.com/Noble-Lab/casanovoutils>, created 2026-01-20, no licence file |
| Docs | <https://casanovoutils.readthedocs.io/en/latest/> |
| Cited by | publication 1018 (Casanovo-tims), Methods, "General performance evaluation" |
| Last checked | 2026-11-29 |

"Utility tools for evaluating, visualizing, and manipulating peptide-spectrum
match (PSM) data", for Casanovo, mzTab and MGF files. The Casanovo-tims paper
scored itself and its four baselines with it: precision-coverage curves at the
peptide and amino-acid level, sorted by score, with the area under the curve as
the AP. A prediction counts as correct allowing I/L, K/Q and F with oxidised M
as substitutions. No paper of its own and no Zenodo DOI: searched GitHub and the
Casanovo documentation on 2026-11-29.

When something citable describes it: `kind='adjacent'`, `is_deep_learning=0`,
`acquisition_mode=NULL`, and a `'uses'` link from publication 1018. It also
belongs on the site page *How de novo sequencing is scored*
(`analysis/metrics/`), which compares each tool's evaluation code version by
version. Its substitution pairs are the ones Casanovo's own mass-tolerance
matching already accepts (K/Q differ by 0.036 Da, F and oxidised M by 0.033,
inside its 0.1 Da), but whether its code matches Casanovo's elsewhere is
unchecked.

### RocNovo (USTC, IEEE BIBM 2026)

| | |
|---|---|
| Repo | <https://github.com/lastmme/RocNovo>, created 2025-10-28, Apache-2.0 (third-party data and code keep their own terms, see its `LICENSE_SCOPE.md`) |
| Second repo | <https://github.com/lastmme/RocNovo-Lightning>, created 2026-02-10, a Lightning port with a `rocnovo` CLI (`denovo`, `train`), no licence file |
| Weights | <https://modelscope.cn/models/lastmme/RocNovo> |
| Evaluation data and scripts | <https://modelscope.cn/datasets/lastmme/RocNovo-evaluation> |
| Authors | Hongtao Xu, Peng Xiong, Haoran Zheng, University of Science and Technology of China |
| Title | "RocNovo: Bidirectional Peptide Sequencing with Contrastive Global Priors and Rotational m/z Embeddings" |
| Venue | IEEE BIBM 2026 (Dallas, 1 to 4 December 2026), submission B2354, per the README |
| Last checked | 2026-12-08 |

Contrastive spectrum-peptide pretraining (a CLIP stage, frozen into the
sequencing model), rotary position embeddings over continuous m/z, and
bidirectional autoregressive decoding. Trained on MassIVE-KB v1 and the
NovoBench sets.

Accepted, not yet citable: no arXiv or bioRxiv preprint, and a title search
found nothing on 2026-12-08. BIBM papers reach IEEE Xplore some weeks after the
meeting, so look again in January 2027.

When the proceedings paper appears: `kind='algorithm'`,
`algorithm_family='Transformer (AR)'`, `is_deep_learning=1`,
`acquisition_mode='DDA'`, publication type `'peer-reviewed'`, with both repos
as `algorithm_repository` rows and an `algorithm_usage` row. Two checks before
recording its numbers:

- The README reports "AA Precision". The model builds on ContraNovo-style
  contrastive pretraining, so read its evaluation code (on the ModelScope
  dataset repository, not on GitHub) against *How de novo sequencing is
  scored* (`analysis/metrics/`) before calling it a precision.
- It reports a "Nine-species V2 (filtered)" average, on a retained subset with
  its own exclusions. That is not any of the versions on the nine-species page
  (`NINE_SPECIES.md`), so do not put it beside another tool's nine-species
  number.

### FragNovo (Nesvizhskii lab, FragPipe 25.0), ADDED 2026-12-18

| | |
|---|---|
| Release | FragPipe 25.0, <https://github.com/Nesvilab/FragPipe/releases/tag/25.0>, 2026-12-16, on the new De Novo tab |
| Source | Closed: a Rust binary built from a private repository, in academic and commercial builds, each checking a licence file offline |
| Model notice | <https://github.com/Nesvilab/FragPipe/blob/741f008fe3a289ba7b3dd1683778ddd0eb556462/FragPipe-GUI/licenses/fragnovo-models/NOTICE>, dated 2026-12-04 |
| Authors | Nesvizhskii lab, University of Michigan |
| Last checked | 2026-12-18 |

A *de novo* engine inside FragPipe that runs on the CPU, without a GPU or
Python. It can LoRA fine-tune its models on the MSFragger results of the same
experiment, writes its predictions into `psm.tsv` (agreeing with the database
search or not, plus confident calls on unidentified spectra), sorts each as a
database peptide, an isobaric variant or a novel sequence, and writes an
augmented FASTA for a second search. Six models, tryptic (Orbitrap DDA,
Orbitrap DIA, timsTOF diaPASEF) and nonspecific (Orbitrap DDA, timsTOF
ddaPASEF and diaPASEF). DIA data goes through pseudo-MS/MS spectra from
diaTracer or DIA-Umpire.

The NOTICE says the models are fine-tuned from two catalog methods: XuanjiNovo
(MassNet-DDA, Apache-2.0) for DDA and the three nonspecific models, RefineNovo
(MIT) for DIA and diaPASEF, with a retention-time branch and rows for extra
tokens added.

Not citable yet: the release notes say the manuscript is in preparation and ask
users to cite FragPipe 25.0, which is a website, not a paper. Look again with
FragPipe's next release.

When the manuscript appears: `kind='algorithm'`, `is_deep_learning=1`,
`acquisition_mode='both'`, and `algorithm_family='Transformer (NAR)'` if the
paper confirms the base models' architecture survived the fine-tuning. Link
XuanjiNovo and RefineNovo as `'uses'`. No `algorithm_repository` row for the
FragPipe repository: it holds the GUI and the licences, not FragNovo's code.

### Two ICLR 2027 submissions under double-blind review: NTS and FreeDIA

| | NTS | FreeDIA |
|---|---|---|
| Title | "Non-Tryptic Terminus Simulation for Generalizable *De Novo* Peptide Sequencing" | "FreeDIA: Search-Free Pretraining for DIA *De Novo* Peptide Sequencing" |
| Forum | <https://openreview.net/forum?id=FLoQoJGlbX>, submission 35746 | <https://openreview.net/forum?id=CJoZ5zKN1L>, submission 52809 |
| Submitted | 2026-09-18 (revised 2026-11-16 with an ablation, appendix A.5) | 2026-09-19 |
| Code | <https://zenodo.org/records/22787952>, open, creator "Anonymous authors": `nts.py`, the trained weights, the processed test sets | a supplementary zip on the forum only |
| Last checked | 2026-12-16 | 2026-12-16 |

Both are in the catalog's scope and both are blocked for the same reason: the
forum pages, the PDFs and the Zenodo record all say "Anonymous authors", and a
title search on Crossref and arXiv found no preprint. A publication needs a
byline. ICLR 2027 decisions are due late January 2027. ICLR then reveals the
authors of accepted and rejected papers alike, and of withdrawn ones too:
publication 64 was a withdrawn ICLR 2026 submission and has its byline. So
look again in February. The forums answer scripts with a challenge page. A headful Chrome
over the DevTools protocol reads them, `citation_*` meta tags included.

**NTS** is a data augmentation for training. It drops a tryptic peptide's
C-terminal residue and removes or mass-shifts the fragment ions that held
it. Intensities stay as they were. K/R C-termini fall from 95.8% to 49.8% of
the training set. It retrains Casanovo, π-HelixNovo and π-HelixNovo2 with
and without NTS (600k steps each) and reports average relative peptide recall
gains of 33.0%, 15.6% and 14.6% on 11 test sets: ABRF HeLa, PXD012645,
PXD008844, PXD010559, PXD016315, PXD013233, PXD016001, PXD008808, PXD004452
(four proteases), MSV000094014 (non-enzymatic synthetic peptides) and
MSV000079801 (IgG1). It trains on Casanovo's preprocessed nine-species
release, Zenodo 6791263. Classify it as `kind='algorithm'`,
`algorithm_family='Transformer (AR)'` (all three backbones are), with
`is_deep_learning=1`, `acquisition_mode='DDA'`, and `'uses'` links to the
three models. Its "peptide recall" is the forum's Equation 18, matched over
predicted peptides, which a reviewer flagged as a precision. Read it against
*How de novo sequencing is scored* (`analysis/metrics/`) before recording it.

**FreeDIA** pretrains a DIA spectrum encoder without database search. The
labels are DIA-Umpire precursor-fragment co-elution assignments, used as
supervision and never as a filter. It then fine-tunes an autoregressive
decoder in both directions and adds a spectrum-evidence reranker. It
pretrains on the CPTAC ccRCC and PDA DIA studies (datasets 501 and 502) and
evaluates on the OC and UTI cohorts of MSV000082368, splitting by unseen
peptide and by held-out sample. The baselines are Cascadia, DIANovo,
Transformer-DIA (the catalog's DiaTrans) and DeepNovo-DIA. Classify it as
`kind='algorithm'`, `algorithm_family='Transformer (AR)'`,
`is_deep_learning=1`, `acquisition_mode='DIA'`.

When either is de-anonymized, add it as `journal = 'OpenReview'`,
`publication_type = 'preprint'` (like publications 20, 24 and 64). If it is
accepted, add it as `'ML conference'` with venue ICLR 2027, as ReNovo and
SearchNovo are. Do not decide that from the forum page alone. See "An
OpenReview forum page is not a proceedings paper" in CLAUDE.md. The PDFs are
in `~/Downloads` as `35746_Non_Tryptic_Terminus_Sim.pdf` and
`52809_FreeDIA_Search_Free_Pret.pdf`. File them with `build_pdf_library.py
ingest` once the rows exist.

## Considered, not added

- **"Label-free amino acid identification for de novo protein sequencing via
  tRNA charging and current blockade in a nanopore"** (`10.1101/2020.06.25.170803`,
  bioRxiv 2020). A theoretical, partly simulated procedure that identifies a
  cleaved terminal residue by charging its cognate tRNA and reading the
  released AMP through a nanopore. Out on the boundary already recorded below:
  the catalog holds no non-MS primary sequencing platform, and admitting one
  sets that precedent for the whole adjacent field. Surfaced by the ten-year
  denovo-radar harvest of 2026-10-04.

- **"Batch-processing of imaging or liquid-chromatography mass spectrometry
  datasets and De Novo sequencing of polyketide siderophores"**
  (`10.1016/j.bbapap.2016.12.003`, BBA Proteins and Proteomics 2017). CycloBranch
  dereplication of microbial siderophores from imaging and LC-MS data. The
  analyte is a polyketide, not a peptide, so the *de novo* sequencing here is of
  a different molecule class. Same harvest.

- **"Correction to: Introducing π-HelixNovo for practical large-scale de novo
  peptide sequencing"** (`10.1093/bib/bbae134`, Briefings in Bioinformatics,
  March 2024). An erratum to publication 34, surfaced by the denovo-radar
  harvest of 2026-10-04. A correction notice is not a paper: it has no byline
  in Europe PMC and no abstract, and its content belongs to the article it
  corrects, which is already here. Recorded so the radar stops proposing it.

- **"Artificial intelligence integration into biological sciences: Applications,
  opportunities and challenges"** (`10.56612/ijaaeb.v6i1.259`, Int J Applied and
  Experimental Biology, online 2026-09-14). A single-author review, filed under
  the journal's **Plant Biology** section and written from a Botany department,
  whose entire *de novo* content is one clause: "Models such as XL-MSDigger can
  predict peptide sequences from MS spectra, while DLDN-Bench can perform *de
  novo* peptide sequencing."

  This is the shape the review bar exists to exclude, and topic X here is all of
  AI in biology. Admitting it would admit every AI-in-biology review ever
  written. Same call as the bean-peptides review above, for the same reason.

  Two notes for anyone who revisits it. The PDF reads as an unfinished proof:
  the header says `2027, Vol. 6, NO. 1, ???` and `Published: ????????`, both
  placeholders, while Crossref indexed it 2026-09-14, so the volume year and the
  online date disagree by a year. And of the two tools it names, DLDN-Bench is
  already algorithm 174 here.

- **XL-MSDigger** (`10.1038/s41467-026-69489-8`, Nat Commun 17:2554,
  2026-02-10). Reached via the review above, which describes it as a tool that
  "can predict peptide sequences from MS spectra". It does not. Reading the
  paper: it is a deep-learning platform for cross-linking MS built on Deep4D-XL,
  which predicts **retention time, collisional cross-section and fragment ion
  intensity** for cross-linked peptides, and uses those predictions for
  rescoring, FDR evaluation and predicted spectral libraries in DDA and DIA
  cross-link identification.

  Property prediction and rescoring over a database search, with no *de novo*
  component anywhere, which is exactly the ground CorrDIA was refused on: out of
  scope even as an adjacent tool. Revisit only if a later version sequences
  cross-linked peptides without a database.

  Worth recording that the review's paraphrase of it was wrong, since that
  paraphrase is the only reason it looked like a candidate.

- **CoSpred** ("Complete Spectrum Predictor"; `10.1002/pmic.70004`, Proteomics
  2025-06-30; preprints `10.1101/2024.01.18.576149` on bioRxiv and
  `10.21203/rs.3.rs-3880586/v1` on Research Square; code
  `pfizer-opensource/CoSpred`, Apache-2.0). A transformer encoder that predicts
  the complete MS/MS spectrum of a peptide, backbone and non-backbone ions,
  for building spectral libraries. By Liang Xue, Shivani Tiwary, Mykola Bordyuh
  and Robert Stanton at Pfizer, the group behind publication 458, the BCB '23
  *de novo* immunopeptidomics benchmark abstract, which is how it surfaced.

  Out because neither the abstract nor the README mentions *de novo* sequencing:
  it is a spectral-library tool for database and library search. Prosit and
  MS2PIP are in the catalog as `adjacent` only because they are used to rescore
  *de novo* results, and CoSpred has no such use on record, so a spectrum
  predictor is not in scope by virtue of being one. Revisit if a paper uses it to
  rescore or validate *de novo* candidates.

- **Koina** (Lautenbacher et al., "Koina: democratizing machine learning for
  proteomics research", Nature Communications 16, 9933, 2025,
  `10.1038/s41467-025-64870-5`). A server that hosts spectrum, retention-time
  and other predictors (Prosit, MS2PIP, AlphaPeptDeep, 3DMolMS) behind one
  API. Surfaced from Yuhui Hong's homepage on 2026-12-09, along with her
  small-molecule papers, which are out of scope. Out for the CoSpred reason:
  it serves predictions for library and database search, and nothing on
  record uses it on *de novo* results. Oktoberfest calls it, so it is one
  step behind publication 993's rescorer; revisit if a *de novo* paper names
  it directly.

- **"De Novo Peptide Sequencing by Tandem Mass Spectrometry"**, ResolveMass
  Laboratories Inc. (<https://resolvemass.ca/de-novo-peptide-sequencing-by-tandem-mass-spectrometry/>),
  bylined Anusha Sinha, 2026-08-07. **Kept here because it is a genuinely good
  summary of the field**, not because it is close to admissible.

  What it covers, in ~8-9k words: the core idea of sequencing without a
  database; when it is needed (unsequenced organisms, monoclonal antibodies,
  endogenous peptides, venom, novel PTMs); the underlying chemistry (proton
  mobility, backbone cleavage, the b/y/a/c/z/d/w ion series); the standard
  failure modes (leucine/isoleucine, missing fragments, near-isobaric masses,
  chimeric spectra); and PEAKS, Novor, pNovo, Lutefisk, Casanovo, InstaNovo and
  pi-PrimeNovo by name. Six peer-reviewed citations.

  Why it stays out: it is a commercial laboratory's service page as much as an
  article, with no DOI, no venue and no peer review, so it is not citable in the
  sense `publication` requires. The nearest precedent cuts both ways -- the
  Micromass MassLynx guide is `publication_type='resource'` and is also vendor
  documentation -- but that row exists because it is the ONLY documentation of
  PepSeq's method, i.e. it is the primary source for something in the catalog.
  This page documents nothing that is not already better documented by the seven
  tools it names. Useful as an orientation for a newcomer; redundant as a row.

- **CorrDIA** (`10.3390/app13105969`). DIA deconvolution feeding a conventional
  database search, with no *de novo* component, so it is out of scope even as an
  adjacent tool. Revisit only if it acquires one.
- **"Bioactive Peptides from Common Beans: A Review"** (MDPI *Nutraceuticals*
  6(3):62, 2026-09-17). A review of bean peptide bioactivity whose only *de novo*
  content is one generic sentence, naming no tool: "In instances where a reliable
  match is not available, de novo sequencing facilitates the inference of amino
  acid composition and order through the analysis of fragmentation patterns."

  This one also fixes the bar for `kind='review'`, which until now was only
  implicit in the rows themselves. **All 49 existing review entries have de novo
  sequencing as their subject, or as the method underpinning the body of work
  being reviewed**: that holds even for the domain-flavoured ones, which is why
  the snake venom proteomes review ("assembled largely via de novo sequencing")
  and Flying under the radar ("argues de novo identification is
  under-appreciated") qualify. There is no entry of the form "review of topic X
  that mentions de novo in passing", and admitting one would admit the unbounded
  set of food, venom and clinical peptide reviews that each carry a sentence like
  the above. A `review` row should promise that reading it teaches you something
  about de novo sequencing.

  Reconsider only if a review of this shape turns out to compare de novo tools,
  name software, or present de novo-derived sequences as evidence. Contrast the
  cricket hydrolysate paper (`10.1016/j.fufo.2026.101187`), same food-peptide
  space and same subdomain, which is IN because it ran PEAKS for 25,582
  assignments and the peptides it identified are the result.

- **"The genetic origin of evolidine, the first cyclopeptide discovered in plants,
  and related orbitides"** (`10.1074/jbc.RA120.014781`, J Biol Chem 2020; preprint
  `10.1101/2020.06.10.145326`). The worked example of a **false friend**: it uses
  *de novo* **transcriptomics**, which is not *de novo* peptide sequencing.

  Both phrases use "de novo" to mean "without a reference", and there the
  resemblance ends. *De novo* peptidomics is de novo peptide sequencing, reading
  sequence off MS/MS fragment ladders, applied to a peptidome: same technique as
  this catalog's subject, different analyte, so it counts. *De novo*
  transcriptomics is reference-free assembly of RNA-seq reads into transcripts:
  different molecule, different instrument, different algorithms, no mass
  spectrometry at all. The adjective modifies the assembly, not the sequencing.

  The paper settles it on its own terms. Its text has four uses of "de novo
  transcriptom*" and **zero** of "de novo sequenc*"; the single "de novo peptide
  sequencing" in the document is in reference 9, a citation. And the workflow runs
  the opposite way from de novo: "Having the sequences for transcripts encoding
  putative novel cyclic peptides facilitated their identification and sequencing
  from LC-MS/MS data. We found peaks corresponding to six additional peptides of
  ~13 predicted by transcriptomic data." The transcriptome supplied the candidate
  sequences and MS confirmed them, which is targeted matching against a custom
  database.

  Two traps worth knowing if you re-check it. Grepping for "PEAKS" gives three
  hits and none is the software: they are chromatographic and NMR *peaks*. And
  the PMCID is PMC7573267, one digit from PMC7573262, which is an unrelated
  chaperone paper.

  Worth revisiting only if the group publishes cyclopeptide work that actually
  sequences de novo. Reference 9 shows they know how: it is Behsaz et al.,
  "De novo peptide sequencing reveals many cyclopeptides in the human gut",
  the **CycloNovo** paper, already algorithm 53 and publication 56 here, with
  Joshua S. Mylne as its author 9. Following that reference is what exposed the
  seven truncated bylines fixed in 17b9a5e.

- **The Research Square posting of InstaNovo** (`10.21203/rs.3.rs-3376248/v1`,
  posted 2024-05-02). A second preprint of a paper already in the catalog, and a
  deliberate decision not to add it rather than an oversight.

  It is a genuinely distinct record, which is what makes it tempting: its title
  says "Diffusion-powered" where the bioRxiv row (publication 1) says "Accurate,
  database-free", and its first author is Timothy Jenkins rather than Kevin Eloff.
  By the BiATNovo precedent that is normally enough to earn its own row.

  The reason to leave it out is `publication_version`. Its UNIQUE index on
  `published_id` lets only one preprint claim the Nature Machine Intelligence
  paper, so adding this row forces a choice between a 19-month gap measured from
  bioRxiv and an 11-month gap measured from Research Square. Crossref would argue
  for the latter, since the Nature article's `has-preprint` names only the
  Research Square DOI, but the lifecycle chart is answering "how long until this
  work was formally published", and the honest clock starts when the work first
  became public in August 2023.

  Worth knowing for its own sake: that same Crossref asymmetry is why bioRxiv
  reports `published: "NA"` for `10.1101/2023.08.30.555055` to this day. The
  bioRxiv record carries no relation at all, so bioRxiv's matcher has nothing to
  work from. It is not a bioRxiv bug.

- **"A Universal-Binder, De Novo Peptide Sequencing Platform with a Fluorescence
  Lifetime Fingerprint"** (`10.26434/chemrxiv-2025-zvkqs`, ChemRxiv 2025-10-24,
  Schilling et al., Oregon Health & Science University). Surfaced by
  `denovo-radar`, and the paper the catalog's **measurement-modality boundary**
  was drawn on, so the reasoning is recorded rather than the verdict alone.

  It genuinely sequences peptides *de novo*: single peptides are bound to a glass
  surface by the C-terminus and read with a universal-binder approach and an
  optical readout, the fluorescence lifetime of each binding event acting as the
  residue fingerprint. Nothing about the scope rule for *de novo* excludes it. It
  is not mass spectrometry.

  **The catalog holds no non-MS primary sequencing platform, measured rather than
  assumed.** Edman degradation appears in exactly three rows (209, 339 and 352)
  and in every one of them only as a cross-check on a sequence that MS/MS
  produced. So admitting this would not extend an existing precedent, it would
  set the first one, and it would set it for a whole adjacent field:
  fluorosequencing, nanopore peptide reads and the Quantum-Si platform all have
  the same claim on entry the moment this one is in. `acquisition_mode`, which
  every `algorithm` row carries and the site filters on, has no meaning for any
  of them, which is the schema noticing the same thing.

  Out for now on that basis, and **the boundary, not the paper, is what to
  revisit**. The question to answer first is whether this catalog is about
  reading peptide sequence without a database (in which case next-generation
  protein sequencing belongs, as a `kind` of its own with a NULL
  `acquisition_mode`) or about reading it off fragment spectra (in which case it
  stays out and so does the rest of that field). Deciding per paper is how a
  catalog ends up with one arbitrary member of a field it does not cover.

- **"Applications of Liquid Chromatography-Tandem Mass Spectrometry (LC-MS/MS)
  in Protein Structural Analysis"** (`10.1080/00032719.2026.2766423`,
  *Analytical Letters*, online 2026-11-23, 42 pages; Xu, Gao, Chen and Wu,
  State Key Laboratory of Food Science and Resources, Nanchang University).
  Proposed as a downstream application; it is a review, of LC-MS/MS for
  primary structure, modifications, cross-links and spatial structure, mostly
  in food science. *De novo* sequencing is not its subject: the abstract closes
  on "three developments that mitigate, without removing" the dependence on
  sequence databases, one of them "deep-learning de novo sequencing and learned
  PTM (post-translational modification) localization".

  More than the one-sentence mentions above, so it is out by the review bar
  rather than by the passing-mention rule, and **undecided rather than
  refused**: the bar's own exception (a review that compares de novo tools,
  names software, or presents de novo-derived sequences as evidence) may hold
  for that closing assessment, and only the full text can say. Taylor &
  Francis, paywalled; checked from the abstract alone on 2026-11-26. Read the
  closing section before deciding.

- **"Authentication of nine poultry species using high-performance liquid
  chromatography–tandem mass spectrometry"** (`10.1016/j.foodcont.2020.107803`,
  *Food Control* 122, April 2021; Häfner, Kalkhof and Jira, Max Rubner-Institut).
  **Undecided rather than refused.** Publication 1019 runs its PEAKS Studio 10.0
  "*de novo* peptide sequencing" "as described in" this paper, so it very likely
  used PEAKS *de novo* sequencing to find its species markers. But that is the
  later paper's description, and the abstract (OpenAlex has none) cannot settle
  it. Elsevier, paywalled, and no copy could be reached on 2026-11-30, by script
  or by the maintainer. If it qualifies: a food-authentication downstream application
  that uses PEAKS, beside publications 1019 and 1020 from the same group.

- **"A Rapid and Robust Targeted Proteomics Method for the Quantitation of
  Cross-Contaminations and Adulterations with Meat in Vegan and Vegetarian Meat
  Analogues"** (`10.1021/acs.jafc.4c12769`, *J. Agric. Food Chem.* 2025; Häfner,
  Jira, Kranz, Haase, Bolumar and Brockmeyer). Out: a targeted MRM method that
  quantifies four meat markers already found (DFNMPLTISR, DLEEATLQHEATAAALR,
  IQLVEEELDR, LDEAEQLALK), with no *de novo* sequencing or PEAKS anywhere in the
  full text, read 2026-11-30. Cited by publication 1019, which takes its meat
  markers and its low-resolution sample preparation from it.

## Published elsewhere, already handled

`build_versions.py` reports any tracked preprint whose bioRxiv `published` field
names a journal DOI the catalog does not have. That list was empty as of
2026-08-31; the three it found (Pairwise Attention, Modanovo, Improvements to
Casanovo) are now in. Re-run it after adding papers rather than tracking those by
hand here.
