# STEP 1: Import necessary libraries

import argparse
import csv
import json
import logging
import random
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from deep_translator import GoogleTranslator
from langdetect import detect, LangDetectException

# STEP 2: Logging setup

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)



# STEP 3: Data models
# These are the two data structures that hold our data. A "review" holds one review, an "EnrichedVenue" holds one venue plus all its scraped reviews
@dataclass
class Review:
    author: str
    rating: Optional[float]
    text: str
    text_translated: str
    original_language: str
    time: str


@dataclass
class EnrichedVenue:
    osm_element: str = ""
    venue_id: str = ""
    name: str = ""
    venue_type: str = ""
    lat: str = ""
    lon: str = ""
    website: str = ""
    opening_hours: str = ""
    source: str = ""
    search_name: str = ""
    search_query: str = ""
    district: str = ""

    # filled in after scraping
    google_name: str = ""
    google_rating: Optional[float] = None
    google_review_count: Optional[int] = None
    google_reviews: list = field(default_factory=list)


# STEP 4: Translation helper
# This function takes a review text, detects the language, and translates it to English if needed. 
# It also handles long texts by splitting them into chunks first (Google Translate has a limit of 5000 character limit)

CHUNK_SIZE = 4500

def _split_into_chunks(text: str, chunk_size: int = CHUNK_SIZE) -> list:
    if len(text) <= chunk_size:
        return [text]

    chunks = []
    while text:
        if len(text) <= chunk_size:
            chunks.append(text)
            break

        window = text[:chunk_size]
        cut = max(
            window.rfind(". "),
            window.rfind("! "),
            window.rfind("? "),
            window.rfind("\n"),
        )

        if cut == -1:
            cut = chunk_size
        else:
            cut += 1

        chunks.append(text[:cut].strip())
        text = text[cut:].strip()

    return chunks


def translate_to_english(text: str) -> tuple:
    if not text or len(text.strip()) < 5:
        return text, "unknown"

    try:
        lang = detect(text)
    except LangDetectException:
        lang = "unknown"

    if lang == "en":
        return text, "en"

    try:
        translator = GoogleTranslator(source="auto", target="en")
        chunks = _split_into_chunks(text)
        translated_chunks = []
        for chunk in chunks:
            translated_chunk = translator.translate(chunk)
            translated_chunks.append(translated_chunk or chunk)
            if len(chunks) > 1:
                time.sleep(0.2)
        return " ".join(translated_chunks), lang

    except Exception as e:
        log.warning("Translation failed: %s", e)
        return text, lang


# STEP 5: Chrome Driver Setup
# This is the part that opens and configures the Chrome Browser. 
# The options make it look like a real browswer so Google Maps does not block it.

class GoogleMapsScraper:

    def __init__(self, headless: bool = True):
        self.driver = self._init_driver(headless)
        self.wait = WebDriverWait(self.driver, 10)

    def _init_driver(self, headless: bool) -> webdriver.Chrome:
        options = Options()
        if headless:
            options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)
        options.add_argument("--window-size=1920,1080")
        options.add_argument(
            "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        driver.execute_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        return driver


# STEP 6: Search for a venue on Google Maps
# Search for a venue on Google Maps using the search query from the CSV. Navigates to a URL centred on the OSM coordinates 
# so results are geographically biased toward the right area.
# Two scenarios can happen:
       # - Google returns a list of results → we click the first one
       # - Google lands directly on a place page → we're already there
# After landing on a place page, we do a simple name check:comparing the OSM name with the Google name. 
# If they don't match we log a warning but keep the result anyway — giving visibility into potential mismatches without discarding data. 
# Returns True if a place page was found, False otherwise.

    def search_venue(self, name: str, lat: float, lon: float, search_query: str = "") -> bool:

        query = search_query if search_query else f"{name} copenhagen"
        url = f"https://www.google.com/maps/search/{quote(query)}/@{lat},{lon},16z"
        
        try:
            self.driver.get(url)
        except Exception as e:
            log.warning("  ! Failed to load page for '%s': %s", name, e)
            return False
        
        time.sleep(random.uniform(2, 4))

        # Handle cookie consent if it appears
        try:
            consent_btn = self.driver.find_element(
                By.XPATH, '//button[contains(., "Accept all") or contains(., "Accepter alle")]'
            )
            consent_btn.click()
            time.sleep(1)
        except NoSuchElementException:
            pass

        # If it's a list, click the first result
        try:
            first_result = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "a.hfpxzc"))
            )
            first_result.click()
            time.sleep(random.uniform(2, 3))
        except TimeoutException:
            pass

        # Check if we landed on a place page
        try:
            WebDriverWait(self.driver, 5).until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, "div.fontHeadlineLarge, h1.DUwDvf")
                )
            )
        except TimeoutException:
            log.info("  x Could not find '%s' on Google Maps", name)
            return False

        # Name check — compare OSM name with Google name
        google_name = self.get_place_name()
        name_clean = name.lower().replace("'", "").replace("-", "").replace(" ", "")
        google_clean = google_name.lower().replace("'", "").replace("-", "").replace(" ", "")

        if name_clean not in google_clean and google_clean not in name_clean:
            log.warning("  ⚠ Name mismatch: OSM '%s' vs Google '%s' — keeping anyway",
                        name, google_name)

        return True


# STEP 7: Get the place name and rating. Extract place name and rating from the Google Maps page. 
# get_place name reads the venue name as Google knows it
# get_rating reads the overall star rating and total review count
# Both use CSS selectors to find the right HTML elements on the page. 
    def get_place_name(self) -> str:
        try:
            el = self.driver.find_element(
                By.CSS_SELECTOR, "h1.DUwDvf, div.fontHeadlineLarge"
            )
            return el.text.strip()
        except NoSuchElementException:
            return ""

    def get_rating(self) -> tuple:
        rating = None
        review_count = None

        try:
            rating_el = self.driver.find_element(
                By.CSS_SELECTOR, "div.F7nice span[aria-hidden='true']"
            )
            rating = float(rating_el.text.replace(",", "."))
        except (NoSuchElementException, ValueError):
            pass

        try:
            count_el = self.driver.find_element(
                By.CSS_SELECTOR, "div.F7nice span[aria-label]"
            )
            aria = count_el.get_attribute("aria-label") or ""
            count_str = "".join(c for c in aria if c.isdigit())
            if count_str:
                review_count = int(count_str)
        except NoSuchElementException:
            pass

        return rating, review_count


# STEP 8: Open the reviews tab and scroll to load reviews
    # Google Maps loads reviews lazily — they only appear as you scroll down.
    # open_reviews_tab clicks the Reviews button to switch to the reviews view.
    # _get_reviews_scrollable_panel finds the scrollable container that holds the reviews.
    # _scroll_reviews_to_load scrolls that container until we have enough reviews or 
    # the page stops loading new ones (stall detection after 3 consecutive no-progress scrolls).

    def open_reviews_tab(self) -> bool:
        try:
            reviews_tab = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable((
                    By.XPATH,
                    '//button[contains(@aria-label, "Reviews") or contains(@aria-label, "Anmeldelser")]'
                ))
            )
            reviews_tab.click()
            time.sleep(random.uniform(2, 3))
            return True
        except TimeoutException:
            return False

    def _get_reviews_scrollable_panel(self):
        candidates = self.driver.find_elements(
            By.CSS_SELECTOR, "div.m6QErb[tabindex='-1'], div.m6QErb.DxyBCb"
        )
        panel = None
        for el in candidates:
            if panel is None or el.size["height"] > panel.size["height"]:
                panel = el
        return panel

    def _scroll_reviews_to_load(self, max_reviews: int, max_scrolls: int = 30) -> None:
        panel = self._get_reviews_scrollable_panel()
        if panel is None:
            log.info("  ! Could not locate scrollable reviews panel — no scrolling")
            return

        prev_count = 0
        stall_streak = 0
        max_stalls = 3

        for scroll_num in range(1, max_scrolls + 1):
            current_count = len(self.driver.find_elements(By.CSS_SELECTOR, "div.jftiEf"))

            if current_count >= max_reviews:
                log.info("  ~ %d reviews loaded after %d scroll(s) — target reached",
                         current_count, scroll_num - 1)
                break

            if current_count == prev_count:
                stall_streak += 1
                if stall_streak >= max_stalls:
                    log.info("  ~ Stalled at %d reviews after %d stalled scroll(s) — stopping",
                             current_count, max_stalls)
                    break
            else:
                stall_streak = 0

            prev_count = current_count

            self.driver.execute_script(
                "arguments[0].scrollTop = arguments[0].scrollHeight;", panel
            )
            time.sleep(random.uniform(1.2, 2.0))

# STEP 9: Scrape reviews from the place page
    # This method orchestrates the full review extraction:
    # 1. Opens the reviews tab
    # 2. Waits for the first reviews to appear
    # 3. Scrolls to load enough reviews
    # 4. Expands "More" buttons to get full review text
    # 5. Extracts author, star rating, text and time from each review card
    # CSS selectors target specific Google Maps HTML elements:
    #   div.d4r55  — author name
    #   span.kvMYJc — star rating (read from aria-label)
    #   span.wiI7pd — review text
    #   span.rsqaWe — review time

    def scrape_reviews(self, max_reviews: int = 30) -> list[dict]:
        reviews = []

        if not self.open_reviews_tab():
            log.info("  ! Could not open reviews tab")
            return reviews

        try:
            WebDriverWait(self.driver, 8).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "div.jftiEf"))
            )
        except TimeoutException:
            log.info("  ! No reviews loaded")
            return reviews

        self._scroll_reviews_to_load(max_reviews)

        # Expand all "More" buttons so we get full review text
        try:
            more_buttons = self.driver.find_elements(By.CSS_SELECTOR, "button.w8nwRe")
            for btn in more_buttons[:max_reviews]:
                try:
                    self.driver.execute_script("arguments[0].click();", btn)
                    time.sleep(0.3)
                except Exception:
                    pass
        except Exception:
            pass

        review_elements = self.driver.find_elements(
            By.CSS_SELECTOR, "div.jftiEf"
        )[:max_reviews]

        for el in review_elements:
            review = {"author": "", "rating": None, "text": "", "time": ""}

            try:
                review["author"] = el.find_element(
                    By.CSS_SELECTOR, "div.d4r55"
                ).text.strip()
            except NoSuchElementException:
                pass

            try:
                stars_el = el.find_element(By.CSS_SELECTOR, "span.kvMYJc")
                aria = stars_el.get_attribute("aria-label") or ""
                stars_str = "".join(c for c in aria if c.isdigit() or c == ".")
                if stars_str:
                    review["rating"] = float(stars_str[0])
            except (NoSuchElementException, ValueError, IndexError):
                pass

            try:
                review["text"] = el.find_element(
                    By.CSS_SELECTOR, "span.wiI7pd"
                ).text.strip()
            except NoSuchElementException:
                pass

            try:
                review["time"] = el.find_element(
                    By.CSS_SELECTOR, "span.rsqaWe"
                ).text.strip()
            except NoSuchElementException:
                pass

            if review["text"] or review["rating"]:
                reviews.append(review)

        return reviews


# STEP 10: Enrich a single venue
    # This is the main method that orchestrates the full scraping pipeline for one venue:
    # 1. Search for the venue on Google Maps using the search query
    # 2. If found, extract the Google name and rating
    # 3. Scrape up to max_reviews reviews
    # 4. Translate each review to English if needed
    # 5. Store everything in the venue object
    # If the venue is not found on Google Maps, we skip it and move on.

    def enrich(self, venue: EnrichedVenue, max_reviews: int = 30) -> None:
        try:
            lat, lon = float(venue.lat), float(venue.lon)
        except ValueError:
            log.warning("Bad coordinates for '%s', skipping", venue.name)
            return

        found = self.search_venue(venue.name, lat, lon, search_query=venue.search_query)
        if not found:
            return

        venue.google_name = self.get_place_name()
        venue.google_rating, venue.google_review_count = self.get_rating()

        raw_reviews = self.scrape_reviews(max_reviews)

        for r in raw_reviews:
            text = r.get("text", "")
            translated, lang = translate_to_english(text)
            venue.google_reviews.append(Review(
                author=r.get("author", ""),
                rating=r.get("rating"),
                text=text,
                text_translated=translated,
                original_language=lang,
                time=r.get("time", ""),
            ))

        log.info("  + '%s' matched as '%s' — rating: %s, reviews scraped: %d",
                 venue.name,
                 venue.google_name or "?",
                 venue.google_rating or "N/A",
                 len(venue.google_reviews))

    def close(self):
        self.driver.quit()


# STEP 11: Load venues from CSV
# Reads the input CSV and converts each row into an EnrichedVenue object.
# Uses row.get() with a default empty string so missing columns don't crash the scraper.

def load_venues(path: str) -> list:
    venues = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            venues.append(EnrichedVenue(
                osm_element=row.get("osm_element", ""),
                venue_id=row.get("venue_id", ""),
                name=row.get("name", ""),
                venue_type=row.get("venue_type", ""),
                lat=row.get("lat", ""),
                lon=row.get("lon", ""),
                website=row.get("website", ""),
                opening_hours=row.get("opening_hours", ""),
                source=row.get("source", ""),
                search_name=row.get("search_name", ""),
                search_query=row.get("search_query", ""),
                district=row.get("district", ""),
            ))
    log.info("Loaded %d venues from %s", len(venues), path)
    return venues


# STEP 12: Write output files
# Three output formats are produced:
# - venues_enriched.csv  : one row per venue, reviews stored as a JSON string — good for overview
# - venues_enriched.json : nested JSON with reviews as an array — good for programmatic access
# - venues_reviews.csv   : one row per review (long format) — best for NLP and LLM processing

def write_venues_csv(venues: list, path: str) -> None:
    fields = [
        "osm_element", "venue_id", "name", "venue_type", "lat", "lon",
        "website", "opening_hours", "source", "search_name", "search_query",
        "district", "google_name", "google_rating", "google_review_count", "google_reviews",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for v in venues:
            writer.writerow({
                "osm_element": v.osm_element,
                "venue_id": v.venue_id,
                "name": v.name,
                "venue_type": v.venue_type,
                "lat": v.lat,
                "lon": v.lon,
                "website": v.website,
                "opening_hours": v.opening_hours,
                "source": v.source,
                "search_name": v.search_name,
                "search_query": v.search_query,
                "district": v.district,
                "google_name": v.google_name,
                "google_rating": v.google_rating,
                "google_review_count": v.google_review_count,
                "google_reviews": json.dumps(
                    [asdict(r) for r in v.google_reviews], ensure_ascii=False
                ),
            })
    log.info("Wrote venues CSV -> %s", path)


def write_venues_json(venues: list, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump([asdict(v) for v in venues], f, ensure_ascii=False, indent=2)
    log.info("Wrote venues JSON -> %s", path)


def write_reviews_csv(venues: list, path: str) -> None:
    fields = [
        "venue_id", "venue_name", "venue_type", "district", "lat", "lon",
        "google_name", "google_rating", "google_review_count",
        "review_author", "review_rating",
        "review_text", "review_text_translated",
        "review_original_language", "review_time",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for v in venues:
            for review in v.google_reviews:
                writer.writerow({
                    "venue_id": v.venue_id,
                    "venue_name": v.name,
                    "venue_type": v.venue_type,
                    "district": v.district,
                    "lat": v.lat,
                    "lon": v.lon,
                    "google_name": v.google_name,
                    "google_rating": v.google_rating,
                    "google_review_count": v.google_review_count,
                    "review_author": review.author,
                    "review_rating": review.rating,
                    "review_text": review.text,
                    "review_text_translated": review.text_translated,
                    "review_original_language": review.original_language,
                    "review_time": review.time,
                })
    log.info("Wrote reviews long-format CSV -> %s", path)


# STEP 13: Main function
# Entry point of the script. Parses command line arguments and orchestrates the full pipeline:
# 1. Load venues from the input CSV
# 2. Optionally limit to first N venues (--limit) or resume from a specific venue (--start-from)
# 3. Run the scraper for each venue
# 4. Save results to output files — even if the script crashes mid-run (finally block)
# 5. Print a summary of matched venues, reviews scraped and reviews translated

def main():
    parser = argparse.ArgumentParser(
        description="Scrape Google Maps reviews for Copenhagen venues."
    )
    parser.add_argument("--input",       required=True, help="Path to input venues CSV")
    parser.add_argument("--output-dir",  default=".",   help="Directory for output files")
    parser.add_argument("--limit",       type=int,      help="Process only first N venues")
    parser.add_argument("--start-from",  type=int, default=1,
                        help="Resume from venue number N (1-based, use after a crash)")
    parser.add_argument("--max-reviews", type=int, default=30,
                        help="Max reviews to scrape per venue (default: 30)")
    parser.add_argument("--no-headless", action="store_true",
                        help="Show browser window (useful for debugging)")
    parser.add_argument("--delay",       type=float, default=3.0,
                        help="Base delay in seconds between venues (default: 3.0)")
    args = parser.parse_args()

    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    venues = load_venues(args.input)
    if args.limit:
        venues = venues[:args.limit]
        log.info("Limited to first %d venues", args.limit)

    if args.start_from > 1:
        venues = venues[args.start_from - 1:]
        log.info("Resuming from venue %d", args.start_from)

    scraper = GoogleMapsScraper(headless=not args.no_headless)

    try:
        for i, venue in enumerate(venues, 1):
            log.info("[%d/%d] %s", i, len(venues), venue.name)
            scraper.enrich(venue, max_reviews=args.max_reviews)
            delay = args.delay + random.uniform(0, 2)
            time.sleep(delay)
    finally:
        scraper.close()

        # Always save output — even if we crashed mid-run
        log.info("Saving results collected so far...")
        write_venues_csv(venues,  str(out / "venues_enriched.csv"))
        write_venues_json(venues, str(out / "venues_enriched.json"))
        write_reviews_csv(venues, str(out / "venues_reviews.csv"))

        matched = sum(1 for v in venues if v.google_name)
        total_reviews = sum(len(v.google_reviews) for v in venues)
        translated = sum(
            1 for v in venues
            for r in v.google_reviews
            if r.original_language not in ("en", "unknown")
        )
        log.info("-" * 50)
        log.info("Matched:           %d / %d venues", matched, len(venues))
        log.info("Reviews scraped:   %d", total_reviews)
        log.info("Reviews translated: %d", translated)
        log.info("Output dir:        %s/", out)


if __name__ == "__main__":
    main()