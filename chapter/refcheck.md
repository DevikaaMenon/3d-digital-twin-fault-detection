# Reference check

This file flags problems in the 20 bibliography entries of `chapter/report.docx` and in the sentences that cite them. **No references were added, replaced or formatted.**

## How it was checked

- **Metadata.** `uv run --with python-docx python chapter/scripts/refcheck.py` searches Crossref by title and writes `chapter/data/refcheck.json`. `uv run python chapter/scripts/refdoi.py` then confirms each record by DOI, or by its official proceedings or arXiv page, and writes `chapter/data/refdoi.json`. Only public titles and DOIs were sent.
- **Pages read on 2026-12-22.** The UCI MetroPT-3 page, the ISA product page for ISA-18.2-2016, the Kaggle metadata API for the Azure dataset, and the MetroPT paper's abstract (through Europe PMC). The Springer page for [3] and the Nature page for [11] require a login and were not read.
- **"Supports the citing sentence".** This is judged from each paper's title, abstract and scope. Where that is not enough, the row says **check by hand** with what to look for. Nothing here replaces reading the cited page.

## Status at a glance

| Ref | Exists | Authors / year / venue match | Pages, volume, DOI in the entry | Supports the citing sentence |
|---|---|---|---|---|
| [1] Mihai et al. 2022 | yes | yes | vol. 24, pp. 2255–2291 match; issue 4 and DOI missing | yes, for "digital twin" definitions |
| [2] van Dinter et al. 2022 | yes | yes | vol. 151, Art. 107008 match; DOI missing | yes for §1.1; **check by hand** for the research-gap sentence |
| [3] Thelen et al. 2022 | yes | yes (first author and 9 others) | vol. 65, Art. 354 match; issue 12 and DOI missing | **not checked**: "uncertainty-aware twinning" may belong to part 2 |
| [4] Serradilla et al. 2022 | yes | yes | **pages missing** (10934–10964); issue 10 and DOI missing | **check by hand**: "usually evaluated on clean data" |
| [5] Zerveas et al. 2021 | yes | yes | pp. 2114–2124 match; DOI missing | yes |
| [6] Wen et al. 2023 | yes | yes | pp. 6778–6786 match; DOI missing | yes |
| [7] Grinsztajn et al. 2022 | yes | yes | no pages in entry (record: pp. 507–520) | yes |
| [8] Minderer et al. 2021 | yes | yes | pp. 15682–15694 match | yes for §1.2 "confident but wrong"; not about predictive maintenance (see research gap) |
| [9] Gawlikowski et al. 2023 | yes | yes | vol. 56, pp. 1513–1589 match; issue (Suppl. 1) and DOI missing | yes |
| [10] Koh et al. 2021 | yes | yes | PMLR 139, pp. 5637–5664 match | general distribution-shift benchmark, not machines; fine as general support |
| [11] Veloso et al. 2022 | yes | yes | Art. 764 matches | **NO: wrong data set** (see below) |
| [12] Microsoft, Azure PdM | data set exists | **no author, year or URL** | incomplete | the text calls it "real machines": **wrong** (`risks.md` risk 1) |
| [13] Guo et al. 2017 | yes | yes | **PMLR 70 and pp. 1321–1330 missing** | yes (temperature scaling) |
| [14] Angelopoulos & Bates 2021 | yes (arXiv:2107.07511) | yes | complete for an arXiv entry | yes (conformal prediction) |
| [15] Romano et al. 2020 | yes | yes | **vol. 33 pages missing** (3581–3591) | yes for APS; LAC and Mondrian need their own sources |
| [16] Lundberg et al. 2020 | yes | yes | **issue 1 and pp. 56–67 missing** | yes (TreeSHAP) |
| [17] Sundararajan et al. 2017 | yes | yes | **PMLR 70, pp. 3319–3328 missing** | yes (Integrated Gradients) |
| [18] Liu et al. 2008 | yes | yes | **pp. 413–422 missing** | yes (Isolation Forest) |
| [19] Bifet & Gavaldà 2007 | yes | yes | **pp. 443–448 missing** | yes (ADWIN) |
| [20] ISA-18.2-2016 | yes | title matches the ISA page; the page heading reads "ISA-18.2-2016" (the ANSI prefix appears only in the URL) | – | yes: the ISA page says the standard covers "the entire alarm management lifecycle" |

## Problems to fix

### Wrong or unsupported citations

1. **[11] is not the paper for MetroPT-3.**
   - The cited Scientific Data paper describes "the MetroPT data set … The data was collected in 2022 …" and includes GPS signals. This is from the abstract, read through Europe PMC for DOI 10.1038/s41597-022-01877-3.
   - Our data is MetroPT-3: 2020, compressor APU, 1,516,948 rows (`real_data.md:12`).
   - The UCI MetroPT-3 page gives its citation as the dataset itself (DOI 10.24432/C5VW3R, Davari, Veloso, Ribeiro & Gama, 2021). Its introductory paper is Davari et al., 2021, IEEE DSAA, "Predictive maintenance based on anomaly detection using deep learning for air production unit in the railway industry".
   - You choose and format the replacement. I have not added it.
2. **[12] is incomplete and is described wrongly in the text.** The entry gives no author, year, URL or access date. The text calls it data from real machines, but the Kaggle description calls it synthetic, originally from Microsoft's Predictive Maintenance Modelling Guide (2016).
3. **The research-gap sentence (§2.1) is a strong claim spread over four citations.** "The surveys [2], [4] note that most predictive maintenance studies report accuracy on clean data and rarely check whether the confidence stays correct when the data is noisy, incomplete or comes from new conditions [8], [10]."
   - [8] and [10] are general ML papers (calibration; distribution-shift benchmark), not predictive-maintenance surveys.
   - **Check by hand** that [2] and [4] actually say this, and note the page or section. If they do not, the gap must be stated as our own observation.
4. **§1.2 "usually evaluated on clean data [4]".** **Check by hand** in Serradilla et al. (2022) for the challenges section.
5. **[3] Table 2.1 summary.** "Including uncertainty-aware twinning" was not checked, because the publisher page needs a login. Part 1's title covers "modeling and twinning enabling technologies". Check whether uncertainty quantification is treated in part 1 or in part 2 of the review.

### Incomplete entries (needed for APA 7 anyway)

- **Style.** The report uses IEEE numbers; the chapter needs APA 7 author-year. Every entry must be rewritten.
- **Author lists.** APA 7 lists up to 20 authors. Entries now cut with "et al." have more on record:

| Entry | Authors on record |
|---|---|
| [1] | 13 |
| [3] | 10 |
| [9] | 14 |
| [10] | 23 (APA: first 19, an ellipsis, then the last) |
| [16] | 10 |

- **DOIs** are missing from every journal and ACM/IEEE entry. The DOIs found are in `chapter/data/refcheck.json` and `refdoi.json`.
- **Pages missing:** [4], [7], [13], [15], [16], [17], [18], [19]. **Volume missing:** [13], [17] (PMLR 70), [15] (NeurIPS 33).

### Named in the text with no reference

These are flagged only; no sources were added:
- **Standards:** ISO 10816 (vibration severity), IEC 60034-1, IEC 60947-4-1 (§5.2.1).
- **Methods:** LAC conformal score, Mondrian conformal prediction, isotonic regression, population stability index (§5.2.4); Random Forest, XGBoost, LSTM, GRU, Transformer (§5.2.4, Table 5.3); the autoencoder as an anomaly detector.
- **Datasets:** MetroPT-3 itself (see problem 1) and the Kaggle dataset page.
- **Supply chain context:** no reference supports the supply chain sentences in the abstract and §1.2 (`risks.md` risk 7).

## For the "related readings" list

The chapter brief allows up to 10 optional readings. None were suggested here (rules: do not generate references).
