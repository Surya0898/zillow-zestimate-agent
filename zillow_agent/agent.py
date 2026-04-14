"""
agent.py
--------
ZillowEstimateAgent — the main orchestrator.

Coordinates all strategies in order and returns the first successful result.
This is the only class consumers of this library need to interact with.
"""

import time
import random
import logging
from typing import Optional

import requests

from .config import SCRAPER_API_KEY
from .fetcher import new_session, fetch_via_scraperapi, fetch_page_html
from .resolver import resolve_zpid, build_property_url
from .extractor import extract_from_next_data, extract_from_regex, extract_from_graphql
from .browser import fetch_zestimate_via_browser

log = logging.getLogger(__name__)


def _human_delay(lo: float = 0.8, hi: float = 2.5) -> None:
    time.sleep(random.uniform(lo, hi))


class ZillowEstimateAgent:
    """
    Fetches the current Zestimate for a US property address.

    Tries multiple strategies in order, stopping at the first success:
      1. ScraperAPI (if SCRAPER_API_KEY is set) — bypasses bot detection
      2. Plain HTTP requests + __NEXT_DATA__ JSON parsing
      3. Zillow's internal GraphQL endpoint
      4. Playwright with real Chrome (last resort, may show CAPTCHA once)

    Usage:
        agent = ZillowEstimateAgent()
        result = agent.get_zestimate("1401 Ivywood Dr, Springfield, IL 62704")
        print(result["formatted"])  # "$273,100"

    Returns a dict with keys: address, zestimate (int), formatted (str), source (str)
    Raises ValueError if no Zestimate can be found.
    """

    def __init__(self, verbose: bool = False):
        if verbose:
            logging.getLogger("zillow_agent").setLevel(logging.DEBUG)
        self._session: requests.Session = new_session()

    def get_zestimate(self, address: str) -> dict:
        address = address.strip()

        log.info("=" * 60)
        log.info("Looking up Zestimate for: %s", address)
        log.info("=" * 60)

        if SCRAPER_API_KEY:
            log.info("ScraperAPI key detected — using as primary fetch method.")
        else:
            log.info("No SCRAPER_API_KEY — using plain requests (may hit bot detection).")

        # ── Step 1: Resolve ZPID ───────────────────────────────────────────
        zpid = resolve_zpid(address, self._session)
        _human_delay()

        # ── Step 2: Fetch HTML and extract Zestimate ───────────────────────
        prop_url = build_property_url(address, zpid)
        log.info("Fetching: %s", prop_url)

        html = fetch_via_scraperapi(prop_url) if SCRAPER_API_KEY else None
        if not html:
            html = fetch_page_html(prop_url, self._session)

        _human_delay(0.5, 1.5)

        if html:
            z = extract_from_next_data(html, address)
            if z:
                src = "ScraperAPI/__NEXT_DATA__" if SCRAPER_API_KEY else "HTML/__NEXT_DATA__"
                return self._build_result(address, z, src)

            z = extract_from_regex(html)
            if z:
                src = "ScraperAPI/regex" if SCRAPER_API_KEY else "HTML/regex"
                return self._build_result(address, z, src)

        # ── Step 3: GraphQL ────────────────────────────────────────────────
        if zpid:
            z = extract_from_graphql(zpid, self._session)
            if z:
                return self._build_result(address, z, "GraphQL")
            _human_delay()

        # ── Step 4: Playwright browser ─────────────────────────────────────
        z = fetch_zestimate_via_browser(prop_url, address)
        if z:
            return self._build_result(address, z, "Playwright")

        raise ValueError(
            f"Could not retrieve Zestimate for '{address}'.\n"
            "Possible reasons:\n"
            "  - Zillow has no Zestimate for this property\n"
            "  - Address not found — check spelling or include city/state/zip\n"
            "  - Bot detection is active — wait a few minutes and retry\n"
            "Run with -v for detailed per-strategy logs."
        )

    @staticmethod
    def _build_result(address: str, zestimate: int, source: str) -> dict:
        formatted = f"${zestimate:,}"
        log.info("Zestimate: %s  (via %s)", formatted, source)
        return {
            "address":   address,
            "zestimate": zestimate,
            "formatted": formatted,
            "source":    source,
        }
