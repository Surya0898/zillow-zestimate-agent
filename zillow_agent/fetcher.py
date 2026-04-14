"""
fetcher.py
----------
Fetches raw HTML from a Zillow URL.

Two methods:
  - fetch_via_scraperapi(): routes through residential IPs, bypasses DataDome
  - fetch_page_html():      plain requests with retry logic
"""

import random
import logging
from typing import Optional
from urllib.parse import urlencode

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from .config import HEADERS_BASE, USER_AGENTS, SCRAPER_API_KEY

log = logging.getLogger(__name__)


def random_ua() -> str:
    return random.choice(USER_AGENTS)


def new_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({**HEADERS_BASE, "User-Agent": random_ua()})
    return s


def fetch_via_scraperapi(url: str) -> Optional[str]:
    """
    Route the request through ScraperAPI's residential proxy network.
    Handles DataDome/Imperva/PerimeterX bypassing automatically.

    Requires SCRAPER_API_KEY environment variable to be set.
    Free tier: 1,000 calls/month at scraperapi.com
    """
    if not SCRAPER_API_KEY:
        return None

    log.info("Fetching via ScraperAPI: %s", url)
    api_url = "https://api.scraperapi.com/?" + urlencode({
        "api_key": SCRAPER_API_KEY,
        "url":     url,
        "render":  "true",
        "premium": "true",
    })
    try:
        r = requests.get(api_url, timeout=60)
        if r.status_code == 200:
            log.info("ScraperAPI success (%d bytes)", len(r.text))
            return r.text
        log.warning("ScraperAPI returned HTTP %s", r.status_code)
        return None
    except Exception as e:
        log.warning("ScraperAPI error: %s", e)
        return None


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=8),
    retry=retry_if_exception_type(requests.HTTPError),
    reraise=False,
)
def fetch_page_html(url: str, session: requests.Session) -> Optional[str]:
    """
    Fetch a Zillow page using plain requests.
    Retries up to 3 times on HTTP errors with exponential back-off.
    """
    headers = {
        "Accept":     "text/html,application/xhtml+xml,*/*;q=0.8",
        "Referer":    "https://www.google.com/",
        "User-Agent": random_ua(),
    }
    try:
        r = session.get(url, headers=headers, timeout=15, allow_redirects=True)
        if r.status_code == 200:
            return r.text
        if r.status_code in (403, 429):
            log.warning("Blocked (HTTP %s) on plain fetch.", r.status_code)
            return None
        r.raise_for_status()
    except requests.exceptions.ProxyError:
        log.warning("ProxyError on HTML fetch.")
    except requests.exceptions.ConnectionError as e:
        log.warning("ConnectionError: %s", e)
    return None
