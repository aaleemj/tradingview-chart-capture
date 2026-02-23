#!/usr/bin/env python3
"""TradingView chart screenshot using ScreenshotOne API."""
import os
import sys
import json
import time
import argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import subprocess
import requests

# Discord logger
DISCORD_LOG = Path(__file__).parent / "tv-discord-log.sh"

def discord_log(event, *args):
    """Fire-and-forget Discord #watcher log."""
    try:
        if DISCORD_LOG.exists():
            subprocess.Popen(
                [str(DISCORD_LOG), event] + [str(a) for a in args],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
    except:
        pass

# Timeframe mapping: input -> TradingView interval param
TF_MAP = {
    "1m": "1", "1": "1",
    "3m": "3", "3": "3",
    "5m": "5", "5": "5",
    "15m": "15", "15": "15",
    "1h": "60", "60": "60",
    "4h": "240", "240": "240",
    "12h": "720", "720": "720",
    "1D": "1D", "1d": "1D",
    "3D": "3D", "3d": "3D",
    "1W": "1W", "1w": "1W",
}

# Canonical labels for filenames (ensures consistent cache keys)
TF_LABEL = {
    "1": "1m", "1m": "1m",
    "3": "3m", "3m": "3m",
    "5": "5m", "5m": "5m",
    "15": "15m", "15m": "15m",
    "60": "1h", "1h": "1h",
    "240": "4h", "4h": "4h",
    "720": "12h", "12h": "12h",
    "1D": "1D", "1d": "1D",
    "3D": "3D", "3d": "3D",
    "1W": "1W", "1w": "1W",
}

DEFAULTS = {
    "symbol": "BTCUSDT.P",
    "exchange": "MEXC",
    "interval": "15",
    "layout_id": "BnrzUw5y",
    "output_dir": "/tmp/tv-charts",
    "cookies_path": os.environ.get(
        'TV_COOKIES_PATH',
        os.path.expanduser('~/.config/tradingview-cookies.json')
    ),
    "cache_ttl": 60,  # seconds
}

# CSS to hide popups/modals/promos
HIDE_CSS = (
    ".tv-dialog__modal-wrap,.tv-dialog__modal-container,.tv-dialog,.js-dialog,"
    "[class*=\"popup\"],[class*=\"modal\"],[class*=\"promo\"],[class*=\"banner\"],"
    "[class*=\"toast\"],[class*=\"notification\"],[class*=\"overlay\"]:not([class*=\"chart\"]),"
    "[class*=\"sale\"],[class*=\"valentine\"],[class*=\"offer\"],[class*=\"promotion\"],"
    "[class*=\"bottomWidgetBar\"],[class*=\"floating\"],[class*=\"snackbar\"],"
    "[data-dialog-name],[class*=\"widget-bar\"],.tv-toast,.feature-no-touch .tv-toast,"
    "div[class*=\"card\"][class*=\"bottom\"],div[class*=\"promocard\"],.tv-feed-widget,"
    ".tv-promote,[class*=\"valentine\"],[class*=\"Valentine\"],[class*=\"sale\"],"
    "[class*=\"backdrop\"],[class*=\"Backdrop\"],div[role=\"dialog\"],.js-dialog__backdrop,"
    "[class*=\"modalWrap\"],[class*=\"modal-dialog\"],[class*=\"dialog-wrap\"]"
    "{display:none!important;visibility:hidden!important;opacity:0!important;"
    "pointer-events:none!important;height:0!important;width:0!important;overflow:hidden!important}"
)


def load_cookies(cookies_path=None):
    """Load cookies from JSON file and format for ScreenshotOne API.

    Falls back to TV_SESSION_ID / TV_SESSION_ID_SIGN env vars if the file
    is missing or unreadable.
    """
    if cookies_path is None:
        cookies_path = DEFAULTS['cookies_path']

    try:
        with open(cookies_path, 'r') as f:
            cookies_json = json.load(f)

        # Extract the required cookies
        cookie_params = []
        required = ['sessionid', 'sessionid_sign', 'device_t', 'cookiePrivacyPreferenceBannerProduction']

        for cookie in cookies_json:
            name = cookie.get('name')
            if name in required:
                value = cookie.get('value')
                domain = cookie.get('domain', '.tradingview.com')
                secure = '; Secure' if cookie.get('secure') else ''
                http_only = '; HttpOnly' if cookie.get('httpOnly') else ''
                cookie_str = f"{name}={value}; Domain={domain}{secure}{http_only}"
                cookie_params.append(('cookies', cookie_str))

        return cookie_params

    except Exception as e:
        print(f"Warning: Could not load cookies from {cookies_path}: {e}", file=sys.stderr)

        # Fallback: try individual env vars
        session_id = os.environ.get('TV_SESSION_ID')
        session_id_sign = os.environ.get('TV_SESSION_ID_SIGN')

        if session_id and session_id_sign:
            print("Using TV_SESSION_ID / TV_SESSION_ID_SIGN env vars for cookies.", file=sys.stderr)
            return [
                ('cookies', f'sessionid={session_id}; Domain=.tradingview.com; Secure; HttpOnly'),
                ('cookies', f'sessionid_sign={session_id_sign}; Domain=.tradingview.com; Secure; HttpOnly'),
                ('cookies', 'cookiePrivacyPreferenceBannerProduction=consented; Domain=.tradingview.com'),
            ]

        print(
            "Warning: No TradingView cookies available. "
            "Set TV_COOKIES_PATH (path to JSON file) or "
            "TV_SESSION_ID + TV_SESSION_ID_SIGN env vars.",
            file=sys.stderr
        )
        return []


def is_cache_valid(output_path, ttl=60):
    """Check if cached screenshot exists and is fresh."""
    try:
        if not os.path.exists(output_path):
            return False
        age = time.time() - os.path.getmtime(output_path)
        return age < ttl
    except:
        return False


def fetch_screenshot(symbol, exchange, interval, layout_id, output_path, access_key, cookies_params, use_cache=True):
    """Fetch screenshot from ScreenshotOne API."""
    start_time = time.time()

    # Check cache first
    if use_cache and is_cache_valid(output_path, DEFAULTS['cache_ttl']):
        elapsed = time.time() - start_time
        size_kb = os.path.getsize(output_path) / 1024
        return {
            'status': 'cached',
            'size_kb': size_kb,
            'time': elapsed,
            'path': output_path,
        }

    # Normalize interval
    interval_str = str(interval).lower()
    tf_param = TF_MAP.get(interval_str, interval_str)

    # Build TradingView URL
    tv_url = f"https://www.tradingview.com/chart/{layout_id}/?symbol={exchange}:{symbol}&interval={tf_param}"

    # Build API params (list of tuples for multiple cookies params)
    params = [
        ('access_key', access_key),
        ('url', tv_url),
        ('viewport_width', '1400'),
        ('viewport_height', '900'),
        ('format', 'png'),
        ('delay', '5'),
        ('block_ads', 'true'),
        ('styles', HIDE_CSS),
    ]

    # Add cookies
    params.extend(cookies_params)

    # Make request
    try:
        try:
            response = requests.get('https://api.picra.ai/take', params=params, timeout=30)
            if response.status_code != 200:
                response = requests.get('https://api.screenshotone.com/take', params=params, timeout=30)
        except Exception:
            response = requests.get('https://api.screenshotone.com/take', params=params, timeout=30)

        if response.status_code != 200:
            return {
                'status': 'error',
                'error': f"HTTP {response.status_code}",
                'path': output_path,
                'time': time.time() - start_time,
            }

        # Save screenshot
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'wb') as f:
            f.write(response.content)

        elapsed = time.time() - start_time
        size_kb = len(response.content) / 1024

        return {
            'status': 'success',
            'size_kb': size_kb,
            'time': elapsed,
            'path': output_path,
            'symbol': symbol,
            'interval': interval,
        }

    except Exception as e:
        return {
            'status': 'error',
            'error': str(e),
            'path': output_path,
            'time': time.time() - start_time,
        }


def main():
    parser = argparse.ArgumentParser(
        description="TradingView chart screenshot via ScreenshotOne API",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                                    # Default: BTCUSDT.P 15m
  %(prog)s ETHUSDT.P -i 1h                    # Custom symbol and timeframe
  %(prog)s -i 5m -o /tmp/custom.png           # Custom output
  %(prog)s --intervals 1 5 15 60              # Multiple timeframes in parallel
  %(prog)s --no-cache                         # Force fresh screenshot

Environment variables:
  SCREENSHOTONE_ACCESS_KEY   ScreenshotOne API key (required)
  TV_COOKIES_PATH            Path to TradingView cookies JSON file
  TV_SESSION_ID              TradingView session ID (alternative to cookies file)
  TV_SESSION_ID_SIGN         TradingView session ID sign (alternative to cookies file)
        """
    )
    parser.add_argument("symbol", nargs="?", default=DEFAULTS["symbol"], help="Symbol (default: BTCUSDT.P)")
    parser.add_argument("-e", "--exchange", default=DEFAULTS["exchange"], help="Exchange (default: MEXC)")
    parser.add_argument("-i", "--interval", default=DEFAULTS["interval"], help="Timeframe (default: 15)")
    parser.add_argument("-o", "--output", help="Output path (default: /tmp/tv-charts/{SYMBOL}_{TF}.png)")
    parser.add_argument("--layout", default=DEFAULTS["layout_id"], help="TradingView layout ID")
    parser.add_argument("--intervals", nargs="+", help="Multiple timeframes to fetch in parallel")
    parser.add_argument("--no-cache", action="store_true", help="Ignore cache, fetch fresh screenshot")
    parser.add_argument("--cookies-path", default=DEFAULTS["cookies_path"], help="Path to cookies JSON file")

    args = parser.parse_args()

    # Get access key from env (required)
    access_key = os.environ.get('SCREENSHOTONE_ACCESS_KEY')
    if not access_key:
        print("ERROR: SCREENSHOTONE_ACCESS_KEY environment variable is not set.", file=sys.stderr)
        print("Get your API key at https://screenshotone.com", file=sys.stderr)
        sys.exit(1)

    # Load cookies
    cookies_params = load_cookies(args.cookies_path)

    # Determine intervals to fetch
    if args.intervals:
        intervals = args.intervals
    else:
        intervals = [args.interval]

    # Fetch screenshots
    results = []

    if len(intervals) == 1:
        # Single screenshot
        interval = intervals[0]
        interval_label = TF_LABEL.get(interval.lower(), f"{interval}m" if interval.isdigit() else interval)

        if args.output:
            output_path = args.output
        else:
            output_path = f"{DEFAULTS['output_dir']}/{args.symbol}_{interval_label}.png"

        result = fetch_screenshot(
            args.symbol,
            args.exchange,
            interval,
            args.layout,
            output_path,
            access_key,
            cookies_params,
            use_cache=not args.no_cache
        )
        result['interval'] = interval_label
        results.append(result)

    else:
        # Multiple screenshots in parallel
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = {}

            for interval in intervals:
                interval_label = TF_LABEL.get(interval.lower(), f"{interval}m" if interval.isdigit() else interval)
                output_path = f"{DEFAULTS['output_dir']}/{args.symbol}_{interval_label}.png"

                future = executor.submit(
                    fetch_screenshot,
                    args.symbol,
                    args.exchange,
                    interval,
                    args.layout,
                    output_path,
                    access_key,
                    cookies_params,
                    not args.no_cache
                )
                futures[future] = interval_label

            for future in as_completed(futures):
                interval_label = futures[future]
                result = future.result()
                result['interval'] = interval_label
                results.append(result)

    # Print results
    for result in sorted(results, key=lambda x: x['interval']):
        interval = result['interval']
        status = result['status']

        if status in ['success', 'cached']:
            size_kb = result['size_kb']
            elapsed = result['time']
            path = result['path']
            print(f"{interval}: {status} {size_kb:.1f}KB {elapsed:.2f}s -> {path}")
            if status == 'success':
                discord_log("screenshot", args.symbol, interval, f"{elapsed:.1f}s")
        else:
            error = result.get('error', 'unknown error')
            path = result['path']
            elapsed = result['time']
            print(f"{interval}: {status} ({error}) {elapsed:.2f}s -> {path}", file=sys.stderr)
            discord_log("error", f"{args.symbol} {interval} — {error}")

    # Exit code: 0 if all success/cached, 1 if any errors
    if any(r['status'] == 'error' for r in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
