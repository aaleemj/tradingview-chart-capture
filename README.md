# TradingView Chart Capture

**Multi-method TradingView chart screenshot toolkit with automatic fallback**

[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Capture TradingView charts as PNG screenshots via three independent methods — ScreenshotOne API, Playwright browser automation, and the free embed widget — with automatic fallback so you always get a chart even if one method fails.

---

## Architecture

```
tv-chart.py (unified wrapper)
│
├── Step 1: Cache check
│   └─ /tmp/tv-charts/{SYMBOL}_{TF}.png  (<60s old?)
│       └─ HIT → return cached file immediately
│
├── Step 2: ScreenshotOne API  ──────────────────────────────┐
│   └─ Renders your saved Pro layout via headless API        │
│       ├─ HTTP 429 (quota) or file < 100KB → FALLBACK       │
│       └─ SUCCESS → return screenshot                        │
│                                                             │  requires
├── Step 3a: Playwright + cookies  ───────────────────────── ┤  TradingView
│   └─ Local headless Chromium with your TV session          │  Pro cookies
│       ├─ Auth error (cookies expired) → FALLBACK           │
│       └─ SUCCESS → return screenshot                        │
│                                                            ─┘
└── Step 3b: Free Widget (last resort, always works)
    └─ TradingView public embed widget — no auth required
        └─ ALWAYS succeeds (status: "degraded" — basic indicators only)
```

---

## Features

| Method | Script | Pros | Cons |
|--------|--------|------|------|
| **ScreenshotOne API** | `tv-screenshotone.py` | Fast, no server load, Pro layout, parallel fetches | Paid API, cookie-dependent |
| **Playwright** | `tv-playwright.py` | Free, full Pro layout, no third-party API | Slower (~10s), requires Playwright + cookies |
| **Free Widget** | `tv-free-widget.py` | Always works, no auth required | Basic indicators only, no saved layout |
| **Unified (recommended)** | `tv-chart.py` | Automatic fallback chain, single interface | Wraps above methods |
| **Watcher** | `tv-screenshotone-watcher.py` | Continuous refresh, parallel timeframes | Requires ScreenshotOne API key |
| **Key Levels** | `tv-levels.py` | All indicators as JSON (EMA, BB, RSI, MACD) | MEXC API only |

---

## Quick Start

### 1. Install dependencies

```bash
pip install requests playwright pandas numpy

# Install Playwright browsers (for Playwright and free-widget methods)
playwright install chromium
```

### 2. Set environment variables

```bash
cp .env.example .env
# Edit .env with your values
source .env
```

Or export directly:

```bash
export SCREENSHOTONE_ACCESS_KEY=your_key_here
export TV_COOKIES_PATH=~/.config/tradingview-cookies.json
export TV_DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...  # optional
```

### 3. Run

```bash
# Capture BTC/USDT 15m chart (auto-fallback)
python3 scripts/tv-chart.py

# Custom symbol and timeframe
python3 scripts/tv-chart.py ETHUSDT.P -i 1h

# Force a specific method
python3 scripts/tv-chart.py --method playwright

# Just the free widget (no auth needed)
python3 scripts/tv-free-widget.py BTCUSDT.P -i 15
```

---

## Scripts Reference

| Script | Purpose | Example |
|--------|---------|---------|
| `tv-chart.py` | Unified wrapper with automatic fallback chain | `python3 tv-chart.py BTCUSDT.P -i 15` |
| `tv-screenshotone.py` | ScreenshotOne API capture (single or parallel) | `python3 tv-screenshotone.py --intervals 1 5 15 60` |
| `tv-playwright.py` | Playwright single-shot capture with cookie auth | `python3 tv-playwright.py BTCUSDT.P -i 4h` |
| `tv-free-widget.py` | Free embed widget — no auth, always works | `python3 tv-free-widget.py ETHUSDT.P -i 1h --single` |
| `tv-screenshotone-watcher.py` | Continuous watcher — refreshes 1m/3m/5m/15m every 60s | `python3 tv-screenshotone-watcher.py --symbol BTCUSDT.P` |
| `tv-levels.py` | Fetch key indicator levels from MEXC (JSON output) | `python3 tv-levels.py BTCUSDT 15` |
| `tv-discord-log.sh` | Discord webhook logger for capture events | `./tv-discord-log.sh screenshot BTCUSDT.P 15m 3.2s` |

### tv-chart.py

Unified wrapper with automatic fallback. Import as a module or use as CLI.

```bash
python3 scripts/tv-chart.py                          # BTCUSDT.P 15m, full fallback
python3 scripts/tv-chart.py ETHUSDT.P -i 1h          # Custom symbol/TF
python3 scripts/tv-chart.py --method screenshotone   # Force ScreenshotOne
python3 scripts/tv-chart.py --method playwright      # Force Playwright
python3 scripts/tv-chart.py --method free-widget     # Force free widget
python3 scripts/tv-chart.py --no-cache               # Skip cache, fetch fresh
python3 scripts/tv-chart.py -o /custom/dir           # Custom output directory
```

**Output (JSON to stdout):**
```json
{
  "method": "screenshotone",
  "status": "ok",
  "paths": ["/tmp/tv-charts/BTCUSDT.P_15m.png"],
  "time": 3.21,
  "size_kb": 287.4
}
```

Exit codes: `0` = ok, `1` = degraded (free-widget fallback used), `2` = error

### tv-screenshotone.py

Fetches screenshots via the [ScreenshotOne](https://screenshotone.com) API. Supports parallel fetch of multiple timeframes.

```bash
python3 scripts/tv-screenshotone.py                          # BTCUSDT.P 15m
python3 scripts/tv-screenshotone.py ETHUSDT.P -i 4h          # Custom
python3 scripts/tv-screenshotone.py --intervals 1 5 15 60    # 4 TFs in parallel
python3 scripts/tv-screenshotone.py --no-cache               # Force fresh
python3 scripts/tv-screenshotone.py --layout YOUR_LAYOUT_ID  # Custom layout
```

### tv-playwright.py

Headless Chromium capture using your saved TradingView layout. Requires Playwright and valid cookies.

```bash
python3 scripts/tv-playwright.py                    # BTCUSDT.P 15m
python3 scripts/tv-playwright.py BTCUSDT.P -i 1D    # Daily chart
python3 scripts/tv-playwright.py -o /tmp/chart.png  # Custom output path
```

### tv-free-widget.py

Uses the public TradingView widget embed — no authentication required. Renders two panels (main chart + oscillators).

```bash
python3 scripts/tv-free-widget.py                          # BTCUSDT.P 15m (2 panels)
python3 scripts/tv-free-widget.py ETHUSDT.P -i 1h          # Custom
python3 scripts/tv-free-widget.py --single                 # Panel 1 only
python3 scripts/tv-free-widget.py --theme light            # Light theme
python3 scripts/tv-free-widget.py --panel1 ema9 ema21 bb   # Custom indicators
```

Available indicators: `ema9`, `ema12`, `ema21`, `ema50`, `ema200`, `sma9`, `sma20`, `sma50`, `sma200`, `bb`, `rsi`, `srsi`, `macd`, `vol`, `vwap`

### tv-levels.py

Fetches OHLCV from MEXC and calculates indicator levels as JSON. Useful for AI/bot consumption.

```bash
python3 scripts/tv-levels.py BTCUSDT 15
python3 scripts/tv-levels.py ETHUSDT 60
```

**Output:**
```json
{
  "symbol": "BTCUSDT",
  "interval": "15",
  "price": { "last": 95420.0, "change_pct": 0.42 },
  "moving_averages": { "ema9": 95310.5, "ema12": 95280.2, ... },
  "bollinger_bands": { "upper": 96100.0, "mid": 95200.0, "lower": 94300.0 },
  "rsi": { "value": 58.3, "signal": "neutral" },
  "stoch_rsi": { "k": 72.1, "d": 65.4, "signal": "neutral" },
  "macd": { "macd": 120.5, "signal": 98.2, "histogram": 22.3, "trend": "bullish" }
}
```

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `SCREENSHOTONE_ACCESS_KEY` | For API method | — | ScreenshotOne API access key |
| `TV_COOKIES_PATH` | For Playwright/API methods | `~/.config/tradingview-cookies.json` | Path to TradingView cookies JSON file |
| `TV_SESSION_ID` | Alternative to cookies file | — | TradingView `sessionid` cookie value |
| `TV_SESSION_ID_SIGN` | Alternative to cookies file | — | TradingView `sessionid_sign` cookie value |
| `TV_DISCORD_WEBHOOK_URL` | No | — | Discord webhook URL for capture notifications |

### Cookie Priority

1. JSON file at `TV_COOKIES_PATH`
2. `TV_SESSION_ID` + `TV_SESSION_ID_SIGN` env vars (fallback if file missing)
3. No cookies — free widget method only

---

## Cookie Setup

TradingView Pro features (saved layouts, custom indicators) require authentication cookies.

### Export from browser

1. Log into [tradingview.com](https://www.tradingview.com) in Chrome/Firefox
2. Open DevTools → **Application** (Chrome) or **Storage** (Firefox)
3. Go to **Cookies** → `https://www.tradingview.com`
4. Find and copy these values:
   - `sessionid`
   - `sessionid_sign`
   - `device_t` (optional but recommended)

### Create the cookies file

```bash
mkdir -p ~/.config
cp cookies.example.json ~/.config/tradingview-cookies.json
# Edit the file and replace YOUR_* placeholders with real values
```

**File format** (`~/.config/tradingview-cookies.json`):
```json
[
  {"name": "sessionid",      "value": "YOUR_SESSION_ID",      "domain": ".tradingview.com"},
  {"name": "sessionid_sign", "value": "YOUR_SESSION_ID_SIGN", "domain": ".tradingview.com"},
  {"name": "device_t",       "value": "YOUR_DEVICE_TOKEN",    "domain": ".tradingview.com"},
  {"name": "cookiePrivacyPreferenceBannerProduction", "value": "consented", "domain": ".tradingview.com"}
]
```

### Alternative: env vars

If you prefer not to use a file:
```bash
export TV_SESSION_ID=your_sessionid_value
export TV_SESSION_ID_SIGN=your_sessionid_sign_value
```

> **Note:** TradingView sessions typically expire after 30–90 days. Re-export cookies when you see `auth_error` responses.

---

## Watcher: Continuous Capture

The watcher refreshes 1m, 3m, 5m, and 15m charts every 60 seconds in parallel.

```bash
# Foreground (with live output)
python3 scripts/tv-screenshotone-watcher.py

# Background with log
nohup python3 scripts/tv-screenshotone-watcher.py &> /tmp/tv-watcher.log &

# Custom symbol
python3 scripts/tv-screenshotone-watcher.py --symbol ETHUSDT.P --exchange MEXC

# Stop gracefully
kill -TERM $(pgrep -f tv-screenshotone-watcher.py)
```

**Sample output:**
```
============================================================
📊 TradingView Chart Watcher
============================================================
Symbol:     MEXC:BTCUSDT.P
Timeframes: 1m, 3m, 5m, 15m
Refresh:    Every 60s
Output:     /tmp/tv-charts/
Workers:    4 parallel
Started:    2024-02-17 13:00:00 UTC
============================================================

[2024-02-17 13:00:00 UTC] Cycle #1 — Refreshing 4 timeframes...
  ✓ 15m : success  287.4KB  3.21s
  ✓ 5m  : success  264.8KB  3.18s
  ✓ 3m  : cached   264.8KB  0.00s
  ✓ 1m  : success  251.3KB  3.45s
[2024-02-17 13:00:04 UTC] ✓ Cycle #1 complete: 4/4 OK, total 3.52s
```

Screenshots are saved to `/tmp/tv-charts/` (or `--output-dir`) as:
- `BTCUSDT.P_1m.png`
- `BTCUSDT.P_3m.png`
- `BTCUSDT.P_5m.png`
- `BTCUSDT.P_15m.png`

---

## Discord Logging

Set `TV_DISCORD_WEBHOOK_URL` to receive capture event notifications in a Discord channel.

```bash
export TV_DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/YOUR_ID/YOUR_TOKEN
```

The `tv-discord-log.sh` script is called automatically by the watcher and screenshotone scripts. You can also call it directly:

```bash
./scripts/tv-discord-log.sh screenshot BTCUSDT.P 15m 3.2s   # 📸 13:42:01 BTCUSDT.P 15m (3.2s)
./scripts/tv-discord-log.sh started                          # 🟢 13:42:01 Watcher started
./scripts/tv-discord-log.sh stopped                          # 🔴 13:42:01 Watcher stopped
./scripts/tv-discord-log.sh error "API returned 429"         # ⚠️ 13:42:01 API returned 429
./scripts/tv-discord-log.sh info "Refreshing 4 timeframes"   # ℹ️ 13:42:01 Refreshing 4 timeframes
```

Create a webhook: **Discord Server Settings → Integrations → Webhooks → New Webhook**

---

## Examples

### Capture a single chart

```bash
# BTCUSDT 15m — auto method
python3 scripts/tv-chart.py

# ETH/USDT 4h via Playwright
python3 scripts/tv-chart.py ETHUSDT.P -i 4h --method playwright

# Custom output directory
python3 scripts/tv-chart.py -o /home/user/charts
```

### Capture multiple timeframes in parallel

```bash
python3 scripts/tv-screenshotone.py BTCUSDT.P --intervals 1 5 15 60 240
```

### Get key indicator levels as JSON

```bash
python3 scripts/tv-levels.py BTCUSDT 15 | jq .rsi
```

### Pipe chart path to another script

```bash
RESULT=$(python3 scripts/tv-chart.py BTCUSDT.P -i 15)
IMG_PATH=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin)['paths'][0])")
echo "Chart saved: $IMG_PATH"
```

### Run watcher as a systemd service

```ini
# /etc/systemd/system/tv-watcher.service
[Unit]
Description=TradingView Chart Watcher
After=network.target

[Service]
Type=simple
User=your_user
WorkingDirectory=/path/to/tradingview-chart-capture
EnvironmentFile=/path/to/.env
ExecStart=/usr/bin/python3 scripts/tv-screenshotone-watcher.py
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
systemctl enable tv-watcher
systemctl start tv-watcher
journalctl -u tv-watcher -f
```

---

## Requirements

| Requirement | Purpose | Install |
|-------------|---------|---------|
| Python 3.8+ | All scripts | [python.org](https://python.org) |
| `requests` | HTTP calls (ScreenshotOne, MEXC API) | `pip install requests` |
| `playwright` | Browser automation (Playwright + free widget) | `pip install playwright && playwright install chromium` |
| `pandas` + `numpy` | Indicator calculations (tv-levels.py) | `pip install pandas numpy` |
| ScreenshotOne account | API method | [screenshotone.com](https://screenshotone.com) — free tier available |
| TradingView Pro | Pro layout screenshots | Cookies from your browser session |

### Install all at once

```bash
pip install requests playwright pandas numpy
playwright install chromium
```

---

## How it Works

### Layout ID

The layout ID `BnrzUw5y` is a **public** TradingView chart layout. You can substitute your own:

1. Open your saved chart on TradingView
2. The URL will be: `tradingview.com/chart/YOUR_LAYOUT_ID/`
3. Copy the layout ID and pass it via `--layout YOUR_ID`

### Cache

Screenshots are cached in `/tmp/tv-charts/` for 60 seconds. Within that window, `tv-chart.py` returns the cached file instantly without making any API calls. Use `--no-cache` to force a fresh capture.

### File Size Heuristic

The ScreenshotOne method uses a 100 KB threshold to detect whether the API returned a real chart or a login page redirect. A genuine chart screenshot is typically 150–400 KB; a login page is < 100 KB.

---

## License

[MIT](LICENSE) — free to use, modify, and distribute.
