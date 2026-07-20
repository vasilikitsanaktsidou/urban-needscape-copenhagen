# Urban Needscape of Copenhagen

Code and pipeline for the MSc thesis **"Mapping Human Needs from Urban Venue Data —
Urban Needscape of Copenhagen"** (DTU, Section for Cognitive Systems, 2026).

The thesis builds a spatial representation of how Copenhagen's cafés, restaurants
and bars relate to human needs through the experiences they afford, using the text
of Google Maps reviews as the primary data source. The analysis covers **1,418
venues** across eight Copenhagen districts and **40,111 reviews**.

## Two-track architecture

The analysis runs two separate lenses over the same corpus:

**Data-driven lens (thesis Chapter 4).** Reviews are embedded with
`all-MiniLM-L6-v2` sentence embeddings. Because food vocabulary dominates and
masks experiential structure, a food-signal direction is estimated and removed
from the embedding space (Bolukbasi-style subspace removal, k=10). Separately, a
food-filtered TF-IDF matrix is factorised with NMF (k=20) into venue topics — the
"needscape". The two tracks are deliberately independent: the debiased embeddings
are **not** the input to NMF; the embedding track ends at debiasing and validation,
and the NMF track runs on filtered TF-IDF text features.

**Theory-driven lens (thesis Chapter 5).** The Scenes framework
(Silver, Clark & Navarro Yáñez, 2010) is operationalised as 15 cultural
dimensions, scored per venue via cosine similarity between venue embeddings and
seed-anchor embeddings. This lens uses the original, unfiltered embeddings by
design: several dimensions (e.g. Ethnic, Traditional) require the food vocabulary
that the data-driven lens removes, and the independence of preprocessing
strengthens the convergence argument between the two lenses.

## Repository layout

```
├── notebooks/
│   ├── data_collection_new.ipynb     # OSM venue discovery (candidate venue list)
│   ├── data_cleaning_v2.ipynb        # scrape output → canonical 1,418-venue set
│   ├── data-driven-approach.ipynb    # embeddings, debiasing, NMF needscape (Ch. 4)
│   └── scenes_1418.ipynb             # Scenes dimensions (Ch. 5)
├── scraping/
│   └── scraping_reviews_selenium.py  # Google Maps review collection
├── data/
│   ├── master_venues_metadata.csv    # canonical venue set (no review text)
│   └── README.md                     # schema, count trail, data policy
├── figures/                          # final thesis figures
├── requirements.txt
└── .gitignore
```

## Mapping notebooks to thesis chapters

| Notebook section | Thesis section |
|---|---|
| `data_collection_new` (OSM queries per district) | Ch. 3 — venue discovery |
| `data_cleaning_v2` Steps 2–7 | Ch. 3 — data collection and cleaning |
| `data-driven-approach` §2–3 (embeddings, PCA/UMAP, K-means separability, baseline NMF) | Ch. 4 — embedding the corpus and motivating the food problem |
| `data-driven-approach` §4 (food direction, k=10 subspace removal, validation) | Ch. 4 — removing the food signal from the embeddings |
| `data-driven-approach` §5 (production NMF, topic grids) | Ch. 4 — the data-driven needscape |
| `data-driven-approach` §6–9 (topic reading, entropy, H3 maps, rating models) | Ch. 4 — reading the needscape |
| `scenes_1418` (anchors, scoring, profiles) | Ch. 5 — the Scenes framework lens |

## Reproducing the analysis

1. Create the environment: **Python 3.11.14**, then
   `pip install -r requirements.txt` (the thesis ran in a dedicated conda
   environment on Windows: `conda create -n thesis python=3.11`).
2. Obtain the review data. The review text is not distributed with this repository
   (see `data/README.md`); the scraper in `scraping/` documents how it was collected.
3. Run the notebooks in order: `data_collection_new.ipynb` (venue discovery),
   `data_cleaning_v2.ipynb` (cleaned dataset), then
   `data-driven-approach.ipynb` and `scenes_1418.ipynb`. Notebooks are written to
   run strictly top-to-bottom; each analytical cell prints a verification line and
   saves its canonical artifact.

## How the numbers were locked

Every numeric claim in the thesis is traceable to a notebook cell output. The
working discipline throughout: notebook outputs are the sole source of truth;
prose is updated to match the notebook, never the reverse. Any figure or statistic
pending verification is flagged in the LaTeX source with a `% VERIFY` comment
until its cell has been run and the output pasted against the claim. Random seeds
are fixed (`RANDOM_STATE = 42`) and artifacts are saved to a canonical path
registry defined in Section 0 of the analysis notebook.

## Key references

Silver, Clark & Navarro Yáñez (2010); Bolukbasi et al. (2016); Liang et al.
(2020); Yang et al. (2023); Wang et al., *Urban2Vec* (2020); Manvi et al.,
*GeoLLM* (2024); Maslow (1943).
