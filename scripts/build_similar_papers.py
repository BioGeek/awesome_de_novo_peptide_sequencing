"""Find each publication's nearest neighbours by what its abstract says.

Embeds title + abstract of every publication with SPECTER2 (allenai/specter2_base
plus the `allenai/specter2` proximity adapter), a model trained on scientific
citation links, and records each paper's k most similar papers by cosine
similarity.

The model is deliberately NOT a project dependency: CI never runs this, so it
would install torch for nothing. Run it as

    uv run --with adapters --with torch python3 scripts/build_similar_papers.py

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
that, a well-versioned neighbour takes two of the k slots.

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
    "specter": ("sentence-transformers/allenai-specter", None),
}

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
    ap.add_argument("-k", type=int, default=8)
    ap.add_argument("--threads", type=int, default=min(8, os.cpu_count() or 1))
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--json", type=Path, help="write neighbours as JSON")
    ap.add_argument("--csv", type=Path, help="write neighbours as CSV")
    ap.add_argument("--embeddings", type=Path, help="also save the matrix (.npz) for analysis")
    ap.add_argument("--write", action="store_true", help="replace publication_similar in --db")
    args = ap.parse_args()

    import numpy as np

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
        cand = sorted(best.items(), key=lambda c: (-c[1], c[0]))[:args.k]  # ties by id
        result[pid] = {
            "title_only": title_only[pid],
            "other_versions": sorted(vlinked.get(pid, {pid}) - {pid}),
            "same_title": sorted(same - vlinked.get(pid, {pid})),
            "similar": [[r, sim] for r, sim in cand],
            "also": {str(r): sorted(groups[r] - {r}) for r, _ in cand if r in groups},
        }

    if args.json:
        payload = {"model": "+".join(x for x in MODELS[args.model] if x), "k": args.k,
                   "papers": {str(p): r for p, r in result.items()}}
        args.json.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n")
    if args.csv:
        with args.csv.open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["publication_id", "rank", "similar_id", "similarity", "title_only"])
            for pid, r in result.items():
                for rank, (sid, sim) in enumerate(r["similar"], 1):
                    w.writerow([pid, rank, sid, f"{sim:.3f}", int(r["title_only"])])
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
