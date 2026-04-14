"""
extractor.py
------------
Extracts the Zestimate value from HTML or via Zillow's GraphQL API.

Three extraction methods:
  1. __NEXT_DATA__ JSON: Zillow's Next.js frontend embeds all property data
     in a <script id="__NEXT_DATA__"> tag — fastest and most accurate.
  2. Regex: fallback scan of raw HTML for "$xxx,xxx Zestimate" patterns.
  3. GraphQL: Zillow's internal undocumented API endpoint.
"""

import re
import json
import random
import logging
from typing import Optional

import requests
from bs4 import BeautifulSoup

from .config import GRAPHQL_URL, GRAPHQL_QUERY, USER_AGENTS
from .validator import address_matches

log = logging.getLogger(__name__)


def _random_ua() -> str:
    return random.choice(USER_AGENTS)


# ── __NEXT_DATA__ extraction ──────────────────────────────────────────────────

def extract_from_next_data(html: str, input_address: str = "") -> Optional[int]:
    """
    Parse the __NEXT_DATA__ JSON blob embedded in the page and return the
    Zestimate. Validates the returned address against input_address to prevent
    Zillow's nearest-match fallback from returning the wrong property's value.
    """
    try:
        soup = BeautifulSoup(html, "html.parser")
        tag  = soup.find("script", {"id": "__NEXT_DATA__"})
        if not tag:
            log.debug("__NEXT_DATA__ tag not found in HTML.")
            return None

        data       = json.loads(tag.string)
        page_props = data.get("props", {}).get("pageProps", {})

        # Path 1: gdpClientCache (classic property detail page layout)
        cache = (page_props.get("componentProps", {}).get("gdpClientCache")
                 or page_props.get("gdpClientCache"))
        if isinstance(cache, str):
            try:
                cache = json.loads(cache)
            except Exception:
                cache = None
        if isinstance(cache, dict):
            for val in cache.values():
                if isinstance(val, dict):
                    prop = val.get("property") or val
                    z    = prop.get("zestimate")
                    if z:
                        if input_address and not address_matches(prop.get("address", {}), input_address):
                            return None
                        return int(z)

        # Path 2: initialData (newer Zillow Next.js layout)
        initial = page_props.get("initialData", {})
        for home_key in ("home", "building"):
            home = initial.get(home_key, {})
            z    = (home.get("homeValuation", {}).get("zestimate", {}).get("amount")
                    or home.get("zestimate"))
            if z:
                if input_address and not address_matches(home.get("address", {}), input_address):
                    return None
                return int(z)

        # Path 3: search result list (when page is a search results page)
        try:
            results = (page_props.get("searchPageState", {}).get("cat1", {})
                                 .get("searchResults", {}).get("listResults", []))
            for result in results:
                z        = result.get("zestimate")
                addr_str = result.get("address", "") or result.get("addressStreet", "")
                if not z:
                    continue
                if input_address and not address_matches({"streetAddress": addr_str}, input_address):
                    log.debug("Skipping result '%s' — address mismatch.", addr_str)
                    continue
                return int(z)
        except Exception:
            pass

        # Path 4: exhaustive recursive scan (catches any future layout changes)
        z = _recursive_find_zestimate(data)
        if z:
            return int(z)

        log.debug("Zestimate not found in __NEXT_DATA__.")
        return None

    except Exception as e:
        log.debug("__NEXT_DATA__ parse error: %s", e)
        return None


def _recursive_find_zestimate(obj, _depth: int = 0) -> Optional[int]:
    """Walk the entire JSON tree looking for any 'zestimate' key with a numeric value."""
    if _depth > 20:
        return None
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() == "zestimate":
                if isinstance(v, (int, float)) and v > 1000:
                    return int(v)
                if isinstance(v, dict):
                    amt = v.get("amount") or v.get("value")
                    if amt and isinstance(amt, (int, float)) and amt > 1000:
                        return int(amt)
        for v in obj.values():
            result = _recursive_find_zestimate(v, _depth + 1)
            if result:
                return result
    elif isinstance(obj, list):
        for item in obj:
            result = _recursive_find_zestimate(item, _depth + 1)
            if result:
                return result
    return None


# ── Regex extraction ──────────────────────────────────────────────────────────

def extract_from_regex(html: str) -> Optional[int]:
    """Scan raw HTML text for Zestimate dollar value patterns."""
    patterns = [
        r'\$[\d,]+(?=\s*Zestimate)',
        r'"zestimate"\s*:\s*(\d{5,})',
        r'"zestimate":\{"amount":(\d{5,})',
        r'zestimateLow.*?"amount":(\d{5,})',
    ]
    for pat in patterns:
        m = re.search(pat, html, re.IGNORECASE)
        if m:
            raw = m.group(0) if m.lastindex is None else m.group(1)
            num = re.sub(r"[^\d]", "", raw)
            if num and int(num) > 1000:
                return int(num)
    return None


# ── GraphQL extraction ────────────────────────────────────────────────────────

def extract_from_graphql(zpid: str, session: requests.Session) -> Optional[int]:
    """
    Query Zillow's internal (undocumented) GraphQL endpoint directly.
    Sometimes succeeds even when the HTML endpoint returns 403.
    """
    log.info("Trying GraphQL extraction (zpid=%s)", zpid)
    payload = {
        "operationName": "PropertyQuery",
        "variables":     {"zpid": zpid},
        "query":         GRAPHQL_QUERY,
    }
    headers = {
        "Content-Type": "application/json",
        "Accept":       "*/*",
        "Origin":       "https://www.zillow.com",
        "Referer":      f"https://www.zillow.com/homedetails/{zpid}_zpid/",
        "User-Agent":   _random_ua(),
        "X-Zillow-Hk":  "0",
    }
    try:
        r = session.post(GRAPHQL_URL, json=payload, headers=headers, timeout=15)
        if r.status_code != 200:
            log.warning("  GraphQL HTTP %s", r.status_code)
            return None
        z = r.json().get("data", {}).get("property", {}).get("zestimate")
        return int(z) if z else None
    except Exception as e:
        log.warning("  GraphQL error: %s", e)
        return None
