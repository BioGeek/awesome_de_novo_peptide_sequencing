"""Build site_data.json for the page 'What the comparison tables measure'.

    python3 analysis/reported_results/build_site_data.py           # write site_data.json
    python3 analysis/reported_results/build_site_data.py --check   # exit 1 if it is stale

Reads denovo.db only (read-only), stdlib only, no network, about a second. Every input is a
table the catalog already keeps: the verified comparison tables mined from the papers
(paper_comparison_measurement), the two public benchmarks (benchmark_*, proteobench_*), and the
publication and author rows that say which papers are one work or share an author.

Four questions, one per page section:

1. REPEATS. How many of a paper's baseline numbers repeat, digit for digit, numbers an earlier
   paper printed for the same model, data, metric and subset? A "series" is one model's numbers
   in one table for one metric, level and dataset version, keyed by subset (species). A series
   REPEATS an earlier one when every subset they share holds the same value at the coarser of the
   two printed precisions, on at least MIN_SHARED subsets. Below that the test is not run: two
   papers agreeing on one average can be chance, three species in a row cannot.
2. MEASUREMENTS. For one model on one dataset version and metric, how many papers print a number
   and how many distinct numbers are there?
3. RANKINGS. For two models that several papers compare on the same data and metric, does the
   order ever flip, and how many independent measurements stand behind the agreement?
4. AGAINST PROTEOBENCH. For the models that both the papers and ProteoBench score on the revised
   nine-species benchmark: the papers' peptide recall against ProteoBench's.

Two papers are ONE WORK, and never count as repeating each other, when publication_version links
them (a preprint and its proceedings) or when they present the same method (the same
self-reported algorithm, or failing that the same described one): RankNovo's OpenReview and arXiv
postings are two preprints of one paper and cannot both be linked to its proceedings.
"""
import collections
import json
import sqlite3
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
MIN_SHARED = 3
NINE = "Nine-species benchmark"


def connect():
    con = sqlite3.connect(f"file:{REPO / 'denovo.db'}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def slugs():
    out = collections.defaultdict(dict)
    for line in (REPO / "slugs.lock").read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and not line.startswith("#"):
            out[parts[0]][int(parts[1])] = parts[2]
    return out


def decimals(v):
    """Decimal places v was printed with, on the 0-1 scale (67.3% is stored as 0.673)."""
    for d in range(1, 5):
        if abs(round(v, d) - v) < 1e-9:
            return d
    return 5


def same(a, b):
    """Equal at the coarser of the two printed precisions: 0.67 and 0.673 agree, 0.673 and 0.674 do not."""
    d = min(decimals(a), decimals(b))
    return round(a, d) == round(b, d)


class Works:
    """Which papers are one work, which share an author, and which describe which method."""

    def __init__(self, con):
        self.ver = collections.defaultdict(set)
        for a, b in con.execute("SELECT preprint_id, published_id FROM publication_version"):
            self.ver[a].add(b)
            self.ver[b].add(a)
        self.desc = collections.defaultdict(set)
        for p, a in con.execute("SELECT publication_id, algorithm_id FROM publication_algorithm WHERE role = 'describes'"):
            self.desc[p].add(a)
        self.selfalg = collections.defaultdict(set)
        for p, a in con.execute("SELECT DISTINCT reported_by, algorithm_id FROM paper_comparison_measurement WHERE is_self = 1"):
            self.selfalg[p].add(a)
        self.auth = collections.defaultdict(set)
        for p, a in con.execute("SELECT publication_id, author_id FROM publication_author"):
            self.auth[p].add(a)

    def family(self, p):
        seen, todo = {p}, [p]
        while todo:
            for y in self.ver[todo.pop()] - seen:
                seen.add(y)
                todo.append(y)
        return seen

    def one_work(self, p, q):
        if p == q or self.family(p) & self.family(q):
            return True
        return bool((self.selfalg[p] or self.desc[p]) & (self.selfalg[q] or self.desc[q]))

    def origin(self, copier, source, algorithm_id):
        """Where a repeated series was first printed, as seen from the paper repeating it."""
        if algorithm_id in self.desc[source]:
            return "the model's own paper"
        if self.auth[copier] & self.auth[source]:
            return "an earlier paper sharing an author"
        return "an earlier paper by other authors"


def measurements(con):
    return con.execute("""
        SELECT m.result_id, m.comparison_id, m.review_id, m.reported_by, m.reported_on, m.table_label,
               m.algorithm_id, m.algorithm, m.variant, m.is_self, m.metric, m.level,
               m.dataset_id, m.dataset, m.dataset_version_id, m.dataset_version,
               COALESCE(m.subset, '(whole set)') AS subset, m.is_aggregate, m.value, m.basis
          FROM paper_comparison_measurement m
         WHERE m.kind = 'comparison' AND m.dataset_id IS NOT NULL
         ORDER BY m.result_id""").fetchall()


def target_of(r):
    return (r["algorithm_id"], r["metric"], r["level"], r["dataset_id"], r["dataset_version_id"])


def data_label(r):
    return f'{r["dataset"]}, {r["dataset_version"]}' if r["dataset_version"] else f'{r["dataset"]} (version not stated)'


def reprints_dropped(rows, works):
    """Drop a later version's copy of the same work's table.

    A preprint and its proceedings paper print the same table, and counting both would count one
    work's baseline twice, on both sides of every ratio. A series is a REPRINT when an earlier (or
    same-day) paper of the same work (see Works.one_work) holds a series for the same target that
    agrees on every subset they share; the earliest printing is kept. Series the later version
    changed (AdaNovo revised its own numbers between versions) are kept as their own.
    """
    series = collections.defaultdict(dict)
    head = {}
    for r in rows:
        k = (r["reported_by"], r["comparison_id"], r["variant"]) + target_of(r)
        series[k][r["subset"]] = r["value"]
        head.setdefault(k, r)
    by_target = collections.defaultdict(list)
    for k in series:
        by_target[k[3:]].append(k)
    drop = set()
    for k in series:
        r = head[k]
        for k2 in by_target[k[3:]]:
            r2 = head[k2]
            if r2["reported_by"] == r["reported_by"] or not works.one_work(r["reported_by"], r2["reported_by"]) or (r2["reported_on"], r2["reported_by"]) > (r["reported_on"], r["reported_by"]):
                continue
            shared = set(series[k]) & set(series[k2])
            if shared and all(same(series[k][s], series[k2][s]) for s in shared):
                drop.add((r["comparison_id"], r["variant"]) + target_of(r))
                break
    return [r for r in rows if (r["comparison_id"], r["variant"]) + target_of(r) not in drop]


def build():
    con = connect()
    works = Works(con)
    sl = slugs()
    everything = measurements(con)
    rows = reprints_dropped(everything, works)
    pubs = {r["id"]: dict(r) for r in con.execute(
        "SELECT id, title, publication_date, journal FROM publication")}

    def pub(pid):
        p = pubs[pid]
        name = ", ".join(sorted({a for (a,) in con.execute(
            "SELECT a.name FROM paper_comparison_measurement m JOIN algorithm a ON a.id = m.algorithm_id "
            "WHERE m.reported_by = ? AND m.is_self = 1", (pid,))})) or None
        return {"id": pid, "date": p["publication_date"], "title": p["title"], "methods": name,
                "slug": sl["publications"].get(pid)}

    # ---- 1. repeats ------------------------------------------------------------------------------
    series = collections.defaultdict(dict)
    head = {}
    for r in rows:
        k = (r["comparison_id"], r["variant"]) + target_of(r)
        series[k][r["subset"]] = r["value"]
        head.setdefault(k, r)
    by_target = collections.defaultdict(list)
    for k in series:
        by_target[k[2:]].append(k)

    def repeats(k, earlier_only=True):
        """The earliest series in another work that k repeats on >= MIN_SHARED subsets, or None."""
        r, best = head[k], None
        for k2 in by_target[k[2:]]:
            r2 = head[k2]
            if works.one_work(r["reported_by"], r2["reported_by"]):
                continue
            if earlier_only and not r2["reported_on"] < r["reported_on"]:
                continue
            shared = set(series[k]) & set(series[k2])
            if len(shared) < MIN_SHARED or not all(same(series[k][s], series[k2][s]) for s in shared):
                continue
            if best is None or (r2["reported_on"], r2["reported_by"]) < (head[best[0]]["reported_on"], head[best[0]]["reported_by"]):
                best = (k2, len(shared))
        return best

    baseline = [k for k in series if not head[k]["is_self"]]
    testable = [k for k in baseline if len(series[k]) >= MIN_SHARED]
    rep_rows, by_class = [], collections.Counter()
    for k in testable:
        hit = repeats(k)
        if not hit:
            continue
        r, r2 = head[k], head[hit[0]]
        cls = works.origin(r["reported_by"], r2["reported_by"], r["algorithm_id"])
        by_class[(cls, r["basis"])] += 1
        rep_rows.append({
            "paper": r["reported_by"], "table": r["table_label"], "review_id": r["review_id"],
            "model": r["algorithm"], "variant": r["variant"], "metric": r["metric"], "level": r["level"],
            "data": data_label(r), "n_values": len(series[k]), "n_shared": hit[1],
            "basis": r["basis"], "source": r2["reported_by"], "source_table": r2["table_label"],
            "origin": cls})
    rep_keys = {(x["review_id"], x["model"], x["variant"], x["metric"], x["level"]) for x in rep_rows}
    rep_cells = sum(len(series[k]) for k in testable
                    if (head[k]["review_id"], head[k]["algorithm"], head[k]["variant"], head[k]["metric"], head[k]["level"]) in rep_keys)
    rep_rows.sort(key=lambda x: (pubs[x["paper"]]["publication_date"], x["paper"], x["table"], x["model"], x["metric"], x["level"]))

    # Self-reported series that later papers repeat: a method's own numbers passed on as a baseline.
    # Not part of the counts above, which are about baselines; listed for the 'origin' table.
    origins = collections.Counter(x["source"] for x in rep_rows)

    # ---- 2. how many measurements stand behind one model's number -------------------------------
    agg = collections.defaultdict(list)
    for r in rows:
        if r["is_aggregate"]:
            agg[target_of(r)].append(r)
    meas = []
    for t, rs in agg.items():
        papers = sorted({r["reported_by"] for r in rs})
        if len(papers) < 3:
            continue
        vals = []
        for r in sorted(rs, key=lambda r: (r["reported_on"], r["reported_by"])):
            if not any(same(r["value"], v) for v in vals):
                vals.append(r["value"])
        meas.append({"model": rs[0]["algorithm"], "algorithm_id": t[0], "metric": t[1], "level": t[2],
                     "data": data_label(rs[0]), "n_papers": len(papers), "n_values": len(rs),
                     "n_distinct": len(vals), "lo": min(vals), "hi": max(vals),
                     "bases": sorted({r["basis"] for r in rs})})
    meas.sort(key=lambda m: (-m["n_papers"], m["model"], m["data"], m["metric"], m["level"]))

    # ---- 3. rankings ----------------------------------------------------------------------------
    table_vals = collections.defaultdict(dict)
    for r in rows:
        if r["is_aggregate"] and r["variant"] is None and r["subset"] in ("Average", "Mean", "(whole set)", "average"):
            table_vals[(r["comparison_id"], r["metric"], r["level"], r["dataset_id"], r["dataset_version_id"])][r["algorithm"]] = r
    pair_obs = collections.defaultdict(list)
    for (cid, m, lv, d, dv), byalg in table_vals.items():
        names = sorted(byalg)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                ra, rb = byalg[a], byalg[b]
                if same(ra["value"], rb["value"]):
                    continue
                pair_obs[(a, b, m, lv, d, dv)].append((ra, rb))
    pairs = []
    for key, obs in pair_obs.items():
        # one observation per work: a preprint and its proceedings print the same table
        per_work = []
        for ra, rb in sorted(obs, key=lambda o: (o[0]["reported_on"], o[0]["reported_by"])):
            if not any(works.one_work(ra["reported_by"], x[0]["reported_by"]) for x in per_work):
                per_work.append((ra, rb))
        if len(per_work) < 2:
            continue
        distinct = []
        for ra, rb in per_work:
            if not any(same(ra["value"], x[0]["value"]) and same(rb["value"], x[1]["value"]) for x in distinct):
                distinct.append((ra, rb))
        orders = {ra["value"] > rb["value"] for ra, rb in per_work}
        a, b, m, lv, d, dv = key
        pairs.append({"a": a, "b": b, "metric": m, "level": lv, "data": data_label(per_work[0][0]),
                      "n_papers": len(per_work), "n_distinct": len(distinct), "flips": len(orders) > 1,
                      "obs": [{"paper": ra["reported_by"], "a": ra["value"], "b": rb["value"],
                               "self": "a" if ra["is_self"] else ("b" if rb["is_self"] else None)}
                              for ra, rb in per_work]})
    pairs.sort(key=lambda p: (not p["flips"], -p["n_papers"], p["a"], p["b"], p["metric"], p["level"], p["data"]))

    # ---- 4. against ProteoBench ------------------------------------------------------------------
    pb = {}
    for r in con.execute("""
            SELECT s.algorithm_id, s.display_name, s.version, s.checkpoint, s.submitted, m.recall, m.auc, m.precision, m.coverage
              FROM proteobench_submission s JOIN proteobench_metric m ON m.submission_id = s.id
             WHERE m.level = 'peptide' AND m.match_type = 'mass' AND s.algorithm_id IS NOT NULL
             ORDER BY s.submitted"""):
        pb[r["algorithm_id"]] = dict(r)       # the latest submission per method
    dnb = {}
    for r in con.execute("""
            SELECT t.algorithm_id, t.version, r.ap_peptide FROM benchmark_result r
              JOIN benchmark_tool t ON t.tool = r.tool
             WHERE r.is_latest = 1 AND t.algorithm_id IS NOT NULL AND r.ap_peptide IS NOT NULL"""):
        dnb.setdefault(r["algorithm_id"], {"version": r["version"], "ap": []})["ap"].append(r["ap_peptide"])
    h2h = []
    for aid, p in pb.items():
        reported = [r for r in rows
                    if r["algorithm_id"] == aid and r["dataset"] == NINE and r["is_aggregate"]
                    and (r["dataset_version"] or "").startswith("revised")
                    and r["metric"] == "recall" and r["level"] == "peptide"]
        if not reported:
            continue
        seen, vals = set(), []
        for r in sorted(reported, key=lambda r: (r["reported_on"], r["reported_by"])):
            key = (round(r["value"], 3), r["is_self"], r["basis"], r["dataset_version"])
            if key in seen:
                continue
            seen.add(key)
            vals.append({"value": r["value"], "self": bool(r["is_self"]), "basis": r["basis"],
                         "version": r["dataset_version"], "first_paper": r["reported_by"],
                         "papers": sorted({x["reported_by"] for x in reported
                                           if same(x["value"], r["value"]) and x["is_self"] == r["is_self"]
                                           and x["basis"] == r["basis"]})})
        d = dnb.get(aid)
        h2h.append({"model": p["display_name"], "algorithm_id": aid,
                    "slug": sl["algorithms"].get(aid),
                    "reported": vals,
                    "reported_max": max(v["value"] for v in vals),
                    "pb_recall": p["recall"], "pb_auc": p["auc"], "pb_precision": p["precision"],
                    "pb_coverage": p["coverage"], "pb_checkpoint": p["checkpoint"], "pb_version": p["version"],
                    "pb_submitted": p["submitted"],
                    "dnb_median_ap": statistics.median(d["ap"]) if d else None,
                    "dnb_n": len(d["ap"]) if d else 0, "dnb_version": d["version"] if d else None})
    h2h.sort(key=lambda x: -x["reported_max"])

    papers_used = sorted({x["paper"] for x in rep_rows} | {x["source"] for x in rep_rows}
                         | {o["paper"] for p in pairs for o in p["obs"]}
                         | {v["first_paper"] for h in h2h for v in h["reported"]}
                         | {pid for h in h2h for v in h["reported"] for pid in v["papers"]})
    out = {
        "min_shared": MIN_SHARED,
        "n_tables": len({r["comparison_id"] for r in everything}),
        "n_papers": len({r["reported_by"] for r in everything}),
        "n_reprint_values": len(everything) - len(rows),
        "n_baseline_series": len(baseline),
        "n_testable": len(testable),
        "n_testable_cells": sum(len(series[k]) for k in testable),
        "n_repeat_series": len(rep_rows),
        "n_repeat_cells": rep_cells,
        "by_class": [{"origin": c, "basis": b, "n": n} for (c, b), n in sorted(by_class.items())],
        "repeats": rep_rows,
        "top_sources": [{"paper": p, "n": n} for p, n in origins.most_common()],
        "measurements": meas,
        "pairs": pairs,
        "h2h": h2h,
        "papers": {str(p): pub(p) for p in papers_used},
    }
    return json.dumps(out, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def main():
    text = build()
    path = HERE / "site_data.json"
    if "--check" in sys.argv[1:]:
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            print(f"{path.relative_to(REPO)} is stale: run python3 {Path(__file__).relative_to(REPO)}")
            return 1
        return 0
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")   # only on a change: the page's date follows the file
    d = json.loads(text)
    print(f"{d['n_tables']} tables from {d['n_papers']} papers; {d['n_testable']} of {d['n_baseline_series']} "
          f"baseline series testable; {d['n_repeat_series']} repeat an earlier work "
          f"({d['n_repeat_cells']} of {d['n_testable_cells']} cells); {len(d['pairs'])} pairs, "
          f"{sum(p['flips'] for p in d['pairs'])} flip; {len(d['h2h'])} models against ProteoBench")
    return 0


if __name__ == "__main__":
    sys.exit(main())
