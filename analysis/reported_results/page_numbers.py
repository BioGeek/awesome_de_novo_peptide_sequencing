"""Every number the page 'What the comparison tables measure' prints, computed.

    python3 page_numbers.py                 # compute all, print them, write page_numbers.json
    python3 page_numbers.py --only n_flips  # one number
    python3 page_numbers.py --check         # recompute and compare with page_numbers.json

Each number is a function registered with @number(id, description, sources, made_by), reading
site_data.json, which build_site_data.py writes from denovo.db. build_pages.py turns
`{{n:<id>}}` in page.qmd into a link to the number's entry in the page's appendix, which prints
the function's code and, for a count of papers, the papers. Stdlib only.
"""
import inspect
import json
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
REG = {}
GH = "https://github.com/"
BLOB = GH + "BioGeek/awesome_de_novo_peptide_sequencing/blob/main/"

SOURCES = {
    "tables": ("denovo.sql: the verified comparison tables (paper_comparison and its child tables)",
               BLOB + "denovo.sql"),
    "catalog": ("denovo.sql: publication, publication_version, publication_author and publication_algorithm",
                BLOB + "denovo.sql"),
    "proteobench": ("ProteoBench de novo DDA-HCD submissions, mirrored in proteobench_submission and proteobench_metric",
                    GH + "Proteobench/Results_denovo_DDA_HCD"),
    "builder": ("build_site_data.py: MIN_SHARED, the threshold of the repeat test",
                BLOB + "analysis/reported_results/build_site_data.py"),
    "dnb": ("denovo_benchmarks results, mirrored in benchmark_tool and benchmark_result",
            GH + "bittremieuxlab/denovo_benchmarks"),
}
MADE = ["build_site_data.py"]


def number(id, desc, sources, made_by=MADE, fmt="{:,}"):
    def deco(f):
        REG[id] = dict(f=f, desc=desc, sources=list(sources), made_by=list(made_by), fmt=fmt)
        return f
    return deco


def site():
    return json.loads((HERE / "site_data.json").read_text(encoding="utf-8"))


def pct(a, b):
    return round(100 * a / b)


def by_class(origin=None, bases=None):
    return sum(c["n"] for c in site()["by_class"]
               if (origin is None or c["origin"] == origin) and (bases is None or c["basis"] in bases))


def measurement(model, metric, level, data_prefix):
    return next(m for m in site()["measurements"]
                if m["model"] == model and m["metric"] == metric and m["level"] == level
                and m["data"].startswith(data_prefix))


def h2h(model):
    return next(h for h in site()["h2h"] if h["model"] == model)


def paper_list(ids):
    """A count of papers: the appendix lists them."""
    return Papers(sorted(set(ids)))


class Papers(list):
    pass


# ---- the corpus -------------------------------------------------------------------------------

@number("n_tables", "Verified comparison tables with a catalogued dataset", ["tables"])
def _():
    return site()["n_tables"]


@number("n_papers", "Papers those tables come from", ["tables"])
def _():
    return site()["n_papers"]


@number("min_shared", "Fewest shared species on which two series are compared", ["builder"])
def _():
    return site()["min_shared"]


# ---- repeats ----------------------------------------------------------------------------------

@number("n_baseline_series", "Baseline series: one competing model's numbers in one table, for one metric, level and dataset version", ["tables"])
def _():
    return site()["n_baseline_series"]


@number("n_testable", "Baseline series with enough subsets to test for a repeat", ["tables"])
def _():
    return site()["n_testable"]


@number("n_repeat_series", "Testable baseline series that repeat a series an earlier, different work printed", ["tables", "catalog"])
def _():
    return site()["n_repeat_series"]


@number("pct_repeat_series", "Share of testable baseline series that repeat an earlier work", ["tables", "catalog"], fmt="{}%")
def _():
    d = site()
    return pct(d["n_repeat_series"], d["n_testable"])


@number("n_repeat_cells", "Numbers (cells) in those repeated series", ["tables", "catalog"])
def _():
    return site()["n_repeat_cells"]


@number("n_testable_cells", "Numbers (cells) in all testable baseline series", ["tables"])
def _():
    return site()["n_testable_cells"]


@number("pct_repeat_cells", "Share of the numbers in testable baseline series that repeat an earlier work", ["tables", "catalog"], fmt="{}%")
def _():
    d = site()
    return pct(d["n_repeat_cells"], d["n_testable_cells"])


@number("n_rep_shared_author", "Repeated series first printed by an earlier paper sharing an author", ["tables", "catalog"])
def _():
    return by_class("an earlier paper sharing an author")


@number("n_rep_other_authors", "Repeated series first printed by an earlier paper by other authors", ["tables", "catalog"])
def _():
    return by_class("an earlier paper by other authors")


@number("n_rep_own_paper", "Repeated series first printed by the model's own paper", ["tables", "catalog"])
def _():
    return by_class("the model's own paper")


@number("n_rep_quoted", "Repeated series the paper says it quoted", ["tables"])
def _():
    return by_class(bases={"quoted"})


@number("n_rep_unclear", "Repeated series whose paper does not say where the numbers come from", ["tables"])
def _():
    return by_class(bases={"unclear"})


@number("n_rep_ran", "Repeated series whose paper says it ran the model (released checkpoint or retrained)", ["tables"])
def _():
    return by_class(bases={"released", "retrained"})


@number("n_rep_retrained", "Repeated series whose paper says it retrained the model", ["tables"])
def _():
    return by_class(bases={"retrained"})


@number("n_source_papers", "Papers whose series later papers repeat", ["tables", "catalog"])
def _():
    return paper_list(s["paper"] for s in site()["top_sources"])


@number("n_top3_share", "Repeated series that go back to the three most repeated papers", ["tables", "catalog"])
def _():
    return sum(s["n"] for s in site()["top_sources"][:3])


# ---- one model, several numbers ---------------------------------------------------------------

@number("casa_aa_papers", "Papers printing an average amino-acid precision for Casanovo on the original nine-species benchmark", ["tables"])
def _():
    return measurement("Casanovo", "precision", "amino acid", "Nine-species benchmark, original")["n_papers"]


@number("casa_aa_distinct", "Distinct values among them", ["tables"])
def _():
    return measurement("Casanovo", "precision", "amino acid", "Nine-species benchmark, original")["n_distinct"]


@number("casa_aa_lo", "Lowest of them", ["tables"], fmt="{:.3f}")
def _():
    return measurement("Casanovo", "precision", "amino acid", "Nine-species benchmark, original")["lo"]


@number("casa_aa_hi", "Highest of them", ["tables"], fmt="{:.3f}")
def _():
    return measurement("Casanovo", "precision", "amino acid", "Nine-species benchmark, original")["hi"]


@number("deepnovo_aa_papers", "Papers printing DeepNovo's average amino-acid precision on the original nine-species benchmark", ["tables"])
def _():
    return measurement("DeepNovo", "precision", "amino acid", "Nine-species benchmark, original")["n_papers"]


@number("deepnovo_aa_distinct", "Distinct values among them", ["tables"])
def _():
    return measurement("DeepNovo", "precision", "amino acid", "Nine-species benchmark, original")["n_distinct"]


@number("deepnovo_aa_value", "That value", ["tables"], fmt="{:.3f}")
def _():
    return measurement("DeepNovo", "precision", "amino acid", "Nine-species benchmark, original")["lo"]


@number("n_single_measurement", "Model, dataset and metric combinations printed by three or more papers that hold a single distinct value", ["tables"])
def _():
    return sum(m["n_distinct"] == 1 for m in site()["measurements"])


@number("n_measurement_rows", "Model, dataset and metric combinations printed by three or more papers", ["tables"])
def _():
    return len(site()["measurements"])


# ---- rankings ---------------------------------------------------------------------------------

@number("n_pairs", "Pairs of models that two or more works compare on the same data, metric and level", ["tables", "catalog"])
def _():
    return len(site()["pairs"])


@number("n_pairs_one_measurement", "Of those, pairs where every work prints the same two numbers", ["tables", "catalog"])
def _():
    return sum(p["n_distinct"] == 1 for p in site()["pairs"])


@number("n_flips", "Pairs whose order differs between works", ["tables", "catalog"])
def _():
    return sum(p["flips"] for p in site()["pairs"])


# ---- against ProteoBench ----------------------------------------------------------------------

def _h(model, key):
    return h2h(model)[key]


@number("n_h2h", "Models with a peptide recall in the papers on the revised nine-species benchmark and a ProteoBench submission", ["tables", "proteobench"])
def _():
    return len(site()["h2h"])


@number("prime_rep", "Highest peptide recall the papers print for π-PrimeNovo on the revised nine-species benchmark", ["tables"], fmt="{:.3f}")
def _():
    return _h("π-PrimeNovo", "reported_max")


@number("contra_rep", "Highest peptide recall the papers print for ContraNovo on the revised nine-species benchmark", ["tables"], fmt="{:.3f}")
def _():
    return _h("ContraNovo", "reported_max")


@number("casa_rep", "Highest peptide recall the papers print for Casanovo on the revised nine-species benchmark", ["tables"], fmt="{:.3f}")
def _():
    return _h("Casanovo", "reported_max")


@number("prime_pb", "π-PrimeNovo's peptide recall in ProteoBench (mass match)", ["proteobench"], fmt="{:.3f}")
def _():
    return _h("π-PrimeNovo", "pb_recall")


@number("contra_pb", "ContraNovo's peptide recall in ProteoBench (mass match)", ["proteobench"], fmt="{:.3f}")
def _():
    return _h("ContraNovo", "pb_recall")


@number("casa_pb", "Casanovo's peptide recall in ProteoBench (mass match)", ["proteobench"], fmt="{:.3f}")
def _():
    return _h("Casanovo", "pb_recall")


@number("prime_pb_cov", "Share of ProteoBench's spectra π-PrimeNovo gives a prediction for", ["proteobench"], fmt="{:.0%}")
def _():
    return _h("π-PrimeNovo", "pb_coverage")


@number("prime_pb_prec", "π-PrimeNovo's peptide precision in ProteoBench (mass match), over the spectra it predicts", ["proteobench"], fmt="{:.3f}")
def _():
    return _h("π-PrimeNovo", "pb_precision")


@number("prime_own", "π-PrimeNovo's peptide recall on the revised nine-species benchmark in its own paper", ["tables"], fmt="{:.3f}")
def _():
    return next(v["value"] for v in h2h("π-PrimeNovo")["reported"] if v["self"])


# ---- output -----------------------------------------------------------------------------------

def paper_items(ids):
    papers = site()["papers"]
    out = []
    for pid in sorted(ids, key=lambda x: (papers[str(x)]["date"], x)):
        p = papers[str(pid)]
        label = f"{p['methods'] or 'paper ' + str(pid)} ({p['date'][:4]}): {p['title']}"
        out.append({"label": label, "href": f"../publications/{p['slug']}.html" if p["slug"] else None})
    return out


def compute(i):
    r = REG[i]
    v = r["f"]()
    items = None
    if isinstance(v, Papers):
        items = paper_items(v)
        v = len(v)
    v = round(v, 6) if isinstance(v, float) else v
    out = {"value": v, "text": r["fmt"].format(v), "desc": r["desc"], "made_by": r["made_by"],
           "code": textwrap.dedent(inspect.getsource(r["f"])),
           "sources": [{"key": k, "label": SOURCES[k][0], "url": SOURCES[k][1]} for k in r["sources"]]}
    if items is not None:
        out["items"] = items
        out["items_kind"] = "papers"
    return out


def render():
    return json.dumps({i: compute(i) for i in REG}, indent=1, ensure_ascii=False) + "\n"


def main():
    args = sys.argv[1:]
    if "--only" in args:
        i = args[args.index("--only") + 1]
        print(i, compute(i)["text"])
        return 0
    path = HERE / "page_numbers.json"
    text = render()
    if "--check" in args:
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            print(f"{path.name} is stale: run analysis/reported_results/run_all.sh")
            return 1
        return 0
    for i, v in json.loads(text).items():
        print(f"{i:24s} {v['text']:>10s}  {v['desc']}")
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
