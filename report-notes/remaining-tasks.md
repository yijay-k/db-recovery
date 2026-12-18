# Full requirement checklist: SEG2102 group report

Every bullet in the brief (`SEG2102 Final Assessment Sept 2026.docx`) and every element of the
marking criteria, checked one by one against `DBMS grp asgm.docx` (merged version, 8 Dec 2026).
`Sample FA.pdf` was used to see what a finished report looks like (19 pages, ~13k words,
4 tables, 4 figures, 26 references).

**Status:** DONE · PARTIAL (exists but falls short of the requirement) · MISSING
**Owner:** You = Member 1 · Team = teammates (confirm who) · Claude = code, data, charts and notes for you to write from
**Due:** 27 Dec 2026

## Score sheet

| Section | Marks | Requirements | Done | Partial | Missing |
|---|---|---|---|---|---|
| 0 Front matter & submission | (C8) | 8 | 1 | 0 | 7 |
| 1 Abstract | 2 | 11 | 0 | 0 | 11 |
| 2 Introduction | 3 | 10 | 5 | 4 | 1 |
| 3 Literature Review | 4 | 22 | 12 | 7 | 3 |
| 4 Research Methodology | 6 | 20 | 5 | 3 | 12 |
| 5 Results & Discussion | 10 | 35 | 1 | 0 | 34 |
| 6 Conclusion & Future Work | 3 | 10 | 0 | 0 | 10 |
| 7 References | 1 | 7 | 3 | 2 | 2 |
| 8 Presentation | 1 | 7 | 1 | 1 | 5 |
| Repo / code (supports 5) | — | 11 | 3 | 1 | 7 |
| **Total** | **30** | **141** | **31** | **18** | **92** |

About 22% of the requirements are fully met. Most of what's missing sits in Results &
Discussion (10 marks), and all of that waits for the experiment runs.

---

## 0. Front matter & submission (brief p.1, C8)

| # | Requirement | Status | Owner | What to do |
|---|---|---|---|---|
| 0.1 | Suitable title | DONE | — | — |
| 0.2 | Report uses the **IEEE conference template** (two columns, numbered headings I./A.) | MISSING | Team | Move the final text into `conference-template.docx` at the end. The current doc is single-column. |
| 0.3 | Author block (names, IDs, university, emails) | MISSING | Team | Under the title, in the template's author fields |
| 0.4 | Academic Honesty Acknowledgement: names, signatures, student IDs, date | MISSING | All | Copy it from page 1 of the brief; the sample puts it on the cover |
| 0.5 | Single MS Word file | MISSING | Leader | Final export |
| 0.6 | Turnitin similarity **under 20%, including AI content** | MISSING | All | Everyone rewrites AI-drafted text in their own words; run a check before submitting |
| 0.7 | The group leader submits through Turnitin | MISSING | Leader | By 27 Dec |
| 0.8 | Covers CLO 1 and 3: model design, strengths and weaknesses, **data integrity, scalability, access control** | MISSING | All | Each must be discussed explicitly in Results (see 5.31–5.34) |

## 1. Abstract (2 marks): MISSING, You, write last

| # | Requirement (brief + rubric C1) | Status | What it should say for us |
|---|---|---|---|
| 1.1 | Introduction/context: why backup and recovery matters | MISSING | Data loss from deletion, crashes, attacks |
| 1.2 | **Overview of prior literature** (rubric) | MISSING | Prior work studies one DBMS at a time or measures only time [12] |
| 1.3 | Purpose and scope | MISSING | Compare MySQL 9 and MongoDB 8 using T1–T4 |
| 1.4 | Problem statement | MISSING | No side-by-side comparison on the same data, failures and metrics |
| 1.5 | **Measurable objectives** (rubric) | MISSING | Backup time and size, RTO, RPO, completeness, integrity, privileges |
| 1.6 | Methodology | MISSING | Olist dataset, 5 sizes, S1–S4, 5 runs + 1 warm-up |
| 1.7 | Findings **with real numbers** | MISSING | Needs results (A5) |
| 1.8 | Conclusion and implications | MISSING | Which DBMS or technique suits which situation |
| 1.9 | Logical order, motivating (rubric, Excellent band) | MISSING | — |
| 1.10 | 5–7 keywords below the abstract (IEEE "Index Terms") | MISSING | Backup and recovery; MySQL; MongoDB; point-in-time recovery; RTO; RPO; data integrity |
| 1.11 | Short (IEEE abstracts are about 150–250 words) | MISSING | — |

## 2. Introduction (3 marks)

| # | Requirement | Status | Owner | What to do |
|---|---|---|---|---|
| 2.1 | General background on DBMS and the topic | DONE | — | — |
| 2.2 | Problem statement | DONE | — | — |
| 2.3 | Problem statement gives insight for **long-term organisational decisions** (rubric) | PARTIAL | Team | Add one sentence: picking the wrong backup method costs downtime and lost transactions |
| 2.4 | Significance of the problem | DONE | — | — |
| 2.5 | Objective | DONE | — | — |
| 2.6 | Objectives are **measurable/testable** (rubric, 1 mark) | PARTIAL | Team | Name the metrics and align them with RO1–RO4: it lists time, size and recovered data, but not RPO, integrity, PITR or access control |
| 2.7 | Scope of the report | PARTIAL | Team | "Mongo" → "MongoDB"; mention the 4 techniques and 4 failure scenarios |
| 2.8 | **Overview of prior literature** connecting to prior work (rubric, 1 mark) | PARTIAL | Team | Add 1–2 sentences on what earlier comparisons found [4], [12], [17] |
| 2.9 | High-quality sources (IEEE/ACM/Springer…) | DONE | — | [1], [2], [3], [5] are IEEE; [4] is weak (ICST, no DOI) |
| 2.10 | Every claim cited immediately | MISSING | Team | Several background claims have no citation (e.g. "availability and reliability…") |

## 3. Literature Review (4 marks)

| # | Requirement | Status | Owner | What to do |
|---|---|---|---|---|
| 3.1 | Peer-reviewed journal and conference articles | PARTIAL | Team | [14] Zenodo is not peer-reviewed; [16] IRE, [13] Dasinya, [17] JADCE and [12] SGEM are low-tier |
| 3.2 | From reputable publishers (Springer, Elsevier, IEEE, ACM, T&F, Wiley) | PARTIAL | Team | Replace the weakest 2–3 if time allows |
| 3.3 | Recent: preferably the **last 5 years** (2021+) | PARTIAL | Team | Older: [1] 2018, [3] 2020, [10] **2017** (outside our own 2018 range), [12] 2019 |
| 3.4 | 3.2 Introduction to the review | DONE | — | — |
| 3.5 | 3.2 Selection criteria | DONE | — | — |
| 3.6 | 3.2 Organisation by themes | DONE | — | 5 themes |
| 3.7 | Reviews actually **follow** the themes (cohesive flow) | PARTIAL | Team/You | The reviews are in arbitrary order. Add a theme sentence before each group, or say in 3.2 which reviews belong to each theme |
| 3.8 | 3.3 **20** articles reviewed | PARTIAL | **You** | 19 so far. Add a review of [2] Capris et al. (MongoDB vs MySQL, already cited) |
| 3.9 | Each review states the problem | DONE | — | — |
| 3.10 | Each review states the methods | DONE | — | — |
| 3.11 | Each review states the key findings (with numbers where possible) | DONE | — | — |
| 3.12 | Reviews link each article to our study (rubric relevancy: "justification of its relevancy") | PARTIAL | Team | Most teammate reviews end without saying why the article matters to us; add one closing sentence each |
| 3.13 | 3.4 Comparison table with the 4 columns | DONE | — | 19 rows |
| 3.14 | Table has the **20th row** | MISSING | You | Add with 3.8 |
| 3.15 | Column named "Algorithm/Methodology" | PARTIAL | Team | Rename the "Methodology" column |
| 3.16 | 3.5 IEEE in-text citations | DONE | — | First-appearance order is correct, [1]–[22] |
| 3.17 | 3.5 Full reference list | DONE | — | See section 7 for formatting |
| 3.18 | 3.6 **Synthesise the findings**: compare and contrast, common themes, differences | MISSING | Team | Heading only; also fix "Synthesis the Findings" → "Synthesis of the Findings" |
| 3.19 | 3.6 **Identify gaps and opportunities** | MISSING | Team | Heading only. Seed: no study compares MySQL and MongoDB on the same data with PITR, RPO and integrity |
| 3.20 | 3.7 Summary of contributions and limitations | DONE | — | — |
| 3.21 | 3.7 How our work builds on the gaps | DONE | — | — |
| 3.22 | 3.8 Table labelled and referenced in the text | DONE | — | TABLE I |

## 4. Research Methodology (6 marks)

| # | Requirement | Status | Owner | What to do |
|---|---|---|---|---|
| 4.1 | 4.1 Introduction: purpose, and what the section covers | MISSING | Team | — |
| 4.2 | 4.2 Research design: quantitative, experimental, comparative | MISSING | Team | — |
| 4.3 | 4.3 Identification of research objectives | DONE | — | RO1–RO4 |
| 4.4 | 4.3 Literature review and analysis (databases searched, inclusion criteria) | DONE | — | — |
| 4.5 | 4.3 **Proposed solution and its novelty vs the literature** | PARTIAL | You | Add: same real dataset, 4 matching techniques, 4 failure scenarios, PITR on both, integrity fingerprints and least privilege measured together. No reviewed study does all of this. |
| 4.6 | 4.3 Criteria for comparison | DONE | — | Table II |
| 4.7 | 4.3 **Data collection** | MISSING | Team | Olist dataset (licence, source), the 6 entities, 5 sizes (10k/25k/50k/~99k/5× ~500k), FK-consistent subsets, a table of rows per size |
| 4.8 | 4.3 **Experimental setup** | MISSING | Team | Machine, MySQL config (InnoDB, ROW binlog), MongoDB single-node replica set with auth, the two data models, least-privilege users |
| 4.9 | 4.3 **Implementation of solutions** | MISSING | Team | How each of T1–T4 and S1–S4 is run (tool + key options) |
| 4.10 | 4.3 **Evaluation and comparison** | PARTIAL | Team | Only the "5 runs + warm-up" paragraph exists; add how each metric is measured (wall clock incl. fsync, getrusage CPU, ps server CPU, RSS sampling) |
| 4.11 | 4.3 **Validation of results** | MISSING | Team | SHA-256 manifests, row fingerprints before and after, 5 repetitions with SD, comparison with published numbers [9], [12], [13], [19] |
| 4.12 | 4.4 Tools and technologies | DONE | — | Re-check versions against the run's `environment.json` |
| 4.13 | 4.5 Flow diagram | DONE | — | Fig. 1 |
| 4.14 | Diagram of the two **data models** (tables vs embedded documents) | MISSING | Claude → You | Good for "design considerations"; can go in Experimental Setup |
| 4.15 | 4.6 Challenges and limitations | MISSING | Team | Single machine, logical backups only, the 5× data is derived, no sharding or replication lag, a laptop isn't a server |
| 4.16 | 4.7 Summary tying the steps to the objectives | MISSING | Team | — |
| 4.17 | Enough detail to **replicate** (key point) | MISSING | Team | Point to the repo for exact commands |
| 4.18 | Each step **linked to an objective** (key point) | PARTIAL | Team | Tag each step with RO1–RO4 |
| 4.19 | Rubric: methods justified **with supporting references** | MISSING | Team | Cite: PITR → [13], [18], [19]; logical dumps → [12], [14]; integrity → [17], [21]; partial restore → [20] |
| 4.20 | Rubric: strategy/process justified (process flow rationale) | MISSING | Team | Explain why this order: load → fingerprint → back up → fail → restore → verify |

## 5. Results & Discussion (10 marks): MISSING, blocked on the experiment runs

Done so far: **5.1 Introduction (DONE)**. Everything below needs results first.

### Brief preamble
| # | Requirement | Status |
|---|---|---|
| 5.0 | Results **justify the solution** for the problem statement using evaluation metrics | MISSING |

### 5.2 Presenting results
| # | Requirement | Status | Owner |
|---|---|---|---|
| 5.2 | Results organised in the order of the objectives (RO1 → RO4) | MISSING | Team |
| 5.3 | Quantitative results in **tables** (see the plan below) | MISSING | Claude → Team |
| 5.4 | Every table **labelled** (TABLE III, IV…) | MISSING | Team |
| 5.5 | Every table **referred to in the text** ("As shown in Table IV…") | MISSING | Team |
| 5.6 | **Graphs** for the comparisons: bar and line charts (see the plan below) | MISSING | Claude |
| 5.7 | Graph axes labelled **with units** | MISSING | Claude |
| 5.8 | Graph **legends** | MISSING | Claude |
| 5.9 | Every figure captioned (Fig. 2, 3…) and **referenced in the discussion** | MISSING | Team |

### 5.3 Comparative analysis, one paragraph per metric
| # | Metric | Status |
|---|---|---|
| 5.10 | Backup time | MISSING |
| 5.11 | Backup size and compression ratio | MISSING |
| 5.12 | Restore time (RTO) per scenario | MISSING |
| 5.13 | Records lost (RPO): full restore vs PITR in S3 | MISSING |
| 5.14 | Completeness (% restored) | MISSING |
| 5.15 | Integrity (fingerprint match, stale rows) | MISSING |
| 5.16 | Corruption detection (S4) | MISSING |
| 5.17 | CPU time (client and server) and peak memory | MISSING |
| 5.18 | **Scalability**: how each metric grows from 10k to 5× | MISSING |
| 5.19 | **Justify** each observed trend (why, not just what) | MISSING |
| 5.20 | **Strengths** of each DBMS/technique | MISSING |
| 5.21 | **Weaknesses** of each DBMS/technique | MISSING |

### 5.4 Overall discussion
| # | Requirement | Status |
|---|---|---|
| 5.22 | Summarise the findings (which is best for what) | MISSING |
| 5.23 | Practical implications (e.g. e-commerce: use PITR when losing orders is unacceptable) | MISSING |
| 5.24 | Limitations of the experiment or analysis | MISSING |

### 5.5 Visual representation
| # | Requirement | Status |
|---|---|---|
| 5.25 | Tables for the raw numbers (mean ± SD) | MISSING |
| 5.26 | Graphs for trends and comparisons | MISSING |
| 5.27 | Diagrams where they help (data model, PITR timeline) | MISSING |

### 5.6–5.8
| # | Requirement | Status |
|---|---|---|
| 5.28 | 5.6 Critical evaluation against each objective RO1–RO4 (met / partly met, and why) | MISSING |
| 5.29 | 5.7 **Link to the literature**: confirm or contradict [4], [9], [12], [13], [17], [19], [20], [21] | MISSING |
| 5.30 | 5.8 Concluding summary of the section | MISSING |

### Brief: "Elaborate about…" (CLO coverage)
| # | Topic | Status | Our evidence |
|---|---|---|---|
| 5.31 | **Design considerations** | MISSING | Normalised tables vs embedded order documents; their effect on dump size and partial restore |
| 5.32 | **Security / access control** | MISSING | Privileges each tool needs (MySQL grants vs MongoDB roles); `bench_pitr` needs `anyAction` |
| 5.33 | **Data integrity** | MISSING | Fingerprints, stale rows, S4 detection, foreign-key cascade vs no cascade |
| 5.34 | **Scalability** | MISSING | The trend across the 5 sizes |

### Rubric C5 mark split
| Element | Marks | Covered by |
|---|---|---|
| Results demonstrated with performance metrics | 5 | 5.2–5.18, 5.25–5.26 |
| Extensive results analysis | 1 | 5.19, 5.22–5.24 |
| **Strengths** vs existing solutions in the literature | 2 | 5.20 + 5.29 |
| **Weaknesses** vs existing solutions in the literature | 2 | 5.21 + 5.29 |

### Tables and figures to produce (Claude makes them from the runs; the team writes about them)

Numbering continues from TABLE II and Fig. 1.

| Item | Content | Type | Section | Supports |
|---|---|---|---|---|
| TABLE III | Dataset sizes: orders and total rows per size | Table | 4 Data Collection | 4.7 |
| TABLE IV | Backup time and size, T1–T4 × MySQL/MongoDB × 5 sizes (mean ± SD) | Table | 5.2 | 5.10, 5.11 |
| TABLE V | Recovery per scenario S1–S3: RTO, records lost, completeness, integrity (full restore vs PITR) | Table | 5.2 | 5.12–5.15 |
| TABLE VI | S4 corruption: truncated vs bit-flipped, detected by checksum?, what the restore did | Table | 5.2 | 5.16 |
| TABLE VII | Resources: client CPU, server CPU, peak memory per operation | Table | 5.2 | 5.17 |
| TABLE VIII | Privileges needed for backup, restore and PITR in each DBMS | Table | 5.3 | 5.32 |
| TABLE IX | Our results vs the literature (study, their finding, ours, agree/disagree) | Table | 5.7 | 5.29, strengths/weaknesses |
| Fig. 2 | Data models: MySQL ER diagram vs MongoDB order document | Diagram | 4 Setup | 4.14, 5.31 |
| Fig. 3 | Backup time vs data size, T1 and T2, both DBMSs | Line | 5.2 | 5.10, 5.18 |
| Fig. 4 | Backup size raw vs gzip, both DBMSs (full dataset) | Grouped bar | 5.2 | 5.11 |
| Fig. 5 | Restore time (RTO) vs data size per scenario | Line | 5.2 | 5.12, 5.18 |
| Fig. 6 | Records lost in S3: full restore vs PITR, both DBMSs | Bar | 5.2 | 5.13 |
| Fig. 7 | CPU time and peak memory, both DBMSs | Grouped bar | 5.2 | 5.17 |
| Fig. 8 | PITR timeline: backup → new writes → bad delete → replay stop point | Diagram | 5.3 | explains RPO |

Every chart gets labelled axes with units, a legend, a caption, and a citation in the text.

## 6. Conclusion & Future Work (3 marks): MISSING, Team (after the results)

| # | Requirement | Status |
|---|---|---|
| 6.1 | Summary of key findings (rubric: 2 marks with 6.2–6.6) | MISSING |
| 6.2 | Link back to each objective | MISSING |
| 6.3 | Contributions of the research (the gap it fills) | MISSING |
| 6.4 | Implications for practice | MISSING |
| 6.5 | Limitations | MISSING |
| 6.6 | **Group's consolidated interpretation**, and how it differs from the existing literature, **with citations** (rubric, Excellent band) | MISSING |
| 6.7 | Recommendations for future research (rubric: 1 mark). Ideas: physical/incremental backups, sharded clusters, cloud PITR [19], AI-based scheduling and ransomware detection [22] | MISSING |
| 6.8 | Concluding remarks | MISSING |
| 6.9 | Concise: no new information | MISSING |
| 6.10 | Specific to our study, not generic | MISSING |

## 7. References (1 mark)

| # | Requirement | Status | What to do |
|---|---|---|---|
| 7.1 | IEEE style | PARTIAL | Entries mix styles. [4]: no pages or DOI. [5]: title not in quotes. [12]: ALL CAPS and the typo "EFICIENCY". [10]: a web page. [11]: "A. I. Claims" as an author and "\| Proceedings…" in the title. [2] and [3] use straight quotes. |
| 7.2 | Ordered by first appearance | DONE | — |
| 7.3 | Numbered labels matching the in-text citations | DONE | — |
| 7.4 | Every reference is cited in the text | DONE | All 22 are cited |
| 7.5 | Complete details (authors, title, venue, vol/pages, year, DOI) | PARTIAL | [4], [10], [11], [16] are incomplete |
| 7.6 | Wide range of high-quality sources (rubric, Excellent band) | MISSING | Replace [14] Zenodo and [10] 2017 if possible |
| 7.7 | Any new reference keeps the order | MISSING | Applies if 3.8 or 3.1 adds sources |

## 8. Overall presentation (1 mark)

| # | Requirement | Status | Owner |
|---|---|---|---|
| 8.1 | IEEE conference template | MISSING | Team (same as 0.2) |
| 8.2 | Consistent numbering of headings, tables and figures | MISSING | Team. Headings are unnumbered now; IEEE uses I./A. and TABLE I/Fig. 1 |
| 8.3 | No spacing or formatting errors | PARTIAL | Team. There are extra blank lines and page breaks from editing |
| 8.4 | All figures, tables and references cited in the text | DONE | Table I, Table II and Fig. 1 are cited; repeat for new ones |
| 8.5 | **Group contribution table** (name, ID, % participation) | MISSING | Team. The sample also lists each member's duties |
| 8.6 | **Public repository link** in the report | MISSING | You. https://github.com/yijay-k/db-recovery (add it in 4.4 and after Results) |
| 8.7 | Supplementary materials in the repo (code, datasets, optional explanatory video) | MISSING | You/Claude. See the repo list |

## Repo / code (needed for Results and the public-repo requirement)

| # | Task | Status | Owner |
|---|---|---|---|
| R1 | Data loaders, backup/restore T1–T4, PITR, integrity checker | DONE | — |
| R2 | Unit and integration tests (MongoDB) | DONE | — |
| R3 | Code pushed to the public GitHub repo | DONE | — |
| R4 | MySQL integration tests run against a live server | PARTIAL | Needs R5 |
| R5 | MySQL root password in `.env` + `make mysql-setup` | MISSING | **You** |
| R6 | Olist CSVs in `data/raw/` | MISSING | **You** |
| R7 | Experiment runner: S1–S4 × T1–T4 × 5 sizes × 5 runs → `results/raw.csv` + `environment.json` | MISSING | Claude |
| R8 | Full run (hours, in the background) | MISSING | Claude |
| R9 | Analysis: TABLE III–IX and Fig. 2–8 as PNG/CSV | MISSING | Claude |
| R10 | `report-notes/results-facts.md`: every number and trend, with its table/figure, plus abstract and conclusion notes | MISSING | Claude |
| R11 | Commit and push the results, charts and README reproduction steps (asks you first); optional video | MISSING | Claude/You |

## Suggested order

1. **Now (you):** R5, R6, and add the 20th review (3.8, 3.14)
2. **Now (team):** 3.18, 3.19, Methodology 4.1–4.20, Introduction fixes 2.3–2.10, references 7.1/7.5
3. **Claude:** R7 → R8 → R9 → R10
4. **Team:** Results 5.2–5.34 from the facts file, then Conclusion 6.1–6.10
5. **You:** Abstract 1.1–1.11 (last, with real numbers)
6. **Everyone:** IEEE template and front matter (0.x, 8.x), rewrite pass for AI wording, Turnitin check, submit by 27 Dec
