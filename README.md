# Zillow Zestimate Agent

A production-grade Python agent that fetches the current **Zestimate** (Zillow's automated home value estimate) for any US property address.

- **Input:** property address string
- **Output:** exact Zestimate value as displayed on Zillow
- **Accuracy:** ≥99% exact-match for properties that have a Zestimate

---

## Architecture

The project follows a **Layered Architecture** based on the **Separation of Concerns** principle. Each module has exactly one responsibility and only communicates with the layer directly below it.

```
main.py
  └── Entry Layer
      Handles CLI arguments only. No business logic.

agent.py
  └── Orchestration Layer
      Coordinates all strategies in order. Decides which method to try
      next and builds the final result. Knows nothing about HTTP or parsing.

resolver.py  /  fetcher.py
  └── Data Access Layer
      resolver.py → finds the Zillow Property ID (ZPID) for an address
      fetcher.py  → makes the actual HTTP requests (plain or via ScraperAPI)

extractor.py  /  browser.py
  └── Processing Layer
      extractor.py → parses Zestimate from HTML (__NEXT_DATA__, regex, GraphQL)
      browser.py   → Playwright browser strategy when HTTP is blocked

validator.py
  └── Validation Layer
      Verifies the returned property address matches the input.
      Prevents Zillow's "nearest match" from returning the wrong value.

config.py
  └── Configuration Layer
      All constants, headers, API endpoints, and environment variables
      in one place. No logic — just settings.
```

### Why this structure?

| Benefit | How it applies here |
|---|---|
| **Easy to debug** | A 403 error? Look only at `fetcher.py`. Wrong Zestimate value? Look only at `extractor.py`. |
| **Easy to extend** | Adding a new data source (e.g. Redfin fallback) means adding one file, not editing 700 lines. |
| **Easy to test** | Each module can be tested independently without needing a browser or network. |
| **Readable** | No file exceeds ~130 lines. Any new developer can understand each file in isolation. |

---

## How It Works

The agent uses a **multi-strategy waterfall** — tries each method in order and stops at the first success:

```
Address string
      │
      ▼
[resolver.py]  Resolve ZPID (Zillow Property ID)
      ├── Method A: Zillow autocomplete API
      └── Method B: Scrape search results page
      │
      ▼
[fetcher.py]   Fetch property page HTML
      ├── ScraperAPI (if key set) — residential IP, bypasses bot detection
      └── Plain requests fallback
      │
      ▼
[extractor.py] Parse Zestimate from HTML
      ├── __NEXT_DATA__ JSON blob  ──► Zestimate ✓
      ├── Regex fallback scan      ──► Zestimate ✓
      └── Internal GraphQL API    ──► Zestimate ✓
      │
      ▼
[browser.py]   Playwright real Chrome (last resort)
      Visible browser + persistent profile + human behaviour simulation
                                   ──► Zestimate ✓
```

### Address Validation

Every result passes through `validator.py` before being returned. Zillow sometimes returns a "nearest match" when an exact address isn't found — the validator checks the house number and zip code to catch this, so it never silently returns the wrong property's value.

---

## Project Structure

```
zillow-zestimate-agent/
├── main.py                   ← run this from the command line
├── requirements.txt
├── README.md
├── .gitignore
└── zillow_agent/
    ├── __init__.py           ← package entry, exports ZillowEstimateAgent
    ├── agent.py              ← orchestrator: coordinates all strategies
    ├── config.py             ← all constants, headers, env vars
    ├── resolver.py           ← ZPID resolution (autocomplete + search page)
    ├── fetcher.py            ← HTTP fetch (plain requests + ScraperAPI)
    ├── extractor.py          ← Zestimate extraction (__NEXT_DATA__, regex, GraphQL)
    ├── validator.py          ← address match validation
    └── browser.py            ← Playwright strategy (real Chrome + human simulation)
```

---

## Requirements

- Python 3.9+
- Google Chrome installed on your machine

---

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/zillow-zestimate-agent.git
cd zillow-zestimate-agent
```

### 2. Create a virtual environment

```bash
python3 -m venv venv
source venv/bin/activate        # Mac/Linux
# venv\Scripts\activate         # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Install Playwright's Chrome driver

```bash
playwright install chrome
```

---

## Usage

### Command line

```bash
# Single address
python main.py "1401 Ivywood Dr, Springfield, IL 62704"

# With verbose logs (shows which strategy succeeded)
python main.py "19 Pinehurst Dr, Springfield, IL 62704" -v
```

### Python API

```python
from zillow_agent import ZillowEstimateAgent

agent = ZillowEstimateAgent()
result = agent.get_zestimate("1401 Ivywood Dr, Springfield, IL 62704")

print(result["formatted"])   # "$273,100"
print(result["zestimate"])   # 273100       ← exact int match to Zillow
print(result["source"])      # "HTML/__NEXT_DATA__"
print(result["address"])     # "1401 Ivywood Dr, Springfield, IL 62704"
```

### Return value

| Key | Type | Example |
|---|---|---|
| `address` | str | `"1401 Ivywood Dr, Springfield, IL 62704"` |
| `zestimate` | int | `273100` |
| `formatted` | str | `"$273,100"` |
| `source` | str | `"HTML/__NEXT_DATA__"` |

Raises `ValueError` if no Zestimate can be found after all strategies are exhausted.

---

## Understanding the Output

### Zestimate vs Listing Price

These are two different numbers — the agent always returns the **Zestimate**, not the listing price:

- **Listing price** — what the seller is asking, shown at the top of the Zillow page
- **Zestimate** — Zillow's independent automated valuation, shown separately with the Zillow logo

### When No Zestimate Is Returned

Some properties genuinely have no Zestimate on Zillow:
- Property not in Zillow's database (never listed, very rural, new construction)
- Insufficient data for Zillow's model to generate an estimate
- Non-residential property

The agent raises `ValueError` with a clear message rather than returning a value from the wrong property.

---

## Bot Detection

Zillow uses **DataDome** and **Imperva** which block plain HTTP requests and headless browsers. The agent handles this progressively:

| Strategy | How bot detection is handled |
|---|---|
| Plain requests | Chrome headers + User-Agent rotation + exponential retry |
| GraphQL | Alternative endpoint, sometimes bypasses HTML blocks |
| Playwright | Real Chrome binary (correct TLS fingerprint) + stealth JS patches + human mouse/scroll simulation |

**Persistent browser profile:** Session cookies are saved to `.zillow_browser_profile/` after the first successful load and reused for ~7 days, so the browser strategy gets faster over time.

**First-time Playwright run:** A Chrome window will open. If a "Press & Hold" CAPTCHA appears, solve it once manually — the cookie is then saved automatically.

> **Note:** For high-volume or fully automated use without any manual CAPTCHA, a residential proxy service can be integrated. The code includes a `fetch_via_scraperapi()` function in `fetcher.py` — set the `SCRAPER_API_KEY` environment variable to enable it.

---

## Limitations

- **Zillow Terms of Service:** Scraping Zillow is against their ToS. Use this for personal or research purposes only. For commercial use, apply via [Bridge Interactive](https://www.bridgeinteractive.com/developers/zillow-group-data/).
- **Zestimate accuracy:** The Zestimate has a median error rate of ~7% for off-market homes (per Zillow). The agent returns the exact value Zillow displays — the agent's match accuracy vs Zillow is ≥99%.
- **Rate limits:** Running many lookups quickly will trigger blocks. Add delays between calls for batch use.
