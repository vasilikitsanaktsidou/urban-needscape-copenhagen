# Data

This folder contains the venue **metadata** for the thesis *Mapping Human Needs from
Urban Venue Data β€” Urban Needscape of Copenhagen*. The review text that the analysis
is built on is **deliberately not included** in this repository β€” see below.

## `master_venues_metadata.csv`

The canonical venue set: **1,418 food-and-drink venues** (603 restaurants, 519 cafΓ©s,
296 bars) across eight Copenhagen districts, with **40,111 Google Maps reviews**
collected in total (the reviews themselves are excluded; only the per-venue count is
kept here).

| Column                | Type    | Description                                                        |
|-----------------------|---------|--------------------------------------------------------------------|
| `venue_id`            | int     | OpenStreetMap element ID (unique key, joins all pipeline artifacts) |
| `osm_name`            | str     | Venue name as recorded in OpenStreetMap                             |
| `google_name`         | str     | Venue name as matched on Google Maps                                |
| `venue_type`          | str     | One of `cafe`, `restaurant`, `bar` (from OSM tags)                  |
| `lat`, `lon`          | float   | Coordinates (WGS84, from OSM)                                       |
| `district`            | str     | One of the eight districts listed below                             |
| `google_rating`       | float   | Aggregate star rating shown on Google Maps at scrape time           |
| `google_review_count` | float   | Total review count shown on Google Maps at scrape time              |
| `n_reviews`           | int     | Number of reviews collected for this venue (max 30)                 |
| `website`             | str     | Venue website from OSM (missing for 472 venues)                     |
| `opening_hours`       | str     | Opening hours from OSM (missing for 483 venues)                     |

Districts: Indre By (584), Vesterbro-Kongens Enghave (207), NΓΈrrebro (158),
Frederiksberg (154), Γsterbro (131), Amager Vest (84), Amager Γst (62), Bispebjerg (38).

## How this dataset was built

1. **Venue discovery** (`notebooks/data_collection_new.ipynb`): cafΓ©s, restaurants and
   bars extracted from OpenStreetMap for the eight districts (2,500+ candidate venues).
2. **Review collection.** Up to 30 Google Maps reviews per venue were collected with
   `scraping/scraping_reviews_selenium.py` (non-English reviews translated to English
   during collection).
3. **Cleaning** (`notebooks/data_cleaning_v2.ipynb`): removal of non-public venues
   (canteens, institutional cafeterias), failed or wrong Google Maps matches, and
   venues without usable review text. This produces an intermediate set of 1,482
   venues, reduced to the final **1,418** after all cleaning steps.

The full cleaned dataset used in the analysis (`master_venues_clean.csv`) is this
file plus one additional column, `all_reviews_text`, holding the concatenated review
text per venue.

## `master_venues_clean.csv` and the review text

While this repository is **private**, it also contains the full cleaned dataset,
`master_venues_clean.csv`: identical to the metadata file plus one additional
column, `all_reviews_text`, holding the concatenated review text per venue.

The review corpus is user-generated content scraped from Google Maps.
Redistributing it publicly would conflict with Google's Terms of Service and
with the privacy of the reviewers. The full dataset is therefore included only
for private archival and reproducibility; **it must be removed - including from
the git history - before this repository is ever made public.** The derived
binary artifacts (`.npy` embedding and topic matrices) remain excluded via
`.gitignore` and are regenerable by running the pipeline end to end.
