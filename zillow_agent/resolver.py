"""
resolver.py
-----------
Resolves a US property address to a Zillow Property ID (ZPID).

ZPID is the internal numeric ID Zillow uses for every property.
Knowing the ZPID lets the agent build a direct property URL instead
of relying on the search page, making all downstream steps more reliable.

Two methods tried in order:
  A. Zillow autocomplete API  — fast, but fails when IP is rate-limited
  B. Search results page scrape — slower fallback, works more broadly
"""

import re
import json
import logging
import random
from typing import Optional
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from .config import ZILLOW_BASE, AUTOCOMPLETE_URL, USER_AGENTS
from .fetcher import fetch_via_scraperapi

log = logging.getLogger(__name__)


def _random_ua() -> str:
    return random.choice(USER_AGENTS)


def _extract_zpid_from_url(url: str) -> str:
    m = re.search(r"/(\d+)_zpid", url)
    return m.group(1) if m else ""


def resolve_via_autocomplete(address: str, session: requests.Session) -> Optional[str]:
    """Method A: Zillow's autocomplete/address-suggestions API."""
    log.info("ZPID method A (autocomplete): %s", address)
    params  = {"q": address, "resultTypes": "allHomes", "sectionTypes": "allHomes"}
    headers = {"Accept": "application/json", "Referer": "https://www.zillow.com/",
               "User-Agent": _random_ua()}
    try:
        r = session.get(AUTOCOMPLETE_URL, params=params, headers=headers, timeout=10)
        r.raise_for_status()
        results = r.json().get("results", [])
        if not results:
            return None
        top  = results[0]
        zpid = (str(top.get("metaData", {}).get("zpid", ""))
                or _extract_zpid_from_url(top.get("url", "")))
        if zpid:
            log.info("  ZPID resolved (autocomplete): %s", zpid)
        return zpid or None
    except Exception as e:
        log.warning("  Autocomplete failed: %s", e)
        return None


def resolve_via_search_page(address: str, session: requests.Session) -> Optional[str]:
    """
    Method B: Fetch Zillow's search results page and extract the ZPID
    from the first result. Catches addresses that autocomplete misses
    (off-market homes in smaller markets).
    """
    log.info("ZPID method B (search page): %s", address)
    search_url = f"{ZILLOW_BASE}/homes/{quote_plus(address)}_rb/"

    # Try ScraperAPI first if available
    html = fetch_via_scraperapi(search_url)

    if not html:
        headers = {"Accept": "text/html,*/*;q=0.8",
                   "Referer": "https://www.google.com/", "User-Agent": _random_ua()}
        try:
            r = session.get(search_url, headers=headers, timeout=15, allow_redirects=True)
            if r.status_code == 200:
                html = r.text
                # Check if Zillow redirected directly to a property page
                zpid = _extract_zpid_from_url(r.url)
                if zpid:
                    log.info("  ZPID resolved (redirect): %s", zpid)
                    return zpid
            else:
                log.warning("  Search page HTTP %s", r.status_code)
                return None
        except Exception as e:
            log.warning("  Search page failed: %s", e)
            return None

    if not html:
        return None

    # Try parsing __NEXT_DATA__ from the search results page
    soup = BeautifulSoup(html, "html.parser")
    tag  = soup.find("script", {"id": "__NEXT_DATA__"})
    if tag:
        try:
            zpid = _zpid_from_search_data(json.loads(tag.string))
            if zpid:
                log.info("  ZPID resolved (__NEXT_DATA__): %s", zpid)
                return zpid
        except Exception:
            pass

    # Last resort: scan all homedetails hrefs on the page
    for a in soup.find_all("a", href=re.compile(r"/homedetails/")):
        zpid = _extract_zpid_from_url(a["href"])
        if zpid:
            log.info("  ZPID resolved (href scan): %s", zpid)
            return zpid

    log.warning("  No ZPID found on search page.")
    return None


def _zpid_from_search_data(data: dict) -> Optional[str]:
    """Extract ZPID of the first search result from Next.js page data."""
    try:
        results = (data.get("props", {}).get("pageProps", {})
                       .get("searchPageState", {}).get("cat1", {})
                       .get("searchResults", {}).get("listResults", []))
        if results:
            zpid = str(results[0].get("zpid", ""))
            return zpid if zpid else None
    except Exception:
        pass
    return _recursive_find(data, "zpid")


def _recursive_find(obj, key: str, _depth: int = 0) -> Optional[str]:
    """Return the first value found for `key` anywhere in a nested dict/list."""
    if _depth > 15:
        return None
    if isinstance(obj, dict):
        if key in obj and obj[key]:
            return str(obj[key])
        for v in obj.values():
            result = _recursive_find(v, key, _depth + 1)
            if result:
                return result
    elif isinstance(obj, list):
        for item in obj:
            result = _recursive_find(item, key, _depth + 1)
            if result:
                return result
    return None


def resolve_zpid(address: str, session: requests.Session) -> Optional[str]:
    """Try autocomplete first, then fall back to search page scraping."""
    zpid = resolve_via_autocomplete(address, session)
    if zpid:
        return zpid
    return resolve_via_search_page(address, session)


def build_property_url(address: str, zpid: Optional[str] = None) -> str:
    """Construct a Zillow property URL. ZPID-based URLs are more reliable."""
    if zpid:
        slug = re.sub(r"[^a-z0-9]+", "-", address.lower()).strip("-")
        return f"{ZILLOW_BASE}/homedetails/{slug}/{zpid}_zpid/"
    return f"{ZILLOW_BASE}/homes/{quote_plus(address)}_rb/"
