"""
browser.py
----------
Playwright-based strategy using real Chrome and a persistent browser profile.

Why this is needed:
  Zillow uses DataDome bot detection which checks the TLS fingerprint of the
  connecting browser. Playwright's bundled Chromium has a different TLS
  fingerprint than real Chrome and gets blocked. Using channel="chrome" launches
  your actual Chrome installation which passes the check.

Why persistent profile:
  After solving a CAPTCHA once, Zillow sets a session cookie valid for ~7 days.
  The persistent profile saves this to disk so future runs skip the CAPTCHA.
"""

import time
import random
import logging
from typing import Optional
from urllib.parse import quote_plus

from .config import ZILLOW_BASE, PROFILE_DIR, USER_AGENTS
from .extractor import extract_from_next_data, extract_from_regex

log = logging.getLogger(__name__)

# Stealth JS injected before any page code runs
STEALTH_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'plugins', { get: () => [
    { name: 'Chrome PDF Plugin' },
    { name: 'Chrome PDF Viewer' },
    { name: 'Native Client' },
]});
Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
window.chrome = { app: { isInstalled: false }, runtime: { id: undefined } };
const origQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (p) =>
    p.name === 'notifications'
        ? Promise.resolve({ state: Notification.permission })
        : origQuery(p);
"""


def _random_ua() -> str:
    return random.choice(USER_AGENTS)


def _simulate_human(page) -> None:
    """
    Mimic realistic browsing behaviour to pass behavioural fingerprinting.
    DataDome and Imperva track mouse trajectories, scroll patterns, and
    click timing to distinguish bots from real users.
    """
    try:
        vw = page.viewport_size.get("width", 1440)
        vh = page.viewport_size.get("height", 900)

        for _ in range(random.randint(3, 5)):
            page.mouse.move(random.randint(100, vw - 100), random.randint(100, vh - 100))
            time.sleep(random.uniform(0.05, 0.2))

        for _ in range(random.randint(3, 6)):
            page.mouse.wheel(0, random.randint(80, 200))
            time.sleep(random.uniform(0.15, 0.4))

        time.sleep(random.uniform(0.4, 0.9))
        page.mouse.wheel(0, -random.randint(100, 300))
        time.sleep(random.uniform(0.2, 0.5))
    except Exception:
        pass


def _safe_content(page, timeout: int = 10) -> Optional[str]:
    """
    Read page content safely after waiting for navigation to fully settle.
    Without this wait, calling page.content() mid-redirect (e.g. during a
    DataDome challenge) causes a Playwright crash.
    """
    try:
        page.wait_for_load_state("domcontentloaded", timeout=timeout * 1000)
        time.sleep(random.uniform(1.0, 2.0))
        return page.content()
    except Exception as e:
        log.debug("_safe_content wait error: %s", e)
        try:
            return page.content()
        except Exception:
            return None


def _handle_captcha(page) -> bool:
    """
    Detect a DataDome "Press & Hold" CAPTCHA and wait up to 90 seconds
    for the user to solve it manually in the open browser window.
    Returns True once the CAPTCHA is cleared.
    """
    try:
        html = page.content()
        if "press" in html.lower() and "hold" in html.lower():
            log.warning("=" * 60)
            log.warning("CAPTCHA detected — solve it in the browser window.")
            log.warning("Waiting up to 90 seconds...")
            log.warning("=" * 60)
            for _ in range(45):   # 45 × 2s = 90s
                time.sleep(2)
                try:
                    current = page.content()
                    if "press" not in current.lower() or "hold" not in current.lower():
                        log.info("CAPTCHA solved — continuing.")
                        time.sleep(2)
                        return True
                except Exception:
                    pass
            log.warning("Timed out waiting for CAPTCHA.")
    except Exception:
        pass
    return False


def _launch_context(p):
    """
    Launch a persistent browser context.
    Tries real Chrome first (correct TLS fingerprint for DataDome),
    falls back to bundled Chromium if Chrome isn't installed.
    """
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    common_args = {
        "user_data_dir": str(PROFILE_DIR),
        "headless":      False,
        "args": [
            "--disable-blink-features=AutomationControlled",
            "--no-first-run",
            "--disable-infobars",
            "--window-size=1440,900",
        ],
        "viewport":     {"width": 1440, "height": 900},
        "user_agent":   _random_ua(),
        "locale":       "en-US",
        "timezone_id":  "America/Chicago",
    }
    try:
        log.info("Launching real Chrome (channel='chrome')...")
        return p.chromium.launch_persistent_context(channel="chrome", **common_args)
    except Exception as e:
        log.warning("Real Chrome not found (%s) — falling back to bundled Chromium.", e)
        return p.chromium.launch_persistent_context(**common_args)


def fetch_zestimate_via_browser(url: str, address: str) -> Optional[int]:
    """
    Full browser-based Zestimate extraction.

    Attempt order:
      1. Direct property URL
      2. Zillow search results page → click first result card
    """
    log.info("Strategy 4 – Playwright browser: %s", url)

    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
    except ImportError:
        log.error("Playwright not installed. Run: pip install playwright && playwright install chrome")
        return None

    with sync_playwright() as p:
        context = _launch_context(p)
        context.add_init_script(STEALTH_SCRIPT)

        page = context.new_page()
        # Don't block images — DataDome checks that resources load normally
        page.route("**/*.{mp4,mp3,ogg,webm}", lambda r: r.abort())

        try:
            # ── Attempt 1: direct property URL ────────────────────────────
            log.info("  Loading property page...")
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=35_000)
            except Exception as e:
                log.debug("  goto error: %s", e)

            time.sleep(random.uniform(3.0, 5.0))
            _handle_captcha(page)
            _simulate_human(page)

            try:
                page.wait_for_selector("text=Zestimate", timeout=10_000)
            except PWTimeout:
                pass

            html = _safe_content(page)
            if html:
                z = extract_from_next_data(html, address) or extract_from_regex(html)
                if z:
                    return z

            # ── Attempt 2: search results page → click first card ─────────
            log.info("  Trying search results page...")
            search_url = f"{ZILLOW_BASE}/homes/{quote_plus(address)}_rb/"
            try:
                page.goto(search_url, wait_until="domcontentloaded", timeout=30_000)
            except Exception:
                pass

            time.sleep(random.uniform(2.5, 4.0))
            _handle_captcha(page)
            _simulate_human(page)

            try:
                first_card = page.locator("article, [data-test='property-card']").first
                first_card.click(timeout=5_000)
                page.wait_for_load_state("domcontentloaded", timeout=20_000)
                time.sleep(random.uniform(2.5, 3.5))
                _handle_captcha(page)
                try:
                    page.wait_for_selector("text=Zestimate", timeout=10_000)
                except PWTimeout:
                    pass
            except Exception:
                pass

            html = _safe_content(page)
            if html:
                return extract_from_next_data(html, address) or extract_from_regex(html)

            return None

        finally:
            context.close()
