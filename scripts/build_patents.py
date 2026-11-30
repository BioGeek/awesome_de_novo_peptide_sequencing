#!/usr/bin/env python3
"""Patents on *de novo* peptide sequencing: fetch, refresh and find more.

A patent is not a publication here. It has inventors rather than authors, an
assignee rather than an affiliation, a family of national filings rather than
a preprint and a version of record, and a citation list an examiner adds to.
Folding patents into `publication` would have counted them as papers in every
chart and on every author's page, which is the inflation CLAUDE.md warns about
for abstracts. So they have their own four tables, which this script creates
if they are missing, and a fifth it alone writes:

  patent            one row per patent FAMILY, keyed by Google Patents' family
                    id, represented by one publication (`number`): the granted
                    US patent where there is one, otherwise the filing a person
                    chose. Its other publications are in `members`.
  patent_inventor   the inventors in printed order, each with an `author_id`
                    only where the same person is demonstrably in the catalog
  patent_algorithm  the catalog method a patent claims, with the evidence
  patent_citation   what a patent cites that the catalog holds: another
                    catalogued patent family, or a catalogued paper matched
                    from its non-patent literature
  patent_cited_by   every patent family, anyone's, that cites a catalogued
                    one, with its assignee normalised to one organisation
                    name: who treats this field as prior art

WHICH patents belong is a judgement, made by hand like every inclusion here:
`add` inserts one, and the rest of its row is this script's to fill. The bar
is the catalog's own: the claims are about *de novo* sequencing of peptides or
proteins by mass spectrometry, or about something done with its result.
`REJECTED` records the near misses with the reason, so `search` does not
propose them again.

    uv run python scripts/build_patents.py add US11573239B2 --algorithm DeepNovo
    uv run python scripts/build_patents.py refresh             # every patent row
    uv run python scripts/build_patents.py refresh --ids 3,4
    uv run python scripts/build_patents.py search              # patent_candidates.csv
    uv run python scripts/build_patents.py search --fresh --summary s.md   # as CI runs it

`refresh` fills the bibliographic columns from the Google Patents page,
rebuilds the inventor rows and both citation sets. `search` is REPORT-ONLY,
like build_candidates.py: it runs the `SEARCHES` queries and walks the
citations of every catalogued patent in both directions, keeps the titles that
read as MS-based *de novo* sequencing, and writes patent_candidates.csv.

**An inventor is linked to an author on evidence, never on a name alone.**
"Ming Li" is several people. A name that matches exactly one author is linked
only if that author wrote a describing paper of a method the patent claims, or
is affiliated with the patent's assignee; `INVENTOR_AUTHOR` pins the rest.

**Literature citations are matched with build_citations.py's own matcher**
(`match_reference`, as a free-text citation), so a patent's prior art resolves
to a catalog paper by exactly the rules the paper citation graph uses: a DOI
the catalog does not hold is a different paper, a short title matches only
exactly, and a long one must appear as one span that starts a title.

Transport is curl, for the reason recorded under 'The local PDF library' in
docs/pdf-library.md. Google Patents answers a burst of requests with HTTP 503 and a
"Sorry..." page; that is never cached, and the script backs off and retries.
Pages and query results are cached in .cache/patents/.

`search` is the one subcommand CI runs, monthly, in
refresh-patent-candidates.yml: `--fresh` re-asks every query and refetches
every catalogued patent's page, since what changes is the result list and who
has cited us since; a candidate's own page is still read from the cache. A
run that Google throttled says so in its summary and leaves
`patent_candidates.incomplete` beside the CSV, so the workflow never closes an
issue on a search that did not finish. `add` and `refresh` stay local.

**Assignees are printed in the filing's language**, so one company arrives as
"PrognomIQ, Inc.", "Prognomiq Inc" and "プログノミック インコーポレイテッド".
`organisation()` folds legal suffixes and case, and `ASSIGNEE_EN` gives the
English name of every CJK assignee met so far; an unknown one is shown as
printed, which is visible, rather than guessed.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html as H
import json
import re
import sqlite3
import subprocess
import sys
import time
import unicodedata
import urllib.parse
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_citations import match_reference, normalize_title  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
DB = HERE / "denovo.db"
CACHE = HERE / ".cache" / "patents"
CANDIDATES = HERE / "patent_candidates.csv"
UA = "Mozilla/5.0"
PAGE_GAP_S = 5.0     # Google Patents answers a faster burst with 503
QUERY_GAP_S = 8.0

DDL = """
CREATE TABLE IF NOT EXISTS patent (
    id                INTEGER PRIMARY KEY,
    number            TEXT NOT NULL UNIQUE,  -- representative publication, as Google Patents prints it
    family_id         TEXT UNIQUE,           -- Google Patents' family id (DOCDB family)
    title             TEXT,
    abstract          TEXT,
    assignee          TEXT,                  -- original assignee(s), as printed, '; '-joined
    assignee_current  TEXT,
    affiliation_id    INTEGER REFERENCES affiliation(id),  -- curated: the assignee's catalog row
    priority_date     TEXT,
    filing_date       TEXT,
    publication_date  TEXT,                  -- of the representative publication
    granted           INTEGER,               -- 1 when the representative is a grant (kind B or C)
    status            TEXT,                  -- Google's: Active, Pending, Expired, Abandoned, Ceased ...
    members           TEXT,                  -- the family's other publications, space-separated
    cpc               TEXT,                  -- CPC codes, space-separated
    cited_by          INTEGER,               -- publications citing this one, any applicant
    cited_by_families INTEGER,               -- families citing this family, any applicant
    n_npl             INTEGER,               -- non-patent literature citations printed
    url               TEXT,
    fetched_on        TEXT,
    notes             TEXT                   -- curated: why it is in scope
);
CREATE TABLE IF NOT EXISTS patent_inventor (
    patent_id      INTEGER NOT NULL REFERENCES patent(id) ON DELETE CASCADE,
    inventor_order INTEGER NOT NULL,
    name           TEXT NOT NULL,            -- as printed
    author_id      INTEGER REFERENCES author(id),
    PRIMARY KEY (patent_id, inventor_order)
);
CREATE TABLE IF NOT EXISTS patent_algorithm (
    patent_id    INTEGER NOT NULL REFERENCES patent(id) ON DELETE CASCADE,
    algorithm_id INTEGER NOT NULL REFERENCES algorithm(id),
    role         TEXT NOT NULL DEFAULT 'describes' CHECK (role IN ('describes', 'uses')),
    evidence     TEXT NOT NULL,
    PRIMARY KEY (patent_id, algorithm_id)
);
CREATE TABLE IF NOT EXISTS patent_citation (
    citing_patent_id     INTEGER NOT NULL REFERENCES patent(id) ON DELETE CASCADE,
    cited_patent_id      INTEGER REFERENCES patent(id) ON DELETE CASCADE,
    cited_publication_id INTEGER REFERENCES publication(id) ON DELETE CASCADE,
    via                  TEXT NOT NULL CHECK (via IN ('patent', 'family', 'npl')),
    examiner             INTEGER NOT NULL DEFAULT 0,  -- the examiner, not the applicant, added it
    reference            TEXT,                        -- the cited number, or the citation as printed
    CHECK ((cited_patent_id IS NULL) <> (cited_publication_id IS NULL))
);
CREATE TABLE IF NOT EXISTS patent_cited_by (
    patent_id        INTEGER NOT NULL REFERENCES patent(id) ON DELETE CASCADE,  -- the catalogued patent
    citing_number    TEXT NOT NULL,          -- the citing publication, as Google lists it
    via              TEXT NOT NULL CHECK (via IN ('patent', 'family')),
    examiner         INTEGER NOT NULL DEFAULT 0,
    assignee         TEXT,                   -- as printed, in the filing's language
    organisation     TEXT,                   -- one name per organisation (organisation())
    sector           TEXT CHECK (sector IN ('company', 'academic', 'hospital')),
    citing_patent_id INTEGER REFERENCES patent(id) ON DELETE SET NULL,  -- when it is catalogued too
    self_citation    INTEGER NOT NULL DEFAULT 0,  -- the cited patent's own assignee citing it
    affiliation_id   INTEGER REFERENCES affiliation(id),  -- the citer's institution page, if it has one
    priority_date    TEXT,
    publication_date TEXT,
    title            TEXT,
    PRIMARY KEY (patent_id, citing_number)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_patent_citation
    ON patent_citation (citing_patent_id, IFNULL(cited_patent_id, 0), IFNULL(cited_publication_id, 0));
CREATE INDEX IF NOT EXISTS ix_patent_algorithm_algorithm ON patent_algorithm (algorithm_id);
CREATE INDEX IF NOT EXISTS ix_patent_inventor_author ON patent_inventor (author_id);
"""

# Queries for `search`, in Google Patents' own syntax. TI= is the title; a
# full-text "de novo" matches thousands of protein-design and genome-assembly
# patents that merely mention a sequencing step, so the queries lean on titles.
SEARCHES = {
    "title: de novo + sequencing": 'TI=("de novo" sequencing)',
    "title: de novo + peptide/protein, mass spec": 'TI=("de novo" AND (peptide OR polypeptide OR protein OR antibody)) AND (mass spectrometry OR spectra OR spectrum)',
    "title: peptide sequencing + mass spectra": 'TI=(peptide AND sequencing AND (mass OR spectra OR spectrum OR spectrometry))',
    "title: amino acid sequence + mass spectra": 'TI=("amino acid sequence" AND (mass OR spectra OR spectrum OR spectrometry))',
    "title: antibody sequencing + mass spec": 'TI=(antibody AND sequencing) AND "mass spectrometry" AND "de novo"',
    # The field's companies, whose patents need not say "de novo" in a title.
    # A dict passes Google's own parameters beside the query.
    "assignee: Rapid Novor": {"q": "peptide OR protein OR antibody", "assignee": "Rapid Novor"},
    "assignee: Bioinformatics Solutions": {"q": "peptide OR protein", "assignee": "Bioinformatics Solutions"},
    "assignee: InstaDeep": {"q": "peptide OR protein OR spectrum", "assignee": "InstaDeep"},
    "assignee: Abterra": {"q": "peptide OR protein OR antibody", "assignee": "Abterra"},
}

# A candidate title that reads as MS-based de novo sequencing of a peptide or
# protein. A proposer's filter, so it leans permissive; a person decides.
IN_SCOPE = re.compile(r"de[- ]?novo|sequenc|spectr|peptide identification", re.I)
ANALYTE = re.compile(r"peptide|polypeptide|protein|antibod|amino acid|immunoglobulin|proteom|epitope|neoantigen", re.I)
OFF_SCOPE = re.compile(r"\bdesign|assembl|nucleic|\bDNA\b|\bRNA\b|genom|nucleotide|synthes|transcript|nanopore"
                       r"|single[- ]molecule|lipogenesis|phage display|binding (?:domain|protein)|vaccin", re.I)

# Patents (any family member's number) looked at and left out, with why, so
# `search` does not propose them again. Same contract as REJECTED in
# build_repository_search.py.
REJECTED: dict[str, str] = {
    "US11862298B1": "Verily: predicts fragment-ion intensities from a sequence; neither claims nor description mention de novo sequencing",
    "US12362041B1": "Verily: predicts peptide retention time; never mentions de novo sequencing",
    "US12334189B2": "Tesorai: learned molecule identification against spectra; never mentions de novo sequencing",
    "US20260279487A1": "Tesorai, a continuation-in-part of US12334189B2 (own family 101296002): clusters spectrum "
                       "embeddings that differ between two samples and matches them to molecule embeddings; the "
                       "claims never say de novo, the description names it only as one optional fallback",
    "US12725680B2": "Florida International University (Saeed, Tariq; family 100903804, with US20260245663A1): "
                    "predicts a peptide's length, missed cleavages and modification status from its spectrum "
                    "'without any prior deduction or database search', with confidence estimates; no claim "
                    "sequences, and the description says de novo only in a citation of DeepNovo",
    # Screened by title from the first full search, 2026-10-27.
    "DE10112002A1": "a designed protein domain for purification, not sequencing",
    "WO2003098219A1": "an ELISA for peptide-MHC binding",
    "US20050048589A1": "lung-cancer gene products and antibodies",
    "US20130122022A1": "an antibody's variable-region sequence, not a sequencing method",
    "US9840544B2": "de novo protein design",
    "MX2014012651A": "antibodies for stroke, not a sequencing method",
    "HK1207565B": "antibodies for stroke, not a sequencing method",
    "US20230022977A1": "protecting an antibody conjugate's sequence from disclosure",
    "US11215621B2": "protein-protein interactions from crosslinking MS",
    "US20230357378A1": "an anti-FAM19A5 antibody's use",
    "HK40121247A": "an anti-FAM19A5 antibody's use",
    "JP2022541697A": "generating camelid antibodies from sequence libraries",
    "US20200303034A1": "accelerating a database search query",
    "EP3963590A1": "antibody sequence patterns from repertoire sequencing",
    "US11587645B2": "machine-learned protein sequence generation (design)",
    "US20200392578A1": "sequencing hybridoma antibody chains from nucleic acid",
    "JP2022543687A": "predicting fragmentation spectra, not sequencing from them",
    "WO2021172946A1": "predicting a peptide's spectral profile",
    "JP2023521706A": "a de novo designed ACE2 decoy protein",
    "CN113851188A": "predicting MS/MS spectra and retention times",
    "US20250104804A1": "generating disease-associated antibody sequences",
    "CN113936742B": "predicting peptide retention time",
    "CN114524863A": "a peptide for quantifying a vaccine protein",
    "CN115792048A": "quantifying casein by marker peptides",
    "TR2022016617A2": "de novo designed antimicrobial peptides",
    "CN116825200B": "predicting glycopeptide spectra",
    "WO2025038596A1": "de novo designed polypeptides",
    "US5538897A": "SEQUEST: database search, the field's best-known baseline and not de novo",
    "CN110349621B": "checking the reliability of database-search matches",
    "HK40105650A": "a member of US20240153587A1's family, already catalogued",

    # Screened by claims from issue #3, the monthly search of 2026-11-04.
    "CA2406356A1": "Rockefeller's Canadian filing of the ladder-sequencing invention catalogued as US6271037B1",
    "GB9907810D0": "Micromass's GB priority filing behind US6489608B1 and US6489121B1, both catalogued",
    "CA2302877A1": "York University's Canadian filing of the invention catalogued as US6799121B2",
    "HK40045541A": "Hong Kong filing of Regeneron's invention catalogued as US11047863B2",
    "AU4646893A": "thiobenzoylation: Edman-type stepwise degradation, each released residue identified by GC-MS",
    "US20110186725A1": "claims the conformational state of gas-phase ions (ion mobility, metastable atoms), not sequencing",
    "EP2798658A4": "SCIEX: claims counting the atoms in an ion from isotope forms; sequencing is only in the title",
    "US12655176B2": "generating a protein sequence from residue interaction graphs: protein design",
    "EP4165085A1": "Rapid Novor: CDRH3 peptide enrichment and anti-CDRH3 antibodies; sequencing is an optional later step",
    "CA3179958A1": "Rapid Novor: CDRH3 peptide enrichment and anti-CDRH3 antibodies; sequencing is an optional later step",
    "BR112023001045A2": "Genentech: cathepsin cleavage of antibodies for middle-down MS; the claims never sequence de novo",
    "KR20230148340A": "Regeneron: design-of-experiments tuning of ETD parameters for sequence coverage",
    "CN113362899B": "DIA pseudo-spectra matched against a protein database; never de novo",
    "WO2023102255A1": "peptide-encoded small-molecule library conjugates; 'de novo' is drug discovery",
    "CN120641751A": "a serum peptide enrichment protocol for peptidomics",
    "KR20250134076A": "a serum peptide enrichment protocol for peptidomics",
    "CA3277788A1": "a serum peptide enrichment protocol for peptidomics",
    "FR3159254A1": "short peptides identified by matching against a library of predetermined 2- to 6-mers; never says de novo",
}

# (patent number, inventor as printed) -> author id, or None to refuse a link
# the rules would otherwise make. For people the evidence rules cannot see.
INVENTOR_AUTHOR: dict[tuple[str, str], int | None] = {
    # The catalog's author 3203 (the 2011 peptidogenomics paper, from UCSF) is
    # the Verily inventor: the owner checked his profile, which runs from Verily
    # to Tesorai, where he is CTO. No claimed method or shared institution could
    # have said so.
    ("US12340874B1", "Peter Cimermancic"): 3203,
    # Inventors printed in Cyrillic, Hangul or Chinese, whom the name rules
    # cannot match: each is an author of the paper describing the method the
    # patent claims (PowerNovo, PowerNovo2, pNovo+, DiNovo), or, for Han Bin Oh,
    # of Sogang's paper on the bromine-signature sequencing the patents claim.
    # Tanaka and Iwamoto: Crossref puts both at Shimadzu's Koichi Tanaka Mass
    # Spectrometry Research Laboratory on their 2018 MALDI de novo paper.
    ("RU2858180C1", "Денис Витальевич Петровский"): 170,
    ("RU2858180C1", "Кирилл Сергеевич Никольский"): 171,
    ("RU2858180C1", "Людмила Ивановна Куликова"): 172,
    ("RU2858180C1", "Владимир Ремович Руднев"): 173,
    ("RU2858180C1", "Анна Леонидовна Кайшева"): 177,
    ("RU2843981C1", "Денис Витальевич Петровский"): 170,
    ("RU2843981C1", "Кирилл Сергеевич Никольский"): 171,
    ("RU2843981C1", "Людмила Ивановна Куликова"): 172,
    ("RU2843981C1", "Владимир Ремович Руднев"): 173,
    ("RU2843981C1", "Анна Леонидовна Кайшева"): 177,
    ("CN103852513B", "迟浩"): 40,
    ("CN103852513B", "陈海丰"): 299,
    ("CN103852513B", "孙瑞祥"): 290,
    ("CN103852513B", "董梦秋"): 298,
    ("CN103852513B", "贺思敏"): 258,
    ("WO2025156912A1", "徐平"): 50,
    ("WO2025156912A1", "康荔"): 39,
    ("WO2025156912A1", "李衍常"): 45,
    ("WO2025156912A1", "戴嘉兴"): 44,
    ("WO2025156912A1", "张瑶"): 43,
    ("KR101500488B1", "오한빈"): 2640,
    ("KR101658164B1", "오한빈"): 2640,
    ("KR101938579B1", "오한빈"): 2640,
    ("JP2007278712A", "Koichi Tanaka"): 1423,
    # PolyU: the two are the first and last authors of the 2023 review of de
    # novo algorithms; the evidence rule misses them because the university is
    # recorded as several department rows and the patent links only one.
    ("US12700478B2", "Cheuk Chi NG"): 495,
    ("US12700478B2", "Zhongping YAO"): 497,
    ("JP2007278712A", "Shinichi Iwamoto"): 1464,
}

# English names for assignees printed in Chinese, Japanese or Korean, and for
# Latin spellings that organisation() cannot fold on its own. Keyed by the
# string as Google prints it. Romanised where no official English name was
# found, rather than translated word by word.
ASSIGNEE_EN: dict[str, str] = {
    "湖南工商大学": "Hunan University of Technology and Business",
    "山东大学": "Shandong University",
    "武汉大学": "Wuhan University",
    "厦门大学": "Xiamen University",
    "南京医科大学": "Nanjing Medical University",
    "昆明理工大学": "Kunming University of Science and Technology",
    "北京邮电大学": "Beijing University of Posts and Telecommunications",
    "北京信息科技大学": "Beijing Information Science and Technology University",
    "北方工业大学": "North China University of Technology",
    "华南师范大学": "South China Normal University",
    "青岛科技大学": "Qingdao University of Science and Technology",
    "山东管理学院": "Shandong Management University",
    "南京鼓楼医院": "Nanjing Drum Tower Hospital",
    "中国科学院计算技术研究所": "Institute of Computing Technology",
    "中国科学院数学与系统科学研究院": "Academy of Mathematics and Systems Science, CAS",
    "上海计算机软件技术开发中心": "Shanghai Development Center of Computer Software Technology",
    "上海中科新生命生物科技有限公司": "Shanghai Applied Protein Technology",
    "上海易算生物科技有限公司": "Shanghai Yisuan Biotechnology",
    "深圳云天励飞技术有限公司": "Shenzhen Intellifusion Technologies",
    "深圳承启生物科技有限公司": "Shenzhen Chengqi Biotechnology",
    "深圳赛陆医疗科技有限公司": "Shenzhen Sailu Medical Technology",
    "芋头科技（杭州）有限公司": "Yutou Technology (Hangzhou)",
    "上海有个机器人有限公司": "Shanghai Yogo Robot",
    "北京医准智能科技有限公司": "Beijing Yizhun Medical AI",
    "杭州智科慧创科技有限公司": "Hangzhou Zhike Huichuang Technology",
    "徐州光引科技发展有限公司": "Xuzhou Guangyin Technology Development",
    "Oppo广东移动通信有限公司": "OPPO Guangdong Mobile Telecommunications",
    "Dh科技发展私人贸易有限公司": "DH Technologies Development",
    "富士フイルムビジネスイノベーション株式会社": "Fujifilm Business Innovation",
    "プログノミック インコーポレイテッド": "PrognomIQ",
    "イマティクス ユーエス，アイエヌシー．": "Immatics",
    "㈜베르티스": "Bertis",
    "한양대학교 산학협력단": "Hanyang University",
    "사회복지법인 삼성생명공익재단": "Samsung Medical Center (Samsung Life Public Welfare Foundation)",
    "エヌイーシー ラボラトリーズ アメリカ インク": "NEC Laboratories America",
    "ダイキン工業株式会社": "Daikin Industries",
    "中外製薬株式会社": "Chugai Pharmaceutical",
    "北京航空航天大学": "Beihang University",
    "天津国科医工科技发展有限公司": "Tianjin Guoke Medical Technology Development",
    "陕西师范大学": "Shaanxi Normal University",
    "贵州大学": "Guizhou University",
    "安徽大学": "Anhui University",
    "重庆邮电大学": "Chongqing University of Posts and Telecommunications",
    "浙江大学杭州国际科创中心": "Zhejiang University Hangzhou Global Innovation Center",
    "普瑞基准生物医药(苏州)有限公司": "Prophet Genomics (Suzhou)",
    "天津智谱仪器有限公司": "Tianjin Zhipu Instrument",
    "珠海高凌信息科技股份有限公司": "Zhuhai Comleader Information Technology",
    "苏州元脑智能科技有限公司": "Suzhou Yuannao Intelligent Technology",
    "宏碁股份有限公司": "Acer",
    "제넨테크, 인크.": "Genentech",
    "日本電気株式会社": "NEC",
    "メルク エンド カムパニー インコーポレーテッド": "Merck & Co.",
    "株式会社メディカル・プロテオスコープ": "Medical ProteoScope",
    "株式会社島津製作所": "Shimadzu",
    "Общество С Ограниченной Ответственностью \"Интерлаб\"": "Interlab",
    "한국과학기술원": "Korea Advanced Institute of Science and Technology",
    "Univerzita Palackého v Olomouci": "Palacký University Olomouc",
    "서강대학교산학협력단": "Sogang University",
    'Федеральное государственное бюджетное научное учреждение "Научно-исследовательский институт биомедицинской химии имени В.Н. Ореховича" (ИБМХ)': 'Institute of Biomedical Chemistry',
    "Федеральное государственное бюджетное учреждение науки Институт аналитического приборостроения Российской академии наук (ИАП РАН)": "Institute for Analytical Instrumentation",
    "Федеральное государственное бюджетное учреждение науки институт биоорганической химии им. академиков М.М. Шемякина и Ю.А. Овчинникова Российской академии наук (ИБХ РАН)": "Shemyakin-Ovchinnikov Institute of Bioorganic Chemistry",
    # One organisation filing under several entities.
    "BASF Agricultural Solutions US LLC": "BASF",
    "Oxford Glycosciences (UK) Ltd": "Oxford GlycoSciences",
    "Basf Corporation": "BASF",
    "Immatics Biotechnologies Gmbh": "Immatics",
}
# Wrappers around a name that say who holds the patent for it, not who it is.
HOLDER = re.compile(r"^(?:the\s+)?(?:regents\s+of|governing\s+council\s+of|trustees\s+of)\s+(?:the\s+)?"
                    r"|\s+board\s+of\s+(?:trustees|regents)$|^the\s+", re.I)
# A sector by keyword, on the English name. "Foundation" and "Institute" count
# as academic: in these citations they are research bodies, not companies.
ACADEMIC = re.compile(r"universit|college|institut|academy|school|foundation|council|大学|学院|研究所|研究院|대학교|"
                      r"research cent|government|\bnational\b|ministry|\bETH\b|CNRS|INSERM", re.I)
HOSPITAL = re.compile(r"hospital|medical cent|clinic|health system|医院|병원", re.I)
# Only at the END of a name, repeatedly ("Co., Ltd."): a suffix word in the
# middle is part of the name.
LEGAL = re.compile(r"(?:[,\s]+\b(?:inc|incorporated|llc|ltd|limited|co|corp|corporation|gmbh|ag|sa|"
                   r"sas|plc|bv|nv|ab|as|kk|pte|pty|company)\b\.?)+\s*$", re.I)


# ── transport ────────────────────────────────────────────────────────────────

def curl(url: str) -> tuple[int, str]:
    r = subprocess.run(["curl", "-s", "-L", "-A", UA, "-w", "\n%{http_code}", url],
                       capture_output=True, text=True)
    body, _, code = r.stdout.rpartition("\n")
    return int(code or 0), body


def polite_get(url: str, gap: float) -> str | None:
    """GET with backoff on Google's 503 'Sorry' page; None if it never clears.

    Two limits, both learned on a GitHub runner, which got eight queries through
    and was then refused everything: once one request has been refused after
    every retry, nothing more is asked this run (the block outlasts any backoff
    a job can afford, and each further try cost six minutes), and a run may set
    a BUDGET of real requests, spent in the order search() asks."""
    global BLOCKED, SPENT
    if BLOCKED or (BUDGET is not None and SPENT >= BUDGET):
        return None
    SPENT += 1
    for wait in BACKOFF:
        if wait:
            print(f"    throttled; waiting {wait}s", flush=True)
            time.sleep(wait)
        code, body = curl(url)
        time.sleep(gap)
        if code == 200 and "<title>Sorry...</title>" not in body[:2000]:
            return body
        if code == 404:
            return None
    print(f"    gave up on {url}; asking nothing more this run", file=sys.stderr)
    global FAILED
    FAILED += 1
    BLOCKED = True
    return None


FAILED = 0          # requests that never cleared the throttle, this run
BLOCKED = False     # set by the first of them: nothing more is asked
BUDGET: int | None = None   # real requests this run may make; None is no limit
SPENT = 0
BACKOFF = (0, 60, 300, 900)


def page(number: str, force: bool = False) -> str | None:
    """A Google Patents page, from the cache unless `force`. A forced fetch
    that fails falls back to the cached copy, so a throttled run degrades to
    last month's answer rather than to none."""
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"{number}.html"
    if p.exists() and not force:
        return p.read_text(encoding="utf-8", errors="replace")
    body = polite_get(f"https://patents.google.com/patent/{number}/en", PAGE_GAP_S)
    if body:
        p.write_text(body, encoding="utf-8")
    elif p.exists():
        return p.read_text(encoding="utf-8", errors="replace")
    return body


QUERY_FAILED = 0    # queries with no answer, fresh or cached: the search is incomplete


def query(q: str | dict, page_no: int = 0, num: int = 100, fresh: bool = False) -> dict | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    params = dict(q) if isinstance(q, dict) else {"q": q}
    inner = urllib.parse.urlencode({**params, "num": num, "page": page_no})
    key = hashlib.sha1(inner.encode()).hexdigest()[:16]
    p = CACHE / f"query-{key}.json"
    if p.exists() and not fresh:
        return json.loads(p.read_text())
    body = polite_get("https://patents.google.com/xhr/query?url="
                      + urllib.parse.quote(inner, safe="") + "&exp=", QUERY_GAP_S)
    if not body:
        global QUERY_FAILED
        QUERY_FAILED += 1
        # A refused fresh query still has last month's answer to fall back on.
        return json.loads(p.read_text()) if p.exists() else None
    try:
        res = json.loads(body)["results"]
    except (ValueError, KeyError):
        print(f"    query refused: {q!r}: {body[:120]}", file=sys.stderr)
        return None
    p.write_text(json.dumps(res))
    return res


# ── parsing a Google Patents page ───────────────────────────────────────────

def _text(s: str) -> str:
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _rows(doc: str, prop: str) -> list[dict]:
    out = []
    for m in re.finditer(rf'<tr itemprop="{prop}" itemscope repeat>(.*?)</tr>', doc, re.S):
        r = m.group(1)

        def g(k: str) -> str:
            hit = re.search(rf'itemprop="{k}"[^>]*>(.*?)</(?:span|td)>', r, re.S)
            return _text(hit.group(1)) if hit else ""
        out.append({"number": g("publicationNumber"), "priority": g("priorityDate"),
                    "published": g("publicationDate"), "assignee": g("assigneeOriginal"),
                    "title": g("title"), "examiner": 'itemprop="examinerCited"' in r})
    return out


def parse(doc: str) -> dict:
    meta = lambda n: [H.unescape(x) for x in re.findall(rf'<meta name="{n}" content="([^"]*)"', doc)]
    dd = lambda p: [_text(x) for x in re.findall(rf'<dd itemprop="{p}"[^>]*>(.*?)</dd>', doc, re.S)]

    def first(prop: str) -> str:
        hit = re.search(rf'itemprop="{prop}"[^>]*>([^<]*)<', doc)
        return hit.group(1).strip() if hit else ""
    ab = re.search(r'<section itemprop="abstract".*?</section>', doc, re.S)
    fam = re.search(r"<h2>ID=(\d+)</h2>", doc)
    status = re.search(r'itemprop="legalStatusIfi"[^>]*>(.*?)</', doc, re.S)
    number = (re.search(r'<dd itemprop="publicationNumber">([^<]+)<', doc) or [None, ""])[1]
    return {
        "number": number.strip(),
        "title": (meta("DC.title") or [""])[0].strip(),
        "abstract": re.sub(r"^Abstract\s+", "", _text(ab.group(0))) if ab else "",
        "inventors": dd("inventor"),
        "assignee": dd("assigneeOriginal"),
        "assignee_current": dd("assigneeCurrent"),
        # A filing that claims no earlier one (the Russian RU…C1 patents)
        # prints an empty priorityDate; its own filing date is its priority.
        "priority_date": first("priorityDate") or first("filingDate"),
        "filing_date": first("filingDate"),
        "publication_date": first("publicationDate"),
        # Some pages (Russian RU…C1 patents) print no family id. Without a
        # fallback every such patent shares the family "", and add() took the
        # second for a member of the first.
        "family_id": fam.group(1) if fam else number.strip(),
        "status": _text(status.group(1)) if status else "",
        "members": sorted({_text(x) for x in re.findall(
            r'<tr itemprop="docdbFamily".*?itemprop="publicationNumber">([^<]*)<', doc, re.S)}),
        "cites": _rows(doc, "backwardReferencesOrig"),
        "cites_family": _rows(doc, "backwardReferencesFamily"),
        "cited_by": _rows(doc, "forwardReferencesOrig"),
        "cited_by_family": _rows(doc, "forwardReferencesFamily"),
        # (citation as printed, added by the examiner)
        "npl": [(_text(t), 'itemprop="examinerCited"' in rest) for t, rest in re.findall(
            r'<tr itemprop="detailedNonPatentLiterature"[^>]*>.*?<span itemprop="title">(.*?)</span>(.*?)</tr>',
            doc, re.S)],
        "cpc": sorted({c for c in re.findall(r'<span itemprop="Code">([A-Z]\d\d[A-Z]\d+/\d+)</span>', doc)}),
    }


# ── names ───────────────────────────────────────────────────────────────────

def name_key(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z ]", " ", s.lower()).split())


def name_keys(name: str) -> set[str]:
    """A name and the same name with its middle initials dropped."""
    k = name_key(name)
    parts = k.split()
    out = {k}
    if len(parts) > 2:
        out.add(" ".join(p for p in parts if len(p) > 1))
    return out


def org_base(assignee: str) -> str:
    """An assignee's name with its legal suffix, holder wrapper and language
    folded away. Pure: organisation() adds the spelling choice on top."""
    name = (assignee or "").split(";")[0].strip()
    name = ASSIGNEE_EN.get(name, name)
    # "Merck & Co." is a name, not a name plus a suffix: shield it from LEGAL.
    shielded = re.sub(r"&\s*Co\b\.?", "& Co\x00", name)
    base = re.sub(r"\s+", " ", LEGAL.sub("", shielded)).strip(" ,.")
    base = HOLDER.sub("", base).strip(" ,.").replace("\x00", ".")
    # Google capitalises every word ("University Of Toronto"); the small ones
    # go back to lower case, but never the first word.
    return re.sub(r"(?<=\s)(Of|And|The|For|Et|De|In)(?=\s)", lambda m: m.group(1).lower(), base)


def organisation(assignee: str) -> tuple[str, str]:
    """(one display name per organisation, sector) for an assignee as printed."""
    base = org_base(assignee)
    # One spelling per organisation: "PrognomIQ, Inc." and "Prognomiq Inc"
    # differ only in case once the suffix goes. The spelling kept is the one
    # with the most capitals that is not ALL capitals, so the company's own
    # "PrognomIQ" wins and a register's "BIOINFORMATICS SOLUTIONS" loses.
    key = base.casefold()
    rank = lambda v: (not v.isupper(), sum(ch.isupper() for ch in v))
    if key not in ORG_CASE or rank(base) > rank(ORG_CASE[key]):
        ORG_CASE[key] = base
    base = ORG_CASE[key]
    sector = "hospital" if HOSPITAL.search(base) else "academic" if ACADEMIC.search(base) else "company"
    return base, sector


ORG_CASE: dict[str, str] = {}


# ── the database ────────────────────────────────────────────────────────────

def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(DDL)
    # Columns added after a table first shipped: CREATE TABLE IF NOT EXISTS
    # leaves an existing table as it was.
    have = {r[1] for r in con.execute("PRAGMA table_info(patent_cited_by)")}
    if "affiliation_id" not in have:
        con.execute("ALTER TABLE patent_cited_by ADD COLUMN affiliation_id INTEGER REFERENCES affiliation(id)")
    return con


def institution_index(con) -> dict[str, set[int]]:
    """Folded institution name -> the ids of the institutions carrying it."""
    idx: dict[str, set[int]] = {}
    for i, n in con.execute("SELECT MIN(id), name FROM affiliation GROUP BY name"):
        idx.setdefault(org_base(n).casefold(), set()).add(i)
    return idx


def family_index(con) -> dict[str, int]:
    """Every publication number of every catalogued family -> its patent id."""
    idx = {}
    for pid, number, members in con.execute("SELECT id, number, members FROM patent"):
        for n in [number, *(members or "").split()]:
            idx[n] = pid
    return idx


def add(con, number: str, algorithms: list[str], affiliation: int | None, note: str | None) -> int:
    doc = page(number)
    if not doc:
        sys.exit(f"could not fetch {number}")
    d = parse(doc)
    hit = con.execute("SELECT id, number FROM patent WHERE family_id = ?", (d["family_id"],)).fetchone()
    if hit:
        sys.exit(f"{number} is in family {d['family_id']}, already catalogued as {hit[1]} (patent {hit[0]})")
    cur = con.execute("INSERT INTO patent (number, family_id, affiliation_id, notes) VALUES (?, ?, ?, ?)",
                      (number, d["family_id"], affiliation, note))
    pid = cur.lastrowid
    for spec in algorithms:
        name, _, role = spec.partition(":")
        aid = con.execute("SELECT id FROM algorithm WHERE name = ?", (name,)).fetchone()
        if not aid:
            sys.exit(f"no algorithm called {name!r}")
        con.execute("INSERT INTO patent_algorithm (patent_id, algorithm_id, role, evidence) VALUES (?, ?, ?, ?)",
                    (pid, aid[0], role or "describes", "added by hand; see the patent's notes"))
    return pid


def refresh(con, ids: list[int] | None, force: bool) -> None:
    rows = con.execute("SELECT id, number FROM patent ORDER BY id").fetchall()
    if ids:
        rows = [r for r in rows if r[0] in ids]
    pubs = con.execute("SELECT id, title, doi, publication_date FROM publication").fetchall()
    by_doi = {(d or "").lower(): i for i, _, d, _ in pubs if d}
    by_title = {normalize_title(t): i for i, t, _, _ in pubs if t}
    title_year = {normalize_title(t): int(d[:4]) for _, t, _, d in pubs if t and d}
    titles = list(by_title)
    pub_date = {i: d for i, _, _, d in pubs}
    authors: dict[str, list[int]] = {}
    for aid, name in con.execute("SELECT id, name FROM author"):
        for k in name_keys(name):
            authors.setdefault(k, []).append(aid)
    today = date.today().isoformat()
    institutions = institution_index(con)
    parsed: dict[int, dict] = {}

    for pid, number in rows:
        doc = page(number, force=force)
        if not doc:
            print(f"  {number}: no page, left as it was")
            continue
        d = parse(doc)
        parsed[pid] = d
        granted = 1 if re.search(r"[BC]\d?$", number) else 0
        members = [m for m in d["members"] if m != number]
        con.execute("""UPDATE patent SET family_id = ?, title = ?, abstract = ?, assignee = ?,
                       assignee_current = ?, priority_date = ?, filing_date = ?, publication_date = ?,
                       granted = ?, status = ?, members = ?, cpc = ?, cited_by = ?, cited_by_families = ?,
                       n_npl = ?, url = ?, fetched_on = ? WHERE id = ?""",
                    (d["family_id"], d["title"], d["abstract"], "; ".join(d["assignee"]),
                     "; ".join(d["assignee_current"]), d["priority_date"], d["filing_date"],
                     d["publication_date"], granted, d["status"], " ".join(members), " ".join(d["cpc"]),
                     len(d["cited_by"]), len(d["cited_by_family"]), len(d["npl"]),
                     f"https://patents.google.com/patent/{number}/en", today, pid))
        # The assignee's institution page, when exactly one institution has the
        # assignee's name once both are folded the same way. A curated link is
        # never replaced, and two candidates link nothing.
        if con.execute("SELECT affiliation_id FROM patent WHERE id = ?", (pid,)).fetchone()[0] is None:
            hits = institutions.get(org_base("; ".join(d["assignee"])).casefold(), set())
            if len(hits) == 1:
                con.execute("UPDATE patent SET affiliation_id = ? WHERE id = ?", (next(iter(hits)), pid))

        # Inventors: who among them is demonstrably a catalog author.
        describers = {a for (a,) in con.execute(
            """SELECT DISTINCT pa.author_id FROM patent_algorithm x
                 JOIN publication_algorithm pl ON pl.algorithm_id = x.algorithm_id AND pl.role = 'describes'
                 JOIN publication_author pa ON pa.publication_id = pl.publication_id
                WHERE x.patent_id = ?""", (pid,))}
        at_assignee = {a for (a,) in con.execute(
            """SELECT aa.author_id FROM patent p JOIN author_affiliation aa ON aa.affiliation_id = p.affiliation_id
                WHERE p.id = ?""", (pid,))}
        con.execute("DELETE FROM patent_inventor WHERE patent_id = ?", (pid,))
        for i, name in enumerate(d["inventors"], 1):
            if (number, name) in INVENTOR_AUTHOR:
                aid = INVENTOR_AUTHOR[(number, name)]
            else:
                cands = {a for k in name_keys(name) for a in authors.get(k, [])}
                ok = cands & (describers | at_assignee)
                aid = next(iter(ok)) if len(ok) == 1 else None
                if cands and aid is None:
                    print(f"  {number}: inventor {name!r} shares a name with author(s) "
                          f"{sorted(cands)}, no evidence; not linked")
            con.execute("INSERT INTO patent_inventor (patent_id, inventor_order, name, author_id) VALUES (?, ?, ?, ?)",
                        (pid, i, name, aid))

        # Literature this patent cites that the catalog holds.
        con.execute("DELETE FROM patent_citation WHERE citing_patent_id = ? AND via = 'npl'", (pid,))
        limit = (d["publication_date"] or today)
        for ref, examiner in d["npl"]:
            doi = re.search(r"\b10\.\d{4,9}/[^\s,;]+", ref)
            doi = doi.group(0).rstrip(".)").lower() if doi else ""
            years = re.findall(r"\b(?:19|20)\d\d\b", ref)
            cited = match_reference(doi, ref, True, by_doi, by_title, titles, [], [], 0,
                                    int(years[-1]) if years else None, title_year)
            if cited and (pub_date.get(cited) or "") <= limit:
                con.execute("""INSERT OR IGNORE INTO patent_citation
                               (citing_patent_id, cited_publication_id, via, examiner, reference)
                               VALUES (?, ?, 'npl', ?, ?)""", (pid, cited, int(examiner), ref[:500]))

    # Patent-to-patent edges need every family's members first.
    fam = family_index(con)
    for pid, d in parsed.items():
        con.execute("DELETE FROM patent_citation WHERE citing_patent_id = ? AND via IN ('patent', 'family')", (pid,))
        for via, refs in (("patent", d["cites"]), ("family", d["cites_family"])):
            for r in refs:
                tgt = fam.get(r["number"])
                if tgt and tgt != pid:
                    con.execute("""INSERT OR IGNORE INTO patent_citation
                                   (citing_patent_id, cited_patent_id, via, examiner, reference)
                                   VALUES (?, ?, ?, ?, ?)""", (pid, tgt, via, int(r["examiner"]), r["number"]))

        # Everyone who cites this family. Google lists citing FAMILIES once each
        # under "Families citing this family" and citing publications under
        # "Cited by"; a family's direct citer usually reappears among the
        # families under another member's number, so the family list is used
        # whenever it exists and the direct list only when it is empty
        # (an application with no grant yet has only the direct list).
        con.execute("DELETE FROM patent_cited_by WHERE patent_id = ?", (pid,))
        via, rows_ = ("family", d["cited_by_family"]) if d["cited_by_family"] else ("patent", d["cited_by"])
        for r in rows_:
            org, sector = organisation(r["assignee"])
            con.execute("""INSERT OR IGNORE INTO patent_cited_by
                           (patent_id, citing_number, via, examiner, assignee, organisation, sector,
                            citing_patent_id, priority_date, publication_date, title)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (pid, r["number"], via, int(r["examiner"]), r["assignee"], org or None,
                         sector if org else None, fam.get(r["number"]), r["priority"] or None,
                         r["published"] or None, r["title"] or None))
    # Names are settled over the whole table, not row by row, so every row of
    # one organisation gets the spelling chosen from all of its variants.
    rows = con.execute("""SELECT c.rowid, c.assignee, p.assignee FROM patent_cited_by c
                            JOIN patent p ON p.id = c.patent_id""").fetchall()
    for _rid, a, own in rows:
        organisation(a), organisation(own)
    for rid, a, own in rows:
        org, sector = organisation(a)
        # The same one-match rule as the assignee link: Genentech is two
        # institutions here ("Genentech", "Genentech, Inc."), so it links neither.
        hits = institutions.get(org_base(a).casefold(), set())
        con.execute("""UPDATE patent_cited_by SET organisation = ?, sector = ?, self_citation = ?,
                              affiliation_id = ? WHERE rowid = ?""",
                    (org or None, sector if org else None,
                     int(bool(org) and org == organisation(own)[0]),
                     next(iter(hits)) if len(hits) == 1 else None, rid))
    con.commit()
    n_pub, n_pat = con.execute("""SELECT COUNT(cited_publication_id), COUNT(cited_patent_id)
                                  FROM patent_citation""").fetchone()
    print(f"refreshed {len(parsed)} patent(s); {n_pub} citations of catalog papers, "
          f"{n_pat} of catalog patents")


def search(con, fresh: bool = False, summary: Path | None = None) -> None:
    fam = family_index(con)
    rejected = set(REJECTED)
    cands: dict[str, dict] = {}

    def consider(number: str, title: str, assignee: str, priority: str, found: str) -> None:
        if number in fam or number in rejected:
            return
        if not (IN_SCOPE.search(title) and ANALYTE.search(title)) or OFF_SCOPE.search(title):
            return
        c = cands.setdefault(number, {"number": number, "priority": priority, "assignee": assignee,
                                      "title": title, "found_by": set()})
        c["found_by"].add(found)

    for label, q in SEARCHES.items():
        n = 0
        for page_no in range(10):
            res = query(q, page_no, fresh=fresh)
            if not res:
                break
            hits = [x["patent"] for c in res.get("cluster", []) for x in c["result"]]
            for p in hits:
                consider(p["publication_number"], _text(p["title"]).replace("…", ""),
                         _text(p.get("assignee", "")), p.get("priority_date", ""), f"search: {label}")
            n += len(hits)
            if not hits or n >= (res.get("total_num_results") or 0):
                break
        print(f"  {label}: {n} hits")

    # Fresh, the catalogued patents' own pages are refetched: who cites them
    # is the part of the snowball that grows. Oldest copy first, so a budget
    # that cannot cover them all this month covers the rest next month.
    def age(number: str) -> float:
        f = CACHE / f"{number}.html"
        return f.stat().st_mtime if f.exists() else 0.0
    numbers = sorted((n for (n,) in con.execute("SELECT number FROM patent")), key=age)
    stale = 0
    for number in numbers:
        before = age(number)
        doc = page(number, force=fresh)
        stale += fresh and age(number) == before
        if not doc:
            continue
        d = parse(doc)
        for key in ("cites", "cites_family", "cited_by", "cited_by_family"):
            for r in d[key]:
                consider(r["number"], r["title"], r["assignee"], r["priority"],
                         f"{key.replace('_', ' ')} {number}")

    # Collapse to one row per family: fetch each candidate's page (cached).
    # A candidate whose page could not be had this run falls back on its
    # number without the kind code, which still folds CN103852513A into
    # CN103852513B, the commonest pair.
    seen_fam: dict[str, dict] = {}
    for c in sorted(cands.values(), key=lambda c: c["priority"]):
        doc = page(c["number"])
        d = parse(doc) if doc else {}
        fid = d.get("family_id") or re.sub(r"[A-Z]\d?$", "", c["number"])
        if any(m in fam or m in rejected for m in d.get("members", [])):
            continue
        row = seen_fam.setdefault(fid, {**c, "family_id": fid, "members": " ".join(d.get("members", [])),
                                        "abstract": (d.get("abstract") or "")[:400], "found_by": set()})
        row["found_by"] |= c["found_by"]
    with CANDIDATES.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["number", "family_id", "priority", "assignee", "title",
                                           "n_found", "found_by", "members", "abstract"])
        w.writeheader()
        for r in sorted(seen_fam.values(), key=lambda r: (-len(r["found_by"]), r["priority"])):
            w.writerow({**{k: r[k] for k in ("number", "family_id", "priority", "assignee", "title",
                                             "members", "abstract")},
                        "n_found": len(r["found_by"]), "found_by": " | ".join(sorted(r["found_by"]))})
    print(f"{len(seen_fam)} candidate famil(ies) -> {CANDIDATES.name}")

    # A throttled run must not read as an empty one: the marker stops the
    # workflow closing an issue on a search that did not finish.
    # INCOMPLETE means a query went unanswered, which is the search itself
    # not finishing. A page that could not be refreshed only means older
    # citations, and a candidate with no page only a thinner row.
    marker = CANDIDATES.with_suffix(".incomplete")
    if QUERY_FAILED:
        marker.write_text(f"{QUERY_FAILED} query page(s) went unanswered\n")
        print(f"INCOMPLETE: {QUERY_FAILED} query page(s) went unanswered")
    elif marker.exists():
        marker.unlink()
    print(f"{SPENT} request(s) made" + (f" of a budget of {BUDGET}" if BUDGET is not None else "")
          + (", then blocked" if BLOCKED else "") + f"; {stale} catalogued page(s) not refreshed")
    if summary:
        L = ["## Patent candidates", ""]
        if QUERY_FAILED:
            L += [f"**Incomplete:** {QUERY_FAILED} query page(s) went unanswered, Google Patents "
                  "throttling this runner, so this list may be short.", ""]
        if stale:
            L += [f"{stale} catalogued patent(s) were not refetched this run, so new patents "
                  "citing them wait for a later one.", ""]
        if not seen_fam:
            L.append("No patent family that is neither catalogued nor rejected.")
        else:
            L += ["| Patent | Priority | Assignee | Title | Found by |", "|---|---|---|---|---|"]
            for r in sorted(seen_fam.values(), key=lambda r: r["priority"]):
                cell = lambda v: str(v).replace("|", "/")
                L.append(f"| [{r['number']}](https://patents.google.com/patent/{r['number']}/en) "
                         f"| {r['priority']} | {cell(r['assignee'])} | {cell(r['title'])} "
                         f"| {cell(' / '.join(sorted(r['found_by'])))} |")
        summary.write_text("\n".join(L) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="catalogue a patent family by one of its publication numbers")
    a.add_argument("number")
    a.add_argument("--algorithm", action="append", default=[], metavar="NAME[:uses]")
    a.add_argument("--affiliation", type=int)
    a.add_argument("--note")
    r = sub.add_parser("refresh", help="refill every patent row from its page")
    r.add_argument("--ids", type=lambda s: [int(x) for x in s.split(",")])
    r.add_argument("--force", action="store_true", help="refetch pages rather than use the cache")
    se = sub.add_parser("search", help="propose patents the catalog is missing")
    se.add_argument("--fresh", action="store_true",
                    help="re-ask every query and refetch the catalogued patents' pages")
    se.add_argument("--summary", type=Path, help="also write a Markdown table here")
    se.add_argument("--backoff", default="0,60,300,900",
                    help="seconds to wait before each try of a throttled request")
    se.add_argument("--budget", type=int,
                    help="at most this many real requests; queries first, then the oldest "
                         "catalogued pages, then candidate pages")
    args = ap.parse_args()
    if args.cmd == "search":
        global BACKOFF, BUDGET
        BACKOFF = tuple(int(x) for x in args.backoff.split(","))
        BUDGET = args.budget
    con = connect()
    if args.cmd == "add":
        pid = add(con, args.number, args.algorithm, args.affiliation, args.note)
        refresh(con, [pid], force=False)
    elif args.cmd == "refresh":
        refresh(con, args.ids, args.force)
    else:
        search(con, args.fresh, args.summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
