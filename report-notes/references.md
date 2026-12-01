# References — Member 1 (Lit review 3.3 core set + reserves)

> Status: every entry below was checked on 2 Dec 2026 by (a) resolving the DOI at doi.org (all return HTTP 302 to the publisher page), (b) pulling the official DOI record from Crossref (api.crossref.org), and (c) opening the publisher landing page in a browser where the site allowed it. Nothing here is from memory.
>
> Rule for the report: use the numbered list [1]–[7] as the core set for section 3.3/3.4. The reserves (R1–R7) are also verified. Groupmates can take them so the group reaches 20 articles, but tell them first so no article gets cited twice under different numbers.
>
> Renumber as needed once the three members' lists are merged. IEEE style numbers references in order of first citation in the final paper.

---

## Core set (7 articles, 2021–2025)

Themes: PITR / log-based recovery = [1] [2] [3]; NoSQL backup and recovery = [4] [5]; backup content, integrity and privacy = [6]; AI/ML for backup = [7].

### [1] TimeCloth: PITR in the cloud (ACM, 2024)
J. Deng, J. Lu, H. Fan, C. Liu, S. Cheng, C. Fu, and W. Zhou, "TimeCloth: Fast point-in-time database recovery in the cloud," in *Companion of the 2024 Int. Conf. on Management of Data (SIGMOD-Companion '24)*, Santiago, Chile, Jun. 2024, pp. 214–226, doi: 10.1145/3626246.3653382.

- DOI URL: https://doi.org/10.1145/3626246.3653382
- Publisher: ACM (industry track of SIGMOD/PODS 2024)
- Verified by: doi.org → dl.acm.org (302); Crossref record (title, 7 authors, pp. 214–226, issued 2024-06-09, event SIGMOD/PODS '24 Santiago); abstract from the OpenAlex record. The ACM page itself sits behind a bot check, so the full text was not read.

### [2] PostgreSQL PITR vs pg_dump (IEEE, 2021)
M. A. Hossain, M. I. Hasan, M. R. Islam, and N. Ahmed, "A novel recovery process in timelagged server using point in time recovery (PITR)," in *Proc. 2021 24th Int. Conf. on Computer and Information Technology (ICCIT)*, Dhaka, Bangladesh, Dec. 2021, pp. 1–5, doi: 10.1109/ICCIT54785.2021.9689808.

- DOI URL: https://doi.org/10.1109/ICCIT54785.2021.9689808
- IEEE Xplore: https://ieeexplore.ieee.org/document/9689808
- Verified by: doi.org → IEEE Xplore (302); IEEE Xplore page opened (title, 4 authors, abstract, intro); Crossref record.

### [3] MySQL binlog PITR with polyglot persistence (IEEE, 2023)
R. P. Timothy and E. Daniel, "Polyglot persistence in distributed databases for point in time recovery and failure handling in MySQL replicated environment," in *Proc. 2023 7th Int. Conf. on Intelligent Computing and Control Systems (ICICCS)*, Madurai, India, May 2023, pp. 1079–1085, doi: 10.1109/ICICCS56967.2023.10142765.

- DOI URL: https://doi.org/10.1109/ICICCS56967.2023.10142765
- IEEE Xplore: https://ieeexplore.ieee.org/document/10142765
- Verified by: doi.org → IEEE Xplore (302); IEEE Xplore page opened (title, authors, abstract; the intro preview names MySQL 8.0, LevelDB 1.23 and Redis 4.0); Crossref record.

### [4] Data recovery service in NoSQL / HBase (IEEE, 2022)
C.-P. Tsai, H.-C. Hsiao, and Y.-C. Lai, "The data recovery service in NoSQL," in *Proc. 2022 IEEE Int. Conf. on Big Data (Big Data)*, Osaka, Japan, Dec. 2022, pp. 2394–2401, doi: 10.1109/BigData55660.2022.10020447.

- DOI URL: https://doi.org/10.1109/BigData55660.2022.10020447
- IEEE Xplore: https://ieeexplore.ieee.org/document/10020447
- Verified by: doi.org → IEEE Xplore (302); IEEE Xplore page opened (title, authors, intro preview); Crossref record; full abstract from the OpenAlex record.

### [5] NoSQL / MongoDB backup and restore strategies (Springer, 2022/2023)
J. Chaudhary, V. Vyas, and M. Saxena, "Backup and restore strategies for medical image database using NoSQL," in *Communication, Software and Networks: Proc. INDIA 2022* (Lecture Notes in Networks and Systems, vol. 493), V. Bhateja, J. R. Mohanty, W. Flores Fuentes, and K. Maharatna, Eds. Singapore: Springer, 2023, pp. 161–171, doi: 10.1007/978-981-19-4990-6_15.

- DOI URL: https://doi.org/10.1007/978-981-19-4990-6_15
- SpringerLink: https://link.springer.com/chapter/10.1007/978-981-19-4990-6_15
- Verified by: doi.org → SpringerLink (302); SpringerLink page opened (authors, LNNS vol. 493, abstract, reference list); Crossref record for the chapter and the book (book title, editors).
- Year note: the chapter went online on 28 Oct 2022; the book is dated 2023. IEEE style uses the book year (2023). Either year falls inside the 5-year window.

### [6] Deleted data surviving in database backups (Springer / IFIP, 2021)
B. Lenard, A. Rasin, N. Scope, and J. Wagner, "What is lurking in your backups?," in *ICT Systems Security and Privacy Protection: 36th IFIP TC 11 Int. Conf., SEC 2021* (IFIP Advances in Information and Communication Technology, vol. 625), A. Jøsang, L. Futcher, and J. Hagen, Eds. Cham, Switzerland: Springer, 2021, pp. 401–415, doi: 10.1007/978-3-030-78120-0_26.

- DOI URL: https://doi.org/10.1007/978-3-030-78120-0_26
- SpringerLink: https://link.springer.com/chapter/10.1007/978-3-030-78120-0_26
- Open-access copy (CC BY, per Semantic Scholar): https://inria.hal.science/hal-03746032. It sits behind a browser bot check, so open it yourself in a normal browser.
- Verified by: doi.org → SpringerLink (302); SpringerLink page opened (abstract, IFIP AICT vol. 625); Crossref record for the chapter and the book (36th IFIP TC 11 SEC 2021, Oslo, 22–24 Jun 2021; editors).

### [7] Real-time open-file backup with ML ransomware detection (Springer, 2025) — AI/ML article
K. Higuchi and R. Kobayashi, "Real-time open-file backup system with machine-learning detection model for ransomware," *Int. J. Inf. Secur.*, vol. 24, no. 1, Art. no. 54, 2025, doi: 10.1007/s10207-024-00966-1.

- DOI URL: https://doi.org/10.1007/s10207-024-00966-1
- SpringerLink: https://link.springer.com/article/10.1007/s10207-024-00966-1
- Verified by: doi.org → SpringerLink (302); SpringerLink page opened (abstract, keywords, published 4 Jan 2025, vol. 24, article 54, Kogakuin University); Crossref record (issue 1); DBLP key journals/ijisec/HiguchiK25.

---

## Reserve set (verified; for groupmates or as swaps)

### R1. MM-DIRECT: instant recovery for in-memory databases (Springer VLDB J., 2024)
A. Magalhaes, A. Brayner, and J. M. Monteiro, "MM-DIRECT: Main memory database instant recovery with tuple consistent checkpoint," *VLDB J.*, vol. 33, no. 3, pp. 859–882, 2024, doi: 10.1007/s00778-024-00846-z.
- https://doi.org/10.1007/s00778-024-00846-z. SpringerLink page opened (abstract; prototype built on Redis; code at github.com/ArlinoMagalhaes/MM-DIRECT).

### R2. Predictive cloud backup with a deep autoencoder (IEEE, 2026) — second AI/ML option
A. Mathew and R. Haldar, "Privacy-preserving predictive cloud backup with ransomware-resilient recovery," in *Proc. 2026 Int. Conf. on Secure IoT and Cybersecurity (ICOSICS)*, Bengaluru, India, Sep. 2026, pp. 1841–1845, doi: 10.1109/ICOSICS70095.2026.11746687.
- https://doi.org/10.1109/ICOSICS70095.2026.11746687. IEEE Xplore page opened; abstract from Semantic Scholar. Abstract claims "near-zero RPO" but gives no figures.

### R3. CDP backup for database consistency (IEEE, 2021)
D. Jin and Q. Wang, "CDP backup and recovery method for ensuring database consistency," in *Proc. 2021 IEEE Int. Conf. on Power Electronics, Computer Applications (ICPECA)*, Shenyang, China, Jan. 2021, pp. 722–728, doi: 10.1109/ICPECA51329.2021.9362541.
- https://doi.org/10.1109/ICPECA51329.2021.9362541. Crossref record and abstract checked; no figures in the abstract.

### R4. MongoDB vs MySQL under different workloads (IEEE, 2022)
T. Capris, P. Melo, N. M. Garcia, I. M. Pires, and E. Zdravevski, "Comparison of SQL and NoSQL databases with different workloads: MongoDB vs MySQL evaluation," in *Proc. 2022 Int. Conf. on Data Analytics for Business and Industry (ICDABI)*, Sakhir, Bahrain, Oct. 2022, pp. 214–218, doi: 10.1109/ICDABI56818.2022.10041513.
- https://doi.org/10.1109/ICDABI56818.2022.10041513. IEEE Xplore page opened. Covers query workloads, not backup; useful as background for "why MySQL vs MongoDB".

### R5. Remembrall: protecting system backups (shadow copies) from ransomware (ACM, 2025)
Y. Hou, L. Guo, C. Zhou, Q. Zhang, W. Liu, C. Sun, and Y. Jiang, "Preventing disruption of system backup against ransomware attacks," *Proc. ACM Softw. Eng.*, vol. 2, no. ISSTA, pp. 229–249, Jun. 2025, doi: 10.1145/3728880.
- https://doi.org/10.1145/3728880. Crossref record and its abstract: F1 improved by 4.31%–87.55% over other tools across 60 ransomware families; 8 zero-day samples detected. The approach is event-monitoring based, not ML.

### R6. Database replication to support backup without downtime (IEEE, 2024)
A. Heryandi, "Utilization of database replication for performance improvement and backup of higher education academic information system database," in *Proc. 2024 Int. Conf. on Informatics Engineering, Science & Technology (INCITEST)*, Bandung, Indonesia, Oct. 2024, pp. 1–5, doi: 10.1109/INCITEST64888.2024.11121494.
- https://doi.org/10.1109/INCITEST64888.2024.11121494. Crossref record and abstract checked; no figures in the abstract.

### R7. MongoDB + AWS backup, compression and integrity (Springer LNEE, 2026)
P. Bera and S. Annamalai, "Enhancing medical data security: Cloud-based backup, compression, and integrity validation using MongoDB and AWS," in *Innovations and Applications of Next-Gen Communications: Proc. ERCICAM 2025, Vol. 1* (Lecture Notes in Electrical Engineering, vol. 1655), N. R. Shetty, L. M. Patnaik, J. M. Acken, and N. Nalini, Eds. Singapore: Springer, 2026, pp. 553–560, doi: 10.1007/978-981-92-1243-9_42.
- https://doi.org/10.1007/978-981-92-1243-9_42. SpringerLink page opened. The chapter went online on 6 Oct 2026, but Crossref dates the print book 2027; check the year SpringerLink shows before citing. The abstract is vague and gives no numbers (it also uses MATLAB for validation), so this is a weak source; only use it if you need another MongoDB citation.

---

## Practical notes for the write-up
- Full-text numbers: [2]–[7] are paywalled. Abstracts are verified, but the detailed numbers each paper reports (tables and figures) have to be read through the university library login (IEEE Xplore and SpringerLink institutional access). Items flagged "TO CHECK IN FULL TEXT" in `3.3-article-reviews.md` mark exactly what to look up.
- Do not cite a number that is not in the paper. Where these notes say "abstract gives no figures", leave figures out or get them from the full text.
- Not used, on purpose: the PeerJ CS 2026 MongoDB log-recovery paper (PeerJ is not on the brief's publisher list); the MDPI and SSRN items (not on the list or not peer-reviewed); Apress/CRC book chapters (practitioner books, not research articles).
