"""
config.py
---------
All constants, headers, and environment-based settings.
"""

import os
from pathlib import Path

# ── Zillow endpoints ──────────────────────────────────────────────────────────
ZILLOW_BASE      = "https://www.zillow.com"
AUTOCOMPLETE_URL = "https://www.zillow.com/search/address-suggestions"
GRAPHQL_URL      = "https://www.zillow.com/graphql/"

# ── Optional ScraperAPI key (set via environment variable) ────────────────────
# Get a free key at scraperapi.com (1,000 calls/month free)
# Usage: export SCRAPER_API_KEY="your_key_here"
SCRAPER_API_KEY = os.environ.get("SCRAPER_API_KEY", "")

# ── Playwright persistent profile ─────────────────────────────────────────────
# Saves session cookies so CAPTCHA only needs to be solved once (~7 day lifetime)
PROFILE_DIR = Path(__file__).parent.parent / ".zillow_browser_profile"

# ── Request headers ───────────────────────────────────────────────────────────
HEADERS_BASE = {
    "Accept-Language":           "en-US,en;q=0.9",
    "Accept-Encoding":           "gzip, deflate, br",
    "Connection":                "keep-alive",
    "Sec-Ch-Ua":                 '"Google Chrome";v="124", "Chromium";v="124", "Not-A.Brand";v="99"',
    "Sec-Ch-Ua-Mobile":          "?0",
    "Sec-Ch-Ua-Platform":        '"macOS"',
    "Sec-Fetch-Dest":            "document",
    "Sec-Fetch-Mode":            "navigate",
    "Sec-Fetch-Site":            "none",
    "Sec-Fetch-User":            "?1",
    "Upgrade-Insecure-Requests": "1",
}

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

# ── GraphQL query ─────────────────────────────────────────────────────────────
GRAPHQL_QUERY = """
query PropertyQuery($zpid: ID!) {
  property(zpid: $zpid) {
    zpid
    zestimate
    rentZestimate
    address { streetAddress city state zipcode }
  }
}
"""
