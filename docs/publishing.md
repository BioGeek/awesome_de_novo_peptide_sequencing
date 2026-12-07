# Publishing: render scope, structured data, IndexNow and the URL lock

Split out of CLAUDE.md; read it when working on this area. Counts in it are kept current by `scripts/check_counts.py`, like CLAUDE.md's.

## The publish renders what changed, not everything

`render_scope.py` decides, before Quarto is invoked, whether the publish needs
**full**, **partial** or **index** scope. A full render is 1017 seconds and
98.7% of the job, essentially all of it the ~2485 generated pages at ~0.4s each;
index.qmd alone is 13.5s.

| mode | when | what runs |
|---|---|---|
| `index` | no generated page changed | `quarto render index.qmd` |
| `partial` | 1 to 100 pages changed | index.qmd, then one `quarto render` per changed page |
| `full` | Quarto version, `_quarto.yml` or `custom.scss` changed; no usable `_site`; more than 100 pages changed; or the workflow's `full_render` input | `quarto render` |

`index` is the common case: build_pages.py keeps volatile metrics out of the
pages, so the daily repo-metrics commit changes zero of them. `partial` is the
case this section is about, and the two that produce it are a new paper and the
weekly benchmark refresh, which touches the 17 method pages carrying a benchmark
line and nothing else. Authors, publications, institutions and venues are not
affected by a benchmark number, so they are not re-rendered.

**`_site/.render-manifest`** is how one run tells the next what it built: the
Quarto version plus `_quarto.yml` and `custom.scss` in one "global" hash, and
then a hash per page keyed by path. Path as well as content, so a slug rename
registers as a removal and an addition rather than as nothing. It lives inside
`_site` because gh-pages carries it to the next run, the same trick that makes
the restore step a free and exact cache. It replaced `.render-key`, a single
hash over everything, which could only answer "did anything change".

**One `quarto render` per file, because `quarto render a.qmd b.qmd` silently
renders only the first input.** That is the kind of thing that ships as "the
partial render works" while quietly publishing stale pages, so it is worth
saying twice. The per-file cost is ~6s in CI against ~0.4s inside a project
render, which is what sets the `MAX_PARTIAL = 100` cap: past that the full
render is both faster and more predictable.

**All three modes have now run in CI**, which is where the per-file number above
comes from:

| mode | run | wall clock | what it rendered |
|---|---|---|---|
| `full` | 36714122487 | 17m41s | everything, 2521 pages |
| `partial` | 36716139226 | 3m48s | index.qmd + 24 family pages, 192s in the render step |
| `index` | 36709905609 | 1m07s | index.qmd, 2497 pages byte-identical |

192s for index.qmd plus 24 pages puts a page at roughly 6s once index.qmd's own
~40s is taken out, so the 100-file cap costs about 10 minutes against 17m41s for
the full render. Break-even is nearer 160 files; the cap stays at 100 because a
change that size is rare and the margin is worth more than the minutes.

**The full render grows with the catalog, and the job's timeout has to grow
with it.** At about 0.4 s per page the 17 minutes above was for 2521 pages;
the citation sweep took the site to 6282, about 42 minutes, and the job's old
`timeout-minutes: 30` cancelled run 37236776725 at page 4370, leaving the
live site on the previous publish. It is 90 now. Re-check it whenever a bulk
import adds pages: the slug count `slugs.py --check` prints is the number to
multiply by 0.4 s.

A **full** project render empties `_site` and repopulates it at the end, so the
directory is bare for the whole 17 minutes; a partial render writes into
whatever is already there. The restore step therefore matters only to the two
fast paths, and the manifest is recreated after every render rather than carried
through one.

**What a partial render leaves alone**, all verified rather than assumed:

- the other pages in `_site`, which keep their bytes;
- `sitemap.xml`, which Quarto MERGES into rather than rewrites: it keeps all
  2449 entries and refreshes the ones it rendered. It only merges when the file
  is already there, though. Delete it and an index-only render produces a
  sitemap with **one** URL, which is the second reason the workflow restores
  `_site` from gh-pages before rendering anything;
- `search.json`, which `postrender.py` rewrites after EVERY render with one
  compact record per generated page. Quarto itself never indexes the pages
  (`search: false` in their metadata), because it would index each page's full
  text and every visitor downloads the file before their first keystroke. The
  record holds the page's title, its type ("Author", "Method", "Dataset"...)
  and the one-line description written for its meta tag, plus a dataset's
  accessions, so typing a name or `PXD003868` in the navbar search finds the
  page: 7186 records when measured, 2.7 MB, about 0.5 MB compressed. Records under `pages/`
  are replaced on each run, so a partial render cannot leave stale ones.
  Verified in headless Chrome: "Pevzner", "Casanovo", "Karolinska",
  "nine-species" and "PXD003868" each find their pages.

**A removed page forces the full render**, and the reason is the sitemap rather
than the page. Since Quarto merges into an existing `sitemap.xml`, neither fast
path can drop the entry, and the restore brings both the entry and the orphaned
`.html` back on the next run; only a full render, which empties `_site` and
writes the sitemap from what it produced, forgets a page. Removals are rare and
deliberate -- `slugs.py --check` fails the commit on one -- so 17 minutes is the
right price. Before the manifest this happened by accident, because any change
to the single key meant a full render anyway.

## The footer's "last updated" is the page's own date

Every page has the same footer (`page-footer` in `_quarto.yml`): who made the
catalog, its CC BY 4.0 licence, and the Zenodo DOI to cite. Its "last updated
on" is the day **that page's content** last changed, not the build date. A build
date would change all of the generated pages on every run, the daily metrics
refresh included, which is a full render every day and IndexNow told that
thousands of unchanged pages had changed.

So the date travels with the render manifest. `render_scope.py --record` keeps,
beside each page's source hash, the day that hash last changed: an unchanged
page keeps its date, a changed or new one gets the day of the publish. The
footer holds an empty `<span class="page-updated">`, and `postrender.py` fills
it on each page Quarto has just written. A page the publish did not re-render
comes back from gh-pages with its span already filled and stays byte-identical.
A full render, forced by a Quarto upgrade or a `_quarto.yml` edit, re-renders
every page and moves no date, because a full render empties `_site` and the
previous manifest is copied out of it first (`.render-manifest.prev`). The home
page, which re-renders on every run, takes the build date.

The tracking started on 2026-12-02, so every page's first date is that day: the
day the footer itself was added. Checked locally by backdating one page in the
manifest and re-rendering it unchanged, which kept the old date, while a page
whose hash had changed took the new one.

## The social-media card

Every page names one picture as its `og:image`, the card LinkedIn, Slack,
Bluesky, Mastodon and X show beside a shared link: `images/og-card-v1.jpg`,
made from `denovo.db` by `scripts/build_og_card.py` and run by hand, never in
CI. Before it, a shared link showed text only.

- **The tags are in the `include-in-header` block of `_quarto.yml`**, as an
  absolute URL, beside the `og:title` and `og:description` that Quarto rewrites
  per page. Quarto's own `open-graph` option was tried first and dropped: it
  resolved `image:` against each page's folder (`pages/algorithms/images/...`)
  and emitted a second `og:title` carrying the site title's Markdown asterisks.
- **The file is listed under `project.resources`**, since no page links it and
  Quarto copies only what is linked. A partial publish keeps it because the
  workflow restores `_site` from gh-pages before rendering.
- **The counts are floors** ("1,000+ papers", "3,800+ authors"), so the card
  stays true for months as the catalog grows. Platforms cache a card that long.
- **Change the picture, change the name.** LinkedIn caches a card by its URL,
  so a new picture under an old filename keeps showing the old one for weeks.
  Bump the `-vN` in the script's `OUT`, under `resources`, and in the
  `og:image` tag, then delete the old file.

## Structured data on the generated pages

Every generated page type but two carries a schema.org block from
`build_pages.json_ld()`: `ScholarlyArticle` for a paper, `Person`,
`Organization`, `Periodical`, `Dataset` and, for a patent, `CreativeWork`
(schema.org has no Patent type), and the home page a `Dataset` for the
catalog itself. Family and application-area pages have none.

**A dataset page's `Dataset` block is held to Google's rules.** Its
`description` must be 50 to 5000 characters or Search Console rejects it as a
critical error, so a `short_description` under 50 (often just the accession)
is padded with what the catalog knows: kind, acquisition, versions, papers
(`dataset_description()`). `creator` is the authors of the paper that
DEPOSITED the data, and is left out when no depositing paper is recorded.
`license` is left out everywhere: the catalog does not record the terms a
third-party deposit was released under, and the catalog's own CC BY 4.0 does
not cover the spectra. Search Console reports both as non-critical.

**A method page's `@type` follows what the catalog knows**, because the
`algorithm` rows span software, reviews, benchmarks and written-up workflows
and no one type is honest for all of them. A recorded repository makes it
`SoftwareSourceCode`, with the repository as `codeRepository`. Every other row
is a `DefinedTerm` in the catalog's `DefinedTermSet`, which claims only that
the catalog names and defines it: PEAKS is commercial software with no
repository, and manual interpretation is not software at all. Both carry the
DESCRIBING papers as `subjectOf`, never the ones that only ran the method.
A wrong `@type` is worse than none.

## IndexNow: telling Bing what changed

Google reads `sitemap.xml`; Bing, Yandex, Seznam and Naver also take
**IndexNow** pushes, and Bing's index is what Copilot answers from. After the
gh-pages push, `publish.yml` runs `indexnow.py submit`, which POSTs the changed
URLs to `api.indexnow.org`.

**The list comes from the `.qmd` hashes, not from what was rendered.**
`render_scope.py` compares each page's source with the restored manifest and
writes `.indexnow-urls` (outside `_site`, gitignored), whatever the render
scope. A full render forced by a Quarto upgrade rewrites every page and changes
what none of them says, and submitting thousands of unchanged URLs is exactly
what the protocol asks sites not to do. The home page is added only when some
page changed, since its build date moves on every run. The daily repo-metrics
commit therefore submits nothing.

**The key is public by design.** Ownership is proved by serving
`<key>.txt` containing the key, so anyone can read it; `postrender.py` writes it
into `_site` on every run, because a full render empties the directory. It
sits under the project path rather than at the domain root, which `keyLocation`
allows and which restricts the key to this site's URLs. The step waits up to
five minutes for gh-pages to serve the file before submitting, since a key that
cannot be fetched is answered 403, and every failure is a warning: the site is
live by then, and a lost ping costs crawl latency, nothing more.

## URLs are a lock file

`slugs.lock` records the published URL of every generated page. A slug is
derived from mutable data, so editing a title or a name silently rewrites a URL,
404s the old one and discards its search equity. `python3 scripts/slugs.py --check`
fails on a CHANGED or REMOVED entry and passes on an ADDED one; it runs in
`.githooks/pre-commit` and in `check-slugs.yml`.

A **changed or removed** URL is never auto-fixed: it fails the commit, because
rewriting the baseline for those is the very failure being guarded against.
When a rename is intended, run `--write` and let the lock diff record it.

**An UNMATCHED count also fails the commit**, and for the same reason a
changed slug does. `check_counts.py --fix` repairs a stale NUMBER and exits 0,
but it cannot repair a claim whose PATTERN no longer matches the prose, and for
that it exits 1. The hook used to discard that status with `|| true`, so
rewording a sentence in CLAUDE.md -- an ordinary thing to do, and something
`--fix` does itself -- could silently unmatch the regex that reads a number out
of it. The registry entry then checks nothing and nobody hears about it until
CI goes red; two commits went out that way. The auto-fix and the re-staging
still run first, so a refused commit keeps the numbers `--fix` just corrected.

**A VIOLATED invariant fails the commit too, and is never rewritten.** Some
claims state the value the data must have, always zero (family pages with
no note, for one), and `INVARIANTS` in `check_counts.py` names them. `--fix`
used to treat them like any count, so when the Protease strategy family gained
a page with no note it rewrote that guard from zero to one in the same commit,
and the check passed. Now a nonzero invariant prints `VIOLATED`, leaves the prose
alone and exits 1 under `--fix` as well, so the remedy has to be to the data.
A label in `INVARIANTS` that names no claim is an error, so a renamed claim
cannot drop out of the set unnoticed.

**A URL cannot leave the lock without somewhere to go.** The lock alone did
not guarantee that: `--write` accepted a removal, and the next `--check`
compared against the new baseline, so a rename passed every check once
someone had run `--write`. Search Console reported 13 such URLs as 404 on
2026-11-16, retired between September and November by author merges, two
venue corrections and the removal of software recorded as datasets, and
`--history` found three more. Now:

- `--write` refuses to drop a slug that is neither in `REDIRECTS` (or
  `ALIAS_URLS`) nor in `GONE`, and leaves the lock untouched. The pre-commit
  hook's automatic `--write` cannot drop one either.
- `GONE` lists the pages deliberately left as 404s, each with a reason:
  an entity that left the catalog with nothing carrying it now (TensorFlow,
  recorded as a dataset). A redirect to an unrelated page would only earn a
  "soft 404".
- A `REDIRECTS` value may name another kind as `kind/slug`: a Zenodo code
  release recorded as a dataset redirects to its method's page. The alias on
  the target page is then `../datasets/<old>.html`.
- `--history` replays the lock's git history and fails on any slug it ever
  held that is now neither live, redirected nor `GONE`. `check-slugs.yml`
  runs it with `fetch-depth: 0`, so a lock edited by hand, or by an older
  copy of the script, is still caught.

**A renamed URL redirects; it is never just dropped.** `REDIRECTS` in
`slugs.py` maps each retired slug to its successor, and `build_pages.py`
gives the successor page a Quarto `aliases:` entry, which writes a redirect
page at the old address. Add to it and never prune it. The first 21 came from
publisher markup: 24 titles carry the paper's own `<i>`, `<sub>` or JATS
`<italic>`, which slugged to `...-i-de-novo-i-...`, and two journal names
stored as `&amp;` had venue pages of their own. `slugify()` now strips tags
and entities, the two journal names were decoded into the real venues, and
the lock was rewritten with `--write`.

**A second name gets a URL too, from `ALIAS_URLS`, not from the aliases
column.** Casanovo Foundation was published in MCP as CasanovoTL, so
`pages/algorithms/casanovotl.html` redirects to its page, by the same Quarto
`aliases:` stub. The list is curated because `algorithm.aliases` also holds
descriptions ("18O labeling", "guanidination; sulfonation") and every entry is
a permanent URL. `slugs.py --check` fails if any `REDIRECTS` or `ALIAS_URLS`
entry names a live page, which its stub would overwrite, or points at a page
that does not exist. Search is separate: `postrender.py` appends every
algorithm's "Also known as" value to its search record, so all 28 aliases
(PandaNovo, PrimeNovo, CasanovoTL...) find their method from the navbar.

**The markup is kept in the data and rendered, not stripped.** It is the
paper's own typography, and the publication page's heading already showed it
in italics while every list escaped it into literal tags. `title_md()` in
`build_pages.py` and the `title_html` OJS cell in `index.qmd` escape
everything except `<i>`, `<b>`, `<sub>` and `<sup>` (JATS `<italic>` and
`<bold>` normalised to those), and drop any other tag; JSON-LD gets the
title as plain text.

A **new** URL is recorded automatically by the hook, right after `--check`
passes. That is safe precisely because the dangerous cases already failed by
then, and the alternative is worse: `--check` passes on additions, so the lock
quietly stopped being a complete inventory. Publication 352's page was live and
in the sitemap while absent from the lock, which means a later rename of it
would not have been caught at all.

The hook used to skip both guards entirely unless `denovo.db` was staged, which
had the same effect for a different reason: adding the `families` entity type
put 24 new URLs on the site from a commit that touched no data, and the hook
returned before `slugs.py` ran. The dump step is still conditional; the count
refresh and the URL guard are not.
