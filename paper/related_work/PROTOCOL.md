# Search protocol for the related-work section

This file records how `paper/references.bib` was built, so that the search can be
repeated, audited and extended. It covers item 8 of `paper/OUTLINE.fr.md` §3 and the
"systematic bibliographic search" requirement of `PLAN.md` §9.2.

- **Date of the search:** 2026-12-16.
- **Result:** 70 entries in `paper/references.bib`, all cited in
  [`RELATED_WORK.md`](RELATED_WORK.md); `tests/test_bibliography.py` keeps the two files
  in step.

## 1. Questions

The section has to answer four questions, one per claim of the title.

1. **Legalization.** Who repairs an almost-valid layout into a valid one with bounded
   movement, and does anyone certify the result or prove infeasibility?
2. **Daylight surrogate.** Which fast daylight predictors exist for floor plans, what
   target do they learn (daylight factor, sDA, illuminance maps) and against which
   reference (Radiance, split-flux)?
3. **Projection-free optimization.** Which results on Frank-Wolfe and linear minimization
   oracles apply to a nonconvex objective over a polytope?
4. **Conformal bound.** Which conformal procedures stay valid when the test point is
   chosen by an optimizer (selection, feedback covariate shift)?

Two supporting topics: the generators and datasets the experiments use, and the
statistical intervals and tests of the experiments section.

## 2. Sources

| Source | Access on the search date | Use |
|---|---|---|
| arXiv API (`export.arxiv.org/api/query`) | reachable | keyword search (`search_query`) and metadata check of every arXiv identifier (`id_list`): title, authors, first version date, DOI and journal reference recorded by the authors |
| Web search (general engine) | reachable | publisher, proceedings, library and repository records for every entry without an arXiv identifier, and venue details for arXiv entries |
| GitHub | reachable | citation guidance of software projects (Ladybug Tools) and code links of the generators |
| Crossref, doi.org, OpenAlex, Semantic Scholar, DBLP, Zenodo | **blocked** by the network policy of the session | not used; DOIs could not be resolved directly, see §5 |

## 3. Queries

### 3.1 arXiv keyword queries (screening)

Totals are those returned by the API on the search date. The first 8 to 15 results of each
query, sorted by relevance, were screened by title and abstract.

| Query (`search_query`) | Hits | Retained from this query |
|---|--:|---|
| `ti:DiffPlanner` | 1 | `wang2025diffplanner` |
| `ti:GSDiff` | 1 | `hu2025gsdiff` |
| `ti:floorplan AND ti:"large language"` | 0 | none |
| `ti:"floor plan" AND abs:LLM` | 7 | `qin2024chathousediffusion`, `luo2024dstruct2design`, `lara2026rlvr` |
| `ti:"floor plan" AND ti:diffusion` | 1 | none (reconstruction, out of scope) |
| `abs:floorplan AND abs:generation` | 143 | `shekhawat2020gplan`, Liu et al. 2022 (later excluded) (plus already known `hu2020graph2plan`, `shabani2023housediffusion`) |
| `abs:"floor plan" AND abs:generation` | 148 | `rodrigues2013orientation` (plus already known `vanengelenburg2024msd`) |
| `abs:"floor plan" AND abs:daylight` | 2 | `yang2026housebench` |
| `ti:DREAMPlace` | 0 | none |
| `ti:legalization AND abs:placement` | 12 | `hougardy2021doublerow` |
| `abs:daylight AND abs:"neural network"` | 11 | `liu2020luminance`, Nourkojouri et al. 2021 (later excluded) |
| `abs:conformal AND abs:selection AND abs:coverage` | 228 | `jin2024focal` (plus already known `bao2024selective`) |
| `ti:"Frank-Wolfe" AND abs:nonconvex` | 20 | none beyond the seed list |

### 3.2 arXiv identifier checks

34 arXiv identifiers were checked with `id_list`; all 34 resolved and their titles and
author lists match the BibTeX entries. Five further records were read as `search_query`
results, which return the same metadata. Of these 39 records, 33 are in the final file
(every `eprint` field of `references.bib`); the other six were excluded (§4) or out of
scope (`2512.14058`, a daylight-control paper).

### 3.3 Web searches

58 web-search queries, one or two per entry without an arXiv record, of the form
`"<exact title>" <first author> <venue> <year> doi`. Each query asked for the venue,
volume, pages and DOI; the answer was accepted only when it named the record it came from
(publisher page, proceedings page, library catalogue, DBLP or MLAnthology mirror). Three
further web searches screened topics without a seed paper: LLM-based floor-plan
generation (`zong2024housetune`, Galanos et al. 2023), ML daylight prediction of
generated plans (`hu2025daylightgen`), and Tetris legalization. One review
(`liu2025layoutreview`) surfaced in the answer to another query and was then checked on
arXiv.

## 4. Seed list, inclusion and exclusion

**Seed list.** The works named in the brief of OUTLINE item 8, plus the standard
reference of each topic known before the search (for instance the sequence pair, the
FCR of Benjamini and Yekutieli, Lacoste-Julien 2016 on nonconvex Frank-Wolfe). Topics of
the brief: VLSI
legalization (Abacus, Tetris, constraint-graph compaction), floor-plan generators
(House-GAN, House-GAN++, HouseDiffusion, Graph2Plan, RPLAN, DiffPlanner, GSDiff, LLM
generators), datasets (MSD, Swiss Dwellings, RPLAN, CubiCasa5K), daylight (LM-83, Radiance,
Honeybee, BRE and CIBSE split-flux, ML surrogates), Frank-Wolfe (Frank and Wolfe 1956,
Jaggi 2013, Lacoste-Julien and Jaggi 2015), Farkas certificates and exact LP, conformal
prediction (Vovk, Lei et al. 2018, Angelopoulos and Bates, Tibshirani et al. 2019,
Fannjiang et al. 2022, Jin and Candes 2023) and the interval and test methods of the
experiments (Wilson, Clopper-Pearson, Nadeau-Bengio, McNemar, TOST).

**Inclusion.** A work is kept when all of the following hold:

1. it is the original source of a method, metric, dataset or standard that the paper
   uses, compares with or positions against, or a peer-reviewed review of such a topic;
2. its bibliographic record could be checked against at least one source of §2;
3. it is cited in `RELATED_WORK.md` for a specific claim.

**Exclusion.** A work is dropped when it is: a floor-plan *reconstruction* or
*recognition* method (raster to vector, scans) rather than generation; a VLSI paper on
timing, routing or hardware acceleration rather than legalization; a conformal method for
time series, classification sets or online control with no selection step; a secondary
tutorial when the primary source is already cited; or a near-duplicate of a kept work.

**Flow.**

| Stage | Count |
|---|--:|
| Seed works | 63 |
| Added from arXiv screening (§3.1) | 11 |
| Added from web screening (§3.3) | 4 |
| Drafted entries | 78 |
| Excluded at full-text or scope check | 8 |
| **Included** | **70** |

The 8 drafted then excluded entries, and why:

| Work | Reason |
|---|---|
| Bates et al. 2023, outlier testing with conformal p-values | conformal p-values already covered by `jin2023selection` |
| Jin and Candes 2023, weighted conformal p-values under covariate shift | near-duplicate of `jin2023selection` plus `tibshirani2019covariate` for our use |
| Dietterich 1998, approximate tests for comparing learners | the experiments use `nadeau2003inference` and `mcnemar1947note` directly |
| Lakens 2017, equivalence-test primer | secondary to `schuirmann1987tost` |
| Liu et al. 2022, graph-constrained vectorized generation | one more generator of the House-GAN family, no new axis for the comparison |
| Galanos et al. 2023, Architext | language-model generator already represented by `leng2023tell2design` and `zong2024housetune` |
| Lin et al. 2019, DREAMPlace | global placement, not legalization; DOI could not be confirmed |
| Nourkojouri et al. 2021, ML daylight framework | conference paper of the same kind as `he2021daylight`, pages not verifiable |

## 5. Verification rules

- No field was filled in from memory. Each DOI, volume, issue and page range in
  `references.bib` was read in a record found by §3.2 or §3.3.
- When two sources disagreed (Michalek et al. 2002: two DOIs; Wilson 1927 and Clopper and
  Pearson 1934: a publisher DOI and a JSTOR DOI), the field is either dropped or the
  publisher DOI is kept and the other is put in `note`.
- When a field could not be checked, it is omitted and the entry carries
  `note = {unverified field: ...}`. The entries with such a note are:

| Key | Unverified fields |
|---|---|
| `hill2002tetris` | issue date; patent text not read (checked through citing papers) |
| `hougardy2021doublerow` | pages, DOI (venue from the arXiv comment) |
| `nauata2020housegan` | pages, DOI |
| `hu2020graph2plan` | volume, number, pages |
| `wu2019rplan` | article number |
| `wang2025diffplanner` | volume, pages (DOI as recorded on arXiv) |
| `shekhawat2020gplan` | venue |
| `lara2026rlvr` | pages (venue from the arXiv comment) |
| `michalek2002layout` | DOI |
| `rodrigues2013orientation` | venue |
| `liu2025layoutreview` | volume, pages, DOI (venue from the arXiv comment) |
| `swissdwellings2022` | author list, version date (Zenodo blocked) |
| `kalervo2019cubicasa5k` | pages |
| `reinhart2006metrics` | pages |
| `ward1994radiance` | DOI |
| `roudsari2013ladybug` | pages |
| `liu2020luminance` | journal name, volume, pages (DOI recorded on arXiv) |
| `hu2025daylightgen` | DOI, article number |
| `bao2024selective` | year, volume, pages (DOI recorded on arXiv) |
| `jin2024focal` | journal |

- arXiv-only entries without a journal version (`lacostejulien2016nonconvex`,
  `braun2022conditional`, `qin2024chathousediffusion`, `zong2024housetune`,
  `luo2024dstruct2design`, `yang2026housebench`) are cited as preprints by identifier;
  no venue is claimed for them.

## 6. Threats to the completeness of the search

- Crossref, Scopus and Web of Science could not be queried, so building-science venues
  that are not on arXiv (Building and Environment, Energy and Buildings, Automation in
  Construction, JBPS, LEUKOS) are under-sampled. A rerun with those databases is the first
  extension to make before submission.
- Screening read titles and abstracts of the top results only; the 143, 148 and 228-hit
  queries were not screened exhaustively.
- Standards (LM-83, EN 17037, BR 209, LG10) were checked through catalogue records, not by
  reading the documents.
