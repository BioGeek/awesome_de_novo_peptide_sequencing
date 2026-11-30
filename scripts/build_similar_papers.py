"""Find each publication's nearest neighbours by what its abstract says.

Embeds title + abstract of every publication with SPECTER2 (allenai/specter2_base
plus the `allenai/specter2` proximity adapter), a model trained on scientific
citation links, and records each paper's most similar papers by cosine
similarity: every one above the model's threshold, at most 12, at least 3
(see MIN_SIM below).

torch is deliberately NOT a project dependency, so no other workflow installs
it. refresh-similar-papers.yml runs this on every push that changes denovo.db,
with CPU torch and a cached embedding file. By hand:

    uv run --with adapters --with torch python3 scripts/build_similar_papers.py --write

Embeddings are cached in .cache/embeddings/, keyed by a hash of the model name
and the exact text embedded, so a rerun embeds only new or edited papers.

A paper with no abstract is embedded from its title alone and flagged
`title_only`; the other version of a paper (a preprint and its version of
record, via publication_version) is never listed as its neighbour, since it is
the same work, and is reported separately as `other_versions`. A paper with an
identical title counts as the same work too (a postprint, a conference paper
and its journal version: publication_version holds only preprint links).

Neighbours are WORKS, not rows: when a preprint and its version of record are
both close, the list shows the work once, as its version of record, at the
higher of the two similarities, with the other version under `also`. Without
that, a well-versioned neighbour takes two of the slots.

Report-only by default: writes --json and --csv. --write replaces the
builder-owned table publication_similar in --db.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DB = REPO / "denovo.db"
CACHE = REPO / ".cache" / "embeddings"

MODELS = {
    # name: (base model, adapter or None)
    "specter2": ("allenai/specter2_base", "allenai/specter2"),
    # The August 2023 refresh: the base encoder pre-trained on a citation set
    # extended with more recent papers, with its own proximity adapter.
    "specter2_refresh": ("allenai/specter2_aug2023refresh_base", "allenai/specter2_aug2023refresh"),
    "specter": ("sentence-transformers/allenai-specter", None),
}

# HOW MANY NEIGHBOURS: every one at or above the model's threshold, at most
# --max-k, and never fewer than --min-k. A fixed k gave every paper eight
# whether it has two close relatives or forty. A threshold alone does not work
# either, because the catalog is unevenly dense: at a cosine of 0.93 the median
# paper has 18 neighbours, a tenth have over 130 (the deep-learning sequencers
# all sit close together) and 113 have none. So the cap trims the dense
# cluster and the floor keeps a section on the outliers, whose nearest paper
# is still citation-linked far more often than chance. Thresholds are per
# model because the cosine scales differ. How they were chosen: see
# MIN_SIM_NOTE below.
MIN_SIM = {"specter2": 0.93, "specter2_refresh": 0.933, "specter": None}
MIN_SIM_NOTE = """
Chosen on 2026-11-30 against the catalog's own citation graph: for the 873
papers with an intra-catalog citation link, each paper's top 20 neighbours
were cut into 20 equal-count similarity bins, and the threshold is the lower
edge of the first bin in which a neighbour cites or is cited by the paper 10%
of the time (two random papers: 1.35%). specter2: 0.929, recorded as 0.93.
With the cap and floor that lists 3 to 12 (median 12; 244 papers at the floor,
613 at the cap), and 17.5% of listed neighbours are citation-linked, against
16.8% for a fixed eight.

The same test chose the model. allenai/specter2_aug2023refresh (threshold
0.933) was no better: precision@8 0.163 against 0.168, a paired difference of
-0.004 (95% bootstrap interval -0.011 to +0.002), better on 133 papers and
worse on 149. Its card also recommends the original for general use.
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS publication_similar (
    publication_id INTEGER NOT NULL REFERENCES publication(id) ON DELETE CASCADE,
    similar_id     INTEGER NOT NULL REFERENCES publication(id) ON DELETE CASCADE,
    rank           INTEGER NOT NULL,   -- 1 = most similar
    similarity     REAL NOT NULL,      -- cosine, rounded to 3 places
    PRIMARY KEY (publication_id, rank),
    CHECK (publication_id <> similar_id)
);
"""


def load_papers(db: Path):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute("SELECT id, title, abstract, publication_type FROM publication "
                       "ORDER BY id").fetchall()
    links = con.execute("SELECT preprint_id, published_id FROM publication_version").fetchall()
    con.close()
    return rows, links


def work_groups(links):
    """Union-find over (a, b) same-work pairs: a chain of versions is one work."""
    parent: dict[int, int] = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in links:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    groups: dict[int, set[int]] = {}
    for x in list(parent):
        groups.setdefault(find(x), set()).add(x)
    return {x: g for g in groups.values() for x in g}


def text_of(title: str, abstract: str | None, sep: str) -> tuple[str, bool]:
    title = " ".join((title or "").split())
    abstract = " ".join((abstract or "").split())
    if not abstract:
        return title, True
    return f"{title}{sep}{abstract}", False


def key_of(model: str, text: str) -> str:
    return hashlib.sha256(f"{model}\0{text}".encode()).hexdigest()


def embed(model_name: str, texts: list[str], threads: int, batch: int):
    import numpy as np
    import torch
    from transformers import AutoTokenizer

    torch.set_num_threads(threads)
    torch.manual_seed(0)
    base, adapter = MODELS[model_name]
    tok = AutoTokenizer.from_pretrained(base)
    if adapter:
        from adapters import AutoAdapterModel
        model = AutoAdapterModel.from_pretrained(base)
        model.load_adapter(adapter, source="hf", load_as="proximity", set_active=True)
    else:
        from transformers import AutoModel
        model = AutoModel.from_pretrained(base)
    model.eval()
    out = []
    with torch.inference_mode():
        for i in range(0, len(texts), batch):
            enc = tok(texts[i:i + batch], padding=True, truncation=True,
                      max_length=512, return_tensors="pt", return_token_type_ids=False)
            hidden = model(**enc).last_hidden_state
            out.append(hidden[:, 0, :].float().numpy())  # CLS, as SPECTER is trained
            print(f"  embedded {min(i + batch, len(texts))}/{len(texts)}", file=sys.stderr)
    return np.concatenate(out) if out else np.zeros((0, 768), dtype="float32")


def sep_token(model_name: str) -> str:
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(MODELS[model_name][0]).sep_token


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", type=Path, default=DB)
    ap.add_argument("--model", choices=sorted(MODELS), default="specter2")
    ap.add_argument("--max-k", "-k", type=int, default=12, help="most neighbours a paper lists")
    ap.add_argument("--min-k", type=int, default=3, help="fewest, even below the threshold")
    ap.add_argument("--min-sim", type=float, help="similarity threshold (default: the model's MIN_SIM)")
    ap.add_argument("--threads", type=int, default=min(8, os.cpu_count() or 1))
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--json", type=Path, help="write neighbours as JSON")
    ap.add_argument("--csv", type=Path, help="write neighbours as CSV")
    ap.add_argument("--embeddings", type=Path, help="also save the matrix (.npz) for analysis")
    ap.add_argument("--write", action="store_true", help="replace publication_similar in --db")
    args = ap.parse_args()

    import numpy as np

    min_sim = args.min_sim if args.min_sim is not None else MIN_SIM.get(args.model)
    if min_sim is None:
        sys.exit(f"no threshold recorded for {args.model}: pass --min-sim")
    t0 = time.time()
    rows, links = load_papers(args.db)
    sep = sep_token(args.model)
    ids, texts, title_only, ptype, by_title = [], [], {}, {}, {}
    for pid, title, abstract, typ in rows:
        ptype[pid] = typ
        by_title.setdefault(re.sub(r"[^a-z0-9]", "", (title or "").lower()), []).append(pid)
        t, only = text_of(title, abstract, sep)
        ids.append(pid)
        texts.append(t)
        title_only[pid] = only

    CACHE.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE / f"{args.model}.npz"
    cache = dict(np.load(cache_file)) if cache_file.exists() else {}
    keys = [key_of(args.model, t) for t in texts]
    todo = sorted({k: t for k, t in zip(keys, texts) if k not in cache}.items())
    print(f"{len(ids)} publications, {sum(title_only.values())} title only, "
          f"{len(todo)} to embed ({len(ids) - len(todo)} cached)", file=sys.stderr)
    if todo:
        vecs = embed(args.model, [t for _, t in todo], args.threads, args.batch)
        for (k, _), v in zip(todo, vecs):
            cache[k] = v.astype("float32")
        live = set(keys)
        np.savez_compressed(cache_file, **{k: v for k, v in cache.items() if k in live})

    vlinked = work_groups(links)
    twins = [(g[0], q) for g in by_title.values() for q in g[1:]]
    groups = work_groups(list(links) + twins)

    def record_of(work):
        """The version to display: a version of record before a preprint."""
        late = {"preprint": 2, "postprint": 1}
        return min(work, key=lambda q: (late.get(ptype[q], 0), q))

    X = np.stack([cache[k] for k in keys]).astype("float64")
    X /= np.linalg.norm(X, axis=1, keepdims=True)
    S = X @ X.T
    if args.embeddings:
        np.savez_compressed(args.embeddings, ids=np.array(ids), X=X.astype("float32"))

    result = {}
    for i, pid in enumerate(ids):
        same = groups.get(pid, {pid})
        best: dict[int, float] = {}   # work representative -> best similarity
        for j, q in enumerate(ids):
            if q in same:
                continue
            r = record_of(groups.get(q, {q}))
            best[r] = max(best.get(r, -1.0), round(float(S[i, j]), 3))
        ranked = sorted(best.items(), key=lambda c: (-c[1], c[0]))  # ties by id
        cand = [c for c in ranked if c[1] >= min_sim][:args.max_k]
        if len(cand) < args.min_k:
            cand = ranked[:args.min_k]
        result[pid] = {
            "title_only": title_only[pid],
            "other_versions": sorted(vlinked.get(pid, {pid}) - {pid}),
            "same_title": sorted(same - vlinked.get(pid, {pid})),
            "similar": [[r, sim] for r, sim in cand],
            "also": {str(r): sorted(groups[r] - {r}) for r, _ in cand if r in groups},
        }

    if args.json:
        payload = {"model": "+".join(x for x in MODELS[args.model] if x), "min_sim": min_sim,
                   "max_k": args.max_k, "min_k": args.min_k,
                   "papers": {str(p): r for p, r in result.items()}}
        args.json.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n")
    if args.csv:
        with args.csv.open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["publication_id", "rank", "similar_id", "similarity", "title_only"])
            for pid, r in result.items():
                for rank, (sid, sim) in enumerate(r["similar"], 1):
                    w.writerow([pid, rank, sid, f"{sim:.3f}", int(r["title_only"])])
    new_rows = sorted((pid, sid, rank, sim) for pid, r in result.items()
                      for rank, (sid, sim) in enumerate(r["similar"], 1))
    if args.write:
        # WRITE NOTHING WHEN NOTHING CHANGED. Deleting and reinserting the same
        # rows still rewrites the file's pages, so denovo.db came out
        # byte-different with an identical dump, and commit-refreshed-db, which
        # compares files, committed it and triggered a publish for nothing:
        # the workflow's first run did exactly that (b03edef16).
        try:
            with sqlite3.connect(f"file:{args.db}?mode=ro", uri=True) as ro:
                old_rows = sorted(ro.execute(
                    "SELECT publication_id, similar_id, rank, similarity FROM publication_similar"))
        except sqlite3.OperationalError:
            old_rows = None
        if old_rows == new_rows:
            print("no list changed; publication_similar left as it is", file=sys.stderr)
            args.write = False
    if args.write:
        con = sqlite3.connect(args.db, autocommit=True)
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("BEGIN")
        try:
            # execute, not executescript: the latter would commit the open
            # transaction first, the bug review_comparisons.write_db had.
            con.execute(SCHEMA)
            con.execute("DELETE FROM publication_similar")
            con.executemany(
                "INSERT INTO publication_similar VALUES (?,?,?,?)",
                [(pid, sid, rank, sim) for pid, r in result.items()
                 for rank, (sid, sim) in enumerate(r["similar"], 1)])
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        finally:
            con.close()
    print(f"done in {time.time() - t0:.0f}s", file=sys.stderr)


if __name__ == "__main__":
    main()
