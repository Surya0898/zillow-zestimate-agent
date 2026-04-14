# Zillow Zestimate Agent

A Python agent that fetches the current Zestimate for any US property address — the exact value shown on Zillow's website.

---

## Architecture

The project follows a **Layered Architecture** where each file has one clear responsibility:

```
main.py           → CLI entry point
zillow_agent/
├── agent.py      → Orchestrator — coordinates all strategies
├── config.py     → Constants, headers, environment variables
├── resolver.py   → Finds the Zillow Property ID (ZPID) for an address
├── fetcher.py    → Makes the HTTP requests
├── extractor.py  → Parses the Zestimate from HTML / GraphQL
├── validator.py  → Confirms the result belongs to the right address
└── browser.py    → Playwright fallback using real Chrome
```

If something breaks, you know exactly which file to look at — a 403 error is `fetcher.py`, a wrong value is `extractor.py` or `validator.py`.

---

## Setup

```bash
git clone https://github.com/Surya0898/zillow-zestimate-agent.git
cd zillow-zestimate-agent

python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt
playwright install chrome
```

---

## Usage

```bash
python main.py "1401 Ivywood Dr, Springfield, IL 62704"
```

```bash
# Verbose mode — shows which strategy succeeded
python main.py "1401 Ivywood Dr, Springfield, IL 62704" -v
```

**Output:**
```
Address  : 1401 Ivywood Dr, Springfield, IL 62704
Zestimate: $273,100
Source   : HTML/__NEXT_DATA__
```

**Python API:**
```python
from zillow_agent import ZillowEstimateAgent

agent = ZillowEstimateAgent()
result = agent.get_zestimate("1401 Ivywood Dr, Springfield, IL 62704")
print(result["formatted"])   # "$273,100"
print(result["zestimate"])   # 273100
```

---

## How it handles bot detection

Zillow uses DataDome and Imperva which block plain HTTP requests. The agent tries four strategies in order and stops at the first success:

1. **Plain requests** — works when your IP isn't blocked
2. **GraphQL** — Zillow's internal API, sometimes slips through blocks
3. **Playwright** — launches your real Chrome browser with human-like mouse and scroll behaviour

> First time Playwright runs, a Chrome window opens. If a "Press & Hold" CAPTCHA appears, solve it once manually — the session cookie is saved and reused for ~7 days automatically.

> For fully automated use without CAPTCHAs, the code supports ScraperAPI (residential proxy service). Set `SCRAPER_API_KEY` as an environment variable to enable it.

---

## Note on Zestimate vs Listing Price

These are two different numbers. The agent returns the **Zestimate** (Zillow's automated valuation) — not the listing price (what the seller is asking). Both appear on Zillow's page but in separate sections.

---

## Limitations

- Scraping Zillow is against their ToS — use for personal/research purposes only
- Some properties have no Zestimate (insufficient data, never listed, non-residential)
- Heavy usage will trigger rate limits — add delays between calls for batch lookups
